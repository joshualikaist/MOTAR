"""Opt-in actor_mask_overridden: D-overridden rows leave the actor loss/normalisation/KL, keep GAE and critic."""
import copy
import unittest

import torch

from motar_vnext.imitation import success_replay as SR


def digest(state):
    return {k: v.clone() for k, v in state.items()}


def same(a, b):
    return a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)


class ActorMaskTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        self.actor = SR.ST.build_actor_model(seed=8101)

    def updater(self, flag, minibatch=8):
        return SR.PPOUpdate(copy.deepcopy(self.actor), device='cpu', seed=8102, minibatch=minibatch,
                            actor_mask_overridden=flag)

    def rollout(self, latch_rows, action_seed=8104, override_kind='d_latch'):
        """latch_rows: list of (t, env) marked overridden. Same obs/states/rewards regardless of action_seed."""
        ref = self.updater(False)
        g = torch.Generator().manual_seed(8103)
        t, n = 6, 4
        obs = torch.randn(t, n, 3112, generator=g) * .1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        states = torch.randn(t, n, 1071, generator=g) * .1
        rewards = torch.randn(t, n, generator=g) * .3
        with torch.random.fork_rng():
            torch.manual_seed(8105)
            base = SR.sample_action(ref.actor, obs.reshape(-1, 3112))
            torch.manual_seed(action_seed)
            other = SR.sample_action(ref.actor, obs.reshape(-1, 3112))
        mask = torch.zeros(t, n, dtype=torch.bool)
        for row in latch_rows:
            mask[row] = True
        flat = mask.reshape(-1)
        # Overridden rows may carry a different sampled action; all other rows keep the base sample.
        actions = torch.where(flat[:, None], other['actions'], base['actions'])
        neglogp = torch.where(flat, other['neglogpacs'], base['neglogpacs'])
        r = dict(obs=obs, states=states, actions=actions.reshape(t, n, 4).clone(),
                 old_neglogp=neglogp.reshape(t, n).clone(), old_mu=base['mus'].reshape(t, n, 4).clone(),
                 old_sigma=base['sigmas'].reshape(t, n, 4).clone(),
                 old_values=ref.predict_value(states.reshape(-1, 1071)).reshape(t, n).clone(), rewards=rewards)
        lengths = torch.tensor([6, 5, 4, 6])
        r['alive'] = torch.arange(t)[:, None] < lengths[None]
        nxt = torch.cat([r['alive'][1:], torch.zeros(1, n, dtype=torch.bool)])
        r['done'] = r['alive'] & ~nxt
        zeros = torch.zeros(t, n, dtype=torch.bool)
        r.update(d_latch=zeros.clone(), d_scan=zeros.clone(), d_enforced=zeros.clone())
        r[override_kind] = mask
        return r

    def run_update(self, flag, rollout, minibatch=8):
        u = self.updater(flag, minibatch)
        receipt = u.update(copy.deepcopy(rollout))
        self.assertFalse(receipt.get('rollback'), receipt)
        return u, receipt

    def test_flag_off_is_the_original_update(self):
        rollout = self.rollout([(3, 0), (4, 0)])
        plain = SR.PPOUpdate(copy.deepcopy(self.actor), device='cpu', seed=8102, minibatch=8)
        r_plain = plain.update(copy.deepcopy(rollout))
        off, r_off = self.run_update(False, rollout)
        self.assertEqual(r_plain, r_off)
        self.assertTrue(same(plain.actor.state_dict(), off.actor.state_dict()))
        self.assertTrue(same(plain.critic.state_dict(), off.critic.state_dict()))
        self.assertNotIn('actor_mask_overridden', r_off)
        self.assertNotIn('final_mean_kl_all_rows', r_off)

    def test_no_overridden_rows_equals_unmasked(self):
        rollout = self.rollout([])
        off, r_off = self.run_update(False, rollout)
        on, r_on = self.run_update(True, rollout)
        self.assertTrue(same(off.actor.state_dict(), on.actor.state_dict()))
        self.assertTrue(same(off.critic.state_dict(), on.critic.state_dict()))
        self.assertEqual(r_off['ppo_epochs'], r_on['ppo_epochs'])
        self.assertEqual(r_on['actor_mask_overridden']['masked_rows'], 0)

    def test_masked_rows_contribute_no_actor_gradient(self):
        rows = [(3, 0), (4, 0), (5, 0), (1, 2), (2, 3)]
        for kind in ('d_latch', 'd_scan', 'd_enforced'):
            a = self.rollout(rows, action_seed=8104, override_kind=kind)
            b = self.rollout(rows, action_seed=9999, override_kind=kind)
            self.assertFalse(torch.equal(a['actions'], b['actions']))        # masked rows differ
            on_a, ra = self.run_update(True, a)
            on_b, rb = self.run_update(True, b)
            self.assertTrue(same(on_a.actor.state_dict(), on_b.actor.state_dict()), kind)
            self.assertTrue(same(on_a.critic.state_dict(), on_b.critic.state_dict()), kind)
            self.assertEqual(ra['actor_mask_overridden']['masked_rows'], len(rows))
            self.assertIn('final_mean_kl_all_rows', ra)
            self.assertEqual(ra['actor_mask_overridden']['actor_rows'], int(a['alive'].sum()) - len(rows))
            # positive control: without the mask the same difference changes the actor
            off_a, _ = self.run_update(False, a)
            off_b, _ = self.run_update(False, b)
            self.assertFalse(same(off_a.actor.state_dict(), off_b.actor.state_dict()), kind)

    def test_critic_still_uses_overridden_rows(self):
        rows = [(3, 0), (4, 0), (5, 0)]
        rollout = self.rollout(rows)
        on, _ = self.run_update(True, rollout)
        off, _ = self.run_update(False, rollout)
        # critic loss/order are independent of the actor mask: the critic matches the unmasked update exactly
        self.assertTrue(same(on.critic.state_dict(), off.critic.state_dict()))
        self.assertFalse(same(on.actor.state_dict(), off.actor.state_dict()))
        changed = copy.deepcopy(rollout)
        changed['rewards'][4, 0] += 5.0                                         # reward on an overridden row
        on_changed, _ = self.run_update(True, changed)
        self.assertFalse(same(on.critic.state_dict(), on_changed.critic.state_dict()))
        self.assertFalse(same(on.actor.state_dict(), on_changed.actor.state_dict()))   # via GAE of earlier rows

    def test_minibatch_without_actor_rows_skips_actor_step(self):
        rows = [(3, 0), (4, 0), (5, 0)]
        # minibatch 1 makes single-row minibatches; it may stop on the KL guard after the first epoch
        receipt = self.updater(True, minibatch=1).update(self.rollout(rows))
        epochs = len(receipt['ppo_epochs'])
        self.assertGreaterEqual(epochs, 1)
        alive = 6 + 5 + 4 + 6
        steps = receipt['optimizer_steps']
        self.assertEqual(receipt['actor_mask_overridden']['minibatches_without_actor_rows'], epochs * len(rows))
        self.assertEqual(steps['ppo_actor']['executed'], epochs * (alive - len(rows)))
        self.assertEqual(steps['ppo_critic']['executed'], epochs * alive)

    def test_guards(self):
        with self.assertRaises(ValueError):
            SR.PPOUpdate(copy.deepcopy(self.actor), device='cpu', seed=1, minibatch=8, actor_mask_overridden=1)
        rollout = self.rollout([])
        del rollout['d_scan']
        with self.assertRaises(ValueError):
            self.updater(True).update(rollout)
        everything = self.rollout([(t, e) for t in range(6) for e in range(4)])
        with self.assertRaises(ValueError):
            self.updater(True).update(everything)


if __name__ == '__main__':
    unittest.main()
