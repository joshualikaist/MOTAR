import sys, math
sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np, scanlib as S
R, pm, per, c3, info = S.load()
con = S.contract(ground=False)
v = (np.arange(234)-116.5)/con['camera']['fy']
for scene in S.SCENES:
    sc = S.load_scene(scene)
    hs=[]
    for i in range(0, len(sc['t_rel_s']), 3):
        rr, pp, _ = S.imu_attitude(scene, float(sc['t_rel_s'][i]))
        st = S.state(1.5, rr, pp)
        ranges, inv, nr, cos = S.project(S.frame(sc['depth_mm'][i], sc['rgb'][i]), st, con)
        r = ranges[0].astype(np.float64); valid = ~(inv[0]|nr[0])
        drop = r * (v[:, None]*cos)       # camera height minus hit height
        sel = valid[200:] ; d = drop[200:][sel]
        h, e = np.histogram(d, bins=np.arange(0.5, 2.5, 0.02))
        hs.append(round(float(e[h.argmax()]+0.01),2))
    print(scene, hs)
