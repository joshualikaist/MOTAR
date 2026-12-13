"""Verify the bilingual guide against the original DEV records."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/'tools'
spec = importlib.util.spec_from_file_location('k48_guide', TOOLS/'build_k48_review.py')
guide = importlib.util.module_from_spec(spec)
with patch.object(sys, 'path', [str(TOOLS)] + sys.path):
    spec.loader.exec_module(guide)


class ResearchGuide(unittest.TestCase):
    def setUp(self):
        self.data = guide.records()
        self.page = guide.PAGE.read_text()

    def test_rebuild_and_navigation(self):
        self.assertEqual(self.page, guide.build(self.data))
        for entry in ('index.html', 'vnext-design.html'):
            self.assertIn('href="k48-review.html"', (guide.PAGE.parent/entry).read_text())
        for link in re.findall(r'(?:href|src)="([^"]+)"', self.page):
            if link.startswith('#'):
                self.assertIn('id="'+link[1:]+'"', self.page)
            else:
                self.assertTrue((guide.PAGE.parent/link.split('?')[0]).is_file(), link)
        self.assertIn('성적표', self.page)
        self.assertIn('How to read', self.page)

    def test_counts_from_each_arm(self):
        d = self.data
        controls = d['PPO']['by_policy']['CTRL']
        rows = re.findall(r'<tr>(.*?)</tr>', self.page)
        numeric = [re.findall(r'<td class="num">(.*?)</td>',r) for r in rows]
        expected = []
        for key in ('native', 'measured_v1','ZERO','TEN','NATIVE'):
            groups = controls if key in ('native','measured_v1') else d['Latency']['comparisons'][key+'_vs_A']
            counts = [groups[k]['conditions'][key]['counts'] for k in ('170','205')]
            successes = sum(c['success'] for c in counts)
            n = sum(sum(c.values()) for c in counts)
            timeouts = sum(v for c in counts for k,v in c.items() if k.endswith('timeout'))
            expected.append([f'{successes:,}/{n:,}', f'{successes/n:.2%}', str(timeouts), str(n-successes-timeouts)])
        for phone in (False,True):
            episodes = [r for r in d['Replay']['rows'] if ('phone' in r['camera']) == phone]
            expected.append([str(len(episodes)),str(sum(r['outcome']=='success' for r in episodes)),
                             str(sum(not r['first'] for r in episodes))])
        self.assertEqual(expected,[r for r in numeric if r])

    def test_negative_controls(self):
        self.data['T120']['decision']['primary']['a'] += 1
        with self.assertRaises(ValueError):
            guide.build(self.data)
        self.data = guide.records()
        self.data['Replay']['rows'][-1]['scene'] = 'unmatched'
        with self.assertRaises(ValueError):
            guide.build(self.data)

    def test_native_paired_figure(self):
        pair = self.data['T120']['decision']['primary']
        figure = self.page.split('<figure id="comparison">')[1].split('</figure>')[0]
        self.assertNotIn('<img', figure)
        self.assertNotIn('download', self.page)
        both = pair['b'] - pair['only_b']
        expected = [both, pair['only_b'], pair['only_a'], pair['n']-pair['a']-pair['only_b']]
        self.assertEqual(re.findall(r'<td[^>]*>([\d,]+)</td>', figure), [f'{x:,}' for x in expected])
        self.assertEqual(re.findall(r'flex:(\d+)', figure), list(map(str, expected[1:3])))
        self.assertIn(f"p = {pair['mcnemar_exact_p']:.3f}", figure)
        for lang in ('en', 'ko'):
            self.assertIn(f'lang="{lang}"', figure)
        pair['only_b'] += 1
        with self.assertRaisesRegex(ValueError, 'paired outcomes'):
            guide.build(self.data)
