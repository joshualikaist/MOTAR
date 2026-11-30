"""The vNext design page (docs/status/vnext-design.html) and its number record.

(a) the committed page is byte-identical to a rebuild from docs/status/data/vnext_design_2026-11-30.json;
(b) every value of the record equals its source (code defaults read with ast, committed JSON/CSV records recomputed
    with numpy, quoted lines of committed prose records, derived arithmetic; an external SITL record where present);
(c) every number shown on the page comes from the record, and the page makes no flight or state-of-the-art claim.
Each check has a negative control that must fail on a tampered copy.
"""
import ast
import copy
import csv
import hashlib
import html
import importlib.util
import json
import re
import subprocess
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/status/data/vnext_design_2026-11-30.json'
PAGE = ROOT / 'docs/status/vnext-design.html'
SITE = ROOT / 'docs/status'
MINUS = '−'


def load_generator():
    spec = importlib.util.spec_from_file_location('_vnext_design_page_builder',
                                                  ROOT / 'tools/build_vnext_design_page.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fmt(x, dec, thousands=False):
    s = f'{abs(x):,.{dec}f}' if thousands else f'{abs(x):.{dec}f}'
    return (MINUS if x < 0 and float(s.replace(',', '')) != 0 else '') + s


def norm(text):
    return re.sub(r'\s+', ' ', text.replace(MINUS, '-'))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def py_default(path, cls, field=None, function=None, arg=None, call=None):
    """Default of a dataclass field or an __init__ argument, read with ast (nothing is imported)."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == cls):
            continue
        for st in node.body:
            if field and isinstance(st, ast.AnnAssign) and getattr(st.target, 'id', None) == field:
                return ast.literal_eval(st.value)
            if function and isinstance(st, ast.FunctionDef) and st.name == function:
                names = [a.arg for a in st.args.args]
                defaults = st.args.defaults
                d = defaults[names.index(arg) - (len(names) - len(defaults))]
                if call:
                    if not (isinstance(d, ast.Call) and getattr(d.func, 'attr', None) == call.split('.')[-1]):
                        raise KeyError(f'{arg} default is not a {call} call')
                    return ast.literal_eval(d.args[0])
                return ast.literal_eval(d)
    raise KeyError(f'{path}: {cls}.{field or function + ":" + arg} not found')


def json_key(path, key):
    d = json.loads(Path(path).expanduser().read_text(encoding='utf-8'))
    for k in key.split('.'):
        d = d[k]
    return d


def close(a, b):
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))


def expected_display(rec):
    v = rec['value']
    if isinstance(v, str):
        return v
    dec = rec['decimals']
    if isinstance(v, list):
        return rec['join'].join(fmt(x, dec) for x in v)
    return fmt(v, dec, thousands=rec.get('thousands', False))


def git_file_at(commit, path):
    r = subprocess.run(['git', 'show', f'{commit}:{path}'], cwd=ROOT, capture_output=True)
    return r.stdout.decode('utf-8') if r.returncode == 0 else None


def resolve(src, values, errors, key):
    """Value of one source; appends to errors on any mismatch it can see by itself. None = skipped (optional)."""
    kind = src['kind']
    path = ROOT / src['path'] if 'path' in src and kind != 'external_json' else None
    if src.get('optional') and kind == 'py_default':
        try:
            return py_default(path, src['class'], src.get('field'), src.get('function'), src.get('arg'),
                              src.get('call'))
        except (OSError, KeyError, ValueError):
            return None
    if path is not None and 'sha256' in src and sha256(path) != src['sha256']:
        errors.append(f'{key}: sha256 of {src["path"]} changed')
    if kind == 'py_default':
        return py_default(path, src['class'], src.get('field'), src.get('function'), src.get('arg'), src.get('call'))
    if kind == 'json':
        return json_key(path, src['key'])
    if kind in ('csv_percentile', 'csv_count'):
        with path.open(newline='') as fh:
            col = np.array([float(r[src['column']]) for r in csv.DictReader(fh) if r[src['column']] != ''])
        return int(col.size) if kind == 'csv_count' else float(np.percentile(col, src['q']))
    if kind == 'regex':
        return re.search(src['regex'], path.read_text(encoding='utf-8')).group(1)
    if kind == 'text':
        if norm(src['quote']) not in norm(path.read_text(encoding='utf-8')):
            errors.append(f'{key}: quote not found in {src["path"]}')
        old = git_file_at(src['base_commit'], src['path'])
        if old is not None:
            lines = old.split('\n')
            i = src['line_at_base'] - 1
            if norm(src['quote']) not in norm(' '.join(lines[i:i + 3])) or src['quote'].split()[0] not in lines[i]:
                errors.append(f'{key}: quote is not at line {src["line_at_base"]} of {src["path"]}@{src["base_commit"]}')
        m = re.search(src['regex'], src['quote'])
        return float(m.group(1).replace(',', ''))
    if kind == 'derived':
        a = [values[k]['value'] for k in src['of']]
        if src['op'] == 'mul_each':
            return [x * a[1] for x in a[0]]
        if src['op'] == 'mul':
            return a[0] * a[1]
        if src['op'] == 'add':
            return a[0] + a[1]
        if src['op'] == 'keepout':
            return (a[0] + a[1]) / a[2]
        raise KeyError(src['op'])
    if kind == 'external_json':
        p = Path(src['path']).expanduser()
        if not p.is_file():
            return None                                  # outside the repository: checked only where present
        if sha256(p) != src['sha256']:
            errors.append(f'{key}: external record {src["path"]} changed')
        return json_key(p, src['key']) * src.get('scale', 1.0)
    raise KeyError(kind)


def verify_record(rec, root=ROOT):
    """All mismatches between the record and its sources (empty list = consistent)."""
    errors = []
    values = rec['values']
    for key, r in values.items():
        try:
            if r['display'] != expected_display(r):
                errors.append(f'{key}: display {r["display"]!r} != {expected_display(r)!r}')
            src_val = resolve(r['source'], values, errors, key)
            if isinstance(src_val, tuple):
                src_val = list(src_val)
            if not close(r['value'], src_val):
                errors.append(f'{key}: value {r["value"]!r} != source {src_val!r}')
            for alt in r.get('also', []):
                v = resolve(alt, values, errors, key)
                if v is None:
                    continue
                if alt['kind'] in ('derived', 'external_json'):
                    if fmt(v, r['decimals']) != r['display']:
                        errors.append(f'{key}: {alt["kind"]} cross-check gives {fmt(v, r["decimals"])}')
                elif not close(r['value'], v):
                    errors.append(f'{key}: cross-check {alt["path"]} gives {v!r}')
        except (OSError, KeyError, ValueError, IndexError, AttributeError) as exc:
            errors.append(f'{key}: {type(exc).__name__}: {exc}')
    return errors


IDENTIFIERS = [r'D-\d{4}-\d{2}-\d{2}-\d+', r'\d{4}-\d{2}-\d{2}', r'§\s?\d+(?:\.\d+)*[A-Z]?',
               r'\b[XSRC]\d+(?:b|-F)?\b', r'\bp(?:50|95)\b', r'\b95 % CI\b', r'\bPX4\b', r'\bEKF2\b',
               r'\b[23]-?D\b', r'\bROS 1\b', r'\bFigure \d\b', r'\b[123] · (?=Perception|World model|Safety filter)',
               r'\bsmoke \d\b', r'\bstage \d\b', r'\(v\d\)']
NUMBER = re.compile(r'\d+(?:[.,]\d+)*')


def visible_text(page):
    t = re.sub(r'<style>.*?</style>', ' ', page, flags=re.S)
    t = re.sub(r'<code>.*?</code>', ' ', t, flags=re.S)
    t = re.sub(r'<p class="eyebrow">.*?</p>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', ' ', t)
    return html.unescape(t)


def stray_numbers(page, rec):
    allowed = set()
    for r in rec['values'].values():
        allowed.update(NUMBER.findall(r['display']))
    text = visible_text(page)
    for pat in IDENTIFIERS:
        text = re.sub(pat, ' ', text)
    tokens = NUMBER.findall(text)
    return [t for t in tokens if t not in allowed], len(tokens)


FORBIDDEN = [r'state of the art', r'state-of-the-art result', r'\bsota\b', r'outperform', r'flew autonomously',
             r'flight-validated', r'flight validated', r'real-flight success', r'successful (?:real )?flight',
             r'flight test passed', r'guarantees? safety', r'guaranteed safe', r'provably safe', r'best-in-class']
REQUIRED = ['no real-flight claim', 'no state-of-the-art claim', 'not_run', 'schematic', 'not a flight',
            'not a result']


def claim_errors(page):
    low = visible_text(page).lower()
    errs = [f'forbidden: {p}' for p in FORBIDDEN if re.search(p, low)]
    errs += [f'missing: {p}' for p in REQUIRED if p not in low]
    return errs


NAV = re.compile(r'<nav aria-label="Primary">\s*(.*?)\s*</nav>', re.S)


class VnextDesignPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_generator()
        cls.rec = json.loads(DATA.read_text(encoding='utf-8'))
        cls.page = PAGE.read_text(encoding='utf-8')

    # (a) -------------------------------------------------------------------------------------------------------------
    def test_page_matches_rebuild(self):
        text, figs = self.gen.build()
        self.assertEqual(text, self.page, 'rebuild with: python tools/build_vnext_design_page.py')
        self.assertEqual(set(figs), {'mission', 'perception', 'world', 'safety'})
        for fig in figs.values():
            svg = fig.svg()
            self.assertIn(svg, self.page)
            self.assertIn('role="img"', svg)
            desc = re.search(r'<desc id="[^"]+">(.*?)</desc>', svg).group(1)
            self.assertGreaterEqual(len(desc), 15)
            self.assertTrue(NUMBER.search(desc), 'figure desc carries the key numbers')

    def test_layout_lint_refuses_overflow(self):
        f = self.gen.Fig('t', 100, 'title', 'description of a test figure')
        f.text(0, 0, 'fits', 20, maxw=200)
        with self.assertRaises(self.gen.LayoutError):
            f.text(0, 0, 'this sentence is far too long for a fifty-unit box', 20, maxw=50)

    # (b) -------------------------------------------------------------------------------------------------------------
    def test_record_values_equal_their_sources(self):
        self.assertEqual(verify_record(self.rec), [])
        kinds = {r['source']['kind'] for r in self.rec['values'].values()}
        self.assertTrue({'py_default', 'json', 'csv_percentile', 'csv_count', 'regex', 'text', 'derived'} <= kinds)

    def test_key_sources_explicitly(self):
        v = self.rec['values']
        intr = json.loads((ROOT / v['intrinsics_fx']['source']['path']).read_text())['K_setting_D_624x468']
        for k in ('fx', 'fy', 'cx', 'cy'):
            self.assertEqual(v['intrinsics_' + k]['display'], f'{intr[k]:.2f}')
        with (ROOT / v['latency_p50_ms']['source']['path']).open(newline='') as fh:
            lat = np.array([float(r['latency_to_result_ms']) for r in csv.DictReader(fh)
                            if r['latency_to_result_ms'] != ''])
        self.assertEqual(v['latency_p50_ms']['display'], f'{np.percentile(lat, 50):.1f}')
        self.assertEqual(v['latency_p95_ms']['display'], f'{np.percentile(lat, 95):.1f}')
        self.assertEqual(v['latency_steps']['value'], lat.size)
        gw = ROOT / 'ros1/motar_vnext_ros/scripts/cmd_gateway.py'
        self.assertEqual(py_default(gw, 'GatewayCore', function='__init__', arg='vxy_max'), v['gw_vxy_max_mps']['value'])
        self.assertEqual(py_default(gw, 'GatewayCore', function='__init__', arg='vz_max'), v['gw_vz_max_mps']['value'])
        self.assertEqual(py_default(gw, 'GatewayCore', function='__init__', arg='stale_s'), v['gw_stale_s']['value'])
        self.assertEqual(py_default(gw, 'GatewayCore', function='__init__', arg='yaw_rate_max', call='math.radians'),
                         v['gw_yaw_rate_max_dps']['value'])
        out = ROOT / 'motar_vnext/outcome_reward.py'
        for key, field in (('outcome_contact_r_m', 'contact_r_m'), ('outcome_success_r_m', 'success_r_m'),
                           ('outcome_safe_miss_r_m', 'safe_miss_r_m'), ('outcome_hold_s', 'hold_s')):
            self.assertEqual(py_default(out, 'OutcomeConfig', field), v[key]['value'])
        self.assertEqual(py_default(out, 'RewardConfig', 'd_star_m'), v['stop_target_d_star_m']['value'])
        lm = ROOT / 'motar_vnext/local_map.py'
        self.assertEqual(list(py_default(lm, 'MapConfig', 'dims')), v['map_dims']['value'])
        self.assertEqual(py_default(lm, 'MapConfig', 'tau_trust_s'), v['map_stale_s']['value'])

    def test_field_data_hashes_match_the_package_manifest(self):
        sums = (ROOT / 'field_data/jetson_reply_2026-11-30/SHA256SUMS').read_text()
        checked = 0
        for r in self.rec['values'].values():
            src = r['source']
            if src.get('path', '').startswith('field_data/jetson_reply_2026-11-30/') and 'sha256' in src:
                name = src['path'].split('jetson_reply_2026-11-30/')[1]
                self.assertRegex(sums, re.escape(src['sha256']) + r'\s+\*?(?:\./)?' + re.escape(name))
                checked += 1
        self.assertGreaterEqual(checked, 8)

    def test_record_check_rejects_tampering(self):
        for key, field, new in (('intrinsics_fx', 'value', 473.9), ('latency_p95_ms', 'display', '185.3'),
                                ('gw_yaw_rate_max_dps', 'value', 60.0), ('map_dims', 'value', [64, 64, 16]),
                                ('box_width_ref_m', 'value', 0.28), ('sitl_hover_after_s', 'display', '0.3'),
                                ('filter_inflation_m', 'value', 0.35), ('dev_ffr_fs60_e1_pct', 'value', 1.2)):
            bad = copy.deepcopy(self.rec)
            bad['values'][key][field] = new
            self.assertTrue(any(e.startswith(key + ':') for e in verify_record(bad)), key)
        bad = copy.deepcopy(self.rec)
        bad['values']['box_width_ref_m']['source']['quote'] = 'W_ref = 0.28 m'
        self.assertTrue(verify_record(bad))

    # (c) -------------------------------------------------------------------------------------------------------------
    def test_every_number_on_the_page_comes_from_the_record(self):
        stray, n_tokens = stray_numbers(self.page, self.rec)
        self.assertEqual(stray, [])
        self.assertGreater(n_tokens, 80)
        injected = self.page.replace('Status and next steps.', 'Status and next steps, 42.7 % done.')
        self.assertIn('42.7', stray_numbers(injected, self.rec)[0])
        shifted = self.page.replace(self.rec['values']['latency_p95_ms']['display'], '185.9', 1)
        self.assertIn('185.9', stray_numbers(shifted, self.rec)[0])

    def test_no_flight_or_state_of_the_art_claim(self):
        self.assertEqual(claim_errors(self.page), [])
        self.assertTrue(claim_errors(self.page.replace('Status and next steps.', 'State of the art results.')))
        self.assertTrue(claim_errors(self.page.replace('No real-flight claim', 'Real-flight success')))
        self.assertTrue(claim_errors(self.page.replace('NOT_RUN', 'DONE')))

    def test_navigation_is_the_same_on_every_page(self):
        navs = {}
        for name in ('index.html', 'figures.html', 'evidence.html', 'field-2026-11-26.html', 'vnext-design.html'):
            navs[name] = re.sub(r'\s+', '', NAV.search((SITE / name).read_text(encoding='utf-8')).group(1))
        self.assertEqual(len(set(navs.values())), 1, navs)
        self.assertIn('<ahref="vnext-design.html">vNextdesign</a>', navs['index.html'])

    def test_local_links_resolve(self):
        hrefs = re.findall(r'href="([^"#?]+)(?:[#?][^"]*)?"', self.page)
        local = [h for h in hrefs if not re.match(r'[a-z]+:', h)]
        self.assertGreater(len(local), 10)
        for h in local:
            self.assertTrue((SITE / h).resolve().is_file(), h)


if __name__ == '__main__':
    unittest.main()
