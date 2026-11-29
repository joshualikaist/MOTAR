import sys, time, math
sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np, scanlib as S
R, pm, per, c3, info = S.load()
print(info)
g = S.bin_geometry(); print(g['bearings_deg'], g['native_u'], [len(c) for c in g['sector_columns']])
sc = S.load_scene('161121_treeA_approach')
i = 10
con = S.contract()
t=time.time()
for att in [(0,0), S.imu_attitude('161121_treeA_approach', float(sc['t_rel_s'][i]))[:2]]:
    st = S.state(1.5, *att)
    pr = S.project(S.frame(sc['depth_mm'][i], sc['rgb'][i]), st, con)
    d, bands = S.filtered_depth(pr, st, con)
    print(np.degrees(att), bands['ground']['removed_valid_pixels'])
    out = S.scan(d)
    print(np.round(out['native'],2)); print(np.round(out['sector'],2))
print(time.time()-t)
