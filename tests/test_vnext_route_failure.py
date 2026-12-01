"""Route failure aborts a moving-target episode; valid initialization/replanning still moves.

Pure CPU tests. Exhausting goal draws deliberately is a development fault injection, not a measured task episode.
"""
import pathlib
import sys
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import moving_target as MT


class RouteFailureTest(unittest.TestCase):
    @staticmethod
    def _reset(mt, ids=None, p0=None):
        ids = torch.arange(mt.N) if ids is None else torch.as_tensor(ids)
        n = len(ids)
        if p0 is None:
            p0 = torch.tensor([[0.0, 0.0, 1.5]]).repeat(n, 1)
        mt.reset(ids, p0, torch.empty(n, 0, 2), torch.empty(n, 0, 2),
                 torch.full((n, 2), -20.0), torch.full((n, 2), 20.0), 0.15)

    @staticmethod
    def _at_route_end(mt):
        for e in range(mt.N):
            last = int(mt.npts[e]) - 1
            mt.p[e, :2] = mt.route[e, last]
            mt.s[e] = mt.cum[e, last]
        mt.v[:] = 0.0

    def test_valid_initialization_and_route_end_replan_move(self):
        mt = MT.GTRouteTarget(2, seed=43)
        self._reset(mt)
        self.assertEqual(int(mt.active.sum()), 2)
        self.assertEqual(int(mt.start_fallback.sum()), 0)
        p0 = mt.p.clone()
        for _ in range(30):
            mt.step(0.1)
        self.assertTrue(bool(((mt.p - p0).norm(dim=-1) > 1.0).all()))
        # D5 extends BEFORE reaching a terminal goal; teleporting to the old
        # endpoint would bypass its now-known fillet and is not a valid state.
        routes = mt.routes.clone()
        min_speed = float("inf")
        for _ in range(400):
            mt.step(0.1)
            min_speed = min(min_speed,float(mt.v[:,:2].norm(dim=-1).min()))
        self.assertTrue(bool((mt.routes > routes).all()))
        self.assertGreater(min_speed,.05)  # continuing goal transitions, no hover

    def test_unsafe_start_reports_env_and_cannot_be_scored_after_catch(self):
        mt = MT.GTRouteTarget(2, seed=43)
        with self.assertRaisesRegex(RuntimeError, r"env IDs \[1\].*reset start is not route-safe"):
            self._reset(mt, p0=torch.tensor([[0.0, 0.0, 1.5], [20.0, 0.0, 1.5]]))
        self.assertEqual(int(mt.active.sum()), 1)  # valid env was accepted; rejection is not vacuous
        self.assertFalse(bool(mt.active[1]))
        with self.assertRaisesRegex(RuntimeError, "stationary fallback forbidden"):
            mt.step(0.1)
        self._reset(mt, ids=[1])
        self.assertEqual(int(mt.active.sum()), 2)
        for _ in range(5):
            mt.step(0.1)
        self.assertTrue(bool((mt.v[:, :2].norm(dim=-1) > 0).all()))

    def test_exhausted_reset_goal_draws_abort_instead_of_hover(self):
        mt = MT.GTRouteTarget(2, replace(MT.MovingTargetConfig(), goal_tries=0), seed=43)
        with self.assertRaisesRegex(RuntimeError, r"env IDs \[0, 1\].*reset exhausted goal draws"):
            self._reset(mt)
        self.assertEqual(int(mt.active.sum()), 0)
        self.assertEqual(int(mt.start_fallback.sum()), 2)
        with self.assertRaisesRegex(RuntimeError, "reset exhausted goal draws"):
            mt.step(0.1)
        mt.cfg = MT.MovingTargetConfig()
        self._reset(mt)
        self.assertEqual(int(mt.active.sum()), 2)
        for _ in range(5):
            mt.step(0.1)
        self.assertTrue(bool((mt.v[:, :2].norm(dim=-1) > 0).all()))

    def test_exhausted_route_end_replan_aborts_and_stays_failed(self):
        mt = MT.GTRouteTarget(2, seed=43)
        self._reset(mt)
        self.assertEqual(int(mt.active.sum()), 2)
        self._at_route_end(mt)
        mt.cfg = replace(mt.cfg, goal_tries=0)
        with self.assertRaisesRegex(RuntimeError, r"env IDs \[0, 1\].*route-end replan exhausted"):
            mt.step(0.1)
        self.assertEqual(int(mt.active.sum()), 0)
        with self.assertRaisesRegex(RuntimeError, "route-end replan exhausted"):
            mt.step(0.1, alive=torch.zeros(2, dtype=torch.bool))
        mt.cfg = MT.MovingTargetConfig()
        self._reset(mt)
        self.assertEqual(int(mt.active.sum()), 2)
        for _ in range(5):
            mt.step(0.1)
        self.assertTrue(bool((mt.v[:, :2].norm(dim=-1) > 0).all()))


if __name__ == "__main__":
    unittest.main()
