"""The front page (docs/status/index.html) and its number record.

(a) the committed page is a byte-identical rebuild by tools/build_front_page.py from
    docs/status/data/front_page_2026-12-09.json;
(b) every value of the record is re-derived here from its source, without the generator's code;
(c) every number on the page is a display string of the record, and every English text has a Korean twin with the
    same numbers and verdict labels;
(d) the search-reward result slot shows 'pending' until its record exists, and the page makes no flight or
    state-of-the-art claim.
Each check has a negative control that must fail on a tampered copy. CPU only.
"""
import ast
import copy
import html
import importlib.util
import json
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'docs/status'
DATA = SITE / 'data/front_page_2026-12-09.json'
PAGE = SITE / 'index.html'
CSS = SITE / 'front.css'
BLOB = 'https://github.com/joshualikaist/MOTAR/blob/main/'


def load_generator():
    spec = importlib.util.spec_from_file_location('_front_page_builder', ROOT / 'tools/build_front_page.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------------------- independent re-derivation
def walk(d, key):
    for part in key.split('.'):
        d = d[int(part)] if isinstance(d, list) else d[part]
    return d


def code_default(path, cls, field=None, function=None, arg=None, call=None):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    if field:
        st = next(s for s in node.body if isinstance(s, ast.AnnAssign) and s.target.id == field)
        return ast.literal_eval(st.value)
    fn = next(s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == function)
    names = [a.arg for a in fn.args.args][-len(fn.args.defaults):]
    d = fn.args.defaults[names.index(arg)]
    if call:
        if not (isinstance(d, ast.Call) and getattr(d.func, 'attr', None) == call.split('.')[-1]):
            raise ValueError(f'{arg} default is not a {call} call')
        return ast.literal_eval(d.args[0])
    return ast.literal_eval(d)


def source_value(src, values):
    kind = src['kind']
    if kind == 'json':
        data = json.loads((ROOT / src['path']).read_text(encoding='utf-8'))
        try:
            return walk(data, src['key'])
        except KeyError:
            if 'missing' not in src:
                raise
            # A counter that omits zero: the key must be absent, not present with another value.
            return src['missing']
    if kind == 'json_regex':
        text = walk(json.loads((ROOT / src['path']).read_text(encoding='utf-8')), src['key'])
        return int(re.search(src['regex'], text).group(1).replace(',', ''))
    if kind == 'text':
        prose = ' '.join((ROOT / src['path']).read_text(encoding='utf-8').split())
        if ' '.join(src['quote'].split()) not in prose:
            raise AssertionError('quote not in ' + src['path'])
        raw = re.search(src['regex'], src['quote']).group(1)
        return float(raw) if re.fullmatch(r'\d+(?:\.\d+)?', raw) else raw
    if kind == 'py_default':
        return code_default(src['path'], src['class'], src.get('field'), src.get('function'), src.get('arg'),
                            src.get('call'))
    if kind == 'derived':
        a = [values[k]['value'] for k in src['of']]
        return {'add': lambda: sum(a), 'ratio': lambda: a[0] / a[1], 'span': lambda: a[1] - a[0] + 1}[src['op']]()
    raise KeyError(kind)


def shown(r):
    v = r['value']
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, str):
        return v
    x = v * r.get('scale', 1)
    return format(x, ',.%df' % r['decimals']) if r.get('thousands') else format(x, '.%df' % r['decimals'])


def record_errors(rec):
    errors = []
    for key, r in rec['values'].items():
        try:
            got = source_value(r['source'], rec['values'])
            if isinstance(got, (int, float)) and not isinstance(got, bool):
                ok = isinstance(r['value'], (int, float)) and abs(got - r['value']) <= 1e-12 * max(1, abs(got))
            else:
                ok = got == r['value']
            if not ok:
                errors.append(f'{key}: record {r["value"]!r} != source {got!r}')
            if r['display'] != shown(r):
                errors.append(f'{key}: display {r["display"]!r} != {shown(r)!r}')
        except (OSError, KeyError, ValueError, IndexError, StopIteration, AssertionError) as exc:
            errors.append(f'{key}: {type(exc).__name__}: {exc}')
    return errors


# ------------------------------------------------------------------------------------------------- page reading
IDENTIFIERS = [r'D-\d{4}-\d{2}-\d{2}-\d+', r'\d{4}-\d{2}-\d{2}', r'\b[A-Za-z_][\w/]*?\d[\w-]*', r'η\*']
NUMBER = re.compile(r'\d+(?:[.,]\d+)*')


def visible_text(page):
    t = re.sub(r'<(script|style)\b.*?</\1>', ' ', page, flags=re.S)
    t = re.sub(r'<head>.*?</head>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', ' ', t)
    return html.unescape(t)


def numbers(text):
    for pat in IDENTIFIERS:
        text = re.sub(pat, ' ', text)
    return NUMBER.findall(text)


def stray_numbers(page, rec):
    allowed = set()
    for r in rec['values'].values():
        allowed.update(NUMBER.findall(r['display']))
    tokens = numbers(visible_text(page))
    return [t for t in tokens if t not in allowed], len(tokens)


class LangParser(HTMLParser):
    """Elements carrying lang="en"/"ko" inside <main>, in document order, with their text and verdict tags."""

    def __init__(self, text):
        super().__init__()
        self.stack, self.items, self.in_main, self.nested = [], [], False, 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'main':
            self.in_main = True
        if tag in ('br',):
            return
        lang = a.get('lang') if self.in_main else None
        if lang and any(s[1] for s in self.stack):
            self.nested += 1
        self.stack.append([tag, lang, [], [], 'tag' in a.get('class', '').split()])

    def handle_endtag(self, tag):
        if tag == 'main':
            self.in_main = False
        if tag in ('br',):
            return
        node = self.stack.pop()
        text = ''.join(node[2])
        if self.stack:
            self.stack[-1][2].append(text)
            self.stack[-1][3].extend(node[3] + ([' '.join(text.split())] if node[4] else []))
        if node[1]:
            self.items.append((node[1], ' '.join(text.split()), node[3] + ([' '.join(text.split())] if node[4] else [])))

    def handle_data(self, data):
        if self.stack:
            self.stack[-1][2].append(data)


FORBIDDEN = [r'state of the art result', r'state-of-the-art result', r'\bsota\b', r'outperform', r'better than',
             r'superior to', r'flew autonomously', r'flight-validated', r'flight validated', r'real-flight success',
             r'successful (?:real )?flight', r'guarantees? safety', r'provably safe', r'best-in-class']
REQUIRED = ['no real-flight claim', 'no state-of-the-art claim', 'simulation', 'pending', 'not_run', 'dev']


def claim_errors(page):
    low = visible_text(page).lower()
    errs = [f'forbidden: {p}' for p in FORBIDDEN if re.search(p, low)]
    errs += [f'missing: {p}' for p in REQUIRED if p not in low]
    return errs


def luminance(hex_colour):
    rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class FrontPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_generator()
        cls.rec = json.loads(DATA.read_text(encoding='utf-8'))
        cls.page = PAGE.read_text(encoding='utf-8')

    # (a) ----------------------------------------------------------------------------------------------------------
    def test_page_matches_rebuild(self):
        self.assertEqual(self.gen.build(), self.page, 'rebuild with: python tools/build_front_page.py')
        self.assertEqual(self.gen.stale(self.rec), [])

    def test_build_refuses_a_record_that_differs_from_its_source(self):
        bad = copy.deepcopy(self.rec)
        bad['values']['k24_u24_all_success']['value'] += 1
        with self.assertRaises(ValueError):
            self.gen.build(bad)

    # (b) ----------------------------------------------------------------------------------------------------------
    def test_record_values_equal_their_sources(self):
        self.assertEqual(record_errors(self.rec), [])
        self.assertGreater(len(self.rec['values']), 80)
        kinds = {r['source']['kind'] for r in self.rec['values'].values()}
        self.assertEqual(kinds, {'json', 'json_regex', 'text', 'py_default', 'derived'})

    def test_altered_record_is_detected(self):
        for key, change in (('k24_u0_170_success', lambda r: r.update(value=r['value'] + 1)),
                            ('g0_auc', lambda r: r.update(display='0.551')),
                            ('collision_bar', lambda r: r['source'].update(quote='together ≤ 12 %')),
                            ('gw_yaw', lambda r: r.update(value=120.0, display='120')),
                            ('g0_spin_success', lambda r: r.update(value=3, display='3'))):
            bad = copy.deepcopy(self.rec)
            change(bad['values'][key])
            self.assertTrue([e for e in record_errors(bad) if e.startswith(key)], key)

    def test_counts_are_consistent_with_their_records(self):
        v = {k: r['value'] for k, r in self.rec['values'].items()}
        for u in (0, 24):
            self.assertEqual(v[f'k24_u{u}_all_n'], 512)
        for arm in ('policy', 'planner', 'spin'):
            g0 = json.loads((ROOT / self.rec['values'][f'g0_{arm}_episodes']['source']['path']).read_text())
            outcomes = g0['describe'][arm.upper()]['det_range']['outcomes']
            self.assertEqual(sum(outcomes.values()), v[f'g0_{arm}_episodes'])
        # Positive control for the zero default: SPIN records no success and no crash key; POLICY records both.
        spin = g0['describe']['SPIN']['det_range']['outcomes']
        self.assertNotIn('success', spin)
        self.assertEqual((v['g0_spin_success'], v['g0_spin_crash']), (0, 0))
        self.assertGreater(v['g0_policy_success'], 0)

    # (c) ----------------------------------------------------------------------------------------------------------
    def test_every_number_on_the_page_comes_from_the_record(self):
        stray, n_tokens = stray_numbers(self.page, self.rec)
        self.assertEqual(stray, [])
        self.assertGreater(n_tokens, 80)
        injected = self.page.replace('The policy in use,', 'The policy in use (42.7 % done),')
        self.assertIn('42.7', stray_numbers(injected, self.rec)[0])
        shifted = self.page.replace('>' + self.rec['values']['k24_u24_all_success_pct']['display'] + ' %<', '>61.9 %<', 1)
        self.assertNotEqual(shifted, self.page)
        self.assertIn('61.9', stray_numbers(shifted, self.rec)[0])

    def test_every_record_value_is_shown(self):
        text = ' '.join(visible_text(self.page).split())
        for key, r in self.rec['values'].items():
            if isinstance(r['value'], bool):
                continue
            self.assertIn(r['display'], text, key)

    def test_english_and_korean_twins(self):
        items = LangParser(self.page)
        self.assertEqual(items.nested, 0, 'a language block inside another one')
        langs = [x[0] for x in items.items]
        self.assertGreater(len(langs), 150)
        self.assertEqual(langs, ['en', 'ko'] * (len(langs) // 2), 'every English block is followed by its Korean twin')
        hangul = re.compile('[가-힣]')
        for (_, en, en_tags), (_, ko, ko_tags) in zip(items.items[0::2], items.items[1::2]):
            self.assertTrue(hangul.search(ko), ko)
            self.assertEqual(sorted(numbers(en)), sorted(numbers(ko)), (en, ko))
            self.assertEqual(en_tags, ko_tags, (en, ko))
        # Negative control: a number changed in one language only is caught.
        bad = LangParser(self.page.replace('계획한 48회 중', '계획한 46회 중', 1))
        self.assertTrue(any(sorted(numbers(a[1])) != sorted(numbers(b[1]))
                            for a, b in zip(bad.items[0::2], bad.items[1::2])))

    def test_language_switch_and_no_script_fallback(self):
        self.assertIn('<html lang="en">', self.page)
        self.assertNotIn('data-lang=', self.page.split('<body')[0])
        self.assertRegex(self.page.split('</head>')[0], r'<script src="lang\.js\?v=\d+"></script>$')
        for lang, label in (('en', 'EN'), ('ko', '한국어')):
            self.assertIn(f'data-lang-set="{lang}" aria-pressed="false">{label}</button>', self.page)
        css = CSS.read_text(encoding='utf-8')
        self.assertIn('html[data-lang="en"] body [lang="ko"],html[data-lang="ko"] body [lang="en"]{display:none!important}', css)
        self.assertIn('html:not([data-lang]) .front main [lang="ko"]{display:block', css)
        self.assertIn('html.js .lang-switch{display:inline-flex}', css)
        js = (SITE / 'lang.js').read_text(encoding='utf-8')
        for part in ("'motar-lang'", 'localStorage.getItem', 'localStorage.setItem', "setAttribute('data-lang'"):
            self.assertIn(part, js)

    # (d) ----------------------------------------------------------------------------------------------------------
    def test_search_reward_slot_is_pending_until_its_record_exists(self):
        slot = self.rec['pending']['search_reward']
        self.assertFalse((ROOT / slot['path']).exists(), 'record exists: rebuild the page and review the slot')
        cell = re.search(r'<span data-slot="search_reward"[^>]*>(.*?)</span></td>', self.page).group(1)
        self.assertIn('pending', cell)
        self.assertIn('대기 중', cell)
        self.assertEqual(NUMBER.findall(visible_text(cell)), [])
        self.assertIn(f'data-record="{slot["path"]}"', self.page)
        # Positive control: once the run record exists, the slot shows its label and no longer says pending.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'final_test_RESULT.json'
            path.write_text(json.dumps({'decision': {'label': 'NO_DETECTED_DIFFERENCE_DEV'}}))
            built = self.gen.build(slot_paths={'search_reward': path})
        cell = re.search(r'<span data-slot="search_reward"[^>]*>(.*?)</span></td>', built).group(1)
        self.assertIn('NO_DETECTED_DIFFERENCE_DEV', cell)
        self.assertNotIn('pending', cell)

    def test_no_flight_or_state_of_the_art_claim(self):
        self.assertEqual(claim_errors(self.page), [])
        self.assertTrue(claim_errors(self.page.replace('The policy in use,', 'State-of-the-art result: the policy,')))
        self.assertTrue(claim_errors(self.page.replace('No real-flight claim', 'Real-flight success')))
        self.assertTrue(claim_errors(self.page.replace('pending', 'done')))

    def test_earlier_line_verdicts_are_in_their_records(self):
        section = self.page.split('id="history"', 1)[1].split('</section>', 1)[0]
        checked = 0
        for row in re.findall(r'<tr>(.*?)</tr>', section, re.S)[1:]:
            cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
            tags = set(re.findall(r'<span class="tag">([^<]+)</span>', cells[2]))
            hrefs = re.findall(r'href="([^"]+)"', cells[3])
            sources = []
            for h in hrefs:
                path = ROOT / h[len(BLOB):] if h.startswith(BLOB) else (SITE / h).resolve()
                if path.is_file() and path.suffix in ('.md', '.json'):
                    sources.append(path.read_text(encoding='utf-8'))
            if tags and sources:
                text = ' '.join(sources)
                for label in tags:
                    self.assertIn(label, text, (label, hrefs))
                    checked += 1
        self.assertGreaterEqual(checked, 8)

    def test_local_links_and_anchors_resolve(self):
        hrefs = re.findall(r'(?:href|src)="([^"]+)"', self.page)
        local = [h for h in hrefs if not urlsplit(h).scheme]
        self.assertGreater(len(local), 20)
        for h in local:
            u = urlsplit(h)
            target = (SITE / unquote(u.path)).resolve() if u.path else PAGE
            self.assertIn(ROOT, target.parents, h)
            self.assertTrue(target.exists(), h)
            if u.fragment and target.suffix == '.html':
                self.assertIn(f'id="{u.fragment}"', target.read_text(encoding='utf-8'), h)
        external = [h for h in hrefs if urlsplit(h).scheme]
        self.assertTrue(all(h.startswith('https://github.com/joshualikaist/') for h in external), external)

    def test_style_is_plain_and_accessible(self):
        css = CSS.read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'<link rel="stylesheet" href="([^"]+)"', self.page), ['front.css?v=20261209'])
        for banned in ('gradient(', 'box-shadow', '@import', '@font-face', 'url(', 'http'):
            self.assertNotIn(banned, css)
        for needed in ('font-variant-numeric:tabular-nums', 'overflow-x:auto', '.front .num{text-align:right',
                       'prefers-reduced-motion', ':focus-visible', 'border-collapse:collapse'):
            self.assertIn(needed, css)
        tokens = dict(re.findall(r'--([a-z-]+):(#[0-9a-f]{6})', css))
        for fg in ('ink', 'muted', 'blue'):
            for bg in ('bg', 'paper'):
                self.assertGreaterEqual(contrast(tokens[fg], tokens[bg]), 4.5, (fg, bg))
        self.assertEqual(self.page.count('<h1>'), 1)
        self.assertIn('href="#main"', self.page)
        self.assertEqual(self.page.count('class="table-wrap" role="region"'), self.page.count('<table>'))
        self.assertEqual(self.page.count('<caption>'), self.page.count('<table>'))


if __name__ == '__main__':
    unittest.main()
