"""Dense-scene route lookahead of the vNext moving target (2026-12-02 repair; D-2026-12-01-5, D-2026-12-02-5).

- Regression: bench scenes seed 101 and 202, 205 bars, 32 envs. Seed 101 binds the recorded full-teacher failure
  layout (its target-only RNG diverges once a full bench env terminates, so it is a positive replay, not the
  negative control). At 0a6d26c the first step of seed 202 raised "continuous route lookahead exhausted tail resampling"
  exhausted tail resampling" for env 2 after about 300 s of goal search (6,126 A* calls); this is the negative control,
  run against the old source and recorded in docs/evidence/vnext_2026-11-30/moving_repairs/ROUTE_FIX_2026-12-02.md.
  The repaired generator must complete the first steps for every env, keep every env moving and stay bounded.
- Continuation check: a goal reached heading into the closed end of a pocket fails (negative); the same goal reached
  heading out of it and an open-space goal pass (positive controls). Goal searches that continue towards the pocket
  never end a leg inside it, while still returning legs (non-vacuous).
- Equivalence: the vectorised certificate equals target_route_planner.segment_is_safe and the cached-raster A* returns
  exactly the planner's status and waypoints (with and without the planning-only backstop box), with non-zero counts
  of both safe and unsafe / ok and failed cases.
Pure CPU (numpy, scipy.ndimage, torch); no aerial_gym package import.
"""
import hashlib
import pathlib
import sys
import unittest
from unittest import mock

import numpy as np
import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import bench as Bn            # noqa: E402
from motar_vnext import moving_target as MT    # noqa: E402


class _Got(Exception):
    pass


def _bench_scene(seed, bars, n):
    box = {}

    def hook(sc):
        box["sc"] = sc
        raise _Got()
    try:
        Bn.run_batch(Bn.BenchConfig(num_envs=n, seed=seed, num_bars=bars, target_motion="route"), scene_hook=hook)
    except _Got:
        pass
    return box["sc"]


def _pocket_target():
    """Corridor of bars along y = +-2.4 for x in [0, 6], closed by bars at x = 7 (open towards -x)."""
    xs = np.arange(0.0, 6.01, 0.6)
    bars = [(x, 2.4) for x in xs] + [(x, -2.4) for x in xs] + [(7.0, y) for y in (-1.8, -0.6, 0.6, 1.8)]
    mt = MT.GTRouteTarget(1, seed=5)
    mt.speed[0] = 1.0
    mt._set_geo(0, np.asarray(bars), np.full((len(bars), 2), 0.1), [-20.0, -20.0], [20.0, 20.0], 0.15)
    return mt


class DenseLookaheadRegressionTest(unittest.TestCase):
    def test_bench_seed101_recorded_layout_first_steps_complete(self):
        n = 32
        sc = _bench_scene(101, 205, n)
        fp = hashlib.sha256(np.round(torch.cat([sc.bar_xy[10].flatten(), sc.bar_r[10], sc.target_p[10]])
                                     .double().numpy(), 6).tobytes()).hexdigest()[:16]
        self.assertEqual(fp, "4bda59df81fb5987")
        sup = MT.xy_support_from_half(sc.target_half.amax(0).tolist())
        mt = MT.GTRouteTarget(n, seed=101 + Bn.STREAM_TARGET)
        g = torch.Generator().manual_seed(101 + Bn.STREAM_TARGET)
        ah = torch.full((n, 2), 20.0)
        mt.reset(torch.arange(n), sc.target_p, sc.bar_xy, sc.bar_r[..., None].expand(-1, -1, 2), -ah, ah, sup,
                 generator=g)
        prev = mt.v.clone()
        for _ in range(30):
            _, v = mt.step(0.1)
            self.assertLessEqual(float((v - prev)[:, :2].norm(dim=-1).max()), 0.1 + 1e-3)
            before, after = prev[:, :2], v[:, :2]
            moving = before.norm(dim=-1) > 1e-5
            turn = torch.atan2(before[:, 0]*after[:, 1] - before[:, 1]*after[:, 0],
                               (before*after).sum(-1)).abs()
            self.assertLessEqual(float(turn[moving].max()) if bool(moving.any()) else 0.0,
                                 np.deg2rad(45.0)*0.1 + 1e-4)
            prev = v.clone()
        self.assertTrue(bool(mt.active.all()))
        self.assertTrue(bool((mt.v[:, :2].norm(dim=-1) > 0.05).all()))
        self.assertTrue(bool((mt.routes > 1).all()))

    def test_bench_seed202_dense_first_steps_complete(self):
        N = 32
        sc = _bench_scene(202, 205, N)
        fp = hashlib.sha256(np.round(torch.cat([sc.bar_xy[2].flatten(), sc.bar_r[2], sc.target_p[2]]).double().numpy(),
                                     6).tobytes()).hexdigest()[:16]
        self.assertEqual(fp, "c5530d2592b1c868")      # the recorded failing layout (else this test lost its meaning)
        sup = MT.xy_support_from_half(sc.target_half.amax(0).tolist())
        mt = MT.GTRouteTarget(N, seed=202 + Bn.STREAM_TARGET)
        g = torch.Generator().manual_seed(202 + Bn.STREAM_TARGET)
        ah = torch.full((N, 2), 20.0)
        mt.reset(torch.arange(N), sc.target_p, sc.bar_xy, sc.bar_r[..., None].expand(-1, -1, 2), -ah, ah, sup,
                 generator=g)
        prev = mt.v.clone()
        for _ in range(30):
            p, v = mt.step(0.1)
            self.assertLessEqual(float((v - prev)[:, :2].norm(dim=-1).max()), 0.1 * 1.0 + 1e-3)
            prev = v.clone()
        self.assertTrue(bool(mt.active.all()))
        self.assertTrue(bool((mt.v[:, :2].norm(dim=-1) > 0.05).all()))          # all accelerating, none hovering
        self.assertTrue(bool((mt.lookahead_growths > 0).all()))                  # actual growth, not repeated tails
        self.assertTrue(all(mt._remaining_m(e) > mt._reserve_m(e) for e in range(N)))
        self.assertLess(mt.plan_calls, 6126)                                    # measured old negative: 6,126, then abort
        sc.target_p = p
        from motar_vnext import scene as S
        clr = S.nearest_surface_distance(sc, p[:, None, :])[:, 0] - sup
        self.assertGreater(float(clr.min()), 0.0)


class ContinuationCheckTest(unittest.TestCase):
    def test_narrow_forward_region_without_goal_room_is_rejected(self):
        # Locally wide starting bay opens into a long corridor with no distant free 3x3 goal neighbourhood.
        bars = np.array([(x, sign*(2.0 if abs(x) < 2 else 1.25))
                         for sign in [-1, 1] for x in np.arange(-17, 17.01, .25)])
        mt = MT.GTRouteTarget(1, seed=5)
        mt.speed[0] = 1.0
        mt._set_geo(0, bars, np.full_like(bars, .1), [-20, -20], [20, 20], .15)
        start, heading = np.array([0.0, 0.0]), np.array([1.0, 0.0])
        self.assertTrue(mt.point_safe(0, start))
        anchor = mt._anchor(0, start)
        self.assertTrue(mt._grid(0)[1][anchor[0]-1:anchor[0]+2, anchor[1]-1:anchor[1]+2].all())
        self.assertFalse(mt._exit_ok(0, start, heading))
        self.assertIsNone(mt._plan_from(0, start, heading_xy=heading))
        # Same seed, start and heading in open space must retain viable exits and return an accepted leg.
        mt._set_geo(0, np.empty((0, 2)), np.empty((0, 2)), [-20, -20], [20, 20], .15)
        self.assertTrue(mt._exit_ok(0, start, heading))
        self.assertIsNotNone(mt._plan_from(0, start, heading_xy=heading))

    def test_pocket_end_rejected_open_goals_accepted(self):
        mt = _pocket_target()
        g = np.array([5.0, 0.0])
        self.assertTrue(mt.point_safe(0, g))                                    # the goal itself is route-safe
        self.assertFalse(mt._exit_ok(0, g, np.array([1.0, 0.0])))               # negative: heading into the closed end
        self.assertTrue(mt._exit_ok(0, g, np.array([-1.0, 0.0])))               # positive: heading out of the pocket
        self.assertTrue(mt._exit_ok(0, np.array([-8.0, 8.0]), np.array([1.0, 0.0])))   # positive: open space

    def test_continuing_search_never_ends_a_leg_in_the_pocket(self):
        mt = _pocket_target()
        start, heading = np.array([-4.0, 0.0]), np.array([1.0, 0.0])
        legs = [mt._plan_from(0, start, heading_xy=heading) for _ in range(12)]
        legs = [leg for leg in legs if leg is not None]
        self.assertGreater(len(legs), 0)                                         # the search still returns legs
        for leg in legs:
            end = leg[-1]
            self.assertFalse(bool(end[0] > 3.0 and abs(end[1]) < 1.4), end)   # no leg ends deep in the pocket
            self.assertTrue(mt._seg_ok(0, leg[:-1], leg[1:]).all())           # every edge certified (real bars)


class StartRoomTest(unittest.TestCase):
    def test_recorded_isolated_starts_rejected_valid_hidden_starts_reset(self):
        for seed, env, bad_xy in [(103, 12, [5.117373466491699, 9.0549955368042]),
                                  (104, 18, [-3.747833251953125, 10.73782730102539])]:
            with self.subTest(seed=seed, env=env):
                sc = _bench_scene(seed, 205, 32)
                sup = MT.xy_support_from_half(sc.target_half.amax(0).tolist())
                probe = MT.GTRouteTarget(1, seed=seed + Bn.STREAM_TARGET)
                bars = sc.bar_xy[env:env+1]
                half = sc.bar_r[env:env+1, :, None].expand(-1, -1, 2)
                lo, hi = torch.full((1, 2), -20.), torch.full((1, 2), 20.)
                probe._set_geo(0, bars[0].numpy(), half[0].numpy(), lo[0].numpy(), hi[0].numpy(), sup)
                self.assertTrue(probe.point_safe(0, bad_xy))
                self.assertFalse(probe.start_has_route_room(0, bad_xy))
                # Supplying the original disconnected point must still fail explicitly; never silently relocate it.
                bad = torch.tensor([[bad_xy[0], bad_xy[1], 1.5]])
                with self.assertRaisesRegex(RuntimeError, "reset start has no reachable goal room"):
                    probe.reset([0], bad, bars, half, lo, hi, sup,
                                generator=torch.Generator().manual_seed(seed))
                torch.testing.assert_close(probe.p, bad)
                with self.assertRaisesRegex(RuntimeError, "no reachable goal room"):
                    probe.step(.1)
                # The same scene's placement now selects a room-eligible candidate, without changing geometry.
                good = sc.target_p[env:env+1]
                self.assertTrue(probe.start_has_route_room(0, good[0, :2].numpy()))
                probe.reset([0], good, bars, half, lo, hi, sup,
                            generator=torch.Generator().manual_seed(seed))
                for _ in range(10):
                    probe.step(.1)
                self.assertTrue(bool(probe.active.all()))
                self.assertGreater(float(probe.v[:, :2].norm(dim=-1).min()), .05)

    def test_public_room_mask_preserves_candidates_and_rng(self):
        candidates = torch.tensor([[[0., 0.], [19., 19.]], [[0., 0.], [-19., -19.]]])
        original = candidates.clone()
        rng = torch.get_rng_state().clone()
        mask = MT.route_start_room_mask(candidates, torch.empty(2, 0, 2), torch.empty(2, 0, 2),
                                        torch.full((2, 2), -20.), torch.full((2, 2), 20.), .15)
        self.assertEqual(mask.device, candidates.device)
        self.assertEqual(mask.dtype, torch.bool)
        self.assertEqual(mask.tolist(), [[True, False], [True, False]])
        torch.testing.assert_close(candidates, original)
        torch.testing.assert_close(torch.get_rng_state(), rng)


class RouteProgressTest(unittest.TestCase):
    def _target(self, legs):
        mt = MT.GTRouteTarget(1, seed=7)
        mt.speed[0] = 1.0
        mt._set_geo(0, np.empty((0, 2)), np.empty((0, 2)), [-20, -20], [20, 20], .15)
        raw = np.concatenate([legs[0]] + [x[1:] for x in legs[1:]])
        mt._load_route(0, raw)
        mt._legs[0] = legs
        return mt

    def test_short_tail_is_searched_without_committing_horizon_loss(self):
        a = np.array([[0., 0.], [6., 0.]])
        b = np.array([[6., 0.], [6., 6.]])
        c = np.array([[6., 6.], [12., 6.], [12., 12.], [0., 12.]])
        d = np.array([[0., 12.], [-6., 12.]])
        short = np.array([[6., 6.], [0., 6.]])
        cont = np.array([[0., 6.], [-6., 6.]])
        extra1 = np.array([[-6., 6.], [-6., -6.]])
        extra2 = np.array([[-6., -6.], [6., -6.]])
        mt = self._target([a, b, c, d])
        raw = mt._raw[0].copy()
        horizon = mt._remaining_m(0)
        # The candidate builder may compile temporary paths, but every call to
        # the planner observes the original installed route and horizon.
        def plan(e, start, **kwargs):
            np.testing.assert_array_equal(mt._raw[e], raw)
            self.assertAlmostEqual(mt._remaining_m(e), horizon, places=5)
            for leg in (short, cont, extra1, extra2):
                if np.allclose(start, leg[0]):
                    return leg
            return None
        with mock.patch.object(mt, "_plan_from", side_effect=plan):
            self.assertEqual(mt._extend_once(0), "growth")
        self.assertGreater(mt._remaining_m(0), horizon)
        self.assertGreater(int(mt.tail_backtracks[0]), 0)
        # Without enough continuation, the shorter branch must be rolled back.
        mt = self._target([a, b, c, d])
        raw = mt._raw[0].copy()
        horizon = mt._remaining_m(0)
        def dead_end(e, start, **kwargs):
            np.testing.assert_array_equal(mt._raw[e], raw)
            if np.allclose(start, short[0]): return short
            if np.allclose(start, cont[0]): return cont
            return None
        count = int(mt.routes[0])
        with mock.patch.object(mt, "_plan_from", side_effect=dead_end):
            self.assertFalse(mt._extend_once(0))
        np.testing.assert_array_equal(mt._raw[0], raw)
        self.assertAlmostEqual(mt._remaining_m(0), horizon, places=5)
        self.assertEqual(int(mt.routes[0]), count)

    def test_repeated_closed_laps_extend_the_full_future_path(self):
        lap = [np.array([[0., 0.], [6., 0.]]), np.array([[6., 0.], [6., 6.]]),
               np.array([[6., 6.], [0., 6.]]), np.array([[0., 6.], [0., 0.]])]
        mt = self._target(lap[:3])
        old = mt._remaining_m(0)
        # Repeated last-three-leg windows are valid when an entire extra lap
        # is actually appended. Each candidate keeps the current path intact.
        for i in range(9):
            with mock.patch.object(mt, "_plan_from", return_value=lap[(i+3) % 4]):
                self.assertEqual(mt._extend_once(0), "growth")
            self.assertGreater(mt._remaining_m(0), old)
            old = mt._remaining_m(0)
        self.assertEqual(mt.reject_counts.get("tail_cycle", 0), 0)


class PlannerEquivalenceTest(unittest.TestCase):
    def setUp(self):
        sc = _bench_scene(202, 205, 2)
        sup = MT.xy_support_from_half(sc.target_half.amax(0).tolist())
        self.mt = MT.GTRouteTarget(2, seed=0)
        for e in range(2):
            self.mt._set_geo(e, sc.bar_xy[e].numpy(), sc.bar_r[e][:, None].expand(-1, 2).numpy(), [-20, -20],
                             [20, 20], sup)
        self.rng = np.random.default_rng(7)

    def test_vectorised_certificate_equals_segment_is_safe(self):
        mt, rp = self.mt, self.mt._rp
        p0 = self.rng.uniform(-19.5, 19.5, (600, 2))
        p1 = p0 + self.rng.normal(0, 3, (600, 2))
        p1[:40] = p0[:40]                                     # zero-length segments
        p1[40:80, 0] = p0[40:80, 0]                           # axis-parallel segments
        bars, _, infl, lo, hi = mt._geo[0][:5]
        ref = np.array([rp.segment_is_safe(a, b, lo, hi, bars, infl) for a, b in zip(p0, p1)])
        got = mt._seg_ok(0, p0, p1)
        np.testing.assert_array_equal(got, ref)
        self.assertGreater(int(ref.sum()), 20)
        self.assertGreater(int((~ref).sum()), 20)

    def test_cached_astar_equals_planner(self):
        mt = self.mt
        same = ok = notok = 0
        for q in range(60):
            e = q % 2
            bars, half, _, _, _, lo, hi, sup = mt._geo[e]
            s, g = self.rng.uniform(-18, 18, 2), self.rng.uniform(-18, 18, 2)
            box = None
            if q % 3 == 0:
                u = self.rng.normal(size=2)
                box = mt._backstop(e, s, u / np.linalg.norm(u))
            pb = bars if box is None else np.concatenate([bars, box[0][None]])
            ph = half if box is None else np.concatenate([half, np.full((1, 2), mt.cfg.backstop_half_m)])
            ref = mt._planner.plan(s, g, pb, ph, lo, hi, sup)
            status, wps = mt._astar(e, s, g, box)
            self.assertEqual(status, ref.status)
            np.testing.assert_array_equal(wps, ref.waypoints_xy)
            same += 1
            ok += ref.status == "ok"
            notok += ref.status != "ok"
        self.assertEqual(same, 60)
        self.assertGreater(ok, 5)
        self.assertGreater(notok, 5)


if __name__ == "__main__":
    unittest.main()
