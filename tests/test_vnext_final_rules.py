"""Opt-in FINAL rule refinements of 2026-12-08 (DEV rule A/B ~/motar_tmp/vnext_watch_k24_rule_ab_20261208): planner_a
final_clip_grace_frames / final_exit_keepout_ramp_s (module docstring "Opt-in FINAL refinements") and safety_filter
(c) FilterInputs.target_keepout_frac / (d) target_escape_known_first (module docstring "Opt-in refinements"). Pure torch,
CPU.

Every negative check has a positive control (AGENTS.md "checks must be non-vacuous"):
- OFF identity: with the new fields at their defaults, ModeMachine traces (mode, mode_since, confirmed, latched, entered)
  over a random drive that reaches FINAL, aborts on clipped boxes, RECOVER and SCAN equal those of the planner_a.py of
  the base commit 04a0b74a, loaded from git; R6 / R4 / R5 filter outputs equal the base safety_filter.py on the cases of
  test_vnext_safety_fixes, with and without target_escape_priority; positive control: each option changes the same
  trace / digest;
- clip grace: native FINAL aborts on the first clipped frame, grace 5 on the fifth consecutive one; a clean frame
  restarts the count; FINAL entry with a clipped box is refused with grace on (positive control: a clean box enters);
- keep-out ramp: keepout_frac is None by default; with 3 s it is 0 at a FINAL exit, rises linearly, is 1 after 3 s, in
  FINAL, in SEARCH and after reset; frac 1 reproduces the native filter output and frac 0 the 0.52 m radius;
- known-first: in a map observed only to one side, (b) picks the largest-separation escape (into unknown space) and
  (d) an admitted escape whose rollout stays out of unknown space (checked by an independent slab computation); the
  admitted set is unchanged; with every escape entering unknown space, without (b) or with R6_ORACLE the output equals
  (b)'s;
- wiring: pipeline.command hands ModeMachine.keepout_frac to F (None when off); the batched pipeline does the same.
"""
from __future__ import annotations

import importlib.util
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS = pathlib.Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from motar_vnext import bench as BN             # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
import test_vnext_safety_fixes as SFX           # noqa: E402

BASE_SHA = "04a0b74a91abd5f8f4dd66f99c038c38157f1c7c"
GRACE = dict(final_clip_grace_frames=5)
RAMP = dict(final_exit_keepout_ramp_s=3.0)


def base_module(rel: str, name: str):
    """motar_vnext/<rel> of the base commit, loaded from git under a private name (None when git cannot show it)."""
    try:
        src = subprocess.check_output(["git", "show", BASE_SHA + ":motar_vnext/" + rel], cwd=ROOT,
                                      stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError):
        return None
    tmp = tempfile.NamedTemporaryFile("wb", suffix="_" + rel, delete=False)
    tmp.write(src)
    tmp.close()
    spec = importlib.util.spec_from_file_location(name, tmp.name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                       # dataclasses resolves the module by name
    try:
        spec.loader.exec_module(mod)
    finally:
        pathlib.Path(tmp.name).unlink()
    return mod


# ---- ModeMachine drives ---------------------------------------------------------------------------------------------
def random_drive(N=96, T=420, seed=7):
    """Per-step ModeMachine.update inputs: detection / clipping rates differ per env so that FINAL is entered and left on
    clipped boxes, lost detections and (with RECOVER) NO_FEASIBLE; the track sits 1.2-3.5 m away and moves."""
    g = torch.Generator().manual_seed(seed)
    p_det = torch.tensor([0.97, 0.9, 0.6])[torch.arange(N) % 3]
    p_clip = torch.tensor([0.0, 0.04, 0.15, 0.4])[torch.arange(N) % 4]
    p_nf = torch.tensor([0.0, 0.0, 0.3])[torch.arange(N) % 3]
    rng = 1.2 + 2.3 * torch.rand(N, generator=g)
    bearing = 2 * math.pi * torch.rand(N, generator=g)
    yaw = torch.zeros(N)
    steps = []
    for k in range(T):
        rng = (rng + 0.05 * torch.randn(N, generator=g)).clamp(0.5, 4.0)
        bearing = bearing + 0.05 * torch.randn(N, generator=g)
        p_est = torch.stack([0.01 * k * torch.ones(N), torch.zeros(N), 1.5 * torch.ones(N)], -1)
        track_p = p_est + torch.stack([rng * torch.cos(bearing), rng * torch.sin(bearing), torch.zeros(N)], -1)
        det = torch.rand(N, generator=g) < p_det
        clip = det & (torch.rand(N, generator=g) < p_clip)
        yaw = yaw + 0.15
        steps.append(dict(t=round(0.1 * k, 6), det_now=det, clipped=clip, track_active=torch.ones(N, dtype=torch.bool),
                          track_p=track_p, track_v=0.8 * torch.randn(N, 3, generator=g) * torch.tensor([1.0, 1.0, 0.0]),
                          p_est=p_est, no_feasible=torch.rand(N, generator=g) < p_nf,
                          filter_clear=torch.rand(N, generator=g) < 0.7, yaw=torch.remainder(yaw, 2 * math.pi)))
    return steps


def run_modes(mod, cfg, steps, N):
    mm = mod.ModeMachine(N, cfg)
    mm.reset(torch.arange(N), 0.0)
    out = []
    for s in steps:
        r = mm.update(s["t"], det_now=s["det_now"], clipped=s["clipped"], track_active=s["track_active"],
                      track_p=s["track_p"], track_v=s["track_v"], p_est=s["p_est"], no_feasible=s["no_feasible"],
                      filter_clear=s["filter_clear"], yaw=s["yaw"])
        out.append((mm.mode.clone(), mm.mode_since.clone(), mm.confirmed.clone(), mm.latched.clone(),
                    mm.entered.clone(), r["confirmed"].clone(), r["since_det"].clone()))
    return mm, out


def traces_equal(a, b):
    return all(all(torch.equal(x, y) for x, y in zip(ra, rb)) for ra, rb in zip(a, b))


PLANNER_VARIANTS = (dict(), dict(scan_enable=True), dict(recover_enable=True, abort_on_no_feasible=True),
                    dict(recover_enable=True, scan_enable=True, scan_after_recover=True))


class PlannerOffIdentityTest(unittest.TestCase):
    def test_defaults_equal_base_commit(self):
        base = base_module("planner_a.py", "_vnext_pa_base_04a0b74a")
        if base is None:
            self.skipTest("git object %s not available" % BASE_SHA)
        N = 96
        steps = random_drive(N)
        for kw in PLANNER_VARIANTS:
            mm_new, new = run_modes(PA, PA.PlannerConfig(**kw), steps, N)
            _, old = run_modes(base, base.PlannerConfig(**kw), steps, N)
            self.assertTrue(traces_equal(new, old), msg=str(kw))
            self.assertIsNone(mm_new.keepout_frac)
            modes = torch.stack([o[0] for o in new])
            # non-vacuous: FINAL is entered, and left to OBSERVE, in many envs
            fin = modes == PA.FINAL
            self.assertGreater(int(fin.any(0).sum()), 10, msg=str(kw))
            left = (modes[:-1] == PA.FINAL) & (modes[1:] == PA.OBSERVE)
            self.assertGreater(int(left.sum()), 20, msg=str(kw))
            if kw.get("recover_enable"):
                self.assertGreater(int((modes == PA.RECOVER).sum()), 0, msg=str(kw))
            if kw.get("scan_enable"):
                self.assertGreater(int((modes == PA.SCAN).sum()), 0, msg=str(kw))
            # positive controls: each option changes the same drive
            _, g = run_modes(PA, PA.PlannerConfig(**kw, **GRACE), steps, N)
            self.assertFalse(traces_equal(g, old), msg=str(kw))
            mm_r, r = run_modes(PA, PA.PlannerConfig(**kw, **RAMP), steps, N)
            self.assertTrue(traces_equal(r, old), msg=str(kw))          # the ramp changes no mode, only F's radius
            self.assertIsNotNone(mm_r.keepout_frac)

    def test_grace_one_is_native(self):
        N = 96
        steps = random_drive(N, T=200, seed=11)
        _, a = run_modes(PA, PA.PlannerConfig(), steps, N)
        _, b = run_modes(PA, PA.PlannerConfig(final_clip_grace_frames=1), steps, N)
        self.assertTrue(traces_equal(a, b))


# ---- scripted single-env drive --------------------------------------------------------------------------------------
class Scripted:
    """One env held 2 m from a static track with a detection every frame; clip pattern chosen per step."""

    def __init__(self, **kw):
        self.mm = PA.ModeMachine(1, PA.PlannerConfig(**kw))
        self.mm.reset(torch.arange(1), 0.0)
        self.k = 0

    def step(self, clipped=False, det=True):
        t = round(0.1 * self.k, 6)
        self.k += 1
        one = torch.ones(1, dtype=torch.bool)
        self.mm.update(t, det_now=one & det, clipped=one & clipped & det, track_active=one,
                       track_p=torch.tensor([[2.0, 0.0, 1.5]]), track_v=torch.zeros(1, 3),
                       p_est=torch.tensor([[0.0, 0.0, 1.5]]), yaw=torch.zeros(1))
        return int(self.mm.mode[0])

    def to_final(self):
        for _ in range(80):
            if self.step() == PA.FINAL:
                return
        raise AssertionError("FINAL not reached")


class ClipGraceTest(unittest.TestCase):
    def test_native_aborts_on_first_clipped_frame(self):
        s = Scripted()
        s.to_final()
        self.assertEqual(s.step(clipped=True), PA.OBSERVE)

    def test_grace_aborts_on_fifth_consecutive_clipped_frame(self):
        s = Scripted(**GRACE)
        s.to_final()
        for i in range(4):
            self.assertEqual(s.step(clipped=True), PA.FINAL, msg=i)
        self.assertEqual(int(s.mm.clip_abort_deferred[0]), 4)
        self.assertEqual(s.step(clipped=True), PA.OBSERVE)

    def test_clean_frame_restarts_the_count(self):
        s = Scripted(**GRACE)
        s.to_final()
        for _ in range(4):
            self.assertEqual(s.step(clipped=True), PA.FINAL)
        self.assertEqual(s.step(clipped=False), PA.FINAL)
        for _ in range(4):
            self.assertEqual(s.step(clipped=True), PA.FINAL)
        self.assertEqual(s.step(clipped=True), PA.OBSERVE)

    def test_lost_detection_still_aborts(self):
        s = Scripted(**GRACE)
        s.to_final()
        modes = [s.step(det=False) for _ in range(5)]
        self.assertIn(PA.OBSERVE, modes)

    def test_entry_stays_strict(self):
        clipped_run = Scripted(**GRACE)
        clean_run = Scripted(**GRACE)
        # 3 s dwell in OBSERVE with clipped boxes throughout: no FINAL entry while the box is clipped
        modes = [clipped_run.step(clipped=(k >= 3)) for k in range(60)]
        self.assertIn(PA.OBSERVE, modes)
        self.assertNotIn(PA.FINAL, modes)
        self.assertEqual(clipped_run.step(clipped=False), PA.FINAL)     # first clean frame enters
        clean = [clean_run.step() for _ in range(60)]                   # positive control
        self.assertIn(PA.FINAL, clean)


class KeepoutRampTest(unittest.TestCase):
    def test_off_by_default(self):
        s = Scripted()
        s.to_final()
        s.step(clipped=True)
        self.assertIsNone(s.mm.keepout_frac)

    def test_ramp_after_final_exit(self):
        s = Scripted(**RAMP)
        s.step()
        self.assertEqual(float(s.mm.keepout_frac[0]), 1.0)              # never in FINAL: full radius
        s.to_final()
        self.assertEqual(float(s.mm.keepout_frac[0]), 1.0)              # in FINAL F uses final_keepout_m anyway
        self.assertEqual(s.step(clipped=True), PA.OBSERVE)
        self.assertEqual(float(s.mm.keepout_frac[0]), 0.0)              # exit step
        fr = []
        for _ in range(35):
            s.step(det=True, clipped=True)                              # clipped: stays in OBSERVE
            fr.append(float(s.mm.keepout_frac[0]))
        self.assertAlmostEqual(fr[0], 0.1 / 3.0, places=5)
        self.assertAlmostEqual(fr[14], 1.5 / 3.0, places=5)
        self.assertTrue(all(b >= a for a, b in zip(fr, fr[1:])))
        self.assertEqual(fr[-1], 1.0)
        self.assertEqual(sum(f < 1.0 for f in fr), 29)                  # 0.1 .. 2.9 s after the exit

    def test_search_and_reset_restore_full_radius(self):
        s = Scripted(**RAMP)
        s.to_final()
        s.step(clipped=True)
        modes = [s.step(det=False) for _ in range(12)]                  # lost > 1 s: OBSERVE -> RE_SEARCH
        self.assertIn(PA.RE_SEARCH, modes)
        self.assertEqual(float(s.mm.keepout_frac[0]), 1.0)
        s2 = Scripted(**RAMP)
        s2.to_final()
        s2.step(clipped=True)
        self.assertEqual(float(s2.mm.keepout_frac[0]), 0.0)
        s2.mm.reset(torch.arange(1), 0.0)
        self.assertEqual(float(s2.mm.keepout_frac[0]), 1.0)
        self.assertEqual(float(s2.mm.final_exit_t[0]), -float("inf"))

    def test_time_rebase_keeps_the_ramp(self):
        s = Scripted(**RAMP)
        s.to_final()
        s.step(clipped=True)
        s.step(clipped=True)
        t_exit = float(s.mm.final_exit_t[0])
        s.mm.shift_time(100.0)
        self.assertAlmostEqual(float(s.mm.final_exit_t[0]), t_exit - 100.0, places=4)


# ---- filter ---------------------------------------------------------------------------------------------------------
def filter_cases():
    """test_vnext_safety_fixes.cases() plus a target-keep-out set; (cfg, inputs) at default fields."""
    return SFX.cases()


class FilterOffIdentityTest(unittest.TestCase):
    def test_defaults_equal_base_commit(self):
        base = base_module("safety_filter.py", "_vnext_sf_base_04a0b74a")
        if base is None:
            self.skipTest("git object %s not available" % BASE_SHA)
        items = filter_cases()
        self.assertGreater(len(items), 60)
        for flags in (dict(), dict(target_escape_priority=True), dict(brake_model="first_order")):
            d_new = SFX.digest(SF.apply, items, **flags)
            self.assertEqual(d_new, SFX.digest(base.apply, items, **flags), msg=str(flags))
            for fc, x in items:
                v_new, i_new = SF.apply(replace(fc, **flags), x)
                v_old, i_old = base.apply(replace(fc, **flags), x)
                self.assertTrue(torch.equal(v_new, v_old))
                if "r6" in i_new:
                    self.assertEqual(set(i_new["r6"]), set(i_old["r6"]))    # no new detail keys when OFF
        # positive controls on the same cases: (d) with (b) and (c) at frac 0 change the digest
        kf = list(items) + [known_first_case()]
        self.assertNotEqual(SFX.digest(SF.apply, kf, target_escape_priority=True, target_escape_known_first=True),
                            SFX.digest(SF.apply, kf, target_escape_priority=True))
        zero = [(fc, replace(x, target_keepout_frac=torch.zeros(x.p.shape[0]))) for fc, x in items]
        self.assertNotEqual(SFX.digest(SF.apply, zero), SFX.digest(SF.apply, items))


def ramp_case(frac=None, d_min=2.0):
    m, p = SFX.cold_map([SFX.FAR], [0.0, math.pi])
    x = SFX.target_inputs(m, p, tv=(0.0, 0.0, 0.0), tp=(1.8, 0.0, 1.5), fin=False, v_des=(0.6, 0.0, 0.0))
    x.target_keepout_frac = frac
    return SF.FilterConfig(**{**SFX.KO, "d_min_target_m": d_min}), x


class RampFilterTest(unittest.TestCase):
    def test_frac_one_is_native_and_zero_is_the_final_radius(self):
        fc, x_none = ramp_case(None)
        v_none, i_none = SF.apply(fc, x_none)
        _, x_one = ramp_case(torch.ones(1))
        v_one, i_one = SF.apply(fc, x_one)
        self.assertTrue(torch.equal(v_none, v_one))
        self.assertTrue(torch.equal(i_none["reason"], i_one["reason"]))
        _, x_zero = ramp_case(torch.zeros(1))
        v_zero, i_zero = SF.apply(fc, x_zero)
        fc_small, x_small = ramp_case(None, d_min=fc.final_keepout_m)
        v_small, i_small = SF.apply(fc_small, x_small)
        self.assertTrue(torch.equal(v_zero, v_small))
        self.assertTrue(torch.equal(i_zero["reason"], i_small["reason"]))
        # positive control: the radius matters here (a static track 1.8 m ahead: inside 2.0 m every candidate is
        # blocked, NO_FEASIBLE; with 0.52 m the brake is feasible)
        self.assertEqual(int(i_none["reason"][0]), SF.REASON_NO_FEASIBLE)
        self.assertEqual(int(i_zero["reason"][0]), SF.REASON_BRAKE)

    def test_ramp_ignored_in_final(self):
        fc, x = ramp_case(torch.zeros(1))
        x.final_approach = torch.ones(1, dtype=torch.bool)
        _, x2 = ramp_case(None)
        x2.final_approach = torch.ones(1, dtype=torch.bool)
        self.assertTrue(torch.equal(SF.apply(fc, x)[0], SF.apply(fc, x2)[0]))


# ---- known-first ----------------------------------------------------------------------------------------------------
KF_YAWS = [math.pi / 2, 3 * math.pi / 4]       # observed to the left / left-behind only; target closes along -x


def known_first_case(yaws=KF_YAWS):
    m, p = SFX.cold_map([SFX.FAR], yaws)
    x = SFX.target_inputs(m, p, tv=(-1.2, 0.0, 0.0), fin=False, v_des=(0.0, 0.0, 0.0))
    return SF.FilterConfig(**SFX.KO), x


def escape_hold_known(cfg, x, cand_xy):
    """Independent check (the DEV wrapper's computation): does the escape-hold rollout of cand_xy [2] stay out of SOFT
    unknown space (voxel free-sphere shift as R6)?"""
    lat = cfg.latency_s
    pts = SF.rollout_points(x.p, x.v, cand_xy.view(1, 1, 2), replace(cfg, control_period_s=cfg.escape_hold_s),
                            latency_s=lat, yaw_rate=x.yaw_rate_cmd, inflight=SF.inflight_of(cfg, x, lat))
    lm = x.grid_map
    cap = float(cfg.soft_r_m)
    occ, unk = SF.band_slabs(lm, x.map_classes, x.p[:, 2], cfg.inflate_z_m)
    unk = unk & ~SF.body_cells(lm, x.p, cfg.free_sphere_r_m)
    allp = torch.cat([x.p[:, None, :], pts.reshape(1, -1, 3)], 1)
    _, d_u = SF.slab_distance([occ, unk], lm.origin, lm.cfg.voxel_m, allp[..., :2], cap, outside=(False, True))
    d_u = (d_u + (cap - d_u[:, 0]).clamp(min=0.0)[:, None]).clamp(max=cap)
    return bool((d_u[:, 1:] >= cap - 1e-6).all())


class KnownFirstTest(unittest.TestCase):
    def test_prefers_an_escape_that_stays_in_known_space(self):
        fc, x = known_first_case()
        on_b = replace(fc, target_escape_priority=True)
        v_b, i_b = SF.apply(on_b, x)
        v_d, i_d = SF.apply(replace(on_b, target_escape_known_first=True), x)
        self.assertEqual(int(i_b["reason"][0]), SF.REASON_ESCAPE)
        self.assertEqual(int(i_d["reason"][0]), SF.REASON_ESCAPE)
        self.assertFalse(torch.equal(v_b, v_d))
        self.assertTrue(bool(i_d["r6"]["target_escape_sel"][0]))
        self.assertTrue(torch.equal(i_b["r6"]["target_escape_ok"], i_d["r6"]["target_escape_ok"]))  # same admitted set
        self.assertFalse(escape_hold_known(on_b, x, v_b[0, :2]))     # (b): largest separation, into unknown space
        self.assertTrue(escape_hold_known(on_b, x, v_d[0, :2]))      # (d): stays in the observed sector
        # (d) keeps the largest separation among the known escapes: every other admitted known escape is not better
        cand = i_d["r6"]["candidates"][0]
        ok = i_d["r6"]["target_escape_ok"][0]
        known = [j for j in range(cand.shape[0]) if bool(ok[j]) and escape_hold_known(on_b, x, cand[j])]
        self.assertGreater(len(known), 1)
        self.assertGreater(int(ok.sum()), len(known))                 # some admitted escapes enter unknown space

    def test_no_known_escape_or_no_priority_is_unchanged(self):
        fc, x = known_first_case([0.0])                               # only the target side was observed
        on_b = replace(fc, target_escape_priority=True)
        v_b, i_b = SF.apply(on_b, x)
        v_d, _ = SF.apply(replace(on_b, target_escape_known_first=True), x)
        self.assertEqual(int(i_b["reason"][0]), SF.REASON_ESCAPE)     # an escape is chosen ...
        self.assertTrue(torch.equal(v_b, v_d))                       # ... and it is the same one
        fc2, x2 = known_first_case()
        v0, _ = SF.apply(fc2, x2)
        v1, _ = SF.apply(replace(fc2, target_escape_known_first=True), x2)   # (d) without (b): nothing to rank
        self.assertTrue(torch.equal(v0, v1))


# ---- wiring ---------------------------------------------------------------------------------------------------------
class WiringTest(unittest.TestCase):
    def _capture(self, planner_kw):
        seen = []

        def requester_hook(step, out, pipe, sim):
            if pipe.filter_hook is None:
                pipe.filter_hook = lambda fx, fc, vo, fi: seen.append((fx.target_keepout_frac, pipe.modes.keepout_frac))
            n = out.p_est.shape[0]
            return torch.zeros(n, 3), torch.zeros(n)
        cfg = BN.BenchConfig(num_envs=2, seed=5, planner_cfg=PA.PlannerConfig(**planner_kw))
        BN.run_batch(cfg, filter_level="R6", max_steps=6, requester_hook=requester_hook)
        return seen

    def test_pipeline_passes_keepout_frac(self):
        off = self._capture({})
        self.assertGreater(len(off), 0)
        self.assertTrue(all(a is None and b is None for a, b in off))
        on = self._capture(RAMP)
        self.assertGreater(len(on), 0)
        self.assertTrue(all(a is not None and a is b for a, b in on))

    def test_batched_pipeline_passes_keepout_frac(self):
        src = (ROOT / "motar_vnext" / "gpu_port.py").read_text()
        self.assertEqual(src.count("target_keepout_frac=self.modes.keepout_frac"), 1)
        src = (ROOT / "motar_vnext" / "pipeline.py").read_text()
        self.assertEqual(src.count("target_keepout_frac=self.modes.keepout_frac"), 1)


if __name__ == "__main__":
    unittest.main()
