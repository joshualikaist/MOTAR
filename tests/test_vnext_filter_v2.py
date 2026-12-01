"""Filter v2 (level R6), RECOVER / HOLD in D and the OBSERVE clearance speed limit (2026-11-30). Pure torch, CPU, fast.

Every negative check has a positive control in the same test (AGENTS.md "checks must be non-vacuous"):
- deadlock: R4 gives NO_FEASIBLE inside the bar's inflation (positive control of the failure), R6 returns an escape that
  increases the clearance and never enters HARD; a request toward the bar is rejected by R6; R6 passes a clear request;
- free sphere 0.20 vs 0.60 on a never-seen bar 0.45 m beside the vehicle: 0.60 accepts the lateral request into it,
  0.20 does not; 0.20 accepts the same request once the surroundings were observed free;
- RECOVER entry / exit / timeout rows, each with the one-step-short negative; HOLD exit; retrace waypoint and command;
- OBSERVE speed limit on and off;
- a closed loop through VNextPipeline: R4 stays stuck (NO_FEASIBLE every step), R6 leaves the SOFT envelope.
"""
from __future__ import annotations

import math
import pathlib
import sys
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import geometry as G           # noqa: E402
from motar_vnext import scene as S              # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import belief as B             # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
from motar_vnext import detector_emulator as DE  # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402

CAM = G.PinholeCamera().scaled(8)


def bars_scene(bars, target=(30.0, 30.0, 1.5)):
    xy = torch.tensor([[[x, y] for x, y, _ in bars]])
    r = torch.tensor([[rr for _, _, rr in bars]])
    return S.BarScene(bar_xy=xy, bar_r=r, bar_h=torch.full_like(r, 3.0), target_p=torch.tensor([list(target)]),
                      target_half=torch.tensor([[0.10, 0.10, 0.04]]))


def render(scene, p, yaw):
    q = G.quat_from_euler(torch.zeros(1), torch.zeros(1), torch.tensor([float(yaw)]))
    origin, R = G.camera_pose_O(CAM, p, q)
    rays = CAM.pixel_rays_C()
    dC = (rays / rays.norm(dim=-1, keepdim=True)).reshape(-1, 3)
    dirs = PL.rotate_dirs(R, dC)
    rng, kind, _ = S.raycast(scene, origin, dirs, max_range=20.0)
    rng = torch.where(~torch.isfinite(rng) & (dirs[..., 2] < 0.17), torch.full_like(rng, 30.0), rng)
    z = rng * dC[:, 2][None]
    valid = torch.isfinite(rng) & (z >= CAM.min_range_m)
    return q, origin, dirs, rng, valid, dC


def integrate(m, scene, p, yaw, t=0.0):
    _, origin, dirs, rng, valid, _ = render(scene, p, yaw)
    m.integrate(t, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid, max_range_m=5.0)
    m.mark_self_free(t, p, 0.18)


def approach_map(scene, xs, yaw=0.0):
    """LocalMap after frames along an approach on y = 0 (camera facing +x)."""
    m = LM.LocalMap(1, LM.MapConfig())
    m.reset(torch.tensor([0]), torch.tensor([[xs[0], 0.0, 1.5]]))
    for x in xs:
        p = torch.tensor([[x, 0.0, 1.5]])
        m.recentre(p)
        integrate(m, scene, p, yaw)
    return m


def filt(level, m, p, v, v_des, fs=0.60, **kw):
    cls = m.classes(0.0)
    fc = replace(SF.FilterConfig(level=level, free_sphere_r_m=fs), **kw)
    x = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=v_des, half_fov=CAM.hfov_rad / 2, grid_map=m,
                        map_classes=cls)
    x.memory_blocked = PL.blocked_grid(m, cls, fc.vehicle_r_m + fc.margin_m, True, free_sphere_centre_O=p,
                                       free_sphere_r_m=fs, inflate_z_m=fc.inflate_z_m)
    out, info = SF.apply(fc, x)
    return fc, out, info


# bar surface at x = 1.82 (voxel [1.8, 1.9), box face 1.80); vehicle at x = 1.56: 0.26 m from the surface, 0.24 m from
# the voxel box -> inside SOFT (0.30), outside HARD (0.22). This is the bench deadlock: overshoot into the inflation.
BAR_DEADLOCK = (1.97, 0.0, 0.15)
APPROACH = (0.0, 0.3, 0.6, 0.9, 1.2, 1.5)


class DistanceTest(unittest.TestCase):
    def test_slab_distance_equals_brute_force(self):
        g = torch.Generator().manual_seed(5)
        N, X, Y, v = 2, 16, 16, 0.1
        slab = torch.rand(N, X, Y, generator=g) < 0.05
        unk = torch.rand(N, X, Y, generator=g) < 0.05
        origin = torch.tensor([[3, -7], [-4, 2]])
        pts = (origin.float()[:, None, :] + torch.rand(N, 200, 2, generator=g) * 16) * v
        cap = 0.45
        d_occ, d_unk = SF.slab_distance([slab, unk], origin, v, pts, cap, outside=(False, True))
        for n in range(N):
            for name, sl, out, d in (("occ", slab, False, d_occ), ("unk", unk, True, d_unk)):
                # brute force over the window plus a 6-cell outside ring
                ii = torch.arange(-6, X + 6)
                cx, cy = torch.meshgrid(ii, ii, indexing="ij")
                inwin = (cx >= 0) & (cx < X) & (cy >= 0) & (cy < Y)
                val = torch.where(inwin, sl[n][cx.clamp(0, X - 1), cy.clamp(0, Y - 1)], torch.full_like(inwin, out))
                wx = (origin[n, 0] + cx[val]).float()
                wy = (origin[n, 1] + cy[val]).float()
                gx = ((pts[n, :, None, 0] - (wx + 0.5) * v).abs() - 0.5 * v).clamp(min=0)
                gy = ((pts[n, :, None, 1] - (wy + 0.5) * v).abs() - 0.5 * v).clamp(min=0)
                ref = torch.sqrt(gx ** 2 + gy ** 2).amin(-1).clamp(max=cap)
                self.assertLess(float((ref - d[n]).abs().max()), 1e-5, msg=name)
                self.assertGreater(int((ref < cap).sum()), 10, msg=name)       # non-vacuous: many finite distances

    def test_hard_and_soft_radii_stay_distinct(self):
        m = approach_map(bars_scene([BAR_DEADLOCK]), APPROACH)
        occ, _ = SF.band_slabs(m, m.classes(0.0), torch.tensor([1.5]), 0.10)
        pts = torch.tensor([[[1.56, 0.0], [1.60, 0.0], [1.40, 0.0]]])
        (d,) = SF.slab_distance([occ], m.origin, 0.1, pts, 0.30)
        self.assertAlmostEqual(float(d[0, 0]), 0.24, places=4)     # SOFT, not HARD
        self.assertAlmostEqual(float(d[0, 1]), 0.20, places=4)     # HARD
        self.assertAlmostEqual(float(d[0, 2]), 0.30, places=4)     # capped (0.40 m): neither


class DeadlockTest(unittest.TestCase):
    def setUp(self):
        self.scene = bars_scene([BAR_DEADLOCK])
        self.m = approach_map(self.scene, APPROACH)
        self.p = torch.tensor([[1.56, 0.0, 1.5]])
        self.m.recentre(self.p)
        self.v0 = torch.zeros(1, 3)

    def test_r4_deadlocks_r6_escapes(self):
        gt0 = float(S.nearest_surface_distance(self.scene, self.p[:, None, :])[0, 0])
        self.assertAlmostEqual(gt0, 0.26, places=4)
        for vd in ([0.5, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.5, 0.0]):
            v_des = torch.tensor([vd])
            _, out4, info4 = filt("R4", self.m, self.p, self.v0, v_des)
            self.assertEqual(int(info4["reason"][0]), SF.REASON_NO_FEASIBLE, msg=str(vd))   # positive control: deadlock
            self.assertEqual(float(out4[0, :2].norm()), 0.0)
            for fs in (0.60, 0.20):
                fc, out6, info6 = filt("R6", self.m, self.p, self.v0, v_des, fs=fs)
                d = info6["r6"]
                self.assertTrue(bool(d["inside_soft"][0]) and not bool(d["inside_hard"][0]))
                self.assertEqual(int(info6["reason"][0]), SF.REASON_ESCAPE, msg="%s fs %.2f" % (vd, fs))
                v_sel = out6[:, :2]
                self.assertGreater(float(v_sel.norm()), 0.1)
                self.assertLessEqual(float(v_sel.norm()), fc.escape_vmax_mps + 1e-6)
                # the selected rollout: clearance (map) non-decreasing after the latency and never inside HARD; GT
                # clearance of a held escape command grows
                pts = SF.rollout_points(self.p, self.v0, v_sel[:, None, :], fc)
                occ, _ = SF.band_slabs(self.m, self.m.classes(0.0), self.p[:, 2], fc.inflate_z_m)
                (dm,) = SF.slab_distance([occ], self.m.origin, 0.1, pts[0, :, :, :2].reshape(1, -1, 2), 0.30)
                self.assertGreaterEqual(float(dm.min()), fc.hard_r_m)
                self.assertTrue(bool((dm[0, 1:] >= dm[0, :-1] - 1e-4).all()))
                held = self.p[:, :2] + v_sel * 1.0
                gt1 = float(S.nearest_surface_distance(self.scene, torch.cat([held, self.p[:, 2:]], -1)[:, None])[0, 0])
                self.assertGreater(gt1, gt0 + 0.05)

    def test_candidate_toward_the_bar_is_rejected(self):
        v_des = torch.tensor([[0.5, 0.0, 0.0]])
        _, _, info = filt("R6", self.m, self.p, self.v0, v_des)
        d = info["r6"]
        self.assertFalse(bool(d["normal_ok"][0, 0]))          # the request (toward the bar)
        self.assertFalse(bool(d["escape_ok"][0, 0]))
        toward = d["candidates"][0, :, 0] > 0.05
        self.assertGreater(int(toward.sum()), 10)
        self.assertEqual(int((d["escape_ok"][0] & toward).sum()), 0)            # nothing with +x motion is allowed
        self.assertGreater(int((d["escape_ok"][0] & ~toward).sum()), 5)        # positive control: escapes exist

    def test_r6_passes_a_clear_request(self):
        p = torch.tensor([[0.3, 0.0, 1.5]])
        m = approach_map(self.scene, (0.0, 0.3))
        for v_des in (torch.tensor([[0.5, 0.0, 0.0]]), torch.tensor([[0.0, 0.0, 0.0]])):
            _, out, info = filt("R6", m, p, torch.zeros(1, 3), v_des)
            self.assertEqual(int(info["reason"][0]), SF.REASON_NONE)
            self.assertTrue(torch.allclose(out[:, :2], v_des[:, :2]))

    def test_escape_inside_hard_extension(self):
        p = torch.tensor([[1.60, 0.0, 1.5]])                    # 0.20 m from the voxel box: inside HARD
        self.m.recentre(p)
        _, out, info = filt("R6", self.m, p, self.v0, torch.zeros(1, 3))
        self.assertTrue(bool(info["r6"]["inside_hard"][0]))
        self.assertEqual(int(info["reason"][0]), SF.REASON_ESCAPE)
        self.assertLess(float(out[0, 0]), 0.0)                   # away from the bar
        _, out2, info2 = filt("R6", self.m, p, self.v0, torch.zeros(1, 3), escape_in_hard=False)
        self.assertEqual(int(info2["reason"][0]), SF.REASON_NO_FEASIBLE)   # the spec's literal rule deadlocks here

    def test_r6_oracle_same_rule_on_ground_truth(self):
        fc = SF.FilterConfig(level="R6_ORACLE")
        x = SF.FilterInputs(t=0.0, p=self.p, v=self.v0, yaw=torch.zeros(1), v_des=torch.tensor([[0.5, 0.0, 0.0]]),
                            half_fov=CAM.hfov_rad / 2, oracle_scene=self.scene, oracle_latency_s=torch.tensor([0.2]))
        out, info = SF.apply(fc, x)
        self.assertEqual(int(info["reason"][0]), SF.REASON_ESCAPE)          # 0.26 m: inside SOFT on GT too
        self.assertLess(float(out[0, 0]), 0.0)
        x.p = torch.tensor([[0.5, 0.0, 1.5]])
        out, info = SF.apply(fc, x)
        self.assertEqual(int(info["reason"][0]), SF.REASON_NONE)            # positive control: clear


class FreeSphereTest(unittest.TestCase):
    """X1 dev finding: a 0.60 m free sphere presents never-seen bars beside lateral paths as free."""

    def test_unseen_bar_beside_the_vehicle(self):
        scene = bars_scene([(0.0, 0.60, 0.15)])                # surface 0.45 m to the left, 90 deg off the camera axis
        p = torch.tensor([[0.0, 0.0, 1.5]])
        m = LM.LocalMap(1, LM.MapConfig())
        m.reset(torch.tensor([0]), p)
        integrate(m, scene, p, 0.0)
        v = torch.tensor([[0.0, 1.0, 0.0]])                     # already strafing left at 1 m/s, request: keep going
        res = {}
        for fs in (0.60, 0.20):                                # the r2 point rule (free_sphere_mode 'point')
            fc, out, info = filt("R6", m, p, v, v.clone(), fs=fs, free_sphere_mode="point")
            pts = SF.rollout_points(p, v, out[:, None, :2], fc)
            res[fs] = (int(info["reason"][0]), out[0, :2].clone(), float(S.nearest_surface_distance(scene, pts[0]).min()),
                       bool(info["r6"]["normal_ok"][0, 0]))
        self.assertEqual(res[0.60][0], SF.REASON_NONE)                      # 0.60 accepts the path into the bar
        self.assertTrue(res[0.60][3])
        self.assertLess(res[0.60][2], 0.18)                                 # GT: that rollout reaches crash distance
        self.assertNotEqual(res[0.20][0], SF.REASON_NONE)                   # 0.20 does not accept it
        self.assertFalse(res[0.20][3])
        self.assertFalse(torch.allclose(res[0.20][1], v[0, :2]))
        # option A (2026-12-01): with the voxel rule both radii refuse the request into the never-seen bar
        for fs in (0.60, 0.20):
            _, outv, infov = filt("R6", m, p, v, v.clone(), fs=fs)
            self.assertFalse(bool(infov["r6"]["normal_ok"][0, 0]), fs)
        # positive control: the same request into observed-free space (360 deg scan, no bar) is accepted with 0.20
        empty = bars_scene([(30.0, 30.0, 0.15)])
        m2 = LM.LocalMap(1, LM.MapConfig())
        m2.reset(torch.tensor([0]), p)
        for k in range(12):
            integrate(m2, empty, p, k * math.pi / 6)
        _, out2, info2 = filt("R6", m2, p, v, v.clone(), fs=0.20)
        self.assertEqual(int(info2["reason"][0]), SF.REASON_NONE)
        self.assertTrue(torch.allclose(out2[:, :2], v[:, :2]))


# ==== D: RECOVER / HOLD rows ========================================================================================
class RecoverModeTest(unittest.TestCase):
    def setUp(self, enable=True):
        self.N = 2
        self.bel = B.PresenceBelief(self.N)
        self.bel.reset(torch.arange(self.N))
        self.cfg = replace(PA.PlannerConfig(), recover_enable=enable)
        self.mm = PA.ModeMachine(self.N, self.cfg)
        self.mm.reset(torch.arange(self.N))
        self.t = 0.0
        self.p = torch.tensor([[0.0, 0.0, 1.5], [0.0, 0.0, 1.5]])
        self.track_p = torch.tensor([[2.0, 0.0, 1.5], [2.0, 0.0, 1.5]])
        self.track_active = torch.ones(self.N, dtype=torch.bool)

    def step(self, nf=(False, False), clear=(False, False), det=(False, False), p=None):
        if p is not None:
            self.p = p
        self.mm.update(self.t, det_now=torch.tensor(det), clipped=torch.zeros(self.N, dtype=torch.bool),
                       track_active=self.track_active, track_p=self.track_p, track_v=torch.zeros(self.N, 3),
                       p_est=self.p, belief=self.bel, no_feasible=torch.tensor(nf), filter_clear=torch.tensor(clear))
        self.t = round(self.t + 0.1, 6)
        return self.mm.mode.tolist()

    def to_recover(self):
        self.step()
        for _ in range(5):
            m = self.step(nf=(True, True))
        self.assertEqual(m, [PA.RECOVER, PA.RECOVER])

    def test_entry_after_half_second(self):
        self.step()
        for _ in range(4):
            m = self.step(nf=(True, True))
        self.assertEqual(m, [PA.SEARCH, PA.SEARCH])                 # 0.4 s
        m = self.step(nf=(True, False))                              # env 1: the run breaks
        self.assertEqual(m, [PA.RECOVER, PA.SEARCH])                 # env 0: 0.5 s -> RECOVER
        for _ in range(4):
            m = self.step(nf=(True, True))
        self.assertEqual(m[1], PA.SEARCH)                            # env 1: 0.4 s again, not yet
        self.assertEqual(int(self.mm.recover_entries[0]), 1)

    def test_disabled_never_recovers(self):
        self.setUp(enable=False)
        self.step()
        for _ in range(30):
            m = self.step(nf=(True, True))
        self.assertEqual(m, [PA.SEARCH, PA.SEARCH])

    def test_exit_after_one_second_clear(self):
        self.to_recover()
        for _ in range(9):
            m = self.step(clear=(True, True))
        self.assertEqual(m, [PA.RECOVER, PA.RECOVER])               # 0.9 s
        m = self.step(clear=(True, False))
        self.assertEqual(m, [PA.SEARCH, PA.RECOVER])                 # env 0: 1.0 s -> previous mode (SEARCH)
        self.assertEqual(int(self.mm.recover_exits[0]), 1)

    def test_exit_returns_to_tracking_mode_or_search(self):
        for _ in range(3):
            m = self.step(det=(True, True))
        self.assertEqual(m, [PA.OBSERVE, PA.OBSERVE])
        for _ in range(5):
            m = self.step(nf=(True, True), det=(True, True))
        self.assertEqual(m, [PA.RECOVER, PA.RECOVER])
        self.track_active = torch.tensor([True, False])
        for _ in range(10):
            m = self.step(clear=(True, True))
        self.assertEqual(m, [PA.OBSERVE, PA.SEARCH])                 # env 1: track lost -> SEARCH

    def test_timeout_to_hold_and_hold_exit(self):
        self.to_recover()
        for _ in range(49):
            m = self.step(clear=(False, False))
        self.assertEqual(m, [PA.RECOVER, PA.RECOVER])               # 4.9 s
        m = self.step(clear=(False, False))
        self.assertEqual(m, [PA.HOLD, PA.HOLD])                      # 5.0 s
        self.assertEqual(self.mm.recover_timeouts.tolist(), [1, 1])
        for _ in range(9):
            m = self.step(clear=(True, True))
        self.assertEqual(m, [PA.HOLD, PA.HOLD])
        m = self.step(clear=(True, False))
        self.assertEqual(m, [PA.SEARCH, PA.HOLD])                    # HOLD left by the same 1 s rule
        for _ in range(30):
            m = self.step(nf=(True, True))
        self.assertEqual(m[1], PA.HOLD)                              # NO_FEASIBLE does not re-enter RECOVER from HOLD

    def test_retrace_waypoint_and_command(self):
        for i in range(21):                                          # history x = 0.0 .. 2.0 along +x
            self.step(p=torch.tensor([[0.1 * i, 0.0, 1.5]] * 2))
        for _ in range(5):
            m = self.step(nf=(True, True))
        self.assertEqual(m, [PA.RECOVER, PA.RECOVER])
        wp = self.mm.recover_wp
        self.assertAlmostEqual(float(wp[0, 0]), 1.8, places=4)      # newest entry >= 0.15 m away
        n_hist = int(self.mm.hist_n[0])
        self.step(p=torch.tensor([[1.7, 0.0, 1.5]] * 2))
        self.assertEqual(int(self.mm.hist_n[0]), n_hist)             # frozen during RECOVER
        self.assertAlmostEqual(float(self.mm.recover_wp[0, 0]), 1.5, places=4)   # moves backwards only
        lm = PA.LocalMotionA(self.N, self.cfg)
        p = torch.tensor([[1.7, 0.0, 1.5]] * 2)
        yaw = torch.zeros(self.N)
        sg = PA.SubGoal(xy=self.mm.recover_wp.clone(), heading=torch.full((self.N,), math.pi),
                        v_search=torch.zeros(self.N, 3))
        v, yr = lm.act(self.mm.mode, p, yaw, self.track_p, torch.zeros(self.N, 3), sg)
        self.assertAlmostEqual(float(v[0, :2].norm()), 0.3, places=4)          # <= 0.3 m/s
        self.assertLess(float(v[0, 0]), 0.0)                                    # backwards along the path
        self.assertGreater(abs(float(yr[0])), 1.0)                              # turning to face the motion

    def test_hold_commands_zero(self):
        lm = PA.LocalMotionA(self.N, self.cfg)
        mode = torch.tensor([PA.HOLD, PA.SEARCH])
        sg = PA.SubGoal(xy=torch.zeros(self.N, 2), heading=torch.tensor([1.0, 1.0]),
                        v_search=torch.tensor([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]))
        v, yr = lm.act(mode, self.p, torch.zeros(self.N), self.track_p, torch.zeros(self.N, 3), sg)
        self.assertEqual(float(v[0].abs().sum()), 0.0)
        self.assertEqual(float(yr[0]), 0.0)
        self.assertGreater(float(v[1].abs().sum()), 0.0)            # positive control: SEARCH moves


class ObserveSpeedLimitTest(unittest.TestCase):
    def test_clearance_limit(self):
        N = 4
        for on in (True, False):
            cfg = replace(PA.PlannerConfig(), observe_clear_limit=on)
            lm = PA.LocalMotionA(N, cfg)
            mode = torch.full((N,), PA.OBSERVE)
            p = torch.tensor([[0.0, 0.0, 1.5]] * N)
            track_p = torch.tensor([[5.0, 0.0, 1.5]] * N)              # 2.5 m beyond the 2.5 m standoff: wants 1.0 m/s
            sg = PA.SubGoal(xy=torch.zeros(N, 2), heading=torch.zeros(N), v_search=torch.zeros(N, 3))
            clr = torch.tensor([2.0, 0.5, 0.3, 0.1])
            v, _ = lm.act(mode, p, torch.zeros(N), track_p, torch.zeros(N, 3), sg, clearance=clr)
            sp = v[:, :2].norm(dim=-1).tolist()
            expect = [1.0, 0.2, 0.0, 0.0] if on else [1.0] * 4
            for a, b in zip(sp, expect):
                self.assertAlmostEqual(a, b, places=4)

    def test_pipeline_map_clearance(self):
        scene = bars_scene([BAR_DEADLOCK])
        pipe = PL.VNextPipeline(1, PL.PipelineConfig(planner_cfg=replace(PA.PlannerConfig(), observe_clear_limit=True)),
                                cam=CAM)
        p = torch.tensor([[0.8, 0.0, 1.5]])
        pipe.reset(torch.tensor([0]), p)
        q, origin, dirs, rng, valid, dC = render(scene, p, 0.0)
        H, W = CAM.height, CAM.width
        z = torch.where(valid, torch.nan_to_num(rng * dC[:, 2][None], posinf=0.0), torch.zeros_like(rng))
        fr = PL.SensorFrame(t=0.0, p_est=p, q_est=q, v_est=torch.zeros(1, 3), yaw_rate_est=torch.zeros(1),
                            depth_z=z.view(1, H, W), depth_valid=valid.view(1, H, W), det=DE.empty_output(1))
        out = pipe.step(fr, build_obs=False)
        self.assertAlmostEqual(float(out.extras["clear_occ_m"][0]), 1.0, places=4)   # 1.80 - 0.80 (voxel box face)


# ==== closed loop through the pipeline =============================================================================
class ClosedLoopTest(unittest.TestCase):
    def _run(self, level, steps=25, recover=False):
        scene = bars_scene([BAR_DEADLOCK])
        pc = replace(PA.PlannerConfig(), recover_enable=recover)
        pipe = PL.VNextPipeline(1, PL.PipelineConfig(planner_cfg=pc, filter_cfg=SF.FilterConfig(level=level)), cam=CAM)
        pipe.reset(torch.tensor([0]), torch.tensor([[0.0, 0.0, 1.5]]))
        H, W = CAM.height, CAM.width
        t = 0.0

        def frame(p, v):
            q, origin, dirs, rng, valid, dC = render(scene, p, 0.0)
            z = torch.where(valid, torch.nan_to_num(rng * dC[:, 2][None], posinf=0.0), torch.zeros_like(rng))
            return PL.SensorFrame(t=t, p_est=p, q_est=q, v_est=v, yaw_rate_est=torch.zeros(1),
                                  depth_z=z.view(1, H, W), depth_valid=valid.view(1, H, W), det=DE.empty_output(1))

        for x in APPROACH:                                      # map the approach (no commands)
            pipe.step(frame(torch.tensor([[x, 0.0, 1.5]]), torch.zeros(1, 3)), build_obs=False)
            t += 0.1
        p = torch.tensor([[1.56, 0.0, 1.5]])                    # overshot into the bar's SOFT envelope, at rest
        v = torch.zeros(1, 3)
        reasons, clear = [], []
        for _ in range(steps):
            out = pipe.step(frame(p, v), build_obs=False)
            v_des = torch.tensor([[0.5, 0.0, 0.0]])             # requester keeps pushing toward the bar
            v_cmd, _, info = pipe.command(out, v_des, torch.zeros(1), allow_latch=False)
            reasons.append(int(info["reason"][0]))
            v = v + (v_cmd * torch.tensor([[1.0, 1.0, 0.0]]) - v) * (0.1 / 0.25)   # first-order response, tau 0.25 s
            p = p + v * 0.1
            clear.append(float(S.nearest_surface_distance(scene, p[:, None, :])[0, 0]))
            t += 0.1
        return reasons, clear, pipe

    def test_r4_stays_stuck_r6_leaves_soft(self):
        r4, c4, _ = self._run("R4")
        self.assertTrue(all(r == SF.REASON_NO_FEASIBLE for r in r4))          # positive control of the deadlock
        self.assertLess(max(c4), 0.27)
        r6, c6, _ = self._run("R6")
        self.assertIn(SF.REASON_ESCAPE, r6)
        self.assertGreater(c6[-1], 0.30)                                      # left SOFT (GT 0.26 -> > 0.30)
        self.assertGreater(min(c6), 0.18)                                     # never at crash distance

    def test_r4_with_recover_times_out_to_hold(self):
        r4, _, pipe = self._run("R4", steps=62, recover=True)
        self.assertEqual(int(pipe.modes.recover_entries[0]), 1)
        self.assertEqual(int(pipe.modes.recover_timeouts[0]), 1)              # R4 blocks the retrace too
        self.assertEqual(int(pipe.modes.mode[0]), PA.HOLD)


if __name__ == "__main__":
    unittest.main()
