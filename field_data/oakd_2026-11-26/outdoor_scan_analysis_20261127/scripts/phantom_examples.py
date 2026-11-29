"""Visual check: up to 6 frames with a native T5 sky phantom (Gm0.5): RGB with the sky mask outline, the phantom
column (native camera_u mapped to the source, level approximation) and its column-minimum pixel. -> phantom_examples.png"""
import json, sys
sys.path.insert(0, '/home/fair/motar_tmp/outdoor_20261127')
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import scanlib as S
Z = np.load(S.OUT / 'frame_bins.npz'); F = json.loads((S.OUT / 'frames.json').read_text())['frames']
va, vn = Z['Gm0.5__all__native'], Z['Gm0.5__nonsky__native']; rows = Z['Gm0.5__native_min_row']; U = Z['native_u']
ph = (va < 5) & (vn >= 5)
picks = []
for k in np.flatnonzero(ph.any(axis=1)):
    if len([p for p in picks if F[p[0]]['scene'] == F[k]['scene']]) < 2:
        picks.append((k, int(np.flatnonzero(ph[k])[0])))
picks = picks[:6]
fig, axs = plt.subplots(2, 3, figsize=(15, 8)); cache = {}
for ax, (k, b) in zip(axs.flat, picks):
    f = F[k]; sc = cache.setdefault(f['scene'], S.load_scene(f['scene']))
    rgb, sky, dm = sc['rgb'][f['i']], sc['sky'][f['i']], sc['depth_mm'][f['i']]
    ax.imshow(rgb); ax.contour(sky, levels=[0.5], colors='cyan', linewidths=0.6)
    us = 309.5 + (U[b] - 155.5) * 473.8 / (312 / (2 * np.tan(np.radians(66.7 / 2))))
    vs = 246.7 + (rows[k, b] - 116.5) * 473.8 / (234 / (2 * np.tan(np.radians(52.6 / 2))))
    ax.axvline(us, color='yellow', lw=0.8); ax.plot([us], [vs], 'r+', ms=14, mew=2)
    ax.set_title('%s i=%d bin %+.0f deg: %.2f m (no sky: %.1f)' % (f['scene'][7:], f['i'], Z['bearings_deg'][b], va[k, b], vn[k, b]), fontsize=8)
    ax.axis('off')
plt.tight_layout(); plt.savefig(S.OUT / 'phantom_examples.png', dpi=80)
print([(F[k]['scene'], F[k]['i'], b) for k, b in picks])
