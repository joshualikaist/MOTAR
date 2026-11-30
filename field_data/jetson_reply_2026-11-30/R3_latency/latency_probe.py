#!/usr/bin/env python3
"""EXPERIMENT E: live per-stage latency of the CAM-S2 policy runtime in shadow mode (no command to PX4).
Runtime tree from env MOTAR_LATENCY_ROOT (v1 f7c38a2, step-1 b3b025a, v2 31a71ad); MOTAR_LATENCY_DEVICE=cuda puts
the v2 reprojection on the GPU (warm-up on a recorded frame before the loop).

Runs in the motar_policy:dev container next to the running stack (1_start_all.sh setd). Reuses the PHASE 6 ROS 1
session (motar_policy.session.PolicySession: message conversion, pose interpolation at capture time, freshness
gates) with the runtime v1 CameraPolicyRuntime built from a CAM-S2 contract, unchanged; stage times are taken by
wrapping methods on the runtime instance (motar_policy.stage_timer). Publishes ONLY /motar/latency_probe/proposal
(TwistStamped, level body FLU, stamp = capture). Nothing under /mavros.

  python3 -B tools/latency_probe.py CONTRACT.json OUT_DIR DURATION_S

S3-W (variant CAM-S3W) extra columns in steps.csv: yaw_rate_rps (must stay within +-1.5708), top10rows_invalid_frac and
all_invalid_frac (source depth), sensor_invalid_pixels, no_return_pixels, cams3_sector_ranges_m (13 values, >= 10 m = no
return, 12 = target removed, 20 = invalid).

Writes OUT_DIR/steps.csv (one row per control tick) and OUT_DIR/arrivals.csv (per message: stamp -> receipt).
"""
import csv
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np_mod
import yaml

WS = Path(__file__).resolve().parents[1]
ROOT = WS / 'external' / os.environ.get('MOTAR_LATENCY_ROOT', 'MOTAR-camonly_f7c38a2')
sys.dont_write_bytecode = True
sys.path.insert(0, str(WS / 'src' / 'motar_policy' / 'src'))

from motar_policy import motar_import  # noqa: E402
motar_import.default_motar_root = lambda: ROOT        # runtime v1 code instead of the pinned external/MOTAR
MOTAR = motar_import.load(ROOT)

import rospy  # noqa: E402
from geometry_msgs.msg import TwistStamped  # noqa: E402
from nav_msgs.msg import Odometry  # noqa: E402
from sensor_msgs.msg import CameraInfo, Image, Imu  # noqa: E402
from motar_policy import ros1_convert as rc  # noqa: E402
from motar_policy.session import PolicySession, SessionSettings  # noqa: E402
from motar_policy.stage_timer import instrument  # noqa: E402

OURS = WS / 'src' / 'motar_policy' / 'config' / 'policy_contract_ours.yaml'


def v(raw, dotted):
    node = raw
    for k in dotted.split('.'):
        node = node[k]
    return node['value']


def settings_for(contract):
    raw = yaml.safe_load(OURS.read_text())
    R, A = MOTAR.runtime, MOTAR.adapter
    override = {'width': int(v(raw, 'camera.width')), 'height': int(v(raw, 'camera.height')),
                'fx': float(v(raw, 'camera.intrinsics_override.fx')), 'fy': float(v(raw, 'camera.intrinsics_override.fy')),
                'cx': float(v(raw, 'camera.intrinsics_override.cx')), 'cy': float(v(raw, 'camera.intrinsics_override.cy')),
                'expected_driver_P': [float(x) for x in v(raw, 'camera.intrinsics_override.expected_driver_P')]}
    rpy = [math.radians(float(a)) for a in v(raw, 'extrinsics.rotation_rpy_deg')]
    # Runtime v1 refuses a step whose capture age implies > 2 control steps (>= 0.25 s); use that as the session's
    # freshness bound instead of the CAM-K2 0.15 s. No source decimation: runtime v1 refuses 208x156 (needs 624x468).
    return SessionSettings(
        optical_frame=v(raw, 'camera.optical_frame'), world_frame=v(raw, 'estimator.world_frame'),
        body_frame=v(raw, 'estimator.body_frame'), imu_frame=v(raw, 'estimator.imu_frame'),
        intrinsics_override=override, ignore_distortion=bool(v(raw, 'camera.ignore_distortion')),
        mount_flu_m=[float(x) for x in v(raw, 'extrinsics.mount_flu_m')],
        camera_to_body_rotation=rc.rpy_matrix(*rpy).tolist(),
        twist_frame=v(raw, 'estimator.twist_frame'), yaw_rate_source=v(raw, 'estimator.yaw_rate_source'),
        floor_offset_m=0.0, jump_pos_m=float(v(raw, 'estimator.jump_position_m')),
        jump_yaw_deg=float(v(raw, 'estimator.jump_yaw_deg')), source_decimation=1,
        minz_m=float(contract['depth']['minz_m']), maxz_m=float(contract['depth']['maxz_m']),
        max_age_s=0.25, max_skew_s=float(R.MAX_SKEW_S), period_tolerance_s=float(R.PERIOD_TOLERANCE_S),
        control_dt_s=float(contract['observation']['control_dt_s']),
        max_pose_bracket_s=float(A.MAX_POSE_BRACKET_S),
        max_velocity_mps=float(contract['action']['max_velocity_mps']),
        yaw_rate_max_rps=float(contract['action']['yaw_rate_max_rps'])), raw


def main():
    contract_path, out_dir, duration = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    rospy.init_node('motar_latency_probe', anonymous=False, disable_signals=True)
    threads = int(os.environ.get('MOTAR_LATENCY_THREADS', '0') or 0)
    if threads > 0:                       # speed only; values are unchanged (PHASE 6 bench_step.py)
        import torch
        torch.set_num_threads(threads)
    contract = MOTAR.contract.load_contract(contract_path)
    t0 = time.perf_counter()
    import inspect
    params = inspect.signature(MOTAR.runtime.CameraPolicyRuntime.__init__).parameters
    device = os.environ.get('MOTAR_LATENCY_DEVICE', 'cpu') or 'cpu'
    kw = {}
    if 'torch_threads' in params and threads > 0:
        kw['torch_threads'] = threads                    # step-1+ runtime pins threads itself
    if device != 'cpu':
        if 'projection_device' not in params:
            raise SystemExit('runtime %s has no projection_device (need v2, e.g. MOTAR-camonly_31a71ad)' % ROOT.name)
        kw['projection_device'] = device
    runtime = MOTAR.runtime.CameraPolicyRuntime(contract, **kw)
    build_s = time.perf_counter() - t0
    warm = None
    if device != 'cpu':
        # First CUDA call (kernel load) before the measured loop, on a recorded 624x468 frame (training golden case).
        import numpy as np
        case = WS / 'data' / 'runtime_v2_cuda' / 'handoff_v2' / 'jetson_bench_v2' / 'case_level.npz'
        with np.load(case, allow_pickle=False) as d:
            fx, fy, cx, cy = (float(x) for x in d['intrinsics'])
            frame = {'rgb': d['rgb'], 'depth_z_m': d['depth_z_m'], 'invalid': d['invalid'],
                     'intrinsics': {'width': 624, 'height': 468, 'fx': fx, 'fy': fy, 'cx': cx, 'cy': cy},
                     'mount_flu_m': d['mount_flu_m'].tolist(), 'camera_to_body_rotation': d['camera_to_body_rotation'],
                     'aligned': True, 'rectified': True, 'rgb_t': float(d['capture_t']), 'depth_t': float(d['capture_t'])}
            state = {'pos': d['pos'].tolist(), 'vel': d['vel'].tolist(), 'quat_xyzw': d['quat_xyzw'].tolist(),
                     'yaw_rate_rps': float(d['yaw_rate_rps']), 't': float(d['capture_t'])}
        warm = [round(x, 4) for x in runtime.warm_up_projection(frame, state, repeats=5)]
        rospy.loginfo('latency probe: %s warm-up %s s', device, warm)
    timer = instrument(runtime)
    last_stage = {}
    last_frame = {}
    orig_step = runtime.step

    def timed_step(*a, **kw):
        timer.begin()
        try:
            # S3-W shadow record: invalid-depth fractions of the SOURCE frame (624x468): top 20 rows (= top 10 rows
            # of the 312x234 policy image, the strip the policy was trained to see as always invalid) and all rows.
            try:
                inv = np_mod.asarray(a[0]['invalid'], dtype=bool)
                h = inv.shape[0] * 10 // 234
                last_frame.update(top_invalid=float(inv[:h].mean()), all_invalid=float(inv.mean()))
            except Exception:
                last_frame.clear()
            return orig_step(*a, **kw)
        finally:
            last_stage.clear()
            last_stage.update(timer.end())
    runtime.step = timed_step
    settings, raw = settings_for(contract)
    session = PolicySession(runtime, settings, MOTAR.runtime)
    pub = rospy.Publisher('/motar/latency_probe/proposal', TwistStamped, queue_size=2)
    assert pub.resolved_name == '/motar/latency_probe/proposal'

    arrivals = open(out_dir / 'arrivals.csv', 'w', newline='')
    aw = csv.writer(arrivals)
    aw.writerow(['topic', 'stamp_s', 'receipt_ros_s', 'arrival_ms'])
    alock = threading.Lock()

    recent = {'rgb': {}, 'depth': {}}           # capture stamp -> receipt time (last frames), for steps.csv

    def arrive(kind, msg):
        now = rospy.get_time()
        stamp = msg.header.stamp.to_sec()
        with alock:
            aw.writerow([kind, '%.6f' % stamp, '%.6f' % now, '%.2f' % ((now - stamp) * 1e3)])
            if kind in recent:
                recent[kind][round(stamp, 6)] = now
                if len(recent[kind]) > 64:
                    recent[kind].pop(next(iter(recent[kind])))

    def img(kind):
        def cb(m):
            arrive(kind, m)
            session.offer_image(kind, m, time.monotonic())
        return cb
    topics = {k: v(raw, 'camera.%s_topic' % k) for k in ('rgb', 'rgb_info', 'depth', 'depth_info')}
    subs = [rospy.Subscriber(topics['rgb'], Image, img('rgb'), queue_size=2, buff_size=1 << 24),
            rospy.Subscriber(topics['depth'], Image, img('depth'), queue_size=2, buff_size=1 << 24),
            rospy.Subscriber(topics['rgb_info'], CameraInfo, lambda m: session.offer_camera_info('rgb_info', m, time.monotonic()), queue_size=5),
            rospy.Subscriber(topics['depth_info'], CameraInfo, lambda m: session.offer_camera_info('depth_info', m, time.monotonic()), queue_size=5),
            rospy.Subscriber(v(raw, 'estimator.odom_topic'), Odometry, lambda m: (arrive('odom', m), session.offer_odom(m, time.monotonic())), queue_size=20),
            rospy.Subscriber(v(raw, 'estimator.imu_topic'), Imu, lambda m: session.offer_imu(m, time.monotonic()), queue_size=50)]

    # Absolute times (all ROS time = this host's system clock; camera stamps are device time mapped to it by the
    # depthai driver): rgb/depth capture, their receipt here, tick (computation start), result, publish.
    cols = ['wall_s', 'rgb_capture_s', 'depth_capture_s', 'state_t_s', 'rgb_receipt_s', 'depth_receipt_s', 'tick_s',
            'result_s', 'publish_s', 'status', 'input_age_at_tick_ms', 'latency_to_result_ms', 'decode_ms', 'inference_ms',
            'preprocess_ms', 'detect_ms', 'observe_ms', 'actor_ms', 'step_ms', 'publish_ms', 'capture_to_publish_ms',
            'implied_delay_steps', 'yaw_rate_rps', 'top10rows_invalid_frac', 'all_invalid_frac',
            'sensor_invalid_pixels', 'no_return_pixels', 'cams3_sector_ranges_m', 'detail']
    steps = open(out_dir / 'steps.csv', 'w', newline='')
    sw = csv.DictWriter(steps, fieldnames=cols)
    sw.writeheader()
    meta = {'contract': str(contract_path), 'variant': contract.get('variant'), 'checkpoint_sha256': contract['checkpoint']['sha256'],
            'runtime_build_s': round(build_s, 2), 'motar_root': str(ROOT), 'session_max_age_s': settings.max_age_s,
            'source_decimation': 1, 'started': time.strftime('%F %T'), 'duration_s': duration,
            'torch_threads': __import__('torch').get_num_threads(),
            'projection_device': getattr(runtime, 'projection_device', 'cpu'), 'warm_up_s': warm,
            'cuda_cache_path': os.environ.get('CUDA_CACHE_PATH')}
    (out_dir / 'meta.json').write_text(json.dumps(meta, indent=1))
    rospy.loginfo('latency probe: runtime built in %.1f s; running %.0f s', build_s, duration)
    end = time.monotonic() + duration
    n = 0
    while time.monotonic() < end and not rospy.is_shutdown():
        last_stage.clear()
        out = session.tick(rospy.get_time(), time.monotonic())
        if out is None:
            time.sleep(0.002)
            continue
        st = out.get('status', {})
        code = st.get('code') or st.get('reason') or st.get('message', '')
        res = st.get('result') or {}
        row = {'wall_s': '%.3f' % time.time(), 'status': str(code)[:40]}
        sel = st.get('selected') or {}
        if st.get('now_ros_s') is not None:
            row['tick_s'] = '%.6f' % st['now_ros_s']
        for k_src, k_dst in (('rgb_t', 'rgb_capture_s'), ('depth_t', 'depth_capture_s'), ('state_t', 'state_t_s')):
            if sel.get(k_src) is not None:
                row[k_dst] = '%.6f' % sel[k_src]
        with alock:
            for kind in ('rgb', 'depth'):
                t_cap = sel.get(kind + '_t')
                if t_cap is not None and round(t_cap, 6) in recent[kind]:
                    row[kind + '_receipt_s'] = '%.6f' % recent[kind][round(t_cap, 6)]
        caps = [sel.get(k) for k in ('rgb_t', 'depth_t', 'state_t')]
        if None not in caps and res.get('latency_s') is not None:   # session: latency_s = done - oldest input
            row['result_s'] = '%.6f' % (min(caps) + float(res['latency_s']))
        for k_src, k_dst in (('input_age_at_tick_s', 'input_age_at_tick_ms'), ('latency_s', 'latency_to_result_ms')):
            if res.get(k_src) is not None:
                row[k_dst] = '%.1f' % (1e3 * float(res[k_src]))
        for k in ('decode_ms', 'inference_ms'):
            if res.get(k) is not None:
                row[k] = '%.1f' % float(res[k])
        for k in ('preprocess_ms', 'detect_ms', 'observe_ms', 'actor_ms', 'step_ms'):
            if k in last_stage:
                row[k] = '%.1f' % last_stage[k]
        lat = res.get('latency') if isinstance(res.get('latency'), dict) else None
        if lat:
            row['implied_delay_steps'] = lat.get('implied_delay_steps')
        if 'top_invalid' in last_frame:
            row['top10rows_invalid_frac'] = '%.4f' % last_frame['top_invalid']
            row['all_invalid_frac'] = '%.4f' % last_frame['all_invalid']
        for k in ('sensor_invalid_pixels', 'no_return_pixels'):
            if res.get(k) is not None:
                row[k] = res[k]
        if res.get('cams3_sector_ranges_m') is not None:
            row['cams3_sector_ranges_m'] = ' '.join('%.2f' % x for x in res['cams3_sector_ranges_m'])
        prop = out.get('proposal')
        if prop:
            row['yaw_rate_rps'] = '%.4f' % prop['yaw_rate_enu_rps']
            msg = TwistStamped()
            msg.header.stamp = rospy.Time.from_sec(prop['stamp'])
            msg.header.frame_id = 'level_body_flu'
            vx, vy, _ = prop['velocity_vehicle_flu_mps']
            msg.twist.linear.x, msg.twist.linear.y = vx, vy
            msg.twist.angular.z = prop['yaw_rate_enu_rps']
            p0 = time.perf_counter()
            pub.publish(msg)
            row['publish_ms'] = '%.3f' % ((time.perf_counter() - p0) * 1e3)
            t_pub = rospy.get_time()
            row['publish_s'] = '%.6f' % t_pub
            row['capture_to_publish_ms'] = '%.1f' % ((t_pub - prop['stamp']) * 1e3)
        row['detail'] = str(st.get('detail', ''))[:120]
        sw.writerow(row)
        n += 1
        if n % 50 == 0:
            steps.flush()
            arrivals.flush()
            rospy.loginfo('latency probe: %d ticks', n)
    for s in subs:
        s.unregister()
    steps.close()
    arrivals.close()
    print('done: %d ticks -> %s' % (n, out_dir))


if __name__ == '__main__':
    main()
