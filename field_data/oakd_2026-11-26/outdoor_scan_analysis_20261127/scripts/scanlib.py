"""Shared loader: the flight runtime's CAM-S2 depth path and the simulator's obstacle scan, imported read-only from the
MOTAR-camonly-s2b worktree (no file there is written: run with python -I -B).

What is imported (not re-implemented):
  * tools/camera_policy_runtime.py: project_rgbd_min_valid (v2 min-valid reprojection into the trained 312x234 level
    camera), remove_floor_and_ceiling (contract floor/ceiling filter), quaternion/state validation;
  * aerial_gym/task/navrl_task/navrl_perception.py: NavRLPerceptionModule built the way CameraPolicyRuntime.__init__
    builds it (bare packages, S2b-FT flight environment, navrl_cams2.apply_config, no_lidar ablation), and its own
    _fuse_static_and_extract_obstacles (native 13-column min) on the runtime's depth tensor;
  * aerial_gym/task/navrl_task/navrl_cams3.py: install_sector / sector_values (S3-W rule 2, k=24).
What is emulated (documented in REPORT.md):
  * _preprocess_cams2's 3 lines (absent -> perception.max_camera_range) are repeated here, because calling the method
    needs a CameraPolicyRuntime instance (contract + checkpoint);
  * the contract dict is built by hand with the CAM-S2 formulas (camera fx/fy/cx/cy, translation, MinZ/MaxZ) instead of
    from a receipt + checkpoint; ground/ceiling blocks set per experiment; estimator_height assertion bound to a local
    note file (the analysis assumes camera height above ground, the vehicle team ESTIMATED ~1.5 m).
"""
import importlib
import json
import math
import os
import sys
import types
from pathlib import Path

import numpy as np

WT = Path('/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b')
OUT = Path('/home/fair/motar_tmp/outdoor_20261127')
DATA = Path('/home/fair/motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor')
S2B_FT_RECEIPT = Path('/home/fair/motar_tmp/cams2b_20261124/train_ft/receipt.json')
S3W_RECEIPT = Path('/home/fair/motar_tmp/cams3_20261127/train_w/receipt.json')
SRC_INTR = {'width': 624, 'height': 468, 'fx': 473.8, 'fy': 473.8, 'cx': 309.5, 'cy': 246.7}
SCENES = ['160725_drone_dist', '160855_drone_dist_side', '161121_treeA_approach', '161800_treeB_approach',
          '161952_treeC_approach', '162213_pole_approach', '163017_rotate_out', '163318_walk_out']

_STATE = {}


def load():
    """(R = camera_policy_runtime module, pm = navrl_perception module, perception, cams3 module, info)."""
    if _STATE:
        return _STATE['R'], _STATE['pm'], _STATE['perception'], _STATE['c3'], _STATE['info']
    if any(k == 'aerial_gym' or k.startswith('aerial_gym.') for k in sys.modules):
        raise RuntimeError('aerial_gym already imported')
    sys.path.insert(0, str(WT / 'tools'))
    import camera_policy_runtime as R
    import camera_policy_contract_cams2 as C2
    assert Path(R.__file__).resolve() == (WT / 'tools/camera_policy_runtime.py').resolve(), R.__file__
    env = C2.flight_environment(json.loads(S2B_FT_RECEIPT.read_text())['env_navrl'])
    for k in [k for k in os.environ if k.startswith('NAVRL_')]:
        del os.environ[k]
    os.environ.update(env)
    # bare packages exactly as CameraPolicyRuntime.__init__ (no isaacgym / warp)
    for name, rel in (('aerial_gym', 'aerial_gym'), ('aerial_gym.task', 'aerial_gym/task'),
                      ('aerial_gym.task.navrl_task', 'aerial_gym/task/navrl_task'),
                      ('aerial_gym.config', 'aerial_gym/config'),
                      ('aerial_gym.config.task_config', 'aerial_gym/config/task_config')):
        mod = types.ModuleType(name)
        mod.__path__ = [str(WT / rel)]
        sys.modules[name] = mod
    sys.modules['aerial_gym'].AERIAL_GYM_DIRECTORY = str(WT)
    import torch
    torch.set_num_threads(4)
    pm = importlib.import_module('aerial_gym.task.navrl_task.navrl_perception')
    assert str(Path(pm.__file__).resolve()).startswith(str(WT) + "/"), pm.__file__
    ablation = importlib.import_module('aerial_gym.task.navrl_task.navrl_sensor_ablation')
    tc = importlib.import_module('aerial_gym.config.task_config.navrl_task_config').task_config
    tc.vision.detector_hfov_deg = float(env['NAVRL_CAMTRAIN_HFOV_DEG'])
    tc.vision.detector_vfov_deg = float(env['NAVRL_CAMTRAIN_VFOV_DEG'])
    cams2 = importlib.import_module('aerial_gym.task.navrl_task.navrl_cams2')
    applied = cams2.apply_config(tc, cams2.settings_from_env(os.environ))
    ablation.install_perception(pm, 'no_lidar')
    perception = pm.NavRLPerceptionModule(num_envs=1, device=torch.device('cpu'), cfg=tc.perception, step_dt=.1,
                                          camera_cfg=tc.vision)
    c3 = importlib.import_module('aerial_gym.task.navrl_task.navrl_cams3')
    c3._STREAM['stream'] = open(os.devnull, 'w')     # silence [cams3] log lines
    info = {'runtime_file': R.__file__, 'perception_file': pm.__file__, 'cams3_file': c3.__file__,
            'cams2_applied': applied, 'width': perception.width, 'height': perception.height,
            'hfov_deg': math.degrees(perception.hfov), 'fx': perception.fx, 'cx': perception.cx,
            'max_camera_range': perception.max_camera_range,
            'camera_obstacle_max_range': perception.camera_obstacle_max_range,
            'lidar_max_range': perception.lidar_max_range}
    _STATE.update(R=R, pm=pm, perception=perception, c3=c3, info=info, torch=torch, tc=tc)
    return R, pm, perception, c3, info


def contract(ground=True, ground_margin=0.10, ceiling_height=None, ceiling_margin=0.10):
    """CAM-S2 contract fields used by the projection and the floor/ceiling filter (hand-built, see module doc)."""
    _, _, perception, _, _ = load()
    tc = _STATE['tc']
    w, h = 312, 234
    hfov, vfov = 66.7, 52.6
    note = OUT / 'estimator_height_assumption.txt'
    if not note.exists():
        note.write_text('Analysis-only assumption: estimator z = camera height above ground minus the 0.03 m mount '
                        'offset; the vehicle team ESTIMATED a ~1.5 m handheld camera height (not taped).\n')
    import hashlib
    sha = hashlib.sha256(note.read_bytes()).hexdigest()
    return {'camera': {'width': w, 'height': h, 'hfov_deg': hfov, 'vfov_deg': vfov,
                       'fx': w / (2.0 * math.tan(math.radians(hfov / 2.0))),
                       'fy': h / (2.0 * math.tan(math.radians(vfov / 2.0))),
                       'cx': (w - 1) / 2.0, 'cy': (h - 1) / 2.0,
                       'translation_m': [float(x) for x in tc.vision.camera_translation]},
            'depth': {'minz_m': 0.315, 'maxz_m': 20.0},
            'ground': {'enabled': bool(ground), 'margin_m': ground_margin, 'height_reference': 'floor',
                       'invalid_plane_rule': False},
            'ceiling': ({'enabled': False, 'height_m': None, 'margin_m': 0.10, 'height_reference': 'floor',
                         'invalid_plane_rule': False} if ceiling_height is None else
                        {'enabled': True, 'height_m': float(ceiling_height), 'margin_m': ceiling_margin,
                         'height_reference': 'floor', 'invalid_plane_rule': False}),
            'estimator_height': {'z_is_height_above_floor': True, 'evidence': {'path': str(note), 'sha256': sha}}}


def quat_from_rp(roll, pitch, yaw=0.0):
    """FLU body -> ENU quaternion xyzw for R = Rz(yaw) Ry(pitch) Rx(roll)."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    w = cr * cp * cy + sr * sp * sy
    x = sr * cp * cy - cr * sp * sy
    y = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy
    return [x, y, z, w]


def state(camera_height_m, roll=0.0, pitch=0.0, tc_translation_z=0.03):
    return {'pos': [0.0, 0.0, camera_height_m - tc_translation_z], 'vel': [0.0, 0.0, 0.0],
            'quat_xyzw': quat_from_rp(roll, pitch), 'yaw_rate_rps': 0.0, 't': 1.0}


def frame(depth_mm, rgb, extra_invalid=None):
    z = depth_mm.astype(np.float64) / 1000.0
    inv = depth_mm == 0
    if extra_invalid is not None:
        inv = inv | extra_invalid
    return {'rgb': rgb, 'depth_z_m': z, 'invalid': inv, 'intrinsics': dict(SRC_INTR), 'aligned': True,
            'rectified': True, 'mount_flu_m': list(_STATE['tc'].vision.camera_translation),
            'camera_to_body_rotation': np.eye(3)}


def project(fr, st, con):
    """Runtime projection; returns (ranges [234,312] float32 BEFORE filters, invalid, no_return, cosine)."""
    R = _STATE['R']
    rgb, ranges, invalid, no_return, cosine, rep = R.project_rgbd_min_valid(fr, st, con)
    return ranges, invalid, no_return, cosine


def filtered_depth(proj, st, con):
    """remove_floor_and_ceiling + _preprocess_cams2's absent -> max_camera_range (emulated 3 lines)."""
    R, perception = _STATE['R'], _STATE['perception']
    ranges, invalid, no_return, cosine = proj
    ranges, invalid, no_return, bands = R.remove_floor_and_ceiling(ranges, invalid, no_return, cosine, st, con)
    far = np.float32(perception.max_camera_range)
    absent = invalid | no_return
    out = np.where(absent, far, ranges).astype(np.float32)
    return out[0], bands


def scan(depth):
    """depth [234,312] (runtime tensor content) -> dict native/sector: [13] bin values (m) after the real fuse,
    bearings_deg [13]. Uses NavRLPerceptionModule._fuse_static_and_extract_obstacles itself."""
    torch, pm, perception, c3 = _STATE['torch'], _STATE['pm'], _STATE['perception'], _STATE['c3']
    d = torch.from_numpy(np.ascontiguousarray(depth)).reshape(1, 234, 312)
    inside = (perception._lidar_angles.abs() <= perception.hfov * 0.5)
    args = dict(lidar_m=torch.full((1, 288), float(perception.lidar_max_range)), raw_depth=d,
                target_pixels=torch.zeros((1, 234, 312), dtype=torch.bool),
                target_surface_range=torch.zeros(1), target_bearing=torch.zeros(1),
                visible=torch.zeros(1, dtype=torch.bool), drone_vel_w=torch.zeros((1, 3)),
                vehicle_quat=torch.tensor([[0., 0., 0., 1.]]))
    out = {}
    orig = pm.camera_no_return_to_lidar_range
    for name in ('native', 'sector'):
        if name == 'sector':
            c3.install_sector(pm, {'NAVRL_CAMS3_SECTOR_K': 24})
        try:
            with torch.inference_mode():
                perception._fuse_static_and_extract_obstacles(**args)
            fused = perception._ablation_fused_m[0]          # [4, 72] metres
            assert bool((fused == fused[0:1]).all())
            out[name] = fused[0][inside].numpy().astype(np.float64)
        finally:
            if name == 'sector':
                c3.uninstall_all()
                assert pm.camera_no_return_to_lidar_range is orig
    out['bearings_deg'] = np.degrees(perception._lidar_angles[inside].numpy().astype(np.float64))
    return out


def bin_geometry():
    """camera_u per in-FOV bin (native) and the sector columns (cams3.sector_columns)."""
    torch, perception, c3 = _STATE['torch'], _STATE['perception'], _STATE['c3']
    cam_u, columns, valid, _, _, min_cols = c3.sector_columns(perception, 'cpu')
    inside = (perception._lidar_angles.abs() <= perception.hfov * 0.5)
    hfov, width = perception.hfov, perception.width
    native_u = ((hfov * 0.5 - perception._lidar_angles) / hfov * (width - 1)).round().long().clamp(0, width - 1)[inside]
    assert torch.equal(native_u, cam_u)
    cols = [columns[i][valid[i]].tolist() for i in range(columns.shape[0])]
    return {'bearings_deg': np.degrees(perception._lidar_angles[inside].numpy()).tolist(),
            'native_u': cam_u.tolist(), 'sector_columns': cols, 'min_columns': int(min_cols)}


def load_scene(scene):
    z = np.load(DATA / scene / 'raw_pairs.npz')
    sky = np.unpackbits(z['sky_mask_heuristic'], axis=-1)[..., :624].astype(bool)
    idx = json.loads((DATA / scene / 'raw_pairs_index.json').read_text())
    return {'rgb': z['rgb'], 'depth_mm': z['depth_mm'], 'sky': sky, 't_rel_s': z['t_rel_s'], 'stamps': z['stamps'],
            'index': idx}


def imu_attitude(scene, t_rel, half_window_s=0.5):
    """(roll, pitch) rad from the mean PX4 accelerometer (body FLU) over t_rel +- half_window_s; and the |a| - g
    stdev in the window (motion indicator)."""
    a = np.genfromtxt(DATA / scene / 'fc_imu_50hz.csv', delimiter=',', names=True)
    sel = np.abs(a['t_rel_s'] - t_rel) <= half_window_s
    ax, ay, az = a['ax'][sel].mean(), a['ay'][sel].mean(), a['az'][sel].mean()
    roll = math.atan2(ay, az)
    pitch = math.atan2(-ax, math.hypot(ay, az))
    norm = np.sqrt(a['ax'][sel] ** 2 + a['ay'][sel] ** 2 + a['az'][sel] ** 2)
    return roll, pitch, {'n': int(sel.sum()), 'acc_norm_mean': float(norm.mean()), 'acc_norm_std': float(norm.std())}
