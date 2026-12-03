"""CPU tests of the vNext Isaac port stage 3 (docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md): the runtime wrapper
aerial_gym/task/navrl_task/navrl_vnext.py, tools/vnext_entry.py, aerial_gym/rl_training/rl_games/vnext_network.py and
ppo_vnext_c.yaml. No Isaac Gym: a fake task class carries the tensors NavRLTask exposes (obs_dict, target_position,
task_obs, sim_env.sim_steps, ...) and a first-order 'physics' step; modules are loaded by path (importing aerial_gym would
import isaacgym). No CUDA.

Checks (each negative check has a positive control, AGENTS.md "Checks must be non-vacuous"):
- settings and the NavRLTask environment contract: refusals and the accepted defaults;
- install order and refusals: a second install, another runtime wrapper on the class, a task_config outside the
  contract; uninstall restores the original methods; apply_config sets the schema dimensions;
- obs / state dimensions equal the obs_builder schema constants; observations finite;
- the pipeline camera is RenderConfig's EEPROM camera with the -1.7 deg mount (stage-2 note 1), not PinholeCamera();
- map crop at M-c: every 0.20 m voxel column inside +-3.0 m is seen at any heading; the height band takes the layers
  intersecting z_est +- 0.15 m (a layer above it is not seen);
- F-OFF passes the command through unchanged (latch and scan off); the delay buffer applies the decision-time
  command k steps later; with R6 an obstacle ahead changes the command (positive control); D's SCAN overrides it;
- T-GT2: after the emulator, mutating the GT target position / orientation, the renderer-private hit bit and the GT
  bar tensors leaves the actor observation byte-identical (while the critic state changes); mutating the
  DetectorOutput changes the actor observation (positive control);
- reward / termination wiring on fake steps: CRASH (geometry and the PhysX flag) > CONTACT > OUT_OF_BOUNDS, SUCCESS
  and SAFE_MISS after a 1 s visible hold in (forced) FINAL, TIMEOUT stays a truncation (no termination, no terminal
  reward);
- placement: hidden targets are occluded from the start camera; OBSERVE-band starts are in view with a clear line of
  sight;
- network forward shapes on the CPU (actor ~0.45 M parameters, squashed-Gaussian actions in (-1, 1), central-value
  critic on the 1,068-D state); the YAML loads with the PPO contract;
- the entry's refusals (preregistration not committed / modified / untracked, dirty worktree, PYTHONPATH and import
  origin, runner arguments, PPO contract, run kinds, CUDA device count) with positive controls.
"""
import importlib.util
import math
import os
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

try:
    import warp as _wp  # noqa: F401  (vnext_warp_render imports warp at module level)
except Exception as exc:  # pragma: no cover - environment dependent
    raise unittest.SkipTest("NVIDIA Warp is not importable (%r); the vNext render module needs it" % (exc,))
if getattr(_wp, "__file__", None) is None or not isinstance(getattr(_wp, "Mesh", None), type):
    raise ImportError("sys.modules['warp'] is a stub left by another test module, not the warp package")

from motar_vnext import geometry as G           # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import obs_builder as OB       # noqa: E402
from motar_vnext import outcome_reward as OR    # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
from motar_vnext import warp_integrate as WI    # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VN = _load("vnext_wrapper_under_test", ROOT / "aerial_gym/task/navrl_task/navrl_vnext.py")
E = _load("vnext_entry_under_test", ROOT / "tools/vnext_entry.py")
R = VN._modules().R
YAML_PATH = ROOT / "aerial_gym/rl_training/rl_games/ppo_vnext_c.yaml"

GOOD_TASK_ENV = {"NAVRL_VISION": "1", "NAVRL_PERCEPTION": "0", "NAVRL_EPISODE_LEN_STEPS": "600",
                 "NAVRL_MAX_VELOCITY": "2.0", "NAVRL_YAW_RATE_MAX": "1.5708", "NAVRL_GENERAL_TRAIN": "1",
                 "NAVRL_FOV_CURRICULUM_EPOCHS": "0", "NAVRL_ARENA_XY": "40", "NAVRL_ARENA_Z": "3",
                 "NAVRL_BAR_POOL": "bars_h3_thin", "NAVRL_NUM_BARS": "205", "NAVRL_MAX_BARS": "205",
                 "NAVRL_DENSITY_CURRICULUM": "0", "NAVRL_GENERAL_GOAL_DIST_MIN": "5",
                 "NAVRL_GENERAL_GOAL_DIST_MAX": "15", "NAVRL_SPEED_GOVERNOR": "off"}
GOOD_PPO_ENV = {"NAVRL_ACTION_POLICY": "squashed_gaussian", "NAVRL_ACTION_STD": "0.30,0.30,0.05,0.15",
                "NAVRL_PPO_KL_STOP": "0.04", "NAVRL_PPO_EPOCH_ROLLBACK": "1", "NAVRL_PPO_ROLLBACK_LR_FACTOR": "0.5",
                "NAVRL_PPO_ROLLBACK_MIN_LR": "1e-6", "NAVRL_PPO_ROLLBACK_PATIENCE": "5",
                "NAVRL_PPO_LOG_RATIO_CLAMP": "10.0", "NAVRL_RESET_ACTOR_OPTIMIZER": "0",
                "NAVRL_SAVE_FREQUENCY": "250", "NAVRL_ENTROPY_COEF": "0.0", "NAVRL_LEARNING_RATE": "3e-5"}


# ==== fake task ======================================================================================================
class _TC:
    max_velocity = 2.0              # D-2026-12-01-5 (was 1.5)
    yaw_rate_max = 1.5708
    episode_len_steps = 600
    flight_altitude = 1.5
    action_space_dim = 4
    success_radius = 0.40


def _quat_yaw(yaw):
    z = torch.zeros_like(yaw)
    return G.quat_from_euler(z, z, yaw)


def make_task_cls():
    class SimEnv:
        def __init__(self, n):
            self.sim_steps = torch.zeros(n, dtype=torch.long)

    class FakeTask:
        """The NavRLTask surface navrl_vnext reads and wraps. Env e has its arena at x offset 50 e (world frame)."""

        def __init__(self, n=3, bars=None, start_xy=None, start_yaw=None, fallback_goal=None):
            self.num_envs, self.device, self.step_dt = n, "cpu", 0.1
            self.task_config = _TC
            off = torch.zeros(n, 3)
            off[:, 0] = 50.0 * torch.arange(n, dtype=torch.float32)
            self.env_offset = off
            b_min = off.clone()
            b_max = off + torch.tensor([40.0, 40.0, 3.0])
            if bars is None:
                bars = [(26.0, 20.0, 0.15, 0.15)]           # one bar 6 m in front of the default start
            K = len(bars)
            pos = torch.zeros(n, K, 3)
            half = torch.zeros(n, K, 3)
            for k, (x, y, hx, hy) in enumerate(bars):
                pos[:, k] = off + torch.tensor([x, y, 1.5])
                half[:, k] = torch.tensor([hx, hy, 1.5])
            self.obs_dict = {"env_bounds_min": b_min, "env_bounds_max": b_max, "obstacle_position": pos,
                             "asset_collision_half_extents": half, "robot_position": torch.zeros(n, 3),
                             "robot_orientation": torch.zeros(n, 4), "robot_linvel": torch.zeros(n, 3),
                             "robot_angvel": torch.zeros(n, 3), "crashes": torch.zeros(n)}
            self.start_xy = torch.tensor([20.0, 20.0]).expand(n, 2).clone() if start_xy is None else start_xy
            self.start_yaw = torch.zeros(n) if start_yaw is None else start_yaw
            self.fallback_goal = fallback_goal
            self.terminations = self.obs_dict["crashes"]
            self.truncations = torch.zeros(n)
            self.rewards = torch.zeros(n)
            self.captured_now = torch.zeros(n, dtype=torch.bool)
            self.crashed_now = torch.zeros(n, dtype=torch.bool)
            self.target_position = torch.zeros(n, 3)
            self._bar_offset, self.n_bars_active = 0, K
            self.task_obs = {"observations": torch.zeros(n, OB.ACTOR_FLAT_DIM),
                             "states": torch.zeros(n, OB.CRITIC_DIM)}
            self._visible_now = torch.zeros(n, dtype=torch.bool)
            self.sim_env = SimEnv(n)
            self.controller_inputs = []
            self.orig_reward_calls = 0

        # -- methods the wrapper wraps / replaces --
        def transform_action_to_command(self, actions):
            self.controller_inputs.append(actions.clone())
            return actions

        def compute_state_reward_and_terminations(self):
            self.orig_reward_calls += 1
            rel = self.obs_dict["robot_position"] - self.target_position
            self.captured_now = rel.norm(dim=-1) < self.task_config.success_radius
            self.rewards[:] = 123.0
            self.terminations[:] = 0.0

        def reset_idx(self, env_ids):
            ids = torch.as_tensor(env_ids).long()
            p = torch.zeros(len(ids), 3)
            p[:, :2] = self.start_xy[ids] + self.env_offset[ids, :2]
            p[:, 2] = self.task_config.flight_altitude
            self.obs_dict["robot_position"][ids] = p
            self.obs_dict["robot_orientation"][ids] = _quat_yaw(self.start_yaw[ids])
            self.obs_dict["robot_linvel"][ids] = 0.0
            self.obs_dict["robot_angvel"][ids] = 0.0
            self.sim_env.sim_steps[ids] = 0
            goal = self._sample_general_target(ids, p, self.obs_dict["env_bounds_min"][ids],
                                               self.obs_dict["env_bounds_max"][ids], None, None)
            self.target_position[ids] = goal

        def _sample_general_target(self, env_ids, start_pos, b_min, b_max, bars_xy, bar_half):
            g = start_pos.clone()
            g[:, 0] += 6.0 if self.fallback_goal is None else self.fallback_goal
            return g

        def process_obs_for_task(self):
            raise AssertionError("must be replaced by the wrapper")

        def add_static_safety_reward(self):
            raise AssertionError("must be replaced by the wrapper")

    return FakeTask


def settings(**over):
    env = {k: str(v) for k, v in over.items()}
    return VN.settings_from_env(env)


def make_task(n=3, s=None, **kw):
    cls = make_task_cls()
    VN.install_task(cls, s if s is not None else settings())
    task = cls(n, **kw)
    task.reset_idx(torch.arange(n))
    task.process_obs_for_task()
    return task


def physics_step(task, actions):
    """One control step of the fake task (the NavRLTask.step order): command -> first-order 'physics' (the controller
    action applied exactly in the current heading frame) -> reward / terminations -> resets -> observation."""
    cmd = task.transform_action_to_command(actions)
    od = task.obs_dict
    yaw = G.yaw_of(od["robot_orientation"])
    vH = cmd[:, 0:2] * task.task_config.max_velocity
    c, s = torch.cos(yaw), torch.sin(yaw)
    v = torch.stack([c * vH[:, 0] - s * vH[:, 1], s * vH[:, 0] + c * vH[:, 1], torch.zeros_like(c)], -1)
    yr = cmd[:, 3] * task.task_config.yaw_rate_max
    od["robot_position"] = od["robot_position"] + v * task.step_dt
    od["robot_linvel"] = v
    od["robot_angvel"] = torch.stack([torch.zeros_like(yr), torch.zeros_like(yr), yr], -1)
    od["robot_orientation"] = _quat_yaw(yaw + yr * task.step_dt)
    task.sim_env.sim_steps += 1
    task.compute_state_reward_and_terminations()
    done = (task.terminations > 0) | (task.sim_env.sim_steps >= task.task_config.episode_len_steps)
    if bool(done.any()):
        task.reset_idx(done.nonzero().flatten())
    task.process_obs_for_task()
    return task._vnext_outcome.clone()


# ==== settings, contract, install ======================================================================================
class Settings(unittest.TestCase):
    def test_defaults_and_refusals(self):
        s = VN.settings_from_env({})
        self.assertEqual((s["VNEXT_DELAY_MIN"], s["VNEXT_DELAY_MAX"], s["VNEXT_FILTER_LEVEL"]), (1, 2, "R6"))
        self.assertEqual(s["VNEXT_TARGET_HALF_M"], (0.15, 0.15, 0.05))
        self.assertEqual(s["VNEXT_MASK_POOL"], "centre")
        bad = [{"VNEXT_TYPO": "1"}, {"VNEXT_WARP": "yes"}, {"VNEXT_DELAY_MIN": "2", "VNEXT_DELAY_MAX": "1"},
               {"VNEXT_FILTER_LEVEL": "R4"}, {"VNEXT_TARGET_DIST_MIN_M": "15", "VNEXT_TARGET_DIST_MAX_M": "5"},
               {"VNEXT_MASK_SHA256": "0" * 64}, {"VNEXT_MASK_LIBRARY": "/nonexistent.npz", "VNEXT_MASK_SHA256": "0" * 64},
               {"VNEXT_TEST_START": "final"}, {"VNEXT_TEST": "1", "VNEXT_TEST_D_STAR_M": "0.1"},
               {"VNEXT_CRASH_RADIUS_M": "nan"}, {"VNEXT_TARGET_HALF_M": "0.1,0.1"}]
        for env in bad:
            with self.subTest(env=env), self.assertRaises(ValueError):
                VN.settings_from_env(env)
        self.assertIsNotNone(VN.settings_from_env({"VNEXT_OUT_ROOT": "/x", "VNEXT_NUM_BARS": "150", "VNEXT_RECEIPT": "r"}))
        ok = VN.settings_from_env({"VNEXT_TEST": "1", "VNEXT_TEST_START": "final", "VNEXT_TEST_D_STAR_M": "0.75"})
        self.assertEqual(VN.test_switches_on(ok), ["VNEXT_TEST_START", "VNEXT_TEST_D_STAR_M"])
        self.assertEqual(VN.test_switches_on(s), [])

    def test_task_env_contract(self):
        s = VN.settings_from_env({})
        self.assertEqual(VN.task_env_problems(GOOD_TASK_ENV, settings=s), [])
        bad = [dict(GOOD_TASK_ENV, NAVRL_PERCEPTION="1"), dict(GOOD_TASK_ENV, NAVRL_MAX_VELOCITY="2.5"),
               dict(GOOD_TASK_ENV, NAVRL_MAX_VELOCITY="1.5"),
               dict(GOOD_TASK_ENV, NAVRL_TARGET_ROUTE_MODE="global_astar_v1"),
               dict(GOOD_TASK_ENV, NAVRL_YAW_RATE_MAX="3.0"), dict(GOOD_TASK_ENV, NAVRL_EPISODE_LEN_STEPS="300"),
               dict(GOOD_TASK_ENV, NAVRL_DENSITY_CURRICULUM="1"), dict(GOOD_TASK_ENV, NAVRL_SPEED_GOVERNOR="riskcap"),
               dict(GOOD_TASK_ENV, NAVRL_TARGET_SPEED_FINAL="1.5"), dict(GOOD_TASK_ENV, NAVRL_NUM_BARS=""),
               dict(GOOD_TASK_ENV, NAVRL_CAMS2="1"), dict(GOOD_TASK_ENV, NAVRL_SENSOR_ABLATION="no_lidar"),
               dict(GOOD_TASK_ENV, NAVRL_FOV_CURRICULUM_EPOCHS="3000"),
               dict(GOOD_TASK_ENV, NAVRL_GENERAL_GOAL_DIST_MAX="28"), dict(GOOD_TASK_ENV, NAVRL_MAX_BARS="100")]
        for env in bad:
            with self.subTest(env={k: v for k, v in env.items() if GOOD_TASK_ENV.get(k) != v}):
                self.assertTrue(VN.task_env_problems(env, settings=s))
        self.assertEqual(VN.task_env_problems(dict(GOOD_TASK_ENV, NAVRL_CAMS2="0"), settings=s), [])


class _Cfg:
    class vision:
        enable = True
        fov_curriculum_epochs = 0

    class perception:
        enable = False

    class target_motion:
        dynamics = "legacy"
        speed_final = 0.0
        speed_fixed = -1.0

    class density:
        use_density_curriculum = False
    episode_len_steps = 600
    max_velocity = 2.0              # D-2026-12-01-5 (was 1.5)
    yaw_rate_max = 1.5708
    action_space_dim = 4
    observation_space_dim = 1265
    state_space_dim = 1273
    success_radius = 0.5
    flight_altitude = 1.0


class Install(unittest.TestCase):
    def test_install_order_refusals_and_uninstall(self):
        cls = make_task_cls()
        originals = {n: cls.__dict__[n] for n in VN.WRAPPED + VN.REPLACED}
        info = VN.install_task(cls, settings(), _Cfg)
        self.assertEqual(sorted(info["wrapped"] + info["replaced"]), sorted(VN.WRAPPED + VN.REPLACED))
        for n in VN.WRAPPED + VN.REPLACED:
            self.assertIsNot(cls.__dict__[n], originals[n], n)
        with self.assertRaises(RuntimeError):
            VN.install_task(cls, settings())                     # second install
        VN.uninstall()
        for n in VN.WRAPPED + VN.REPLACED:
            self.assertIs(cls.__dict__[n], originals[n], n)
        self.assertNotIn("_vnext_settings", cls.__dict__)
        other = make_task_cls()
        other._camsafe_settings = {"x": 1}
        with self.assertRaises(RuntimeError):
            VN.install_task(other, settings())                   # another runtime wrapper on the class
        bad_cfg = type("BadCfg", (_Cfg,), {"max_velocity": 2.5, "vision": type("V", (), {"enable": False})})
        self.assertGreaterEqual(len(VN.contract_problems(bad_cfg)), 2)
        with self.assertRaises(RuntimeError):
            VN.install_task(make_task_cls(), settings(), bad_cfg)
        self.assertEqual(VN.contract_problems(_Cfg), [])

    def test_apply_config_sets_schema_dims(self):
        cfg = type("C", (_Cfg,), {})
        rec = VN.apply_config(cfg, settings())
        self.assertEqual(cfg.observation_space_dim, OB.ACTOR_FLAT_DIM)
        self.assertEqual(cfg.state_space_dim, OB.CRITIC_DIM)
        self.assertEqual((cfg.success_radius, cfg.flight_altitude), (0.40, 1.5))
        self.assertEqual(rec["config_before"]["observation_space_dim"], 1265)
        self.assertEqual(OB.ACTOR_FLAT_DIM, 2 * 32 * 32 + 32 * 32 + OB.ACTOR_VEC_DIM)
        self.assertEqual(OB.CRITIC_DIM, OB.ACTOR_VEC_DIM + 3 + 3 + 1 + 32 * 32)


# ==== geometry helpers ===============================================================================================
class Geometry(unittest.TestCase):
    def test_segment_blocked_and_clearance(self):
        lo = torch.tensor([[[4.9, -0.1, 0.0]]])
        hi = torch.tensor([[[5.1, 0.1, 3.0]]])
        o = torch.tensor([[0.0, 0.0, 1.5]])
        pts = torch.tensor([[[10.0, 0.0, 1.5], [10.0, 3.0, 1.5], [4.0, 0.0, 1.5], [5.05, 0.0, 1.5]]])
        self.assertEqual(VN.segment_blocked(o, pts, lo, hi, 0.05).tolist(), [[True, False, False, True]])
        p = torch.tensor([[5.0, 1.1, 1.5], [5.0, 0.0, 1.5]])
        c = VN.clearance(p, lo.expand(2, 1, 3), hi.expand(2, 1, 3), 0.0)
        self.assertAlmostEqual(float(c[0]), 1.0, places=5)
        self.assertEqual(float(c[1]), 0.0)

    def test_cull_is_exact(self):
        torch.manual_seed(3)
        N, K = 2, 40
        ctr = torch.rand(N, K, 3) * 60 - 30
        ctr[..., 2] = 1.5
        lo, hi = ctr - torch.tensor([0.2, 0.2, 1.5]), ctr + torch.tensor([0.2, 0.2, 1.5])
        p = torch.tensor([[0.0, 0.0, 1.5], [3.0, -2.0, 1.4]])
        q = _quat_yaw(torch.tensor([0.3, -2.0]))
        rcfg = R.RenderConfig()
        cam = rcfg.camera()
        rays = R.unit_rays_C(cam)
        origin, Rm = R.camera_pose(p, q, rcfg.mount_B, torch.full((N,), math.radians(-1.7)))
        lo_c, hi_c = VN.cull_boxes(origin, lo, hi, 20.0)
        self.assertLess(lo_c.shape[1], K)                                         # something was culled
        full = R.render_reference(origin, Rm, rays, boxes_lo=lo, boxes_hi=hi, far_plane_m=20.0, dtype=torch.float32)
        cull = R.render_reference(origin, Rm, rays, boxes_lo=lo_c, boxes_hi=hi_c, far_plane_m=20.0, dtype=torch.float32)
        self.assertTrue(torch.equal(full[1], cull[1]))
        self.assertTrue(torch.equal(full[0], cull[0]))
        self.assertGreater(int((full[1] == R.KIND_SCENE).sum()), 20)


class Camera(unittest.TestCase):
    def test_pipeline_camera_is_the_eeprom_render_camera(self):
        task = make_task(2)
        rt = task._vnext_rt
        rc = R.RenderConfig()
        self.assertEqual((rt.pipe.cam.fx, rt.pipe.cam.fy, rt.pipe.cam.cx, rt.pipe.cam.cy),
                         (rc.camera().fx, rc.camera().fy, rc.camera().cx, rc.camera().cy))
        self.assertEqual((rt.pipe.cam.width, rt.pipe.cam.height), (78, 58))
        self.assertAlmostEqual(rt.pipe.cam.mount_pitch_rad, math.radians(-1.7), places=12)
        self.assertEqual(rt.pipe.cam_full.fx, 473.81)
        self.assertTrue(torch.equal(rt.pipe.dirs_C, R.unit_rays_C(rc.camera())))
        p = torch.tensor([[1.0, 2.0, 1.5], [-3.0, 0.5, 1.2]])
        q = G.quat_from_euler(torch.tensor([0.1, -0.2]), torch.tensor([0.15, 0.05]), torch.tensor([0.4, -2.5]))
        o_pipe, R_pipe = G.camera_pose_O(rt.pipe.cam, p, q)
        o_ren, R_ren = R.camera_pose(p, q, rc.mount_B, torch.full((2,), math.radians(rc.mount_pitch_deg)))
        self.assertLess(float((R_pipe - R_ren).abs().max()), 1e-6)
        self.assertLess(float((o_pipe - o_ren).abs().max()), 1e-6)
        _, R_def = G.camera_pose_O(G.PinholeCamera().scaled(8), p, q)             # positive control: the old default
        ang = torch.acos(((R_def[:, :, 2] * R_ren[:, :, 2]).sum(-1)).clamp(-1, 1))
        self.assertGreater(float(ang.min()), math.radians(1.5))


class MapCrop(unittest.TestCase):
    def test_mc_crop_sees_every_voxel_column_and_the_band(self):
        cfg = WI.map_config("M-c")
        lm = LM.LocalMap(1, cfg)
        p = torch.tensor([[0.13, -0.07, 1.5]])
        lm.reset(torch.tensor([0]), p)
        g = torch.Generator().manual_seed(5)
        seen = 0
        for trial in range(40):
            cls = torch.full(lm.log_odds.shape, LM.FREE, dtype=torch.long)
            r, a = 2.9 * float(torch.rand(1, generator=g)), 2 * math.pi * float(torch.rand(1, generator=g))
            xy = p[0, :2] + torch.tensor([r * math.cos(a), r * math.sin(a)])     # inside the crop at any heading
            iz = int(math.floor((1.5 - cfg.z0_m) / cfg.voxel_m))
            ix, iy = int(math.floor(float(xy[0]) / cfg.voxel_m)), int(math.floor(float(xy[1]) / cfg.voxel_m))
            fl = lm._flat(torch.tensor(0), torch.tensor(ix), torch.tensor(iy), torch.tensor(iz))
            cls.view(-1)[fl] = LM.OCCUPIED
            yaw = torch.rand(1, generator=g) * 2 * math.pi - math.pi
            crop = VN.map_crop_isaac(lm, cls, p, yaw)
            self.assertEqual(tuple(crop.shape), (1,) + OB.ACTOR_MAP_SHAPE)
            seen += int(crop[0, 0].sum() > 0)
        self.assertEqual(seen, 40)
        # band: z_est 1.5 (centre of layer 7 = [1.4, 1.6]); layers 6..8 intersect 1.5 +- 0.15, layer 9 does not
        for iz, expect in ((8, True), (6, True), (9, False), (5, False)):
            cls = torch.full(lm.log_odds.shape, LM.FREE, dtype=torch.long)
            fl = lm._flat(torch.tensor(0), torch.tensor(5), torch.tensor(0), torch.tensor(iz))
            cls.view(-1)[fl] = LM.OCCUPIED
            crop = VN.map_crop_isaac(lm, cls, p, torch.zeros(1))
            self.assertEqual(bool(crop[0, 0].sum() > 0), expect, iz)
        empty = VN.map_crop_isaac(lm, torch.full(lm.log_odds.shape, LM.UNKNOWN, dtype=torch.long), p, torch.zeros(1))
        self.assertEqual(float(empty[0, 0].sum()), 0.0)
        self.assertEqual(float(empty[0, 1].mean()), 1.0)


# ==== observation, command, reward ====================================================================================
class Observation(unittest.TestCase):
    def test_dims_equal_schema_and_finite(self):
        task = make_task(3)
        obs, st = task.task_obs["observations"], task.task_obs["states"]
        self.assertEqual(tuple(obs.shape), (3, OB.ACTOR_FLAT_DIM))
        self.assertEqual(tuple(st.shape), (3, OB.CRITIC_DIM))
        self.assertTrue(bool(torch.isfinite(obs).all()) and bool(torch.isfinite(st).all()))
        parts = OB.unpack_actor(obs)
        self.assertTrue(bool(((parts["actor_map"] == 0) | (parts["actor_map"] == 1)).all()))
        a, b = 0, 0
        for name, n in OB.ACTOR_VEC_FIELDS:
            if name == "mode_onehot":
                a, b = a, a + n
                break
            a += n
        self.assertTrue(torch.equal(parts["actor_vec"][:, a:b].sum(-1), torch.ones(3)))
        self.assertTrue(torch.equal(st[:, :OB.ACTOR_VEC_DIM], parts["actor_vec"]))
        for _ in range(3):
            physics_step(task, torch.zeros(3, 4))
        self.assertTrue(bool(torch.isfinite(task.task_obs["observations"]).all()))
        self.assertEqual(task.orig_reward_calls, 3)

    def test_arena_frame_shift(self):
        task = make_task(3)
        rt = task._vnext_rt
        self.assertTrue(torch.allclose(rt.centre[:, 0], torch.tensor([20.0, 70.0, 120.0])))
        self.assertTrue(torch.allclose(rt.out.p_est[:, :2], torch.zeros(3, 2), atol=1e-6))   # start at the centre


class Command(unittest.TestCase):
    def test_f_off_passes_through_and_delay(self):
        s = settings(VNEXT_FILTER_LEVEL="OFF", VNEXT_STOP_HOLD_LATCH=0, VNEXT_SCAN=0, VNEXT_DELAY_MIN=2,
                     VNEXT_DELAY_MAX=2)
        task = make_task(3, s=s)
        g = torch.Generator().manual_seed(1)
        acts = []
        for k in range(5):
            a = (torch.rand(3, 4, generator=g) * 2 - 1) * 0.6
            acts.append(a)
            physics_step(task, a)
        ctrl = task.controller_inputs
        self.assertEqual(len(ctrl), 5)
        self.assertEqual(float(ctrl[0].abs().max()), 0.0)                       # delay 2: zeros first
        self.assertEqual(float(ctrl[1].abs().max()), 0.0)
        for k in range(2, 5):
            exp = acts[k - 2].clone()
            exp[:, 2] = 0.0                                                      # vz is unused
            self.assertLess(float((ctrl[k] - exp).abs().max()), 1e-6, k)
        self.assertTrue(bool((task._vnext_rt.finfo["reason"] == SF.REASON_NONE).all()))

    def test_norm_cap(self):
        v_des, yr, vH = VN.actions_to_request(torch.tensor([[1.0, 1.0, 0.0, 0.5]]), torch.tensor([0.7]), 1.5, 1.5708)
        self.assertAlmostEqual(float(vH.norm()), 1.5, places=5)
        self.assertAlmostEqual(float(v_des[0, :2].norm()), 1.5, places=5)
        self.assertAlmostEqual(float(yr), 0.7854, places=4)

    def test_r6_intervenes_before_the_delay_and_scan_overrides(self):
        # positive control for F-OFF: R6 (scan off), a wall of bars whose face is 0.85 m ahead (mapped during 4 hover
        # steps), the vehicle already flying at 1.5 m/s toward it, a full-speed forward request. (From rest R6 lets a
        # single 0.1 s command through: its rollout then brakes before the SOFT envelope.)
        bars = [(21.0, 20.0 + 0.3 * j, 0.15, 0.15) for j in range(-4, 5)]
        s = settings(VNEXT_SCAN=0, VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1)
        task = make_task(2, s=s, bars=bars)
        for _ in range(4):
            physics_step(task, torch.zeros(2, 4))
        task.obs_dict["robot_linvel"] = torch.tensor([[1.5, 0.0, 0.0]]).expand(2, 3).clone()
        task.process_obs_for_task()
        rt = task._vnext_rt
        # 2026-12-01 (option A): F's latency segment rolls out the commands already sent, so the 1.5 m/s flight must be
        # what was commanded: seed the sent history with full-speed forward commands (heading frame, yaw 0)
        rt.pipe.sent_H.zero_()
        rt.pipe.sent_H[:, :, 0] = 1.5
        fwd = torch.tensor([[1.0, 0.0, 0.0, 0.0]]).expand(2, 4).clone()
        task.transform_action_to_command(fwd)
        decided = rt.u_filt.clone()
        self.assertTrue(bool((rt.finfo["reason"] != SF.REASON_NONE).all()), rt.finfo["reason"])
        self.assertLess(float(decided[:, 0].max()), 1.0)
        out = task.transform_action_to_command(torch.zeros(2, 4))                # applied one step later
        self.assertLess(float((out[:, 0] * 1.5 - rt.hist[:, 1, 0] * 1.5).abs().max()), 1e-6)
        self.assertLess(float((out[:, 0] * 1.5 - decided[:, 0]).abs().max()), 1e-5)   # yaw 0: H == O
        # D's start-up scan overrides any request (zero horizontal velocity, scan yaw rate)
        task2 = make_task(1, s=settings(VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1))
        self.assertEqual(int(task2._vnext_rt.pipe.modes.mode[0]), PA.SCAN)
        task2.transform_action_to_command(torch.tensor([[1.0, 0.0, 0.0, 0.0]]))
        self.assertTrue(bool(task2._vnext_rt.finfo["scan"][0]))
        self.assertEqual(float(task2._vnext_rt.u_filt[0, :2].abs().max()), 0.0)
        self.assertGreater(float(task2._vnext_rt.u_filt[0, 3]), 1.0)


class TGT2(unittest.TestCase):
    """T-GT2: GT mutated after the emulator leaves the actor bytes unchanged; DetectorOutput changes them."""

    def _run(self, hook_kind, steps=12):
        s = settings(VNEXT_START_OBSERVE_FRAC=1.0, VNEXT_SCAN=0)
        cls = make_task_cls()
        VN.install_task(cls, s)
        task = cls(3, bars=[(26.0, 20.0, 0.15, 0.15), (23.0, 24.0, 0.12, 0.12), (19.0, 15.0, 0.1, 0.1)])
        saved = {}

        def hook(tk, sim):
            if hook_kind == "gt":
                saved["tgt"] = tk.target_position.clone()
                saved["bars"] = tk.obs_dict["obstacle_position"].clone()
                saved["half"] = tk.obs_dict["asset_collision_half_extents"].clone()
                tk.target_position.add_(torch.tensor([3.0, -2.0, 0.5]))            # GT target position (in place)
                tk.obs_dict["obstacle_position"].add_(1.7)                          # GT bar tensors (in place)
                tk.obs_dict["asset_collision_half_extents"].mul_(2.0)
                tk._vnext_rt.target_q[:] = torch.tensor([0.0, 0.0, 0.7071068, 0.7071068])   # GT target orientation
                sim.render.kind[:] = R.KIND_TARGET                                  # renderer-private hit bit
                sim.tgt = sim.tgt + 5.0
                sim.lo, sim.hi = sim.lo + 2.0, sim.hi + 2.0
            elif hook_kind == "det":
                on = sim.det.detected
                sim.det.u = sim.det.u + torch.where(on, torch.full_like(sim.det.u, 9.0), torch.zeros_like(sim.det.u))
                sim.det.detected = sim.det.detected.clone()
                sim.det.detected[0] = ~sim.det.detected[0]
                sim.det.conf = torch.where(sim.det.detected, torch.full_like(sim.det.conf, 0.9), torch.zeros_like(
                    sim.det.conf))
                sim.det.w = torch.where(sim.det.detected, sim.det.w.clamp(min=20.0), torch.zeros_like(sim.det.w))

        def restore(tk):
            if hook_kind == "gt" and saved:
                tk.target_position.copy_(saved["tgt"])
                tk.obs_dict["obstacle_position"].copy_(saved["bars"])
                tk.obs_dict["asset_collision_half_extents"].copy_(saved["half"])
                saved.clear()

        task.reset_idx(torch.arange(3))
        rt = VN._rt(task)
        q_saved = rt.target_q.clone()
        if hook_kind is not None:
            rt.post_emulator_hook = hook
        actors, states, dets = [], [], []
        task.process_obs_for_task()
        restore(task)
        rt.target_q.copy_(q_saved)
        g = torch.Generator().manual_seed(11)
        for k in range(steps):
            actors.append(rt.actor.clone())
            states.append(rt.states.clone())
            dets.append(rt.sim.det.detected.clone())
            a = (torch.rand(3, 4, generator=g) * 2 - 1) * 0.3
            cmd = task.transform_action_to_command(a)
            od = task.obs_dict
            yaw = G.yaw_of(od["robot_orientation"])
            od["robot_orientation"] = _quat_yaw(yaw + cmd[:, 3] * 1.5708 * 0.1)
            od["robot_angvel"][:, 2] = cmd[:, 3] * 1.5708
            task.process_obs_for_task()
            restore(task)
            rt.target_q.copy_(q_saved)
        return actors, states, dets

    def test_gt_after_emulator_does_not_reach_the_actor(self):
        base_a, base_s, base_d = self._run(None)
        gt_a, gt_s, _ = self._run("gt")
        det_a, _, _ = self._run("det")
        self.assertGreater(int(sum(int(d.sum()) for d in base_d)), 5)                 # detections happen (in view)
        for k, (x, y) in enumerate(zip(base_a, gt_a)):
            self.assertEqual(x.numpy().tobytes(), y.numpy().tobytes(), "actor bytes differ at step %d" % k)
        self.assertGreater(sum(int(not torch.equal(x, y)) for x, y in zip(base_s, gt_s)), 0)   # GT reached the critic
        self.assertGreater(sum(int(not torch.equal(x, y)) for x, y in zip(base_a, det_a)), 0)  # positive control


class RewardWiring(unittest.TestCase):
    def _task(self, n=1, **s_over):
        # target positions are set by hand here: the pre-2026-12-02 hovering target (test-only switch)
        s = settings(VNEXT_SCAN=0, VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1, VNEXT_TEST=1, VNEXT_TEST_STATIC_TARGET=1,
                     **s_over)
        return make_task(n, s=s, bars=[(26.0, 20.0, 0.15, 0.15)])

    def _judge(self, task, pos=None, crashes=0.0, steps=None):
        od = task.obs_dict
        if pos is not None:
            od["robot_position"] = pos.clone()
        od["crashes"][:] = crashes
        if steps is not None:
            task.sim_env.sim_steps[:] = steps
        task.transform_action_to_command(torch.zeros(task.num_envs, 4))
        task.compute_state_reward_and_terminations()
        return task._vnext_outcome.clone(), task._vnext_terms["terminal"].clone()

    def test_priority_and_terminal_rewards(self):
        task = self._task(1)
        bar = task.obs_dict["obstacle_position"][0, 0].clone()
        # crash geometry + target contact on the same step -> CRASH
        task.target_position[0] = bar + torch.tensor([0.25, 0.0, 0.0])
        oc, term = self._judge(task, pos=bar[None].clone())
        self.assertEqual((int(oc[0]), float(term[0])), (OR.CRASH, -20.0))
        self.assertEqual((float(task.terminations[0]), bool(task.crashed_now[0])), (1.0, True))
        self.assertNotEqual(float(task.rewards[0]), 123.0)                         # the original reward is replaced
        # PhysX crash flag with clear geometry -> CRASH (read before the original overwrites the tensor)
        task = self._task(1)
        oc, _ = self._judge(task, crashes=1.0)
        self.assertEqual(int(oc[0]), OR.CRASH)
        # contact only (D-2026-12-04-2): reported, not an outcome; no termination, no crash flag, no terminal reward
        # (0.35 m: in the (0.30, 0.40] contact band, outside the D-2026-12-04-3 target collision)
        task = self._task(1)
        p = task.obs_dict["robot_position"].clone()
        task.target_position[0] = p[0] + torch.tensor([0.35, 0.0, 0.0])
        oc, term = self._judge(task)
        self.assertEqual((int(oc[0]), float(term[0])), (OR.NONE, 0.0))
        self.assertEqual((float(task.terminations[0]), bool(task.crashed_now[0])), (0.0, False))
        self.assertEqual((int(task._vnext_contact_steps[0]), int(task._vnext_contact_onsets[0])), (1, 1))
        self.assertIn(int(task._vnext_contact_first_by[0]), (OR.CONTACT_BY_OWN, OR.CONTACT_BY_TARGET))
        self.assertEqual(int(task._vnext_target_collision_by[0]), OR.CONTACT_BY_NONE)
        # D-2026-12-04-3: <= 0.30 m is TARGET_COLLISION: terminal, crashed, -15, attributed; CRASH still first
        task = self._task(1)
        p = task.obs_dict["robot_position"].clone()
        task.target_position[0] = p[0] + torch.tensor([0.25, 0.0, 0.0])
        oc, term = self._judge(task)
        self.assertEqual((int(oc[0]), float(term[0])), (OR.TARGET_COLLISION, -15.0))
        self.assertEqual((float(task.terminations[0]), bool(task.crashed_now[0])), (1.0, True))
        self.assertIn(int(task._vnext_target_collision_by[0]), (OR.CONTACT_BY_OWN, OR.CONTACT_BY_TARGET))
        task = self._task(1)
        p = task.obs_dict["robot_position"].clone()
        task.target_position[0] = p[0] + torch.tensor([0.25, 0.0, 0.0])
        oc, _ = self._judge(task, crashes=1.0)
        self.assertEqual(int(oc[0]), OR.CRASH)
        # the pre-decision rule as a replay positive control: CONTACT, -15, crashed
        task = self._task(1)
        rt = task._vnext_rt
        rt.outc = OR.OutcomeTracker(1, replace(rt.outc.cfg, contact_terminal=True), device=rt.dev)
        p = task.obs_dict["robot_position"].clone()
        task.target_position[0] = p[0] + torch.tensor([0.30, 0.0, 0.0])
        oc, term = self._judge(task)
        self.assertEqual((int(oc[0]), float(term[0])), (OR.CONTACT, -15.0))
        self.assertEqual((float(task.terminations[0]), bool(task.crashed_now[0])), (1.0, True))
        # contact + out of bounds (outside the arena) -> OUT_OF_BOUNDS (CONTACT before D-2026-12-04-2); out of bounds
        # alone (arena, altitude) -> OOB
        task = self._task(1)
        p = task.obs_dict["robot_position"].clone()
        p[0, 1] = -0.5
        task.target_position[0] = p[0] + torch.tensor([0.35, 0.0, 0.0])
        oc, _ = self._judge(task, pos=p)
        self.assertEqual(int(oc[0]), OR.OUT_OF_BOUNDS)
        for dz, dy in ((0.0, -20.5), (1.45, 0.0)):
            task = self._task(1)
            p = task.obs_dict["robot_position"].clone()
            p[0, 1] += dy
            p[0, 2] += dz
            oc, term = self._judge(task, pos=p)
            self.assertEqual((int(oc[0]), float(term[0])), (OR.OUT_OF_BOUNDS, -5.0), (dz, dy))
        # floor: z 0.1 is within the crash radius of the floor plane -> CRASH (spec 21.1 lists the floor)
        task = self._task(1)
        p = task.obs_dict["robot_position"].clone()
        p[0, 2] = 0.1
        oc, _ = self._judge(task, pos=p)
        self.assertEqual(int(oc[0]), OR.CRASH)
        # nothing happens -> NONE, no termination
        task = self._task(1)
        oc, term = self._judge(task)
        self.assertEqual((int(oc[0]), float(term[0]), float(task.terminations[0])), (OR.NONE, 0.0, 0.0))

    def test_timeout_stays_a_truncation(self):
        task = self._task(1)
        oc, term = self._judge(task, steps=600)
        self.assertEqual(int(oc[0]), OR.TIMEOUT)
        self.assertEqual((float(term[0]), float(task.terminations[0])), (0.0, 0.0))
        self.assertFalse(bool(task.captured_now[0]) or bool(task.crashed_now[0]))

    def _hold(self, dist, n_steps=80):
        s = settings(VNEXT_SCAN=0, VNEXT_TEST="1", VNEXT_TEST_FORCE_FINAL="1", VNEXT_TARGET_YAW_RAND="0",
                     VNEXT_TEST_STATIC_TARGET="1")          # target placed by hand: hovering (moving: MovingTargetWrapper)
        task = make_task(1, s=s, bars=[(35.0, 35.0, 0.15, 0.15)])
        p = task.obs_dict["robot_position"].clone()
        task.target_position[0] = p[0] + torch.tensor([dist, 0.0, 0.0])
        task._vnext_rt.tdist_prev[:] = dist
        task.process_obs_for_task()
        for k in range(n_steps):
            task.transform_action_to_command(torch.zeros(1, 4))
            task.sim_env.sim_steps += 1
            task.compute_state_reward_and_terminations()
            oc = int(task._vnext_outcome[0])
            if oc != OR.NONE:
                return oc, float(task._vnext_terms["terminal"][0]), k + 1, task
            task.process_obs_for_task()
        return OR.NONE, 0.0, n_steps, task

    def test_success_and_safe_miss_after_visible_hold(self):
        oc, term, k, task = self._hold(0.50)   # valid entry despite the emulator's per-episode range bias
        self.assertEqual((oc, term), (OR.SUCCESS, 10.0))
        self.assertGreaterEqual(k, 10)
        self.assertTrue(bool(task.captured_now[0]))
        self.assertTrue(bool(task._vnext_rt.pipe.modes.latched[0]))
        oc, term, k, _ = self._hold(0.78)
        self.assertEqual((oc, term), (OR.SAFE_MISS, 4.0))
        self.assertGreaterEqual(k, 10)
        oc, _, _, _ = self._hold(0.65, n_steps=40)  # in maintenance band, but no true <=0.60 entry
        self.assertEqual(oc, OR.NONE)
        oc, _, _, _ = self._hold(1.2, n_steps=40)                               # negative control: outside the band
        self.assertEqual(oc, OR.NONE)

    def test_scripted_moving_frame_follow_uses_relative_speed(self):
        """Fake-task judgement wiring, not a route/dynamics qualification: both bodies translate at 1.2 m/s."""
        s = settings(VNEXT_SCAN=0, VNEXT_TEST=1, VNEXT_TEST_FORCE_FINAL=1, VNEXT_TEST_STATIC_TARGET=1,
                     VNEXT_TARGET_YAW_RAND=0)
        task = make_task(1, s=s, bars=[(35.0, 35.0, 0.15, 0.15)])
        rt = task._vnext_rt
        task.target_position[:] = task.obs_dict["robot_position"] + torch.tensor([[0.50, 0.0, 0.0]])
        rt.tdist_prev[:] = 0.50
        rt.range_scale[:] = 1.0
        velocity = torch.tensor([[1.2, 0.0, 0.0]])
        task.obs_dict["robot_linvel"][:] = velocity
        rt.tgt_v[:] = velocity
        task.process_obs_for_task()
        got = OR.NONE
        for k in range(60):
            task.transform_action_to_command(torch.zeros(1, 4))
            task.obs_dict["robot_position"] += velocity * rt.dt
            task.target_position += velocity * rt.dt
            rt.tgt_v[:] = velocity
            task.sim_env.sim_steps += 1
            task.compute_state_reward_and_terminations()
            got = int(task._vnext_outcome[0])
            if got != OR.NONE:
                break
            task.process_obs_for_task()
        self.assertEqual(got, OR.SUCCESS)
        self.assertGreaterEqual(k + 1, 10)
        self.assertTrue(bool(rt.pipe.modes.latched[0]))
        self.assertGreater(float(task.obs_dict["robot_linvel"].norm()), OR.OutcomeConfig().stop_speed_mps)


class Placement(unittest.TestCase):
    def test_hidden_and_observe_band(self):
        bars = [(20.0 + 3 * i, 20.0 + 3 * j, 0.3, 0.3) for i in range(-4, 5) for j in range(-4, 5) if (i, j) != (0, 0)]
        task = make_task(4, s=settings(VNEXT_SCAN=0), bars=bars)
        rt = task._vnext_rt
        lo, hi = rt.boxes(task)
        origin, yaw0 = rt._start_camera(task, torch.arange(4), task.obs_dict["robot_position"])
        tgt = task.target_position
        d = (tgt - task.obs_dict["robot_position"]).norm(dim=-1)
        self.assertTrue(bool(((d >= 5.0) & (d <= 15.0 + 1e-4)).all()))
        self.assertTrue(bool(VN.segment_blocked(origin, tgt[:, None, :], lo, hi, 0.2).all()))   # all hidden
        self.assertEqual(int(rt.stats["place"][0]), 4)
        # OBSERVE-band starts sit 2-3.5 m from the vehicle. In the 3 m lattice above, the moving target's inflated
        # route boxes (bar half 0.3 + support + tracking margin 0.75) leave 2-cell corridors, so a start there can
        # have no legal first leg and reset raises the explicit route failure (no stationary fallback). A 4.5 m
        # lattice keeps obstacles around every in-view start while leaving route corridors wide enough.
        bars2 = [(20.0 + 4.5 * i, 20.0 + 4.5 * j, 0.3, 0.3) for i in range(-3, 4) for j in range(-3, 4) if (i, j) != (0, 0)]
        task2 = make_task(4, s=settings(VNEXT_SCAN=0, VNEXT_START_OBSERVE_FRAC=1.0), bars=bars2)
        rt2 = task2._vnext_rt
        tgt2, p2 = task2.target_position, task2.obs_dict["robot_position"]
        d2 = (tgt2 - p2).norm(dim=-1)
        self.assertTrue(bool(((d2 >= 2.0) & (d2 <= 3.5 + 1e-4)).all()), d2)
        o2, y2 = rt2._start_camera(task2, torch.arange(4), p2)
        lo2, hi2 = rt2.boxes(task2)
        self.assertFalse(bool(VN.segment_blocked(o2, tgt2[:, None, :], lo2, hi2, 0.2).any()))
        brg = torch.atan2(tgt2[:, 1] - p2[:, 1], tgt2[:, 0] - p2[:, 0]) - y2
        self.assertTrue(bool((torch.atan2(torch.sin(brg), torch.cos(brg)).abs() < rt2.cam.hfov_rad / 2).all()))
        self.assertEqual(int(rt2.stats["place"][3]), 4)
        self.assertGreater(int(rt2.sim.det.detected.sum()) + int(rt2.sim.sensed.sum()), 0)


class WarpPathAndTestSwitches(unittest.TestCase):
    def test_warp_path_matches_the_torch_reference(self):
        """VNEXT_WARP=1 (Warp CPU kernels: render on analytic boxes, map integration) against VNEXT_WARP=0 on the same
        fake scene: render kinds agree on >= 99.5 % of pixels and the actor map crops on >= 99 % of cells."""
        bars = [(20.0 + 2.5 * i, 20.0 + 2.5 * j, 0.15, 0.15) for i in range(-3, 4) for j in range(-3, 4) if (i, j) != (0, 0)]
        tasks = [make_task(2, s=settings(VNEXT_WARP=w, VNEXT_SCAN=0), bars=bars) for w in (0, 1)]
        self.assertTrue(tasks[1]._vnext_rt.use_warp and isinstance(tasks[1]._vnext_rt.pipe.lmap, WI.WarpLocalMap))
        g = torch.Generator().manual_seed(4)
        for _ in range(4):
            a = (torch.rand(2, 4, generator=g) * 2 - 1) * 0.5
            for t in tasks:
                physics_step(t, a.clone())
        k0, k1 = tasks[0]._vnext_rt.sim.render.kind, tasks[1]._vnext_rt.sim.render.kind
        self.assertGreaterEqual(float((k0 == k1).float().mean()), 0.995)
        self.assertGreater(int((k0 == R.KIND_SCENE).sum()), 20)
        m0 = OB.unpack_actor(tasks[0].task_obs["observations"])["actor_map"]
        m1 = OB.unpack_actor(tasks[1].task_obs["observations"])["actor_map"]
        self.assertGreaterEqual(float((m0 == m1).float().mean()), 0.99)

    def test_sensed_start_pose_survives_in_place_simulator_update(self):
        task=make_task(1,s=settings(VNEXT_SCAN=0))
        rt=task._vnext_rt
        old=rt.sim.p.clone()
        task.obs_dict["robot_position"].add_(.5)
        self.assertTrue(torch.equal(rt.sim.p,old))
        self.assertFalse(torch.equal(rt.sim.p,task.obs_dict["robot_position"]))

    def test_digest_and_move_far_bars(self):
        bars = [(25.0, 20.0, 0.15, 0.15), (39.2, 38.0, 0.15, 0.15), (2.0, 2.0, 0.15, 0.15)]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "digest.jsonl")
            s = settings(VNEXT_SCAN=0, VNEXT_OBS_DIGEST=path, VNEXT_TEST=1, VNEXT_TEST_TGT3="move")
            task = make_task(2, s=s, bars=bars)
            physics_step(task, torch.zeros(2, 4))
            import json
            with open(path) as fh:
                recs = [json.loads(line) for line in fh]
            self.assertEqual(len(recs), 2)
            self.assertEqual(len(recs[-1]["env"]), 2)
            self.assertEqual(len(recs[-1]["h"]), 64)
            self.assertEqual(task._vnext_rt.far_bars[:, :3].tolist(), [[False, True, True], [False, True, True]])
            self.assertEqual(recs[-1]["farbar"], [0, 0])                                # none within 20 m yet
            task._vnext_rt.report()
            with open(path + ".stats.json") as fh:
                st = json.load(fh)
            self.assertEqual(st["actor"]["samples"], 4)
            self.assertIn("mode_onehot[5]", st["actor"]["constant_vector_fields"])     # HOLD: RECOVER off
            self.assertEqual(len(st["actor"]["vector_names"]), OB.ACTOR_VEC_DIM)
            pos = task.obs_dict["obstacle_position"]
            # bars 1 (25.5 m away) and 2 (25.5 m away) are beyond 21 m: shifted +1 m in x unless that leaves the arena
            self.assertAlmostEqual(float(pos[0, 0, 0]), 25.0, places=5)                 # 5 m away: unchanged
            self.assertAlmostEqual(float(pos[0, 2, 0]), 3.0, places=5)                  # shifted
            self.assertAlmostEqual(float(pos[0, 1, 0]), 39.2, places=5)                 # would leave the arena
            self.assertTrue(bool((pos[1, :, 0] - pos[0, :, 0] - 50.0).abs().max() < 1e-4))


# ==== network and YAML ===============================================================================================
class Network(unittest.TestCase):
    def test_actor_and_critic_forward_shapes(self):
        net_mod = _load("vnext_network_under_test", ROOT / "aerial_gym/rl_training/rl_games/vnext_network.py")
        am = _load("vnext_action_models_under_test", ROOT / "aerial_gym/rl_training/rl_games/navrl_action_models.py")
        import yaml
        cfg = yaml.safe_load(YAML_PATH.read_text())
        builder = net_mod.VNextCBuilder()
        builder.load(cfg["params"]["network"])
        net = builder.build("vnext_c", input_shape=(OB.ACTOR_FLAT_DIM,), actions_num=4, num_seqs=8, value_size=1)
        n_par = net_mod.parameter_count(net)
        self.assertTrue(300_000 <= n_par <= 600_000, n_par)
        x = torch.rand(8, OB.ACTOR_FLAT_DIM)
        mu, sigma, value, states = net({"obs": x})
        self.assertEqual((tuple(mu.shape), tuple(value.shape), states), ((8, 4), (8, 1), None))
        with self.assertRaises(ValueError):
            builder.build("vnext_c", input_shape=(OB.ACTOR_FLAT_DIM + 1,), actions_num=4)
        model = am.NavRLSquashedGaussianModel(builder).build(
            {"input_shape": (OB.ACTOR_FLAT_DIM,), "actions_num": 4, "value_size": 1, "normalize_value": True,
             "normalize_input": True, "num_seqs": 8})
        model.eval()
        with torch.no_grad():
            res = model({"obs": x, "is_train": False})
        self.assertEqual(tuple(res["actions"].shape), (8, 4))
        self.assertTrue(bool((res["actions"].abs() < 1.0).all()))
        from rl_games.algos_torch import model_builder
        cv = dict(cfg["params"]["config"]["central_value_config"])
        cv["model"] = {"name": "central_value"}
        critic = model_builder.ModelBuilder().load(cv).build(
            {"value_size": 1, "input_shape": (OB.CRITIC_DIM,), "actions_num": 4, "num_agents": 1, "num_seqs": 8,
             "normalize_input": True, "normalize_value": True})
        out = critic({"obs": torch.rand(8, OB.CRITIC_DIM), "is_train": True})
        self.assertEqual(tuple(out["values"].shape), (8, 1))

    def test_yaml_contract(self):
        import yaml
        cfg = yaml.safe_load(YAML_PATH.read_text())
        c = cfg["params"]["config"]
        cv = c["central_value_config"]
        self.assertEqual(cfg["params"]["network"]["name"], "vnext_c")
        self.assertEqual(cfg["params"]["model"]["name"], "navrl_squashed_gaussian")
        self.assertEqual((float(c["learning_rate"]), str(c["lr_schedule"])), (3e-5, "None"))
        self.assertLessEqual(float(cv["learning_rate"]), float(c["learning_rate"]))
        self.assertEqual(str(cv["lr_schedule"]), "None")
        self.assertEqual((c["horizon_length"], c["minibatch_size"], c["mini_epochs"], c["num_actors"]),
                         (32, 2048, 4, 128))
        self.assertEqual((c["gamma"], c["tau"], c["save_frequency"], c["max_epochs"]), (0.99, 0.95, 250, 3000))
        batch = c["horizon_length"] * c["num_actors"]
        self.assertEqual((batch % 2048, batch % 1024, cv["minibatch_size"]), (0, 0, 2048))
        self.assertEqual(E.yaml_learning_rate(), 3e-5)
        self.assertIs(c["torch_compile"], False)


# ==== entry =========================================================================================================
def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True).stdout


class Entry(unittest.TestCase):
    def test_prereg_and_worktree(self):
        with tempfile.TemporaryDirectory() as d:
            repo = pathlib.Path(d)
            _git(repo, "init", "-q")
            _git(repo, "config", "user.email", "t@example.invalid")
            _git(repo, "config", "user.name", "t")
            (repo / "prereg.md").write_text("plan v1\n")
            _git(repo, "add", "prereg.md")
            _git(repo, "commit", "-q", "-m", "prereg")
            ok = E.prereg_problems(str(repo / "prereg.md"), repo=repo)
            self.assertEqual(ok, [])
            self.assertEqual(E.worktree_problems(repo=repo), [])
            (repo / "prereg.md").write_text("plan v2\n")                          # modified after commit
            self.assertTrue(E.prereg_problems(str(repo / "prereg.md"), repo=repo))
            self.assertTrue(E.worktree_problems(repo=repo))
            _git(repo, "checkout", "-q", "--", "prereg.md")
            (repo / "new.md").write_text("x\n")                                   # untracked
            self.assertTrue(E.prereg_problems(str(repo / "new.md"), repo=repo))
            self.assertTrue(E.worktree_problems(repo=repo))
            _git(repo, "add", "new.md")                                           # staged, not committed
            self.assertTrue(E.prereg_problems(str(repo / "new.md"), repo=repo))
            self.assertTrue(E.prereg_problems(None, repo=repo))
            self.assertTrue(E.prereg_problems(str(repo / "missing.md"), repo=repo))
            with tempfile.NamedTemporaryFile(suffix=".md") as outside:
                self.assertTrue(E.prereg_problems(outside.name, repo=repo))
            self.assertEqual(E.prereg_problems(str(repo / "prereg.md"), repo=repo), [])

    def test_pythonpath_runner_args_ppo_kind_cuda(self):
        inside = str(ROOT / "aerial_gym" / "__init__.py")
        self.assertEqual(E.pythonpath_problems({"PYTHONPATH": str(ROOT)}, origin=inside), [])
        self.assertTrue(E.pythonpath_problems({"PYTHONPATH": "/elsewhere"}, origin=inside))
        self.assertTrue(E.pythonpath_problems({"PYTHONPATH": str(ROOT)}, origin="/other/aerial_gym/__init__.py"))
        good = ["--file", str(E.YAML), "--task", "navrl_task", "--num_envs", "128", "--train", "--max_epochs", "20"]
        self.assertEqual(E.runner_args_problems(good), [])
        for i, bad in ((1, "ppo_navrl_vision.yaml"), (3, "navigation_task"), (5, "256")):
            args = list(good)
            args[i] = bad
            self.assertTrue(E.runner_args_problems(args), bad)
        s = VN.settings_from_env({})
        self.assertEqual(E.ppo_env_problems(GOOD_PPO_ENV, s), [])
        for k, v in (("NAVRL_ACTION_STD", "0.40,0.40,0.05,0.15"), ("NAVRL_LEARNING_RATE", "1e-4"),
                     ("NAVRL_PPO_KL_STOP", "0.08"), ("NAVRL_PPO_EPOCH_ROLLBACK", "0"),
                     ("NAVRL_ACTION_POLICY", "legacy")):
            self.assertTrue(E.ppo_env_problems(dict(GOOD_PPO_ENV, **{k: v}), s), k)
        st = VN.settings_from_env({"VNEXT_TEST": "1", "VNEXT_TEST_TGT3": "gt"})
        sp = VN.settings_from_env({"VNEXT_PROFILE": "1"})
        self.assertEqual(E.kind_problems("c1", s, ["--train"]), [])
        self.assertTrue(E.kind_problems("c1", st, ["--train"]))                  # test flag refused in training
        self.assertTrue(E.kind_problems("c1", sp, ["--train"]))                  # evaluation-only refused
        self.assertTrue(E.kind_problems("c1", s, []))                            # c1 must train
        self.assertEqual(E.kind_problems("b0", st, ["--train", "--max_epochs", "20"]), [])
        self.assertTrue(E.kind_problems("b0", s, ["--train", "--max_epochs", "3000"]))
        self.assertTrue(E.kind_problems("b0", s, ["--train"]))
        self.assertTrue(E.kind_problems(None, s, ["--train"]))
        self.assertEqual(E.cuda_problems(1, ["RTX 3070"]), [])
        self.assertTrue(E.cuda_problems(0, []))
        self.assertTrue(E.cuda_problems(2, ["a", "b"]))
        self.assertEqual(E.parse_argv(["--kind", "b0", "--prereg=x.md", "runner.py", "--a"]),
                         ("b0", "x.md", "runner.py", ["--a"]))

    def test_settings_end_to_end_with_injected_git(self):
        # 2026-12-01: the kind is bound to its preregistration (prereg_kind_problems), so the positive control runs
        # kind b0 with the committed B0 preregistration; a c1 run with that file (or any non-C1 plan) is refused
        prereg = str(ROOT / "docs" / "plans" / "prereg_vnext_b0_v1_2026-12-01.md")
        env = dict(GOOD_TASK_ENV, **GOOD_PPO_ENV, PYTHONPATH=str(ROOT))
        with tempfile.TemporaryDirectory() as d:
            env["VNEXT_RECEIPT"] = os.path.join(d, "receipt.json")
            argv = ["--kind", "b0", "--prereg", prereg, str(E.RUNNER), "--file", str(E.YAML), "--task", "navrl_task",
                    "--num_envs", "128", "--train", "--max_epochs", "20"]
            clean = lambda *a: ""                                                  # noqa: E731
            cfg = E.settings(environ=env, argv=argv, git_fn=clean, origin=str(ROOT / "aerial_gym" / "__init__.py"))
            self.assertEqual((cfg["kind"], cfg["train"]), ("b0", True))
            for kind, plan in (("c1", prereg), ("c1", str(ROOT / "docs" / "plans" / "prereg_tload_v1.md"))):
                bad = ["--kind", kind, "--prereg", plan] + argv[4:]
                with self.assertRaises(SystemExit):
                    E.settings(environ=env, argv=bad, git_fn=clean, origin=str(ROOT / "aerial_gym" / "__init__.py"))
            dirty = lambda *a: " M aerial_gym/x.py" if a[0] == "status" else ""   # noqa: E731
            with self.assertRaises(SystemExit):
                E.settings(environ=env, argv=argv, git_fn=dirty, origin=str(ROOT / "aerial_gym" / "__init__.py"))
            with self.assertRaises(SystemExit):                                   # b0 is a smoke: <= 50 epochs
                E.settings(environ=env, argv=argv[:-1] + ["3000"], git_fn=clean,
                           origin=str(ROOT / "aerial_gym" / "__init__.py"))
            # test switches are allowed in b0 (T-GT3) and refused in c1 (kind_problems, test above)
            self.assertEqual(E.settings(environ=dict(env, VNEXT_TEST="1", VNEXT_TEST_TGT3="gt"), argv=argv,
                                        git_fn=clean, origin=str(ROOT / "aerial_gym" / "__init__.py"))["kind"], "b0")
            pathlib.Path(env["VNEXT_RECEIPT"]).write_text("{}")
            with self.assertRaises(SystemExit):                                   # existing receipt
                E.settings(environ=env, argv=argv, git_fn=clean, origin=str(ROOT / "aerial_gym" / "__init__.py"))

    def test_entry_hashes_every_vnext_source(self):
        h = E.source_hashes()
        for name in ("navrl_vnext", "vnext_warp_render", "vnext_network", "ppo_vnext_c_yaml", "vnext_entry"):
            self.assertEqual(len(h[name]), 64, name)
        for p in (ROOT / "motar_vnext").glob("*.py"):
            self.assertIn("motar_vnext/" + p.name, h)


class MovingTargetWrapper(unittest.TestCase):
    """D-2026-12-01-5 (2026-12-02): the wrapper moves the target (GT-routed, 1.0-1.5 m/s) before the physics step, writes
    task.target_position / target_vel_w, judges the stop on the relative speed and gives the critic the true target
    velocity; VNEXT_TEST_STATIC_TARGET (test only) keeps a hovering target."""
    BARS = [(20.0 + 3 * i, 20.0 + 3 * j, 0.15, 0.15) for i in range(-4, 5) for j in range(-4, 5) if (i, j) != (0, 0)]

    def test_target_moves_collision_free_and_feeds_critic(self):
        task = make_task(3, s=settings(VNEXT_SCAN=0), bars=self.BARS)
        rt = task._vnext_rt
        self.assertIsNotNone(rt.mt)
        self.assertTrue(bool(((rt.mt.speed >= 1.0) & (rt.mt.speed <= 1.5)).all()))
        p0 = task.target_position.clone()
        lo, hi = rt.boxes(task)
        gmin = float("inf")
        for _ in range(40):
            physics_step(task, torch.zeros(3, 4))
            gap = VN._box_gap(task.target_position[:, None, :2], lo[:, :, :2], hi[:, :, :2]).max(-1).values
            gmin = min(gmin, float(gap.min()) - rt.mt_support)
        moved = (task.target_position - p0)[:, :2].norm(dim=-1)
        self.assertGreater(float(moved.min()), 1.0)                 # it flies (ramp from rest, >= 1 m/s)
        self.assertGreater(gmin, 0.0)                               # never inside a bar AABB + support
        self.assertEqual(rt.stats["target_static_fallback"], 0)
        v_crit = task.task_obs["states"][:, OB.ACTOR_VEC_DIM + 3:OB.ACTOR_VEC_DIM + 6] * OB.VEL_SCALE_MPS
        self.assertTrue(torch.allclose(v_crit[:, :2].norm(dim=-1), rt.tgt_v[:, :2].norm(dim=-1), atol=1e-4))
        self.assertGreater(float(rt.tgt_v[:, :2].norm(dim=-1).min()), 0.5)
        # static replay switch: the target stays where it was placed
        st = make_task(2, s=settings(VNEXT_SCAN=0, VNEXT_TEST=1, VNEXT_TEST_STATIC_TARGET=1), bars=self.BARS)
        q0 = st.target_position.clone()
        for _ in range(5):
            physics_step(st, torch.zeros(2, 4))
        self.assertTrue(torch.equal(st.target_position, q0))
        self.assertIsNone(st._vnext_rt.mt)
        with self.assertRaises(ValueError):
            settings(VNEXT_TEST_STATIC_TARGET=1)                    # test-only switch


if __name__ == "__main__":
    unittest.main()
