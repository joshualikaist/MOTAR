"""frame_bins.npz + frames.json + the data package -> sky_scan_analysis.json (all numbers in REPORT.md come from it).
Pure numpy; run with python -I -B."""
import json
import math
from pathlib import Path

import numpy as np

OUT = Path('/home/fair/motar_tmp/outdoor_20261127')
DATA = Path('/home/fair/motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor')
Z = np.load(OUT / 'frame_bins.npz')
F = json.loads((OUT / 'frames.json').read_text())
frames = F['frames']
scenes = sorted(set(f['scene'] for f in frames), key=[f['scene'] for f in frames].index)
scene_of = np.array([f['scene'] for f in frames])
BEAR = Z['bearings_deg']
NB = len(BEAR)
TS = (3, 5, 7)
SRC = {'fx': 473.8, 'cx': 309.5}
ELEV = Z['row_elev_deg']


def A(cfg, var, scan):
    return Z[f'{cfg}__{var}__{scan}']


def r4(x):
    return None if x is None else round(float(x), 4)


def rate(mask, sel=None):
    m = mask if sel is None else mask[sel]
    return r4(m.mean()) if m.size else None


def sky_block(cfg, sel=None):
    """Per threshold, native vs sector: frame-bin rates of near / sky phantom / non-sky near, frames with >=1 phantom."""
    out = {}
    for scan in ('native', 'sector'):
        va, vn = A(cfg, 'all', scan), A(cfg, 'nonsky', scan)
        if sel is not None:
            va, vn = va[sel], vn[sel]
        blk = {'frames': int(va.shape[0]), 'frame_bins': int(va.size)}
        for T in TS:
            near = va < T
            ph = near & (vn >= T)
            real = vn < T
            d = {'near_rate': r4(near.mean()), 'sky_phantom_rate': r4(ph.mean()),
                 'nonsky_near_rate': r4(real.mean()),
                 'sky_phantom_share_of_near': r4(ph.sum() / max(1, near.sum())),
                 'frames_with_sky_phantom': int(ph.any(axis=1).sum()),
                 'frames_with_sky_phantom_rate': r4(ph.any(axis=1).mean()),
                 'sky_phantom_count': int(ph.sum()), 'near_count': int(near.sum())}
            if ph.any():
                d['sky_phantom_value_median_m'] = r4(np.median(va[ph]))
            if scan == 'native':
                isky = Z[f'{cfg}__native_min_is_sky'] if sel is None else Z[f'{cfg}__native_min_is_sky'][sel]
                d['near_with_sky_min_pixel_rate'] = r4((near & isky).mean())
            else:
                share = Z[f'{cfg}__sector_sky_share'] if sel is None else Z[f'{cfg}__sector_sky_share'][sel]
                d['near_with_majority_sky_k_nearest_rate'] = r4((near & (share >= 0.5)).mean())
            blk[f'T{T}'] = d
        out[scan] = blk
    return out


res = {'meta': {
    'info': F['info'], 'geometry': F['geometry'], 'configs': {k: dict(zip(
        ('attitude', 'ground_enabled', 'assumed_camera_height_m', 'ground_margin_m', 'ceiling_height_m'), v))
        for k, v in F['configs'].items()},
    'frames_total': len(frames), 'frames_per_scene': {s: int((scene_of == s).sum()) for s in scenes},
    'definitions': {
        'value': 'bin range after the real _fuse_static_and_extract_obstacles (camera_no_return_to_lidar_range: column '
                 'value >= 10 m -> 12 m no-return), 13 in-FOV 5-deg bins, bearings +30..-30 deg (left..right)',
        'native': 'S2b-FT: min over all 234 rows of ONE trained column camera_u per bin',
        'sector': 'S3-W rule 2: 24th-smallest over every pixel of the 20-28 columns whose bearing lies in the bin',
        'all/nonsky': 'nonsky = the same frame with sky_mask_heuristic pixels flagged invalid before projection',
        'near_rate': 'share of frame-bins with value < T (all pixels)',
        'sky_phantom_rate': 'share of frame-bins with value < T that are >= T once sky pixels are invalid '
                            '(the near reading exists only because of sky pixels)',
        'nonsky_near_rate': 'share of frame-bins < T without sky pixels (real objects, ground, other non-sky)',
        'near_with_sky_min_pixel_rate': 'native: near and the column-minimum trained pixel took its value from a sky pixel',
        'near_with_majority_sky_k_nearest_rate': 'sector: near and >= 50 % of the pixels at or below the 24th value are '
                                                 'sky-sourced'}}}

res['meta']['runtime_path'] = [
    'CameraPolicyRuntime.preprocess -> _preprocess_cams2 (CAM-S2 contract; the outdoor profile is refused for CAM-S2)',
    'project_rgbd_min_valid (v2): depth 0 / z<MinZ 0.315 -> sensor-invalid, z>MaxZ 20 -> no-return; valid samples '
    'rotated by the estimator roll/pitch (yaw removed) into the level 312x234 trained camera (fx 237.04, cx 155.5); '
    'each trained pixel = MIN optical z over valid samples landing on it, stored as ray range z/cos',
    'remove_floor_and_ceiling: floor ON by default (margin 0.10 m; valid returns with hit_z < margin -> no-return; '
    'needs the operator estimator-height assertion); ceiling OFF by default, optional physical ceiling '
    '(--ceiling-height-m) removes valid returns with hit_z > height - 0.10; invalid_plane_rule OFF',
    'no sky rule, no blob_near, no 40x24 coarse render on real depth (open item P1-3); every pixel without a valid '
    'return -> perception.max_camera_range 20 m',
    'perception._fuse_static_and_extract_obstacles: column min over 234 rows; camera_no_return_to_lidar_range maps '
    'column values >= camera_obstacle_max_range 10 m to the 12 m no-return; 13 bins read one column each (native); '
    'S3-W replaces each bin by the 24th-smallest over its 20-28 columns (navrl_cams3 rule 2)',
    'tools/camera_policy_runtime.py has no cams3 hook: S3-W flight path NOT_IMPLEMENTED in the runtime (analysis '
    'installs navrl_cams3.install_sector on the same perception)']
res['meta']['emulated'] = [
    'contract dict hand-built with the CAM-S2 formulas (no receipt/checkpoint): camera 312x234 66.7x52.6 deg, '
    'translation [0.08,0,0.03], MinZ 0.315, MaxZ 20; ground/ceiling blocks per config',
    'estimator_height assertion bound to a local note (estimator_height_assumption.txt): camera height ASSUMED 1.5 m '
    '(vehicle team ESTIMATE, not taped) unless the config says otherwise',
    'state: yaw 0, roll/pitch from the mean PX4 accelerometer over +-0.5 s (no bias/mount calibration)',
    'frame: depth_mm/1000 as optical z, invalid = depth 0, camera_to_body = identity (level mount), mount = trained '
    'translation, intrinsics fx=fy=473.8 cx 309.5 cy 246.7',
    '_preprocess_cams2 absent -> 20 m (3 lines) repeated in scanlib.filtered_depth',
    'perception built like CameraPolicyRuntime.__init__ from the S2b-FT receipt flight environment (no checkpoint); '
    'fuse called directly with target_pixels all False (the real drone is not carved: no red detection)',
    'sky = vehicle-team sky_mask_heuristic (bright+blue in the upper half); nonsky variant flags it invalid',
    'shift_test: sub-bin yaw emulated by a horizontal image shift']
res['meta']['visual_check'] = ('phantom_examples.png, 6 native T5 phantoms (Gm0.5) [VISUAL]: 1 on the stadium roof '
    'that the sky heuristic labels sky (structure is far, 4.54 m reading is false anyway), 4 among thin branches '
    'against bright sky (stereo spill from branches or branch returns; not separable), 1 in sun glare beside the treeC '
    'trunk. The sky label is a heuristic, so "sky phantom" = near value from pixels the heuristic calls sky.')

# ------------------------------------------------------------------ Q1 sky phantoms
q1 = {'note': 'G1.5 = contract-default floor filter at the ESTIMATED 1.5 m (ceiling off, CAM-S2 default); Gm0.5 = '
              'floor filter margin 0.5 m (ground-suppressed reference so that grass does not mask sky phantoms); '
              'C3.0/C2.5 = physical ceiling filter (--ceiling-height-m) at 3.0/2.5 m with the 1.5 m camera height'}
for cfg in ('G1.5', 'Gm0.5', 'Goff', 'G1.5_C3.0', 'G1.5_C2.5', 'Gm0.5_C3.0', 'Gm0.5_C2.5'):
    q1[cfg] = {'overall': sky_block(cfg), 'per_scene': {s: sky_block(cfg, scene_of == s) for s in scenes}}
# where the native sky phantoms come from: elevation of the column-minimum pixel and its range
for cfg in ('Gm0.5', 'G1.5'):
    va, vn = A(cfg, 'all', 'native'), A(cfg, 'nonsky', 'native')
    rows = Z[f'{cfg}__native_min_row']
    ph = (va < 7) & (vn >= 7)
    el = ELEV[rows[ph]]
    q1[f'{cfg}_native_phantom_T7_min_pixel'] = {
        'count': int(ph.sum()), 'elevation_deg_percentiles': {p: r4(np.percentile(el, p)) for p in (5, 25, 50, 75, 95)}
        if ph.any() else None,
        'range_m_percentiles': {p: r4(np.percentile(va[ph], p)) for p in (5, 25, 50, 75, 95)} if ph.any() else None,
        'height_above_camera_m_percentiles': {p: r4(np.percentile(va[ph] * np.sin(np.radians(el)), p))
                                              for p in (5, 25, 50, 75, 95)} if ph.any() else None}
# phantom character: what the bin reads without sky (adjacent real object = stereo edge spill, or nothing)
for cfg in ('Gm0.5', 'G1.5'):
    for scan in ('native', 'sector'):
        for T in (5, 7):
            va, vn = A(cfg, 'all', scan), A(cfg, 'nonsky', scan)
            ph = (va < T) & (vn >= T)
            q1[f'{cfg}_{scan}_T{T}_phantom_character'] = {
                'count': int(ph.sum()),
                'nonsky_within_1m_of_T_share': r4(((vn < T + 1) & ph).sum() / max(1, ph.sum())),
                'nonsky_no_return_share': r4(((vn >= 12 - 1e-6) & ph).sum() / max(1, ph.sum())),
                'nonsky_value_median_m': r4(np.median(vn[ph])) if ph.any() else None,
                'phantom_value_median_m': r4(np.median(va[ph])) if ph.any() else None}
# ceiling effect on phantoms (same ground setting): how many T-phantoms survive
ceil = {}
for g in ('G1.5', 'Gm0.5'):
    for c in ('C3.0', 'C2.5'):
        for scan in ('native', 'sector'):
            for T in TS:
                base = q1[g]['overall'][scan][f'T{T}']
                withc = q1[f'{g}_{c}']['overall'][scan][f'T{T}']
                ceil[f'{g}_{c}_{scan}_T{T}'] = {'phantoms_ceiling_off': base['sky_phantom_count'],
                                                 'phantoms_ceiling_on': withc['sky_phantom_count'],
                                                 'nonsky_near_rate_off': base['nonsky_near_rate'],
                                                 'nonsky_near_rate_on': withc['nonsky_near_rate']}
q1['ceiling_effect'] = ceil
# raw sky statistics on these frames
skyv = [f['sky_valid_fraction'] for f in frames if f['sky_valid_fraction'] is not None]
q1['raw_sky_pixels'] = {'frames_with_sky': len(skyv), 'sky_fraction_median': r4(np.median([f['sky_fraction'] for f in frames])),
                        'sky_valid_fraction_median': r4(np.median(skyv)),
                        'sky_valid_lt_m_median_share': {T: r4(np.median([f['sky_valid_lt'][T] for f in frames
                                                                         if f['sky_valid_lt'][T] is not None]))
                                                        for T in ('3', '5', '7', '10')}}
res['q1_sky'] = q1

# ------------------------------------------------------------------ Q2 objects at taped stops
boxes = json.loads((DATA / 'drone_stop_frames/drone_boxes_measured.json').read_text())
rows_q2 = []
for scene in scenes:
    sa = json.loads((DATA / scene / 'stops_analysis.json').read_text())
    matched = {m['distance_m']: m for m in sa.get('matched', [])}
    stops = {s['stop']: s for s in sa['stops']}
    idx = [k for k, f in enumerate(frames) if f['scene'] == scene and f['label'].startswith('taped')]
    for k in idx:
        f = frames[k]
        taped = float(f['label'].split()[1])
        m = matched.get(taped)
        stop = m['stop'] if m else None
        st = stops.get(stop)
        in_stop = bool(st and st['t_s'][0] <= f['t_rel_s'] <= st['t_s'][1])
        if 'drone' in scene:
            b = boxes.get('%s_stop%02d' % (scene, stop))
            if b is None:
                continue
            x, y, w, h = b['box_xywh_624']
            c0, c1 = x, x + w - 1
            obj, ref_depth = 'drone (box %s, %s)' % (b['box_xywh_624'], b['box_quality']), b['depth_median_in_box_m']
        else:
            c0, c1 = st['trunk_cols']
            obj = {'161121_treeA_approach': 'treeA trunk ~0.27 m', '161952_treeC_approach': 'treeC trunk ~0.32 m',
                   '162213_pole_approach': 'pole ~0.47 m'}[scene]
            ref_depth = st['trunk_depth_m']
        bear = lambda u: math.degrees(math.atan((SRC['cx'] - u) / SRC['fx']))
        bc, bl, br = bear((c0 + c1) / 2), bear(c0 - 0.5), bear(c1 + 0.5)
        b_centre = int(np.argmin(np.abs(BEAR - bc)))
        overl = [int(i) for i in range(NB) if (BEAR[i] - 2.5 < bl) and (BEAR[i] + 2.5 > br)]
        tol = max(0.3, 0.2 * taped)
        def cls(v):
            if v >= 10.0 - 1e-6:
                return 'missed_no_return'
            if v > taped + tol:
                return 'too_far'
            if v < taped - tol:
                return 'too_near'
            return 'ok'
        row = {'scene': scene, 'frame_index': f['i'], 't_rel_s': f['t_rel_s'], 'taped_m': taped, 'stop': stop,
               'frame_inside_stop_interval': in_stop, 'object': obj, 'object_src_cols': [c0, c1],
               'object_ref_depth_m (vehicle team)': ref_depth, 'object_bearing_deg': r4(bc),
               'object_bearing_span_deg': [r4(bl), r4(br)], 'bin_bearing_deg': r4(BEAR[b_centre]),
               'bins_overlapping_object_deg': [r4(BEAR[i]) for i in overl], 'tolerance_m': tol,
               'roll_deg': r4(f['roll_deg']), 'pitch_deg': r4(f['pitch_deg'])}
        for cfg in ('G1.5', 'Gm0.5', 'Goff', 'L_G1.5', 'L_Gm0.5', 'P_Gm0.5'):
            for scan in ('native', 'sector'):
                v = float(A(cfg, 'all', scan)[k][b_centre])
                vn = float(A(cfg, 'nonsky', scan)[k][b_centre])
                row[f'{cfg}_{scan}'] = {'value_m': r4(v), 'nonsky_value_m': r4(vn), 'class': cls(v),
                                        'min_over_overlapping_bins_m': r4(min(A(cfg, 'all', scan)[k][i] for i in overl))
                                        if overl else None}
            row[f'{cfg}_native']['min_pixel_elev_deg'] = r4(ELEV[Z[f'{cfg}__native_min_row'][k][b_centre]])
        rows_q2.append(row)
res['q2_stops'] = {'note': 'class vs taped: ok if |v - taped| <= max(0.3 m, 20 %); too_near/too_far beyond; '
                           'missed_no_return if the bin reads the 12 m no-return (column value >= 10 m). Drone boxes '
                           'come from drone_stop_frames (other frames of the same stop). treeB has no taped distance '
                           '(NOT_MEASURED).', 'rows': rows_q2}
# per-scan summary
summ = {}
for cfg in ('G1.5', 'Gm0.5', 'Goff', 'L_G1.5', 'L_Gm0.5', 'P_Gm0.5'):
    for scan in ('native', 'sector'):
        c = [r[f'{cfg}_{scan}']['class'] for r in rows_q2]
        summ[f'{cfg}_{scan}'] = {k: c.count(k) for k in ('ok', 'too_near', 'too_far', 'missed_no_return')}
res['q2_stops']['class_counts'] = summ
res['q2_stops']['subbin_shift_test'] = json.loads((OUT / 'shift_test.json').read_text())

# ------------------------------------------------------------------ Q3 attitude
q3 = {'per_scene': {}}
for s in scenes:
    ff = [f for f in frames if f['scene'] == s]
    r = np.array([f['roll_deg'] for f in ff]); p = np.array([f['pitch_deg'] for f in ff])
    q3['per_scene'][s] = {'roll_deg_median': r4(np.median(r)), 'roll_abs_max': r4(np.abs(r).max()),
                          'pitch_deg_median': r4(np.median(p)), 'pitch_abs_max': r4(np.abs(p).max()),
                          'roll_p5_p95': [r4(np.percentile(r, 5)), r4(np.percentile(r, 95))],
                          'pitch_p5_p95': [r4(np.percentile(p, 5)), r4(np.percentile(p, 95))],
                          'acc_norm_std_median': r4(np.median([f['imu']['acc_norm_std'] for f in ff]))}
allr = np.array([f['roll_deg'] for f in frames]); allp = np.array([f['pitch_deg'] for f in frames])
tilt = np.degrees(np.arccos(np.cos(np.radians(allr)) * np.cos(np.radians(allp))))
q3['overall'] = {'roll_median': r4(np.median(allr)), 'pitch_median': r4(np.median(allp)),
                 'tilt_deg_percentiles': {p: r4(np.percentile(tilt, p)) for p in (50, 90, 95, 100)},
                 'frames_tilt_gt_3deg': int((tilt > 3).sum()), 'frames_tilt_gt_5deg': int((tilt > 5).sum()),
                 'frames_tilt_gt_10deg': int((tilt > 10).sum()),
                 'note': 'attitude = mean PX4 accelerometer (body FLU) over +-0.5 s; no accelerometer-bias or '
                         'camera-to-FC mount calibration; walking adds linear acceleration'}
cmp_ = {}
for lv, ms in (('L_G1.5', 'G1.5'), ('L_Gm0.5', 'Gm0.5'), ('L_Goff', 'Goff'), ('L_Gm0.5_C3.0', 'Gm0.5_C3.0'),
               ('P_G1.5', 'G1.5'), ('P_Gm0.5', 'Gm0.5'), ('P_Goff', 'Goff')):
    for scan in ('native', 'sector'):
        a, b = A(ms, 'all', scan), A(lv, 'all', scan)
        d = np.abs(a - b)
        e = {'frac_bins_absdiff_gt_0.5m': r4((d > 0.5).mean()), 'frac_bins_absdiff_gt_1m': r4((d > 1).mean()),
             'median_absdiff_m': r4(np.median(d))}
        for T in TS:
            e[f'T{T}_near_rate_measured'] = r4((a < T).mean())
            e[f'T{T}_near_rate_level'] = r4((b < T).mean())
            e[f'T{T}_near_disagree_rate'] = r4(((a < T) != (b < T)).mean())
            pa = (a < T) & (A(ms, 'nonsky', scan) >= T)
            pb = (b < T) & (A(lv, 'nonsky', scan) >= T)
            e[f'T{T}_sky_phantom_measured'] = int(pa.sum())
            e[f'T{T}_sky_phantom_level'] = int(pb.sum())
        cmp_[f'{ms}_vs_{lv}_{scan}'] = e
q3['measured_vs_level_or_pitch_only'] = cmp_
q3['note_compare'] = 'L_* = level (roll = pitch = 0); P_* = measured pitch with roll 0'
q3['ground_flatness_check'] = json.loads((OUT / 'attitude_check.json').read_text())
res['q3_attitude'] = q3

# ------------------------------------------------------------------ Q4 ground, backlight, invalid blobs
q4 = {}
gs = {}
for cfg in ('Goff', 'G1.3', 'G1.4', 'G1.5', 'G1.6', 'G1.7', 'Gm0.5'):
    gs[cfg] = {}
    for scan in ('native', 'sector'):
        v, ref = A(cfg, 'nonsky', scan), A('Gm0.5', 'nonsky', scan)
        e = {}
        for T in TS:
            e[f'T{T}_nonsky_near_rate'] = r4((v < T).mean())
            e[f'T{T}_near_not_in_Gm0.5_rate'] = r4(((v < T) & (ref >= T)).mean())
            e[f'T{T}_frames_all13_bins_near'] = int((v < T).all(axis=1).sum())
        gs[cfg][scan] = e
q4['ground_filter_sweep'] = {'note': 'nonsky variant (sky removed) so only ground/objects remain; '
                                     '"near_not_in_Gm0.5" = near only because the floor filter (assumed height, '
                                     'margin 0.1 m) kept low ground returns that the 0.5 m margin removes', 'by_config': gs}
# per-scene ground-caused near at G1.5
q4['ground_G1.5_per_scene'] = {}
for s in scenes:
    sel = scene_of == s
    e = {}
    for scan in ('native', 'sector'):
        v, ref = A('G1.5', 'nonsky', scan)[sel], A('Gm0.5', 'nonsky', scan)[sel]
        for T in TS:
            e[f'{scan}_T{T}_ground_caused_rate'] = r4(((v < T) & (ref >= T)).mean())
    q4['ground_G1.5_per_scene'][s] = e
# min-pixel elevation of native near readings at G1.5 (all pixels)
rows = Z['G1.5__native_min_row']; va = A('G1.5', 'all', 'native')
q4['G1.5_native_near_T5_min_pixel_below_minus15deg_rate'] = r4((ELEV[rows[va < 5]] < -15).mean())
# backlight / invalid: per scene
bl = {}
for s in scenes:
    sel = scene_of == s
    ff = [f for f in frames if f['scene'] == s]
    e = {'src_invalid_fraction_median': r4(np.median([f['src_invalid_fraction'] for f in ff])),
         'trained_absent_fraction_median_G1.5': r4(np.median([f['bands']['G1.5']['trained_absent_fraction'] for f in ff])),
         'sky_valid_fraction_median': r4(np.median([f['sky_valid_fraction'] for f in ff if f['sky_valid_fraction'] is not None]))}
    for cfg in ('G1.5', 'Gm0.5'):
        for scan in ('native', 'sector'):
            e[f'{cfg}_{scan}_no_return_bin_rate'] = r4((A(cfg, 'all', scan)[sel] >= 12 - 1e-6).mean())
    bl[s] = e
q4['per_scene_invalid_and_no_return'] = bl
res['q4_other'] = q4

# invalid pixels on the object at the stops (source pixels): straight from the raw depth
inv_obj = []
for r in rows_q2:
    z = np.load(DATA / r['scene'] / 'raw_pairs.npz')
    dm = z['depth_mm'][r['frame_index']]
    c0, c1 = r['object_src_cols']
    band = dm[147:347, c0:c1 + 1]                     # +-100 rows around the optical centre row (cy 246.7)
    inv_obj.append({'scene': r['scene'], 'taped_m': r['taped_m'], 'object_cols': [c0, c1],
                    'invalid_fraction_in_object_band': r4((band == 0).mean()),
                    'columns_fully_invalid_in_band': int((band == 0).all(axis=0).sum()),
                    'columns': int(band.shape[1])})
res['q4_other']['invalid_on_object_at_stops'] = inv_obj

(OUT / 'sky_scan_analysis.json').write_text(json.dumps(res, indent=1))
print('written', len(rows_q2), 'stop rows')
