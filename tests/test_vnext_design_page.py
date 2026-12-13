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
    return sub_key(d, key)


def sub_key(d, key):
    for k in key.split('.'):
        d = d[k]
    return d


def py_constant(path, name, index):
    """Element of a module-level constant (tuple or list), read with ast."""
    for st in ast.parse(Path(path).read_text(encoding='utf-8')).body:
        if isinstance(st, ast.Assign) and getattr(st.targets[0], 'id', None) == name:
            return ast.literal_eval(st.value)[index]
    raise KeyError(f'{path}: {name} not found')


def close(a, b):
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))


def expected_display(rec):
    v = rec['value']
    if isinstance(v, bool):
        return 'on' if v else 'off'
    if isinstance(v, str):
        return v
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return rec['join'].join(v)
    dec, scale = rec['decimals'], rec.get('scale', 1.0)
    if isinstance(v, list):
        return rec['join'].join(fmt(x * scale, dec) for x in v)
    return fmt(v * scale, dec, thousands=rec.get('thousands', False))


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
    if kind == 'json_common':
        d = json_key(path, src['key'])
        names = [k for k in d if k.startswith(src['prefix'])]
        vals = {json.dumps(sub_key(d[k], src['sub'])) for k in names}
        if len(names) != src['n'] or len(vals) != 1:
            errors.append(f'{key}: {len(names)} entries / {len(vals)} distinct values under {src["key"]}')
        return json.loads(sorted(vals)[0])
    if kind == 'json_count':
        d = json_key(path, src['key'])
        names = [k for k in d if k.startswith(src['prefix'])]
        if any(d[k] != src['require'] for k in names):
            errors.append(f'{key}: not every {src["prefix"]}* entry is {src["require"]}')
        return len(names)
    if kind == 'json_sum':
        d = json_key(path, src['key'])
        if len(d) != src['n']:
            errors.append(f'{key}: {len(d)} entries under {src["key"]}, record says {src["n"]}')
        return sum(sub_key(x, src['sub']) for x in d.values())
    if kind == 'py_constant':
        return py_constant(path, src['name'], src['index'])
    if kind in ('csv_percentile', 'csv_count'):
        with path.open(newline='') as fh:
            col = np.array([float(r[src['column']]) for r in csv.DictReader(fh) if r[src['column']] != ''])
        return int(col.size) if kind == 'csv_count' else float(np.percentile(col, src['q']))
    if kind == 'regex':
        raw = re.search(src['regex'], path.read_text(encoding='utf-8')).group(1)
        return int(raw) if raw.isdigit() else raw
    if kind == 'text':
        texts = [path]
        if src['path'] == 'WORKLOG.md':
            texts += sorted((ROOT / 'docs/worklog').glob('WORKLOG_*.md'))
        if not any(norm(src['quote']) in norm(p.read_text(encoding='utf-8')) for p in texts):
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
        if src['op'] == 'floordiv_pair':
            return [a[0] // a[2], a[1] // a[2]]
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
                    if fmt(v * r.get('scale', 1.0), r['decimals']) != r['display']:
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
REQUIRED = ['no real-flight claim', 'no state-of-the-art claim', 'not_run', 'not a flight',
            'not a gate', 'pass_with_limits', 'not a collision bound', 'both controls failed the check']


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
        self.assertEqual(self.gen.build(), self.page, 'rebuild with: python tools/build_vnext_design_page.py')
        plots = re.findall(r'<figure id="([^"]+)" aria-labelledby="fig-\1">(.*?)</figure>', self.page, re.S)
        self.assertEqual([key for key, _ in plots], ['mission', 'perception', 'world-model', 'safety-filter'])
        for key, body in plots:
            self.assertIn(f'id="fig-{key}"', body)
            self.assertGreater(body.count('lang="en"'), 1)
            self.assertEqual(body.count('lang="en"'), body.count('lang="ko"'))

    def test_episode_marks_match_record(self):
        rows = re.findall(r'<div class="dots"[^>]*>(.*?)</div><b>(.*?)</b>', self.page)
        keys = [('stage_a_event_episodes', 'stage_a_episodes'),
                ('ctrl_unknown_events', 'ctrl_episodes'), ('ctrl_fs60_events', 'ctrl_episodes')]
        self.assertEqual(len(rows), len(keys))
        for (dots, label), (events, total) in zip(rows, keys):
            n, count = [self.rec['values']['x1_' + key]['value'] for key in (total, events)]
            self.assertEqual(dots.count('</i>'), n)
            self.assertEqual(dots.count('class="event"'), count)
            self.assertEqual(label, f'{count} / {n}')
        self.assertIn('<b>' + self.rec['values']['x1_stage_a_share_upper_pct']['display'] + '%</b>', self.page)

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
                           ('outcome_safe_miss_r_m', 'safe_miss_r_m'), ('outcome_hold_s', 'hold_s'),
                           ('outcome_safe_miss_max_closing_mps', 'safe_miss_max_closing_mps')):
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
                                ('filter_inflation_m', 'value', 0.35), ('x1_stage_a_points', 'value', 14845),
                                ('x1_ctrl_fs60_pct', 'display', '0.90'), ('x1_status', 'value', 'PASS'),
                                ('x1_stage_b_label', 'value', 'HANDLING_NOT_NEEDED'),
                                ('bench_success_r6', 'value', 10), ('bench_deadlock_r4', 'display', '0.40'),
                                ('r6_hard_m', 'value', 0.20), ('recover_enable', 'value', True),
                                ('x1_res_d8_px', 'value', [78, 59]), ('x1_recommended', 'value', ['Mb_d4', 'Mc_d8'])):
            bad = copy.deepcopy(self.rec)
            bad['values'][key][field] = new
            self.assertTrue(any(e.startswith(key + ':') for e in verify_record(bad)), key)
        bad = copy.deepcopy(self.rec)
        bad['values']['box_width_ref_m']['source']['quote'] = 'W_ref = 0.28 m'
        self.assertTrue(verify_record(bad))

    def test_worklog_quotes_also_resolve_in_the_monthly_files(self):
        src = {'kind': 'text', 'path': 'WORKLOG.md', 'base_commit': 'c946b2d', 'line_at_base': 28281,
               'quote': 'gateway sent -88.0 deg/s mean (cap 90)', 'regex': r'sent (-?[\d.]+) deg'}
        errors = []
        self.assertEqual(resolve(src, {}, errors, 'k'), -88.0)
        self.assertEqual(errors, [])
        resolve(dict(src, quote='gateway sent -89.0 deg/s mean (cap 90)'), {}, errors, 'k')
        self.assertIn('k: quote not found in WORKLOG.md', errors)

    def test_x1_sealed_values_from_the_reading_and_summary(self):
        v = self.rec['values']
        ev = ROOT / 'docs/evidence/vnext_2026-11-30'
        reading = json.loads((ev / 'x1_sealed_61001/reading_amendment2.json').read_text())
        summary = json.loads((ev / 'x1_sealed_61001/summary.json').read_text())
        self.assertEqual(reading['source'], 'docs/evidence/vnext_2026-11-30/x1_sealed_61001/summary.json')
        self.assertEqual(reading['validity'], 'VALID')
        self.assertEqual(v['x1_stage_b_label']['value'], reading['stage_b']['label'])
        self.assertNotIn('HANDLING_NOT_NEEDED', self.page)          # the superseded raw label is not shown
        self.assertEqual(v['x1_recommended']['value'], reading['stage_a']['recommended'])
        stage_a = {k: c for k, c in summary['cells'].items() if k.startswith('A_')}
        self.assertEqual(len(stage_a), v['x1_stage_a_cells']['value'])
        for c in stage_a.values():
            self.assertEqual((c['num_1m'], c['den_1m'], c['primary_1m']['event_episodes'],
                              c['primary_1m']['n_episodes'], c['primary_1m']['verdict']),
                             (0, v['x1_stage_a_points']['value'], 0, v['x1_stage_a_episodes']['value'],
                              'PASS_NO_EVENT'))
        for name, key in (('CONTROL_unknown_free', 'x1_ctrl_unknown'), ('CONTROL_free_sphere_060', 'x1_ctrl_fs60')):
            ctrl = reading['controls'][name]
            self.assertEqual(ctrl['verdict'], 'FAIL')
            self.assertEqual(v[key + '_events']['value'], ctrl['event_episodes'])
            self.assertEqual(v[key + '_pct']['display'], f'{100 * ctrl["mean"]:.{v[key + "_pct"]["decimals"]}f}')
        self.assertIn(f'**Verdict: {v["x1_status"]["value"]}.**',
                      (ev / '09_x1_result_addendum_r1.md').read_text())
        self.assertEqual(f'{100 * stage_a["A_Mb_tau10_d8"]["primary_1m"]["episode_share_upper95"]:.1f}',
                         v['x1_stage_a_share_upper_pct']['display'])
        self.assertEqual(summary['run_config']['config']['r_primary_m'], v['x1_primary_r_m']['value'])
        self.assertEqual(v['x1_res_d8_px']['display'], '\u00d7'.join(['78 ', ' 58']))

    def test_filter_v2_bench_copy_and_constants(self):
        v = self.rec['values']
        copy_path = ROOT / 'docs/evidence/vnext_2026-11-30/filter_v2_dev/compare_summary_final.json'
        digest = sha256(copy_path)
        self.assertTrue(digest.startswith('065a1c91'), digest)
        self.assertEqual(v['bench_success_r6']['source']['sha256'], digest)
        original = Path('~/motar_tmp/vnext_20261130/filter_v2/compare_summary_final.json').expanduser()
        if original.is_file():                                          # outside the repository: only where present
            self.assertEqual(sha256(original), digest)
        arms = json.loads(copy_path.read_text())['arms']
        self.assertEqual(arms['R4_base']['outcomes']['success'], v['bench_success_r4']['value'])
        self.assertEqual(arms['R6fs060_noD']['outcomes']['success'], v['bench_success_r6']['value'])
        self.assertEqual(arms['R6orc_noD']['outcomes']['success'], v['bench_success_oracle']['value'])
        self.assertEqual(f'{arms["R4_base"]["no_feasible_ge50_episode_share"]:.2f}', v['bench_deadlock_r4']['display'])
        self.assertEqual(f'{arms["R6fs060_noD"]["no_feasible_ge50_episode_share"]:.2f}',
                         v['bench_deadlock_r6']['display'])
        self.assertTrue(all(a['outcomes']['crash'] == 0 and a['outcomes']['contact'] == 0 for a in arms.values()))
        self.assertEqual({a['episodes'] for a in arms.values()}, {v['bench_episodes']['value']})
        filt = ROOT / 'motar_vnext/safety_filter.py'
        for key, field in (('r6_hard_m', 'hard_r_m'), ('r6_soft_m', 'soft_r_m'),
                           ('r6_escape_vmax_mps', 'escape_vmax_mps'), ('r6_occ_hold_s', 'occ_hold_s'),
                           ('filter_code_default_level', 'level')):
            self.assertEqual(py_default(filt, 'FilterConfig', field), v[key]['value'], key)
        plan = ROOT / 'motar_vnext/planner_a.py'
        for key, field in (('recover_after_s', 'recover_after_s'), ('recover_max_s', 'recover_max_s'),
                           ('recover_enable', 'recover_enable')):
            self.assertEqual(py_default(plan, 'PlannerConfig', field), v[key]['value'], key)
        self.assertIn('exploratory comparison was not a gate', self.page)

    # (c) -------------------------------------------------------------------------------------------------------------
    def test_every_number_on_the_page_comes_from_the_record(self):
        stray, n_tokens = stray_numbers(self.page, self.rec)
        self.assertEqual(stray, [])
        self.assertGreaterEqual(n_tokens, 10)
        injected = self.page.replace('Evidence by status', 'Status and next steps, 42.7 % done.')
        self.assertIn('42.7', stray_numbers(injected, self.rec)[0])
        shifted = self.page.replace(self.rec['values']['x1_stage_a_share_upper_pct']['display'], '185.9', 1)
        self.assertIn('185.9', stray_numbers(shifted, self.rec)[0])

    def test_no_flight_or_state_of_the_art_claim(self):
        self.assertEqual(claim_errors(self.page), [])
        self.assertTrue(claim_errors(self.page.replace('Evidence by status', 'State of the art results.')))
        self.assertTrue(claim_errors(self.page.replace('No real-flight claim', 'Real-flight success')))
        self.assertTrue(claim_errors(self.page.replace('NOT_RUN', 'DONE')))

    def test_navigation_is_the_same_on_every_page(self):
        navs = {}
        for name in ('index.html', 'figures.html', 'evidence.html', 'field-2026-11-26.html', 'vnext-design.html'):
            navs[name] = re.sub(r'\s+', '', NAV.search((SITE / name).read_text(encoding='utf-8')).group(1))
        self.assertEqual(len(set(navs.values())), 1, navs)
        self.assertIn('<ahref="vnext-design.html"><spanlang="en">vNextdesign</span>', navs['index.html'])

    def test_local_links_resolve(self):
        hrefs = re.findall(r'href="([^"#?]+)(?:[#?][^"]*)?"', self.page)
        local = [h for h in hrefs if not re.match(r'[a-z]+:', h)]
        self.assertGreater(len(local), 10)
        for h in local:
            self.assertTrue((SITE / h).resolve().is_file(), h)


if __name__ == '__main__':
    unittest.main()
