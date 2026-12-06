"""Bounded CPU compaction preserves consumed episodic PPO rows and updates."""
import copy
import unittest
from unittest import mock

import numpy as np
import torch

from motar_vnext.imitation import success_replay as SR


COLUMNS = ('obs', 'states', 'actions', 'old_neglogp', 'old_mu', 'old_sigma', 'old_values')


def equal(a, b):
    if torch.is_tensor(a):
        return a.dtype == b.dtype and torch.equal(a, b)
    if isinstance(a, np.ndarray):
        return a.dtype == b.dtype and np.array_equal(a, b)
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


class PPOCPUMemoryTest(unittest.TestCase):
    def simple(self):
        alive = torch.tensor([[True, True, False], [True, False, True], [False, True, True]])
        rollout = {key: torch.arange(36, dtype=torch.float32).reshape(3, 3, 4).clone()+i
                   for i, key in enumerate(COLUMNS)}
        rollout['alive'] = alive
        return rollout

    def test_stable_rows_and_same_storage_with_bounded_copies(self):
        for chunk in (1, 2, 4, 32):
            rollout = self.simple()
            expected = rollout['obs'][rollout['alive']].clone()
            original = rollout['obs']
            indices = SR._cpu_compaction_inputs(rollout, COLUMNS, chunk, True)
            original_getitem = torch.Tensor.__getitem__
            sizes = []
            def getitem(tensor, index):
                if tensor.untyped_storage().data_ptr() == original.untyped_storage().data_ptr() and torch.is_tensor(index):
                    sizes.append(index.numel())
                return original_getitem(tensor, index)
            with mock.patch.object(torch.Tensor, '__getitem__', getitem):
                actual = SR._compact_cpu_rows_(original, indices, chunk)
            self.assertTrue(torch.equal(actual, expected))
            self.assertEqual(actual.untyped_storage().data_ptr(), original.untyped_storage().data_ptr())
            self.assertEqual(actual.storage_offset(), 0)
            self.assertTrue(sizes)
            self.assertLessEqual(max(sizes), chunk)

    def test_scalar_columns_and_all_alive(self):
        for alive in (torch.ones(4, 3, dtype=torch.bool), torch.tensor([[False, True], [True, False]])):
            source = torch.arange(alive.numel(), dtype=torch.float64).reshape(alive.shape).clone()
            expected = source[alive].clone()
            indices = alive.flatten().nonzero().flatten()
            self.assertTrue(torch.equal(SR._compact_cpu_rows_(source, indices, 1), expected))

    def test_guards_reject_before_modification_with_valid_controls(self):
        original = self.simple()
        for chunk in (0, 1, 4):
            result = SR._cpu_compaction_inputs(original, COLUMNS, chunk, True)
            self.assertEqual(result is None, chunk == 0)
        for chunk in (-1, True, False, 1.0, None, '16'):
            with self.assertRaises(ValueError):
                SR._cpu_compaction_inputs(original, COLUMNS, chunk, True)
        with self.assertRaises(ValueError):
            SR._cpu_compaction_inputs(original, COLUMNS, 1, False)
        mutations = [
            lambda r: r.update(obs=r['obs'].transpose(0, 1)),
            lambda r: r.update(obs=r['obs'].view_as(r['obs'])),
            lambda r: r.update(states=r['obs']),
            lambda r: r.update(external_alias=r['obs'].detach()),
            lambda r: r.update(obs=r['obs'].requires_grad_()),
            lambda r: r.update(alive=r['alive'].float()),
            lambda r: r.update(alive=torch.zeros_like(r['alive'])),
        ]
        for change in mutations:
            rollout = self.simple(); change(rollout)
            before = {k: v.clone() for k, v in rollout.items()}
            with self.assertRaises(ValueError):
                SR._cpu_compaction_inputs(rollout, COLUMNS, 2, True)
            self.assertTrue(all(torch.equal(before[k], v) for k, v in rollout.items()))
            self.assertEqual(set(before), set(rollout))

    def test_chunked_finite_checks_match_native_nan_inf_and_boundaries(self):
        tensor = torch.arange(45, dtype=torch.float32).reshape(9, 5)
        for chunk in (1, 4, 99):
            self.assertTrue(SR._finite_cpu_rows(tensor, chunk))
            for row in (0, 3, 4, 8):
                for invalid in (float('nan'), float('inf'), -float('inf')):
                    bad = tensor.clone(); bad[row, 2] = invalid
                    self.assertFalse(SR._finite_cpu_rows(bad, chunk))
        self.assertTrue(SR._finite_cpu_rows(torch.tensor(1.), 1))
        self.assertFalse(SR._finite_cpu_rows(torch.tensor(float('nan')), 1))

    def test_actual_ppo_state_adam_rng_receipt_exact_and_consumed(self):
        self.actual_update(0)

    def test_actual_ppo_plus16_replay_preserves_bank_rows_and_all_state(self):
        self.actual_update(16)

    def actual_update(self, replay_steps):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        actor = SR.ST.build_actor_model(seed=7001)
        reference = SR.PPOUpdate(actor, device='cpu', seed=7002, minibatch=8)
        compact = SR.PPOUpdate(copy.deepcopy(actor), device='cpu', seed=7002,
                               critic=copy.deepcopy(reference.critic), minibatch=8)
        compact.load_state_dict(reference.state_dict())
        original_actor = copy.deepcopy(reference.actor.state_dict())
        original_critic = copy.deepcopy(reference.critic.state_dict())
        g = torch.Generator().manual_seed(7003)
        t, n = 6, 4
        obs = torch.randn(t, n, 3112, generator=g)*.1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        states = torch.randn(t, n, 1071, generator=g)*.1
        with torch.random.fork_rng():
            torch.manual_seed(7004)
            action = SR.sample_action(reference.actor, obs.reshape(-1, 3112))
        rollout = dict(obs=obs, states=states, actions=action['actions'].reshape(t,n,4).clone(),
                       old_neglogp=action['neglogpacs'].reshape(t,n).clone(),
                       old_mu=action['mus'].reshape(t,n,4).clone(),
                       old_sigma=action['sigmas'].reshape(t,n,4).clone(),
                       old_values=reference.predict_value(states.reshape(-1,1071)).reshape(t,n).clone(),
                       rewards=torch.randn(t,n,generator=g)*.02)
        lengths = torch.tensor([6, 4, 1, 0])
        rollout['alive'] = torch.arange(t)[:, None] < lengths[None]
        next_alive = torch.cat([rollout['alive'][1:], torch.zeros(1,n,dtype=torch.bool)])
        rollout['done'] = rollout['alive'] & ~next_alive
        bank = SR.SuccessReplay(seed=7005)
        admission = bank.add_episode(obs[:, 0].numpy(), rollout['actions'][:, 0].numpy(), np.zeros(t, dtype=np.int64),
                outcome_code=3, contact_steps=0, episode_id='synthetic-control-success', bars=205,
                checkpoint_sha='a'*64, f_delta=np.zeros(t), d_latch=np.zeros(t,dtype=np.bool_),
                d_scan=np.zeros(t,dtype=np.bool_), d_enforced=np.zeros(t,dtype=np.bool_),
                alive=np.ones(t,dtype=np.bool_), route_excluded=False)
        self.assertTrue(admission['admitted'])
        self.assertGreater(len(bank), 0)
        compact_bank = copy.deepcopy(bank)
        original_bank_rows = copy.deepcopy(bank.episodes)
        # Invalid dead padding is never selected/validated by either path.
        rollout['obs'][~rollout['alive']] = float('nan')
        reference_rows, compact_rows = copy.deepcopy(rollout), copy.deepcopy(rollout)
        rng_before = torch.get_rng_state().clone()
        expected = reference.update(reference_rows, replay=bank, replay_steps=replay_steps, consume_rollout=True)
        actual = compact.update(compact_rows, replay=compact_bank, replay_steps=replay_steps,
                                consume_rollout=True, cpu_compaction_chunk_rows=3)
        self.assertFalse(expected.get('rollback'))
        self.assertGreater(expected['optimizer_steps']['ppo_actor']['accepted'], 0)
        self.assertGreater(expected['optimizer_steps']['ppo_critic']['accepted'], 0)
        self.assertEqual(len(expected['ppo_epochs']), 4)
        self.assertFalse(equal(original_actor, reference.actor.state_dict()))
        self.assertFalse(equal(original_critic, reference.critic.state_dict()))
        self.assertEqual(expected, actual)
        self.assertTrue(equal(reference.state_dict(), compact.state_dict()))
        self.assertTrue(equal(bank.state_dict(), compact_bank.state_dict()))
        self.assertTrue(equal(original_bank_rows, bank.episodes))
        self.assertTrue(equal(original_bank_rows, compact_bank.episodes))
        self.assertEqual(expected['replay_steps_done'], replay_steps)
        self.assertEqual(expected['optimizer_steps']['replay_actor']['accepted'], replay_steps)
        self.assertEqual(bank.draws, replay_steps*256)
        self.assertTrue(torch.equal(rng_before, torch.get_rng_state()))
        self.assertTrue(all(key not in compact_rows for key in COLUMNS))
        self.assertEqual(set(reference_rows), set(compact_rows))


if __name__ == '__main__':
    unittest.main()
