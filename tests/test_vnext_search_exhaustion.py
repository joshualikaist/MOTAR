"""Search exhaustion is judged on valid candidates only (motar-5la.18, SEARCH_COUNTER_2026-12-02).

The old LocalMotionA._search computed `exhausted` from the max score over ALL candidates, before the reach/allowed
mask. An unreachable high-gain viewpoint then suppressed the frontier fallback, every valid candidate scored 0 and the
masked argmax chose "stay": the searcher hovered. The old line is rebuilt from the current source for the reproduction.
Positive control: a reachable gain candidate is still chosen normally (old == new). Negative control: with every move
unreachable the searcher never moves into blocked space. Pure torch, CPU; no map/belief objects (fakes below).
"""
import inspect
import math
import pathlib
import sys
import textwrap
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import planner_a as PA  # noqa: E402

OLD_LINE = "exhausted = score.reshape(N, -1).amax(-1) < cfg.min_gain"
NEW_LINE = ("exhausted = torch.where(valid, score, torch.full_like(score, -1.0)).reshape(N, -1).amax(-1) "
            "< cfg.min_gain")


TIEBREAK_BLOCK = ("        if cfg.fallback_tiebreak:           # strictly positive, same order (alignment with the mass direction)\n"
                  "            fb[:, 1:, :] = fb[:, 1:, :] + 1e-6\n")


def _no_tiebreak_search():
    """_search of 271c1736 (fix only): the current source without the tie-break block."""
    src = textwrap.dedent(inspect.getsource(PA.LocalMotionA._search))
    blk = TIEBREAK_BLOCK.replace("        if", "    if", 1).replace("            fb", "        fb", 1)   # dedented
    assert src.count(blk) == 1
    ns = dict(PA.__dict__)
    exec(src.replace(blk, ""), ns)
    return ns["_search"]


def _old_search():
    src = textwrap.dedent(inspect.getsource(PA.LocalMotionA._search))
    assert src.count(NEW_LINE) == 1
    ns = dict(PA.__dict__)
    exec(src.replace(NEW_LINE, OLD_LINE), ns)
    return ns["_search"]


class _Map:
    """window_lookup: a point is blocked when blocked_fn(xy) is true (the blocked grid argument is ignored)."""

    def __init__(self, blocked_fn):
        self.f = blocked_fn

    def window_lookup(self, blk, pts):
        return self.f(pts[..., :2])


class _Occ:
    """los_blocked: line of sight is clear only from the candidate positions listed in `clear_from`."""

    def __init__(self, clear_from):
        self.clear = clear_from

    def los_blocked(self, pos, cxy):
        N, Pc, _ = pos.shape
        out = torch.ones(N, Pc, cxy.shape[0], dtype=torch.bool)
        for j in self.clear:
            out[:, j] = False
        return out


def _run(fn, lmap, occ, yaw, cxy, prob, cfg=None):
    m = PA.LocalMotionA(1, cfg or PA.PlannerConfig())
    p = torch.tensor([[0.0, 0.0, 1.5]])
    v, h = fn(m, 0.0, p, torch.tensor([yaw]), prob, cxy, None, lmap, math.radians(86.0), occluder=occ,
              blk=torch.zeros(1), update_futility=False)
    return m, p, v, h


class SearchExhaustionTest(unittest.TestCase):
    cxy = torch.tensor([[4.0, 0.5]])          # belief mass ahead along +x, slightly to +y (breaks the 90/270 tie)
    prob = torch.tensor([[1.0]])

    def test_unreachable_gain_no_longer_blocks_fallback(self):
        # +x half plane blocked: the only viewpoint with gain (move along heading 0, candidate 1) is unreachable
        lmap = _Map(lambda xy: xy[..., 0] > 0.1)
        occ = _Occ(clear_from=[1])
        yaw = math.pi / 2
        Hn = PA.PlannerConfig().n_headings
        mo, p, vo, ho = _run(_old_search(), lmap, occ, yaw, self.cxy, self.prob)
        self.assertEqual(int(mo.prev_choice[0]) // Hn, 0)                    # old: stay
        self.assertEqual(float(vo.norm()), 0.0)
        mn, p, vn, hn = _run(PA.LocalMotionA._search, lmap, occ, yaw, self.cxy, self.prob)
        pi = int(mn.prev_choice[0]) // Hn
        self.assertGreater(pi, 0)                                             # new: a move
        self.assertGreater(float(vn[0, :2].norm()), 0.0)                      # actually commanded (heading aligned)
        tgt = p[0, :2] + mn.offs[pi]
        self.assertFalse(bool(lmap.f(tgt)))                                   # along a reachable heading
        self.assertAlmostEqual(float(hn[0]), math.pi / 2, places=5)          # closest reachable heading to the mass

    def test_positive_control_reachable_gain_chosen_normally(self):
        lmap = _Map(lambda xy: torch.zeros(xy.shape[:-1], dtype=torch.bool))  # all free
        occ = _Occ(clear_from=[1])
        Hn = PA.PlannerConfig().n_headings
        mo, _, vo, ho = _run(_old_search(), lmap, occ, 0.0, self.cxy, self.prob)
        mn, _, vn, hn = _run(PA.LocalMotionA._search, lmap, occ, 0.0, self.cxy, self.prob)
        self.assertEqual(int(mn.prev_choice[0]), 1 * Hn + 0)                  # move along heading 0, the gain viewpoint
        self.assertTrue(torch.equal(mo.prev_choice, mn.prev_choice))
        self.assertTrue(torch.equal(vo, vn) and torch.equal(ho, hn))
        self.assertGreater(float(vn[0, 0]), 0.0)

    def test_negative_control_all_blocked_never_moves(self):
        lmap = _Map(lambda xy: xy.norm(dim=-1) > 0.05)                        # every move corridor blocked
        occ = _Occ(clear_from=[1])
        Hn = PA.PlannerConfig().n_headings
        for yaw in (0.0, math.pi / 2, math.pi):
            m, _, v, _ = _run(PA.LocalMotionA._search, lmap, occ, yaw, self.cxy, self.prob)
            self.assertEqual(int(m.prev_choice[0]) // Hn, 0)
            self.assertEqual(float(v.norm()), 0.0)


class FallbackTiebreakTest(unittest.TestCase):
    """PlannerConfig.fallback_tiebreak (default False): strictly positive fallback for every reachable allowed move."""
    cxy = torch.tensor([[4.0, 0.0]])          # mass exactly along +x: heading pi (index 6) is exactly opposite
    prob = torch.tensor([[1.0]])
    Hn = PA.PlannerConfig().n_headings

    def _cfg(self, on):
        return replace(PA.PlannerConfig(), fallback_tiebreak=on)

    def test_only_opposite_heading_reachable(self):
        lmap = _Map(lambda xy: ~((xy[..., 0] < -0.1) & (xy[..., 1].abs() < 0.1)))   # only the -x corridor free
        occ = _Occ(clear_from=[])                                                   # no viewpoint has gain
        m0, _, v0, _ = _run(PA.LocalMotionA._search, lmap, occ, math.pi, self.cxy, self.prob, self._cfg(False))
        self.assertEqual(int(m0.prev_choice[0]) // self.Hn, 0)                     # flag off: tie -> stay
        self.assertEqual(float(v0.norm()), 0.0)
        m1, p, v1, h1 = _run(PA.LocalMotionA._search, lmap, occ, math.pi, self.cxy, self.prob, self._cfg(True))
        pi = int(m1.prev_choice[0]) // self.Hn
        self.assertGreater(pi, 0)                                                   # flag on: moves
        self.assertFalse(bool(lmap.f(p[0, :2] + m1.offs[pi])))                    # along the reachable heading
        self.assertLess(float(v1[0, 0]), 0.0)

    def test_positive_control_gain_unchanged(self):
        lmap = _Map(lambda xy: torch.zeros(xy.shape[:-1], dtype=torch.bool))
        occ = _Occ(clear_from=[1])
        a = _run(PA.LocalMotionA._search, lmap, occ, 0.0, self.cxy, self.prob, self._cfg(False))
        b = _run(PA.LocalMotionA._search, lmap, occ, 0.0, self.cxy, self.prob, self._cfg(True))
        self.assertEqual(int(b[0].prev_choice[0]), 1 * self.Hn + 0)
        self.assertTrue(torch.equal(a[0].prev_choice, b[0].prev_choice) and torch.equal(a[2], b[2]))

    def test_negative_control_nothing_reachable(self):
        lmap = _Map(lambda xy: xy.norm(dim=-1) > 0.05)
        occ = _Occ(clear_from=[])
        for yaw in (0.0, math.pi):
            m, _, v, _ = _run(PA.LocalMotionA._search, lmap, occ, yaw, self.cxy, self.prob, self._cfg(True))
            self.assertEqual(int(m.prev_choice[0]) // self.Hn, 0)
            self.assertEqual(float(v.norm()), 0.0)

    def test_flag_off_identical_to_fix_only_source(self):
        ref = _no_tiebreak_search()
        g = torch.Generator().manual_seed(5)
        differ_on = 0
        for k in range(41):
            cx = torch.rand(6, 2, generator=g) * 16 - 8
            pr = torch.rand(1, 6, generator=g) * (k % 3 != 0)                       # a third: zero mass
            th = float(torch.rand(1, generator=g)) * 6.28
            r = float(torch.rand(1, generator=g)) * 2.0
            lmap = _Map(lambda xy, th=th, r=r: (xy[..., 0] * math.cos(th) + xy[..., 1] * math.sin(th)) > -r + 1.0)
            occ = _Occ(clear_from=[int(j) for j in torch.randint(0, 13, (k % 4,), generator=g)])
            yaw = float(torch.rand(1, generator=g)) * 6.28
            if k == 40:                                                             # the exactly-opposite world
                cx, pr, yaw, occ = self.cxy, self.prob, math.pi, _Occ(clear_from=[])
                lmap = _Map(lambda xy: ~((xy[..., 0] < -0.1) & (xy[..., 1].abs() < 0.1)))
            a = _run(ref, lmap, occ, yaw, cx, pr, self._cfg(False))
            b = _run(PA.LocalMotionA._search, lmap, occ, yaw, cx, pr, self._cfg(False))
            c = _run(PA.LocalMotionA._search, lmap, occ, yaw, cx, pr, self._cfg(True))
            for x, y in ((a[0].prev_choice, b[0].prev_choice), (a[0].commit_until, b[0].commit_until), (a[2], b[2]),
                         (a[3], b[3])):
                self.assertTrue(torch.equal(x, y), msg="case %d" % k)
            differ_on += int(not torch.equal(a[0].prev_choice, c[0].prev_choice))
        self.assertGreater(differ_on, 0)                                            # non-vacuous: the flag matters


if __name__ == "__main__":
    unittest.main()
