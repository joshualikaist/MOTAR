"""vNext Isaac port stage 2 on the Warp CPU device (docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md, staged order 2):
the body-fixed depth render (aerial_gym/task/navrl_task/vnext_warp_render.py) and the map integration kernel
(motar_vnext/warp_integrate.py), each against its pure-torch reference. No CUDA: Warp's "cpu" device only.

Pass criteria, fixed before the first run (2026-12-01):
- Render vs the analytic box ray cast (render_reference, float64), on random scenes of axis-aligned bars (0.2-0.8 m
  footprints, 3 m tall, on the floor), an oriented target box, the floor and optionally a ceiling, with vehicle roll and
  pitch up to +-35 deg, any yaw, nominal and randomised mount pitch, world coordinates both negative and positive; both
  scene sources (Warp meshes built from the boxes; analytic boxes in the kernel):
  * a pixel is AMBIGUOUS if, in the reference, a slab interval nearly closes, the second surface is within, or the far
    plane is within tol(r) = 1e-4 m + 1e-5 r of the nearest surface (render_reference docstring); share <= 0.5 %;
  * every non-ambiguous pixel: the same kind (NONE / SCENE / FLOOR / CEILING / TARGET), 100 %;
  * every non-ambiguous hit: |range_warp - range_ref| <= tol(r); unit directions within 1e-6;
  * non-vacuous: >= 20 pixels of each of NONE, SCENE, FLOOR, TARGET (and CEILING when on); positive control: a render
    with the mount pitch off by 1 deg disagrees with the reference on >= 100 pixels.
- Integration vs LocalMap.integrate, on rendered frames (depth model with stereo noise, measured-style invalid masks,
  dynamic mask, FAR returns, recentring across voxel boundaries) and on a boundary-stress frame (origins on voxel
  corners, axis-aligned rays, ranges at voxel multiples, NaN / inf ranges), for M-a, M-b and M-c: log_odds, last_obs_t,
  n_obs, evidence and classes byte-identical after every frame (class agreement 100 %, mismatch limit 0). Non-vacuous:
  free and occupied cells present; positive control: an origin shifted by half a voxel changes the state.
- Timing for 4 and 32 envs (M-a, M-c): informative only, printed (line prefix VNEXT_WARP_TIMING); no speed assertion.
Every negative check has a positive control (AGENTS.md "Checks must be non-vacuous").
"""
import hashlib
import importlib.util
import json
import math
import pathlib
import sys
import tempfile
import time
import unittest

import numpy as np
import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import warp as wp
except Exception as exc:  # pragma: no cover - environment dependent
    raise unittest.SkipTest("NVIDIA Warp is not importable in this Python environment (%r); the vNext Warp CPU "
                            "equivalence tests need it (aerialgym conda env: warp 1.0.0)" % (exc,))
if getattr(wp, "__file__", None) is None or not isinstance(getattr(wp, "Mesh", None), type):
    raise ImportError("sys.modules['warp'] is a stub left by another test module, not the warp package")

from motar_vnext import geometry as G           # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import warp_integrate as WI    # noqa: E402

_PATH = ROOT / "aerial_gym" / "task" / "navrl_task" / "vnext_warp_render.py"
# loaded by path under a private name (importing aerial_gym.task... would import isaacgym); the private name is
# registered because dataclasses resolve annotations through sys.modules; no aerial_gym name is stubbed
_SPEC = importlib.util.spec_from_file_location("vnext_warp_render_under_test", _PATH)
R = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = R
_SPEC.loader.exec_module(R)

DEV = "cpu"
TOL_ABS, TOL_REL = 1.0e-4, 1.0e-5
MASK_LIB = pathlib.Path.home() / "motar_tmp" / "cams3_20261127" / "mask_library_v1.npz"
MASK_LIB_SHA = "55c781136c3ce26635cab61d11c2e5fe4cbdcd28a7433cb6c315f858c603a351"
TIMING = {}


def setUpModule():
    wp.init()          # every launch below passes device="cpu"; nothing in this module runs on CUDA


# ---- scene helpers ---------------------------------------------------------------------------------------------------
def make_poses(N, gen, centres, max_tilt_deg=35.0):
    tilt = math.radians(max_tilt_deg)
    roll = (torch.rand(N, generator=gen) * 2 - 1) * tilt
    pitch = (torch.rand(N, generator=gen) * 2 - 1) * tilt
    yaw = (torch.rand(N, generator=gen) * 2 - 1) * math.pi
    # a few explicit attitudes: level, pure pitch down / up, pure roll
    fixed = [(0.0, 0.0), (0.0, math.radians(30)), (0.0, math.radians(-30)), (math.radians(30), 0.0)]
    for i, (r_, p_) in enumerate(fixed[:N]):
        roll[i], pitch[i] = r_, p_
    q = G.quat_from_euler(roll, pitch, yaw)
    alt = 0.6 + torch.rand(N, generator=gen) * 1.8
    p = torch.cat([centres, alt[:, None]], -1)
    return p, q


def make_boxes(p, K, gen, spread=9.0, clear_r=0.6, height=3.0):
    N = p.shape[0]
    xy = p[:, None, :2] + (torch.rand(N, K, 2, generator=gen) * 2 - 1) * spread
    half = 0.1 + torch.rand(N, K, 2, generator=gen) * 0.3                  # 0.2-0.8 m footprints
    lo = torch.cat([xy - half, torch.zeros(N, K, 1)], -1)
    hi = torch.cat([xy + half, torch.full((N, K, 1), height)], -1)
    d = torch.maximum(torch.maximum(lo[..., :2] - p[:, None, :2], p[:, None, :2] - hi[..., :2]),
                      torch.zeros(N, K, 2)).norm(dim=-1)
    near = (d < clear_r)[..., None]
    park = torch.tensor([1000.0, 1000.0, 0.0])
    return torch.where(near, lo + park, lo), torch.where(near, hi + park, hi)


def make_target(origin, R_O_C, gen):
    """A target box in front of each camera (camera coords x, y = lateral, z = 1.5-8 m), random yaw, half the envs
    also rolled; every 4th env inactive."""
    N = origin.shape[0]
    zc = 1.5 + torch.rand(N, generator=gen) * 6.5
    xc = (torch.rand(N, generator=gen) * 2 - 1) * 0.4 * zc
    yc = (torch.rand(N, generator=gen) * 2 - 1) * 0.3 * zc
    pc = torch.stack([xc, yc, zc], -1)
    tp = origin + torch.stack([R_O_C[:, i, 0] * pc[:, 0] + R_O_C[:, i, 1] * pc[:, 1] + R_O_C[:, i, 2] * pc[:, 2]
                               for i in range(3)], -1)
    tp[:, 2] = tp[:, 2].clamp(min=0.2)
    yaw = (torch.rand(N, generator=gen) * 2 - 1) * math.pi
    roll = torch.where(torch.arange(N) % 2 == 0, torch.zeros(N), (torch.rand(N, generator=gen) * 2 - 1) * 0.5)
    tq = G.quat_from_euler(roll, torch.zeros(N), yaw)
    half = torch.tensor([0.14, 0.14, 0.06]).expand(N, 3).clone()
    active = torch.arange(N) % 4 != 3
    return tp, tq, half, active


def centres_mixed(N, gen):
    """Half the envs about a negative-coordinate point (bench arena centred on 0), half in the Isaac arena (0..40 m)."""
    a = torch.tensor([-7.31, 4.13]) + (torch.rand(N, 2, generator=gen) * 2 - 1) * 3.0
    b = torch.tensor([23.62, 31.17]) + (torch.rand(N, 2, generator=gen) * 2 - 1) * 3.0
    return torch.where((torch.arange(N) % 2 == 0)[:, None], a, b)


def build_case(N, K, seed, cfg):
    gen = torch.Generator().manual_seed(seed)
    p, q = make_poses(N, gen, centres_mixed(N, gen))
    lo, hi = make_boxes(p, K, gen)
    pitch = R.sample_mount_pitch(N, cfg, generator=gen)
    origin, Rm = R.camera_pose(p, q, cfg.mount_B, pitch)
    tp, tq, th, ta = make_target(origin, Rm, gen)
    return dict(p=p, q=q, lo=lo, hi=hi, pitch=pitch, tp=tp, tq=tq, th=th, ta=ta, gen=gen)


def render_warp(case, cfg, use_mesh, pitch=None):
    N = case["p"].shape[0]
    meshes = None
    if use_mesh:
        meshes, ids = R.boxes_to_warp_meshes(case["lo"], case["hi"], device=DEV)
        rnd = R.WarpDepthRenderer(N, cfg, device=DEV, mesh_ids=ids)
    else:
        rnd = R.WarpDepthRenderer(N, cfg, device=DEV, boxes_lo=case["lo"], boxes_hi=case["hi"])
    rnd.mount_pitch = (case["pitch"] if pitch is None else pitch).clone()
    out = rnd.render(case["p"], case["q"], target_p=case["tp"], target_q=case["tq"], target_half=case["th"],
                     target_active=case["ta"])
    del meshes
    return rnd, out


def render_ref(case, cfg, out, rays_C):
    return R.render_reference(out.origin, out.R_O_C, rays_C, boxes_lo=case["lo"], boxes_hi=case["hi"],
                              far_plane_m=cfg.far_plane_m, floor_z_m=cfg.floor_z_m, ceiling_z_m=cfg.ceiling_z_m,
                              target_p=case["tp"], target_q=case["tq"], target_half=case["th"],
                              target_active=case["ta"], eps=cfg.hit_eps_m, amb_eps_m=TOL_ABS, amb_rel=TOL_REL)


# ---- camera -----------------------------------------------------------------------------------------------------------
class CameraTest(unittest.TestCase):
    def test_intrinsics_and_resolution(self):
        cfg = R.RenderConfig()
        cam = cfg.camera()
        self.assertEqual((cam.width, cam.height), (78, 58))
        self.assertAlmostEqual(cam.fx, 473.81 / 8, places=6)
        self.assertAlmostEqual(cam.fy, 473.62 / 8, places=6)
        self.assertAlmostEqual(cam.cx, (309.48 + 0.5) / 8 - 0.5, places=6)
        self.assertAlmostEqual(cam.cy, (246.73 + 0.5) / 8 - 0.5, places=6)
        self.assertAlmostEqual(cam.mount_pitch_rad, math.radians(-1.7), places=9)
        self.assertEqual(tuple(cam.mount_B), (0.075, 0.0, 0.025))

    def test_pose_matches_geometry_with_full_attitude(self):
        gen = torch.Generator().manual_seed(11)
        N = 64
        p, q = make_poses(N, gen, (torch.rand(N, 2, generator=gen) * 2 - 1) * 20)
        cfg = R.RenderConfig(mount_pitch_rand_deg=1.5)
        pitch = R.sample_mount_pitch(N, cfg, generator=gen)
        o, Rm = R.camera_pose(p, q, cfg.mount_B, pitch)
        worst_o = worst_r = 0.0
        for e in range(N):
            cam = G.PinholeCamera(mount_B=cfg.mount_B, mount_pitch_rad=float(pitch[e]))
            og, Rg = G.camera_pose_O(cam, p[e:e + 1], q[e:e + 1])
            worst_o = max(worst_o, float((og - o[e:e + 1]).abs().max()))
            worst_r = max(worst_r, float((Rg - Rm[e:e + 1]).abs().max()))
        self.assertLess(worst_o, 1e-5)
        self.assertLess(worst_r, 1e-6)
        # positive controls: a yaw-only (level) camera and a zero mount pitch both differ
        og, Rg = G.camera_pose_O(G.PinholeCamera(mount_pitch_rad=float(pitch[1])), p[1:2], q[1:2], level_camera=True)
        self.assertGreater(float((Rg - Rm[1:2]).abs().max()), 0.1)
        og, Rg = G.camera_pose_O(G.PinholeCamera(mount_pitch_rad=0.0), p[5:6], q[5:6])
        self.assertGreater(float((Rg - Rm[5:6]).abs().max()), 1e-3)

    def test_optical_axis_is_pitched_up(self):
        p = torch.zeros(1, 3)
        q = torch.tensor([[0.0, 0.0, 0.0, 1.0]])
        _, Rm = R.camera_pose(p, q, (0.075, 0.0, 0.025), torch.tensor([math.radians(-1.7)]))
        axis = Rm[0, :, 2]
        self.assertAlmostEqual(float(axis[2]), math.sin(math.radians(1.7)), places=6)    # up
        self.assertGreater(float(axis[0]), 0.999)
        _, Rd = R.camera_pose(p, q, (0.075, 0.0, 0.025), torch.tensor([math.radians(1.7)]))
        self.assertLess(float(Rd[0, 2, 2]), 0.0)                                           # control: + = down

    def test_mount_pitch_randomisation_option(self):
        gen = torch.Generator().manual_seed(3)
        nominal = R.sample_mount_pitch(2000, R.RenderConfig(), generator=gen)
        self.assertTrue(torch.allclose(nominal, torch.full_like(nominal, math.radians(-1.7))))
        r = torch.rad2deg(R.sample_mount_pitch(2000, R.RenderConfig(mount_pitch_rand_deg=1.5), generator=gen))
        self.assertGreaterEqual(float(r.min()), -3.2 - 1e-5)
        self.assertLessEqual(float(r.max()), -0.2 + 1e-5)
        self.assertGreater(float(r.max() - r.min()), 2.8)


# ---- render ----------------------------------------------------------------------------------------------------------
class RenderEquivalenceTest(unittest.TestCase):
    N, K = 16, 48

    def _compare(self, cfg, use_mesh, seed):
        case = build_case(self.N, self.K, seed, cfg)
        rnd, out = render_warp(case, cfg, use_mesh)
        rng_ref, kind_ref, dirs_ref, amb = render_ref(case, cfg, out, rnd.rays_C)
        total = kind_ref.numel()
        n_amb = int(amb.sum())
        kind_w = out.kind.to(torch.int32)
        bad_kind = (kind_w != kind_ref) & ~amb
        hit = (kind_ref != R.KIND_NONE) & (kind_w == kind_ref) & ~amb
        dr = (out.range_m.double() - rng_ref).abs()
        tol = TOL_ABS + TOL_REL * rng_ref.abs()
        bad_rng = hit & ~(dr <= tol)
        counts = {R.KIND_NAMES[k]: int((kind_ref == k).sum()) for k in range(5)}
        detail = "mesh=%s seed=%d counts=%s ambiguous=%d/%d kind_mismatch=%d range_mismatch=%d max_dr=%.3g" % (
            use_mesh, seed, counts, n_amb, total, int(bad_kind.sum()), int(bad_rng.sum()),
            float(dr[hit].max()) if bool(hit.any()) else 0.0)
        print("VNEXT_WARP_RENDER " + detail, file=sys.stderr)
        self.assertLessEqual(n_amb, 0.005 * total, detail)
        self.assertEqual(int(bad_kind.sum()), 0, detail)
        self.assertEqual(int(bad_rng.sum()), 0, detail)
        self.assertLess(float((out.dirs_O.double() - dirs_ref).abs().max()), 1e-6, detail)
        need = ("NONE", "SCENE", "FLOOR", "TARGET") + (("CEILING",) if cfg.ceiling_z_m is not None else ())
        for name in need:
            self.assertGreaterEqual(counts[name], 20, detail)
        self.assertTrue(bool(out.private_target_hit.any()))
        return case, rnd

    def test_mesh_path_matches_analytic_boxes(self):
        cfg = R.RenderConfig(mount_pitch_rand_deg=1.5)
        for seed in (101, 102):
            self._compare(cfg, True, seed)

    def test_box_path_matches_analytic_boxes(self):
        cfg = R.RenderConfig(mount_pitch_rand_deg=1.5)
        self._compare(cfg, False, 103)

    def test_with_ceiling_and_nominal_mount(self):
        cfg = R.RenderConfig(ceiling_z_m=3.5)
        self._compare(cfg, True, 104)
        self._compare(cfg, False, 104)

    def test_positive_control_wrong_mount_pitch_is_detected(self):
        cfg = R.RenderConfig()
        case = build_case(self.N, self.K, 105, cfg)
        rnd, out = render_warp(case, cfg, True, pitch=case["pitch"] + math.radians(1.0))
        o_true, R_true = R.camera_pose(case["p"], case["q"], cfg.mount_B, case["pitch"])
        _, kind_ref, _, _ = R.render_reference(o_true, R_true, rnd.rays_C, boxes_lo=case["lo"], boxes_hi=case["hi"],
                                               far_plane_m=cfg.far_plane_m, floor_z_m=cfg.floor_z_m,
                                               target_p=case["tp"], target_q=case["tq"], target_half=case["th"],
                                               target_active=case["ta"])
        self.assertGreaterEqual(int((out.kind.to(torch.int32) != kind_ref).sum()), 100)

    def test_inactive_target_is_not_rendered(self):
        cfg = R.RenderConfig()
        case = build_case(8, 4, 106, cfg)
        case["ta"] = torch.zeros(8, dtype=torch.bool)
        _, out = render_warp(case, cfg, False)
        self.assertEqual(int(out.private_target_hit.sum()), 0)
        case["ta"] = torch.ones(8, dtype=torch.bool)
        _, out = render_warp(case, cfg, False)
        self.assertGreater(int(out.private_target_hit.sum()), 0)


# ---- depth model ---------------------------------------------------------------------------------------------------
def _flat_output(N, H, W, rng, kind, dirs_z=0.0):
    P = H * W
    dirs = torch.zeros(N, P, 3)
    dirs[..., 0] = 1.0
    dirs[..., 2] = dirs_z
    return R.RenderOutput(origin=torch.zeros(N, 3), R_O_C=torch.eye(3).expand(N, 3, 3).clone(), dirs_O=dirs,
                          range_m=torch.full((N, P), float(rng)), kind=torch.full((N, P), kind, dtype=torch.int32))


class DepthModelTest(unittest.TestCase):
    def setUp(self):
        self.cam = R.RenderConfig().camera()
        self.H, self.W = self.cam.height, self.cam.width
        self.rays = R.unit_rays_C(self.cam)
        self.cz = self.rays[:, 2]
        self.quiet = R.DepthModelConfig(stereo_sigma_d_px=0.0)

    def _out_with_z(self, z):
        out = _flat_output(1, self.H, self.W, 1.0, R.KIND_SCENE)
        out.range_m = (z / self.cz)[None, :].clone()
        return out

    def test_minz_top_rows_and_far(self):
        top = R.top_invalid_rows(self.quiet, self.H)
        self.assertEqual(top, round(19 / 468 * 58))
        for z, ok in ((0.30, False), (0.33, True), (3.0, True), (8.0, True)):
            fr = R.depth_model(self._out_with_z(torch.full_like(self.cz, z)), self.rays, self.H, self.W, self.quiet)
            body = fr.valid[0, top:, :]
            self.assertEqual(bool(body.all()), ok, z)
            self.assertEqual(bool(body.any()), ok, z)
            self.assertFalse(bool(fr.valid[0, :top].any()))
            self.assertEqual(bool(fr.far[0, top:].all()), z > 5.0)
            self.assertEqual(bool(fr.far[0, top:].any()), z > 5.0)
            if ok:
                self.assertTrue(torch.allclose(fr.depth_z[0, top:], torch.full_like(fr.depth_z[0, top:], z), atol=1e-5))
            self.assertTrue(bool((fr.depth_z[~fr.valid] == 0).all()))

    def test_no_return_sky_invalid_horizon_far(self):
        sky = R.depth_model(_flat_output(1, self.H, self.W, 0.0, R.KIND_NONE, dirs_z=0.5), self.rays, self.H, self.W,
                            self.quiet)
        self.assertFalse(bool(sky.valid.any()))
        hor = R.depth_model(_flat_output(1, self.H, self.W, 0.0, R.KIND_NONE, dirs_z=0.0), self.rays, self.H, self.W,
                            self.quiet)
        top = R.top_invalid_rows(self.quiet, self.H)
        self.assertTrue(bool(hor.valid[0, top:].all()))
        self.assertTrue(bool(hor.far[0, top:].all()))
        self.assertTrue(torch.allclose(hor.range_m.view(1, self.H, self.W)[0, top:], torch.tensor(30.0), atol=1e-4))

    def test_far_returns_integrate_free_to_5m_only(self):
        """FAR rule end to end: a valid 8 m return integrated with max_range 5 m writes free space and no hit; the
        positive control at 3 m writes an occupied voxel."""
        for rng, expect_occ in ((8.0, False), (3.0, True)):
            lm = LM.LocalMap(1, WI.map_config("M-c"))
            p = torch.tensor([[10.0, 10.0, 1.2]])
            lm.reset(torch.tensor([0]), p)
            dirs = torch.tensor([[[1.0, 0.0, 0.0]]])
            lm.integrate(0.0, p, dirs, torch.tensor([[rng]]), torch.tensor([[True]]), max_range_m=5.0)
            cls = lm.classes(0.0)
            self.assertEqual(bool((cls == LM.OCCUPIED).any()), expect_occ)
            self.assertGreater(int((cls == LM.FREE).sum()), 10)
            q = lm.query_points(0.0, torch.tensor([[[10.0 + min(rng, 5.0) - 0.45, 10.0, 1.2], [14.9, 10.0, 1.2]]]))
            self.assertEqual(int(q[0, 0]), LM.FREE)
            if not expect_occ:
                self.assertEqual(int(q[0, 1]), LM.UNKNOWN)            # nothing written between 4.8 m and 5 m

    def test_stereo_noise_scale_and_determinism(self):
        cfg = R.DepthModelConfig()
        N = 64
        out = _flat_output(N, self.H, self.W, 1.0, R.KIND_SCENE)
        out.range_m = (3.0 / self.cz)[None, :].expand(N, -1).clone()
        g1, g2 = torch.Generator().manual_seed(5), torch.Generator().manual_seed(5)
        a = R.depth_model(out, self.rays, self.H, self.W, cfg, stereo_generator=g1)
        b = R.depth_model(out, self.rays, self.H, self.W, cfg, stereo_generator=g2)
        self.assertTrue(torch.equal(a.depth_z, b.depth_z))
        top = R.top_invalid_rows(cfg, self.H)
        z = a.depth_z[:, top:, :].reshape(-1)
        sigma = 9.0 * 0.1 / 29.88
        self.assertLess(abs(float(z.std()) / sigma - 1.0), 0.03)
        self.assertLess(abs(float(z.mean()) - 3.0), 4 * sigma / math.sqrt(z.numel()))
        q = R.depth_model(out, self.rays, self.H, self.W, self.quiet)
        self.assertTrue(torch.allclose(q.depth_z[:, top:], torch.full_like(q.depth_z[:, top:], 3.0), atol=1e-5))
        self.assertGreater(float((a.depth_z - q.depth_z).abs().max()), 0.05)    # control: noise is on

    def test_invalid_mask_hook_applies(self):
        out = self._out_with_z(torch.full_like(self.cz, 2.0))
        mask = torch.zeros(1, self.H, self.W, dtype=torch.bool)
        mask[0, 20:30, 10:40] = True
        fr = R.depth_model(out, self.rays, self.H, self.W, self.quiet, invalid_mask=mask)
        self.assertFalse(bool(fr.valid[mask].any()))
        top = R.top_invalid_rows(self.quiet, self.H)
        rest = ~mask.clone()
        rest[0, :top] = False
        self.assertTrue(bool(fr.valid[rest].all()))


class MaskLibraryTest(unittest.TestCase):
    def test_pooling_rules(self):
        m = torch.zeros(1, 8, 8, dtype=torch.bool)
        m[0, 0:4, 0:4] = True                    # block (0, 0) fully invalid
        m[0, 0:4, 4:8] = True
        m[0, 1, 5] = False                       # block (0, 1) one valid source pixel
        m[0, 6, 2] = True                        # block (1, 0) one invalid source pixel
        allp = R.pool_masks(m, 4, 2, 2, "all")[0]
        anyp = R.pool_masks(m, 4, 2, 2, "any")[0]
        self.assertEqual(allp.tolist(), [[True, False], [False, False]])
        self.assertEqual(anyp.tolist(), [[True, True], [True, False]])
        with self.assertRaises(ValueError):
            R.pool_masks(m, 4, 3, 2, "all")

    def test_pointer_advance_jump_and_scene_end(self):
        F_ = 10
        masks = torch.zeros(F_, 8, 8, dtype=torch.bool)
        for f in range(F_):
            masks[f, :, :] = (f % 2 == 1)
        starts = [0, 4, 10]
        gen = torch.Generator().manual_seed(1)
        lib = R.MeasuredInvalidMasks(masks, starts, 64, 2, 2, 4, advance_p=1.0, jump_p=0.0, generator=gen)
        at_end = 0
        for _ in range(30):
            before = lib.ptr.clone()
            out = lib.step()
            inside = before + 1 < lib.scene_end[before]
            # advance_p = 1, jump_p = 0: inside a scene the pointer moves one frame; at its end it jumps (fresh draw)
            self.assertTrue(torch.equal(lib.ptr[inside], before[inside] + 1))
            at_end += int((~inside).sum())
            self.assertTrue(torch.equal(out, lib.masks[lib.ptr]))
        self.assertGreater(at_end, 0)
        frozen = R.MeasuredInvalidMasks(masks, starts, 64, 2, 2, 4, advance_p=0.0, jump_p=0.0, generator=gen)
        p0 = frozen.ptr.clone()
        for _ in range(5):
            frozen.step()
        self.assertTrue(torch.equal(frozen.ptr, p0))

    def test_npz_sha_check(self):
        masks = np.zeros((6, 8, 8), dtype=bool)
        masks[2] = True
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "lib.npz"
            np.savez(path, masks=masks, scene_start=np.array([0, 3, 6], dtype=np.int64))
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            lib = R.MeasuredInvalidMasks.from_npz(path, sha, 4, 2, 2, 4, generator=torch.Generator().manual_seed(0))
            self.assertEqual(tuple(lib.step().shape), (4, 2, 2))
            with self.assertRaises(ValueError):
                R.MeasuredInvalidMasks.from_npz(path, "0" * 64, 4, 2, 2, 4)

    @unittest.skipUnless(MASK_LIB.exists(), "measured mask library not on this host: %s" % MASK_LIB)
    def test_measured_library_at_78x58(self):
        cam = R.RenderConfig().camera()
        lib = R.MeasuredInvalidMasks.from_npz(MASK_LIB, MASK_LIB_SHA, 4, cam.height, cam.width, 4,
                                              generator=torch.Generator().manual_seed(0))
        self.assertEqual(tuple(lib.masks.shape), (1849, 58, 78))
        share = float(lib.masks.float().mean())
        print("VNEXT_WARP_MASKLIB pooled_all_invalid_share=%.4f top2rows=%.4f" % (
            share, float(lib.masks[:, :2].float().mean())), file=sys.stderr)
        self.assertGreater(share, 0.0)
        self.assertLess(share, 0.5)


# ---- integration -----------------------------------------------------------------------------------------------------
def rendered_frames(N, steps, seed, with_mask=True):
    """Rendered depth frames along a path that crosses voxel boundaries: list of (p, origin, dirs, range, valid, dyn)."""
    cfg = R.RenderConfig()
    gen = torch.Generator().manual_seed(seed)
    centres = centres_mixed(N, gen)
    p0, q = make_poses(N, gen, centres, max_tilt_deg=25.0)
    lo, hi = make_boxes(p0, 60, gen, spread=7.0)
    rnd = R.WarpDepthRenderer(N, cfg, device=DEV, boxes_lo=lo, boxes_hi=hi)
    dm = R.DepthModelConfig()
    sg = torch.Generator().manual_seed(seed + 1)
    masks = (torch.rand(12, rnd.H * 4, rnd.W * 4, generator=gen) < 0.08)
    hook = R.MeasuredInvalidMasks(masks, [0, 6, 12], N, rnd.H, rnd.W, 4, pool="centre",
                                  generator=torch.Generator().manual_seed(seed + 2)) if with_mask else None
    vel = torch.tensor([0.37, -0.29, 0.0])
    frames = []
    for k in range(steps):
        p = p0 + vel * k
        out = rnd.render(p, q)
        fr = R.depth_model(out, rnd.rays_C, rnd.H, rnd.W, dm, stereo_generator=sg,
                           invalid_mask=hook.step() if hook is not None else None)
        valid = fr.valid.view(N, -1)
        rng = torch.where(valid, fr.depth_z.view(N, -1) / rnd.rays_C[None, :, 2], torch.zeros(N, rnd.P))
        dyn = torch.rand(N, rnd.P, generator=gen) < 0.03
        frames.append((p, out.origin, out.dirs_O, rng, valid, dyn))
    return frames


def boundary_frame(cfg_map, N=3):
    """Origins on voxel corners, axis-aligned and diagonal rays, ranges at voxel multiples; NaN / inf ranges on
    invalid rays and inf on valid ones (FAR to the max range, no hit)."""
    v = cfg_map.voxel_m
    p = torch.tensor([[4 * v, -6 * v, 1.0], [-11 * v, 7 * v, 6 * v], [0.0, 0.0, 5 * v]])[:N]
    base = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [1, 1, 0], [1, -1, 1], [-1, 1, -1],
            [3, 1, 0], [1, 3, 2]]
    d = torch.tensor(base, dtype=torch.float32)
    d = d / d.norm(dim=-1, keepdim=True)
    P = d.shape[0] * 6
    dirs = d.repeat(6, 1)[None].expand(N, P, 3).contiguous()
    mult = torch.tensor([3.0, 7.0, 12.0, 20.0, 40.0, 49.0]).repeat_interleave(d.shape[0])
    rng = (mult * v)[None].expand(N, P).clone()
    valid = torch.ones(N, P, dtype=torch.bool)
    valid[:, ::7] = False
    rng[:, ::7] = float("nan")
    rng[:, 3::7] = float("inf")
    valid[:, 5::13] = False
    rng[:, 5::13] = float("inf")
    return p, p.clone(), dirs, rng, valid, torch.zeros(N, P, dtype=torch.bool)


def state_mismatch(a, b, t):
    out = {}
    for name in ("log_odds", "last_obs_t", "n_obs", "evidence", "origin"):
        x, y = getattr(a, name), getattr(b, name)
        out[name] = int((x != y).sum()) if x.shape == y.shape else -1
    out["classes"] = int((a.classes(t) != b.classes(t)).sum())
    return out


class IntegrateEquivalenceTest(unittest.TestCase):
    def _run(self, preset, frames, max_range_m, dt=0.1):
        cfg = WI.map_config(preset)
        N = frames[0][0].shape[0]
        ref = LM.LocalMap(N, cfg)
        war = WI.WarpLocalMap(N, cfg)
        ids = torch.arange(N)
        ref.reset(ids, frames[0][0])
        war.reset(ids, frames[0][0])
        for k, (p, origin, dirs, rng, valid, dyn) in enumerate(frames):
            t = k * dt
            ref.recentre(p)
            war.recentre(p)
            ref.integrate(t, origin, dirs, rng, valid, dynamic=dyn, max_range_m=max_range_m)
            war.integrate(t, origin, dirs, rng, valid, dynamic=dyn, max_range_m=max_range_m)
            mm = state_mismatch(ref, war, t)
            self.assertEqual(sum(mm.values()), 0, "%s frame %d: %s" % (preset, k, mm))
        cls = ref.classes(t)
        return int((cls == LM.FREE).sum()), int((cls == LM.OCCUPIED).sum())

    def test_rendered_frames_all_presets(self):
        frames = rendered_frames(6, 8, 201)
        for preset in ("M-a", "M-b", "M-c"):
            for max_range in (5.0, 10.0):
                n_free, n_occ = self._run(preset, frames, max_range)
                print("VNEXT_WARP_INTEGRATE preset=%s max_range=%.0f free=%d occupied=%d class_agreement=100%%"
                      % (preset, max_range, n_free, n_occ), file=sys.stderr)
                self.assertGreater(n_free, 1000)
                self.assertGreater(n_occ, 50)

    def test_boundary_stress_frame(self):
        for preset in ("M-a", "M-b", "M-c"):
            fr = boundary_frame(WI.map_config(preset))
            n_free, n_occ = self._run(preset, [fr], 5.0)
            self.assertGreater(n_free, 10)
            self.assertGreater(n_occ, 5)

    def test_positive_control_shifted_origin_differs(self):
        cfg = WI.map_config("M-c")
        p, origin, dirs, rng, valid, dyn = rendered_frames(4, 1, 202, with_mask=False)[0]
        ref, war = LM.LocalMap(4, cfg), WI.WarpLocalMap(4, cfg)
        ref.reset(torch.arange(4), p)
        war.reset(torch.arange(4), p)
        ref.integrate(0.0, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
        war.integrate(0.0, origin + torch.tensor([0.5 * cfg.voxel_m, 0.0, 0.0]), dirs, rng, valid, dynamic=dyn,
                      max_range_m=5.0)
        self.assertGreater(state_mismatch(ref, war, 0.0)["classes"], 100)

    def test_dispatch_and_flag(self):
        cfg = WI.map_config("M-a")
        p, origin, dirs, rng, valid, dyn = rendered_frames(2, 1, 203, with_mask=False)[0]
        a, b, c = LM.LocalMap(2, cfg), WI.WarpLocalMap(2, cfg, use_warp=False), LM.LocalMap(2, cfg)
        for m in (a, b, c):
            m.reset(torch.arange(2), p)
        a.integrate(0.0, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
        b.integrate(0.0, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
        WI.integrate(c, 0.0, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0, use_warp=True)
        self.assertEqual(sum(state_mismatch(a, b, 0.0).values()), 0)
        self.assertEqual(sum(state_mismatch(a, c, 0.0).values()), 0)
        self.assertEqual(WI.ISAAC_MAP_PRESET, "M-c")
        self.assertEqual((WI.isaac_map_config().voxel_m, WI.isaac_map_config().dims), (0.20, (64, 64, 12)))
        self.assertEqual(LM.MapConfig(), WI.map_config(WI.BENCH_MAP_PRESET))

    def test_reciprocal_division_mode_is_reported(self):
        """Informative: torch CUDA is expected to divide by a scalar through its float32 reciprocal (unverified; B0); on
        the CPU the 'recip' mode may differ from LocalMap.integrate at voxel boundaries. Counted, not asserted."""
        frames = rendered_frames(6, 4, 204)
        cfg = WI.map_config("M-c")
        ref, war = LM.LocalMap(6, cfg), WI.WarpLocalMap(6, cfg, div_mode="recip")
        ref.reset(torch.arange(6), frames[0][0])
        war.reset(torch.arange(6), frames[0][0])
        total = 0
        for k, (p, origin, dirs, rng, valid, dyn) in enumerate(frames):
            ref.recentre(p)
            war.recentre(p)
            ref.integrate(k * 0.1, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
            war.integrate(k * 0.1, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
            total = state_mismatch(ref, war, k * 0.1)["classes"]
        print("VNEXT_WARP_RECIP_MODE preset=M-c class_mismatch_after_4_frames=%d" % total, file=sys.stderr)


# ---- timing (informative) ----------------------------------------------------------------------------------------------
def _median_ms(fn, reps=3):
    fn()
    ts = []
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        ts.append((time.perf_counter() - t0) * 1e3)
    return float(np.median(ts))


class TimingInformativeTest(unittest.TestCase):
    def test_cpu_timing_4_and_32_envs(self):
        rows = []
        cfg = R.RenderConfig()
        for N in (4, 32):
            case = build_case(N, 60, 300 + N, cfg)
            meshes, ids = R.boxes_to_warp_meshes(case["lo"], case["hi"], device=DEV)
            rm = R.WarpDepthRenderer(N, cfg, device=DEV, mesh_ids=ids)
            rb = R.WarpDepthRenderer(N, cfg, device=DEV, boxes_lo=case["lo"], boxes_hi=case["hi"])
            args = dict(target_p=case["tp"], target_q=case["tq"], target_half=case["th"], target_active=case["ta"])
            out = rm.render(case["p"], case["q"], **args)
            t_mesh = _median_ms(lambda: rm.render(case["p"], case["q"], **args))
            t_box = _median_ms(lambda: rb.render(case["p"], case["q"], **args))
            t_ref = _median_ms(lambda: R.render_reference(out.origin, out.R_O_C, rm.rays_C, boxes_lo=case["lo"],
                                                          boxes_hi=case["hi"], far_plane_m=cfg.far_plane_m,
                                                          floor_z_m=cfg.floor_z_m, target_p=case["tp"],
                                                          target_q=case["tq"], target_half=case["th"],
                                                          target_active=case["ta"], dtype=torch.float32), reps=2)
            fr = R.depth_model(out, rm.rays_C, rm.H, rm.W, R.DepthModelConfig(),
                               stereo_generator=torch.Generator().manual_seed(1))
            valid = fr.valid.view(N, -1)
            rng = torch.where(valid, fr.depth_z.view(N, -1) / rm.rays_C[None, :, 2], torch.zeros(N, rm.P))
            for preset in ("M-a", "M-c"):
                mc = WI.map_config(preset)
                a, b = LM.LocalMap(N, mc), WI.WarpLocalMap(N, mc)
                a.reset(torch.arange(N), case["p"])
                b.reset(torch.arange(N), case["p"])
                t_int_t = _median_ms(lambda: a.integrate(0.0, out.origin, out.dirs_O, rng, valid, max_range_m=5.0),
                                     reps=2)
                t_int_w = _median_ms(lambda: b.integrate(0.0, out.origin, out.dirs_O, rng, valid, max_range_m=5.0))
                # the timed maps saw different numbers of frames; compare one frame on fresh maps
                a, b = LM.LocalMap(N, mc), WI.WarpLocalMap(N, mc)
                for m in (a, b):
                    m.reset(torch.arange(N), case["p"])
                    m.integrate(0.0, out.origin, out.dirs_O, rng, valid, max_range_m=5.0)
                self.assertEqual(sum(state_mismatch(a, b, 0.0).values()), 0)
                rows.append(dict(N=N, preset=preset, render_warp_mesh_ms=round(t_mesh, 2),
                                 render_warp_boxes_ms=round(t_box, 2), render_torch_ref_f32_ms=round(t_ref, 2),
                                 integrate_torch_ms=round(t_int_t, 2), integrate_warp_ms=round(t_int_w, 2)))
            del meshes
        TIMING["rows"] = rows
        TIMING["torch_threads"] = torch.get_num_threads()
        print("VNEXT_WARP_TIMING " + json.dumps(TIMING), file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
