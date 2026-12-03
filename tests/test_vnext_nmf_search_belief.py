"""Opt-in NMF search belief for the C1' teacher (imitation/nmf_belief.py, DEV 2026-12-03); CPU only.

Most tests use a small deterministic stand-in with the NMF interface (init_prior / init_track / observe / predict /
marginal on a 60 x 60 grid) so they do not depend on the NMF source outside the repository; the real untrained NMF is
not exercised here. Temporary, tiny checkpoint fixtures test loader bindings in isolated subprocesses.
"""
import hashlib
import os
import subprocess
import sys
import unittest
import json
import tempfile
from types import SimpleNamespace as NS
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch

from motar_vnext import bench as BB, planner_a as PA, safety_filter as SF, belief as B
from motar_vnext.imitation import nmf_belief as NB, privilege as PV, teacher as TE

ROOT = Path(__file__).resolve().parents[1]


class FakeNMF:
    """Deterministic stand-in: uniform prior over passable cells, exact null update, 4-neighbour spread on predict."""

    def __init__(self):
        self.st = None
        self.log = []

    def _set(self, b, own, kind, extra=None):
        b = b * torch.as_tensor(own != NB.OCC, dtype=torch.float64)
        self.st = dict(b=b / b.sum(), kind=kind, extra=extra)

    def init_prior(self, own, a_ij, seen0):
        self.log.append(("prior", tuple(int(x) for x in a_ij)))
        self._set(torch.ones(60, 60, dtype=torch.float64), own, "m1")

    def init_track(self, own, xy, vxy, sigma=0.5):
        self.log.append(("track", tuple(float(x) for x in xy), tuple(float(x) for x in vxy), float(sigma)))
        c = (np.arange(60) + 0.5) * 0.5 - 15.0
        gx, gy = np.meshgrid(c, c, indexing="ij")
        g = np.exp(-0.5 * ((gx - xy[0]) ** 2 + (gy - xy[1]) ** 2) / max(sigma, 1.0) ** 2)
        self._set(torch.as_tensor(g), own, "m2")

    def observe(self, mask, own):
        self.log.append(("observe", int(np.asarray(mask).sum())))
        b = self.st["b"] * torch.as_tensor((1.0 - 0.85 * np.asarray(mask, dtype=np.float64)) * (own != NB.OCC))
        self.st = dict(self.st, b=b / b.sum())

    def predict(self, own):
        self.log.append(("predict",))
        b = self.st["b"]
        s = 0.6 * b
        s[1:] += 0.1 * b[:-1]
        s[:-1] += 0.1 * b[1:]
        s[:, 1:] += 0.1 * b[:, :-1]
        s[:, :-1] += 0.1 * b[:, 1:]
        s = s * torch.as_tensor(own != NB.OCC, dtype=torch.float64)
        self.st = dict(self.st, b=s / s.sum())

    def marginal(self):
        return self.st["b"].float()


class SkewNMF(FakeNMF):
    """Prior concentrated in one corner block of the NMF grid (a belief clearly unlike the native one)."""

    def init_prior(self, own, a_ij, seen0):
        b = torch.full((60, 60), 1e-6, dtype=torch.float64)
        b[45:, 45:] = 1.0
        self._set(b, own, "m1")


def bench_cfg(**kw):
    base = dict(num_envs=2, num_bars=20, seed=106, episode_s=60.0, behaviour="teacher",
                filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True, d_min_target_m=2.0),
                planner_cfg=replace(PA.PlannerConfig(), scan_confirm_handoff=True, fallback_tiebreak=False,
                                    scan_enable=False))
    base.update(kw)
    return BB.BenchConfig(**base)


def run(cfg, steps, factory=None, perturb_gt=False, log=None):
    """bench.run_batch with a teacher.act wrapper that records requests and privilege flags; perturb_gt replaces the
    GT target state the teacher receives (position, velocity, acceleration) after the simulator step."""
    rec = log if log is not None else {}
    orig = TE.PrivilegedTeacher.act

    def act(self, out, pipe, gt, alive=None):
        if perturb_gt:
            s = dict(gt._sim)
            s["target_p"] = s["target_p"] + torch.tensor([3.0, -2.0, 0.5])
            s["target_v"] = s["target_v"] + 1.0
            s["target_acc"] = s.get("target_acc", torch.zeros_like(s["target_v"])) - 0.5
            gt = PV.GTView(s, gt.N)
        ctrl, _, _ = gt.target_state_est(torch.full_like(pipe.modes.mode, PA.OBSERVE),
                                         torch.zeros(gt.N, 3), torch.zeros(gt.N, 3))
        gt.flags.zero_()                  # the control read above must not count as a teacher use
        rec.setdefault("ctrl", []).append(ctrl.clone())
        r = orig(self, out, pipe, gt, alive=alive)
        rec.setdefault("v", []).append(r.v_des.clone())
        rec.setdefault("yaw", []).append(r.yaw_rate.clone())
        rec.setdefault("priv", []).append(r.priv.clone())
        rec.setdefault("mode", []).append(pipe.modes.mode.clone())
        return r
    TE.PrivilegedTeacher.act = act
    try:
        BB.run_batch(cfg, max_steps=steps, teacher_belief=factory)
    finally:
        TE.PrivilegedTeacher.act = orig
    return rec


def digest(*ts):
    h = hashlib.sha256()
    for t in ts:
        h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


class RecordingProvider(NB.NMFSearchBelief):
    """Records a digest of every deployable input the provider reads and of its output."""
    sink = None

    def update(self, out, pipe, active=None):
        RecordingProvider.sink.setdefault("inputs", []).append(digest(
            out.p_est, out.origin_est, out.R_est, out.rng, out.valid, out.det_valid, out.dirs, out.dyn, pipe.occl.occ, pipe.track.x,
            pipe.track.active, pipe.modes.mode, pipe.modes.entered, pipe.belief.prob(), pipe.dirs_C,
            pipe.belief.last_seen, active))
        r = super().update(out, pipe, active)
        RecordingProvider.sink.setdefault("outputs", []).append(digest(r.prob_t))
        return r


class LeakyProvider(RecordingProvider):
    """Positive control: a provider that (wrongly) reads the GT target the teacher received."""
    gt_target = None

    def update(self, out, pipe, active=None):
        r = super().update(out, pipe, active)
        txy = LeakyProvider.gt_target[:, :2]
        d = ((r.cxy[None] - txy[:, None]) ** 2).sum(-1)
        r.prob_t = 0.5 * r.prob_t + 0.5 * torch.nn.functional.one_hot(d.argmin(-1), r.prob_t.shape[1]).float()
        RecordingProvider.sink["outputs"][-1] = digest(r.prob_t)
        return r


class TestOverlapAndConfig(unittest.TestCase):
    def test_overlap_is_mass_preserving_and_exact_pooling(self):
        w = NB.overlap_matrix(-20.0, 1.0, 40, -15.0, 0.5, 60)          # window at the origin: 2 x 2 pooling
        self.assertTrue(np.allclose(w.sum(0), 1.0))
        self.assertEqual(int((w > 0).sum()), 60)
        self.assertTrue(np.allclose(w[w > 0], 1.0))
        w2 = NB.overlap_matrix(-20.0, 1.0, 40, -20.0, 40.0 / 60, 60)    # scaled arena: 2/3 m cells
        self.assertTrue(np.allclose(w2.sum(0), 1.0))
        self.assertTrue(np.allclose(w2.sum(1), 1.5))
        self.assertGreater(int(((w2 > 0) & (w2 < 1)).sum()), 0)       # split cells exist (non-vacuous)
        outside = NB.overlap_matrix(-20.0, 1.0, 40, 20.0, 0.5, 4)       # beyond the grid: no mass
        self.assertEqual(float(outside.sum()), 0.0)

    def test_config_validation(self):
        for bad in (dict(geometry="x"), dict(obs_mode="x"), dict(native_mix=1.5)):
            with self.assertRaises(ValueError):
                NB.NMFBeliefConfig(**bad).validate()
        NB.NMFBeliefConfig().validate()


class TestDefaultOff(unittest.TestCase):
    def test_off_is_identity_and_a_provider_changes_labels(self):
        cfg = bench_cfg()
        off = run(cfg, 25)
        ident = run(cfg, 25, factory=lambda N, pipe: _Identity())
        for k in ("v", "yaw", "mode"):
            self.assertTrue(all(torch.equal(a, b) for a, b in zip(off[k], ident[k])), k)
        self.assertTrue(all(int((p & PV.PRIV_NMF_BELIEF).sum()) == 0 for p in off["priv"]))
        self.assertGreater(sum(int((p & PV.PRIV_STUDENT_BELIEF != 0).sum()) for p in off["priv"]), 0)
        fake = run(cfg, 25, factory=lambda N, pipe: NB.NMFSearchBelief(N, pipe, SkewNMF(), fixture_cfg()))
        self.assertGreater(sum(int((p & PV.PRIV_NMF_BELIEF != 0).sum()) for p in fake["priv"]), 0)
        self.assertEqual(sum(int((p & PV.PRIV_STUDENT_BELIEF != 0).sum()) for p in fake["priv"]), 0)
        diff = sum(int(not torch.equal(a, b)) for a, b in zip(off["v"], fake["v"]))
        self.assertGreater(diff, 0)            # the provider is actually consulted (non-vacuous identity check)


class _Identity:
    def reset(self, env_ids):
        pass

    def update(self, out, pipe, active=None):
        return pipe.belief


class TestNoGroundTruth(unittest.TestCase):
    def twin(self, cls, steps=30):
        logs = []
        for perturb in (False, True):
            sink = {}
            RecordingProvider.sink = sink
            rec = {}

            def factory(N, pipe):
                return cls(N, pipe, FakeNMF(), fixture_cfg())
            if cls is LeakyProvider:
                orig = TE.PrivilegedTeacher.act

                def act(self, out, pipe, gt, alive=None):
                    LeakyProvider.gt_target = gt._sim["target_p"].clone()
                    return orig(self, out, pipe, gt, alive=alive)
                TE.PrivilegedTeacher.act = act
                try:
                    run(bench_cfg(), steps, factory=factory, perturb_gt=perturb, log=rec)
                finally:
                    TE.PrivilegedTeacher.act = orig
            else:
                run(bench_cfg(), steps, factory=factory, perturb_gt=perturb, log=rec)
            logs.append((sink, rec))
        return logs

    def test_perturbed_gt_target_leaves_provider_unchanged(self):
        (s0, r0), (s1, r1) = self.twin(RecordingProvider)
        used = [bool((a & PV.PRIV_GT_TARGET).any() or (b & PV.PRIV_GT_TARGET).any())
                for a, b in zip(r0["priv"], r1["priv"])]
        last = used.index(True) if True in used else len(used)       # labels may legitimately diverge after GT use
        self.assertGreater(last, 10)
        searching = sum(int(PA.mode_in(m, PA.SEARCHING_MODES).sum()) for m in r0["mode"][:last])
        self.assertGreater(searching, 10)
        self.assertEqual(s0["inputs"][:last + 1], s1["inputs"][:last + 1])
        self.assertEqual(s0["outputs"][:last + 1], s1["outputs"][:last + 1])
        # positive control in the same harness: the perturbation is live for a GT reader
        self.assertGreater(sum(int(not torch.equal(a, b)) for a, b in zip(r0["ctrl"], r1["ctrl"])), 0)

    def test_leaky_provider_is_detected(self):
        (s0, _), (s1, _) = self.twin(LeakyProvider, steps=12)
        self.assertEqual(s0["inputs"][0], s1["inputs"][0])
        self.assertGreater(sum(int(a != b) for a, b in zip(s0["outputs"], s1["outputs"])), 0)


class TestPlumbing(unittest.TestCase):
    def provider(self, geometry="scaled_arena", **kw):
        holder = {}

        def factory(N, pipe):
            holder["p"] = NB.NMFSearchBelief(N, pipe, FakeNMF(), fixture_cfg(geometry=geometry, **kw))
            return holder["p"]
        return holder, factory

    def test_scaled_frames_own_map_and_mass(self):
        holder, factory = self.provider()
        run(bench_cfg(), 30, factory=factory)
        p = holder["p"]
        self.assertAlmostEqual(p.frame_s, 1.0 / 3.0)
        self.assertEqual(p.stats["m1_inits"], 2)
        self.assertEqual(p.stats["frames"], 2 * 9)                     # 30 steps x 0.1 s / (1/3 s), per env
        self.assertTrue(torch.allclose(p.prob_t.sum(-1), torch.ones(2), atol=1e-5))
        prob, cxy, seen = p.pooled(1.0)
        self.assertEqual(tuple(prob.shape), (2, 1600))
        self.assertEqual(tuple(seen.shape), (2, 1600))
        p2, c2, s2 = p.pooled(2.0)
        self.assertTrue(torch.allclose(p2.sum(-1), prob.sum(-1), atol=1e-5))
        self.assertEqual(tuple(c2.shape), (400, 2))
        self.assertGreater(int(p.free_ever.sum()), 0)
        # M1 start inputs: the drone starts at the origin -> NMF cell (30, 30) of the scaled grid
        self.assertEqual([e for e in p.model.log if e[0] == "prior"], [("prior", (30, 30))] * 2)

    def test_axis_convention_and_resampling(self):
        holder, factory = self.provider()
        run(bench_cfg(num_envs=1), 1, factory=factory)
        p = holder["p"]
        marg = np.zeros((60, 60))
        marg[50, 10] = 1.0                        # NMF cell centre (x, y) = (13.667, -12.667) m in the scaled frame
        g = p._resample(marg, 0).view(40, 40)
        self.assertAlmostEqual(float(g[33, 6]), 0.5, places=6)    # teacher cells x 13.5, y -13.5 / -12.5
        self.assertAlmostEqual(float(g[33, 7]), 0.5, places=6)
        self.assertAlmostEqual(float(g.sum()), 1.0, places=6)
        self.assertTrue(torch.allclose(p.cxy[33 * 40 + 6], torch.tensor([13.5, -13.5])))
        holder_w, factory_w = self.provider("window")
        run(bench_cfg(num_envs=1), 1, factory=factory_w)
        pw = holder_w["p"]
        pw.centre[0] = torch.tensor([3.0, -2.0], dtype=torch.float64)
        gw = pw._resample(marg, 0).view(40, 40)                   # x = 3 + 10.25 = 13.25, y = -2 - 9.75 = -11.75
        self.assertAlmostEqual(float(gw[33, 8]), 1.0, places=6)
        helper = torch.zeros(80 * 80, dtype=torch.bool)
        helper[(2 * 33 + 0) * 80 + (2 * 8 + 0)] = True            # 0.5 m helper cell at x 13.25, y -11.75
        crop = pw._crop(helper, 0)
        self.assertTrue(bool(crop[50, 10]) and int(crop.sum()) == 1)
        self.assertTrue(np.allclose(pw._to_nmf([13.25, -11.75], 0), [10.25, -9.75]))
        self.assertEqual(tuple(pw._nmf_ij(pw._to_nmf([13.25, -11.75], 0))), (50, 10))

    def test_seed106_target_depth_regression(self):
        """Review r1 P1-1 regression: the hidden target's own depth returns must not refute its cell. GT is read
        here by the test harness only (after the provider step), never by the provider."""
        counts = {}
        for rule in ("persistent", "any"):
            holder, factory = self.provider(occ_rule=rule)
            n = [0, 0]
            orig = TE.PrivilegedTeacher.act

            def act(self, out, pipe, gt, alive=None, n=n, holder=holder):
                r = orig(self, out, pipe, gt, alive=alive)
                p = holder["p"]
                txy = gt._sim["target_p"][:, :2].double()
                ij = torch.floor((txy + p.arena_half) / p.cell).long().clamp(0, p.nh - 1)
                occ = p._last_occ[torch.arange(p.N), ij[:, 0] * p.nh + ij[:, 1]]
                n[0] += int((occ & alive).sum())
                n[1] += int(alive.sum())
                return r
            TE.PrivilegedTeacher.act = act
            try:
                run(bench_cfg(), 150, factory=factory)
            finally:
                TE.PrivilegedTeacher.act = orig
            counts[rule] = n + [int(holder["p"]._last_occ.sum())]
        self.assertGreater(counts["any"][0], 0)                   # control: the legacy rule refutes the target cell
        self.assertEqual(counts["persistent"][0], 0)
        self.assertGreater(counts["persistent"][1], 100)
        # This moving-viewpoint bench supplies no continuous static hit run at the
        # final step after conservative expiry. Static acceptance is tested with
        # controlled uninterrupted measured returns in TestEpisodeState.
        self.assertEqual(counts["persistent"][2], 0)

    def test_window_geometry_has_no_mass_outside(self):
        holder, factory = self.provider("window", obs_mode="per_step")
        run(bench_cfg(), 12, factory=factory)
        p = holder["p"]
        self.assertAlmostEqual(p.frame_s, 0.25)
        g = p.prob_t.view(2, 40, 40)
        self.assertEqual(float(g[:, :5].sum() + g[:, 35:].sum() + g[:, :, :5].sum() + g[:, :, 35:].sum()), 0.0)
        self.assertTrue(torch.allclose(g.sum((1, 2)), torch.ones(2), atol=1e-5))
        self.assertEqual(p.stats["observes"], 2 * 12 - 0 * 1)          # per step: one null update per env and step

    def test_m2_reinit_on_research_entry_replays_misses(self):
        holder, factory = self.provider()
        model_log = {}
        orig_update = NB.NMFSearchBelief.update

        def update(self, out, pipe, active=None):
            k = self._k
            if k == 5:            # a detection with an active track at step 5 (seed), RE_SEARCH entry at step 12
                pipe.track.x[0, :2] = torch.tensor([4.0, -3.0])
                pipe.track.x[0, 3:5] = torch.tensor([1.2, 0.3])
                pipe.track.active[0] = True
                out.det_valid[0] = True
            if k == 12:
                pipe.modes.mode[0] = PA.RE_SEARCH
                pipe.modes.entered[0] = True
            r = orig_update(self, out, pipe, active)
            model_log["log"] = self.model.log
            return r
        NB.NMFSearchBelief.update = update
        try:
            run(bench_cfg(), 14, factory=factory)
        finally:
            NB.NMFSearchBelief.update = orig_update
        p = holder["p"]
        self.assertEqual(p.stats["m2_inits"], 1)
        self.assertEqual(p.stats["replayed_steps"], 6)                 # steps 6..11 (no detection) since step 5
        tr = [e for e in model_log["log"] if e[0] == "track"]
        self.assertEqual(len(tr), 1)
        self.assertTrue(np.allclose(tr[0][1], (4.0 * 0.75, -3.0 * 0.75), atol=1e-5))    # 40 m -> 30 m NMF frame
        self.assertTrue(np.allclose(tr[0][2], (1.2, 0.3), atol=1e-5))                   # velocity unchanged
        self.assertAlmostEqual(tr[0][3], 0.5)                                            # trained seed sigma



def fixture_cfg(**kw):
    return NB.NMFBeliefConfig(allow_synthetic_fixture=True,
                            dev_compatibility_override="unit synthetic fixture; NOT_QUALIFIED", **kw)


def fixture_pipe(n=2, half=20., dt=.1, cell=1.):
    bc = B.BeliefConfig(half_extent_m=half, cell_m=cell)
    belief = B.PresenceBelief(n, bc)
    belief.last_seen = torch.zeros(n, belief.n ** 2, dtype=torch.bool)
    pipe = NS(device=torch.device("cpu"), cfg=NS(belief_cfg=bc, arena_half_m=half, dt=dt),
              occl=NS(h=half, c=cell, n=int(2 * half / cell), rmax=10., zb=(.5, 2.5)),
              track=NS(active=torch.zeros(n, dtype=torch.bool), x=torch.zeros(n, 6)),
              modes=NS(mode=torch.full((n,), PA.SEARCH), entered=torch.zeros(n, dtype=torch.bool)),
              belief=belief, dirs_C=torch.tensor([[0., 0., 1.]]), cam=None)
    out = NS(p_est=torch.zeros(n, 3), origin_est=torch.tensor([[0.,0.,1.5]]).repeat(n,1),
             dirs=torch.tensor([[[1.,0.,0.]]]).repeat(n,1,1), R_est=torch.eye(3).repeat(n,1,1),
             rng=torch.ones(n,1), valid=torch.ones(n,1,dtype=torch.bool),
             dyn=torch.zeros(n,1,dtype=torch.bool), det_valid=torch.zeros(n,dtype=torch.bool),
             extras={"depth_hw": (1,1)})
    return pipe, out


def fixture_provider(n=2, **kw):
    pipe, out = fixture_pipe(n)
    p = NB.NMFSearchBelief(n, pipe, FakeNMF(), fixture_cfg(**kw))
    p.seen_grid.seen_cells = lambda *a, **k: torch.zeros(n,p.nh*p.nh,dtype=torch.bool)
    return p, pipe, out


class TestReadinessAndCompatibility(unittest.TestCase):
    def test_on_refuses_untrained_and_fixture_explicitly_accepts(self):
        pipe, _ = fixture_pipe()
        with self.assertRaisesRegex(ValueError, "validated checkpoint"):
            NB.NMFSearchBelief(2, pipe, FakeNMF())
        forged = torch.nn.Linear(1,1)
        forged.nmf_receipt = dict(status="VALIDATED",contract=NB.WM0_CONTRACT)
        with self.assertRaisesRegex(ValueError, "validated checkpoint"):
            NB.NMFSearchBelief(2, pipe, forged)
        with self.assertRaisesRegex(ValueError, "checkpoint required"):
            NB.load_nmf("missing", "missing")
        p = NB.NMFSearchBelief(2, pipe, FakeNMF(), fixture_cfg())
        self.assertFalse(p.learned_qualified)
        self.assertEqual(p.compatibility["scope"], "DEV_NOT_QUALIFIED")

    def test_compatible_fixture_accepts_and_mismatch_controls_reject(self):
        pipe, _ = fixture_pipe(half=15., dt=.25, cell=.5)
        pipe.nmf_input_contract = dict(NB.WM0_CONTRACT)
        cfg = NB.NMFBeliefConfig(allow_synthetic_fixture=True)
        accepted = 0
        for geom in NB.GEOMETRIES:
            p = NB.NMFSearchBelief(2, pipe, FakeNMF(), replace(cfg, geometry=geom))
            self.assertEqual(p.compatibility["mismatches"], [])
            self.assertFalse(p.learned_qualified)
            accepted += 1
        rejected = 0
        for half,dt,cell in ((20.,.1,1.), (15.,.1,.5), (15.,.25,1.)):
            bad, _ = fixture_pipe(half=half,dt=dt,cell=cell)
            bad.nmf_input_contract = dict(NB.WM0_CONTRACT)
            with self.assertRaisesRegex(ValueError, "unvalidated NMF transfer"):
                NB.NMFSearchBelief(2,bad,FakeNMF(),cfg)
            rejected += 1
        for key,value in (("p_detect",.5),("det_range_m",8.)):
            original = pipe.cfg.belief_cfg
            pipe.cfg.belief_cfg = replace(original,**{key:value})
            with self.assertRaisesRegex(ValueError,"unvalidated NMF transfer"):
                NB.NMFSearchBelief(2,pipe,FakeNMF(),cfg)
            pipe.cfg.belief_cfg = original
            rejected += 1
        pipe.occl.rmax = 8.
        with self.assertRaisesRegex(ValueError,"unvalidated NMF transfer"):
            NB.NMFSearchBelief(2,pipe,FakeNMF(),cfg)
        pipe.occl.rmax = 10.
        pipe.nmf_input_contract = dict(NB.WM0_CONTRACT, sensor="rgbd_noisy")
        with self.assertRaisesRegex(ValueError, "unvalidated NMF transfer"):
            NB.NMFSearchBelief(2,pipe,FakeNMF(),cfg)
        self.assertGreater(accepted,0)
        self.assertGreater(rejected,0)
        for geometry in NB.GEOMETRIES:
            bench,_ = fixture_pipe()
            with self.assertRaisesRegex(ValueError,"unvalidated NMF transfer"):
                NB.NMFSearchBelief(2,bench,FakeNMF(),replace(cfg, geometry=geometry))
            p = NB.NMFSearchBelief(2,bench,FakeNMF(),fixture_cfg(geometry=geometry))
            self.assertGreater(len(p.compatibility["mismatches"]),0)
            self.assertIn("NOT_QUALIFIED",p.compatibility["scope"])

    def test_numeric_and_dt_bounds(self):
        for key,value in (("native_mix",float("nan")),("occ_persist_s",float("inf")),
                          ("track_sigma_nmf",0.),("replay_max_steps",0)):
            with self.assertRaises(ValueError):
                NB.NMFBeliefConfig(**{key:value}).validate()
        for dt in (0.,float("nan"),.5):
            pipe,_ = fixture_pipe(dt=dt)
            with self.assertRaises(ValueError):
                NB.NMFSearchBelief(2,pipe,FakeNMF(),fixture_cfg())


class TestEpisodeState(unittest.TestCase):
    def test_persistence_static_accept_gap_revisit_reject_and_expire(self):
        p,pipe,out = fixture_provider(n=1)
        seen = torch.zeros(1,p.nh*p.nh,dtype=torch.bool)
        for t in np.arange(0.,1.21,.1):
            occ = p._occupancy(out,pipe,seen,float(t))
        self.assertGreater(int(occ.sum()),0)  # static continuously sampled control
        out.valid[:] = False
        self.assertEqual(int(p._occupancy(out,pipe,seen,1.3).sum()),0)
        self.assertTrue(torch.isinf(p.hit_first).all())
        out.valid[:] = True
        self.assertEqual(int(p._occupancy(out,pipe,seen,3.).sum()),0)
        p.reset([0])
        self.assertEqual(int(p._occupancy(out,pipe,seen,0.).sum()),0)
        out.valid[:] = False
        self.assertEqual(int(p._occupancy(out,pipe,seen,.6).sum()),0)
        out.valid[:] = True
        self.assertEqual(int(p._occupancy(out,pipe,seen,1.2).sum()),0)

    def test_partial_reset_matches_fresh_and_untouched_twin(self):
        p,pipe,out = fixture_provider()
        twin,tpipe,tout = fixture_provider()
        fresh,fpipe,fout = fixture_provider()
        for _ in range(3):
            p.update(out,pipe); twin.update(tout,tpipe)
        p.snap_xy[0] = 9.; p.snap_v[0] = 2.
        p.free_ever[0] = True; p.union[0] = True; p.snap_new[0] = True
        p.hit_first[0] = 0.; p.hit_last[0] = .2; p._last_occ[0] = True
        p.last_seen[0] = True; p.replay_overflow[0] = True
        p.buf[0] = [(torch.ones(p.nh*p.nh,dtype=torch.bool), True)]
        p.reset([0])
        for name in ("prob_t","last_seen","snap_xy","snap_v","steps","_last_occ","union"):
            self.assertEqual(int(torch.count_nonzero(getattr(p,name)[0])),0,name)
        with self.assertRaises(RuntimeError): p.prob()
        for _ in range(5):
            p.update(out,pipe); twin.update(tout,tpipe); fresh.update(fout,fpipe)
            self.assertTrue(torch.equal(p.prob()[0],fresh.prob()[0]))
            self.assertTrue(torch.equal(p.prob()[1],twin.prob()[1]))
            self.assertEqual(int(p.steps[0]),int(fresh.steps[0]))
            self.assertEqual(int(p.steps[1]),int(twin.steps[1]))
            for name in ("free_ever","union","hit_first","hit_last","last_seen"):
                self.assertTrue(torch.equal(getattr(p,name)[0],getattr(fresh,name)[0]),name)
                self.assertTrue(torch.equal(getattr(p,name)[1],getattr(twin,name)[1]),name)

    def test_inactive_is_frozen_and_resumes_own_phase(self):
        p,pipe,out = fixture_provider()
        p.update(out,pipe)
        names=("steps","free_ever","union","hit_first","hit_last","prob_t","last_seen",
               "snap_xy","snap_v","snap_new","_last_occ","replay_overflow","valid_output")
        snap={name:getattr(p,name)[0].clone() for name in names}
        state=p.st[0]
        out.det_valid[0]=True;pipe.track.active[0]=True;pipe.track.x[0]=8.
        for _ in range(4): p.update(out,pipe,torch.tensor([False,True]))
        for name in names: self.assertTrue(torch.equal(getattr(p,name)[0],snap[name]),name)
        self.assertIs(p.st[0],state)
        self.assertEqual(int(p.steps[1]),5)
        self.assertEqual(p.stats["inactive_frozen_env_steps"],4)
        out.det_valid[:]=False
        p.update(out,pipe)
        self.assertEqual(int(p.steps[0]),2)
        pipe.cfg.dt=.2
        with self.assertRaisesRegex(ValueError,"changing dt"): p.update(out,pipe)

    def test_m2_replay_overflow_is_explicit_and_new_detection_recovers(self):
        p,pipe,out = fixture_provider(n=1,replay_max_steps=2)
        pipe.track.active[:]=True;out.det_valid[:]=True
        p.update(out,pipe)
        out.det_valid[:]=False
        for _ in range(3):p.update(out,pipe)
        self.assertTrue(bool(p.replay_overflow[0]))
        self.assertEqual(p.buf[0],[])
        pipe.modes.mode[:]=PA.RE_SEARCH;pipe.modes.entered[:]=True
        with self.assertRaisesRegex(RuntimeError,"replay overflow"):p.update(out,pipe)
        out.det_valid[:]=True
        p.update(out,pipe)
        self.assertFalse(bool(p.replay_overflow[0]))
        self.assertGreater(p.stats["m2_inits"],0)


class TestCheckpointFixtures(unittest.TestCase):
    def test_synthetic_checkpoint_bindings_strictness_and_containment(self):
        # A tiny isolated module tree, never the real untrained source/cohort.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); src=root/"src"; wm=root/"wm"
            for base in (src,wm): (base/"motar_vnext/wm").mkdir(parents=True)
            (wm/"motar_vnext/wm/__init__.py").write_text("")
            (wm/"motar_vnext/wm/sensing.py").write_text("UNK,FREE,OCC=0,1,2\n")
            (src/"motar_vnext/wm/nmf").mkdir()
            (src/"motar_vnext/wm/nmf/__init__.py").write_text("")
            (src/"motar_vnext/wm/nmf/model.py").write_text(
                "import torch\nN,CELL,DT,HALF=60,.5,.25,15.\n"
                "def build(arm): return torch.nn.Linear(1,1)\n")
            checkpoint=root/"fixture.pt"; provenance=root/"receipt.json"
            torch.save(dict(weight=torch.ones(1,1),bias=torch.zeros(1)),checkpoint)
            receipt=dict(status="VALIDATED",arm="hyb",checkpoint_sha256=NB._sha(checkpoint),
                         sources=NB.source_manifest(src,wm),contract=NB.WM0_CONTRACT,
                         **{k:"synthetic binding fixture NOT_QUALIFIED" for k in
                            ("training","generator","sensor","grid","validation")})
            provenance.write_text(json.dumps(receipt))
            code=r"""
import sys,torch,json
from pathlib import Path
from motar_vnext.imitation import nmf_belief as NB
src,wm,ck,pr=map(Path,sys.argv[1:])
kwargs=dict(checkpoint=ck,checkpoint_sha256=NB._sha(ck),provenance=pr,provenance_sha256=NB._sha(pr))
m=NB.load_nmf(src,wm,**kwargs)
assert m.nmf_receipt['status']=='VALIDATED'
assert torch.equal(m.weight,torch.ones(1,1))
assert m.nmf_receipt['loaded_state_sha256']==NB._state_sha(m.state_dict())
accepted=1; rejected=0
for change in (dict(checkpoint_sha256='bad'),dict(provenance_sha256='bad')):
    try:NB.load_nmf(src,wm,**dict(kwargs,**change))
    except ValueError:rejected+=1
    else:raise AssertionError('digest accepted')
original=pr.read_text()
for key in ('training','generator','sensor','grid','validation','sources','contract','arm','status'):
    rec=json.loads(original);rec.pop(key);pr.write_text(json.dumps(rec))
    try:NB.load_nmf(src,wm,**dict(kwargs,provenance_sha256=NB._sha(pr)))
    except ValueError:rejected+=1
    else:raise AssertionError('missing provenance accepted: '+key)
pr.write_text(original)
for state in (dict(weight=torch.full((1,1),float('nan')),bias=torch.zeros(1)),dict(weight=torch.ones(2,2))):
    torch.save(state,ck);rec=json.loads(original);rec['checkpoint_sha256']=NB._sha(ck);pr.write_text(json.dumps(rec))
    try:NB.load_nmf(src,wm,checkpoint=ck,checkpoint_sha256=NB._sha(ck),provenance=pr,provenance_sha256=NB._sha(pr))
    except (ValueError,RuntimeError):rejected+=1
    else:raise AssertionError('invalid weights accepted')
# Adjacent prefix directory must fail even when spelling begins with root.
assert not NB._contained(Path(str(src)+'_evil')/'model.py',[src])
# Redirect an already-imported helper to adjacent path: containment rejection.
import motar_vnext.wm.sensing as se
old=se.__file__;se.__file__=str(Path(str(src)+'_evil')/'sensing.py')
try:NB.load_nmf(src,wm,allow_untrained_synthetic_fixture=True)
except RuntimeError:rejected+=1
else:raise AssertionError('prefix escape accepted')
se.__file__=old
m=NB.load_nmf(src,wm,allow_untrained_synthetic_fixture=True)
assert m.nmf_receipt['status']=='SYNTHETIC_UNTRAINED_NOT_QUALIFIED'
accepted+=1
# The original reviewed source manifest cannot accept changed source bytes.
torch.save(dict(weight=torch.ones(1,1),bias=torch.zeros(1)),ck)
rec=json.loads(original);rec['checkpoint_sha256']=NB._sha(ck);pr.write_text(json.dumps(rec))
kwargs=dict(kwargs,checkpoint_sha256=NB._sha(ck),provenance_sha256=NB._sha(pr))
(src/'motar_vnext/wm/nmf/model.py').write_text((src/'motar_vnext/wm/nmf/model.py').read_text()+'# mutation\n')
try:NB.load_nmf(src,wm,**kwargs)
except ValueError as error:
    assert 'provenance' in str(error),str(error)
    rejected+=1
else:raise AssertionError('source mutation accepted')
assert accepted>0 and rejected>=14
print(json.dumps(dict(accepted=accepted,rejected=rejected,scope='SYNTHETIC_FIXTURE_NOT_QUALIFIED')))
"""
            env=dict(os.environ,PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE="1",CUDA_VISIBLE_DEVICES="")
            result=subprocess.run([sys.executable,"-c",code,str(src),str(wm),str(checkpoint),str(provenance)],
                                  env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn("SYNTHETIC_FIXTURE_NOT_QUALIFIED",result.stdout)


if __name__ == "__main__":
    torch.set_num_threads(1)
    unittest.main()
