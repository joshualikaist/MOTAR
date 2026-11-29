"""Sign/consistency check of the accelerometer attitude: in the level-projected image a flat ground should give the same
camera height (drop = range * sin(depression)) in the left and right thirds (roll) and in upper and lower ground rows
(pitch). Compares |left-right| and |upper-lower| for level vs measured attitude, frames with a ground estimate."""
import sys, json, math
sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np, scanlib as S
R, pm, per, c3, info = S.load()
con = S.contract(ground=False)
v = (np.arange(234) - 116.5) / con['camera']['fy']
def med_drop(r, ok, cos, rows, cols):
    d = (r * v[:, None] * cos)[rows][:, cols]; m = ok[rows][:, cols] & (d > 0.6) & (d < 2.2)
    return float(np.median(d[m])) if m.sum() > 200 else None
NAMES = ('level', 'meas', 'roll_negated', 'pitch_only', 'roll_only', 'pitch_negated')
res = {n: {'lr': [], 'ud': []} for n in NAMES}
for scene in S.SCENES:
    sc = S.load_scene(scene)
    for i in range(len(sc['t_rel_s'])):
        rr, pp, _ = S.imu_attitude(scene, float(sc['t_rel_s'][i]))
        vals = {}
        for name, att in (('level', (0, 0)), ('meas', (rr, pp)), ('roll_negated', (-rr, pp)), ('pitch_only', (0, pp)), ('roll_only', (rr, 0)), ('pitch_negated', (rr, -pp))):
            rng, inv, nr, cos = S.project(S.frame(sc['depth_mm'][i], sc['rgb'][i]), S.state(1.5, *att), con)
            r = rng[0].astype(float); ok = ~(inv[0] | nr[0])
            L = med_drop(r, ok, cos, slice(175, 234), slice(0, 104)); Rr = med_drop(r, ok, cos, slice(175, 234), slice(208, 312))
            U = med_drop(r, ok, cos, slice(175, 200), slice(52, 260)); D = med_drop(r, ok, cos, slice(209, 234), slice(52, 260))
            vals[name] = (L, Rr, U, D)
        if all(x is not None for n in NAMES for x in vals[n]):
            for name in NAMES:
                L, Rr, U, D = vals[name]
                res[name]['lr'].append(abs(L - Rr)); res[name]['ud'].append(abs(U - D))
out = {k: {'frames': len(v['lr']), 'median_abs_left_minus_right_m': round(float(np.median(v['lr'])), 4),
           'median_abs_upper_minus_lower_m': round(float(np.median(v['ud'])), 4)} for k, v in res.items()}
for n in NAMES[1:]:
    out[n + '_better_lr_share_vs_level'] = round(float(np.mean(np.array(res[n]['lr']) < np.array(res['level']['lr']))), 4)
    out[n + '_better_ud_share_vs_level'] = round(float(np.mean(np.array(res[n]['ud']) < np.array(res['level']['ud']))), 4)
out['meas_better_lr_share'] = round(float(np.mean(np.array(res['meas']['lr']) < np.array(res['level']['lr']))), 4)
out['meas_better_ud_share'] = round(float(np.mean(np.array(res['meas']['ud']) < np.array(res['level']['ud']))), 4)
print(json.dumps(out)); (S.OUT / 'attitude_check.json').write_text(json.dumps(out, indent=1))
