"""Field-data package (field_data/oakd_2026-11-26) and its web page: reproducible, record-bound, with negative controls.

CPU only, numpy only. The three re-run checks (integrity, masks, scan) must PASS on the committed package (positive
control) and FAIL on a tampered copy (negative control). The page and exclusion tests compare against the records
and the exclusion list directly. The exposure gate of the daily publish is tested with a temporary git repository.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_field_page_20261126 as page  # noqa: E402
import field_data_check as fdc  # noqa: E402
import publish_gate  # noqa: E402

REL_PKG = Path('field_data/oakd_2026-11-26')
REL_ASSETS = Path('docs/assets/field_2026-11-26')


class FieldDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        shutil.copytree(ROOT / REL_PKG, cls.root / REL_PKG)
        shutil.copytree(ROOT / REL_ASSETS, cls.root / REL_ASSETS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def fresh(self):
        d = Path(tempfile.mkdtemp(dir=self.tmp.name))
        shutil.copytree(self.root / REL_PKG, d / REL_PKG)
        shutil.copytree(self.root / REL_ASSETS, d / REL_ASSETS)
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_committed_package_passes(self):
        r = fdc.check_integrity()
        self.assertEqual(r['verdict'], 'PASS', r['mismatches'])
        self.assertGreater(r['files_listed'], 100)
        self.assertGreater(r['vehicle_team_files_matched'], 50)
        m = fdc.check_masks()
        self.assertEqual(m['verdict'], 'PASS')
        self.assertEqual(m['scenes'], 14)
        s = fdc.check_scan()
        self.assertEqual(s['verdict'], 'PASS', s['differences'])
        self.assertGreater(s['values_compared'], 1000)

    def test_integrity_rejects_a_changed_file(self):
        d = self.fresh()
        f = d / REL_PKG / 'outdoor_20261126/summary.txt'
        f.write_text(f.read_text() + ' ')
        self.assertEqual(fdc.check_integrity(d / REL_PKG, d)['verdict'], 'FAIL')
        self.assertEqual(fdc.check_integrity(self.root / REL_PKG, self.root)['verdict'], 'PASS')

    def test_masks_reject_a_changed_statistic(self):
        d = self.fresh()
        f = d / REL_PKG / 'indoor_20261126/050939_wall/stats.json'
        s = json.loads(f.read_text())
        s['invalid_whole']['median'] = round(s['invalid_whole']['median'] + 0.001, 4)
        f.write_text(json.dumps(s))
        r = fdc.check_masks(d / REL_PKG)
        self.assertEqual(r['verdict'], 'FAIL')
        self.assertFalse(r['per_scene']['indoor_20261126/050939_wall']['invalid_whole'])
        self.assertTrue(r['per_scene']['indoor_20261126/050939_wall']['row_invalid_profile'])

    def test_scan_rejects_a_changed_summary_value(self):
        d = self.fresh()
        f = d / REL_PKG / 'outdoor_scan_analysis_20261127/sky_scan_analysis.json'
        s = json.loads(f.read_text())
        def bump(node):
            items = node.items() if isinstance(node, dict) else enumerate(node)
            for k, v in items:
                if k == 'q4_other':
                    continue
                if isinstance(v, float):
                    node[k] = v + 0.5
                    return True
                if isinstance(v, (dict, list)) and bump(v):
                    return True
            return False
        changed = bump(s)
        self.assertTrue(changed, 'no numeric leaf found to tamper with')
        f.write_text(json.dumps(s, indent=1))
        self.assertEqual(fdc.check_scan(d / REL_PKG)['verdict'], 'FAIL')

    def test_page_is_built_from_records(self):
        self.assertEqual(page.PAGE.read_text(), page.build())
        text = page.PAGE.read_text()
        for part in ('indoor', 'outdoor'):
            for r in page.scene_rows(part):
                self.assertIn(r['scene'], text)
                self.assertIn(page.pct(r['whole_median']), text)
        disp = json.loads(page.STATUS.read_text())['display']
        for key in ('outdoor_ground_1p5', 'outdoor_ground_1p5_sector', 'outdoor_sky_phantom',
                    'outdoor_sky_phantom_sector', 'outdoor_ground_range', 'outdoor_frame_bins'):
            self.assertIn(disp[key], text)
        for name in ('index.html', 'evidence.html', 'figures.html'):
            self.assertIn('href="field-2026-11-26.html"', (ROOT / 'docs/status' / name).read_text())

    def test_no_excluded_file_is_published(self):
        excluded = json.loads((ROOT / REL_PKG / 'EXCLUDED.json').read_text())
        digests = {e['sha256'] for e in excluded}
        self.assertGreater(len(digests), 50)
        published = [p for p in list((ROOT / REL_PKG).rglob('*')) + list((ROOT / REL_ASSETS).rglob('*'))
                     if p.is_file()]
        self.assertFalse([p for p in published if fdc.sha(p) in digests])
        self.assertFalse([p for p in published if p.suffix in ('.jpg', '.ulg') or p.name in
                          ('raw_pairs.npz', 'samples.png', 'phantom_examples.png')])

    def test_every_listed_file_is_tracked_by_git(self):
        listed = [line.split(None, 1)[1].strip()
                  for line in (ROOT / REL_PKG / 'SHA256SUMS').read_text().splitlines()]
        tracked = set(subprocess.run(['git', '-C', str(ROOT), 'ls-files', str(REL_PKG), str(REL_ASSETS)],
                                     check=True, capture_output=True, text=True).stdout.split())
        self.assertGreater(len(listed), 100)
        self.assertEqual([p for p in listed if p not in tracked], [])

    def test_scan_record_equals_the_evidence_copy(self):
        a = ROOT / REL_PKG / 'outdoor_scan_analysis_20261127/sky_scan_analysis.json'
        b = ROOT / 'docs/evidence/camonly_2026-11-04/outdoor_1126/sky_scan_analysis.json'
        self.assertEqual(fdc.sha(a), fdc.sha(b))


class PublishGateTest(unittest.TestCase):
    """tools/publish_gate.py on a throw-away repository: an ordinary change passes, each refused kind is refused."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = self.tmp.name
        self.git('init', '-q')
        self.git('config', 'user.email', 'gate@test.invalid')
        self.git('config', 'user.name', 'gate test')
        self.write('README.md', b'base\n')
        self.base = self.commit()

    def git(self, *args):
        return subprocess.run(['git', '-C', self.repo, *args], check=True, capture_output=True).stdout.decode().strip()

    def write(self, rel, data):
        p = Path(self.repo) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'c', '--allow-empty')
        return self.git('rev-parse', 'HEAD')

    def test_ordinary_change_passes(self):
        self.write('docs/status/page.html', b'<p>ok /home/someone/path is allowed</p>\n')
        self.write('field_data/x/masks.npz', b'0' * 1024)
        files, refused = publish_gate.gate(self.base, self.commit(), self.repo)
        self.assertEqual(len(files), 2)
        self.assertEqual(refused, {})

    def test_refused_kinds(self):
        cases = {'paper/draft.md': b'x', 'presentations/talk.md': b'x', 'docs/paper_draft_x.md': b'x',
                 'docs/a.docx': b'x', 'logs/f.ulg': b'x', 'img/p.jpg': b'x', 'big.bin': b'0' * (11 << 20),
                 'd/big.npz': b'0' * (6 << 20), 'cfg/secrets.yaml': b'password: "abcdefghijklmnop"\n',
                 'k.txt': b'-----BEGIN OPENSSH ' + b'PRIVATE KEY-----\n'}  # split so this file passes the gate
        for rel, data in cases.items():
            self.write(rel, data)
        files, refused = publish_gate.gate(self.base, self.commit(), self.repo)
        self.assertEqual(sorted(refused), sorted(cases))
        self.assertEqual(len(files), len(cases))

    def test_deleted_file_is_not_examined(self):
        self.write('img/p.jpg', b'x')
        first = self.commit()
        (Path(self.repo) / 'img/p.jpg').unlink()
        files, refused = publish_gate.gate(first, self.commit(), self.repo)
        self.assertEqual((files, refused), ([], {}))


if __name__ == '__main__':
    unittest.main()
