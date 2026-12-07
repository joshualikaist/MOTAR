"""watch_v1 success rule and simple_v1 reward (user decision 2026-12-07); CPU only.

Scripted trajectories go through the real OutcomeTracker and RewardComputer; the expected per-term sums and returns
below are computed by hand (see each test's comment), not with the code under test. The frame / line-of-sight
predicate is checked with the real bench geometry (pinhole camera, oriented box, bar-scene raycast), each negative case
paired with a positive control of the same pose. Bench wiring: bench.run_batch and bench_batched (legacy RNG) agree on
a watch_v1 / simple_v1 run that does reach SUCCESS; the judgement never reaches the actor observation; with the
STOP-HOLD latch off no row is latched and the PPO actor mask still leaves actor rows.
"""
from dataclasses import asdict, replace
import copy
import math
import unittest

import torch

from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import detector_emulator as DE
from motar_vnext import geometry as G
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext import scene as S
from motar_vnext import safety_filter as SF

W_CFG = OR.OutcomeConfig(success_rule="watch_v1")
R_CFG = OR.RewardConfig(reward_version="simple_v1")
ALL_TRUE = {k: True for k in OR.WATCH_GEOMETRY_KEYS}


def _eq(a, b):
    """Result-dict equality as tests/test_vnext_gpu_port._eq (copied: the tests directory is not a package)."""
    if isinstance(a, dict):
        return all(_eq(a[k], b[k]) for k in a if k not in ("wall_s", "plan_wall_s", "rng", "env_offset", "device",
                                                             "route_fail", "route_failed", "scene_digest",
                                                             "support_m"))
    if isinstance(a, torch.Tensor):
        return a.dtype == b.dtype and torch.equal(torch.nan_to_num(a.float(), nan=-7.0),
                                                  torch.nan_to_num(b.float(), nan=-7.0))
    return a == b or (a != a and b != b)


def _legacy_inputs(n=1, distance=0.55):
    f = lambda x: torch.full((n,), float(x))                       # noqa: E731
    b = lambda x: torch.full((n,), bool(x), dtype=torch.bool)      # noqa: E731
    return dict(outcome=torch.full((n,), OR.NONE, dtype=torch.long), mass_ruled_out=f(0), confirmed_track=b(False),
                track_gt_err_m=f(0), observe_mode=b(False), detected=b(True), target_dist=f(distance),
                final_mode=b(True), target_dist_prev=f(distance), obstacle_clear_m=f(1), speed_xy=f(0),
                move_angle_from_cam_rad=f(0), unknown_frac=f(0), u_policy=torch.zeros(n, 4),
                u_filtered=torch.zeros(n, 4), du=torch.zeros(n, 4))


def _b(x, n=1):
    return torch.full((n,), bool(x), dtype=torch.bool)


def _f(x, n=1):
    return torch.full((n,), float(x))


def run_script(test, steps, d_start, timeout_at=None, cfg=W_CFG, rcfg=R_CFG):
    """steps: list of dicts with 'd' (centre distance after the step) and optional 'geom' (dict of the 4 geometry
    flags; default all True), 'crash', 'oob'. Contact and target collision are the bench's point tests (d <= 0.40,
    d <= 0.30). The episode ends at the first outcome (the caller's alive mask), or with TIMEOUT on step timeout_at.
    Returns (outcome, total return, per-term sums, number of steps played, tracker)."""
    tr = OR.OutcomeTracker(1, replace(cfg, dt=0.1))
    rw = OR.RewardComputer(1, rcfg)
    d_prev = _f(d_start)
    ret, sums = 0.0, {}
    n = len(steps) if timeout_at is None else timeout_at
    for i in range(n):
        s = steps[i] if i < len(steps) else steps[-1]
        d = _f(s["d"])
        geom = {k: _b(v) for k, v in dict(ALL_TRUE, **s.get("geom", {})).items()}
        crash, oob = _b(s.get("crash", False)), _b(s.get("oob", False))
        contact = d <= cfg.contact_r_m
        timeout = _b(timeout_at is not None and i == timeout_at - 1)
        oc = tr.step(crash, contact, oob, _b(False), d, _f(9.0), _b(False), timeout, watch_geometry=geom,
                     alive=_b(True))
        r, terms = rw.step(outcome=oc, mass_ruled_out=_f(0), confirmed_track=_b(False), track_gt_err_m=_f(0),
                           observe_mode=_b(False), detected=_b(False), target_dist=d, final_mode=_b(False),
                           target_dist_prev=d_prev, obstacle_clear_m=_f(1), speed_xy=_f(0),
                           move_angle_from_cam_rad=_f(0), unknown_frac=_f(0), u_policy=torch.zeros(1, 4),
                           u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4),
                           watching=tr.watching_now, sighted=tr.sighted_now)
        test.assertEqual(set(terms), set(OR.SIMPLE_TERMS))
        test.assertAlmostEqual(float(r), float(sum(terms.values())), places=6)          # (h) terms sum to the total
        ret += float(r)
        for k, v in terms.items():
            sums[k] = sums.get(k, 0.0) + float(v)
        d_prev = d
        if int(oc) != OR.NONE:
            return int(oc), ret, sums, i + 1, tr
    return OR.NONE, ret, sums, n, tr


def approach_then_watch():
    """d 3.0 (not yet sighted), first sight at 2.8, closing 0.2 m per step to 0.8 (the first watching step), then 0.7
    for 9 steps: the 10th cumulative watching step is the 21st step."""
    s = [{"d": 3.0, "geom": {"box_in_frame": False, "centre_in_frame": False}}]
    s += [{"d": round(2.8 - 0.2 * k, 3)} for k in range(11)]          # 2.8 ... 0.8
    s += [{"d": 0.7}] * 9
    return s


class GeometryTest(unittest.TestCase):
    """(d) / (e): the real frame and line-of-sight geometry, each negative case with a positive control."""

    def pose(self, n=1):
        cam = G.PinholeCamera()
        p = torch.tensor([[0.0, 0.0, 1.5]]).repeat(n, 1)
        q = G.quat_from_euler(torch.zeros(n), torch.zeros(n), torch.zeros(n))
        origin, R = G.camera_pose_O(cam, p, q)
        return cam, origin, R

    def target(self, d, bearing_deg, n=1):
        th = math.radians(bearing_deg)
        return torch.tensor([[d * math.cos(th), d * math.sin(th), 1.5]]).repeat(n, 1)

    def scene(self, target_p, bars_xy, bar_r=0.01):
        n = target_p.shape[0]
        xy = torch.tensor(bars_xy, dtype=torch.float32).reshape(1, -1, 2).repeat(n, 1, 1)
        k = xy.shape[1]
        return S.BarScene(xy, torch.full((n, k), bar_r), torch.full((n, k), 3.0), target_p,
                          torch.tensor([[0.0955, 0.0955, 0.0153]]).repeat(n, 1))

    def geom(self, d, bearing_deg, bars_xy=((30.0, 30.0),), yaw_deg=0.0, margin=8.0):
        cam, origin, R = self.pose()
        tp = self.target(d, bearing_deg)
        sc = self.scene(tp, bars_xy)
        tq = G.quat_from_euler(torch.zeros(1), torch.zeros(1), torch.tensor([math.radians(yaw_deg)]))
        g = BB.gt_target_watch_geometry(cam, origin, R, tp, sc.target_half, tq, DE.bar_scene_los(sc, 80.0),
                                        margin_px=margin)
        return {k: bool(v) for k, v in g.items()}, sc, origin

    def test_corner_out_of_frame_is_not_watching_positive_control_centred(self):
        centred, _, _ = self.geom(0.6, 0.0)
        self.assertEqual(centred, ALL_TRUE)                                              # positive control
        # at 0.6 m a 0.191 m box leaves the frame at about 15.8 deg bearing while its centre stays in frame
        edge, _, _ = self.geom(0.6, 20.0)
        self.assertTrue(edge["centre_in_frame"] and edge["centre_los"] and edge["corners_los"])
        self.assertFalse(edge["box_in_frame"])
        inside, _, _ = self.geom(0.6, 12.0)
        self.assertTrue(inside["box_in_frame"])                                          # same distance, less bearing
        behind, _, _ = self.geom(0.6, 180.0)
        self.assertFalse(behind["box_in_frame"] or behind["centre_in_frame"])
        # the margin is part of the test: a pose just inside with margin 0 fails with a large margin
        loose, _, _ = self.geom(0.6, 15.0, margin=0.0)
        strict, _, _ = self.geom(0.6, 15.0, margin=40.0)
        self.assertTrue(loose["box_in_frame"])
        self.assertFalse(strict["box_in_frame"])
        # through the tracker: in band, the edge pose is lost to the frame (corner only), the centred pose is watching
        for g, watching in ((edge, False), (centred, True)):
            tr = OR.OutcomeTracker(1, W_CFG)
            tr.step(_b(False), _b(False), _b(False), _b(False), _f(0.6), _f(0), _b(False), _b(False),
                    watch_geometry={k: _b(v) for k, v in g.items()})
            self.assertEqual(bool(tr.watching_now), watching)
            rec = tr.watch_records()
            self.assertEqual(int(rec["watch_lost_frame"]), int(not watching))
            self.assertEqual(int(rec["watch_lost_frame_corner"]), int(not watching))
            self.assertEqual(int(rec["watch_steps"]), int(watching))

    def test_bar_blocking_line_of_sight_is_not_watching_positive_control_no_bar(self):
        clear, _, _ = self.geom(0.6, 0.0, bars_xy=((5.0, 5.0),))
        self.assertEqual(clear, ALL_TRUE)                                                 # positive control
        blocked, _, _ = self.geom(0.6, 0.0, bars_xy=((0.35, 0.0),))                      # bar on the centre ray
        self.assertTrue(blocked["box_in_frame"])
        self.assertFalse(blocked["centre_los"])
        # a thin bar on one corner ray only: the centre ray is clear, a corner ray is blocked
        cam, origin, R = self.pose()
        tp = self.target(0.6, 0.0)
        corner = tp[0] + torch.tensor([-0.0955, 0.0955, 0.0153])
        mid = (origin[0] + corner) / 2
        corner_only, _, _ = self.geom(0.6, 0.0, bars_xy=((float(mid[0]), float(mid[1])),))
        self.assertTrue(corner_only["centre_los"] and corner_only["box_in_frame"])
        self.assertFalse(corner_only["corners_los"])
        for mode, g, watching in (("corners", blocked, False), ("corners", corner_only, False),
                                  ("centre", corner_only, True), ("corners", clear, True)):
            tr = OR.OutcomeTracker(1, replace(W_CFG, watch_los=mode))
            tr.step(_b(False), _b(False), _b(False), _b(False), _f(0.6), _f(0), _b(False), _b(False),
                    watch_geometry={k: _b(v) for k, v in g.items()})
            self.assertEqual(bool(tr.watching_now), watching, (mode, g))
            self.assertEqual(int(tr.watch_records()["watch_lost_occlusion"]), int(not watching))
        tr = OR.OutcomeTracker(1, W_CFG)
        tr.step(_b(False), _b(False), _b(False), _b(False), _f(0.6), _f(0), _b(False), _b(False),
                watch_geometry={k: _b(v) for k, v in corner_only.items()})
        self.assertEqual(int(tr.watch_records()["watch_lost_occlusion_corner"]), 1)

    def test_rotated_box_and_batched_geometry(self):
        """The rotation enters (a 45 deg yawed box spans a different image extent) and envs are independent."""
        # 0.191 m box at 0.45 m: in frame up to ~10 deg bearing square-on, ~12 deg yawed by 45 deg
        g0, _, _ = self.geom(0.45, 11.0, yaw_deg=0.0)
        g45, _, _ = self.geom(0.45, 11.0, yaw_deg=45.0)
        self.assertFalse(g0["box_in_frame"])
        self.assertTrue(g45["box_in_frame"])
        cam, origin, R = self.pose(2)
        tp = torch.cat([self.target(0.6, 0.0), self.target(0.6, 20.0)])
        sc = self.scene(tp, ((30.0, 30.0),))
        g = BB.gt_target_watch_geometry(cam, origin, R, tp, sc.target_half, None, DE.bar_scene_los(sc, 80.0))
        self.assertEqual(g["box_in_frame"].tolist(), [True, False])
        self.assertEqual(g["centre_in_frame"].tolist(), [True, True])


class ScriptedRewardTest(unittest.TestCase):
    """(a)-(h) and the ordering check, through the real OutcomeTracker / RewardComputer."""

    def test_a_approach_then_watch_success_by_hand(self):
        oc, ret, sums, n, tr = run_script(self, approach_then_watch(), d_start=3.2)
        self.assertEqual(oc, OR.SUCCESS)
        self.assertEqual(n, 21)
        # by hand: approach after the first-sight step = 2.8 - 0.7 = 2.1; first_sight 1; watch 10 x 0.2 = 2.0;
        # terminal +10; time 21 x -0.005 = -0.105; total 14.995
        self.assertAlmostEqual(sums["approach"], 2.1, places=5)
        self.assertAlmostEqual(sums["first_sight"], 1.0, places=6)
        self.assertAlmostEqual(sums["watch"], 2.0, places=5)
        self.assertAlmostEqual(sums["terminal"], 10.0, places=6)
        self.assertAlmostEqual(sums["time"], -0.105, places=6)
        self.assertAlmostEqual(ret, 14.995, places=4)
        rec = tr.watch_records()
        self.assertEqual(int(rec["watch_steps"]), 10)
        self.assertEqual(int(rec["watch_first_sight_step"]), 1)
        self.assertEqual(int(rec["watch_first_watch_step"]), 11)
        self.assertEqual(int(rec["watch_lost_distance"]), 10)              # sighted at 2.8 ... 1.0 (10 steps)
        self.assertEqual(int(rec["watch_lost_distance_near"]), 1)          # 1.0 m only

    def test_b_fast_fly_through_is_not_success(self):
        # 1.2, 0.9, 0.75, 0.6, 0.75, 0.9, 1.2, 1.6, then 1.6 until TIMEOUT at step 600 (3 watching steps)
        s = [{"d": x} for x in (1.2, 0.9, 0.75, 0.6, 0.75, 0.9, 1.2, 1.6)]
        oc, ret, sums, n, tr = run_script(self, s, d_start=1.5, timeout_at=600)
        self.assertEqual(oc, OR.TIMEOUT)
        self.assertEqual(int(tr.watch_records()["watch_steps"]), 3)
        # by hand: first sight at 1.2; approach = max(1.2,.6) - max(1.6,.6) = -0.4; watch 0.6; time -3.0; total -1.8
        self.assertAlmostEqual(sums["approach"], -0.4, places=5)
        self.assertAlmostEqual(sums["watch"], 0.6, places=5)
        self.assertAlmostEqual(sums["terminal"], 0.0, places=6)
        self.assertAlmostEqual(ret, -1.8, places=4)

    def test_c_hover_at_0_9_never_watches_and_times_out(self):
        oc, ret, sums, n, tr = run_script(self, [{"d": 0.9}], d_start=0.9, timeout_at=600)
        self.assertEqual((oc, n), (OR.TIMEOUT, 600))
        rec = tr.watch_records()
        self.assertEqual(int(rec["watch_steps"]), 0)
        self.assertEqual(int(rec["watch_lost_distance"]), 600)
        self.assertEqual(int(rec["watch_lost_distance_near"]), 600)
        # by hand: approach 0 (constant distance), first_sight 1, watch 0, terminal 0, time -3.0: total -2.0
        self.assertAlmostEqual(ret, -2.0, places=4)
        # positive control: the same hover at 0.8 m (band edge, inclusive) succeeds on step 10
        oc2, ret2, _, n2, _ = run_script(self, [{"d": 0.8}], d_start=0.8, timeout_at=600)
        self.assertEqual((oc2, n2), (OR.SUCCESS, 10))
        # by hand: first_sight 1 + watch 2.0 + terminal 10 + time -0.05 = 12.95
        self.assertAlmostEqual(ret2, 12.95, places=4)

    def test_d_e_geometry_flags_gate_watching_with_positive_controls(self):
        for flag in ("box_in_frame", "centre_los", "corners_los"):
            oc, _, sums, n, tr = run_script(self, [{"d": 0.6, "geom": {flag: False}}], d_start=0.6, timeout_at=50)
            self.assertEqual((oc, int(tr.watch_records()["watch_steps"])), (OR.TIMEOUT, 0), flag)
            self.assertEqual(sums["first_sight"], 0.0)                        # never sighted either
        oc, *_ = run_script(self, [{"d": 0.6}], d_start=0.6, timeout_at=50)
        self.assertEqual(oc, OR.SUCCESS)                                      # positive control
        # watch_los 'centre': a blocked corner ray alone does not stop watching (the parameter is live)
        oc, *_ = run_script(self, [{"d": 0.6, "geom": {"corners_los": False}}], d_start=0.6, timeout_at=50,
                            cfg=replace(W_CFG, watch_los="centre"))
        self.assertEqual(oc, OR.SUCCESS)
        # centre_in_frame is diagnostic only: alone it does not gate watching
        oc, *_ = run_script(self, [{"d": 0.6, "geom": {"centre_in_frame": False}}], d_start=0.6, timeout_at=50)
        self.assertEqual(oc, OR.SUCCESS)

    def test_f_in_out_cycles_net_zero_approach_cumulative_success_at_ten(self):
        # first sight at 1.0, then 9 cycles (0.7 watching, 1.0 not): 9 watching steps, no outcome, approach 0
        s = [{"d": 1.0}] + [{"d": 0.7}, {"d": 1.0}] * 9
        oc, ret, sums, n, tr = run_script(self, s, d_start=1.0)
        self.assertEqual(oc, OR.NONE)
        self.assertEqual(int(tr.watch_records()["watch_steps"]), 9)
        self.assertEqual(sums["approach"], 0.0)                               # exact: each cycle cancels
        oc, ret, sums, n, tr = run_script(self, s + [{"d": 0.7}, {"d": 0.7}], d_start=1.0)
        self.assertEqual((oc, n), (OR.SUCCESS, 20))                           # the 10th watching step, not later
        # by hand: approach 1.0 - 0.7 = 0.3; first sight 1; watch 2.0; terminal 10; time 20 x -0.005 = -0.1: 13.2
        self.assertAlmostEqual(sums["approach"], 0.3, places=5)
        self.assertAlmostEqual(ret, 13.2, places=4)

    def test_g_crash_target_collision_and_oob_terminals(self):
        base = approach_then_watch()[:15]                                     # 4 watching steps so far
        oc, ret, sums, n, _ = run_script(self, base + [{"d": 0.7, "crash": True}], d_start=3.2)
        self.assertEqual((oc, sums["terminal"]), (OR.CRASH, -10.0))
        self.assertAlmostEqual(sums["watch"], 0.8, places=5)                  # the crash step is not watching
        oc, ret, sums, n, _ = run_script(self, base + [{"d": 0.25}], d_start=3.2)
        self.assertEqual((oc, sums["terminal"]), (OR.TARGET_COLLISION, -10.0))
        oc, _, sums, _, _ = run_script(self, base + [{"d": 0.25, "crash": True}], d_start=3.2)
        self.assertEqual((oc, sums["terminal"]), (OR.CRASH, -10.0))             # CRASH outranks TARGET_COLLISION
        oc, _, sums, _, _ = run_script(self, base + [{"d": 0.7, "oob": True}], d_start=3.2)
        self.assertEqual((oc, sums["terminal"]), (OR.OUT_OF_BOUNDS, -10.0))
        # contact (0.30, 0.40] is not an outcome and not watching; the 0.40 m end of the band is contact
        oc, _, _, _, tr = run_script(self, [{"d": 0.35}, {"d": 0.40}], d_start=0.5)
        self.assertEqual(oc, OR.NONE)
        self.assertEqual(int(tr.watch_records()["watch_steps"]), 0)

    def test_success_and_timeout_on_the_same_step_is_success(self):
        oc, *_ = run_script(self, [{"d": 0.6}], d_start=0.6, timeout_at=10)
        self.assertEqual(oc, OR.SUCCESS)

    def test_every_non_success_return_is_below_every_success_return(self):
        a = approach_then_watch()
        success = [
            run_script(self, a, d_start=3.2),                                                  # (a)
            run_script(self, a[:12] + [{"d": 0.8}] * 9, d_start=3.2),                          # stays at the 0.8 edge
            run_script(self, a[:12] + [{"d": 0.7}, {"d": 1.0}] * 8 + [{"d": 0.7}] * 2, d_start=3.2),   # in/out
            run_script(self, a[:12] + [{"d": 1.2}] * 500 + [{"d": 0.7}] * 9, d_start=3.2, timeout_at=600),  # late
        ]
        failure = [
            run_script(self, a[:12] + [{"d": 0.7}] * 8 + [{"d": 1.6}], d_start=3.2, timeout_at=600),  # 9 watch, leave
            run_script(self, a[:12] + [{"d": 0.9}], d_start=3.2, timeout_at=600),               # hover at 0.9
            run_script(self, a[:12] + [{"d": 0.7}] * 8 + [{"d": 0.25}], d_start=3.2),           # target collision
            run_script(self, a[:12] + [{"d": 0.7}] * 8 + [{"d": 0.7, "crash": True}], d_start=3.2),
            run_script(self, a[:12] + [{"d": 0.7}] * 8 + [{"d": 0.7, "oob": True}], d_start=3.2),
            run_script(self, a[:6] + [{"d": 1.8, "geom": {"box_in_frame": False}}], d_start=3.2, timeout_at=600),
            run_script(self, [{"d": 0.7, "geom": {"corners_los": False}}], d_start=3.2, timeout_at=600),
        ]
        self.assertTrue(all(r[0] == OR.SUCCESS for r in success))
        self.assertTrue(all(r[0] != OR.SUCCESS for r in failure))
        self.assertLess(max(r[1] for r in failure), min(r[1] for r in success))
        # the best failure here is the 9-watch-then-leave TIMEOUT: watch reward 1.8 < the 10 of success
        self.assertAlmostEqual(failure[0][2]["watch"], 1.8, places=5)


class ConfigAndLegacyTest(unittest.TestCase):
    """(i) defaults unchanged; fail-closed configuration."""

    def test_defaults_are_follow_and_legacy(self):
        self.assertEqual(OR.OutcomeConfig().success_rule, "follow")
        self.assertEqual(OR.RewardConfig().reward_version, "legacy")
        self.assertIsNone(OR.OutcomeTracker(2).watch)

    def test_follow_ignores_watch_inputs_and_legacy_reward_ignores_watching(self):
        g = torch.Generator().manual_seed(5)
        n, T = 4, 40
        a, b = OR.OutcomeTracker(n), OR.OutcomeTracker(n)
        for t in range(T):
            d = 0.35 + torch.rand(n, generator=g) * 0.6
            flags = [torch.rand(n, generator=g) > p for p in (0.95, 0.9, 0.97, 0.2, 0.1, 0.1, 0.3)]
            crash, contact, oob, fin, det, vis, lat = flags
            args = (crash, contact, oob, fin, d, torch.rand(n, generator=g) * 0.4, det, _b(t == T - 1, n))
            kw = dict(target_visible=vis, stop_latched=lat, box_clipped=torch.zeros(n, dtype=torch.bool))
            oa = a.step(*args, **kw)
            ob = b.step(*args, **kw, watch_geometry={k: _b(False, n) for k in OR.WATCH_GEOMETRY_KEYS},
                        alive=_b(True, n))
            self.assertTrue(torch.equal(oa, ob))
            self.assertTrue(torch.equal(a.hold, b.hold))
        self.assertEqual(a.watch_records(), {})
        ra, rb = OR.RewardComputer(1), OR.RewardComputer(1)
        x, tx = ra.step(**_legacy_inputs(distance=0.5))
        y, ty = rb.step(**_legacy_inputs(distance=0.5), watching=_b(True), sighted=_b(True))
        self.assertTrue(torch.equal(x, y))
        self.assertEqual(set(tx), set(ty))

    def test_bad_configurations_fail_closed_with_valid_controls(self):
        for bad in (dict(success_rule="watch"), dict(watch_los="any"), dict(watch_r_min_m=0.9),
                    dict(watch_s=0.0), dict(watch_margin_px=-1.0), dict(watch_min_depth_m=0.0),
                    dict(watch_r_max_m=float("nan"))):
            with self.assertRaises(ValueError, msg=str(bad)):
                OR.OutcomeConfig(**bad)
        OR.OutcomeConfig(success_rule="watch_v1", watch_los="centre")                        # valid control
        with self.assertRaises(ValueError):
            OR.OutcomeTracker(1, replace(W_CFG, contact_terminal=True))
        with self.assertRaises(ValueError):
            OR.OutcomeTracker(1, W_CFG, diagnostic_hook=lambda v: None)
        tr = OR.OutcomeTracker(1, W_CFG)
        with self.assertRaises(ValueError):                                                  # geometry is required
            tr.step(_b(False), _b(False), _b(False), _b(False), _f(0.6), _f(0), _b(False), _b(False))
        with self.assertRaises(ValueError):                                                  # wrong dtype
            tr.step(_b(False), _b(False), _b(False), _b(False), _f(0.6), _f(0), _b(False), _b(False),
                    watch_geometry={k: _f(1) for k in OR.WATCH_GEOMETRY_KEYS})
        with self.assertRaises(ValueError):
            OR.RewardConfig(reward_version="simple_v1", simple_r_watch=float("inf"))
        with self.assertRaises(ValueError):
            OR.RewardConfig(reward_version="simple_v1").positive_step_upper_bound()
        rw = OR.RewardComputer(1, R_CFG)
        with self.assertRaises(ValueError):                                                  # watching is required
            run_kw = dict(outcome=torch.full((1,), OR.NONE), mass_ruled_out=_f(0), confirmed_track=_b(False),
                          track_gt_err_m=_f(0), observe_mode=_b(False), detected=_b(False), target_dist=_f(1),
                          final_mode=_b(False), target_dist_prev=_f(1), obstacle_clear_m=_f(1), speed_xy=_f(0),
                          move_angle_from_cam_rad=_f(0), unknown_frac=_f(0), u_policy=torch.zeros(1, 4),
                          u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4))
            rw.step(**run_kw)
        self.assertFalse(bool(rw.sight_seen))                                                # no state mutated
        r, terms = rw.step(**run_kw, watching=_b(False), sighted=_b(True))                   # valid control
        self.assertAlmostEqual(float(r), 1.0 - 0.005, places=6)
        # an outcome code that watch_v1 never produces gets no silent value
        r, _ = rw.step(**dict(run_kw, outcome=torch.full((1,), OR.SAFE_MISS)), watching=_b(False), sighted=_b(True))
        self.assertTrue(math.isnan(float(r)))
        bench_cfg = BB.BenchConfig(num_envs=1, reward_cfg=R_CFG)
        with self.assertRaises(ValueError):
            BB.check_watch_config(bench_cfg)                                                  # simple_v1 needs watch_v1
        with self.assertRaises(ValueError):
            BB.check_watch_config(replace(bench_cfg, outcome_cfg=W_CFG, end_at_final=True))
        self.assertTrue(BB.check_watch_config(replace(bench_cfg, outcome_cfg=W_CFG)))
        self.assertFalse(BB.check_watch_config(BB.BenchConfig(num_envs=1)))

    def test_order_analysis_loads_logs_recorded_before_watch_v1(self):
        import importlib.util
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("vnext_order_analyse_watch_test",
                                                      str(root / "tools" / "vnext_order_analyse.py"))
        VA = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(VA)
        rec = {k: v for k, v in asdict(OR.OutcomeConfig()).items()
               if k != "success_rule" and not k.startswith("watch_")}
        cfg = VA.outcome_config({"format": "vnext-order-log-v1", "outcome_config": rec})
        self.assertEqual(cfg.success_rule, "follow")
        full = VA.outcome_config({"format": "vnext-order-log-v1", "outcome_config": asdict(W_CFG)})
        self.assertEqual(full.success_rule, "watch_v1")                                      # recorded field kept


def _facing_requester():
    """Scripted test requester (GT is fine here: it is the simulation-side test script, not a policy): hold position
    and yaw toward the target."""
    def req(step, out, pipe, sim):
        rel = sim["target_p"] - sim["p_true"]
        dy = torch.atan2(rel[:, 1], rel[:, 0]) - sim["yaw_true"]
        dy = torch.atan2(torch.sin(dy), torch.cos(dy))
        return torch.zeros_like(rel), (2.0 * dy).clamp(-1.5, 1.5)
    return req


def _near_target(scene):
    scene.target_p = torch.tensor([[0.66, 0.0, 1.5]]).repeat(scene.target_p.shape[0], 1)


class BenchWiringTest(unittest.TestCase):
    """Both bench paths carry watch_v1 / simple_v1 identically; the judgement does not reach the actor; latch off."""

    def cfg(self, **kw):
        base = BB.BenchConfig(num_envs=2, seed=3, target_motion="static", moving_obstacles=0,
                              filter_cfg=replace(BB.BenchConfig().filter_cfg, level="R6"),
                              outcome_cfg=W_CFG, reward_cfg=R_CFG)
        return replace(base, **kw)

    def test_run_batch_equals_batched_legacy_and_reaches_success(self):
        cfg = self.cfg()
        ref = BB.run_batch(cfg, max_steps=90, requester_hook=_facing_requester(), scene_hook=_near_target)
        new = BBB.run_batch_batched(cfg, rng="legacy", max_steps=90, requester_hook=_facing_requester(),
                                    scene_hook=_near_target)
        self.assertTrue(_eq(ref, new))
        for key in ("watch_steps", "watch_lost_frame", "watch_lost_occlusion", "watch_lost_distance",
                    "watch_first_sight_step"):
            self.assertTrue(torch.equal(ref[key], new[key]), key)
        self.assertGreater(int(ref["watch_steps"].sum()), 0)                                 # non-vacuous
        self.assertTrue(bool((ref["outcome"] == OR.SUCCESS).any()), ref["outcome"])
        self.assertEqual(set(ref["terms"]), set(OR.SIMPLE_TERMS))
        total = sum(ref["terms"].values())
        self.assertTrue(torch.allclose(total, ref["return"], atol=1e-5))
        succ = ref["outcome"] == OR.SUCCESS
        self.assertTrue(torch.equal(ref["watch_steps"][succ], torch.full_like(ref["watch_steps"][succ], 10)))
        self.assertTrue(torch.allclose(ref["terms"]["terminal"][succ], torch.full((int(succ.sum()),), 10.0)))
        # follow-rule control on the same scene: no watch keys, legacy reward terms
        leg = BB.run_batch(replace(cfg, outcome_cfg=OR.OutcomeConfig(), reward_cfg=OR.RewardConfig()), max_steps=5,
                           requester_hook=_facing_requester(), scene_hook=_near_target)
        self.assertFalse(any(k.startswith("watch_") for k in leg))
        self.assertNotIn("success_rule", leg)

    def test_judgement_never_reaches_the_actor(self):
        """The actor observation trace is identical under the follow and watch_v1 rules while no episode has ended
        (8 steps: both rules end every env with TIMEOUT on the last step)."""
        traces = []
        for oc, rc in ((OR.OutcomeConfig(), OR.RewardConfig()), (W_CFG, R_CFG)):
            tr = {}
            res = BB.run_batch(self.cfg(outcome_cfg=oc, reward_cfg=rc), max_steps=8, trace=tr,
                               requester_hook=_facing_requester(), scene_hook=_near_target)
            self.assertTrue(bool((res["outcome"] == OR.TIMEOUT).all()))               # every env alive to the end
            traces.append(torch.stack(tr["actor"]))
        self.assertTrue(torch.equal(traces[0], traces[1]))
        self.assertGreater(float(traces[0].abs().sum()), 0.0)

    def test_latch_off_never_latches_and_the_actor_mask_keeps_rows(self):
        from motar_vnext.imitation import success_replay as SR
        rows = {k: [] for k in ("d_latch", "d_scan", "d_enforced", "alive_pre", "judge_watching")}

        def hook(step, snap):
            for k in rows:
                rows[k].append(snap[k])
        cfg = self.cfg(planner_cfg=replace(PA.PlannerConfig(), stop_hold_latch=False))
        res = BBB.run_batch_batched(cfg, rng="legacy", max_steps=60, requester_hook=_facing_requester(),
                                    scene_hook=_near_target, transition_hook=hook)
        flags = {k: torch.stack(v) for k, v in rows.items()}
        alive = flags["alive_pre"]
        self.assertFalse(bool(flags["d_latch"].any()))
        self.assertEqual(int(res["latched_steps"].sum()), 0)
        self.assertGreater(int((flags["d_scan"] & alive).sum()), 0)                  # SCAN still overrides
        self.assertGreater(int((alive & ~flags["d_scan"]).sum()), 0)                 # rows the actor keeps
        self.assertGreater(int(flags["judge_watching"].sum()), 0)
        # PPOUpdate with the actor mask accepts this flag pattern and masks exactly the D rows
        t, n = alive.shape
        actor = SR.ST.build_actor_model(seed=8101)
        up = SR.PPOUpdate(copy.deepcopy(actor), device="cpu", seed=8102, minibatch=16, actor_mask_overridden=True)
        g = torch.Generator().manual_seed(8103)
        obs = torch.randn(t, n, 3112, generator=g) * .1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        states = torch.randn(t, n, 1071, generator=g) * .1
        with torch.random.fork_rng():
            torch.manual_seed(8105)
            s = SR.sample_action(up.actor, obs.reshape(-1, 3112))
        nxt = torch.cat([alive[1:], torch.zeros(1, n, dtype=torch.bool)])
        rollout = dict(obs=obs, states=states, actions=s["actions"].reshape(t, n, 4),
                       old_neglogp=s["neglogpacs"].reshape(t, n), old_mu=s["mus"].reshape(t, n, 4),
                       old_sigma=s["sigmas"].reshape(t, n, 4),
                       old_values=up.predict_value(states.reshape(-1, 1071)).reshape(t, n),
                       rewards=torch.randn(t, n, generator=g) * .1, alive=alive, done=alive & ~nxt,
                       d_latch=flags["d_latch"], d_scan=flags["d_scan"], d_enforced=flags["d_enforced"])
        receipt = up.update(rollout)
        masked = int(((flags["d_latch"] | flags["d_scan"] | flags["d_enforced"]) & alive).sum())
        self.assertEqual(receipt["actor_mask_overridden"]["masked_rows"], masked)
        self.assertEqual(receipt["actor_mask_overridden"]["actor_rows"], int(alive.sum()) - masked)


if __name__ == "__main__":
    unittest.main()
