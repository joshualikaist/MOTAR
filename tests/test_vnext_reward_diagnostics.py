import unittest
import numpy as np
from motar_vnext.imitation.reward_diagnostics import reward_diagnostics


class TestRewardDiagnostics(unittest.TestCase):
    def tape(self):
        return dict(rewards=np.array([[1., 99.], [2., 99.], [88., 99.]]),
                    valid_alive=np.array([[1, 0], [1, 0], [0, 0]], dtype=bool),
                    prior_route_excluded=np.array([False, True]),
                    reward_term_progress=np.array([[1., 50.], [0., 50.], [40., 50.]]),
                    reward_term_terminal=np.array([[0., 49.], [2., 49.], [48., 49.]]))

    def test_alive_excluded_and_discount_accounting(self):
        d = reward_diagnostics(self.tape(), .5)
        self.assertEqual(d['valid_episodes'], 1)
        self.assertEqual(d['means']['episode_return'], 3.)
        self.assertEqual(d['means']['discounted_return'], 2.)
        self.assertEqual(d['means']['terminal'], 2.)
        self.assertEqual(d['per_env_return'], [3., 0.])
        self.assertEqual(d['native_float32']['episode_return'], [3., 0.])
        self.assertEqual(d['native_float32']['terms']['terminal'], [2., 0.])

    def test_reject_wrong_components_but_accept_valid(self):
        t = self.tape()
        self.assertTrue(reward_diagnostics(t)['terms_sum_matches_total'])
        t['reward_term_terminal'][1, 0] = 3.
        with self.assertRaises(ValueError):
            reward_diagnostics(t)

    def test_reject_nonfinite_and_empty_population(self):
        t = self.tape()
        t['rewards'][0, 0] = np.nan
        with self.assertRaises(ValueError):
            reward_diagnostics(t)
        t = self.tape()
        t['prior_route_excluded'][:] = True
        with self.assertRaises(ValueError):
            reward_diagnostics(t)
