"""Bounded CPU controls for the two-arm search-reward driver (tools/vnext_search_train.py), with real PPO updates.

The fake backend writes RESULT.json like tools/vnext_success_replay.cell, so the parity checks read real files.
Every rejection test has a positive control in the same file.
"""
import copy
import dataclasses
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import torch

from motar_vnext import outcome_reward as OR
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR
from tools import vnext_reward_contrast as RC
from tools import vnext_search_train as S
from tools import vnext_watch_train as W


def make_updater():
    return SR.PPOUpdate(ST.build_actor_model(seed=11), device='cpu', seed=12, minibatch=256,
                        actor_mask_overridden=True)


def digest(*parts):
    return hashlib.sha256('|'.join(map(str, parts)).encode()).hexdigest()


def record(spec, outcomes, reward_cfg, rewards, obs_digest, critic_digest, tag):
    """A cell record with the fields the driver reads; the SEARCH arm's terms include 'search'."""
    n = spec['n']
    returns = np.asarray(rewards).sum(0)
    terms = dict(approach=returns.tolist(), first_sight=[0.] * n, watch=[0.] * n, terminal=[0.] * n, time=[0.] * n)
    if reward_cfg.reward_version == 'simple_search_v1':
        terms['search'] = [min(reward_cfg.simple_search_cap, float(i)) for i in range(n)]
    total = np.sum([np.asarray(v) for v in terms.values()], axis=0)
    success = [x == OR.SUCCESS for x in outcomes]
    table = dict(n=n, success=sum(success), success_rate=sum(success) / n,
                 crash=outcomes.count(OR.CRASH), crash_rate=outcomes.count(OR.CRASH) / n,
                 target_collision=outcomes.count(OR.TARGET_COLLISION),
                 target_collision_rate=outcomes.count(OR.TARGET_COLLISION) / n,
                 intervention_share=.1, interv_steps_sum=n, share_steps_sum=10 * n, contacts=dict(contact_episodes=0))
    return dict(seed=spec['seed'], bars=spec['bars'], offset=spec['offset'], tag=tag, table=table,
                per_env=dict(outcome=outcomes, native_outcome=outcomes, prior_route_excluded=[False] * n,
                             admissible_hold_entry=success, watch_steps=[10 if x else 0 for x in success],
                             watch_lost_frame=[2] * n, watch_lost_occlusion=[1] * n, watch_lost_distance=[3] * n,
                             t_first_det=[None if (i % 4 == 0 and not s) else 3. + i for i, s in enumerate(success)]),
                scene_digest=digest('scene', spec['seed'], spec['bars'], spec['offset']),
                observation_digest=obs_digest, critic_digest=critic_digest,
                config=dict(reward_cfg=dataclasses.asdict(reward_cfg)),
                reward_diagnostics=dict(terms_sum_matches_total=True, per_env_return=total.tolist(),
                                        per_env_discounted_return=(total * .9).tolist(), per_env_terms=terms,
                                        means=dict(episode_return=float(total.mean()),
                                                   **{k: float(np.mean(v)) for k, v in terms.items()})),
                native_episode_return=total.tolist(), native_reward_terms=copy.deepcopy(terms), compute_wall_s=0.)


class FakeBackend:
    """CPU stand-in for S.Backend. Observation and critic digests depend on the actor and critic in use, like the
    native cell's, so parity P2 is a real check. log: one entry per cell with the global seed in force."""

    def __init__(self, plan, unsafe_at=(), perturb_p2=False, bad_pair=False):
        self.plan, self.unsafe_at, self.perturb_p2, self.bad_pair = plan, set(unsafe_at), perturb_p2, bad_pair
        self.arm, self.log, self.k25_states = None, [], {}

    def set_arm(self, arm):
        if arm not in S.ARMS:
            raise ValueError(arm)
        self.arm = arm

    def reward_cfg(self):
        return S.reward_config(self.plan, self.arm)

    def join(self):
        pass

    def write(self, directory, tag, rec):
        (Path(directory) / tag).mkdir(parents=True, exist_ok=False)
        RC.write_x(Path(directory) / tag / 'RESULT.json', rec)

    def collect(self, updater, spec, directory, tag, reward_cfg, action_seed, next_spec=None):
        seed_in_force = torch.initial_seed()
        actor = RC.tensor_digest(updater.actor.state_dict())
        critic = RC.tensor_digest(updater.critic.state_dict())
        if tag.startswith('update_k25_'):
            self.k25_states[self.arm] = copy.deepcopy(updater.state_dict())
        self.log.append(dict(kind='collect', arm=self.arm, tag=tag, actor=actor, seed=seed_in_force))
        n, t = spec['n'], 4
        rng = torch.Generator().manual_seed(spec['seed'])
        obs = torch.randn(t, n, 3112, generator=rng) * .1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        states = torch.randn(t, n, 1071, generator=rng) * .1
        with torch.random.fork_rng():
            torch.manual_seed(action_seed)
            action = SR.sample_action(updater.actor, obs.reshape(-1, 3112))
        rewards = action['actions'].reshape(t, n, 4)[..., 0].clone() * .01
        if self.arm == 'SEARCH':   # stand-in for the search term; on the last step, because the SCAN row t=0 is
            rewards[-1] += .05 * (torch.arange(n) % 3)       # actor-masked and GAE only propagates backwards
        masks = torch.zeros(t, n, dtype=torch.bool)
        done = masks.clone(); done[-1] = True
        scan = masks.clone(); scan[0] = True
        rollout = dict(obs=obs, states=states, actions=action['actions'].reshape(t, n, 4).clone(),
                       old_neglogp=action['neglogpacs'].reshape(t, n).clone(),
                       old_mu=action['mus'].reshape(t, n, 4).clone(),
                       old_sigma=action['sigmas'].reshape(t, n, 4).clone(),
                       old_values=updater.predict_value(states.reshape(-1, 1071)).reshape(t, n).clone(),
                       rewards=rewards, alive=torch.ones_like(masks), done=done,
                       d_latch=masks.clone(), d_scan=scan, d_enforced=masks.clone())
        k = int(tag.split('_')[1][1:])
        outcomes = [OR.CRASH if (self.arm, k) in self.unsafe_at else OR.TIMEOUT] * n
        obs_digest = digest('obs', spec['seed'], actor, action_seed)
        if self.perturb_p2 and self.arm == 'SEARCH' and k == 25:
            obs_digest += '-perturbed'
        rec = record(spec, outcomes, self.reward_cfg(), rewards.numpy(), obs_digest, digest('critic', critic), tag)
        self.write(directory, tag, rec)
        return rec, rollout, None, None

    def evaluate(self, updater, spec, directory, tag, reward_cfg):
        seed_in_force = torch.initial_seed()
        actor = RC.tensor_digest(updater.actor.state_dict())
        self.log.append(dict(kind='evaluate', arm=self.arm, tag=tag, actor=actor, seed=seed_in_force))
        outcomes = [OR.SUCCESS if i % 2 else OR.TIMEOUT for i in range(spec['n'])]
        rec = record(spec, outcomes, self.reward_cfg(), np.zeros((4, spec['n'])), digest('obs', spec['seed'], actor),
                     digest('critic', RC.tensor_digest(updater.critic.state_dict())), tag)
        if self.bad_pair and 'final_test_SEARCH' in tag:
            rec['scene_digest'] += '-mismatch'
        self.write(directory, tag, rec)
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


class SearchTrainTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        self.plan = S.plan_for_mode(S.canonical_plan(), True)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        updater = make_updater()
        ref = RC.save_full(updater, self.tmp / 'initial_state.pth', arm='W', k=24)
        self.initial = dict(path=ref['path'], sha256=ref['sha256'], actor_digest=ref['actor_digest'], k=24)

    def runner(self, out, backend, **kwargs):
        Path(out).mkdir(exist_ok=True)
        return S.Runner(self.plan, out, backend, device='cpu', make_updater=make_updater, source_sha='source',
                        plan_sha256=S.PLAN_SHA256, smoke=True, initial_state=self.initial, **kwargs)

    # ------------------------------------------------------------------------------------------- plan
    def test_plan_contract_events_and_seeds(self):
        plan = S.canonical_plan()
        self.assertIs(S.check_plan(plan), plan)
        ids = [RC.event_id(e) for e in S.events(plan)]
        self.assertEqual(len(ids), 30)
        self.assertEqual(ids[0], 'validation_k24_CTRL')
        self.assertEqual(ids[-1], 'final_test')
        self.assertLess(ids.index('validation_k36_CTRL'), ids.index('update_k25_SEARCH'))
        for kind, k, arm in S.events(plan):
            if kind == 'update':
                self.assertEqual(S.event_seed(plan, (kind, k, arm)), S.event_seed(plan, (kind, k, 'CTRL')))
        # The parent's seeds: event index = position in the parent's 58-event list, action seed base 144000.
        parent = W.canonical_plan()
        parent_seed = {RC.event_id(e)[:-2]: parent['seeds']['event_seed_base'] + i
                       for i, e in enumerate(W.events(parent))}
        for kind, k, arm in S.events(plan)[:-1]:
            self.assertEqual(S.event_seed(plan, (kind, k, arm)), parent_seed['%s_k%02d' % (kind, k)])
        self.assertEqual([S.train_spec(plan, k) for k in range(25, 37)],
                         [W.train_spec(parent, k) for k in range(25, 37)])
        for bad_k in (24, 37):
            with self.assertRaises((ValueError, IndexError)):
                S.train_spec(plan, bad_k)
        # Every top-level and every nested field has a rejection control; the valid plan is accepted above.
        for key in plan:
            bad = copy.deepcopy(plan); bad[key] = None
            with self.subTest(key=key), self.assertRaises(ValueError):
                S.check_plan(bad)
        for section in ('ppo', 'resources', 'seeds', 'schedule', 'arms', 'common', 'search_term', 'launch'):
            for key in plan[section]:
                bad = copy.deepcopy(plan); bad[section][key] = None
                with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                    S.check_plan(bad)
        self.assertIs(S.check_plan(self.plan, True), self.plan)
        with self.assertRaises(ValueError):
            S.check_plan(self.plan, False)
        smoke_seeds = {c['seed'] for name in ('train', 'validation', 'test') for c in self.plan['population'][name]}
        self.assertTrue(all(149201 <= x <= 149499 for x in smoke_seeds))
        self.assertEqual([RC.event_id(e) for e in S.events(self.plan)],
                         ['validation_k24_CTRL', 'update_k25_CTRL', 'update_k26_CTRL', 'validation_k26_CTRL',
                          'update_k25_SEARCH', 'update_k26_SEARCH', 'validation_k26_SEARCH', 'final_test'])

    def test_arm_rewards_and_native_configuration(self):
        backend = S.Backend(self.plan, self.tmp, 'cpu', 120)
        with self.assertRaises(RuntimeError):
            backend.reward_cfg()
        with self.assertRaises(ValueError):
            backend.set_arm('W')
        spec = S.train_spec(self.plan, 25)
        for arm, version in (('CTRL', 'simple_v1'), ('SEARCH', 'simple_search_v1')):
            backend.set_arm(arm)
            cfg = backend.base_cfg(spec)
            self.assertEqual(cfg.reward_cfg.reward_version, version)
            self.assertEqual((cfg.outcome_cfg.success_rule, cfg.outcome_cfg.watch_los), ('watch_v1', 'corners'))
            self.assertEqual(dataclasses.asdict(cfg.planner_cfg),
                             dataclasses.asdict(dataclasses.replace(S.PA.PlannerConfig(), stop_hold_latch=False)))
            self.assertFalse(cfg.planner_cfg.recover_enable)
            self.assertEqual(cfg.filter_cfg.level, 'R6')
            self.assertTrue(cfg.compute_critic)
        self.assertEqual((cfg.reward_cfg.simple_k_search, cfg.reward_cfg.simple_search_cap), (5., 5.))

    def test_prepared_scenes_never_cross_arms(self):
        backend = S.Backend(self.plan, self.tmp, 'cpu', 120)
        spec = S.train_spec(self.plan, 26)
        backend.set_arm('CTRL')
        ctrl_key = backend.key(spec)
        backend.ready[ctrl_key] = 'ctrl-scene'
        backend.set_arm('CTRL')                                   # same arm: the prefetched scene is kept
        self.assertIn(ctrl_key, backend.ready)
        backend.set_arm('SEARCH')                                 # switch: dropped, and the key differs
        self.assertEqual(backend.ready, {})
        self.assertNotEqual(backend.key(spec), ctrl_key)
        self.assertEqual(backend.key(spec)[1:], ctrl_key[1:])

    def test_cell_checks_latch_and_the_arm_configuration(self):
        backend = S.Backend(self.plan, self.tmp, 'cpu', 120)
        spec = S.train_spec(self.plan, 25)
        backend.set_arm('SEARCH')

        def config(arm):
            return dict(reward_cfg=dataclasses.asdict(S.reward_config(self.plan, arm)),
                        outcome_cfg=dataclasses.asdict(S.outcome_config(self.plan)),
                        planner_cfg=dataclasses.asdict(S.planner_config(self.plan)))
        good = ({'config': config('SEARCH')}, {}, {'d_latch': np.zeros((1, 1), bool)}, None)
        with patch.object(backend, 'scene', return_value=(None, 0., None)), \
                patch.object(S.SRD, 'cell', return_value=good) as cell:
            backend._cell(None, spec, self.tmp, 'test', True, 1)
            kwargs = cell.call_args.kwargs
            self.assertEqual(kwargs['reward_cfg'].reward_version, 'simple_search_v1')
            self.assertFalse(kwargs['planner_cfg'].stop_hold_latch)
            self.assertEqual(kwargs['outcome_cfg'].success_rule, 'watch_v1')
            self.assertEqual(kwargs['telemetry_keys'], ())
        for bad in (({'config': config('CTRL')}, {}, {'d_latch': np.zeros((1, 1), bool)}, None),
                    ({'config': config('SEARCH')}, {}, {'d_latch': np.ones((1, 1), bool)}, None)):
            with self.subTest(), patch.object(backend, 'scene', return_value=(None, 0., None)), \
                    patch.object(S.SRD, 'cell', return_value=bad), self.assertRaisesRegex(RuntimeError, 'INVALID_RULE'):
                backend._cell(None, spec, self.tmp, 'test', True, 1)

    # ------------------------------------------------------------------------------------------- audit
    def test_reward_audit_term_set_is_checked(self):
        spec = S.train_spec(self.plan, 25)
        search, ctrl = S.reward_config(self.plan, 'SEARCH'), S.reward_config(self.plan, 'CTRL')
        outcomes = [OR.SUCCESS, OR.TIMEOUT] * 4
        rec_search = record(spec, outcomes, search, np.ones((4, 8)), 'o', 'c', 't')
        rec_ctrl = record(spec, outcomes, ctrl, np.ones((4, 8)), 'o', 'c', 't')
        self.assertEqual(W.reward_audit(rec_ctrl)['verdict'], 'PASS')
        self.assertEqual(W.reward_audit(rec_search, term_names=OR.SIMPLE_SEARCH_TERMS)['verdict'], 'PASS')
        with self.assertRaises(ValueError):                      # the default (simple_v1) refuses the extra term
            W.reward_audit(rec_search)
        with self.assertRaises(ValueError):
            W.reward_audit(rec_ctrl, term_names=OR.SIMPLE_SEARCH_TERMS)
        result = S.audit(rec_search, search)
        self.assertEqual(result['search_episode_sum']['max'], 5.)
        self.assertGreater(result['search_episode_sum']['at_cap'], 0)
        self.assertGreater(result['search_episode_sum']['positive'], 0)
        self.assertNotIn('search_episode_sum', S.audit(rec_ctrl, ctrl))
        with self.assertRaises(ValueError):
            S.audit(rec_search, ctrl)
        with self.assertRaises(ValueError):
            S.audit(rec_ctrl, search)
        for value in (5. + 1e-3, -1e-3, float('nan')):
            bad = copy.deepcopy(rec_search)
            for block in (bad['reward_diagnostics']['per_env_terms'], bad['native_reward_terms']):
                block['search'][1] = value
            total = np.sum([np.asarray(v) for v in bad['reward_diagnostics']['per_env_terms'].values()], axis=0)
            bad['reward_diagnostics']['per_env_return'] = total.tolist()
            bad['native_episode_return'] = total.tolist()
            with self.subTest(value=value), self.assertRaises(ValueError):
                S.audit(bad, search)

    # ------------------------------------------------------------------------------------------- runs
    def test_full_two_arm_run_starts_both_arms_from_the_same_state(self):
        out = self.tmp / 'run'
        backend = FakeBackend(self.plan)
        result = self.runner(out, backend).run()
        self.assertEqual(result['verdict'], 'COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
        state = json.loads((out / 'STATE.json').read_text())
        self.assertEqual(state['completed'], [RC.event_id(e) for e in S.events(self.plan)])
        self.assertEqual(state['skipped'], [])
        self.assertEqual(state['parity']['P1']['verdict'], 'SKIPPED_SMOKE')
        self.assertTrue(state['parity']['P2']['equal'])
        self.assertTrue((out / 'SEARCH/update_k25_SEARCH_PARITY_P2.json').is_file())
        # Both arms collect k25 with the identical full state (weights, Adam, RNG) = the initial state.
        initial = torch.load(self.initial['path'], map_location='cpu')['ppo']
        equal_state(self, backend.k25_states['CTRL'], backend.k25_states['SEARCH'])
        equal_state(self, backend.k25_states['CTRL'], initial)
        collects = {e['tag']: e for e in backend.log if e['kind'] == 'collect'}
        self.assertEqual(collects['update_k25_CTRL']['actor'], self.initial['actor_digest'])
        self.assertEqual(collects['update_k25_SEARCH']['actor'], self.initial['actor_digest'])
        self.assertNotEqual(collects['update_k26_CTRL']['actor'], self.initial['actor_digest'])
        self.assertNotEqual(collects['update_k26_SEARCH']['actor'], collects['update_k26_CTRL']['actor'])
        # The event seed is in force in every cell (the updater is built before seed_globals).
        for entry in backend.log:
            if entry['tag'].startswith('final_test'):
                self.assertEqual(entry['seed'], self.plan['seeds']['final_test_event_seed'])
            else:
                kind, k, arm = entry['tag'].split('_')[:3]
                self.assertEqual(entry['seed'], S.event_seed(self.plan, (kind, int(k[1:]), arm)), entry['tag'])
        # Final test: three distinct policies on identical cells, simple_v1 reward for every policy.
        final = [e for e in backend.log if e['tag'].startswith('final_test')]
        self.assertEqual(len(final), 3 * len(self.plan['population']['test']))
        self.assertEqual({e['arm'] for e in final}, {'CTRL'})
        self.assertEqual(len({e['actor'] for e in final}), 3)
        test_record = json.loads((out / 'final/final_test_SEARCH_0/RESULT.json').read_text())
        self.assertNotIn('search', test_record['reward_diagnostics']['per_env_terms'])
        final_record = json.loads((out / 'final/final_test_RESULT.json').read_text())
        decision = final_record['decision']
        self.assertEqual(decision['label'], 'NO_DETECTED_DIFFERENCE_DEV')
        self.assertEqual(decision['primary']['n'], 4 * len(self.plan['population']['test']))
        self.assertEqual(set(decision['vs_initial']), {'CTRL', 'SEARCH'})
        mechanism = decision['mechanism']
        self.assertEqual(set(mechanism['first_detection']), {'INITIAL', 'CTRL', 'SEARCH'})
        self.assertGreater(mechanism['first_detection']['SEARCH']['never_detected'], 0)
        self.assertGreater(mechanism['never_detected_timeouts']['SEARCH'], 0)
        self.assertEqual(final_record['policies']['SEARCH']['weights']['actor_digest'],
                         state['arms']['SEARCH']['checkpoint']['actor_digest'])
        # Rotation: superseded own states removed, current states and the borrowed initial state kept.
        for arm in S.ARMS:
            self.assertFalse((out / arm / ('update_k25_%s_state.pth' % arm)).exists())
            self.assertTrue(Path(state['arms'][arm]['checkpoint']['path']).is_file())
            self.assertEqual(state['arms'][arm]['k'], 26)
        self.assertEqual(RC.SI.sha_file(self.initial['path']), self.initial['sha256'])

    def test_resume_at_the_arm_switch_is_exact(self):
        full_out, part_out = self.tmp / 'full', self.tmp / 'part'
        self.runner(full_out, FakeBackend(self.plan)).run()
        paused = self.runner(part_out, FakeBackend(self.plan)).run(pause_after_event='validation_k26_CTRL')
        self.assertEqual(paused['verdict'], 'PAUSED_DEV')
        stray = part_out / 'SEARCH/update_k25_SEARCH'; stray.mkdir()
        self.runner(part_out, FakeBackend(self.plan)).run(resume=True)
        self.assertTrue(list((part_out / 'SEARCH').glob('update_k25_SEARCH.aborted_*')))
        full = json.loads((full_out / 'STATE.json').read_text())
        part = json.loads((part_out / 'STATE.json').read_text())
        for arm in S.ARMS:
            a = torch.load(full['arms'][arm]['checkpoint']['path'], map_location='cpu')['ppo']
            b = torch.load(part['arms'][arm]['checkpoint']['path'], map_location='cpu')['ppo']
            equal_state(self, a, b)
        decision = lambda out: json.loads((out / 'final/final_test_RESULT.json').read_text())['decision']
        self.assertEqual(decision(full_out), decision(part_out))
        bad = self.runner(part_out, FakeBackend(self.plan)); bad.source_sha = 'other'
        with self.assertRaisesRegex(RuntimeError, 'exact source'):
            bad.start(True)

    def test_parity_p2_rejects_a_different_first_collection(self):
        out = self.tmp / 'run'
        with self.assertRaisesRegex(RuntimeError, 'INVALID_PARITY: P2'):
            self.runner(out, FakeBackend(self.plan, perturb_p2=True)).run()
        state = json.loads((out / 'STATE.json').read_text())
        self.assertFalse(state['parity']['P2']['equal'])
        self.assertEqual(state['parity']['P2']['differ'], ['observation_digest'])
        self.assertEqual(state['arms']['SEARCH']['k'], 24)               # no SEARCH update was made
        self.assertNotIn('update_k25_SEARCH', state['completed'])
        RC.write_x(out / 'LAUNCH_00_ABORT.json', dict(verdict='INVALID_PARITY'))
        with self.assertRaisesRegex(RuntimeError, 'automatic resume is forbidden'):
            self.runner(out, FakeBackend(self.plan)).start(True)

    def test_parity_p1_reproduction_and_rejections(self):
        first = self.tmp / 'first'
        self.runner(first, FakeBackend(self.plan)).run(pause_after_event='validation_k24_CTRL')
        reference = self.tmp / 'reference'
        count = len(self.plan['population']['validation'])
        for i in range(count):
            (reference / ('cell_%d' % i)).mkdir(parents=True)
            shutil.copyfile(first / ('CTRL/validation_k24_CTRL_%d/RESULT.json' % i),
                            reference / ('cell_%d/RESULT.json' % i))
        pattern = str(reference / 'cell_%d/RESULT.json')
        ok = self.tmp / 'ok'
        self.runner(ok, FakeBackend(self.plan), k24_reference=pattern).run(pause_after_event='validation_k24_CTRL')
        check = json.loads((ok / 'STATE.json').read_text())['parity']['P1']
        self.assertEqual(check['verdict'], 'REPRODUCED')
        self.assertEqual(len(check['cells']), count)
        self.assertIn('reward_diagnostics.per_env_terms', check['cells'][0]['checked'])
        for name, change in (('per_env', lambda r: r['per_env']['outcome'].__setitem__(0, OR.CRASH)),
                             ('critic_digest', lambda r: r.pop('critic_digest')),
                             ('reward_diagnostics.per_env_return',
                              lambda r: r['reward_diagnostics']['per_env_return'].__setitem__(0, 1e-9))):
            bad_reference = self.tmp / ('bad_' + name)
            shutil.copytree(reference, bad_reference)
            path = bad_reference / 'cell_1/RESULT.json'
            data = json.loads(path.read_text()); change(data); path.write_text(json.dumps(data))
            out = self.tmp / ('run_' + name)
            with self.subTest(name=name), self.assertRaisesRegex(RuntimeError, 'INVALID_PARITY: P1'):
                self.runner(out, FakeBackend(self.plan), k24_reference=str(bad_reference / 'cell_%d/RESULT.json')).run()
            check = json.loads((out / 'STATE.json').read_text())['parity']['P1']
            self.assertEqual(check['verdict'], 'DIFFERS')
            self.assertEqual([c['cell'] for c in check['cells'] if not c['equal']], [1])
            self.assertIn(name, check['cells'][1]['differ'] + check['cells'][1]['missing'])

    def test_parity_function_on_identical_and_altered_records(self):
        spec = S.train_spec(self.plan, 25)
        a = record(spec, [OR.SUCCESS] * 8, S.reward_config(self.plan, 'CTRL'), np.ones((4, 8)), 'o', 'c', 'x')
        b = json.loads(json.dumps(a))
        self.assertTrue(S.parity(b, a, S.P1_KEYS, S.P1_DIAGNOSTIC_KEYS)['equal'])
        b['tag'] = 'other-tag'                                     # not a compared field
        self.assertTrue(S.parity(b, a, S.P1_KEYS, S.P1_DIAGNOSTIC_KEYS)['equal'])
        b['native_reward_terms']['time'][3] = .5
        self.assertEqual(S.parity(b, a, S.P1_KEYS, S.P1_DIAGNOSTIC_KEYS)['differ'], ['native_reward_terms'])

    def test_safety_stop_ends_only_the_stopping_arm(self):
        out = self.tmp / 'run'
        backend = FakeBackend(self.plan, unsafe_at={('CTRL', 26)})
        result = self.runner(out, backend).run()
        self.assertEqual(result['verdict'], 'COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
        state = json.loads((out / 'STATE.json').read_text())
        self.assertEqual(state['skipped'], ['validation_k26_CTRL'])
        self.assertEqual(state['arms']['CTRL']['stopped']['k'], 26)
        self.assertEqual(state['arms']['CTRL']['k'], 25)                # state before the stopping batch
        self.assertIsNone(state['arms']['SEARCH']['stopped'])
        self.assertEqual(state['arms']['SEARCH']['k'], 26)
        self.assertTrue(Path(state['arms']['CTRL']['checkpoint']['path']).is_file())
        final_record = json.loads((out / 'final/final_test_RESULT.json').read_text())
        self.assertTrue(final_record['decision']['label'].endswith('+CTRL_STOPPED_K26'))
        self.assertEqual(final_record['policies']['CTRL']['weights']['actor_digest'],
                         state['arms']['CTRL']['checkpoint']['actor_digest'])
        self.assertFalse([e for e in backend.log if e['tag'].startswith('validation_k26_CTRL')])
        self.assertTrue([e for e in backend.log if e['tag'].startswith('validation_k26_SEARCH')])

    def test_final_scene_mismatch_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'INVALID_PAIRING'):
            self.runner(self.tmp / 'run', FakeBackend(self.plan, bad_pair=True)).run()

    def test_invalid_event_is_not_committed(self):
        out = self.tmp / 'run'
        self.runner(out, FakeBackend(self.plan)).run(pause_after_event='update_k25_CTRL')
        before = json.loads((out / 'STATE.json').read_text())

        def invalid(_):
            raise RuntimeError('INVALID_HOST: injected check')
        with self.assertRaisesRegex(RuntimeError, 'INVALID_HOST'):
            self.runner(out, FakeBackend(self.plan), after_event=invalid).run(resume=True)
        self.assertEqual(json.loads((out / 'STATE.json').read_text()), before)

    # ------------------------------------------------------------------------------------------- decision
    def test_decision_labels(self):
        def policy(success, crash=0., detected=True):
            n = len(success)
            return dict(summary={'170': dict(crash_rate=crash, target_collision_rate=0.)},
                        episodes={'170': dict(success=success, outcome=[OR.SUCCESS if s else OR.TIMEOUT
                                                                         for s in success],
                                              detected=[detected or s for s in success],
                                              t_first_det=[2. if (detected or s) else None for s in success])})
        win, lose = [True] * 20, [False] * 20
        final = dict(INITIAL=policy(lose, detected=False), CTRL=policy(lose, detected=False), SEARCH=policy(win))
        stops = dict(CTRL=None, SEARCH=None)
        result = S.decide(final, stops, 60.)
        self.assertEqual(result['label'], 'SEARCH_BETTER_DEV')
        self.assertAlmostEqual(result['primary']['mcnemar_exact_p'], 2. ** -19)
        self.assertEqual(result['mechanism']['never_detected_timeouts'], dict(INITIAL=20, CTRL=20, SEARCH=0))
        self.assertEqual(result['mechanism']['first_detection']['CTRL']['censored_median_s'], 60.)
        self.assertEqual(result['mechanism']['outcome_counts']['SEARCH'], {'170': {'success': 20}})
        final['SEARCH']['summary']['170']['crash_rate'] = .03
        self.assertEqual(S.decide(final, stops, 60.)['label'], 'SEARCH_UNSAFE_DEV')
        final['SEARCH'], final['CTRL'] = policy(lose), policy(win)
        self.assertEqual(S.decide(final, stops, 60.)['label'], 'SEARCH_WORSE_DEV')
        final['SEARCH'] = policy(win)
        self.assertEqual(S.decide(final, dict(CTRL=dict(k=27), SEARCH=None), 60.)['label'],
                         'NO_DETECTED_DIFFERENCE_DEV+CTRL_STOPPED_K27')
        final['SEARCH'] = policy([True] * 3 + [False] * 17)              # 3 vs 0 discordant: p = 0.25
        final['CTRL'] = policy(lose)
        self.assertEqual(S.decide(final, stops, 60.)['label'], 'NO_DETECTED_DIFFERENCE_DEV')


if __name__ == '__main__':
    unittest.main()
