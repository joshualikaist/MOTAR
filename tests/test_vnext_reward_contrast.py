"""Pure parts of the L/P reward-contrast driver: pairing, order, resume, best selection, safety stop, labels."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import torch

from motar_vnext import outcome_reward as OR
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR
from tools import vnext_reward_contrast as RC

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_REWARD_CONTRAST_2026-12-07.json'


def tiny_plan(updates=4, every=2):
    return dict(
        arms=dict(L=dict(reward_version='legacy'), P=dict(reward_version='potential_v1', shaping_gamma=0.99)),
        ppo=dict(gamma=0.99, minibatch=8, actor_mask_overridden=True, success_replay=False),
        seeds=dict(initial_actor_seed=7001, initial_critic_seed=7002, optimizer_seed=7003,
                   collection_seed_base=7100, event_seed_base=7200),
        schedule=dict(updates_per_arm=updates, validate_every=every, steps=6),
        safety_stop=dict(training_batch_fraction=0.10),
        decision=dict(crash_max=0.02, tc_max=0.02, p_minus_l_min=0.03, mcnemar_alpha=0.05),
        population=dict(train=[dict(k=k, seed=500 + k, bars=165 + 3 * k, n=4, offset=0) for k in range(1, updates + 1)],
                        train_bars_range=[165, 205],
                        validation=[dict(seed=600, bars=170, n=4, offset=0), dict(seed=601, bars=205, n=4, offset=0)],
                        test=[dict(seed=700, bars=170, n=4, offset=0), dict(seed=701, bars=205, n=4, offset=0)]))


def make_updater():
    actor = ST.build_actor_model(seed=7001)
    return SR.PPOUpdate(actor, device='cpu', seed=7003, minibatch=8, actor_mask_overridden=True)


def table(n, success=0, crash=0, tc=0):
    return dict(n=n, crash=crash, target_collision=tc, success_rate=success / n, crash_rate=crash / n,
                target_collision_rate=tc / n, admissible_hold_entry=success, success_conditional_entry=1.0,
                intervention_share=0.1, safe_miss_rate=0.0, interv_steps_sum=10, share_steps_sum=100,
                contacts=dict(contact_episodes=0))


class FakeBackend:
    """Deterministic synthetic batches on the real actor/PPO update; no simulator."""
    T = 6

    def __init__(self, unsafe=None, perturb=None):
        self.unsafe = unsafe or set()
        self.perturb = perturb or set()
        self.collected = []

    def obs(self, seed, n):
        g = torch.Generator().manual_seed(seed)
        obs = torch.randn(self.T, n, 3112, generator=g) * .1
        obs[..., :2048] = (obs[..., :2048] > 0).float()
        return obs, torch.randn(self.T, n, 1071, generator=g) * .1

    def collect(self, updater, spec, directory, tag, reward_cfg, action_seed, next_spec=None):
        t, n = self.T, spec['n']
        obs, states = self.obs(spec['seed'], n)
        with torch.random.fork_rng():
            torch.manual_seed(action_seed)
            a = SR.sample_action(updater.actor, obs.reshape(-1, 3112))
        sign = 1.0 if reward_cfg.reward_version == 'legacy' else -1.0
        rollout = dict(obs=obs, states=states, actions=a['actions'].reshape(t, n, 4).clone(),
                       old_neglogp=a['neglogpacs'].reshape(t, n).clone(), old_mu=a['mus'].reshape(t, n, 4).clone(),
                       old_sigma=a['sigmas'].reshape(t, n, 4).clone(),
                       old_values=updater.predict_value(states.reshape(-1, 1071)).reshape(t, n).clone(),
                       rewards=sign * a['actions'].reshape(t, n, 4)[..., 0].clone())
        lengths = torch.tensor([6, 5, 3, 6])[:n]
        rollout['alive'] = torch.arange(t)[:, None] < lengths[None]
        nxt = torch.cat([rollout['alive'][1:], torch.zeros(1, n, dtype=torch.bool)])
        rollout['done'] = rollout['alive'] & ~nxt
        latch = torch.zeros(t, n, dtype=torch.bool)
        latch[3:, 0] = True
        rollout.update(d_latch=latch, d_scan=torch.zeros_like(latch), d_enforced=torch.zeros_like(latch))
        crash = n if (tag in self.unsafe) else 0
        self.collected.append((tag, spec['seed'], spec['bars'], action_seed))
        scene = 'scene-%d' % spec['seed'] + ('-x' if tag in self.perturb else '')
        record = dict(tag=tag, table=table(n, crash=crash), scene_digest=scene, compute_wall_s=0.0,
                      observation_digest='obs-%d' % spec['seed'] if spec['seed'] == 501 else tag,
                      reward_diagnostics=dict(means=dict(episode_return=float(rollout['rewards'].sum()))))
        return record, rollout, None, 'obs0-%d' % spec['seed']

    def evaluate(self, updater, spec, directory, tag, reward_cfg):
        n = spec['n']
        obs, _ = self.obs(spec['seed'], n)
        with torch.no_grad():
            mu = ST.latent_mu(updater.actor, obs[0])[:, 0]
        success = (mu > 0).tolist()
        outcome = [OR.SUCCESS if s else OR.TIMEOUT for s in success]
        per = dict(outcome=outcome, native_outcome=outcome, prior_route_excluded=[False] * n,
                   admissible_hold_entry=success)
        record = dict(tag=tag, seed=spec['seed'], bars=spec['bars'], offset=spec['offset'], per_env=per,
                      table=table(n, success=sum(success)), telemetry=dict(path=None), scene_digest='e%d' % spec['seed'])
        t = self.T
        small = dict(valid_alive=np.ones((t, n), bool), prior_route_excluded=np.zeros(n, bool),
                     hold=np.zeros((t, n), np.int64), judge_distance=np.full((t, n), 1.0),
                     judge_relative_speed=np.zeros((t, n)), judge_visible=np.ones((t, n), bool),
                     judge_clipped=np.zeros((t, n), bool), judge_final=np.ones((t, n), bool),
                     judge_safe=np.ones((t, n), bool), d_latch=np.zeros((t, n), bool), detected=np.ones((t, n), bool))
        return record, small


def states_equal(a, b):
    sa, sb = a.state_dict(), b.state_dict()
    return RC.tensor_digest(sa['actor']) == RC.tensor_digest(sb['actor']) and \
        RC.tensor_digest(sa['critic']) == RC.tensor_digest(sb['critic']) and \
        json.dumps(sa['actor_optimizer']['state'], default=lambda x: x.tolist()) == \
        json.dumps(sb['actor_optimizer']['state'], default=lambda x: x.tolist())


class RewardContrastTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)

    def runner(self, out, backend, plan=None, after_event=None):
        return RC.Runner(plan or tiny_plan(), out, backend, device='cpu', make_updater=make_updater,
                         source_sha='s', plan_sha256='p', after_event=after_event)

    def test_event_order_and_validation_points(self):
        plan = tiny_plan(5, 2)
        ids = [RC.event_id(e) for e in RC.events(plan)]
        self.assertEqual(ids[:5], ['validation_k00_shared', 'update_k01_L', 'update_k01_P', 'update_k02_L',
                                   'update_k02_P'])
        self.assertEqual(ids[5:7], ['validation_k02_L', 'validation_k02_P'])
        self.assertEqual(RC.validation_points(plan), [2, 4, 5])
        self.assertEqual(ids[-1], 'final_test')
        self.assertEqual(len(ids), 1 + 2 * 5 + 2 * 3 + 1)

    def test_scene_pairing_across_arms(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeBackend()
            self.runner(tmp, backend).run(max_events=5)
            pairs = backend.collected
            self.assertEqual([p[0] for p in pairs], ['update_k01_L', 'update_k01_P', 'update_k02_L', 'update_k02_P'])
            self.assertEqual(pairs[0][1:], pairs[1][1:])
            self.assertEqual(pairs[2][1:], pairs[3][1:])
            self.assertNotEqual(pairs[0][1:], pairs[2][1:])
            state = json.loads((Path(tmp) / 'STATE.json').read_text())
            self.assertEqual([u['scene_digest'] for u in state['arms']['L']['updates']],
                             [u['scene_digest'] for u in state['arms']['P']['updates']])

    def test_resume_equals_uninterrupted(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            full = self.runner(a, FakeBackend())
            result = full.run()
            self.assertEqual(result['verdict'], 'COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
            # paused run, then a crash in the middle of a later event, then resume to the end
            self.assertEqual(self.runner(b, FakeBackend()).run(max_events=3)['verdict'], 'PAUSED_DEV')

            class Crash(Exception):
                pass

            def boom(eid):
                if eid == 'update_k03_L':
                    raise Crash()
            with self.assertRaises(Crash):
                self.runner(b, FakeBackend(), after_event=boom).run(resume=True)
            # crash happened after the event was recorded: simulate a crash inside the next event instead
            partial = Path(b) / 'P' / 'update_k03_P_state.pth'
            partial.write_bytes(b'partial')
            resumed = self.runner(b, FakeBackend())
            resumed.run(resume=True)
            for arm in RC.ARMS:
                self.assertTrue(states_equal(full.updaters[arm], resumed.updaters[arm]), arm)
            sa = json.loads((Path(a) / 'STATE.json').read_text())
            sb = json.loads((Path(b) / 'STATE.json').read_text())
            self.assertEqual(sa['completed'], sb['completed'])
            self.assertEqual(sa['final']['macro_success'], sb['final']['macro_success'])
            self.assertEqual(sa['final']['decision'], sb['final']['decision'])
            for arm in RC.ARMS:
                self.assertEqual([h['summary'] for h in sa['arms'][arm]['history']],
                                 [h['summary'] for h in sb['arms'][arm]['history']])
            self.assertTrue(list(Path(b, 'P').glob('update_k03_P_state.pth.aborted_*')))
            # arms really diverged (non-vacuous equality)
            self.assertNotEqual(RC.tensor_digest(full.updaters['L'].actor.state_dict()),
                                RC.tensor_digest(full.updaters['P'].actor.state_dict()))
            # rotation keeps validation-point states and the newest state only
            kept = sorted(p.name for p in Path(a, 'L').glob('update_k*_state.pth'))
            self.assertEqual(kept, ['update_k02_L_state.pth', 'update_k04_L_state.pth'])

    def test_safety_stop_stops_one_arm_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeBackend(unsafe={'update_k02_P'})
            runner = self.runner(tmp, backend)
            runner.run()
            state = json.loads((Path(tmp) / 'STATE.json').read_text())
            self.assertEqual(state['arms']['P']['stopped']['k'], 2)
            self.assertIsNone(state['arms']['L']['stopped'])
            self.assertEqual(state['arms']['L']['k'], 4)
            self.assertEqual(state['arms']['P']['k'], 2)
            self.assertEqual([u.get('skipped') for u in state['arms']['P']['updates']][2:], ['ARM_STOPPED'] * 2)
            receipt = json.loads((Path(tmp) / 'P' / 'update_k02_P_UPDATE.json').read_text())
            self.assertEqual(receipt['update']['verdict'], 'SAFETY_STOP_DEV_P')
            self.assertIn('update_k04_L', [c[0] for c in backend.collected])
            self.assertNotIn('update_k03_P', [c[0] for c in backend.collected])
            # positive control: a below-threshold batch does not stop
            self.assertFalse(RC.unsafe_batch(table(656, crash=65), 656))
            self.assertTrue(RC.unsafe_batch(table(656, crash=66), 656))
            self.assertTrue(RC.unsafe_batch(table(656, tc=66), 656))

    def test_pairing_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, 'INVALID_PAIRING'):
                self.runner(tmp, FakeBackend(perturb={'update_k02_P'})).run()
            state = json.loads((Path(tmp) / 'STATE.json').read_text())
            self.assertIn('update_k02_L', state['completed'])
            self.assertNotIn('update_k02_P', state['completed'])
        with tempfile.TemporaryDirectory() as tmp:                      # positive control
            self.runner(tmp, FakeBackend()).run(max_events=3)
            receipt = json.loads((Path(tmp) / 'P' / 'update_k01_P_UPDATE.json').read_text())
            self.assertEqual(receipt['pairing'], dict(checked=True, scene=True, obs0=True, k1_whole_episode=True))

    def test_amended_rule_and_best_fallback(self):
        def entry(k, s, crash=0.0, tc=0.0):
            mk = dict(success_rate=s, crash_rate=crash, target_collision_rate=tc, intervention_share=0.1)
            return dict(k=k, summary={'170': dict(mk), '205': dict(mk)}, weights='w%d' % k)
        rule = dict(selection_abs_max=.02, selection_relative_margin=.01)
        history = [entry(0, .03, tc=.03), entry(6, .06, tc=.035), entry(12, .09, tc=.05)]
        self.assertIsNone(RC.best_entry(history))                       # original rule: nothing admissible
        best = RC.best_entry(history, rule)
        self.assertEqual((best['k'], best['initial_fallback']), (6, False))
        self.assertTrue(RC.best_entry([entry(0, .03, tc=.03), entry(6, .01, tc=.03)], rule)['initial_fallback'])

        def pol(s, crash=0.0, tc=0.0):
            n = 100
            succ = [True] * int(s * n) + [False] * (n - int(s * n))
            summary = {b: dict(success_rate=s, crash_rate=crash, target_collision_rate=tc) for b in ('170', '205')}
            return dict(summary=summary, success_by_density={'170': succ, '205': succ})
        a1 = dict(crash_max=.02, tc_max=.02, p_minus_l_min=.03, mcnemar_alpha=.05, relative_safety_margin=.01)
        d = RC.decide(dict(initial=pol(.03, tc=.03), L_final=pol(.03, tc=.03), P_final=pol(.07, tc=.035)), a1)
        self.assertEqual(d['contrast_label'], 'P_PROMISING_DEV')        # old rule would reject (TC 3.5 % > 2 %)
        self.assertEqual(d['safety_labels']['P_final'], 'SAFETY_ABOVE_2PCT')
        d = RC.decide(dict(initial=pol(.03), L_final=pol(.03, tc=.01), P_final=pol(.07, tc=.03)), a1)
        self.assertEqual(d['contrast_label'], 'NO_CLEAR_GAIN_DEV')       # TC 2 pp above L
        self.assertFalse(d['p_relative_safety_met'])
        d = RC.decide(dict(initial=pol(.03), L_final=pol(.03), P_final=pol(.07, tc=.01)), a1)
        self.assertEqual((d['contrast_label'], d['safety_labels']['P_final']), ('P_PROMISING_DEV', 'SAFETY_OK'))

    def test_committed_amendment_binds_plan(self):
        amend = PLAN_PATH.with_name('PLAN_REWARD_CONTRAST_A1_2026-12-07.json')
        if not amend.exists():
            self.skipTest('amendment not written yet')
        import hashlib
        sha = hashlib.sha256(PLAN_PATH.read_bytes()).hexdigest()
        plan = RC.apply_amendment(json.loads(PLAN_PATH.read_text()), json.loads(amend.read_text()), sha)
        RC.check_plan(plan)
        self.assertEqual(plan['decision']['relative_safety_margin'], 0.01)
        self.assertEqual(plan['decision']['p_minus_l_min'], 0.03)
        with self.assertRaises(ValueError):
            RC.apply_amendment(json.loads(PLAN_PATH.read_text()), json.loads(amend.read_text()), '0' * 64)

    def test_best_selection(self):
        def entry(k, s170, s205, crash=0.0, tc=0.0):
            mk = lambda s: dict(success_rate=s, crash_rate=crash, target_collision_rate=tc, intervention_share=0.1)
            return dict(k=k, summary={'170': mk(s170), '205': mk(s205)}, weights='w%d' % k)
        history = [entry(0, .05, .05), entry(6, .10, .08), entry(12, .30, .30, crash=.03), entry(18, .10, .08)]
        best = RC.best_entry(history)
        self.assertEqual(best['k'], 6)             # unsafe k=12 excluded; tie 6 vs 18 -> earlier
        self.assertEqual(RC.best_entry([entry(0, .05, .05)])['k'], 0)
        self.assertIsNone(RC.best_entry([entry(3, .9, .9, tc=.5)]))

    def test_gamma_and_plan_guards(self):
        plan = tiny_plan()
        self.assertIs(RC.check_plan(plan), plan)
        bad = copy.deepcopy(plan)
        bad['arms']['P']['shaping_gamma'] = 0.98
        with self.assertRaises(ValueError):
            RC.check_plan(bad)
        bad = copy.deepcopy(plan)
        bad['ppo']['gamma'] = 0.98
        bad['arms']['P']['shaping_gamma'] = 0.98
        with self.assertRaisesRegex(ValueError, 'GAE'):
            RC.check_plan(bad)
        bad = copy.deepcopy(plan)
        bad['ppo']['actor_mask_overridden'] = False
        with self.assertRaises(ValueError):
            RC.check_plan(bad)
        bad = copy.deepcopy(plan)
        bad['population']['test'][0]['seed'] = 600
        with self.assertRaises(ValueError):
            RC.check_plan(bad)
        self.assertEqual(RC.reward_config('L', plan), OR.RewardConfig())
        self.assertEqual(RC.reward_config('P', plan).reward_version, 'potential_v1')

    def test_decision_labels(self):
        def pol(succ170, succ205, crash=0.0):
            summary = {b: dict(success_rate=float(np.mean(s)), crash_rate=crash, target_collision_rate=0.0)
                       for b, s in (('170', succ170), ('205', succ205))}
            return dict(summary=summary, success_by_density={'170': succ170, '205': succ205})
        n = 100
        base = [True] * 5 + [False] * (n - 5)
        better = [True] * 20 + [False] * (n - 20)
        rule = dict(crash_max=.02, tc_max=.02, p_minus_l_min=.03, mcnemar_alpha=.05)
        d = RC.decide(dict(initial=pol(base, base), L_final=pol(better, better), P_final=pol(better, better)), rule)
        self.assertEqual((d['contrast_label'], d['learning_label']), ('NO_CLEAR_GAIN_DEV', 'L_PPO_LEARNS_DEV'))
        best = [True] * 30 + [False] * (n - 30)
        d = RC.decide(dict(initial=pol(base, base), L_final=pol(base, base), P_final=pol(best, best)), rule)
        self.assertEqual((d['contrast_label'], d['learning_label']), ('P_PROMISING_DEV', 'NO_LEARNING_DEV'))
        d = RC.decide(dict(initial=pol(base, base), L_final=pol(base, base), P_final=pol(best, best, crash=.03)), rule)
        self.assertEqual(d['contrast_label'], 'NO_CLEAR_GAIN_DEV')
        self.assertFalse(d['p_safety_met'])

    def test_entry_funnel_classifies_synthetic_episodes(self):
        t, n = 5, 4
        s = dict(valid_alive=np.ones((t, n), bool), prior_route_excluded=np.zeros(n, bool),
                 hold=np.zeros((t, n), np.int64), judge_distance=np.full((t, n), 2.0),
                 judge_relative_speed=np.zeros((t, n)), judge_visible=np.ones((t, n), bool),
                 judge_clipped=np.zeros((t, n), bool), judge_final=np.ones((t, n), bool),
                 judge_safe=np.ones((t, n), bool), d_latch=np.ones((t, n), bool), detected=np.ones((t, n), bool))
        s['judge_final'][:, 0] = False                       # env0 never FINAL
        s['judge_distance'][2, 1] = 0.5                      # env1 in band but too fast
        s['judge_relative_speed'][2, 1] = 0.8
        s['hold'][1:3, 2] = [1, 2]                           # env2 entered, broke at t=3 by distance
        s['judge_distance'][1:3, 2] = 0.5
        s['judge_distance'][3, 2] = 0.9
        s['hold'][:, 3] = [1, 2, 3, 4, 5]                    # env3 success
        out = RC.entry_funnel([dict(small=s, outcome=[OR.TIMEOUT, OR.TIMEOUT, OR.TIMEOUT, OR.SUCCESS], bars=170)])
        c = out['counts']['bars170']
        self.assertEqual((c['non_success'], c['never_entered'], c['entered_non_success']), (3, 2, 1))
        self.assertEqual(c['never_entered/never_final'], 1)
        self.assertEqual(c['never_entered/ever_final/rel_speed_gt_stop_at_closest'], 1)
        self.assertEqual(c['never_entered/ever_final/distance_never_le_entry_0.60'], 0)
        self.assertEqual(c['entered_non_success/broken/first_break/distance_gt_0.70'], 1)
        self.assertEqual(c['entered_non_success/broken/first_break/rel_speed_gt_stop'], 0)
        self.assertEqual(out['counts']['all']['success'], 1)

    def test_committed_plan_is_consistent(self):
        if not PLAN_PATH.exists():
            self.skipTest('plan not written yet')
        plan = json.loads(PLAN_PATH.read_text())
        RC.check_plan(plan)
        self.assertEqual(plan['schedule']['updates_per_arm'], 48)
        self.assertEqual(plan['schedule']['validate_every'], 6)
        self.assertEqual(RC.validation_points(plan), [6, 12, 18, 24, 30, 36, 42, 48])
        self.assertEqual(plan['initial_checkpoint']['sha256'],
                         '921e7fefc49b629093c8aa99f88bee79fabb3bdb18e97f3938a4349e1986710a')
        val = plan['population']['validation']
        self.assertEqual(sorted((c['bars'], c['n']) for c in val), [(170, 128)] * 2 + [(205, 128)] * 2)
        test = plan['population']['test']
        self.assertEqual(sum(c['n'] for c in test if c['bars'] == 170), 512)
        self.assertEqual(sum(c['n'] for c in test if c['bars'] == 205), 512)
        self.assertTrue(all(c['n'] == 656 for c in plan['population']['train']))
        smoke = RC.plan_for_mode(plan, True)
        RC.check_plan(smoke)
        self.assertEqual(smoke['schedule']['updates_per_arm'], 2)


if __name__ == '__main__':
    unittest.main()
