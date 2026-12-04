"""Opt-in breadcrumb trailing of PrivilegedTeacherA (DEV 2026-12-04): reference point from the deployable track history
only. Straight trail (control: the reference lies on the line to the target) vs curved trail (the reference is the
corner leg, not the straight line); flag off / OBSERVE / near target are exactly the legacy request; GT target inputs
never move the reference."""
import pathlib
import sys
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import planner_a as P  # noqa: E402


def req(mode, p, tp, tv, gt_p=None, gt_v=None):
    p = torch.tensor([list(p)]); tp = torch.tensor([list(tp)]); tv = torch.tensor([list(tv)])
    return dict(mode=torch.tensor([mode]), confirmed=torch.tensor([True]), p=p, v=tv.clone(), yaw=torch.zeros(1),
                track_p=tp, track_v=tv,
                subgoal=P.SubGoal(xy=p[:, :2] + 1, heading=torch.zeros(1), v_search=torch.zeros(1, 3)),
                target_p=tp.clone() if gt_p is None else torch.tensor([list(gt_p)]),
                target_v=tv.clone() if gt_v is None else torch.tensor([list(gt_v)]),
                target_acc=torch.zeros(1, 3), det_now=torch.tensor([True]), clipped=torch.tensor([False]))


def straight():
    return [((0.1 * i, 0.0, 1.5), (1.0, 0.0, 0.0)) for i in range(31)]


def curved():
    a = [((0.1 * i, 0.0, 1.5), (1.0, 0.0, 0.0)) for i in range(16)]
    b = [((1.5, 0.1 * i, 1.5), (0.0, 1.0, 0.0)) for i in range(1, 16)]
    return a + b


def run(trail, flag, p, mode=P.FINAL, gt_shift=0.0):
    core = P.PrivilegedTeacherA(1, trailing_approach=True, trail_follow=flag)
    out = None
    for tp, tv in trail:
        gt = (tp[0] + gt_shift, tp[1] - gt_shift, tp[2])
        out = core.act(**req(mode, p, tp, tv, gt_p=gt, gt_v=(tv[0] + gt_shift, tv[1], tv[2])))
    return core, out


class BreadcrumbTest(unittest.TestCase):
    def test_straight_trail_reference_on_the_line(self):
        core, out = run(straight(), True, (-2.0, 0.0, 1.5))
        p_ref, k = core.breadcrumb(torch.tensor([[-2.0, 0.0, 1.5]]), torch.tensor([[3.0, 0.0, 1.5]]),
                                   torch.tensor([[1.0, 0.0, 0.0]]))
        self.assertEqual(int(k[0]), 30)                                   # delay clamped at 3 s
        self.assertTrue(torch.allclose(p_ref[0], torch.tensor([0.0, 0.0]), atol=1e-6))
        self.assertTrue(torch.allclose(out[0][0, :2], torch.tensor([1.5, 0.0]), atol=1e-5))  # track_v + 0.5 m/s cap
        _, off = run(straight(), False, (-2.0, 0.0, 1.5))
        self.assertAlmostEqual(float(off[0][0, 1]), 0.0, places=5)        # control: legacy is on the same line

    def test_curved_trail_reference_on_the_first_leg(self):
        p = (-1.0, 0.0, 1.5)
        core, on = run(curved(), True, p)
        _, off = run(curved(), False, p)
        p_ref, k = core.breadcrumb(torch.tensor([list(p)]), torch.tensor([[1.5, 1.5, 1.5]]),
                                   torch.tensor([[0.0, 1.0, 0.0]]))
        hist = [tp for tp, _ in curved()]
        self.assertTrue(torch.allclose(p_ref[0], torch.tensor(hist[-1 - int(k[0])][:2]), atol=1e-6))
        self.assertAlmostEqual(float(p_ref[0, 1]), 0.0, places=6)          # the corner leg, not the target
        self.assertFalse(torch.allclose(on[0], off[0]))                    # the request changes
        to_target = torch.tensor([2.5, 1.5]) / torch.tensor([2.5, 1.5]).norm()
        corr = on[0][0, :2] - torch.tensor([0.0, 1.0])
        self.assertLess(float((corr / corr.norm() * to_target).sum()), 0.99)

    def test_inactive_cases_equal_legacy(self):
        for mode, p in ((P.OBSERVE, (-1.0, 0.0, 1.5)), (P.FINAL, (1.0, 1.2, 1.5))):   # OBSERVE; d < 1.0 m
            _, on = run(curved(), True, p, mode=mode)
            _, off = run(curved(), False, p, mode=mode)
            for a, b in zip(on, off):
                self.assertTrue(torch.equal(a, b))

    def test_reference_ignores_gt(self):
        c1, _ = run(curved(), True, (-1.0, 0.0, 1.5))
        c2, _ = run(curved(), True, (-1.0, 0.0, 1.5), gt_shift=0.7)
        self.assertTrue(torch.equal(c1.crumbs, c2.crumbs))
        args = (torch.tensor([[-1.0, 0.0, 1.5]]), torch.tensor([[1.5, 1.5, 1.5]]), torch.tensor([[0.0, 1.0, 0.0]]))
        self.assertTrue(torch.equal(c1.breadcrumb(*args)[0], c2.breadcrumb(*args)[0]))


if __name__ == '__main__':
    unittest.main()
