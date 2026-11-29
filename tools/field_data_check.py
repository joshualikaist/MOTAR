"""Re-run the reproducible parts of the 2026-11-26 OAK-D field-data package (numpy only, no simulator, no GPU).

    python tools/field_data_check.py            # from the repository root; Python >= 3.8 with numpy
    python tools/field_data_check.py --json out.json

Checks (each PASS / FAIL, with counts; the script exits 1 on any FAIL):
  1. integrity   every file listed in field_data/oakd_2026-11-26/SHA256SUMS has that SHA-256, and every copied
                 vehicle-team file still matches the vehicle team's own VEHICLE_TEAM_SHA256SUMS line;
  2. masks       per scene, the invalid-pixel statistics in stats.json (frames, whole-frame and below-top-band
                 mean / median / p95, the per-row profile and the 9 x 13 grid) are recomputed from masks.npz;
  3. scan        the obstacle-scan summary (sky_scan_analysis.json) is recomputed by running the original
                 summarize.py on the recorded per-frame bins (frame_bins.npz, frames.json) and stop records.
                 Its one raw-frame section (q4_other.invalid_on_object_at_stops) needs raw_pairs.npz, which is not
                 published; that key is reported NOT_REPRODUCIBLE_WITHOUT_RAW and left out of the comparison.
Not reproducible from this package (they need the unpublished depth frames): the blob, depth-histogram and centre
statistics in stats.json, and frame_bins.npz itself (scripts/run_scan_analysis.py replays raw_pairs.npz through
the flight runtime).
"""
import argparse
import contextlib
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'field_data/oakd_2026-11-26'
RAW_KEY = ('q4_other', 'invalid_on_object_at_stops')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_integrity(pkg=PKG, root=ROOT):
    bad, n = [], 0
    for line in (pkg / 'SHA256SUMS').read_text().splitlines():
        digest, rel = line.split(None, 1)
        n += 1
        p = root / rel.strip()
        if not p.is_file() or sha(p) != digest:
            bad.append(rel.strip())
    team_n = 0
    for part in ('indoor_20261126', 'outdoor_20261126'):
        for line in (pkg / part / 'VEHICLE_TEAM_SHA256SUMS').read_text().splitlines():
            digest, rel = line.split(None, 1)
            rel = rel.strip()
            rel = rel[2:] if rel.startswith('./') else rel
            p = pkg / part / rel
            if p.is_file():
                team_n += 1
                if sha(p) != digest:
                    bad.append(f'{part}/{rel} (vehicle-team hash)')
    ok = not bad and n > 0 and team_n > 0
    return {'verdict': 'PASS' if ok else 'FAIL', 'files_listed': n, 'vehicle_team_files_matched': team_n,
            'mismatches': bad}


def _masks(path):
    z = np.load(path)
    width = int(z['width'])
    return np.unpackbits(z['masks'], axis=2)[:, :, :width].astype(bool)


def _close(a, b, tol):
    return bool(np.all(np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)) <= tol))


def check_scene(scene_dir):
    s = json.loads((scene_dir / 'stats.json').read_text())
    m = _masks(scene_dir / 'masks.npz')
    tb = int(s['top_band_rows'])
    whole = m.mean(axis=(1, 2))
    below = m[:, tb:, :].mean(axis=(1, 2))
    stat = lambda v: [v.mean(), np.median(v), np.percentile(v, 95)]
    rows = m.mean(axis=(0, 2))
    grid = [[m[:, r][:, :, c].mean() for c in np.array_split(np.arange(m.shape[2]), 13)]
            for r in np.array_split(np.arange(m.shape[1]), 9)]
    res = {
        'frames': s['frames'] == m.shape[0],
        'invalid_whole': _close(stat(whole), [s['invalid_whole'][k] for k in ('mean', 'median', 'p95')], 5.01e-5),
        'invalid_below_top_band': _close(stat(below), [s['invalid_below_top_band'][k] for k in ('mean', 'median', 'p95')],
                                         5.01e-5),
        'row_invalid_profile': _close(rows, s['row_invalid_profile'], 5.01e-4),
        'grid_invalid_9x13': _close(grid, s['grid_invalid_9x13'], 5.01e-4),
    }
    return res


def check_masks(pkg=PKG):
    scenes = sorted(p.parent for p in pkg.glob('*_20261126/*/masks.npz'))
    out = {p.parent.name + '/' + p.name: check_scene(p) for p in scenes}
    ok = bool(scenes) and all(all(v.values()) for v in out.values())
    return {'verdict': 'PASS' if ok else 'FAIL', 'scenes': len(scenes),
            'fields_checked_per_scene': 5, 'per_scene': out}


def _drop(tree, key):
    tree = json.loads(json.dumps(tree))
    node = tree
    for k in key[:-1]:
        node = node[k]
    node.pop(key[-1], None)
    return tree


def _diff(a, b, path='', out=None, tol=1e-12):
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f'{path}/{k} missing')
            else:
                _diff(a[k], b[k], f'{path}/{k}', out, tol)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f'{path} length {len(a)} != {len(b)}')
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                _diff(x, y, f'{path}[{i}]', out, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if (a != a) != (b != b) or (a == a and abs(a - b) > tol):     # NaN only equals NaN
            out.append(f'{path} {a} != {b}')
    elif a != b:
        out.append(f'{path} {a!r} != {b!r}')
    return out


def run_summarize(pkg=PKG):
    """Run the original summarize.py verbatim except for its two input paths, its output path and its raw section."""
    scan = pkg / 'outdoor_scan_analysis_20261127'
    src = (scan / 'scripts/summarize.py').read_text()
    subs = [
        ("OUT = Path('/home/fair/motar_tmp/outdoor_20261127')", 'OUT = Path(_FIELD_OUT)'),
        ("DATA = Path('/home/fair/motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor')",
         'DATA = Path(_FIELD_DATA)'),
        ("(OUT / 'sky_scan_analysis.json').write_text(json.dumps(res, indent=1))", '_FIELD_RESULT = res'),
    ]
    for old, new in subs:
        if src.count(old) != 1:
            raise RuntimeError(f'summarize.py changed; cannot patch: {old[:50]}')
        src = src.replace(old, new)
    start = src.index('# invalid pixels on the object at the stops')
    end = src.index('_FIELD_RESULT = res')
    src = src[:start] + src[end:]
    ns = {'_FIELD_OUT': str(scan), '_FIELD_DATA': str(pkg / 'outdoor_20261126'), '__name__': '__field_check__'}
    with contextlib.redirect_stdout(io.StringIO()):          # summarize.py prints a progress line
        exec(compile(src, str(scan / 'scripts/summarize.py'), 'exec'), ns)
    return json.loads(json.dumps(ns['_FIELD_RESULT']))


def check_scan(pkg=PKG):
    recorded = json.loads((pkg / 'outdoor_scan_analysis_20261127/sky_scan_analysis.json').read_text())
    rerun = run_summarize(pkg)
    diffs = _diff(_drop(rerun, RAW_KEY), _drop(recorded, RAW_KEY))
    n_leaves = sum(1 for _ in _leaves(_drop(recorded, RAW_KEY)))
    return {'verdict': 'PASS' if not diffs and n_leaves > 0 else 'FAIL', 'values_compared': n_leaves,
            'differences': diffs[:20], 'not_reproducible_without_raw': '/'.join(RAW_KEY)}


def _leaves(t):
    if isinstance(t, dict):
        for v in t.values():
            yield from _leaves(v)
    elif isinstance(t, list):
        for v in t:
            yield from _leaves(v)
    else:
        yield t


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--json', help='also write the report to this file')
    a = ap.parse_args(argv)
    report = {'package': str(PKG.relative_to(ROOT)), 'integrity': check_integrity(), 'masks': check_masks(),
              'scan': check_scan()}
    for k in ('integrity', 'masks', 'scan'):
        r = report[k]
        extra = {key: r[key] for key in r if key not in ('verdict', 'per_scene', 'differences', 'mismatches')}
        print(f"{k:9s} {r['verdict']}  {extra}")
        for item in (r.get('mismatches') or r.get('differences') or [])[:10]:
            print('   ', item)
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1) + '\n')
    return 0 if all(report[k]['verdict'] == 'PASS' for k in ('integrity', 'masks', 'scan')) else 1


if __name__ == '__main__':
    sys.exit(main())
