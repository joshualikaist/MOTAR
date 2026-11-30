"""CPU tests of the MOTAR vNext modules (motar_vnext/*; spec docs/plans/vnext_design_spec_2026-11-30.md).

Every negative check is paired with a positive control (AGENTS.md "Checks must be non-vacuous"). Pure torch on the
CPU; nothing here imports aerial_gym, so the shared PUBLIC_CPU process is not polluted.
"""
import math
import pathlib
import sys
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import geometry as G          # noqa: E402
from motar_vnext import scene as S             # noqa: E402
from motar_vnext import local_map as LM        # noqa: E402


def one_bar_scene(bar_x=2.0, bar_y=0.0, r=0.15, target=(30.0, 30.0, 1.5)):
    return S.BarScene(bar_xy=torch.tensor([[[bar_x, bar_y]]]), bar_r=torch.tensor([[r]]), bar_h=torch.tensor([[3.0]]),
                      target_p=torch.tensor([list(target)]), target_half=torch.tensor([[0.10, 0.10, 0.04]]))


def render(scene, cam, p, q, level=False):
    origin, R = G.camera_pose_O(cam, p, q, level_camera=level)
    rays_C = cam.pixel_rays_C()
    dirs_C = rays_C / rays_C.norm(dim=-1, keepdim=True)
    dirs = torch.einsum("nij,hwj->nhwi", R, dirs_C).reshape(p.shape[0], -1, 3)
    rng, kind, _ = S.raycast(scene, origin, dirs, max_range=20.0)
    return origin, dirs, rng, kind


class GeometryTest(unittest.TestCase):
    def test_camera_axes_follow_full_attitude(self):
        cam = G.PinholeCamera().scaled(8)
        p = torch.zeros(1, 3)
        q0 = G.quat_from_euler(torch.zeros(1), torch.zeros(1), torch.zeros(1))
        _, R = G.camera_pose_O(cam, p, q0)
        fwd = R[0] @ torch.tensor([0.0, 0.0, 1.0])
        self.assertTrue(torch.allclose(fwd, torch.tensor([1.0, 0.0, 0.0]), atol=1e-6))   # z_C -> +x_O
        right = R[0] @ torch.tensor([1.0, 0.0, 0.0])
        self.assertTrue(torch.allclose(right, torch.tensor([0.0, -1.0, 0.0]), atol=1e-6))
        # pitch nose down 20 deg: body-fixed camera looks down; level camera does not (H3 comparison)
        q = G.quat_from_euler(torch.zeros(1), torch.tensor([math.radians(20.0)]), torch.zeros(1))
        _, Rb = G.camera_pose_O(cam, p, q)
        _, Rl = G.camera_pose_O(cam, p, q, level_camera=True)
        self.assertLess(float((Rb[0] @ torch.tensor([0.0, 0.0, 1.0]))[2]), -0.3)
        self.assertAlmostEqual(float((Rl[0] @ torch.tensor([0.0, 0.0, 1.0]))[2]), 0.0, places=5)

    def test_mount_offset_and_fov(self):
        cam = G.PinholeCamera()
        o, _ = G.camera_pose_O(cam, torch.zeros(1, 3), G.quat_from_euler(*(torch.zeros(1),) * 3))
        self.assertTrue(torch.allclose(o[0], torch.tensor([0.075, 0.0, 0.025])))
        self.assertAlmostEqual(math.degrees(cam.hfov_rad), 66.7, delta=0.2)   # DECLARED 66.7 x 52.6 deg
        self.assertAlmostEqual(math.degrees(cam.vfov_rad), 52.6, delta=0.3)


class SceneTest(unittest.TestCase):
    def test_ray_hits_bar_floor_target_and_none(self):
        sc = one_bar_scene(target=(5.0, 2.0, 1.5))
        o = torch.tensor([[0.0, 0.0, 1.5]])
        dirs = torch.tensor([[[1.0, 0.0, 0.0],                       # bar surface at x = 1.85
                              [0.0, 0.0, -1.0],                      # floor at 1.5
                              [5.0, 2.0, 0.0],                       # target box
                              [0.0, 1.0, 0.0]]])                     # nothing (positive control for 'none')
        dirs = dirs / dirs.norm(dim=-1, keepdim=True)
        rng, kind, bid = S.raycast(sc, o, dirs, max_range=20.0)
        self.assertAlmostEqual(float(rng[0, 0]), 1.85, places=4)
        self.assertEqual(int(kind[0, 0]), S.HIT_BAR)
        self.assertAlmostEqual(float(rng[0, 1]), 1.5, places=4)
        self.assertEqual(int(kind[0, 1]), S.HIT_FLOOR)
        self.assertEqual(int(kind[0, 2]), S.HIT_TARGET)
        self.assertEqual(int(kind[0, 3]), S.HIT_NONE)
        self.assertTrue(math.isinf(float(rng[0, 3])))

    def test_surface_distance(self):
        sc = one_bar_scene()
        d = S.nearest_surface_distance(sc, torch.tensor([[[1.0, 0.0, 1.5], [2.0, 0.0, 1.5], [2.0, 0.0, 3.5]]]))
        self.assertAlmostEqual(float(d[0, 0]), 0.85, places=4)
        self.assertLess(float(d[0, 1]), 0.0)                         # inside the bar
        self.assertAlmostEqual(float(d[0, 2]), 0.5, places=4)        # 0.5 m above the top


class LocalMapTest(unittest.TestCase):
    def setUp(self):
        self.cam = G.PinholeCamera().scaled(8)                       # 78 x 58
        self.p = torch.tensor([[0.0, 0.0, 1.5]])
        self.q = G.quat_from_euler(torch.zeros(1), torch.zeros(1), torch.zeros(1))
        self.cfg = LM.MapConfig(voxel_m=0.1, dims=(64, 64, 24))

    def _mapped(self, scene, valid_override=None, dynamic=None):
        m = LM.LocalMap(1, self.cfg)
        m.reset(torch.tensor([0]), self.p)
        origin, dirs, rng, kind = render(scene, self.cam, self.p, self.q)
        valid = torch.isfinite(rng) & (rng > self.cam.min_range_m)
        if valid_override is not None:
            valid = valid_override
        m.integrate(0.0, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid,
                    dynamic=None if dynamic is None else dynamic(kind))
        return m

    def q_cls(self, m, pts, t=0.0):
        return m.query_points(t, torch.tensor([pts])).tolist()[0]

    def test_free_occupied_unknown(self):
        m = self._mapped(one_bar_scene())
        cls = self.q_cls(m, [[1.0, 0.0, 1.5], [1.88, 0.0, 1.5], [2.6, 0.0, 1.5], [0.0, 2.5, 1.5]])
        self.assertEqual(cls[0], LM.FREE)        # in front of the bar, observed through
        self.assertEqual(cls[1], LM.OCCUPIED)    # bar surface voxel
        self.assertEqual(cls[2], LM.UNKNOWN)     # occluded behind the bar
        self.assertEqual(cls[3], LM.UNKNOWN)     # outside the FOV

    def test_invalid_depth_never_clears_space(self):
        sc = one_bar_scene()
        m = self._mapped(sc, valid_override=torch.zeros(1, self.cam.width * self.cam.height, dtype=torch.bool))
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]])[0], LM.UNKNOWN)     # negative: invalid -> unknown
        m2 = self._mapped(sc)
        self.assertEqual(self.q_cls(m2, [[1.0, 0.0, 1.5]])[0], LM.FREE)       # positive control

    def test_stale_after_trust_time(self):
        m = self._mapped(one_bar_scene())
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]], t=1.0)[0], LM.FREE)
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]], t=self.cfg.tau_trust_s + 1.0)[0], LM.STALE_FREE)
        self.assertEqual(self.q_cls(m, [[1.88, 0.0, 1.5]], t=self.cfg.tau_trust_s + 1.0)[0], LM.STALE_OCCUPIED)

    def test_recentre_keeps_overlap_and_clears_reentering_cells(self):
        m = self._mapped(one_bar_scene())
        m.recentre(torch.tensor([[5.0, 0.0, 1.5]]))                            # window x in [1.8, 8.2)
        self.assertEqual(self.q_cls(m, [[1.88, 0.0, 1.5]])[0], LM.OCCUPIED)    # still inside: kept
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]])[0], LM.UNKNOWN)      # left the window
        m.recentre(torch.tensor([[0.0, 0.0, 1.5]]))
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]])[0], LM.UNKNOWN)      # re-entered: cleared, not stale FREE
        self.assertEqual(self.q_cls(m, [[1.88, 0.0, 1.5]])[0], LM.OCCUPIED)    # positive control

    def test_dynamic_mask_keeps_target_out_of_static_layer(self):
        sc = one_bar_scene(bar_x=30.0, target=(2.0, 0.0, 1.5))
        m = self._mapped(sc, dynamic=lambda kind: kind == S.HIT_TARGET)
        self.assertNotEqual(self.q_cls(m, [[1.92, 0.0, 1.5]])[0], LM.OCCUPIED)
        m2 = self._mapped(sc)                                                   # positive control: no mask
        self.assertEqual(self.q_cls(m2, [[1.92, 0.0, 1.5]])[0], LM.OCCUPIED)
        self.assertEqual(self.q_cls(m, [[1.0, 0.0, 1.5]])[0], LM.FREE)          # free space in front still integrated

    def test_blocked_window_inflation_unknown_and_free_sphere(self):
        m = self._mapped(one_bar_scene())
        blk = m.blocked_window(0.0, inflate_m=0.3, unknown_blocks=False)
        look = lambda g, pts: m.window_lookup(g, torch.tensor([pts])).tolist()[0]  # noqa: E731
        self.assertEqual(look(blk, [[1.6, 0.0, 1.5], [1.0, 0.0, 1.5], [2.6, 0.0, 1.5]]), [True, False, False])
        blk_u = m.blocked_window(0.0, inflate_m=0.0, unknown_blocks=True, free_sphere_centre_O=self.p,
                                 free_sphere_r_m=0.4)
        self.assertEqual(look(blk_u, [[2.6, 0.0, 1.5], [0.0, 0.2, 1.5], [0.0, 2.5, 1.5]]), [True, False, True])


from motar_vnext import safety_filter as SF   # noqa: E402


class SafetyFilterTest(unittest.TestCase):
    def _inputs(self, v_des, clearance=None):
        N = v_des.shape[0]
        return SF.FilterInputs(t=0.0, p=torch.tensor([[0.0, 0.0, 1.5]]).expand(N, 3).clone(), v=torch.zeros(N, 3),
                               yaw=torch.zeros(N), v_des=v_des, half_fov=math.radians(33.35),
                               corridor_clearance=clearance)

    def test_s0_riskcap_never_stops_but_s0b_does(self):
        v_des = torch.tensor([[2.5, 0.0, 0.0]])
        near = torch.tensor([0.5])
        out0, _ = SF.apply(SF.FilterConfig(level="S0"), self._inputs(v_des, near))
        out1, _ = SF.apply(SF.FilterConfig(level="S0b"), self._inputs(v_des, near))
        self.assertAlmostEqual(float(out0[0, 0]), 2.0, places=4)       # riskcap floor (speed_governor.py:465-475)
        self.assertAlmostEqual(float(out1[0, 0]), math.sqrt(0.04 + 4 * 0.05) - 0.2, places=4)  # stopcap brakes
        far = torch.tensor([20.0])
        out1f, _ = SF.apply(SF.FilterConfig(level="S0b"), self._inputs(v_des, far))
        self.assertAlmostEqual(float(out1f[0, 0]), 2.5, places=4)      # positive control: open space untouched

    def test_s0_blind_cap(self):
        out, _ = SF.apply(SF.FilterConfig(level="S0"), self._inputs(torch.tensor([[0.0, 2.0, 0.0]]),
                                                                    torch.tensor([20.0])))
        self.assertAlmostEqual(float(out[0, :2].norm()), 1.0, places=4)  # sideways (90 deg) > 33.35 deg half FOV

    def test_r1_redirects_around_a_bar_and_keeps_a_clear_request(self):
        cfgm = LM.MapConfig(voxel_m=0.1, dims=(64, 64, 24))
        cam = G.PinholeCamera().scaled(8)
        p = torch.tensor([[0.0, 0.0, 1.5]])
        q = G.quat_from_euler(torch.zeros(1), torch.zeros(1), torch.zeros(1))
        for bar_x, expect_redirect in ((1.2, True), (30.0, False)):
            m = LM.LocalMap(1, cfgm)
            m.reset(torch.tensor([0]), p)
            origin, dirs, rng, kind = render(one_bar_scene(bar_x=bar_x), cam, p, q)
            m.integrate(0.0, origin, dirs, torch.nan_to_num(rng, posinf=1e3), torch.isfinite(rng) & (rng > 0.315))
            fc = SF.FilterConfig(level="R1")
            x = self._inputs(torch.tensor([[1.5, 0.0, 0.0]]))
            x.frame_blocked = m.blocked_window(0.0, fc.vehicle_r_m + fc.margin_m, False)
            x.grid_map = m
            out, info = SF.apply(fc, x)
            redirected = int(info["reason"][0]) != SF.REASON_NONE
            self.assertEqual(redirected, expect_redirect, msg="bar at %.1f m" % bar_x)


if __name__ == "__main__":
    unittest.main()
