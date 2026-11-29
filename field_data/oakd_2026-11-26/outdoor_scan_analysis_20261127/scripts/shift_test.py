"""Thin-object sub-bin test (EMULATED yaw): the taped trunk/pole stop frames are shifted horizontally by s source pixels
(s = -20..+20, ~ +-2.4 deg, about one 5-deg bin pitch = 41.5 px; new[:, x] = old[:, x - s], vacated columns invalid),
then replayed through the same runtime projection + floor filter + real fuse (native / sector k=24). A pure shift
approximates a small yaw (error < 0.1 px near the centre). For each shift: the bin whose bearing range contains the
shifted object centre, and the minimum over all bins the object overlaps.
  seen      : reading within max(0.3 m, 20 %) of the vehicle team's trunk depth (the object itself)
  not_far   : reading <= trunk depth + tolerance (the object or something nearer)
Writes shift_test.json."""
import json
import math
import sys

sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np
import scanlib as S

R, pm, per, c3, info = S.load()
G = S.bin_geometry()
BEAR = np.array(G['bearings_deg'])
SHIFTS = list(range(-20, 21))
OBJ = {'161121_treeA_approach': 'treeA', '161952_treeC_approach': 'treeC', '162213_pole_approach': 'pole'}
out = {'note': __doc__, 'shifts_px': SHIFTS, 'rows': []}
for scene, name in OBJ.items():
    sc = S.load_scene(scene)
    sa = json.loads((S.DATA / scene / 'stops_analysis.json').read_text())
    matched = {m['distance_m']: m['stop'] for m in sa['matched']}
    stops = {s['stop']: s for s in sa['stops']}
    for i, f in enumerate(sc['index']['frames']):
        if not f['label'].startswith('taped'):
            continue
        taped = float(f['label'].split()[1])
        st_ = stops[matched[taped]]
        c0, c1 = st_['trunk_cols']
        ref = float(st_['trunk_depth_m'])
        tol = max(0.3, 0.2 * ref)
        roll, pitch, _ = S.imu_attitude(scene, float(sc['t_rel_s'][i]))
        row = {'scene': scene, 'object': name, 'taped_m': taped, 'trunk_depth_m': ref, 'cols': [c0, c1],
               'width_px_624': c1 - c0 + 1, 'angular_width_deg': round(math.degrees((c1 - c0 + 1) / 473.8), 3)}
        for cfg, gm in (('G1.5', 0.10), ('Gm0.5', 0.50)):
            con = S.contract(ground=True, ground_margin=gm)
            st = S.state(1.5, roll, pitch)
            res = {'native': {'seen_centre_bin': 0, 'not_far_centre_bin': 0, 'seen_any_overlap_bin': 0},
                   'sector': {'seen_centre_bin': 0, 'not_far_centre_bin': 0, 'seen_any_overlap_bin': 0}}
            for s in SHIFTS:
                dm = np.zeros_like(sc['depth_mm'][i]); rgb = np.zeros_like(sc['rgb'][i])
                if s >= 0:
                    dm[:, s:] = sc['depth_mm'][i][:, :624 - s]; rgb[:, s:] = sc['rgb'][i][:, :624 - s]
                else:
                    dm[:, :s] = sc['depth_mm'][i][:, -s:]; rgb[:, :s] = sc['rgb'][i][:, -s:]
                d, _ = S.filtered_depth(S.project(S.frame(dm, rgb), st, con), st, con)
                o = S.scan(d)
                bear = lambda u: math.degrees(math.atan((309.5 - u) / 473.8))
                bc, bl, br = bear((c0 + c1) / 2 + s), bear(c0 + s - 0.5), bear(c1 + s + 0.5)
                cb = int(np.argmin(np.abs(BEAR - bc)))
                ov = [k for k in range(len(BEAR)) if BEAR[k] - 2.5 < bl and BEAR[k] + 2.5 > br]
                for scan in ('native', 'sector'):
                    v = o[scan]
                    res[scan]['seen_centre_bin'] += int(abs(v[cb] - ref) <= tol)
                    res[scan]['not_far_centre_bin'] += int(v[cb] <= ref + tol)
                    res[scan]['seen_any_overlap_bin'] += int(any(abs(v[k] - ref) <= tol for k in ov))
            n = len(SHIFTS)
            row[cfg] = {scan: {k: round(c / n, 4) for k, c in r.items()} for scan, r in res.items()}
        out['rows'].append(row)
        print(name, taped, row['G1.5'], row['Gm0.5'], flush=True)
for cfg in ('G1.5', 'Gm0.5'):
    for scan in ('native', 'sector'):
        out[f'mean_{cfg}_{scan}'] = {k: round(float(np.mean([r[cfg][scan][k] for r in out['rows']])), 4)
                                     for k in ('seen_centre_bin', 'not_far_centre_bin', 'seen_any_overlap_bin')}
(S.OUT / 'shift_test.json').write_text(json.dumps(out, indent=1))
print({k: v for k, v in out.items() if k.startswith('mean_')})
