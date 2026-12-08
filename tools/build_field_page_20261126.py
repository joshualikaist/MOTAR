"""Generate docs/status/field-2026-11-26.html from the committed field-data records (no hand-typed numbers).

    python tools/build_field_page_20261126.py           # write the page
    python tools/build_field_page_20261126.py --check   # exit 1 if the committed page differs from the records

Sources: field_data/oakd_2026-11-26/*/<scene>/stats.json, outdoor_20261126/scene_descriptions.json and the outdoor
display strings of docs/status/data/camonly-status.json (themselves bound to sky_scan_analysis.json by
tools/build_camonly_public_status.py and tests/test_camonly_public_status.py).
"""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'field_data/oakd_2026-11-26'
PAGE = ROOT / 'docs/status/field-2026-11-26.html'
STATUS = ROOT / 'docs/status/data/camonly-status.json'
ASSETS_REL = '../assets/field_2026-11-26'
REPO = 'https://github.com/joshualikaist/MOTAR'
TREE = REPO + '/tree/main/field_data/oakd_2026-11-26'
INDOOR_LABELS = {'044318_rotate': 'rotation in place', '050447_walk': 'walk out and back',
                 '050939_wall': 'textureless grey wall', '051922_poles': 'poles', '052033_floor': 'floor',
                 '052146_target': 'target drone'}


def pct(x):
    return f'{100.0 * x:.1f} %'


def scene_rows(part):
    rows = []
    desc = {}
    if part == 'outdoor':
        d = json.loads((PKG / 'outdoor_20261126/scene_descriptions.json').read_text())
        desc = {s['scene']: s.get('motion') or '' for s in d['scenes']}
    for stats in sorted((PKG / f'{part}_20261126').glob('*/stats.json')):
        s = json.loads(stats.read_text())
        scene = s['scene']
        label = INDOOR_LABELS[scene] if part == 'indoor' else desc[scene]
        rows.append({'scene': scene, 'label': label, 'frames': s['frames'], 'duration_s': s['duration_s'],
                     'whole_median': s['invalid_whole']['median'], 'whole_p95': s['invalid_whole']['p95'],
                     'below_median': s['invalid_below_top_band']['median'], 'top_rows': s['top_band_rows']})
    return rows


def table(rows):
    body = ''.join(
        f'<tr><td><code>{html.escape(r["scene"])}</code></td><td>{html.escape(r["label"])}</td>'
        f'<td class="num">{r["frames"]}</td><td class="num">{r["duration_s"]:.1f}</td>'
        f'<td class="num">{pct(r["whole_median"])}</td><td class="num">{pct(r["whole_p95"])}</td>'
        f'<td class="num">{pct(r["below_median"])}</td></tr>' for r in rows)
    return ('<div class="table-scroll"><table><thead><tr><th>Scene</th><th>Motion / content</th><th>Frames</th>'
            '<th>Seconds</th><th>Invalid, median</th><th>Invalid, p95</th><th>Invalid below top band, median</th>'
            '</tr></thead><tbody>' + body + '</tbody></table></div>')


def figures(rows):
    out = []
    for r in rows:
        src = f'{ASSETS_REL}/{r["scene"]}_depth_invalid.png'
        out.append(f'<figure class="field-figure"><img src="{src}" loading="lazy" width="560" height="672" '
                   f'alt="Depth and invalid-pixel panels of three sampled frames from scene {r["scene"]}">'
                   f'<figcaption><code>{r["scene"]}</code> · {r["frames"]} frames. Left: depth; right: invalid '
                   f'pixels (black).</figcaption></figure>')
    return '<div class="field-grid">' + ''.join(out) + '</div>'


def build():
    indoor, outdoor = scene_rows('indoor'), scene_rows('outdoor')
    disp = json.loads(STATUS.read_text())['display']
    excluded = json.loads((PKG / 'EXCLUDED.json').read_text())
    n_files = len((PKG / 'SHA256SUMS').read_text().splitlines())
    top_rows = sorted({r['top_rows'] for r in indoor + outdoor})
    style = ('<style>.field-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px}'
             '.field-figure{margin:0;background:#fff;border:1px solid #dedad2;padding:8px}'
             '.field-figure img{width:100%;height:auto;display:block}.field-figure figcaption{font-size:13px;'
             'margin-top:6px}td.num{text-align:right;font-variant-numeric:tabular-nums}'
             'pre.run{background:#fff;border:1px solid #dedad2;padding:12px;overflow-x:auto;font-size:14px}'
             '.limitation{border-left:3px solid #4a4a4f;background:#fff;padding:10px 14px;font-size:15px;margin:18px 0}</style>')
    body = f'''<main id="main" class="page"><header class="evidence-hero"><p class="eyebrow">MOTAR / Field data</p>
<h1>Hand-held OAK-D recordings,<br>26 November 2026.</h1>
<p>The vehicle team carried the vehicle's forward OAK-D camera by hand through {len(indoor)} indoor and {len(outdoor)} outdoor
scenes and analysed the depth on the Jetson. We replayed the outdoor depth through the camera-only flight runtime's
obstacle scan. The camera was hand-held: no policy ran and the vehicle did not fly in these recordings.</p></header>
<section class="chapter" id="scenes"><div class="chapter-head"><p class="eyebrow">01 / Scenes</p><div><h2>How much depth is missing.</h2>
<p>Invalid = the sensor returned no depth (0). Each value is a per-frame share of the 624 × 468 depth image; the
median and 95th percentile are over the frames of a scene. The top band ({', '.join(map(str, top_rows))} rows) is
invalid by construction of the aligned depth and is excluded in the last column.</p></div></div>
<h3>Indoor</h3>{table(indoor)}<h3>Outdoor</h3>{table(outdoor)}
<p class="minor-note">Source: <code>stats.json</code> per scene (vehicle team). Recomputed from the published
invalid masks by <code>tools/field_data_check.py</code>.</p></section>
<section class="chapter" id="frames"><div class="chapter-head"><p class="eyebrow">02 / Sample frames</p><div><h2>Depth and invalid pixels.</h2>
<p>Three sampled frames per scene, as drawn by the vehicle team. The colour photographs of the original figures are
removed because they show people and an identifiable site.</p></div></div>
<h3>Indoor</h3>{figures(indoor)}<h3>Outdoor</h3>{figures(outdoor)}</section>
<section class="chapter" id="scan"><div class="chapter-head"><p class="eyebrow">03 / Obstacle scan</p><div><h2>The flight runtime's obstacle scan, replayed offline.</h2>
<p>Offline replay (27 November) of the outdoor depth through the camera runtime's projection and both obstacle scans
(native and the S3-W sector rule), over {disp['outdoor_frame_bins']} frame-bins.</p></div></div>
<div class="table-scroll"><table><thead><tr><th>Reading</th><th>Native scan</th><th>Sector scan (S3-W)</th></tr></thead><tbody>
<tr><td>Frame-bins read below 5 m only because of the ground (floor filter at an assumed 1.5 m camera height)</td><td class="num">{disp['outdoor_ground_1p5']}</td><td class="num">{disp['outdoor_ground_1p5_sector']}</td></tr>
<tr><td>Same, assumed height 1.3–1.7 m (native)</td><td class="num" colspan="2">{disp['outdoor_ground_range']}</td></tr>
<tr><td>Sky false-near returns nearer than 5 m (heuristic sky mask, default floor filter)</td><td class="num">{disp['outdoor_sky_phantom']}</td><td class="num">{disp['outdoor_sky_phantom_sector']}</td></tr>
</tbody></table></div>
<div class="limitation"><p>Hand-held, not flown. The camera height (about 1.5 m) is an estimate, attitude is from the accelerometer, and the
sky mask is a heuristic. Policy output, true height, roll offset and any closed-loop effect are NOT_MEASURED.
Full numbers: <a href="{TREE}/outdoor_scan_analysis_20261127">sky_scan_analysis.json and REPORT.md</a>.</p></div></section>
<section class="chapter" id="run"><div class="chapter-head"><p class="eyebrow">04 / Run it yourself</p><div><h2>Re-run the checks.</h2>
<p>Python 3.8 or newer with numpy. About five seconds on a laptop. In a browser:
<a href="https://codespaces.new/joshualikaist/MOTAR">open the repository in GitHub Codespaces</a> and run the same commands in its terminal.</p></div></div>
<pre class="run"><code>git clone --depth 1 {REPO}.git
cd MOTAR
pip install numpy
python tools/field_data_check.py</code></pre>
<p>It checks three things and prints PASS or FAIL for each: the SHA-256 of all {n_files} files; the per-scene invalid
statistics recomputed from the masks; and the obstacle-scan summary recomputed by the original
<code>summarize.py</code> from the recorded per-frame bins. One section of that summary needs the raw depth frames and
is reported as not reproducible.</p>
<p><a href="{TREE}">Browse the data on GitHub</a> · <a href="{TREE}/README.md">package README</a></p>
<div class="limitation"><p>Not published ({len(excluded)} files, listed with SHA-256 in
<a href="{TREE}/EXCLUDED.json">EXCLUDED.json</a>): sampled raw RGB-D frames, the drone-stop photographs, PX4 flight
logs and colour photographs. They stay with the research team.</p></div></section>
</main>'''
    nav = ('<a href="index.html"><span lang="en">Overview</span><span lang="ko">개요</span></a>'
           '<a href="vnext-design.html"><span lang="en">vNext design</span><span lang="ko">vNext 설계</span></a>'
           '<a href="field-2026-11-26.html"><span lang="en">Field data</span><span lang="ko">현장 데이터</span></a>'
           '<a href="archive-2026-12-09.html"><span lang="en">Policy F</span><span lang="ko">Policy F</span></a>'
           '<a href="figures.html"><span lang="en">Figures</span><span lang="ko">그림</span></a>'
           '<a href="evidence.html"><span lang="en">Evidence</span><span lang="ko">근거</span></a>')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="MOTAR field data: hand-held OAK-D depth recordings of 26 November 2026, their invalid-depth statistics and an offline obstacle-scan replay, with a script to re-run the checks.">
<meta name="theme-color" content="#f9faf9"><title>MOTAR · Field data</title>
<link rel="stylesheet" href="publication.css?v=20261022-redesign">{style}</head>
<body class="evidence-page"><a class="skip-link" href="#main">Skip to content</a>
<header class="masthead"><div class="nav-inner"><a class="wordmark" href="index.html">MOTAR</a><nav aria-label="Primary">{nav}</nav></div></header>
{body}
<footer class="footer"><p>MOTAR · Field data · generated by tools/build_field_page_20261126.py</p></footer></body></html>
'''


def main(argv):
    text = build()
    if '--check' in argv:
        if not PAGE.exists() or PAGE.read_text() != text:
            print('FAIL: docs/status/field-2026-11-26.html differs from the records; rebuild it')
            return 1
        print('PASS: field page matches its records')
        return 0
    PAGE.write_text(text)
    print('PASS: wrote', PAGE.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
