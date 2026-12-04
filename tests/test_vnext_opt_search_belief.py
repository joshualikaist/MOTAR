"""Opt-in WM-0 `opt` SEARCH belief for the C1' teacher (imitation/opt_belief.py, DEV 2026-12-04); CPU only.

Self-contained: the WM-0 reference chain is outside the repository, so its parity check is an external script
(docs/evidence/vnext_2026-11-30/imitation_engineering/OPT_SEARCH_BELIEF_2026-12-04.json binds it). Here: mass
conservation and normalisation, null update, corner cutting, exact geodesic vs scipy Dijkstra, gating, the M1/M2
protocol on a fake pipeline, batching, reset/freeze, OFF identity, GT isolation. Every negative check has a positive
control with a non-zero count.
"""
import hashlib
import math
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS

import numpy as np
import torch

from motar_vnext import bench as BB, planner_a as PA, safety_filter as SF, belief as B
from motar_vnext.imitation import opt_belief as OB, privilege as PV, teacher as TE

DT = 0.1


def rand_grid(seed, n=24, dens=0.15):
    g = torch.Generator().manual_seed(seed)
    return torch.rand(n, n, generator=g) < dens


def scipy_geodesic(passable, src, cell):
    """WM-0 scenes.grid_graph + scipy Dijkstra, re-implemented here (8-connected, no corner cutting)."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    pas = passable.copy()
    pas[src] = True
    n0, n1 = pas.shape
    rows, cols, w = [], [], []
    for di, dj in OB.DIRS8:
        for i in range(n0):
            for j in range(n1):
                a, b = (i, j), (i + di, j + dj)
                if not (0 <= b[0] < n0 and 0 <= b[1] < n1) or not (pas[a] and pas[b]):
                    continue
                if di and dj and not (pas[i + di, j] and pas[i, j + dj]):
                    continue
                rows.append(i * n1 + j)
                cols.append(b[0] * n1 + b[1])
                w.append(cell * (math.sqrt(2) if di and dj else 1.0))
    G = csr_matrix((w, (rows, cols)), shape=(n0 * n1, n0 * n1))
    return dijkstra(G, indices=src[0] * n1 + src[1]).reshape(n0, n1)


class TestChainPrimitives(unittest.TestCase):
    def setUp(self):
        self.n = 24
        occ = rand_grid(0, self.n)
        self.free = (~occ).double()[None]
        self.pas = OB.pass_masks(self.free)
        self.mp = torch.tensor(OB.move_probs(1.25, DT, 0.5), dtype=torch.float64)
        b = torch.rand(1, 8, self.n, self.n, generator=torch.Generator().manual_seed(1), dtype=torch.float64)
        self.b = OB.normalise(b * self.free[:, None])

    def test_transport_conserves_mass_and_output_is_normalised(self):
        raw = OB.predict(self.b, self.pas, self.mp, DT / 1.5, renorm=False)
        self.assertLess(abs(float(raw.sum()) - 1.0), 1e-12)
        self.assertTrue(bool((raw >= 0).all()))
        # positive control: dropping the blocked-move deflection loses mass (blocked moves exist on this grid)
        mv = self.b * self.mp.view(1, 8, 1, 1)
        blk = mv - mv * self.pas
        self.assertGreater(float(blk.sum()), 1e-6)
        out = OB.predict(self.b, self.pas, self.mp, DT / 1.5)
        self.assertLess(abs(float(out.sum()) - 1.0), 1e-12)
        # mass moves: the transport is not the identity (non-vacuous)
        self.assertGreater(float((out - self.b).abs().max()), 1e-6)

    def test_no_mass_enters_occupied_cells(self):
        occ = self.free[0] == 0
        self.assertGreater(int(occ.sum()), 0)
        out = self.b
        for _ in range(20):
            out = OB.predict(out, self.pas, self.mp, DT / 1.5)
        self.assertEqual(float(out.sum(1)[0][occ].sum()), 0.0)
        # positive control: the same transport with every cell free does reach those cells
        free_all = torch.ones_like(self.free)
        out2 = self.b
        for _ in range(20):
            out2 = OB.predict(out2, OB.pass_masks(free_all), self.mp, DT / 1.5)
        self.assertGreater(float(out2.sum(1)[0][occ].sum()), 1e-6)

    def test_corner_cutting_blocked_and_free_diagonal_allowed(self):
        n = 5
        free = torch.ones(1, n, n, dtype=torch.float64)
        h = OB.DIRS8.index((1, 1))
        self.assertEqual(float(OB.pass_masks(free)[0, h, 2, 2]), 1.0)          # positive control
        free[0, 3, 2] = 0.0                                                    # orthogonal neighbour (i+1, j) occupied
        self.assertEqual(float(OB.pass_masks(free)[0, h, 2, 2]), 0.0)
        self.assertEqual(float(OB.pass_masks(free)[0, h, 4, 4]), 0.0)          # arena edge blocks

    def test_null_update(self):
        sf = rand_grid(5, self.n, 0.3)[None] & (self.free[0] > 0)[None]
        self.assertGreater(int(sf.sum()), 0)
        out = OB.null_update(self.b, sf, 0.85)
        ratio = out / self.b.clamp(min=1e-300)
        seen_r = ratio[0][:, sf[0]]
        unseen_r = ratio[0][:, ~sf[0] & (self.free[0] > 0)]
        # unseen cells keep their relative weight (one common factor), seen ones get (1 - p_d) of it
        self.assertLess(float((unseen_r - unseen_r.mean()).abs().max()), 1e-12)
        self.assertLess(float((seen_r / unseen_r.mean() - 0.15).abs().max()), 1e-12)
        self.assertLess(abs(float(out.sum()) - 1.0), 1e-12)
        # no seen cell: bit-identical (and the update above did change the belief)
        same = OB.null_update(self.b, torch.zeros_like(sf), 0.85)
        self.assertTrue(torch.equal(same, self.b))
        self.assertGreater(float((out - self.b).abs().max()), 1e-6)

    def test_track_seed_matches_wm0_formula(self):
        n, cell, half = 20, 0.5, 5.0
        xy, v = torch.tensor([[0.3, -1.2]], dtype=torch.float64), torch.tensor([[1.0, 0.1]], dtype=torch.float64)
        b = OB.track_seed(xy, v, n, cell, half, 0.5, 4.0)
        c = (np.arange(n) + 0.5) * cell - half
        gx, gy = np.meshgrid(c, c, indexing="ij")
        d2 = (gx - 0.3) ** 2 + (gy + 1.2) ** 2
        pos = np.where(d2 <= 1.5 ** 2, np.exp(-0.5 * d2 / 0.25), 0.0)
        hw = np.exp(4.0 * np.cos(np.array([math.atan2(dj, di) for di, dj in OB.DIRS8]) - math.atan2(0.1, 1.0)))
        ref = hw[:, None, None] * pos[None]
        ref /= ref.sum()
        self.assertLess(float(np.abs(b[0].numpy() - ref).max()), 1e-15)
        hb = b[0].sum((1, 2))
        self.assertEqual(int(hb.argmax()), OB.DIRS8.index((1, 0)))     # heading along +x dominates
        slow = OB.track_seed(xy, torch.tensor([[0.1, 0.0]], dtype=torch.float64), n, cell, half, 0.5, 4.0)
        self.assertLess(float((slow[0].sum((1, 2)) - 0.125).abs().max()), 1e-12)   # < 0.2 m/s: uniform heading


class TestGeodesicAndGate(unittest.TestCase):
    def test_geodesic_equals_scipy_within_limit(self):
        checked = 0
        for seed in range(4):
            occ = rand_grid(seed, 20, 0.2 + 0.05 * seed)
            pas = ~occ
            src = (7, 9)
            ref = scipy_geodesic(pas.numpy(), src, 0.5)
            for lim in (1.2, 4.0, 25.0):
                D, k = OB.geodesic(pas[None], torch.tensor([src]), 0.5, torch.tensor([lim], dtype=torch.float64))
                within = ref <= lim
                checked += int(within.sum())
                self.assertEqual(float(np.abs(D[0].numpy()[within] - ref[within]).max()), 0.0)
                self.assertTrue(bool(((D[0].numpy() <= lim) == within).all()))
        self.assertGreater(checked, 100)

    def test_gate_is_geodesic_not_euclidean(self):
        n = 21
        occ = torch.zeros(n, n, dtype=torch.bool)
        occ[:, 12] = True
        occ[0:3, 12] = False                      # a long wall at j = 12 with a gap at the top
        src = torch.tensor([[18, 10]])
        lim = torch.tensor([3.0], dtype=torch.float64)
        D, _ = OB.geodesic((~occ)[None], src, 0.5, lim)
        # cell (18, 14): 2 m away in a straight line, but behind the wall -> removed
        self.assertGreater(float(D[0, 18, 14]), 3.0)
        self.assertLessEqual(float(D[0, 18, 8]), 3.0)                         # same distance, open side: kept
        D2, _ = OB.geodesic(torch.ones(1, n, n, dtype=torch.bool), src, 0.5, lim)
        self.assertLessEqual(float(D2[0, 18, 14]), 3.0)                       # positive control: no wall -> kept


class FakePipe:
    """Minimal deployable inputs for OptSearchBelief: occluder map, track, modes, native last_seen, config."""

    def __init__(self, N, half=5.0):
        self.device = torch.device("cpu")
        self.cfg = NS(dt=DT, arena_half_m=half, start_exclude_r_m=1.0,
                      belief_cfg=replace(B.BeliefConfig(), half_extent_m=half, cell_m=1.0))
        self.occl = B.OccluderMap2D(N, half_extent_m=half, cell_m=0.25)
        self.track = NS(x=torch.zeros(N, 6), active=torch.zeros(N, dtype=torch.bool))
        self.modes = NS(mode=torch.full((N,), PA.SEARCH, dtype=torch.long), entered=torch.zeros(N, dtype=torch.bool))
        m = int(round(2 * half))
        self.belief = NS(last_seen=torch.zeros(N, m * m, dtype=torch.bool))


class FixedSeen(OB.OptSearchBelief):
    seen_mask = None

    def seen(self, out, pipe):
        return self.seen_mask.clone()


def fake_out(N, t, det=None):
    return NS(t=t, det_valid=torch.zeros(N, dtype=torch.bool) if det is None else det, p_est=torch.zeros(N, 3))


class TestProtocol(unittest.TestCase):
    def make(self, N=2):
        pipe = FakePipe(N)
        p = FixedSeen(N, pipe)
        p.seen_mask = torch.zeros(N, p.n, p.n, dtype=torch.bool)
        return pipe, p

    def test_m1_prior_excludes_start_and_occupied(self):
        pipe, p = self.make()
        pipe.occl.occ.view(2, 40, 40)[:, 0:2, 0:2] = True                   # belief cell (0, 0) occupied
        p.update(fake_out(2, 0.0), pipe)
        m = p.marginal()
        self.assertEqual(float(m[:, 0, 0].sum()), 0.0)
        # start cells (|xy| <= 1 m) have no prior mass; after one transport step only inflow from their rim
        self.assertLess(float(m[:, 9:11, 9:11].max()), 0.5 * float(m[:, 2, 2].min()))
        self.assertGreater(float(m[:, 2, 2].min()), 0.0)                     # positive control: other cells have mass
        prob, cxy, seen = p.pooled(1.0)
        self.assertEqual(tuple(prob.shape), (2, 100))
        self.assertLess(float((prob.sum(-1) - 1).abs().max()), 1e-6)

    def test_m2_on_research_entry_uses_last_detection_and_gates(self):
        pipe, p = self.make()
        p.update(fake_out(2, 0.0), pipe)
        # detection with an active track at t = 0.1 in env 0 only
        pipe.track.x[0, :2] = torch.tensor([2.0, -1.0])
        pipe.track.x[0, 3:5] = torch.tensor([1.0, 0.0])
        pipe.track.active[0] = True
        pipe.modes.mode[0] = PA.OBSERVE
        p.update(fake_out(2, 0.1, torch.tensor([True, False])), pipe)
        self.assertTrue(bool(p.trk_valid[0]) and not bool(p.trk_valid[1]))
        before_main = p.b.clone()
        for k in range(2, 12):                                                # 1 s without detection
            p.update(fake_out(2, 0.1 * k), pipe)
        self.assertEqual(p.stats["m2_inits"], 0)
        self.assertFalse(torch.equal(before_main, p.b))
        pipe.modes.mode[0] = PA.RE_SEARCH
        pipe.modes.entered[0] = True
        p.update(fake_out(2, 1.2), pipe)
        self.assertEqual(p.stats["m2_inits"], 1)
        self.assertTrue(bool(p.lost_set[0]) and not bool(p.lost_set[1]))
        self.assertEqual(tuple(p.lost_ij[0].tolist()), (14, 8))
        # mass is near the last detection, shifted along +x, and nowhere beyond the v_max ball
        m = p.marginal()[0]
        D, _ = OB.geodesic(torch.ones(1, p.n, p.n, dtype=torch.bool), p.lost_ij[:1], p.c,
                           torch.tensor([10.0], dtype=torch.float64))
        lim = 1.5 * (1.2 + DT - 0.1) + 0.75
        self.assertEqual(float(m[D[0] > lim + 1e-9].sum()), 0.0)
        self.assertGreater(float(m[D[0] <= lim].sum()), 0.999)
        cen = (m[..., None] * p.cell_xy).sum((0, 1))
        self.assertGreater(float(cen[0]), 2.3)                                # moved forward from x = 2.0
        # env 1 (no detection) is still the near-uniform M1 belief (positive control for env independence)
        self.assertGreater(int((p.marginal()[1] > 0).sum()), 300)
        # RE_SEARCH -> SEARCH: no reseed, gating continues
        pipe.modes.entered[0] = False
        b_prev = p.b.clone()
        pipe.modes.mode[0] = PA.SEARCH
        pipe.modes.entered[0] = True
        p.update(fake_out(2, 1.3), pipe)
        self.assertEqual(p.stats["m2_inits"], 1)
        self.assertLess(float((p.marginal()[0] - b_prev[0].sum(0)).abs().max()), 0.05)

    def test_inactive_env_frozen_and_reset(self):
        pipe, p = self.make()
        p.update(fake_out(2, 0.0), pipe)
        p.seen_mask[:, 3:7, 3:7] = True
        frozen = p.b[1].clone()
        p.update(fake_out(2, 0.1), pipe, active=torch.tensor([True, False]))
        self.assertTrue(torch.equal(p.b[1], frozen))
        self.assertFalse(torch.equal(p.b[0], frozen))                       # positive control: env 0 moved on
        p.reset([0])
        self.assertTrue(bool(p.need_init[0]) and not bool(p.need_init[1]))
        with self.assertRaises(RuntimeError):
            p.pooled(1.0)

    def test_batched_equals_single_env(self):
        pipe2, p2 = self.make(2)
        g = torch.Generator().manual_seed(3)
        masks = [torch.rand(2, p2.n, p2.n, generator=g) < 0.2 for _ in range(8)]
        singles = []
        for e in range(2):
            pipe1, p1 = self.make(1)
            singles.append((pipe1, p1))
        for k, mk in enumerate(masks):
            det = torch.tensor([k == 2, False])
            pipe2.track.active[:] = det | pipe2.track.active
            pipe2.track.x[:, :2] = torch.tensor([[1.0, 1.0], [-2.0, 0.5]])
            if k == 6:
                pipe2.modes.mode[:] = PA.RE_SEARCH
                pipe2.modes.entered[:] = True
            p2.seen_mask = mk.clone()
            p2.update(fake_out(2, 0.1 * k, det), pipe2)
            for e, (pipe1, p1) in enumerate(singles):
                pipe1.track.active[:] = pipe2.track.active[e:e + 1]
                pipe1.track.x[:] = pipe2.track.x[e:e + 1]
                pipe1.modes.mode[:] = pipe2.modes.mode[e:e + 1]
                pipe1.modes.entered[:] = pipe2.modes.entered[e:e + 1]
                p1.seen_mask = mk[e:e + 1].clone()
                p1.update(fake_out(1, 0.1 * k, det[e:e + 1]), pipe1)
        for e, (_, p1) in enumerate(singles):
            self.assertLess(float((p1.b[0] - p2.b[e]).abs().max()), 1e-15)
        self.assertEqual(p2.stats["m2_inits"], 1)

    def test_config_validation(self):
        for bad in (dict(cell_m=0.0), dict(p_d=1.0), dict(v_max=-1.0), dict(lookahead_s=float("nan")),
                    dict(sweep_check_every=0)):
            with self.assertRaises(ValueError):
                OB.OptBeliefConfig(**bad).validate()
        OB.OptBeliefConfig().validate()
        pipe = FakePipe(1)
        pipe.occl = B.OccluderMap2D(1, half_extent_m=5.0, cell_m=0.3)          # does not tile 0.5 m cells
        with self.assertRaises(ValueError):
            OB.OptSearchBelief(1, pipe)


# ---- bench-level: OFF identity, provider consulted, GT isolation --------------------------------------------------------
def bench_cfg(**kw):
    base = dict(num_envs=2, num_bars=20, seed=106, episode_s=60.0, behaviour="teacher",
                filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True, d_min_target_m=2.0),
                planner_cfg=replace(PA.PlannerConfig(), scan_confirm_handoff=True, fallback_tiebreak=False,
                                    scan_enable=False))
    base.update(kw)
    return BB.BenchConfig(**base)


def digest(*ts):
    h = hashlib.sha256()
    for t in ts:
        h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def run(cfg, steps, factory=None, perturb_gt=False):
    rec = {}
    orig = TE.PrivilegedTeacher.act

    def act(self, out, pipe, gt, alive=None):
        if perturb_gt:
            s = dict(gt._sim)
            s["target_p"] = s["target_p"] + torch.tensor([3.0, -2.0, 0.5])
            s["target_v"] = s["target_v"] + 1.0
            gt = PV.GTView(s, gt.N)
        rec.setdefault("ctrl", []).append(gt._sim["target_p"].clone())
        r = orig(self, out, pipe, gt, alive=alive)
        rec.setdefault("v", []).append(r.v_des.clone())
        rec.setdefault("priv", []).append(r.priv.clone())
        rec.setdefault("mode", []).append(pipe.modes.mode.clone())
        if self.belief_provider is not None:
            prob, _, _ = self.belief_provider.pooled(1.0)
            rec.setdefault("prov", []).append(digest(prob))
        return r
    TE.PrivilegedTeacher.act = act
    try:
        BB.run_batch(cfg, max_steps=steps, teacher_belief=factory)
    finally:
        TE.PrivilegedTeacher.act = orig
    return rec


class TestBench(unittest.TestCase):
    def test_off_unchanged_and_on_consulted(self):
        cfg = bench_cfg()
        off = run(cfg, 50)
        off2 = run(cfg, 50, factory=None)
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(off["v"], off2["v"])))
        self.assertTrue(all(int((p & PV.PRIV_NMF_BELIEF).sum()) == 0 for p in off["priv"]))
        on = run(cfg, 50, factory=lambda N, pipe: OB.OptSearchBelief(N, pipe))   # seed 106 diverges at step 44
        self.assertGreater(sum(int((p & PV.PRIV_NMF_BELIEF != 0).sum()) for p in on["priv"]), 0)
        self.assertGreater(sum(int(not torch.equal(a, b)) for a, b in zip(off["v"], on["v"])), 0)

    def test_perturbed_gt_target_leaves_provider_unchanged(self):
        fac = lambda N, pipe: OB.OptSearchBelief(N, pipe)            # noqa: E731
        r0 = run(bench_cfg(), 30, factory=fac)
        r1 = run(bench_cfg(), 30, factory=fac, perturb_gt=True)
        used = [bool((a & PV.PRIV_GT_TARGET).any() or (b & PV.PRIV_GT_TARGET).any())
                for a, b in zip(r0["priv"], r1["priv"])]
        last = used.index(True) if True in used else len(used)
        self.assertGreater(last, 10)
        self.assertGreater(sum(int(PA.mode_in(m, PA.SEARCHING_MODES).sum()) for m in r0["mode"][:last]), 10)
        self.assertEqual(r0["prov"][:last + 1], r1["prov"][:last + 1])
        # positive control: the perturbation is live in the GT the teacher received
        self.assertGreater(sum(int(not torch.equal(a, b)) for a, b in zip(r0["ctrl"], r1["ctrl"])), 0)

    def test_leaky_provider_is_detected(self):
        """Positive control for the isolation test: a provider that reads the GT target diverges under the perturbation."""
        holder = {}

        class Leaky(OB.OptSearchBelief):
            def update(self, out, pipe, active=None):
                r = super().update(out, pipe, active)
                txy = holder["gt"][:, :2].double()
                self.marg = self.marg + 1e-3 * torch.exp(-((self.cell_xy[None] - txy[:, None, None]) ** 2).sum(-1))
                return r
        orig = TE.PrivilegedTeacher.act

        def act(self, out, pipe, gt, alive=None):
            holder["gt"] = gt._sim["target_p"].clone()
            return orig(self, out, pipe, gt, alive=alive)
        outs = []
        for perturb in (False, True):
            TE.PrivilegedTeacher.act = act
            try:
                outs.append(run(bench_cfg(), 8, factory=lambda N, pipe: Leaky(N, pipe), perturb_gt=perturb))
            finally:
                TE.PrivilegedTeacher.act = orig
        self.assertGreater(sum(int(a != b) for a, b in zip(outs[0]["prov"], outs[1]["prov"])), 0)

    def test_source_reads_no_gt(self):
        import ast
        import inspect
        tree = ast.parse(inspect.getsource(OB))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(a.name for a in node.names)
                names.add(getattr(node, "module", None) or "")
        for word in ("GTView", "_sim", "target_p", "target_v", "privilege", "scene", "PV", "gt"):
            self.assertNotIn(word, names)
        self.assertIn("occl", names)                                        # positive control: the scan sees code


if __name__ == "__main__":
    unittest.main()
