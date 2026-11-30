#!/usr/bin/env python3
"""Still captures of the target drone at taped distances (training request R6, 2026-11-30). Read-only on the stack:
subscribes to the OAK-D colour + aligned depth (camera setting D or D+extended disparity), publishes nothing.

  python3 tools/target_capture.py OUT_DIR MODE_LABEL

Type a line and Enter:   <distance_m> <front|45|board> [note...]   e.g. "0.3 front", "0.7 45 prop tip nearest"
  ('board' = R1-5 depth/colour alignment check on a flat board or checkerboard at 0.5/1/2/4 m: 5 pairs instead of 3)
  -> saves the next 3 colour+depth pairs (stamps within 20 ms) to OUT_DIR/<NN>_<angle>_<dist>m.npz and prints the
     depth found in the centre box (valid fraction, median, 5th percentile), so a wrong reading is seen on the spot.
  'q' (or Ctrl+D) ends. Distance = taped, from the LENS FACE to the nearest part of the target (prop tip or frame).
Files: per point npz (rgb uint8 [3,468,624,3] RGB order, depth_mm uint16 [3,468,624], 0 = invalid, stamps),
  points.csv (one line per point), arrivals.csv (every frame: stamp -> receipt, for depth fps and capture->Jetson),
  meta.json (driver stereo parameters read from the ROS parameter server).
"""
import csv
import json
import os
import sys
import threading
import time

import numpy as np
import rospy
from sensor_msgs.msg import CameraInfo, Image

N_FRAMES = 3
SYNC_S = 0.020


def decode(m):
    if m.encoding in ('16UC1', 'mono16'):
        return np.frombuffer(m.data, np.uint16).reshape(m.height, m.width).copy()
    a = np.frombuffer(m.data, np.uint8).reshape(m.height, m.width, 3)
    return (a[..., ::-1] if m.encoding.startswith('bgr') else a).copy()


def main():
    out, mode = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    rospy.init_node('motar_target_capture', anonymous=True, disable_signals=True)
    lock = threading.Lock()
    buf = {'rgb': [], 'depth': []}
    info = {}
    arr = open(os.path.join(out, 'arrivals.csv'), 'a', newline='')
    aw = csv.writer(arr)
    if arr.tell() == 0:
        aw.writerow(['topic', 'stamp_s', 'receipt_s'])

    def cb(kind):
        def f(m):
            now = rospy.get_time()
            with lock:
                aw.writerow([kind, '%.6f' % m.header.stamp.to_sec(), '%.6f' % now])
                buf[kind].append(m)
                del buf[kind][:-12]
        return f
    rospy.Subscriber('/oak/rgb/image_raw', Image, cb('rgb'), queue_size=4, buff_size=1 << 24)
    rospy.Subscriber('/oak/stereo/image_raw', Image, cb('depth'), queue_size=4, buff_size=1 << 24)
    rospy.Subscriber('/oak/rgb/camera_info', CameraInfo, lambda m: info.setdefault('rgb', m), queue_size=1)
    params = {}
    for k in ('stereo_i_extended_disp', 'stereo_i_subpixel', 'stereo_i_lr_check', 'stereo_i_depth_preset',
              'stereo_i_stereo_conf_threshold', 'stereo_i_depth_filter_size', 'stereo_i_align_depth',
              'stereo_i_width', 'stereo_i_height', 'rgb_i_resolution', 'rgb_i_isp_num', 'rgb_i_isp_den',
              'camera_i_laser_dot_brightness', 'camera_i_floodlight_brightness', 'left_i_resolution', 'rgb_i_fps'):
        try:
            params[k] = rospy.get_param('/oak/' + k)
        except KeyError:
            params[k] = 'NOT_SET (driver default)'
    rospy.sleep(2.0)
    with lock:
        if not buf['rgb'] or not buf['depth']:
            print('no colour/depth yet: is the stack running (1_start_all.sh setd or setd_ext)?')
            return 1
        w, h = buf['rgb'][-1].width, buf['rgb'][-1].height
    if (w, h) != (624, 468):
        print('camera is %dx%d, not setting D (624x468): 7_stop_all.sh, then 1_start_all.sh setd / setd_ext' % (w, h))
        return 1
    meta = {'mode_label': mode, 'started': time.strftime('%F %T'), 'driver_params': params,
            'distance_definition': 'taped, lens face -> nearest part of the target (prop tip or frame)',
            'frames_per_point': N_FRAMES, 'pair_sync_bound_s': SYNC_S}
    if 'rgb' in info:
        m = info['rgb']
        meta['rgb_camera_info'] = {'K': list(m.K), 'P': list(m.P), 'D': list(m.D), 'model': m.distortion_model,
                                   'note': 'driver K/P are WRONG for this mode (fx 500.47); use fx=fy 473.8 cx 309.5 cy 246.7'}
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=1)
    print('mode %s | extended_disp %s subpixel %s lr_check %s preset %s conf %s laser %s' % (
        mode, params['stereo_i_extended_disp'], params['stereo_i_subpixel'], params['stereo_i_lr_check'],
        params['stereo_i_depth_preset'], params['stereo_i_stereo_conf_threshold'], params['camera_i_laser_dot_brightness']))
    pts = open(os.path.join(out, 'points.csv'), 'a', newline='')
    pw = csv.writer(pts)
    if pts.tell() == 0:
        pw.writerow(['file', 'distance_m', 'angle', 'note', 'centre_valid_frac', 'centre_median_m', 'centre_p5_m',
                     'whole_invalid_frac', 'time'])
    n = len([f for f in os.listdir(out) if f.endswith('.npz')])
    while True:
        try:
            line = input('\n거리(m) 각도(front|45|board) [메모] 입력 후 Enter, 끝내려면 q: ').strip()
        except EOFError:
            break
        if line.lower() in ('q', 'quit', 'exit'):
            break
        parts = line.split()
        try:
            dist = float(parts[0])
            angle = parts[1]
            assert angle in ('front', '45', 'board')
        except (IndexError, ValueError, AssertionError):
            print('  형식: 0.3 front   또는   0.7 45 메모   (정렬 확인 평판: 1 board)')
            continue
        note = ' '.join(parts[2:])
        with lock:
            last_d = buf['depth'][-1].header.stamp.to_sec() if buf['depth'] else 0
        n_frames = 5 if angle == 'board' else N_FRAMES
        pairs, t_end = [], time.time() + 5
        while len(pairs) < n_frames and time.time() < t_end:
            time.sleep(0.03)
            with lock:
                for d in buf['depth']:
                    td = d.header.stamp.to_sec()
                    if td <= last_d or any(td == p[1].header.stamp.to_sec() for p in pairs):
                        continue
                    r = min(buf['rgb'], key=lambda x: abs(x.header.stamp.to_sec() - td))
                    if abs(r.header.stamp.to_sec() - td) <= SYNC_S:
                        pairs.append((r, d))
                        last_d = td
                        break
        if len(pairs) < n_frames:
            print('  [X] 5초 안에 %d쌍만 받음 - 카메라 상태 확인 (2_status.sh)' % len(pairs))
            continue
        rgb = np.stack([decode(p[0]) for p in pairs])
        dep = np.stack([decode(p[1]) for p in pairs])
        n += 1
        name = '%02d_%s_%sm.npz' % (n, angle, ('%.2f' % dist).rstrip('0').rstrip('.'))
        np.savez_compressed(os.path.join(out, name), rgb=rgb, depth_mm=dep, distance_m=dist, angle=angle, note=note,
                            rgb_stamps=np.array([p[0].header.stamp.to_sec() for p in pairs]),
                            depth_stamps=np.array([p[1].header.stamp.to_sec() for p in pairs]), mode_label=mode)
        c = dep[:, 468 // 3:2 * 468 // 3, 624 // 3:2 * 624 // 3].astype(np.float32) / 1000.0
        v = c[c > 0]
        vf = v.size / c.size
        med = float(np.median(v)) if v.size else float('nan')
        p5 = float(np.percentile(v, 5)) if v.size else float('nan')
        inv = float((dep == 0).mean())
        pw.writerow([name, dist, angle, note, '%.3f' % vf, '%.3f' % med, '%.3f' % p5, '%.3f' % inv, time.strftime('%T')])
        pts.flush()
        arr.flush()
        print('  저장 %s | 가운데 상자: 유효 %.0f%%, 중간값 %.2f m, 가까운 쪽(5%%) %.2f m | 전체 무효 %.0f%%' % (
            name, 100 * vf, med, p5, 100 * inv))
    pts.close()
    arr.close()
    print('끝. 저장 위치: %s (%d 지점)' % (out, n))
    return 0


if __name__ == '__main__':
    sys.exit(main())
