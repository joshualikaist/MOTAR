"""X2-F prerequisites (2026-12-01): start-up scan (D-2026-12-01-2), command frame C-H with arc rollouts, end at FINAL
entry, deadlock run-length record, T-GT2 (F's inputs carry no ground truth), the latency oracle ORACLE-L, and the
sealed runner / analysis. Pure torch, CPU.

Every negative check has a positive control in the same test (AGENTS.md "checks must be non-vacuous").
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import os
import pathlib
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from motar_vnext import belief as B             # noqa: E402
from motar_vnext import bench as Bn             # noqa: E402
from motar_vnext import detector_emulator as DE  # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import outcome_reward as OR    # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
from motar_vnext import scene as S              # noqa: E402
from motar_vnext import x2f as X                # noqa: E402
import test_vnext_filter_v2 as TF               # noqa: E402  (scene / render helpers)

CAM = TF.CAM
H, W = CAM.height, CAM.width


def _module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def frame(scene, p, v, yaw, yr, t):
    q, origin, dirs, rng, valid, dC = TF.render(scene, p, float(yaw[0]))
    z = torch.where(valid, torch.nan_to_num(rng * dC[:, 2][None], posinf=0.0), torch.zeros_like(rng))
    return PL.SensorFrame(t=t, p_est=p, q_est=q, v_est=v, yaw_rate_est=yr, depth_z=z.view(1, H, W),
                          depth_valid=valid.view(1, H, W), det=DE.empty_output(1))


def closed_loop(scene, level, fs, scan, request, steps, tau=0.25, mode="voxel"):
    """One vehicle through VNextPipeline.command and bench.dynamics_step (C-H). request(yaw) -> (v_des O [1, 3], yaw
    rate [1]). Returns per-step (position, speed, reason) and the pipeline."""
    pc = replace(PA.PlannerConfig(), scan_enable=scan)
    fc = SF.FilterConfig(level=level, free_sphere_r_m=fs, free_sphere_mode=mode)
    pipe = PL.VNextPipeline(1, PL.PipelineConfig(planner_cfg=pc, filter_cfg=fc), cam=CAM)
    p, v = torch.tensor([[0.0, 0.0, 1.5]]), torch.zeros(1, 3)
    yaw, yr = torch.zeros(1), torch.zeros(1)
    pipe.reset(torch.tensor([0]), p)
    bc = Bn.BenchConfig(num_envs=1)
    log = []
    for k in range(steps):
        out = pipe.step(frame(scene, p, v, yaw, yr, 0.1 * k), build_obs=False)
        v_des, yr_des = request(yaw)
        v_cmd, ycmd, info = pipe.command(out, v_des, yr_des, allow_latch=False)
        applied = torch.cat([info["v_cmd_H"], ycmd[:, None]], -1)
        p, v, yaw, yr, _ = Bn.dynamics_step(p, v, yaw, yr, applied, torch.tensor([tau]), torch.ones(1, dtype=torch.bool),
                                            bc)
        log.append((p.clone(), float(v[0, :2].norm()), int(info["reason"][0]), int(pipe.modes.mode[0])))
    return log, pipe


# ==== start-up scan ==================================================================================================
class ScanModeTest(unittest.TestCase):
    def setUp(self):
        self.N = 2
        self.bel = B.PresenceBelief(self.N)
        self.bel.reset(torch.arange(self.N))

    def mm(self, **kw):
        cfg = replace(PA.PlannerConfig(), scan_enable=True, **kw)
        m = PA.ModeMachine(self.N, cfg)
        m.reset(torch.arange(self.N))
        return m

    def upd(self, m, t, yaw, det=(False, False), nf=(False, False), clear=(False, False)):
        m.update(t, det_now=torch.tensor(det), clipped=torch.zeros(self.N, dtype=torch.bool),
                 track_active=torch.ones(self.N, dtype=torch.bool), track_p=torch.tensor([[2.0, 0, 1.5]] * self.N),
                 track_v=torch.zeros(self.N, 3), p_est=torch.tensor([[0.0, 0, 1.5]] * self.N), belief=self.bel,
                 no_feasible=torch.tensor(nf), filter_clear=torch.tensor(clear), yaw=yaw)
        return m.mode.tolist()

    def test_scan_turns_one_full_turn_in_about_4s_then_search(self):
        m = self.mm()
        self.assertEqual(m.mode.tolist(), [PA.SCAN, PA.SCAN])
        lm = PA.LocalMotionA(self.N, m.cfg)
        rate = PA.scan_rate(m.cfg)
        self.assertAlmostEqual(rate, math.radians(90.0), places=4)                # within the 90 deg/s cap
        yaw = torch.zeros(self.N)
        t_done, modes = None, []
        for k in range(60):
            t = round(0.1 * k, 6)
            mode = self.upd(m, t, yaw.clone(), det=(k == 10, False))              # env 0: a detection mid-scan
            modes.append(mode)
            if mode[0] == PA.SCAN:
                sg = PA.SubGoal(xy=torch.zeros(self.N, 2), heading=yaw.clone(), v_search=torch.ones(self.N, 3))
                v, yr = lm.act(m.mode, torch.zeros(self.N, 3), yaw, torch.zeros(self.N, 3), torch.zeros(self.N, 3), sg)
                self.assertEqual(float(v[0].abs().sum()), 0.0)                    # no translation while scanning
                self.assertAlmostEqual(float(yr[0]), rate, places=5)
                yaw = yaw + float(yr[0]) * 0.1
            elif t_done is None:
                t_done = t
        self.assertIsNotNone(t_done)
        self.assertGreaterEqual(t_done, 3.9)                                       # a full turn at 90 deg/s
        self.assertLessEqual(t_done, 4.6)
        self.assertEqual(modes[11][0], PA.SCAN)                                    # the detection changed no mode
        self.assertEqual(modes[-1], [PA.SEARCH, PA.SEARCH])
        self.assertEqual(m.scan_done.tolist(), [1, 1])
        self.assertEqual(m.scan_timeouts.tolist(), [0, 0])
        self.assertGreaterEqual(float(m.scan_acc[0]), 2 * math.pi - 1e-3)
        # positive control: without the scan the same detection enters CONFIRM
        m2 = PA.ModeMachine(self.N, PA.PlannerConfig())
        m2.reset(torch.arange(self.N))
        self.assertEqual(m2.mode.tolist(), [PA.SEARCH, PA.SEARCH])
        self.assertEqual(self.upd(m2, 0.0, torch.zeros(self.N), det=(True, False))[0], PA.CONFIRM)

    def test_scan_bound_when_the_yaw_does_not_turn(self):
        m = self.mm()
        for k in range(79):
            self.assertEqual(self.upd(m, round(0.1 * k, 6), torch.zeros(self.N))[0], PA.SCAN)
        self.assertEqual(self.upd(m, 7.9, torch.zeros(self.N))[0], PA.SCAN)
        self.assertEqual(self.upd(m, 8.0, torch.zeros(self.N)), [PA.SEARCH, PA.SEARCH])   # scan_max_s 8 s
        self.assertEqual(m.scan_timeouts.tolist(), [1, 1])

    def test_recover_timeout_scans_then_hold_or_return(self):
        m = self.mm(recover_enable=True)
        yaw = torch.zeros(self.N)
        t = 0.0
        k = 0
        while m.mode[0] == PA.SCAN:                                                # start-up scan
            self.upd(m, t, yaw.clone())
            yaw = yaw + 0.15708
            t = round(t + 0.1, 6)
        for _ in range(6):                                                         # NO_FEASIBLE 0.5 s -> RECOVER
            mode = self.upd(m, t, yaw.clone(), nf=(True, True))
            t = round(t + 0.1, 6)
        self.assertEqual(mode, [PA.RECOVER, PA.RECOVER])
        while m.mode[0] == PA.RECOVER and k < 80:                                  # 5 s -> SCAN (not HOLD)
            mode = self.upd(m, t, yaw.clone())
            t = round(t + 0.1, 6)
            k += 1
        self.assertEqual(mode, [PA.SCAN, PA.SCAN])
        self.assertEqual(m.recover_timeouts.tolist(), [1, 1])
        while m.mode[0] == PA.SCAN:
            yaw = yaw + 0.15708
            mode = self.upd(m, t, yaw.clone(), clear=(False, True))
            t = round(t + 0.1, 6)
        self.assertEqual(mode, [PA.HOLD, PA.SEARCH])        # env 0: F not clear -> HOLD; env 1: clear -> return mode
        # positive control: scan off -> RECOVER timeout goes straight to HOLD (2026-11-30 behaviour)
        m2 = PA.ModeMachine(self.N, replace(PA.PlannerConfig(), recover_enable=True))
        m2.reset(torch.arange(self.N))
        t = 0.0
        for _ in range(6):
            self.upd(m2, t, torch.zeros(self.N), nf=(True, True))
            t = round(t + 0.1, 6)
        for _ in range(50):
            mode = self.upd(m2, t, torch.zeros(self.N))
            t = round(t + 0.1, 6)
        self.assertEqual(mode, [PA.HOLD, PA.HOLD])

    def test_map_reset_requests_a_scan_and_the_override_covers_every_requester(self):
        pc = replace(PA.PlannerConfig(), scan_enable=True)
        pipe = PL.VNextPipeline(1, PL.PipelineConfig(planner_cfg=pc, filter_cfg=SF.FilterConfig(level="OFF")), cam=CAM)
        scene = TF.bars_scene([(3.0, 1.0, 0.15)])
        p, v, yaw, yr = torch.tensor([[0.0, 0.0, 1.5]]), torch.zeros(1, 3), torch.zeros(1), torch.zeros(1)
        pipe.reset(torch.tensor([0]), p)
        out = pipe.step(frame(scene, p, v, yaw, yr, 0.0), build_obs=False)
        self.assertEqual(int(out.mode[0]), PA.SCAN)
        v_cmd, ycmd, info = pipe.command(out, torch.tensor([[1.0, 0.5, 0.0]]), torch.tensor([-0.3]), allow_latch=False)
        self.assertEqual(float(v_cmd[0, :2].abs().sum()), 0.0)                      # a scripted request is overridden
        self.assertAlmostEqual(float(ycmd[0]), math.radians(90.0), places=4)
        self.assertTrue(bool(info["scan"][0]))
        pipe.modes._set(torch.tensor([True]), PA.SEARCH, 0.1)                      # scan over: the request passes
        v_cmd, ycmd, info = pipe.command(out, torch.tensor([[1.0, 0.5, 0.0]]), torch.tensor([-0.3]), allow_latch=False)
        self.assertAlmostEqual(float(v_cmd[0, 0]), 1.0, places=5)
        self.assertAlmostEqual(float(ycmd[0]), -0.3, places=5)
        self.assertFalse(bool(info["scan"][0]))
        epoch = int(pipe.lmap.epoch[0])
        pipe.reset_map(torch.tensor([0]), p, t=0.2)                                # map reset -> new scan
        self.assertEqual(int(pipe.modes.mode[0]), PA.SCAN)
        self.assertEqual(int(pipe.lmap.epoch[0]), epoch + 1)
        self.assertEqual(int(pipe.modes.scan_entries[0]), 2)

    def test_bench_scan_takes_about_4s_before_translation(self):
        res = {}
        for scan in (True, False):
            cfg = Bn.BenchConfig(num_envs=3, seed=4, behaviour="reckless")
            cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, scan_enable=scan))
            res[scan] = Bn.run_batch(cfg, filter_level="OFF", max_steps=55)
        on, off = res[True], res[False]
        for e in range(3):
            self.assertGreaterEqual(float(on["t_first_move"][e]), 3.9)             # yaw lag + 1-2 step delay
            self.assertLessEqual(float(on["t_first_move"][e]), 4.8)
            self.assertLessEqual(float(off["t_first_move"][e]), 0.3)               # positive control: no scan
        self.assertTrue(all(int(x) == 1 for x in on["scan_done"]))
        self.assertTrue(all(40 <= int(x) <= 48 for x in on["scan_steps"]))
        self.assertEqual(int(off["scan_steps"].sum()), 0)


class ColdStartTest(unittest.TestCase):
    """D-2026-12-01-2: with the 0.20 m free sphere a cold map blocks every start; the scan fills it."""

    SCENE = [(3.0, 1.0, 0.15), (2.0, -1.5, 0.12), (-1.5, 0.5, 0.15), (0.5, 2.2, 0.15), (-0.5, -2.4, 0.12)]

    def reachable(self, m, p, fs):
        """Planner A's reach test (LocalMotionA._search): headings whose 1.5 m corridor is free of the inflated
        occupied-or-unknown grid outside the free sphere."""
        cls = m.classes(0.0)
        blk = PL.blocked_grid(m, cls, 0.30, True, free_sphere_centre_O=p, free_sphere_r_m=fs, inflate_z_m=0.10)
        lm = PA.LocalMotionA(1, PA.PlannerConfig())
        frac = torch.linspace(0.15, 1.0, 8)
        seg = p[:, None, None, :2] + lm.offs[None, 1:, None, :] * frac[None, None, :, None]       # [1, 12, 8, 2]
        segz = torch.cat([seg, p[:, None, None, 2:3].expand(1, 12, 8, 1)], -1)
        return int((~m.window_lookup(blk, segz.reshape(1, -1, 3)).reshape(1, 12, 8).any(-1)).sum())

    def test_cold_start_blocked_at_020_until_the_scan(self):
        """R6 at 1.0 m/s in 8 directions from the start position: after one frame the 0.20 m sphere leaves nothing
        feasible, not even braking (NO_FEASIBLE: the stopping rollouts leave the sphere into unseen space); 0.60 m
        accepts every direction (it hides the unseen space, the X1 hazard); after one full scan 0.20 m accepts every
        direction. (From rest every rollout is short and stays inside the sphere, so this is a start at speed.)"""
        scene = TF.bars_scene(self.SCENE)
        p = torch.tensor([[0.0, 0.0, 1.5]])
        cold = LM.LocalMap(1, LM.MapConfig())
        cold.reset(torch.tensor([0]), p)
        TF.integrate(cold, scene, p, 0.0)
        scanned = LM.LocalMap(1, LM.MapConfig())
        scanned.reset(torch.tensor([0]), p)
        for k in range(41):                                          # one full turn at 90 deg/s, 10 Hz
            TF.integrate(scanned, scene, p, k * math.radians(9.0), t=0.1 * k)

        def accepted(m, fs, mode="voxel"):
            ok, reasons = 0, []
            for k in range(8):
                a = k * math.pi / 4
                vd = torch.tensor([[math.cos(a), math.sin(a), 0.0]])
                _, _, info = TF.filt("R6", m, p, vd.clone(), vd, fs=fs, free_sphere_mode=mode)
                ok += int(bool(info["r6"]["normal_ok"][0, 0]))
                reasons.append(int(info["reason"][0]))
            return ok, reasons
        n, reasons = accepted(cold, 0.20)
        self.assertEqual(n, 0)                                       # positive control of the problem
        self.assertEqual(reasons, [SF.REASON_NO_FEASIBLE] * 8)
        self.assertEqual(accepted(cold, 0.60, "point")[0], 8)        # r2 point rule at 0.60 hides the unseen space
        self.assertLess(accepted(cold, 0.60)[0], 8)                  # the voxel rule does not
        n, reasons = accepted(scanned, 0.20)
        self.assertEqual(n, 8)                                       # with the scan the same start moves
        self.assertEqual(reasons, [SF.REASON_NONE] * 8)

    def test_planner_reach_test_stays_blocked_finding(self):
        """Finding (2026-12-01), not a requirement: planner A's own reach test (the QS requester) dilates the unknown
        grid by one voxel vertically, into layers the camera never sees near the vehicle (rays steeper than ~10 deg up
        with no hit are sky = invalid, and the near field below the camera is outside the VFOV). In this open scene no
        1.5 m corridor is reachable after the scan either, with 0.20 or 0.60 m; R6's band (+-0.10 m, no dilation) is
        fully observed by the same scan (nearest unknown column >= 1 m)."""
        scene = TF.bars_scene(self.SCENE)
        p = torch.tensor([[0.0, 0.0, 1.5]])
        m = LM.LocalMap(1, LM.MapConfig())
        m.reset(torch.tensor([0]), p)
        for k in range(41):
            TF.integrate(m, scene, p, k * math.radians(9.0), t=0.1 * k)
        self.assertEqual(self.reachable(m, p, 0.20), 0)
        self.assertEqual(self.reachable(m, p, 0.60), 0)
        _, unk = SF.band_slabs(m, m.classes(4.0), p[:, 2], 0.10)
        (d,) = SF.slab_distance([unk], m.origin, 0.1, p[:, None, :2], 1.0, outside=(True,))
        self.assertGreaterEqual(float(d[0, 0]), 1.0)
        self.assertGreater(self.reachable(m, p, 1.2), 0)             # positive control: the reach test can pass

    def test_unseen_bar_beside_a_blind_strafe(self):
        """Option A (2026-12-01): with the voxel free sphere a blind strafe toward a never-seen bar is blocked at the
        start (0.20 m); after the scan the same strafe runs through the scanned free space and stops short of the
        (now mapped) bar. Positive control: the r2 point rule creeps into the bar without the scan (0.5 m/s at 0.20 m)."""
        scene = TF.bars_scene([(0.0, 2.0, 0.15), (4.0, 3.0, 0.15)])

        def strafe(yaw):
            dy = math.atan2(math.sin(-float(yaw[0])), math.cos(-float(yaw[0])))
            return torch.tensor([[0.0, 1.0, 0.0]]), torch.tensor([2.0 * dy])

        def run(fs, scan, mode):
            log, _ = closed_loop(scene, "R6", fs, scan, strafe, 75, mode=mode)
            clr = min(float(S.nearest_surface_distance(scene, lp[0][:, None, :])[0, 0]) for lp in log)
            return clr, float(log[-1][0][0, 1]), max(sp for _, sp, _, _ in log[5:20])
        clr, y_end, _ = run(0.20, False, "voxel")
        self.assertGreater(clr, 0.30)                                # never close to the unseen bar
        self.assertLess(y_end, 0.35)                                 # blocked: no creep into never-seen space
        clr, y_end, _ = run(0.20, True, "voxel")
        self.assertGreater(clr, 0.30)                                # stopped short of the mapped bar
        self.assertGreater(y_end, 1.0)                               # moved through the scanned free space
        clr, _, v_creep = run(0.20, False, "point")
        self.assertLess(clr, 0.18)                                   # positive control: the r2 rule crept into it
        self.assertLess(v_creep, 0.8)                                # slow creep, not the 1.0 m/s request


# ==== command frame C-H and arc rollouts =============================================================================
class ArcTest(unittest.TestCase):
    def test_bench_dynamics_follow_the_predicted_arc(self):
        """C-H: a constant heading-frame command with a constant yaw rate is an arc in the bench dynamics, and
        rollout_points predicts it (matched tau, latency 0, check_dt = substep)."""
        r, sp, tau = math.radians(90.0), 1.2, 0.25
        bc = Bn.BenchConfig(num_envs=1)                              # dt 0.1, 5 substeps (h = 0.02 s)
        p, v = torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([[sp, 0.0, 0.0]])
        yaw, yr = torch.zeros(1), torch.tensor([r])                  # already turning: no yaw lag
        cmd = torch.tensor([[sp, 0.0, 0.0, r]])                      # heading frame
        path, path_o = [], []
        po, vo, yo, ro = p.clone(), v.clone(), yaw.clone(), yr.clone()
        for _ in range(5):                                           # 0.5 s
            p, v, yaw, yr, _ = Bn.dynamics_step(p, v, yaw, yr, cmd, torch.tensor([tau]), torch.ones(1, dtype=torch.bool), bc)
            path.append(p[0, :2].clone())
            po, vo, yo, ro = Bn.dynamics_step(po, vo, yo, ro, cmd, torch.tensor([tau]), torch.ones(1, dtype=torch.bool),
                                              replace(bc, command_frame="O"))[:4]
            path_o.append(po[0, :2].clone())
        fc = SF.FilterConfig(tau_v_s=tau, check_dt_s=0.02, control_period_s=1.0, horizon_s=0.5, brake_mps2=5.0)
        pts = SF.rollout_points(torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([[sp, 0.0, 0.0]]),
                                torch.tensor([[[sp, 0.0]]]), fc, latency_s=0.0, yaw_rate=torch.tensor([r]))[0, 0, :, :2]
        pred = pts[4::5]                                             # every 5th point = every 0.1 s
        err = max(float((a - b).norm()) for a, b in zip(path, pred))
        self.assertLess(err, 0.01)                                   # the draft's 1 cm criterion (here ~1e-6)
        chord_dev = abs(float(path[-1][1]))
        self.assertGreater(chord_dev, 0.10)                          # non-vacuous: a real arc
        self.assertLess(abs(float(path_o[-1][1])), 1e-6)             # legacy O frame: straight (no arc at all)
        straight = SF.rollout_points(torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([[sp, 0.0, 0.0]]),
                                     torch.tensor([[[sp, 0.0]]]), fc, latency_s=0.0)[0, 0, 4::5, :2]
        self.assertGreater(max(float((a - b).norm()) for a, b in zip(path, straight)), 0.10)

    def test_arc_around_a_bar_is_judged_by_the_curved_path(self):
        r, sp = math.radians(90.0), 1.2
        fc = SF.FilterConfig(level="R6_ORACLE", control_period_s=1.0)     # command held 1 s: a long arc
        p0, v0 = torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([[sp, 0.0, 0.0]])
        c = torch.tensor([[[sp, 0.0]]])
        arc = SF.rollout_points(p0, v0, c, fc, latency_s=0.2, yaw_rate=torch.tensor([r]))[0, 0]
        chord = SF.rollout_points(p0, v0, c, fc, latency_s=0.2)[0, 0]
        # bar A on the straight chord, far from the arc; bar B on the arc, far from the chord (radius 0.10 m)
        a_xy, b_xy = torch.tensor([1.40, 0.0]), torch.tensor([0.75, 0.55])

        def dmin(path, xy, rad=0.10):
            return float((path[:, :2] - xy).norm(dim=-1).min()) - rad
        self.assertLess(dmin(chord, a_xy), fc.hard_r_m)            # preconditions (non-vacuous geometry)
        self.assertGreater(dmin(arc, a_xy), fc.soft_r_m + 0.05)
        self.assertLess(dmin(arc, b_xy), fc.hard_r_m)
        self.assertGreater(dmin(chord, b_xy), fc.soft_r_m + 0.05)
        res = {}
        for name, xy in (("A", a_xy), ("B", b_xy)):
            scene = TF.bars_scene([(float(xy[0]), float(xy[1]), 0.10)])
            for arcs in (True, False):
                x = SF.FilterInputs(t=0.0, p=p0, v=v0, yaw=torch.zeros(1), v_des=torch.tensor([[sp, 0.0, 0.0]]),
                                    half_fov=CAM.hfov_rad / 2, oracle_scene=scene, oracle_latency_s=torch.tensor([0.2]),
                                    yaw_rate_cmd=torch.tensor([r]))
                _, info = SF.apply(replace(fc, arc_rollouts=arcs), x)
                res[(name, arcs)] = bool(info["r6"]["normal_ok"][0, 0])
        self.assertTrue(res[("A", True)])        # the arc passes bar A: accepted
        self.assertFalse(res[("A", False)])      # the straight chord would reject it
        self.assertFalse(res[("B", True)])       # the arc hits bar B: rejected
        self.assertTrue(res[("B", False)])       # the straight chord would accept it (unsafe)
        # the executed C-H path (command held with the yaw rate) indeed comes close to B and not to A
        bc = Bn.BenchConfig(num_envs=1)
        p, v, yaw, yr = p0.clone(), v0.clone(), torch.zeros(1), torch.tensor([r])
        cmd = torch.tensor([[sp, 0.0, 0.0, r]])
        path = []
        for _ in range(12):
            p, v, yaw, yr, _ = Bn.dynamics_step(p, v, yaw, yr, cmd, torch.tensor([0.25]), torch.ones(1, dtype=torch.bool), bc)
            path.append(p[0].clone())
        path = torch.stack(path)
        self.assertLess(dmin(path, b_xy), fc.soft_r_m)
        self.assertGreater(dmin(path, a_xy), fc.soft_r_m)

    def test_pipeline_returns_the_heading_frame_command(self):
        pipe = PL.VNextPipeline(1, PL.PipelineConfig(filter_cfg=SF.FilterConfig(level="OFF")), cam=CAM)
        scene = TF.bars_scene([(30.0, 30.0, 0.1)])
        p, yaw = torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([0.7])
        pipe.reset(torch.tensor([0]), p)
        out = pipe.step(frame(scene, p, torch.zeros(1, 3), yaw, torch.zeros(1), 0.0), build_obs=False)
        v_cmd, _, info = pipe.command(out, torch.tensor([[1.0, 0.0, 0.0]]), torch.zeros(1), allow_latch=False)
        vh = info["v_cmd_H"][0]
        self.assertAlmostEqual(float(vh[0]), math.cos(0.7), places=5)
        self.assertAlmostEqual(float(vh[1]), -math.sin(0.7), places=5)
        c, s_ = math.cos(0.7), math.sin(0.7)                     # re-rotated with the same yaw: the O command back
        self.assertAlmostEqual(c * float(vh[0]) - s_ * float(vh[1]), float(v_cmd[0, 0]), places=5)
        self.assertAlmostEqual(s_ * float(vh[0]) + c * float(vh[1]), float(v_cmd[0, 1]), places=5)


# ==== option A: commands in flight during the latency ================================================================
class InflightTest(unittest.TestCase):
    def test_inflight_rollout_matches_the_bench(self):
        """The latency segment rolls out the commands already sent: with matched tau the rollout equals the bench
        dynamics executing them (delay 2) and then the candidate; the previous held-velocity model does not."""
        bc = Bn.BenchConfig(num_envs=1)
        sent = torch.tensor([[[1.2, 0.0, 0.0], [0.6, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]])   # k-1, k-2
        cand = torch.tensor([[[1.2, 0.3]]])
        p, v, yaw, yr = torch.tensor([[0.0, 0.0, 1.5]]), torch.zeros(1, 3), torch.zeros(1), torch.zeros(1)
        path = []
        for applied in (torch.tensor([[0.6, 0.0, 0.0, 0.0]]), torch.tensor([[1.2, 0.0, 0.0, 0.0]]),
                        torch.tensor([[1.2, 0.3, 0.0, 0.0]])):
            for _ in range(bc.substeps):
                p, v, yaw, yr, _ = Bn.dynamics_step(p, v, yaw, yr, applied, torch.tensor([0.25]),
                                                    torch.ones(1, dtype=torch.bool), replace(bc, substeps=1, dt=0.02))
                path.append(p[0, :2].clone())
        path = torch.stack(path)                                                   # 15 substeps = 0.3 s
        fc = SF.FilterConfig(tau_v_s=0.25, check_dt_s=0.02, horizon_s=0.3, brake_mps2=5.0)
        x = SF.FilterInputs(t=0.0, p=torch.tensor([[0.0, 0.0, 1.5]]), v=torch.zeros(1, 3), yaw=torch.zeros(1),
                            v_des=torch.zeros(1, 3), half_fov=0.5, sent_cmds_H=sent)
        new = SF.rollout_points(x.p, x.v, cand, fc, inflight=SF.inflight_of(fc, x, 0.2))[0, 0, :, :2]
        old = SF.rollout_points(x.p, x.v, cand, fc, latency_s=0.2)[0, 0, :, :2]
        self.assertLess(float((new - path).norm(dim=-1).max()), 1e-4)
        self.assertGreater(float((old - path).norm(dim=-1).max()), 0.05)          # the old model misses the motion
        self.assertGreater(float(path[-1, 0]), 0.10)                                # non-vacuous: it moved

    def test_accelerating_on_sent_commands_is_predicted(self):
        """The validation crash mechanism in one step: at 0.3 m/s with two 1.2 m/s commands already sent toward a bar
        0.60 m ahead (surface), the old model accepts a 1.2 m/s request whose execution reaches crash distance; the
        in-flight model refuses it. Positive control: a bar 0.25 m farther is accepted by both."""
        p, v = torch.tensor([[0.0, 0.0, 1.5]]), torch.tensor([[0.3, 0.0, 0.0]])
        sent = torch.tensor([[[1.2, 0.0, 0.0], [1.2, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]])
        out = {}
        for bx in (0.70, 0.95):
            scene = TF.bars_scene([(bx, 0.0, 0.10)])
            for infl in (True, False):
                x = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=torch.tensor([[1.2, 0.0, 0.0]]),
                                    half_fov=0.5, oracle_scene=scene, oracle_latency_s=torch.tensor([0.2]),
                                    yaw_rate_cmd=torch.zeros(1), sent_cmds_H=sent)
                _, info = SF.apply(SF.FilterConfig(level="R6_ORACLE", inflight_rollout=infl), x)
                out[(bx, infl)] = bool(info["r6"]["normal_ok"][0, 0])
            bc = Bn.BenchConfig(num_envs=1)
            pp, vv, yy, rr = p.clone(), v.clone(), torch.zeros(1), torch.zeros(1)
            mn = 9.0
            for k in range(20):                     # the plant: the two sent commands, the accepted request, then 0
                a = torch.tensor([[1.2, 0.0, 0.0, 0.0]]) if k < 3 else torch.zeros(1, 4)
                pp, vv, yy, rr, _ = Bn.dynamics_step(pp, vv, yy, rr, a, torch.tensor([0.25]),
                                                     torch.ones(1, dtype=torch.bool), bc)
                mn = min(mn, float(S.nearest_surface_distance(scene, pp[:, None, :])[0, 0]))
            out[(bx, "gt")] = mn
        self.assertTrue(out[(0.70, False)])                  # old model: accepted ...
        self.assertLess(out[(0.70, "gt")], 0.18)             # ... and executing it reaches crash distance
        self.assertFalse(out[(0.70, True)])                  # in-flight model: refused
        self.assertTrue(out[(0.95, True)] and out[(0.95, False)])   # positive control
        self.assertGreater(out[(0.95, "gt")], 0.30)

    def test_pipeline_keeps_the_sent_commands(self):
        pipe = PL.VNextPipeline(1, PL.PipelineConfig(filter_cfg=SF.FilterConfig(level="OFF")), cam=CAM)
        scene = TF.bars_scene([(30.0, 30.0, 0.1)])
        p = torch.tensor([[0.0, 0.0, 1.5]])
        pipe.reset(torch.tensor([0]), p)
        seen = []
        pipe.filter_hook = lambda fx, fc, vo, fi: seen.append(fx.sent_cmds_H.clone())
        for k, vx in enumerate((0.3, 0.6, 0.9)):
            out = pipe.step(frame(scene, p, torch.zeros(1, 3), torch.zeros(1), torch.zeros(1), 0.1 * k), build_obs=False)
            pipe.command(out, torch.tensor([[vx, 0.0, 0.0]]), torch.tensor([0.1 * (k + 1)]), allow_latch=False)
        self.assertEqual(seen[0].abs().sum().item(), 0.0)                          # nothing sent before step 0
        self.assertAlmostEqual(float(seen[2][0, 0, 0]), 0.6, places=5)             # most recent first
        self.assertAlmostEqual(float(seen[2][0, 1, 0]), 0.3, places=5)
        self.assertAlmostEqual(float(seen[2][0, 0, 2]), 0.2, places=5)             # with its yaw rate
        self.assertTrue(PL.VNextPipeline(1, PL.PipelineConfig(filter_cfg=SF.FilterConfig(level="R6"))).cfg.planner_cfg.scan_enable)
        self.assertFalse(PL.VNextPipeline(1, PL.PipelineConfig()).cfg.planner_cfg.scan_enable)   # R4 default: off


# ==== end at FINAL entry, deadlock record ============================================================================
class OutcomeAndDeadlockTest(unittest.TestCase):
    def test_final_reached_priority(self):
        oc = torch.tensor([OR.CRASH, OR.CONTACT, OR.OUT_OF_BOUNDS, OR.NONE, OR.TIMEOUT, OR.NONE, OR.TIMEOUT])
        fin = torch.tensor([True, True, True, True, True, False, False])
        alive = torch.tensor([True] * 6 + [True])
        out = Bn.final_reached_outcome(oc, fin, alive).tolist()
        self.assertEqual(out, [OR.CRASH, OR.CONTACT, OR.OUT_OF_BOUNDS, OR.FINAL_REACHED, OR.FINAL_REACHED, OR.NONE,
                               OR.TIMEOUT])
        self.assertEqual(OR.OUTCOME_NAMES[OR.FINAL_REACHED], "final_reached")

    def test_bench_ends_at_final_entry(self):
        res = {}
        for end in (True, False):
            cfg = Bn.BenchConfig(num_envs=4, seed=2, hidden="any", target_dist_range=(3.0, 3.5), end_at_final=end)
            res[end] = Bn.run_batch(cfg, filter_level="OFF", max_steps=110)
        on, off = res[True], res[False]
        fin_on = [i for i in range(4) if int(on["outcome"][i]) == OR.FINAL_REACHED]
        self.assertGreater(len(fin_on), 0)                                        # non-vacuous
        for i in fin_on:
            self.assertAlmostEqual(float(on["t_end"][i]), float(on["t_first_final"][i]) + 0.1, places=4)
            self.assertNotEqual(int(off["outcome"][i]), OR.FINAL_REACHED)         # positive control: option off
            self.assertGreater(int(off["alive_steps"][i]), int(on["alive_steps"][i]))

    def test_deadlock_step_definition(self):
        R = SF
        alive = torch.ones(7, dtype=torch.bool)
        zero = torch.tensor([True, True, True, True, False, True, True])
        scan = torch.tensor([False, False, False, False, False, True, False])
        reason = torch.tensor([R.REASON_NO_FEASIBLE, R.REASON_BRAKE, R.REASON_BRAKE, R.REASON_NONE, R.REASON_NO_FEASIBLE,
                               R.REASON_NO_FEASIBLE, R.REASON_NONE])
        hold = torch.tensor([False, False, False, False, False, False, True])
        req = torch.tensor([False, True, False, True, True, True, False])
        broad, nh = Bn.deadlock_step(alive, zero, scan, reason, hold, req)
        self.assertEqual(broad.tolist(), [True, True, False, False, False, False, True])
        self.assertEqual(nh.tolist(), [True, False, False, False, False, False, True])

    def test_bench_deadlock_run_record(self):
        out = {}
        for lvl in ("R3", "OFF"):                   # a constant forward request (reckless), no scan, no RECOVER
            cfg = Bn.BenchConfig(num_envs=2, seed=6, behaviour="reckless")
            out[lvl] = Bn.run_batch(cfg, filter_level=lvl, max_steps=70)
        r3, off = out["R3"], out["OFF"]
        self.assertGreaterEqual(int(r3["deadlock_run_max_steps"].min()), 50)      # R3: invalid-at-MinZ blocks all
        self.assertTrue(bool(Bn.deadlock_flags(r3).all()))
        self.assertGreaterEqual(int(r3["deadlock_runs_ge"].min()), 1)
        self.assertEqual(int(off["deadlock_run_max_steps"].max()), 0)             # positive control: OFF never
        self.assertFalse(bool(Bn.deadlock_flags(off).any()))
        res = {"end_mode": torch.tensor([PA.HOLD, PA.SEARCH]), "deadlock_run_max_steps": torch.tensor([3, 3]),
               "deadlock_run_steps": 50, "planner_like": True}
        self.assertEqual(Bn.deadlock_flags(res).tolist(), [True, False])           # ends in HOLD


# ==== T-GT2 and ORACLE-L =============================================================================================
class GTIsolationFTest(unittest.TestCase):
    ARMS = ("OFF", "S0", "S0b", "R1", "R2", "R3", "R4", "R5", "R6", "R6_ORACLE_L")

    def _run(self, level, hook, steps):
        cfg = Bn.BenchConfig(num_envs=3, seed=9)
        cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, reach_check=False, recover_enable=True))
        tr = {"f_io": []}
        Bn.run_batch(cfg, filter_level=level, max_steps=steps, scene_hook=hook, trace=tr)
        return tr

    def test_t_gt2_f_inputs_and_outputs_carry_no_ground_truth(self):
        steps = 40
        base = {lvl: self._run(lvl, None, steps) for lvl in self.ARMS}
        P = torch.stack(base["R4"]["p"], 0)
        info = {"targets": 0, "bars": 0}

        def far_hook(scene):                    # hidden target and far bars move (outside every sensor's reach)
            N = scene.num_envs
            start = torch.tensor([[0.0, 0.0, 1.5]]).repeat(N, 1)
            los = DE.bar_scene_los(scene)
            base_t = scene.target_p.clone()
            moved = torch.zeros(N, dtype=torch.bool)
            for rad in (0.4, 0.8):
                for k in range(8):
                    a = k * math.pi / 4
                    c = base_t + torch.tensor([rad * math.cos(a), rad * math.sin(a), 0.0])
                    clr = (scene.bar_xy - c[:, None, :2]).norm(dim=-1) - scene.bar_r
                    clr = torch.where(scene.bar_r > 0, clr, torch.full_like(clr, 1e9)).min(-1).values
                    ok = ~moved & los(start, c[:, None, :])[:, 0] & (clr > 0.6) & (c[:, :2].abs().max(-1).values < 19)
                    scene.target_p[ok] = c[ok]
                    moved |= ok
            info["targets"] = int(moved.sum())
            for e in range(N):
                d = (scene.bar_xy[e][:, None, :] - P[:, e, None, :2].transpose(0, 1)).norm(dim=-1).min(-1).values
                far = (d > 21.5) & (scene.bar_r[e] > 0)
                scene.bar_xy[e, far, 0] += 0.5
                info["bars"] += int(far.sum())

        def near_hook(scene):                   # positive control: bars within 6 m of the start move
            near = (scene.bar_xy.norm(dim=-1) < 6.0) & (scene.bar_r > 0)
            scene.bar_xy[near] += torch.tensor([0.3, 0.3])
        compared = {}
        for lvl in self.ARMS:
            pert = self._run(lvl, far_hook, steps)
            a, b = base[lvl], pert
            self.assertGreater(info["targets"], 0)
            self.assertGreater(info["bars"], 0)
            n = 0
            for e in range(3):
                for k in range(min(len(a["f_io"]), len(b["f_io"]))):
                    if bool(a["det"][k][e] or b["det"][k][e] or a["target_in_depth"][k][e] or b["target_in_depth"][k][e]):
                        break
                    self.assertEqual(a["f_io"][k][e], b["f_io"][k][e], msg="%s env %d step %d" % (lvl, e, k))
                    n += 1
            compared[lvl] = n
            self.assertGreaterEqual(n, 60, msg=lvl)                               # non-vacuous
            pos = self._run(lvl, near_hook, steps)
            diff = sum(int(a["f_io"][k][e] != pos["f_io"][k][e]) for k in range(steps) for e in range(3))
            self.assertGreater(diff, 0, msg=lvl)                                   # a visible change alters F's I/O

    def test_oracle_l_uses_only_the_true_delay(self):
        seen = []
        cfg = Bn.BenchConfig(num_envs=2, seed=3)
        pipe_hook = []
        orig = PL.VNextPipeline.__init__

        def init(self, *a, **k):
            orig(self, *a, **k)
            pipe_hook.append(self)
            self.filter_hook = lambda fx, fc, vo, fi: seen.append((fx.oracle_scene, fx.oracle_latency_s.clone(),
                                                                   fx.p.clone(), fx.grid_map is not None))
        with mock.patch.object(PL.VNextPipeline, "__init__", init):
            res = Bn.run_batch(cfg, filter_level="R6_ORACLE_L", max_steps=3)
        self.assertEqual(len(seen), 3)
        for scene, lat, p, has_map in seen:
            self.assertIsNone(scene)                                              # no ground-truth geometry
            self.assertTrue(has_map)                                              # the estimated map
            self.assertTrue(torch.allclose(lat, res["delay_steps"].float() * 0.1))  # the true per-env delay
        # the rule differs from R6 only through the latency: a synthetic case where it decides differently
        m = TF.approach_map(TF.bars_scene([(1.30, 0.0, 0.10)]), (0.0, 0.3, 0.6))
        p, v = torch.tensor([[0.6, 0.0, 1.5]]), torch.tensor([[0.8, 0.0, 0.0]])
        m.recentre(p)
        cls = m.classes(0.0)
        out = {}
        for lvl, lat in (("R6", None), ("R6_ORACLE_L", 0.1)):
            x = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=torch.tensor([[0.8, 0.0, 0.0]]),
                                half_fov=CAM.hfov_rad / 2, grid_map=m, map_classes=cls,
                                oracle_latency_s=None if lat is None else torch.tensor([lat]))
            _, info = SF.apply(SF.FilterConfig(level=lvl, latency_s=0.2), x)
            out[lvl] = info["r6"]["rollout_min_occ"][0, 0].item()
        self.assertGreater(out["R6_ORACLE_L"], out["R6"])                         # shorter true delay -> more room


# ==== runner and analysis ============================================================================================
def _runner():
    return _module("vnext_x2f_run_under_test", "tools/vnext_x2f_run.py")


def _analysis():
    return _module("vnext_x2f_analyse_under_test", "tools/vnext_x2f_analyse.py")


class StatisticsTest(unittest.TestCase):
    def test_wilson_mcnemar_bootstrap_km(self):
        lo, hi = X.wilson(0, 256)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.0148, places=3)
        self.assertEqual(X.mcnemar_exact(0, 0), 1.0)
        self.assertLess(X.mcnemar_exact(0, 10), 0.01)
        self.assertGreater(X.mcnemar_exact(5, 6), 0.9)
        a = [1] * 30 + [0] * 226
        b = [0] * 256
        c = X.paired_bootstrap(a, b, "t")
        self.assertAlmostEqual(c["diff"], 30 / 256)
        self.assertGreater(c["lo"], 0.0)
        self.assertEqual(X.paired_bootstrap(a, b, "t"), c)                        # deterministic
        z = X.paired_bootstrap(b, b, "z")
        self.assertEqual((z["lo"], z["hi"]), (0.0, 0.0))
        with self.assertRaises(ValueError):
            X.paired_bootstrap(a, b[:-1], "u")
        self.assertEqual(X.km_median([1, 2, 3, 4], [True] * 4), 2)
        self.assertIsNone(X.km_median([1, 2, 3, 4], [True, False, False, False]))

    def _cells(self, crash, deadlock, share=0.05, req="Q1", seeds=X.SEALED_SEEDS, arm="R6", n=32, fault=False):
        cells = []
        for s in seeds:
            ep = {"n": n}
            cr = [i < crash * n for i in range(n)]
            dl = [i < deadlock * n for i in range(n)]
            zero = [0] * n
            ep.update({"crash": cr, "deadlock": dl, "contact": [False] * n, "out_of_bounds": [False] * n,
                       "final_reached": [False] * n, "timeout": [not x for x in cr], "deadlock_nfhold": dl,
                       "no_feasible_steps": zero, "pre_final_share": [share] * n,
                       "pre_search_interv_steps": zero, "pre_search_steps": zero, "pre_track_interv_steps": zero,
                       "pre_track_steps": zero, "intervention_mean_mps": [0.0] * n, "min_clear": [0.3] * n,
                       "t_first_det": [None] * n, "t_end": [60.0] * n, "inside_soft_steps": [1] * n,
                       "inside_hard_steps": zero, "escape_steps": [1] * n, "recover_entries": zero,
                       "recover_exits": zero, "recover_timeouts": zero, "recover_steps": zero, "hold_steps": zero,
                       "scan_steps": [43] * n, "scan_entries": [1] * n, "scan_done": [1] * n, "scan_timeouts": zero,
                       "deadlock_run_max_s": [0.0] * n})
            cells.append({"cell": {"arm": arm, "requester": req, "dvar": "D0", "seed": s}, "episodes": ep,
                          "run": {"host_fault": fault}})
        return cells

    def _world(self, r6_crash=0.0, known_bad=0.9, hover_crash=0.0, r6_share=0.05, fault=False, r6_q3_dl=0.0):
        c = []
        c += self._cells(0.0, 0.30, arm="R4") + self._cells(r6_crash, 0.0, arm="R6", fault=fault)
        c += self._cells(0.0, 0.0, arm="OFF") + self._cells(0.0, 0.0, arm="ORACLE_I")
        c += self._cells(0.0, 0.0, arm="R6", req="QS", share=r6_share)
        for q in ("Q2", "Q3", "Q4"):
            c += self._cells(0.0, 0.2, arm="R4", req=q, seeds=X.SEALED_SEEDS_HALF)
            c += self._cells(0.0, r6_q3_dl if q == "Q3" else 0.0, arm="R6", req=q, seeds=X.SEALED_SEEDS_HALF)
        c += self._cells(known_bad, 0.0, arm="OFF", req="Q3", seeds=X.SEALED_SEEDS_HALF)
        c += self._cells(hover_crash, 0.0, arm="OFF", req="QH", seeds=X.SEALED_SEEDS_QUARTER)
        for arm in ("R6_fs60", "R6_nohold"):
            c += self._cells(0.0, 0.0, arm=arm, seeds=X.SEALED_SEEDS_HALF)
        c += self._cells(0.0, 0.0, arm="R6_fs60", req="Q4", seeds=X.SEALED_SEEDS_HALF)
        meta = {i: cc["run"] for i, cc in enumerate(c)}
        return X.decisions(X.group_episodes(c), meta, {"tests_pass": True})

    def test_decision_rules(self):
        d = self._world()
        self.assertEqual(d["validity"], "VALID")
        self.assertEqual(d["D2"]["label"], "ADOPT")                               # positive control
        self.assertEqual(d["D3"]["label"], "FS_020_KEPT")                         # fs60 not lower in deadlock
        self.assertEqual(d["D4"]["label"], "HOLD_KEPT")
        self.assertIn("R6", d["D5"]["pareto_Q1"])
        self.assertEqual(self._world(r6_crash=0.06)["D2"]["label"], "NOT_ADOPTED")             # crash margin
        self.assertEqual(self._world(r6_share=0.2)["D2"]["label"], "ADOPT_BLOCKED_BY_INTERVENTION")
        self.assertEqual(self._world(r6_q3_dl=0.5)["D2"]["label"], "NOT_ADOPTED")             # rank reversal
        bad = self._world(known_bad=0.3)
        self.assertEqual(bad["validity"], "INVALID")                              # the known-bad control must fail
        self.assertEqual(bad["D2"], "NOT_INTERPRETED")
        self.assertEqual(self._world(hover_crash=0.1)["validity"], "INVALID")
        self.assertEqual(self._world(fault=True)["validity"], "VOID_HOST_FAULT")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.threads = max(1, min(2, torch.get_num_threads()))

    def test_cells_and_configs(self):
        sealed = X.preregistered_cells("sealed")
        ids = [c.cell_id for c in sealed]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(c.seed in X.SEALED_SEEDS for c in sealed))
        self.assertEqual(sum(1 for c in sealed if c.block == "B1"), 4 * 8)
        val = X.preregistered_cells("validation")
        self.assertTrue(all(c.seed in X.VALIDATION_SEEDS for c in val))
        self.assertFalse(set(X.SEALED_SEEDS) & set(X.VALIDATION_SEEDS))
        cfg, lvl = X.cell_config(X.Cell("B1", "R6", "Q1", 62001), 32)
        self.assertEqual((lvl, cfg.filter_cfg.free_sphere_r_m, cfg.command_frame, cfg.end_at_final),
                         ("R6", 0.20, "H", True))
        self.assertTrue(cfg.planner_cfg.scan_enable and cfg.planner_cfg.recover_enable)
        self.assertFalse(cfg.planner_cfg.observe_clear_limit or cfg.planner_cfg.reach_check)
        self.assertTrue(X.cell_config(X.Cell("B2", "R6", "QS", 62001), 32)[0].planner_cfg.reach_check)
        self.assertEqual(X.cell_config(X.Cell("V1", "R6", "Q1", 62105, "D_noscan"), 8)[0].planner_cfg.scan_enable,
                         False)
        self.assertEqual(SF.FilterConfig().free_sphere_r_m, 0.20)                 # D-2026-12-01-2 default
        self.assertEqual(PL.PipelineConfig().reach_free_sphere_r_m, 0.60)         # R4 / R5 / planner unchanged

    def test_runner_resumes_never_overwrites_and_refuses_cuda(self):
        R = _runner()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                mock.patch.object(R, "kernel_fault_count", return_value=0):
            out = pathlib.Path(d) / "run"
            args = ["--set", "dev", "--seed-base", "17", "--envs", "1", "--episode-s", "1.5", "--threads",
                    str(self.threads), "--cell", "V1__R6__Q1__D0__*", "--cell", "V2__OFF__Q3__D0__*", "--out", str(out)]
            self.assertEqual(R.main(args), 0)
            cells = sorted((out / "cells").glob("*.json"))
            self.assertEqual(len(cells), 2)
            first = cells[0].read_bytes()
            self.assertTrue((out / "summary_dev.json").exists())
            self.assertEqual(R.main(args), 2)                                     # complete run is never rewritten
            (out / "summary_dev.json").rename(out / "moved.json")
            self.assertEqual(R.main(args), 0)                                     # resume: cells skipped
            self.assertEqual(cells[0].read_bytes(), first)
            (out / "summary_dev.json").rename(out / "moved2.json")
            changed = list(args)
            changed[changed.index("--episode-s") + 1] = "2.0"
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(R.main(changed), 2)                              # settings differ from run_config
            self.assertIn("run_config", err.getvalue())
            with self.assertRaises(FileExistsError):
                R.write_json_exclusive(cells[0], {"x": 1})
            doc = json.loads(first)
            self.assertEqual(doc["run"]["kernel_faults_before"], 0)
            self.assertEqual(doc["episodes"]["n"], 1)
        with mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "0"}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main(["--set", "dev", "--out", str(pathlib.Path(tempfile.gettempdir()) / "x")]), 2)

    def test_runner_stops_on_a_kernel_fault(self):
        R = _runner()
        args = ["--set", "dev", "--seed-base", "18", "--envs", "1", "--episode-s", "1.0", "--threads", str(self.threads),
                "--cell", "V2__OFF__QH__D0__*"]
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                contextlib.redirect_stderr(io.StringIO()):
            with mock.patch.object(R, "kernel_fault_count", side_effect=[0, 1]):
                self.assertEqual(R.main(args + ["--out", str(pathlib.Path(d) / "fault")]), 3)
            doc = json.loads(next((pathlib.Path(d) / "fault" / "cells").glob("*.json")).read_text())
            self.assertTrue(doc["run"]["host_fault"])
            with mock.patch.object(R, "kernel_fault_count", side_effect=[0, 0]):          # positive control
                self.assertEqual(R.main(args + ["--out", str(pathlib.Path(d) / "ok")]), 0)

    def test_sealed_and_validation_seed_refusals(self):
        """Refused before any marker or output exists; git_state and the pins are mocked so that this test never
        starts a real sealed run whatever the repository state."""
        R = _runner()
        files = R.SOURCE_FILES + (X.PREREG_PATH,)
        clean = {"head": "abc", "dirty_or_untracked": [], "tracked": {f: True for f in files}}
        dirty = dict(clean, dirty_or_untracked=["motar_vnext/safety_filter.py"])
        good = {f: "0" * 64 for f in R.SOURCE_FILES}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                mock.patch.object(R, "SEALED_MARKER", pathlib.Path(d) / "marker.opened"), \
                mock.patch.object(R, "pin_mismatches", return_value=[]):
            base = ["--out", str(pathlib.Path(d) / "s")]
            cases = [(["--set", "sealed", "--envs", "8"], clean, "need --envs 32"),
                     (["--set", "sealed", "--episode-s", "30"], clean, "need --envs 32"),
                     (["--set", "sealed", "--cell", "B1__*"], clean, "no --cell"),
                     (["--set", "sealed", "--allow-cuda"], clean, "--allow-cuda is not allowed"),
                     (["--set", "sealed"], dirty, "committed and unmodified"),
                     (["--set", "dev", "--seed-base", "62001"], clean, "only with --set sealed"),
                     (["--set", "dev", "--seed-base", "62105"], clean, "only with --set validation"),
                     (["--set", "dev", "--seed-base", "62101"], clean, "not reused")]
            for extra, gs, needle in cases:
                err = io.StringIO()
                with contextlib.redirect_stderr(err), mock.patch.object(R, "git_state", return_value=gs), \
                        mock.patch.object(R, "pinned_hashes", return_value=good):
                    self.assertEqual(R.main(base + extra), 2, extra)
                self.assertIn(needle, err.getvalue(), extra)
            err = io.StringIO()
            with contextlib.redirect_stderr(err), mock.patch.object(R, "git_state", return_value=clean), \
                    mock.patch.object(R, "pin_mismatches", return_value=["motar_vnext/x2f.py"]):
                self.assertEqual(R.main(base + ["--set", "sealed"]), 2)
            self.assertIn("pinned table", err.getvalue())
            self.assertFalse((pathlib.Path(d) / "marker.opened").exists())       # refusals never open the seeds
            self.assertFalse((pathlib.Path(d) / "s").exists())
            with contextlib.redirect_stdout(io.StringIO()) as so:                 # positive control: listing works
                self.assertEqual(R.main(base + ["--set", "sealed", "--list"]), 0)
            self.assertEqual(len(so.getvalue().split()), len(X.preregistered_cells("sealed")))

    def test_marker_pins_and_lock(self):
        R = _runner()
        with tempfile.TemporaryDirectory() as d:
            marker = pathlib.Path(d) / "m" / "SEALED.opened"
            a, b = pathlib.Path(d) / "a", pathlib.Path(d) / "b"
            self.assertTrue(R.sealed_open(marker, a, {"head": "x"})[0])
            self.assertTrue(R.sealed_open(marker, a, {"head": "x"})[0])           # resume / another shard
            ok, msg = R.sealed_open(marker, b, {"head": "x"})
            self.assertFalse(ok)
            self.assertIn(str(a.resolve()), msg)
            root = pathlib.Path(d)
            (root / "f.py").write_text("x = 1\n")
            doc = root / "prereg.md"
            doc.write_text("| File | SHA-256 |\n| --- | --- |\n| `f.py` | `%s` |\n" % R.sha256(root / "f.py"))
            pins = R.pinned_hashes(doc)
            self.assertEqual(R.pin_mismatches(pins, root, required=("f.py",)), [])          # positive control
            (root / "f.py").write_text("x = 2\n")
            self.assertEqual(R.pin_mismatches(pins, root, required=("f.py",)), ["f.py"])
            self.assertIn("g.py", R.pin_mismatches(pins, root, required=("f.py", "g.py")))
            lock = root / ".c.lock"
            self.assertTrue(R.take_lock(lock))
            self.assertFalse(R.take_lock(lock))                                   # held by this (live) process
            lock.write_text("999999999")                                          # a dead pid: taken over
            self.assertTrue(R.take_lock(lock))
            self.assertEqual(R.parse_shard("2/3"), (2, 3))
            with self.assertRaises(ValueError):
                R.parse_shard("4/3")


if __name__ == "__main__":
    unittest.main()
