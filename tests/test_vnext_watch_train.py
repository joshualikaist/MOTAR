"""Bounded CPU controls for the watch_v1 driver, including real PPO resume."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import torch

from motar_vnext import outcome_reward as OR
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR
from motar_vnext.imitation.reward_diagnostics import reward_diagnostics
from tools import vnext_watch_train as W


def make_updater():
    return SR.PPOUpdate(ST.build_actor_model(seed=11), device='cpu', seed=12,
                        minibatch=256, actor_mask_overridden=True)


def record(spec, outcomes, rewards=None):
    n = spec['n']
    rewards = np.zeros((4, n)) if rewards is None else np.asarray(rewards)
    returns = rewards.sum(0)
    per_terms = dict(approach=returns.tolist(), first_sight=[0.] * n, watch=[0.] * n,
                     terminal=[0.] * n, time=[0.] * n)
    success = [x == OR.SUCCESS for x in outcomes]
    table = dict(n=n, success=sum(success), success_rate=sum(success) / n,
                 crash=outcomes.count(OR.CRASH), crash_rate=outcomes.count(OR.CRASH) / n,
                 target_collision=outcomes.count(OR.TARGET_COLLISION),
                 target_collision_rate=outcomes.count(OR.TARGET_COLLISION) / n,
                 intervention_share=.1, interv_steps_sum=n, share_steps_sum=10 * n,
                 contacts=dict(contact_episodes=0))
    return dict(seed=spec['seed'], bars=spec['bars'], offset=spec['offset'], tag='synthetic',
        table=table, per_env=dict(outcome=outcomes, native_outcome=outcomes,
            prior_route_excluded=[False] * n, admissible_hold_entry=success,
            watch_steps=[10 if x else 0 for x in success], watch_lost_frame=[2] * n,
            watch_lost_occlusion=[1] * n, watch_lost_distance=[3] * n),
        scene_digest='scene-%d-%d-%d' % (spec['seed'], spec['bars'], spec['offset']),
        reward_diagnostics=dict(terms_sum_matches_total=True, per_env_return=returns.tolist(),
            per_env_discounted_return=(rewards * (.99 ** np.arange(4))[:, None]).sum(0).tolist(),
            per_env_terms=per_terms, means=dict(episode_return=float(returns.mean()),
                                               **{k: float(np.mean(v)) for k, v in per_terms.items()})),
        native_episode_return=returns.tolist(), native_reward_terms=copy.deepcopy(per_terms), compute_wall_s=0.)


class Backend:
    def __init__(self, unsafe=False, bad_reward=False, bad_pair=False, latch=False):
        self.unsafe, self.bad_reward, self.bad_pair, self.latch = unsafe, bad_reward, bad_pair, latch
        self.actors, self.evaluated = [], []

    def collect(self, updater, spec, directory, tag, reward_cfg, action_seed, next_spec=None):
        self.actors.append(W.tensor_digest(updater.actor.state_dict()))
        n, t = spec['n'], 4
        rng = torch.Generator().manual_seed(spec['seed'])
        obs = torch.randn(t, n, 3112, generator=rng) * .1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        states = torch.randn(t, n, 1071, generator=rng) * .1
        with torch.random.fork_rng():
            torch.manual_seed(action_seed)
            action = SR.sample_action(updater.actor, obs.reshape(-1, 3112))
        rewards = action['actions'].reshape(t, n, 4)[..., 0].clone() * .01
        masks = torch.zeros(t, n, dtype=torch.bool)
        done = masks.clone(); done[-1] = True
        latch = masks.clone(); latch[0] = self.latch
        scan = masks.clone(); scan[0] = True
        rollout = dict(obs=obs, states=states, actions=action['actions'].reshape(t, n, 4).clone(),
            old_neglogp=action['neglogpacs'].reshape(t, n).clone(),
            old_mu=action['mus'].reshape(t, n, 4).clone(), old_sigma=action['sigmas'].reshape(t, n, 4).clone(),
            old_values=updater.predict_value(states.reshape(-1, 1071)).reshape(t, n).clone(),
            rewards=rewards, alive=torch.ones_like(masks), done=done,
            d_latch=latch, d_scan=scan, d_enforced=masks.clone())
        rec = record(spec, [OR.CRASH if self.unsafe else OR.TIMEOUT] * n, rewards.numpy())
        if self.bad_reward:
            rec['reward_diagnostics']['per_env_terms']['time'][0] = float('nan')
        return rec, rollout, None, None

    def evaluate(self, updater, spec, directory, tag, reward_cfg):
        self.evaluated.append((tag, W.tensor_digest(updater.actor.state_dict())))
        rec = record(spec, [OR.SUCCESS if i % 2 else OR.TIMEOUT for i in range(spec['n'])])
        if self.bad_pair and 'W_final' in tag:
            rec['scene_digest'] += '-mismatch'
        return rec, None


def equal_state(test, a, b):
    if torch.is_tensor(a):
        test.assertTrue(torch.equal(a, b))
    elif isinstance(a, dict):
        test.assertEqual(set(a), set(b))
        for key in a:
            equal_state(test, a[key], b[key])
    elif isinstance(a, (tuple, list)):
        test.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            equal_state(test, x, y)
    else:
        test.assertEqual(a, b)


class WatchTrainTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        self.plan = W.plan_for_mode(W.canonical_plan(), True)

    def runner(self, out, backend, **kwargs):
        return W.Runner(self.plan, out, backend, device='cpu', make_updater=make_updater,
                        source_sha='source', plan_sha256=W.PLAN_SHA256, smoke=True, **kwargs)

    def test_exact_plan_all_fields_and_smoke_population(self):
        plan = W.canonical_plan()
        self.assertIs(W.check_plan(plan), plan)
        self.assertEqual(len(W.events(plan)), 58)
        self.assertEqual([e[1] for e in W.events(plan) if e[0] == 'validation'], list(range(0, 49, 6)))
        # Every top-level field has a rejection control, including explanatory
        # strings and runtime/output/resource settings; valid plan is accepted.
        for key in plan:
            bad = copy.deepcopy(plan); bad[key] = None
            with self.subTest(key=key), self.assertRaises(ValueError):
                W.check_plan(bad)
        for section in ('ppo', 'resources', 'seeds', 'schedule', 'arm'):
            for key in plan[section]:
                bad = copy.deepcopy(plan); bad[section][key] = None
                with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                    W.check_plan(bad)
        self.assertIs(W.check_plan(self.plan, True), self.plan)
        with self.assertRaises(ValueError):
            W.check_plan(self.plan, False)
        cells = self.plan['population']['test']
        self.assertEqual([c['offset'] for c in cells[:4]], [0, 4, 8, 12])
        self.assertTrue(all(149001 <= c['seed'] <= 149104 for cells in self.plan['population'].values()
                            if isinstance(cells, list) and cells and isinstance(cells[0], dict) for c in cells))

    def test_native_watch_configuration_and_forbidden_latch(self):
        with tempfile.TemporaryDirectory() as tmp:
            native = W.NativeBackend(self.plan, tmp, 'cpu', 120)
            spec = W.train_spec(self.plan, 1)
            cfg = native.base_cfg(spec)
            self.assertEqual(cfg.outcome_cfg.success_rule, 'watch_v1')
            self.assertEqual(cfg.outcome_cfg.watch_los, 'corners')
            self.assertEqual(cfg.reward_cfg.reward_version, 'simple_v1')
            self.assertFalse(cfg.planner_cfg.stop_hold_latch)
            with patch.object(native, 'scene', return_value=(None, 0., None)), \
                    patch.object(W.SRD, 'cell', return_value=({}, {}, {'d_latch': np.zeros((1, 1), bool)}, None)) as cell:
                native._cell(None, spec, Path(tmp), 'test', False)
                self.assertFalse(cell.call_args.kwargs['planner_cfg'].stop_hold_latch)
                self.assertEqual(cell.call_args.kwargs['outcome_cfg'].watch_los, 'corners')
                self.assertEqual(cell.call_args.kwargs['telemetry_keys'], ())
            with patch.object(native, 'scene', return_value=(None, 0., None)), \
                    patch.object(W.SRD, 'cell', return_value=({}, {}, {'d_latch': np.ones((1, 1), bool)}, None)), \
                    self.assertRaises(RuntimeError):
                native._cell(None, spec, Path(tmp), 'test', False)

    def test_reward_audit_positive_and_negative_controls(self):
        spec = W.train_spec(self.plan, 1)
        rec = record(spec, [OR.SUCCESS, OR.TIMEOUT] * 4, np.ones((4, 8)))
        audit = W.reward_audit(rec)
        self.assertEqual(audit['verdict'], 'PASS')
        self.assertEqual(sum(v['n'] for v in audit['by_outcome'].values()), 8)
        self.assertEqual(len(audit['by_outcome']), 2)
        for value in (float('nan'), 1.0):
            bad = copy.deepcopy(rec); bad['reward_diagnostics']['per_env_terms']['time'][0] = value
            with self.assertRaises(ValueError):
                W.reward_audit(bad)

    def test_native_float32_drift_and_corruption_controls(self):
        spec = W.train_spec(self.plan, 1)
        n = spec['n']
        time_terms = np.full((600, n), -.005, dtype=np.float32)
        approach = np.zeros_like(time_terms); approach[0] = -15.5
        zeros = np.zeros_like(time_terms)
        rewards = approach + time_terms
        tape = dict(rewards=rewards, valid_alive=np.ones_like(rewards, dtype=bool),
                    prior_route_excluded=np.zeros(n, dtype=bool), reward_term_approach=approach,
                    reward_term_time=time_terms, reward_term_first_sight=zeros,
                    reward_term_watch=zeros, reward_term_terminal=zeros)
        rec = record(spec, [OR.TIMEOUT] * n)
        rec['reward_diagnostics'] = reward_diagnostics(tape)
        # Independent native arithmetic oracle: one float32 torch addition per
        # step, as in bench_batched (not torch's parallel reduction).
        def native_sum(values):
            total = torch.zeros(n, dtype=torch.float32)
            for row in values:
                total += torch.from_numpy(row)
            return total.tolist()
        rec['native_episode_return'] = native_sum(rewards)
        rec['native_reward_terms'] = {k: native_sum(tape['reward_term_' + k])
                                      for k in rec['reward_diagnostics']['per_env_terms']}
        audit = W.reward_audit(rec)
        self.assertEqual(audit['native_sum_mode'], 'exact_sequential_float32')
        self.assertGreater(audit['max_native_float64_difference'], .0004)
        legacy = copy.deepcopy(rec); del legacy['reward_diagnostics']['native_float32']
        with self.assertRaises(ValueError):
            W.reward_audit(legacy)
        for part in ('return', 'term', 'telemetry', 'replay'):
            bad = copy.deepcopy(rec)
            if part == 'return':
                bad['native_episode_return'][0] += .001
            elif part == 'term':
                bad['native_reward_terms']['time'][0] += .001
            elif part == 'telemetry':
                bad['reward_diagnostics']['per_env_return'][0] += .01
            else:
                bad['reward_diagnostics']['native_float32']['episode_return'][0] = float('nan')
            with self.subTest(part=part), self.assertRaises(ValueError):
                W.reward_audit(bad)

    def test_rotation_preserves_borrowed_prefix_checkpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); out = root / 'run'; out.mkdir()
            borrowed = root / 'old_checkpoint.pth'; borrowed.write_bytes(b'old raw')
            owned = out / 'superseded.pth'; owned.write_bytes(b'owned obsolete')
            runner = self.runner(out, Backend())
            runner.state = dict(checkpoint=dict(path=str(out / 'latest.pth')),
                initial_checkpoint=dict(path=str(out / 'initial.pth')), best=None,
                updates=[dict(checkpoint=dict(path=str(borrowed))),
                         dict(checkpoint=dict(path=str(owned)))],
                history=[dict(weights=dict(path=str(borrowed)))])
            runner.rotate()
            self.assertEqual(borrowed.read_bytes(), b'old raw')
            self.assertFalse(owned.exists())
            self.assertNotIn('rotated', runner.state['updates'][0])
            self.assertNotIn('rotated', runner.state['history'][0])
            self.assertTrue(runner.state['updates'][1]['rotated'])

    def test_failed_first_audit_and_latch_prevent_any_update(self):
        for backend in (Backend(bad_reward=True), Backend(latch=True)):
            with tempfile.TemporaryDirectory() as tmp:
                runner = self.runner(tmp, backend)
                with self.assertRaises((ValueError, RuntimeError)):
                    runner.run()
                self.assertEqual(runner.updater.updates_attempted, 0)
                self.assertEqual(runner.state['k'], 0)

    def test_safety_stops_before_update_and_keeps_prior_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = self.runner(tmp, Backend(unsafe=True))
            result = runner.run()
            self.assertEqual(result['verdict'], 'SAFETY_STOP_DEV')
            self.assertEqual(runner.updater.updates_attempted, 0)
            self.assertEqual(runner.state['k'], 0)
            self.assertIsNone(runner.state['final'])
            self.assertEqual(runner.state['checkpoint'], runner.state['initial_checkpoint'])
            self.assertTrue((Path(tmp) / 'W/update_k01_W_FIRST_BATCH_AUDIT.json').is_file())

    def test_real_ppo_resume_exact_and_continuous_no_incumbent_restore(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            back_a, back_b = Backend(), Backend()
            full = self.runner(a, back_a); full.run()
            partial = self.runner(b, back_b)
            paused = partial.run(pause_after_event='update_k01_W')
            self.assertEqual(paused['verdict'], 'PAUSED_DEV')
            actor_after_one = W.tensor_digest(partial.updater.actor.state_dict())
            self.assertNotEqual(actor_after_one, back_b.actors[0])
            # A partial next-event result is preserved and the event reruns from
            # last completed state, with exact Adam and RNG (not only weights).
            stray = Path(b) / 'W/update_k02_W_partial'; stray.mkdir()
            resumed = self.runner(b, back_b); resumed.run(resume=True)
            equal_state(self, full.updater.state_dict(), resumed.updater.state_dict())
            self.assertEqual(back_b.actors[1], actor_after_one)
            self.assertEqual(resumed.updater.updates_attempted, 2)
            self.assertTrue(list((Path(b) / 'W').glob('update_k02_W_partial.aborted_*')))
            self.assertFalse((Path(b) / 'W/update_k01_W_state.pth').exists())
            self.assertTrue(Path(resumed.state['checkpoint']['path']).is_file())
            self.assertTrue(Path(resumed.state['initial']['weights']['path']).is_file())
            self.assertIn('final_vs_initial_pooled', resumed.state['final']['decision'])
            bad = self.runner(b, Backend()); bad.source_sha = 'other'
            with self.assertRaises(RuntimeError):
                bad.start(True)

    def test_final_scene_mismatch_rejected_with_valid_positive_full_run_above(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, 'INVALID_PAIRING'):
                self.runner(tmp, Backend(bad_pair=True)).run()

    def test_invalid_event_not_committed_and_invalid_launch_cannot_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.runner(tmp, Backend()).run(pause_after_event='validation_k00_W')
            before = json.loads((Path(tmp) / 'STATE.json').read_text())
            def invalid(_):
                raise RuntimeError('INVALID_HOST: injected check')
            with self.assertRaisesRegex(RuntimeError, 'INVALID_HOST'):
                self.runner(tmp, Backend(), after_event=invalid).run(resume=True)
            self.assertEqual(json.loads((Path(tmp) / 'STATE.json').read_text()), before)
            W.write_x(Path(tmp) / 'LAUNCH_00_ABORT.json', dict(verdict='INVALID_HOST'))
            with self.assertRaisesRegex(RuntimeError, 'automatic resume is forbidden'):
                self.runner(tmp, Backend()).start(True)

    def test_decision_exact_mcnemar_and_safety(self):
        summary = lambda rate: {'170': dict(success_rate=rate, crash_rate=0., target_collision_rate=0.),
                                '205': dict(success_rate=rate, crash_rate=0., target_collision_rate=0.)}
        initial = dict(summary=summary(0.), success_by_density={'170': [False] * 16, '205': [False] * 16})
        final = dict(summary=summary(1.), success_by_density={'170': [True] * 16, '205': [True] * 16})
        data = dict(initial=initial, W_final=final)
        self.assertEqual(W.decide(data)['label'], 'W_LEARNS_DEV')
        self.assertAlmostEqual(W.decide(data)['final_vs_initial_pooled']['mcnemar_exact_p'], 2. ** -31)
        final['summary']['170']['crash_rate'] = .03
        self.assertEqual(W.decide(data)['label'], 'W_UNSAFE_DEV')
        final['success_by_density'] = copy.deepcopy(initial['success_by_density'])
        self.assertEqual(W.decide(data)['label'], 'NO_LEARNING_DEV')


if __name__ == '__main__':
    unittest.main()
