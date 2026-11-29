"""Per-frame replay of the 239 outdoor raw pairs through the CAM-S2 runtime depth path and both obstacle scans.

Writes frame_bins.npz (every per-frame, per-bin value) and frames.json (per-frame metadata). summarize.py turns them
into sky_scan_analysis.json. Run: CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 nice -n 10 taskset -c 0-3 \
  ~/miniconda3/envs/aerialgym/bin/python -I -B run_scan_analysis.py
"""
import json
import math
import sys
import time

sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np
import scanlib as S

R, pm, per, c3, info = S.load()
GEOM = S.bin_geometry()
NB = len(GEOM['native_u'])
H_ASSUMED = 1.5          # vehicle team ESTIMATED handheld camera height (not taped)

# name: (attitude, ground_enabled, assumed_height, ground_margin, ceiling_height or None)
CONFIGS = {
    'G1.5':          ('meas', True, 1.5, 0.10, None),   # contract default ground filter at the ESTIMATED height
    'Gm0.5':         ('meas', True, 1.5, 0.50, None),   # ground-suppressed reference (max contract margin 0.5 m)
    'G1.5_C3.0':     ('meas', True, 1.5, 0.10, 3.0),
    'G1.5_C2.5':     ('meas', True, 1.5, 0.10, 2.5),
    'Gm0.5_C3.0':    ('meas', True, 1.5, 0.50, 3.0),
    'Gm0.5_C2.5':    ('meas', True, 1.5, 0.50, 2.5),
    'Goff':          ('meas', False, 1.5, 0.10, None),
    'G1.3':          ('meas', True, 1.3, 0.10, None),
    'G1.4':          ('meas', True, 1.4, 0.10, None),
    'G1.6':          ('meas', True, 1.6, 0.10, None),
    'G1.7':          ('meas', True, 1.7, 0.10, None),
    'L_G1.5':        ('level', True, 1.5, 0.10, None),
    'L_Gm0.5':       ('level', True, 1.5, 0.50, None),
    'L_Goff':        ('level', False, 1.5, 0.10, None),
    'L_Gm0.5_C3.0':  ('level', True, 1.5, 0.50, 3.0),
    'P_G1.5':        ('pitch', True, 1.5, 0.10, None),   # measured pitch, roll 0 (attitude_check.py)
    'P_Gm0.5':       ('pitch', True, 1.5, 0.50, None),
    'P_Goff':        ('pitch', False, 1.5, 0.10, None),
}
VARIANTS = ('all', 'nonsky')        # nonsky: sky_mask_heuristic pixels flagged invalid before the projection

sector_cols = [np.array(c) for c in GEOM['sector_columns']]
native_u = np.array(GEOM['native_u'])
fy_t = S.contract()['camera']['fy']
cy_t = 116.5
row_elev_deg = np.degrees(np.arctan(-(np.arange(234) - cy_t) / fy_t))

records = {f'{c}|{v}|{s}': [] for c in CONFIGS for v in VARIANTS for s in ('native', 'sector')}
diag = {f'{c}|{k}': [] for c in CONFIGS for k in ('native_min_row', 'native_min_is_sky', 'sector_sky_share')}
frames_meta = []
t0 = time.time()
for scene in S.SCENES:
    sc = S.load_scene(scene)
    n = len(sc['t_rel_s'])
    for i in range(n):
        t_rel = float(sc['t_rel_s'][i])
        roll, pitch, imu = S.imu_attitude(scene, t_rel)
        att = {'meas': (roll, pitch), 'level': (0.0, 0.0), 'pitch': (0.0, pitch)}
        dm, rgb, sky = sc['depth_mm'][i], sc['rgb'][i], sc['sky'][i]
        meta = {'scene': scene, 'i': i, 't_rel_s': t_rel, 'label': sc['index']['frames'][i]['label'],
                'roll_deg': math.degrees(roll), 'pitch_deg': math.degrees(pitch), 'imu': imu,
                'src_invalid_fraction': float((dm == 0).mean()), 'sky_fraction': float(sky.mean()),
                'sky_valid_fraction': float((dm[sky] > 0).mean()) if sky.any() else None,
                'sky_valid_lt': {str(T): float(((dm[sky] > 0) & (dm[sky] < T * 1000)).mean()) if sky.any() else None
                                 for T in (3, 5, 7, 10)}}
        proj = {}
        for a in ('meas', 'level', 'pitch'):
            st0 = S.state(H_ASSUMED, *att[a])
            con0 = S.contract(ground=False)
            proj[(a, 'all')] = S.project(S.frame(dm, rgb), st0, con0)
            proj[(a, 'nonsky')] = S.project(S.frame(dm, rgb, extra_invalid=sky), st0, con0)
            proj[(a, 'skyonly')] = S.project(S.frame(dm, rgb, extra_invalid=~sky), st0, con0)
        for cname, (a, gon, h, gm, ch) in CONFIGS.items():
            st = S.state(h, *att[a])
            con = S.contract(ground=gon, ground_margin=gm, ceiling_height=ch)
            # sky label per trained pixel: its min-valid sample came from a sky pixel (pre-filter)
            r_sky = proj[(a, 'skyonly')][0][0]
            r_non = proj[(a, 'nonsky')][0][0]
            sky_lab = r_sky < r_non
            for v in VARIANTS:
                d, bands = S.filtered_depth(proj[(a, v)], st, con)
                out = S.scan(d)
                records[f'{cname}|{v}|native'].append(out['native'])
                records[f'{cname}|{v}|sector'].append(out['sector'])
                if v == 'all':
                    col = d[:, native_u]                           # [234, 13]
                    rmin = col.argmin(axis=0)
                    diag[f'{cname}|native_min_row'].append(rmin)
                    diag[f'{cname}|native_min_is_sky'].append(sky_lab[rmin, native_u])
                    share = []
                    for b in range(NB):
                        vals = d[:, sector_cols[b]]
                        lab = sky_lab[:, sector_cols[b]]
                        kth = np.partition(vals.reshape(-1), 23)[23]
                        sel = vals <= kth
                        share.append(float(lab[sel].mean()))
                    diag[f'{cname}|sector_sky_share'].append(np.array(share))
                    if cname in ('G1.5', 'Gm0.5', 'Goff', 'L_G1.5'):
                        meta.setdefault('bands', {})[cname] = {
                            'ground_removed_valid': bands['ground']['removed_valid_pixels'],
                            'ceiling_removed_valid': bands['ceiling']['removed_valid_pixels'],
                            'trained_absent_fraction': float((d >= 20.0 - 1e-3).mean())}
        frames_meta.append(meta)
    print(scene, n, round(time.time() - t0, 1), flush=True)

arrays = {k.replace('|', '__'): np.array(v) for k, v in records.items()}
arrays.update({k.replace('|', '__'): np.array(v) for k, v in diag.items()})
arrays['bearings_deg'] = np.array(GEOM['bearings_deg'])
arrays['native_u'] = native_u
arrays['row_elev_deg'] = row_elev_deg
np.savez_compressed(S.OUT / 'frame_bins.npz', **arrays)
(S.OUT / 'frames.json').write_text(json.dumps({'info': info, 'geometry': GEOM, 'configs': CONFIGS,
                                               'frames': frames_meta}, indent=1, default=float))
print('done', time.time() - t0)
