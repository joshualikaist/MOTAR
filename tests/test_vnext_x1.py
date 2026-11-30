"""CPU tests of the X1 memory benchmark (motar_vnext/x1_memory.py, tools/vnext_x1_run.py).

Preregistration: docs/plans/prereg_vnext_x1_v1_2026-11-30.md and amendment 1
(docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md). Every negative check has a positive control with a
non-zero count (AGENTS.md "Checks must be non-vacuous"). Pure torch, no aerial_gym import; environment variables and
the torch thread count are restored after the runner tests (shared PUBLIC_CPU process).
"""
import importlib.util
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import geometry as G           # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import scene as S              # noqa: E402
from motar_vnext import x1_memory as X          # noqa: E402

DEV_SEED = 69001


def _runner():
    spec = importlib.util.spec_from_file_location("vnext_x1_run_under_test", ROOT / "tools" / "vnext_x1_run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def scene_of(bars, r=0.12):
    xy = torch.tensor([[list(b) for b in bars]], dtype=torch.float32)
    K = xy.shape[1]
    return S.BarScene(bar_xy=xy, bar_r=torch.full((1, K), r), bar_h=torch.full((1, K), 3.0),
                      target_p=torch.tensor([[1e4, 1e4, 1.5]]), target_half=torch.tensor([[0.10, 0.10, 0.04]]))


def hover_frames(scene, sensor, p, yaws, seed=DEV_SEED):
    """Rendered frames of a level vehicle hovering at p [3] with the given yaw sequence."""
    bg = [torch.Generator().manual_seed(seed + 1)]
    sg = [torch.Generator().manual_seed(seed + 2)]
    out = []
    for yaw in yaws:
        z = torch.zeros(1)
        q = G.quat_from_euler(z, z, torch.tensor([float(yaw)]))
        origin, R, rng, valid, _ = sensor.render(scene, p[None, :], q, bg, sg)
        out.append((origin, R, rng, valid))
    return out


def play(arm, frames, p, dt, shift_from=None, shift=None, trigger_corr=None):
    """Integrate frames into a MapArm; from step shift_from on, the estimate is shifted by `shift` (a jump)."""
    for k, (origin, R, rng, valid) in enumerate(frames):
        d = torch.zeros(1, 3)
        if shift_from is not None and k >= shift_from:
            d = shift[None, :]
        trig = torch.tensor([shift_from is not None and k == shift_from])
        corr = shift[None, :] if (trigger_corr and shift is not None) else torch.zeros(1, 3)
        arm.step(k * dt, origin + d, R, rng, valid, p[None, :] + d, trig, corr)


def observed_centres(m: LM.LocalMap):
    """World centres [1, n, 3] of the cells observed at least once (window order)."""
    v = m.cfg.voxel_m
    n_obs = m.window_order(m.n_obs.int())[0]
    wx, wy, wz = (n_obs > 0).nonzero(as_tuple=True)
    pts = torch.stack([(m.origin[0, 0] + wx + 0.5) * v, (m.origin[0, 1] + wy + 0.5) * v,
                       m.cfg.z0_m + (wz.float() + 0.5) * v], -1).float()
    return pts[None]


class GeometryAndErrorTest(unittest.TestCase):
    def test_mount_pitch_sign_upward(self):
        cfg = X.X1Config()
        self.assertLess(cfg.mount_pitch_deg, 0.0)
        sensor = X.Sensor(8, cfg)
        z = torch.zeros(1)
        _, R = G.camera_pose_O(sensor.cam, torch.zeros(1, 3), G.quat_from_euler(z, z, z))
        axis = R[0] @ torch.tensor([0.0, 0.0, 1.0])
        self.assertAlmostEqual(math.degrees(math.asin(float(axis[2]))), 1.7, places=3)   # 1.7 deg ABOVE body x
        # positive control of the convention: + pitch in geometry.PinholeCamera looks down
        down = G.PinholeCamera(mount_pitch_rad=math.radians(1.7))
        _, Rd = G.camera_pose_O(down, torch.zeros(1, 3), G.quat_from_euler(z, z, z))
        self.assertLess(float((Rd[0] @ torch.tensor([0.0, 0.0, 1.0]))[2]), -0.02)

    def test_error_transform_round_trip_and_rigidity(self):
        g = torch.Generator().manual_seed(5)
        N = 4
        x = torch.randn(N, 7, 3, generator=g) * 5
        p0 = torch.randn(N, 3, generator=g)
        psi = torch.randn(N, generator=g) * 0.3
        delta = torch.randn(N, 3, generator=g)
        xe = X.to_est(x, p0, psi, delta)
        self.assertTrue(torch.allclose(X.from_est(xe, p0, psi, delta), x, atol=1e-5))
        self.assertGreater(float((xe - x).abs().max()), 0.1)                        # non-trivial transform
        d_true = (x[:, :, None] - x[:, None]).norm(dim=-1)
        d_est = (xe[:, :, None] - xe[:, None]).norm(dim=-1)
        self.assertTrue(torch.allclose(d_true, d_est, atol=1e-4))                    # rigid
        # a camera hit point transforms like origin + range * direction with R_est = Rz(psi) R
        origin = torch.randn(N, 3, generator=g)
        R = G.quat_to_rotmat(G.quat_normalize(torch.randn(N, 4, generator=g)))
        dC = torch.nn.functional.normalize(torch.randn(N, 5, 3, generator=g), dim=-1)
        rng = torch.rand(N, 5, generator=g) * 4
        hit = origin[:, None] + torch.einsum("nij,npj->npi", R, dC) * rng[..., None]
        R_est = X.rotz_mat(psi) @ R
        hit_est = X.to_est(origin, p0, psi, delta)[:, None] + torch.einsum("nij,npj->npi", R_est, dC) * rng[..., None]
        self.assertTrue(torch.allclose(hit_est, X.to_est(hit, p0, psi, delta), atol=1e-4))

    def test_drift_grows_with_distance(self):
        cfg = X.X1Config()
        e = X.build_episode(DEV_SEED, 0, cfg)
        d1 = e.delta("E1")
        self.assertAlmostEqual(float(d1[-1].norm()), e.rho * float(e.path_m[-1]), places=4)
        self.assertTrue(cfg.rho_range[0] <= e.rho <= cfg.rho_range[1])
        self.assertEqual(float(e.delta("E0").abs().max()), 0.0)
        self.assertGreater(float(e.psi.abs().max()), 0.0)


class TrajectoryTest(unittest.TestCase):
    def test_scripted_types_and_bar_clearance(self):
        cfg = X.X1Config()
        eps = [X.build_episode(DEV_SEED + i, i, cfg) for i in range(3)]
        self.assertEqual([e.kind for e in eps], list(X.TRAJ_TYPES))
        for e in eps:
            self.assertGreaterEqual(e.min_clear_m, cfg.clear_m)
            self.assertTrue(torch.allclose(e.p[:, 2], torch.full_like(e.p[:, 2], 1.5)))
        v = (eps[0].p[1:] - eps[0].p[:-1]) / cfg.dt
        fast = v[:, :2].norm(dim=-1) > 0.95
        self.assertGreater(int(fast.sum()), 50)
        ang = torch.atan2(v[fast, 1], v[fast, 0]) - eps[0].yaw[:-1][fast]
        ang = torch.atan2(torch.sin(ang), torch.cos(ang))
        self.assertLess(float(ang.abs().max()), math.radians(5))                    # heading = motion direction
        dyaw = torch.atan2(torch.sin(eps[0].yaw[1:] - eps[0].yaw[:-1]), torch.cos(eps[0].yaw[1:] - eps[0].yaw[:-1]))
        self.assertAlmostEqual(float(dyaw.abs().max()), math.radians(90) * cfg.dt, places=4)   # 90 deg/s cap
        v = (eps[1].p[1:] - eps[1].p[:-1]) / cfg.dt
        k = torch.arange(v.shape[0])
        left = ((k % 70) < 40) & (v[:, :2].norm(dim=-1) > 0.7)
        self.assertGreater(int(left.sum()), 50)
        ang = torch.atan2(v[left, 1], v[left, 0]) - eps[1].yaw[:-1][left]
        ang = torch.atan2(torch.sin(ang), torch.cos(ang))
        self.assertLess(float((ang - math.pi / 2).abs().max()), math.radians(10))  # lateral, out of the FOV
        e = eps[2]
        r = (e.p[20:, :2] - e.centre_xy).norm(dim=-1)
        self.assertLess(float((r - cfg.orbit_r_m).abs().max()), 0.1)
        to_c = e.centre_xy - e.p[:, :2]
        ang = torch.atan2(to_c[:, 1], to_c[:, 0]) - e.yaw
        self.assertLess(float(torch.atan2(torch.sin(ang), torch.cos(ang)).abs().max()), 1e-4)   # looking in

    def test_episode_independent_of_neighbours(self):
        cfg = X.X1Config()
        a = X.build_episode(DEV_SEED + 4, 4, cfg)
        b = X.build_episode(DEV_SEED + 4, 4, cfg)
        self.assertTrue(torch.equal(a.p, b.p) and torch.equal(a.bar_r, b.bar_r) and torch.equal(a.jump_vec, b.jump_vec))


class JumpDetectorTest(unittest.TestCase):
    def _jhat(self, e, ego, cfg):
        P, psi, dl = e.p, e.psi_of(ego), e.delta(ego)
        p0 = P[0:1]
        pe = X.to_est(P, p0.expand_as(P), psi, dl)
        T = X.n_steps(cfg)
        jh = [X.jump_estimate(pe[k:k + 1], pe[k - 1:k], P[k:k + 1], P[k - 1:k], psi[k:k + 1], e.imu_noise[k:k + 1],
                              cfg.dt)[0] for k in range(1, T)]
        return torch.stack(jh).norm(dim=-1), (e.jumps_of(ego)[1:T].norm(dim=-1) > 0)

    def test_detects_jumps_and_not_drift(self):
        cfg = X.X1Config()
        n_jump = n_quiet = 0
        for i in range(6):
            e = X.build_episode(DEV_SEED + 10 + i, i, cfg)
            jn, flag = self._jhat(e, "E2", cfg)
            det = jn > cfg.jump_detect_m
            n_jump += int(flag.sum())
            n_quiet += int((~flag).sum())
            self.assertTrue(bool(det[flag].all()), "missed jump")                   # positive control
            self.assertFalse(bool(det[~flag].any()), "false detection")             # negative control
            jn1, _ = self._jhat(e, "E1", cfg)                                       # drift + yaw only
            self.assertFalse(bool((jn1 > cfg.jump_detect_m).any()))
        self.assertGreater(n_jump, 0)
        self.assertGreater(n_quiet, 1000)


class MapArmTest(unittest.TestCase):
    def setUp(self):
        self.cfg = X.X1Config()
        self.scene = scene_of([(2.0, 0.5), (2.5, -0.8), (-0.5, 2.0), (1.5, 1.6), (0.4, 2.6)])
        self.sensor = X.Sensor(8, self.cfg)
        self.p = torch.tensor([0.03, 0.04, 1.5])
        self.frames = hover_frames(self.scene, self.sensor, self.p, [0.1 * k for k in range(20)])
        self.J = torch.tensor([0.8, 0.0, 0.0])

    def _arm(self, handling):
        arm = X.MapArm(1, X.map_config("a"), handling, self.sensor.dirs_C, self.cfg)
        arm.reset(self.p[None, :])
        return arm

    def _agreement(self, ref, other, t):
        pts = observed_centres(ref.map)
        c_ref = ref.map.query_points(t, pts)
        c_oth = other.map.query_points(t, pts + self.J)
        occ = c_ref == LM.OCCUPIED
        return float((c_ref == c_oth).float().mean()), float((c_oth[occ] == LM.OCCUPIED).float().mean()), \
            int(pts.shape[1]), int(occ.sum())

    def test_repose_oracle_restores_the_no_jump_map_and_none_does_not(self):
        dt, t_end = self.cfg.dt, 19 * self.cfg.dt
        ref = self._arm("NONE")
        play(ref, self.frames, self.p, dt)
        oracle = self._arm("REPOSE_ORACLE")
        play(oracle, self.frames, self.p, dt, shift_from=12, shift=self.J, trigger_corr=True)
        none = self._arm("NONE")
        play(none, self.frames, self.p, dt, shift_from=12, shift=self.J, trigger_corr=True)
        agree_o, occ_o, n_obs, n_occ = self._agreement(ref, oracle, t_end)
        agree_n, occ_n, _, _ = self._agreement(ref, none, t_end)
        self.assertGreater(n_obs, 5000)
        self.assertGreater(n_occ, 20)
        self.assertGreaterEqual(agree_o, 0.99)
        self.assertGreaterEqual(occ_o, 0.99)
        self.assertEqual(int(oracle.n_handled[0]), 1)
        self.assertEqual(int(oracle.map.epoch[0]), 2)                                # reset = epoch + 1
        self.assertLess(agree_n, 0.97)                                               # non-vacuous: NONE differs
        self.assertLess(occ_n, 0.7)

    def test_stale_marks_all_evidence_stale(self):
        dt = self.cfg.dt
        stale = self._arm("STALE")
        frames = self.frames[:10]
        play(stale, frames, self.p, dt)
        observed = stale.map.n_obs > 0
        c = stale.map.classes(9 * dt)
        fresh = (c == LM.FREE) | (c == LM.OCCUPIED)
        self.assertGreater(int((observed & fresh).sum()), 1000)                      # control: fresh evidence
        origin, R, rng, valid = frames[0]
        stale.step(10 * dt, origin, R, rng, torch.zeros_like(valid), self.p[None, :], torch.tensor([True]),
                   torch.zeros(1, 3))                                                # trigger, no new depth
        c = stale.map.classes(10 * dt)
        fresh = (c == LM.FREE) | (c == LM.OCCUPIED)
        n_self = int(stale.map._sphere_window(self.p[None, :], self.cfg.self_free_r_m).sum())
        self.assertGreater(int((observed & ~fresh).sum()), 1000)
        self.assertLessEqual(int((observed & fresh).sum()), n_self)                  # only the re-marked self sphere
        self.assertEqual(int(stale.n_handled[0]), 1)


class MetricTest(unittest.TestCase):
    def _eval(self, yaw, unknown_blocks, bar=(1.0, 0.0), free_sphere_r_m=None):
        cfg = X.X1Config()
        scene = scene_of([bar], r=0.15)
        sensor = X.Sensor(8, cfg)
        p = torch.zeros(3)
        p[2] = 1.5
        arm = X.MapArm(1, X.map_config("a"), "NONE", sensor.dirs_C, cfg)
        arm.reset(p[None, :])
        play(arm, hover_frames(scene, sensor, p, [yaw] * 10), p, cfg.dt)
        z0 = torch.zeros(1)
        ctx, _, _, _, _ = X.eval_context(scene, p[None, :], p[None, :], z0, torch.zeros(1, 3), X.reach_offsets(cfg),
                                         cfg)
        acc = X.CellAccumulator(1)
        X.evaluate_cell(acc, arm.map, 0.9, 10.0, unknown_blocks, ctx, cfg, free_sphere_r_m=free_sphere_r_m)
        return acc.per_episode()

    def test_free_sphere_presents_an_unseen_near_bar_as_free(self):
        near = (-0.6, 0.0)                                                         # behind the camera, surface 0.45 m
        wide = self._eval(0.0, True, bar=near, free_sphere_r_m=0.60)               # the R4/R5 value (known-bad)
        self.assertGreater(wide["n_occ_1m"][0], 50)
        self.assertGreater(wide["n_ff_1m"][0], 0)
        self.assertEqual(wide["occ_class_hist_1m"][0][LM.UNKNOWN], wide["n_occ_1m"][0])   # never seen
        self.assertEqual(wide["n_atrisk_1m"][0], wide["n_occ_1m"][0])              # no occupied evidence covers it
        tight = self._eval(0.0, True, bar=near)                                    # gate value 0.20 m
        self.assertEqual(X.X1Config().free_sphere_r_m, 0.20)
        self.assertEqual(tight["n_ff_1m"][0], 0)
        self.assertEqual(tight["n_occ_1m"][0], wide["n_occ_1m"][0])

    def test_seen_bar_gives_zero_ffr_and_no_at_risk_points(self):
        m = self._eval(0.0, True)
        self.assertGreater(m["n_occ_1m"][0], 20)
        self.assertGreater(m["n_occ_1p5m"][0], m["n_occ_1m"][0])                   # the bar crosses r = 1.0 m
        self.assertEqual(m["n_ff_1m"][0], 0)
        self.assertEqual(m["n_atrisk_1m"][0], 0)                                   # occupied evidence covers it
        self.assertGreater(m["occ_class_hist_1m"][0][LM.OCCUPIED], 0)              # the bar really was mapped

    def test_unknown_free_control_fails_on_an_unseen_bar(self):
        blind = self._eval(math.pi, False)                                         # facing away, unknown = free
        self.assertGreater(blind["n_occ_1m"][0], 20)
        self.assertGreater(blind["ffr_1m"][0], 0.9)
        self.assertEqual(blind["occ_class_hist_1m"][0][LM.UNKNOWN], blind["n_occ_1m"][0])
        safe = self._eval(math.pi, True)                                           # same map, unknown blocks
        self.assertEqual(safe["n_ff_1m"][0], 0)
        self.assertGreater(safe["n_free_1m"][0], 0)

    def test_gt_occupancy_is_exact_geometry(self):
        scene = scene_of([(1.0, 0.0)], r=0.15)
        p = torch.tensor([[0.0, 0.0, 1.5]])
        pts = torch.tensor([[[1.0, 0.0, 1.5], [1.149, 0.0, 1.5], [1.151, 0.0, 1.5], [1.0, 0.0, 3.01], [0.5, 0.0, 1.5]]])
        occ, surf, _, idx, dv = X.gt_occupancy(scene, p, pts, 1)
        self.assertEqual(occ[0].tolist(), [True, True, False, False, False])
        self.assertAlmostEqual(float(surf[0, 4]), 0.35, places=5)
        self.assertAlmostEqual(float(dv[0, 0]), 0.85, places=5)

    def test_configuration_space_gt_and_bands(self):
        cfg = X.X1Config()
        scene = scene_of([(1.0, 0.0)], r=0.15)
        p = torch.tensor([[0.0, 0.0, 1.5]])
        offs = torch.tensor([[0.64, 0.0, 0.0], [0.62, 0.0, 0.0], [1.0, 0.0, 0.0], [0.5, 0.0, 0.0], [0.0, 1.2, 0.0]])
        ctx, _, _, _, _ = X.eval_context(scene, p, p, torch.zeros(1), torch.zeros(1, 3), offs, cfg)
        self.assertEqual(ctx.cs_occ[0].tolist(), [True, False, True, False, False])   # clearance 0.21 / 0.23 / in
        self.assertEqual(ctx.occ[0].tolist(), [False, False, True, False, False])
        self.assertEqual(X.band_of(offs).tolist(), [1, 1, 1, 0, 2])

    def test_reach_offsets(self):
        cfg = X.X1Config()
        o = X.reach_offsets(cfg)
        r = o[:, :2].norm(dim=-1)
        self.assertGreater(float(r.min()), cfg.r_excl_m)
        self.assertLessEqual(float(r.max()), cfg.r_env_m + 1e-6)
        per_z = o.shape[0] // 3
        expect = math.pi * (cfg.r_env_m ** 2 - cfg.r_excl_m ** 2) / cfg.grid_m ** 2
        self.assertLess(abs(per_z - expect) / expect, 0.02)
        self.assertEqual(sorted(set(round(float(z), 3) for z in o[:, 2])), [-0.1, 0.0, 0.1])
        prim = int((X.band_of(o) <= 1).sum()) // 3
        expect1 = math.pi * (cfg.r_primary_m ** 2 - cfg.r_excl_m ** 2) / cfg.grid_m ** 2
        self.assertLess(abs(prim - expect1) / expect1, 0.03)

    def test_fov_age_bins(self):
        cfg = X.X1Config()
        sensor = X.Sensor(8, cfg)
        z = torch.zeros(3)
        yaws = torch.tensor([0.0, math.pi, math.pi])
        origin, R = G.camera_pose_O(sensor.cam, torch.tensor([[0.0, 0.0, 1.5]]).expand(3, 3).clone(),
                                    G.quat_from_euler(z, z, yaws))
        hist_o, hist_R = origin[:, None, :], R[:, None]
        pts = torch.tensor([[[2.0, 0.0, 1.5], [-2.0, 0.0, 1.5], [0.0, 2.0, 1.5]]])
        occ = torch.ones(1, 3, dtype=torch.bool)
        b = X.fov_age_bins(pts, occ, hist_o, hist_R, 2, sensor.cam, cfg)
        self.assertEqual(b[0].tolist(), [0, 0, 5])          # ahead: seen 0.2 s ago -> 0-2 s; behind: now; side: never

    def test_post_jump_window(self):
        t_last = torch.tensor([float("-inf"), 2.0, 2.0, 6.0])
        self.assertEqual(X.post_jump_flags(t_last, 6.9, 5.0).tolist(), [False, True, True, True])
        self.assertEqual(X.post_jump_flags(t_last, 7.1, 5.0).tolist(), [False, False, False, True])
        self.assertEqual(X.post_jump_flags(t_last, 1.0, 5.0).tolist(), [False, False, False, False])

    def test_post_jump_evaluations_only_after_a_jump(self):
        cfg = replace(X.X1Config(), episode_s=8.0)
        T = X.n_steps(cfg)
        with_jump = no_jump = None
        for s in range(69400, 69600):
            e = X.build_episode(s, 0, cfg)
            ks = (e.jump_vec[:T].norm(dim=-1) > 0).nonzero().flatten().tolist()
            if with_jump is None and ks and ks[0] <= 50:
                with_jump = e
            if no_jump is None and not ks:
                no_jump = e
            if with_jump is not None and no_jump is not None:
                break
        self.assertIsNotNone(with_jump)
        self.assertIsNotNone(no_jump)
        cell = [c for c in X.preregistered_cells() if c.cell_id == "B_NONE"]
        res = X.run_batch([with_jump, no_jump], "E2", 8, cell, cfg)
        m = res["cells"]["B_NONE"]
        self.assertGreater(m["n_eval_post_jump"][0], 0)                            # positive control
        self.assertEqual(m["n_eval_post_jump"][1], 0)                              # no jump -> no window
        self.assertEqual(res["episodes"]["post_jump_evals"], m["n_eval_post_jump"])
        self.assertLessEqual(m["n_occ_pj_1m"][0], m["n_occ_1m"][0])
        self.assertEqual(m["n_occ_pj_1m"][1], 0)


class StatisticsTest(unittest.TestCase):
    def test_clopper_pearson_upper(self):
        self.assertAlmostEqual(X.cp_upper(0, 32), 1 - 0.05 ** (1 / 32), places=12)
        self.assertAlmostEqual(X.cp_upper(0, 32), 0.0893, places=3)
        u1 = X.cp_upper(1, 32)
        self.assertAlmostEqual(X.binom_cdf(1, 32, u1), 0.05, places=6)
        self.assertLess(X.cp_upper(0, 32), u1)
        self.assertLess(u1, X.cp_upper(2, 32))
        self.assertEqual(X.cp_upper(32, 32), 1.0)

    def test_zero_events_give_no_ci_but_an_episode_bound(self):
        st = X.episode_stats([0.0] * 32, [0] * 32)
        self.assertEqual(st["verdict"], "PASS_NO_EVENT")
        self.assertIsNone(st["boot_ci95"])
        self.assertIsNone(st["upper_bound"])
        self.assertAlmostEqual(st["episode_share_upper95"], 0.0893, places=3)
        self.assertEqual(X.episode_stats([None, None], [0, 0])["verdict"], "NO_DATA")

    def test_episode_co_criterion_and_conservative_bound(self):
        one_small = X.episode_stats([0.0] * 31 + [0.05], [0] * 31 + [3])
        self.assertEqual(one_small["verdict"], "PASS")                              # positive control
        self.assertLessEqual(one_small["upper_bound"], 0.01)
        one_large = X.episode_stats([0.0] * 31 + [0.10], [0] * 31 + [9])
        self.assertEqual(one_large["verdict"], "FAIL")                              # bootstrap alone would pass
        self.assertLessEqual(one_large["boot_ci95"][1], 0.01)
        self.assertGreater(one_large["upper_bound"], 0.01)
        two_tiny = X.episode_stats([0.0] * 30 + [0.001, 0.001], [0] * 30 + [1, 1])
        self.assertEqual(two_tiny["event_episodes"], 2)
        self.assertEqual(two_tiny["verdict"], "FAIL")                               # co-criterion: at most 1 episode
        self.assertLess(two_tiny["upper_bound"], 0.01)

    def test_bootstrap_ci(self):
        m, lo, hi = X.bootstrap_mean_ci([0.0] * 30 + [0.1, 0.2])
        self.assertAlmostEqual(m, 0.3 / 32)
        self.assertLessEqual(lo, m)
        self.assertGreater(hi, m)


def _st(verdict, k=0, n=32, mean=0.0):
    return {"verdict": verdict, "event_episodes": k, "n_episodes": n, "mean": mean}


def _s(verdict="PASS_NO_EVENT", k=0, mean=0.0, cons=0.3, pj=None, pj_cons=None):
    return {"primary_1m": _st(verdict, k, mean=mean), "cspace_1m": _st("PASS_NO_EVENT"),
            "conservatism_1m_mean": cons, "post_jump_1m": pj,
            "conservatism_pj_1m_per_episode": pj_cons if pj_cons is not None else [cons] * 28}


def _ep(**over):
    kinds = [X.TRAJ_TYPES[i % 3] for i in range(32)]
    ep = {"raycast_kth_bar_min_m": [12.0] * 32, "gt_kth_bar_min_m": [8.0] * 32, "min_clear_m": [0.5] * 32,
          "min_clear_traj_m": [0.4] * 32, "bar_encounters_1m": [5] * 32, "kind": kinds,
          "post_jump_evals": [10] * 28 + [0] * 4}
    ep.update(over)
    return ep


class DecisionRuleTest(unittest.TestCase):
    def _all(self, ep=None, **over):
        specs = {c.cell_id: c for c in X.preregistered_cells()}
        sm = {cid: _s() for cid in specs}
        sm[X.CONTROL_UNKNOWN_FREE] = _s("FAIL", k=20, mean=0.3, cons=0.01)
        sm[X.CONTROL_FS60] = _s("FAIL", k=6, mean=0.02)
        for h, v in (("NONE", "FAIL"), ("STALE", "PASS_NO_EVENT"), ("REPOSE_EST", "PASS_NO_EVENT"),
                     ("REPOSE_ORACLE", "PASS_NO_EVENT")):
            sm["B_%s" % h] = _s(pj=_st(v, k=5 if v == "FAIL" else 0, n=28))
        sm["B_STALE"]["conservatism_pj_1m_per_episode"] = [0.40] * 28
        sm["B_REPOSE_EST"]["conservatism_pj_1m_per_episode"] = [0.35] * 28
        sm.update(over)
        return X.verdicts(sm, specs, {cid: (ep or _ep()) for cid in sm})

    def test_preregistered_cell_set(self):
        cells = X.preregistered_cells()
        self.assertEqual(len(cells), 26)
        self.assertEqual(len({c.cell_id for c in cells}), 26)
        by = {c.cell_id: c for c in cells}
        fs = by[X.CONTROL_FS60]
        self.assertEqual((fs.stage, fs.ego, fs.map_key, fs.tau_s, fs.downsample, fs.free_sphere_r_m, fs.unknown_blocks),
                         ("control", "E1", "a", 10.0, 8, 0.60, True))
        self.assertEqual(by[X.CONTROL_UNKNOWN_FREE].unknown_blocks, False)
        info = by[X.INFO_DRIFT]
        self.assertEqual((info.stage, info.ego, info.map_key, info.downsample), ("info", "E1X10", "a", 8))
        self.assertTrue(all(c.free_sphere_r_m == 0.20 for c in cells if c.cell_id != X.CONTROL_FS60))

    def test_valid_run_and_labels(self):
        v = self._all(A_Mb_tau10_d8=_s(cons=0.25), A_Mc_tau10_d4=_s(cons=0.20), A_Ma_tau5_d8=_s(cons=0.05))
        self.assertEqual(v["x1_validity"], "VALID", v["invalid_reasons"])
        self.assertEqual(v["stage_a_label"], "CANDIDATES")
        self.assertEqual(v["stage_a_recommended"], ["A_Mc_tau10_d4", "A_Mb_tau10_d8"])   # tau 5 s is not ranked
        self.assertEqual(v["stage_b_label"], "BOTH_ARMS_PASS")
        d = v["stage_b_raw"]["conservatism_diff_stale_minus_repose_est"]
        self.assertAlmostEqual(d["mean"], 0.05, places=9)
        self.assertEqual(v["stage_a_tau"]["Ma_d8"]["tau_sensitive"], False)

    def test_stage_a_tau_and_pairs(self):
        v = self._all(A_Ma_tau5_d8=_s("FAIL", k=2, mean=0.003))
        self.assertTrue(v["stage_a_tau"]["Ma_d8"]["tau_sensitive"])
        self.assertEqual(v["stage_a_raw"]["label"], "CANDIDATES")                    # tau 10 s still passes
        v = self._all(**{"A_M%s_tau10_d%d" % (m, d): _s("FAIL", k=3, mean=0.02) for m in "abc" for d in (8, 4)})
        self.assertEqual(v["stage_a_label"], "NO_CANDIDATE")                       # tau 5/20 PASS cannot rescue
        self.assertEqual(v["stage_a_recommended"], [])

    def test_stage_b_safety_only_labels(self):
        def b(none, stale, rep):
            over = {"B_NONE": _s(pj=_st(none, n=28)), "B_STALE": _s(pj=_st(stale, n=28)),
                    "B_REPOSE_EST": _s(pj=_st(rep, n=28))}
            return self._all(**over)["stage_b_label"]
        self.assertEqual(b("PASS_NO_EVENT", "FAIL", "FAIL"), "HANDLING_NOT_NEEDED")
        self.assertEqual(b("FAIL", "PASS", "FAIL"), "STALE_ONLY_PASSES")
        self.assertEqual(b("FAIL", "FAIL", "PASS_NO_EVENT"), "REPOSE_ONLY_PASSES")
        self.assertEqual(b("FAIL", "FAIL", "FAIL"), "NO_ARM_PASSES")
        self.assertEqual(b("FAIL", "PASS", "PASS"), "BOTH_ARMS_PASS")

    def test_validity_rules_and_not_interpreted(self):
        cases = {
            X.CONTROL_FS60: _s("PASS_NO_EVENT"),                                   # known-bad not detected
            X.CONTROL_UNKNOWN_FREE: _s("FAIL", k=2, mean=0.3),                     # fails but < 3 event episodes
            "E0_reference": _s("FAIL", k=2, mean=0.02),
        }
        for cid, sm in cases.items():
            v = self._all(**{cid: sm})
            self.assertEqual(v["x1_validity"], "INVALID", cid)
            self.assertEqual(v["stage_a_label"], "NOT_INTERPRETED")
            self.assertEqual(v["stage_b_label"], "NOT_INTERPRETED")
            self.assertEqual(v["stage_a_recommended"], [])
            self.assertIn(v["stage_a_raw"]["label"], ("CANDIDATES", "NO_CANDIDATE"))   # raw kept separately
        low = _ep(bar_encounters_1m=[0] * 31 + [9])                                # every type below 10
        self.assertIn("LOW_COVERAGE_BARS:FWD_TURN,STRAFE,ORBIT_LOOK_IN", self._all(ep=low)["invalid_reasons"])
        ok = _ep(bar_encounters_1m=[1] * 32)                                       # 11 / 11 / 10 per type: enough
        self.assertEqual(self._all(ep=ok)["x1_validity"], "VALID")
        few = _ep(post_jump_evals=[10] * 10 + [0] * 22)
        self.assertIn("LOW_COVERAGE_JUMP_EPISODES:10", self._all(ep=few)["invalid_reasons"])
        close = _ep(min_clear_traj_m=[0.30] * 32)
        self.assertEqual(self._all(ep=close)["x1_validity"], "INVALID")
        # the ungated drift-stress arm changes nothing
        v = self._all(**{X.INFO_DRIFT: _s("FAIL", k=30, mean=0.5)})
        self.assertEqual(v["x1_validity"], "VALID")
        self.assertEqual(v["info_ungated"]["primary_1m"]["mean"], 0.5)

    def test_missing_cells_are_incomplete(self):
        specs = {c.cell_id: c for c in X.preregistered_cells()}
        sm = {"A_Ma_tau10_d8": _s()}
        v = X.verdicts(sm, specs, {"A_Ma_tau10_d8": _ep()})
        self.assertEqual(v["x1_validity"], "INCOMPLETE")
        self.assertEqual(v["stage_a_label"], "NOT_INTERPRETED")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.threads = torch.get_num_threads()

    def tearDown(self):
        torch.set_num_threads(self.threads)

    def test_batch_size_does_not_change_results(self):
        cfg = replace(X.X1Config(), episode_s=4.0)
        cell = [c for c in X.preregistered_cells() if c.cell_id == "B_REPOSE_EST"]
        eps = [X.build_episode(DEV_SEED + 20 + i, i, cfg) for i in range(2)]
        both = X.run_batch(eps, "E2", 8, cell, cfg)["cells"]["B_REPOSE_EST"]
        one = X.run_batch(eps[1:], "E2", 8, cell, cfg)["cells"]["B_REPOSE_EST"]
        self.assertGreater(both["n_occ_1p5m"][1] + both["n_free_1p5m"][1], 0)
        for key in ("n_occ_1m", "n_ff_1m", "n_free_1m", "n_free_blocked_1m", "occ_class_hist_1m", "band_occ",
                    "n_atrisk_1m", "n_cs_1m"):
            self.assertEqual(both[key][1], one[key][0], key)

    def test_drift_stress_arm(self):
        cfg = X.X1Config()
        e = X.build_episode(DEV_SEED, 0, cfg)
        self.assertTrue(torch.allclose(e.delta("E1X10"), 10 * e.delta("E1")))
        self.assertTrue(torch.allclose(e.psi_of("E1X10"), 10 * e.psi_of("E1")))
        self.assertEqual(float(e.jumps_of("E1X10").abs().max()), 0.0)
        self.assertGreater(float(e.delta("E1X10")[-1].norm()), 0.5)
        with self.assertRaises(ValueError):
            e.delta("E9")

    def test_runner_refuses_overwrite_and_resumes(self):
        R = _runner()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                mock.patch.object(R, "kernel_fault_count", return_value=0):
            out = pathlib.Path(d) / "run"
            args = ["--stage", "e0", "--envs", "1", "--seed-base", str(DEV_SEED + 30), "--episode-s", "4",
                    "--threads", str(self.threads), "--out", str(out)]
            self.assertEqual(R.main(args), 0)
            cell = out / "cells" / "E0_reference.json"
            first = cell.read_bytes()
            self.assertGreater(json.loads(first)["metrics"]["n_eval_steps"][0], 0)
            rc = json.loads((out / "run_config.json").read_text())
            self.assertEqual((rc["threads"], rc["batch"]), (self.threads, 32))
            self.assertTrue((out / "summary_partial_001.json").exists())
            (out / "cells" / "junk.json").write_text("{not json")
            self.assertEqual(R.main(args), 0)                                     # resume: cell skipped
            self.assertEqual(cell.read_bytes(), first)
            s2 = json.loads((out / "summary_partial_002.json").read_text())
            self.assertEqual(s2["verdicts"]["stray_files_ignored"], ["junk.json"])
            self.assertEqual(s2["verdicts"]["stage_a_label"], "NOT_INTERPRETED")
            with self.assertRaises(FileExistsError):
                R.write_json_exclusive(cell, {"x": 1})
            self.assertEqual(cell.read_bytes(), first)
            changed = list(args)
            changed[changed.index("--episode-s") + 1] = "5"
            self.assertEqual(R.main(changed), 2)                                  # settings differ from run_config
            other_threads = list(args)
            other_threads[other_threads.index("--threads") + 1] = str(self.threads + 1)
            self.assertEqual(R.main(other_threads), 2)                            # threads differ (review r1 P3-5)
            (out / "summary.json").write_text("{}")
            self.assertEqual(R.main(args), 2)                                     # complete run is never rewritten
        with mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "0"}):
            self.assertEqual(R.main(["--stage", "e0", "--out", str(pathlib.Path(tempfile.gettempdir()) / "x")]), 2)

    def test_sealed_seed_refusals(self):
        """Every case is refused before any marker or output exists. git_state and the pins are mocked so that this
        test never depends on, or starts, a real sealed run whatever the repository state."""
        R = _runner()
        import contextlib
        import io
        clean = {"head": "abc", "dirty_or_untracked": [], "tracked": {f: True for f in R.SOURCE_FILES + R.RECORDS}}
        dirty = dict(clean, dirty_or_untracked=["motar_vnext/x1_memory.py"])
        good_pins = {f: R.sha256(R.ROOT / f) for f in R.SOURCE_FILES + (R.PREREG,)}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                mock.patch.object(R, "SEALED_MARKER", pathlib.Path(d) / "marker.opened"):
            base = ["--envs", "32", "--seed-base", "61001", "--episode-s", "30", "--out", str(pathlib.Path(d) / "s")]
            cases = [(["--stage", "all", "--cell", "E0_reference"], clean, good_pins, "without --cell"),
                     (["--stage", "e0"], clean, good_pins, "without --cell"),
                     (["--stage", "all", "--allow-cuda"], clean, good_pins, "--allow-cuda is not allowed"),
                     (["--stage", "all", "--envs", "2"], clean, good_pins, "need --envs 32"),
                     (["--stage", "all"], dirty, good_pins, "committed and unmodified"),
                     (["--stage", "all"], clean, {}, "pinned table")]
            for extra, gs, pins, needle in cases:
                err = io.StringIO()
                with contextlib.redirect_stderr(err), mock.patch.object(R, "git_state", return_value=gs), \
                        mock.patch.object(R, "pinned_hashes", return_value=pins):
                    self.assertEqual(R.main(base + extra), 2, extra)
                self.assertIn(needle, err.getvalue(), extra)
            self.assertFalse((pathlib.Path(d) / "marker.opened").exists())       # refusals never open the seeds
            self.assertFalse((pathlib.Path(d) / "s" / "cells").exists())
            self.assertEqual(R.pin_mismatches(good_pins, R.ROOT), [])             # positive control of the pin check

    def test_sealed_marker_opens_once(self):
        R = _runner()
        with tempfile.TemporaryDirectory() as d:
            marker = pathlib.Path(d) / "m" / "SEALED.opened"
            a, b = pathlib.Path(d) / "a", pathlib.Path(d) / "b"
            self.assertTrue(R.sealed_open(marker, a, {"head": "x"})[0])           # first open
            self.assertTrue(marker.exists())
            self.assertTrue(R.sealed_open(marker, a, {"head": "x"})[0])           # resume into the same --out
            ok, msg = R.sealed_open(marker, b, {"head": "x"})
            self.assertFalse(ok)                                                   # a second open is refused
            self.assertIn(str(a.resolve()), msg)

    def test_pinned_hashes(self):
        R = _runner()
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "f.py").write_text("x = 1\n")
            good = R.sha256(root / "f.py")
            doc = root / "amend.md"
            doc.write_text("| File | SHA-256 |\n| --- | --- |\n| `f.py` | `%s` |\n" % good)
            pins = R.pinned_hashes(doc)
            self.assertEqual(pins, {"f.py": good})
            self.assertEqual(R.pin_mismatches(pins, root, required=("f.py",)), [])          # positive control
            (root / "f.py").write_text("x = 2\n")
            self.assertEqual(R.pin_mismatches(pins, root, required=("f.py",)), ["f.py"])     # changed bytes
            self.assertIn("g.py", R.pin_mismatches(pins, root, required=("f.py", "g.py")))  # unpinned file

    def test_module_outside_the_worktree_is_refused(self):
        R = _runner()
        with mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}), \
                mock.patch.object(X, "__file__", "/nonexistent/elsewhere/motar_vnext/x1_memory.py"):
            self.assertEqual(R.main(["--stage", "e0", "--list", "--out", "/nonexistent/x"]), 2)
        with mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}):
            self.assertEqual(R.main(["--stage", "e0", "--list", "--out", "/nonexistent/x"]), 0)   # positive control

    def test_runner_stops_on_a_kernel_fault(self):
        R = _runner()
        args = ["--stage", "e0", "--envs", "1", "--seed-base", str(DEV_SEED + 31), "--episode-s", "3.5",
                "--threads", str(self.threads)]
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ""}):
            with mock.patch.object(R, "kernel_fault_count", side_effect=[0, 1]):
                self.assertEqual(R.main(args + ["--out", str(pathlib.Path(d) / "fault")]), 3)
            self.assertFalse(any((pathlib.Path(d) / "fault").glob("summary*.json")))
            with mock.patch.object(R, "kernel_fault_count", side_effect=[0, 0]):          # positive control
                self.assertEqual(R.main(args + ["--out", str(pathlib.Path(d) / "ok")]), 0)
            self.assertTrue(any((pathlib.Path(d) / "ok").glob("summary*.json")))


if __name__ == "__main__":
    unittest.main()
