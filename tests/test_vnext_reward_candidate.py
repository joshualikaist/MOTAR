"""CPU candidate reward contracts; these tests make no learned-policy efficacy claim."""
import math
from pathlib import Path
import sys
import unittest

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from motar_vnext import outcome_reward as O


def inputs(n=1, distance=0.55, speed=0.0, hold=0.0, outcome=O.NONE):
    f = lambda x: torch.full((n,), float(x))
    b = lambda x: torch.full((n,), bool(x), dtype=torch.bool)
    return dict(outcome=torch.full((n,), outcome, dtype=torch.long), mass_ruled_out=f(0),
                confirmed_track=b(False), track_gt_err_m=f(0), observe_mode=b(False), detected=b(True),
                target_dist=f(distance), final_mode=b(True), target_dist_prev=f(distance),
                obstacle_clear_m=f(1), speed_xy=f(0), move_angle_from_cam_rad=f(0), unknown_frac=f(0),
                u_policy=torch.zeros(n, 4), u_filtered=torch.zeros(n, 4), du=torch.zeros(n, 4),
                rel_speed=f(speed), target_visible=b(True), hold_fraction=f(hold), shaping_safe=b(True))


def computer(n=1, version='potential_v1', gamma=.99):
    return O.RewardComputer(n, O.RewardConfig(reward_version=version, shaping_gamma=gamma))


class RewardCandidateTests(unittest.TestCase):
    def test_legacy_keys_values_and_no_new_required_inputs(self):
        default, explicit = O.RewardComputer(1), computer(version='legacy')
        expected_keys = {'info', 'first_detect', 'observe', 'observe_near', 'approach', 'clear',
                         'blind', 'unknown', 'filter', 'smooth', 'close', 'terminal'}
        for distance in (2.6, 1.2, .6, .5, .35, .7):
            kw = inputs(distance=distance)
            for key in ('rel_speed', 'target_visible', 'hold_fraction', 'shaping_safe'):
                kw.pop(key)
            a, at = default.step(**kw)
            b, bt = explicit.step(**kw)
            self.assertEqual(set(at), expected_keys)
            self.assertTrue(torch.equal(a, b))
            for key in at:
                self.assertTrue(torch.equal(at[key], bt[key]))
        _, terms = O.RewardComputer(1).step(**inputs(distance=.5))
        self.assertAlmostEqual(terms['approach'].item(), -.5, places=6)

    def test_band_changes_only_overshoot_and_preserves_contact_penalty(self):
        for distance in (.5, .35, .2, .8):
            _, old = computer(version='legacy').step(**inputs(distance=distance))
            _, new = computer(version='band_v1').step(**inputs(distance=distance))
            self.assertEqual(old.keys(), new.keys())
            for key in old.keys() - {'approach'}:
                self.assertTrue(torch.equal(old[key], new[key]))
            self.assertAlmostEqual(new['approach'].item(), -5 * max(.4-distance, 0), places=6)
        self.assertLess(computer(version='band_v1').step(**inputs(distance=.35))[1]['close'].item(), 0)

    def test_potential_distance_speed_hold_ranking_and_far_gradient(self):
        phi = lambda **kw: computer().step(**inputs(**kw))[1]['potential'].item() / .99
        self.assertGreater(phi(distance=.55), phi(distance=.85))
        self.assertGreater(phi(speed=0), phi(speed=1))
        self.assertGreater(phi(hold=.8), phi(hold=.2))
        self.assertGreater(phi(distance=2, speed=5), phi(distance=3, speed=5))
        self.assertAlmostEqual(phi(hold=1), 3, places=6)
        self.assertAlmostEqual(phi(hold=4), 3, places=6)
        self.assertAlmostEqual(phi(hold=-1), 2, places=6)

    def test_safety_visibility_final_gates_and_valid_control(self):
        self.assertGreater(computer().step(**inputs())[1]['potential'].item(), 0)
        for field in ('target_visible', 'final_mode', 'shaping_safe'):
            kw = inputs()
            kw[field][:] = False
            self.assertEqual(computer().step(**kw)[1]['potential'].item(), 0)
        for distance in (.4, .3, 0):
            self.assertEqual(computer().step(**inputs(distance=distance))[1]['potential'].item(), 0)

    def test_discounted_telescoping_every_terminal_and_no_double_success_pay(self):
        for terminal in O.TERMINAL_FIELDS:
            for gamma in (.99, 1.):
                rw = computer(gamma=gamma)
                shaped = []
                for kw in (inputs(distance=2), inputs(distance=.55, hold=.4),
                           inputs(distance=.55, hold=1, outcome=terminal)):
                    _, t = rw.step(**kw)
                    shaped.append(t['potential'].item())
                self.assertAlmostEqual(sum(gamma**i*r for i, r in enumerate(shaped)), 0, places=6)
                self.assertLess(shaped[-1], 0)
                self.assertEqual(rw.potential_prev.item(), 0)
                self.assertEqual(t['terminal'].item(), getattr(rw.cfg, O.TERMINAL_FIELDS[terminal]))

    def test_repeated_leave_reentry_and_hold_reset_cannot_farm_discounted_shaping(self):
        rw = computer()
        total, index = 0., 0
        for _ in range(6):
            for hold, visible in ((.8, True), (0., False), (.4, True), (0., True)):
                kw = inputs(hold=hold)
                kw['target_visible'][:] = visible
                total += .99**index * rw.step(**kw)[1]['potential'].item()
                index += 1
        total += .99**index * rw.step(**inputs(outcome=O.TIMEOUT))[1]['potential'].item()
        self.assertAlmostEqual(total, 0, places=5)
        rw.reset([0])
        self.assertGreater(rw.step(**inputs())[1]['potential'].item(), 0)

    def test_selective_reset_does_not_reset_other_environment(self):
        rw = computer(n=2)
        rw.step(**inputs(n=2, hold=.5))
        before = rw.potential_prev.clone()
        rw.reset([0])
        self.assertEqual(rw.potential_prev[0].item(), 0)
        self.assertEqual(rw.potential_prev[1].item(), before[1].item())
        _, t = rw.step(**inputs(n=2, hold=.5))
        self.assertGreater(t['potential'][0].item(), 0)
        self.assertLess(t['potential'][1].item(), 0)

    def test_invalid_inputs_rejected_before_state_mutation_with_positive_control(self):
        fields = ('rel_speed', 'target_visible', 'hold_fraction', 'shaping_safe', 'target_dist', 'final_mode', 'outcome')
        for field in fields:
            bad = [None, torch.zeros(1, 1), torch.tensor([float('nan')]), torch.tensor([float('inf')])]
            for value in bad:
                rw = computer()
                kw = inputs()
                kw[field] = value
                with self.assertRaises(ValueError):
                    rw.step(**kw)
                self.assertEqual(rw.info_sum.item(), 0)
                self.assertEqual(rw.potential_prev.item(), 0)
                self.assertTrue(math.isinf(rw.d_best.item()))
                self.assertGreater(rw.step(**inputs())[1]['potential'].item(), 0)
        for field in ('target_dist', 'rel_speed'):
            kw = inputs()
            kw[field][:] = -1
            with self.assertRaises(ValueError):
                computer().step(**kw)

    def test_bad_config_and_valid_controls(self):
        for version in ('', 'v2', None):
            with self.assertRaises(ValueError):
                O.RewardConfig(reward_version=version)
        for gamma in (0, -1, 1.01, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                O.RewardConfig(shaping_gamma=gamma)
        for version in ('legacy', 'band_v1', 'potential_v1'):
            self.assertTrue(torch.isfinite(computer(version=version).step(**inputs())[0]).all())

    def test_positive_only_bound_rejects_potential_accepts_original_terms(self):
        with self.assertRaises(ValueError):
            O.RewardConfig(reward_version='potential_v1').positive_step_upper_bound()
        for version in ('legacy', 'band_v1'):
            bound = O.RewardConfig(reward_version=version).positive_step_upper_bound()
            self.assertEqual(bound, 12.)
            self.assertGreater(bound, 0)


if __name__ == '__main__':
    unittest.main()
