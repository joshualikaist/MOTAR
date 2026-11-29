"""Geometric companion of shift_test.py (level camera): share of the 41 shifts at which at least one native sampled
trained column (S2b-FT camera_u) falls inside the shifted object's source columns. Adds 'geometric_native_hit_share'
to every row of shift_test.json."""
import json, math
import numpy as np
P = '/home/fair/motar_tmp/outdoor_20261127/shift_test.json'
d = json.load(open(P))
U = [16, 39, 62, 86, 109, 132, 155, 179, 202, 225, 249, 272, 295]          # native camera_u (frames.json geometry)
fx_t = 312 / (2 * math.tan(math.radians(66.7 / 2)))
src = [309.5 - 473.8 * ((155.5 - u) / fx_t) for u in U]                     # level: tan(bearing) = (cx_t - u)/fx_t
for r in d['rows']:
    c0, c1 = r['cols']
    hits = [any(c0 + s - 0.5 <= x <= c1 + s + 0.5 for x in src) for s in d['shifts_px']]
    r['geometric_native_hit_share'] = round(float(np.mean(hits)), 4)
    print(r['object'], r['taped_m'], r['width_px_624'], r['geometric_native_hit_share'])
d['native_columns_in_source_px'] = [round(x, 2) for x in src]
json.dump(d, open(P, 'w'), indent=1)
