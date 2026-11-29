"""Cross-check: scan() output (real fuse) equals the direct formula on the same depth (native) and sector_values (k=24)."""
import sys
sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np, torch, scanlib as S
R, pm, per, c3, info = S.load()
g = S.bin_geometry(); u = np.array(g['native_u'])
bad = 0; n = 0
for scene in S.SCENES:
    sc = S.load_scene(scene)
    for i in range(0, len(sc['t_rel_s']), 5):
        rr, pp, _ = S.imu_attitude(scene, float(sc['t_rel_s'][i]))
        st = S.state(1.5, rr, pp); con = S.contract()
        d, _ = S.filtered_depth(S.project(S.frame(sc['depth_mm'][i], sc['rgb'][i]), st, con), st, con)
        out = S.scan(d)
        cm = d.min(axis=0)[u]; nat = np.clip(np.where(cm >= 10 - 1e-3, 12., cm), 0, 12)
        vals, _ = c3.sector_values(per, torch.from_numpy(d).reshape(1, 234, 312), 24)
        sv = vals[0].numpy(); sec = np.clip(np.where(sv >= 10 - 1e-3, 12., sv), 0, 12)
        n += 1; bad += int(not (np.allclose(nat, out['native'], atol=1e-5) and np.allclose(sec, out['sector'], atol=1e-5)))
print('frames', n, 'mismatches', bad)
