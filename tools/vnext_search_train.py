#!/usr/bin/env python3
"""DEV two-arm PPO continuation from the k24 watch_v1 state (D-2026-12-08-2).

CTRL = simple_v1; SEARCH = simple_search_v1 (simple_v1 plus a capped pre-detection search term,
motar_vnext/outcome_reward.py). Plan, bound by SHA-256:
docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json (human plan beside it), with its
pre-data amendments PLAN_SEARCH_REWARD_A1_2026-12-08.json (P1 reference hashes; a relative safety test) and
PLAN_SEARCH_REWARD_A2_2026-12-08.json (D-2026-12-08-3: SEARCH within CRASH 2 % and TARGET_COLLISION 10 % at each
density; A1's relative test reported only).

One launch runs every event in order:
  CTRL validation k24 (parity P1: equals the recorded k24 validation), CTRL updates 25..36 with validation 30 and 36,
  SEARCH updates 25..36 (parity P2: its k25 collection equals CTRL's) with validation 30 and 36, then the final test of
  INITIAL (k24), CTRL and SEARCH on fresh scenes and the decision the plan fixes.
Both arms start from the same full k24 state (actor, critic, both Adam states, updater RNG) and use the parent plan's
scenes, action seeds and event seeds, so they differ only in the reward. Every update or validation starts from a fresh
updater holding the arm's durable full state (the parent driver's exact resume semantics), built before the event seed
is set (the actor constructor reseeds torch), so neither an arm switch nor a resume point changes any computation.
Every event is durable; --resume continues after the last completed event with the same source, plan bytes and mode.
A batch with CRASH or TC >= 10 % stops that arm before its update (its final policy is the state before the batch);
the other arm and the final test still run.

Reused: tools.vnext_watch_train (native cell path, reward audit, watch metrics),
tools.vnext_reward_contrast (full PPO state save/load, density summary, paired McNemar, kernel log).
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

import numpy as np
import torch

from tools import vnext_reward_contrast as RC
from tools import vnext_scene_preparation as PREP
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD
from tools import vnext_watch_train as WT
from tools.runtime_fingerprint import runtime_fingerprint
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json'
PLAN_SHA256 = '3ae2fd58b0d8ad86b080cda7b663979a6fffab55dd8e5e1becf736c5cf26662f'
# Pre-data amendments, merged in this order at load; the plan bytes are unchanged. A1 (review r1): P1 reference
# hashes and a relative safety test. A2 (user rule D-2026-12-08-3): absolute caps decide, A1's test is reported only.
AMENDMENTS = (
    ('A1', ROOT / 'docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A1_2026-12-08.json',
     'ecc50103bb693c49dcc1a63520baf860172105e3d3c8ee74db7b8d79114da341'),
    ('A2', ROOT / 'docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.json',
     '570a258c8ba8e3fba39b9ffba4fa2fb4978afb063312a7e6f9b2d4b2bfa74f42'),
)
SAFETY_RULE = 'absolute_caps_v2'
SAFETY_CAPS = dict(crash=0.02, target_collision=0.10)   # the plan's CRASH bar; TC: D-2026-12-08-3, the last line
RELATIVE_RULE = 'relative_paired_mcnemar_v1'            # amendment A1's test, reported only since A2
BOOT_ID = Path('/proc/sys/kernel/random/boot_id')
STATE_FORMAT = 'vnext-search-reward-state-v1'
ARMS = ('CTRL', 'SEARCH')
P1_KEYS = ('per_env', 'scene_digest', 'observation_digest', 'critic_digest', 'native_episode_return',
           'native_reward_terms')
P1_DIAGNOSTIC_KEYS = ('per_env_terms', 'per_env_return')
P2_KEYS = ('per_env', 'scene_digest', 'observation_digest', 'critic_digest')
SEARCH_CAP_SLACK = 1e-4
write_x = RC.write_x


# ----------------------------------------------------------------------------------------------- plan
def canonical_plan():
    """The committed plan with its pre-data amendments merged in order (A1, then A2): decision fields and the P1
    reference hashes. Each amendment is bound by SHA-256, amends exactly the plan and the amendments before it, and
    restates every decision field an earlier amendment set, so no superseded wording survives the merge."""
    if SI.sha_file(PLAN) != PLAN_SHA256:
        raise ValueError('canonical plan bytes changed; a dated amendment is required')
    plan = json.loads(PLAN.read_text())
    bound, records, earlier = [(str(PLAN.relative_to(ROOT)), PLAN_SHA256)], [], set()
    for name, path, sha in AMENDMENTS:
        if SI.sha_file(path) != sha:
            raise ValueError('amendment %s bytes changed' % name)
        amendment = json.loads(path.read_text())
        amends = amendment['amends'] if isinstance(amendment['amends'], list) else [amendment['amends']]
        if amendment['id'] != path.stem or [(a['path'], a['sha256']) for a in amends] != bound:
            raise ValueError('amendment %s does not amend the plan and the amendments before it' % name)
        if not earlier <= set(amendment['decision']):
            raise ValueError('amendment %s leaves earlier decision fields unrestated' % name)
        plan['decision'].update(amendment['decision'])
        if 'p1_reference_sha256' in amendment:
            plan['k24_reference']['sha256'] = list(amendment['p1_reference_sha256'])
        relative = str(path.relative_to(ROOT))
        records.append(dict(id=amendment['id'], path=relative, sha256=sha))
        bound.append((relative, sha))
        earlier |= set(amendment['decision'])
    plan['amendments'] = records
    return plan


def plan_for_mode(plan, smoke=False):
    out = copy.deepcopy(plan)
    if not smoke:
        return out
    o, s = plan['smoke']['overrides'], plan['seeds']['smoke']
    out['schedule'].update(last_update=o['schedule.last_update'], validate_at=o['schedule.validate_at'],
                           steps=o['schedule.steps'])
    out['seeds'].update(collection_seed_base=s['collection_seed_base'], event_seed_base=s['event_seed_base'],
                        final_test_event_seed=s['final_test_event_seed'])
    first, last = plan['schedule']['first_update'], o['schedule.last_update']
    out['population']['train'] = [dict(k=e['k'], seed=s['train_scene_base'] + i, bars=e['bars'], n=o['train n'],
                                       offset=0)
                                  for i, e in enumerate(plan['population']['train'][:last - first + 1])]
    for name, base in (('validation', s['validation_base']), ('test', s['test_base'])):
        n = o[name + ' n']
        seeds = {seed: base + i for i, seed in enumerate(sorted({c['seed'] for c in plan['population'][name]}))}
        out['population'][name] = [dict(seed=seeds[c['seed']], bars=c['bars'], n=n, offset=c['offset'] // c['n'] * n)
                                   for c in plan['population'][name]]
    keys = []                                  # the smoke's own (kind, k) order from 0, under the fresh smoke base
    for kind, k, _ in events(out):
        key = '%s_k%02d' % (kind, k)
        if kind != 'final_test' and key not in keys:
            keys.append(key)
    out['seeds']['event_index'] = {key: i for i, key in enumerate(keys)}
    return out


def reward_config(plan, arm):
    reward = dict(plan['arms'][arm]['reward'])
    return OR.RewardConfig(reward_version=reward.pop('reward_version'), **reward)


def outcome_config(plan):
    return OR.OutcomeConfig(**plan['common']['outcome'])


def planner_config(plan):
    return dataclasses.replace(PA.PlannerConfig(), **plan['common']['planner'])


def check_plan(plan, smoke=False):
    expected = plan_for_mode(canonical_plan(), smoke)
    # JSON canonicalisation keeps bool/int distinctions and detects missing, extra and altered nested fields.
    if json.dumps(plan, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('plan differs from its immutable canonical contract or declared smoke transform')
    parent_ref = plan['parent_plan']
    if SI.sha_file(ROOT / parent_ref['path']) != parent_ref['sha256'] or parent_ref['sha256'] != WT.PLAN_SHA256:
        raise ValueError('parent plan bytes differ')
    parent = WT.canonical_plan()
    s = plan['schedule']
    if (s['first_update'] != plan['initial_state']['k'] + 1 or s['last_update'] < s['first_update']
            or not set(s['validate_at']) <= set(range(s['first_update'], s['last_update'] + 1))):
        raise ValueError('schedule does not continue the initial state')
    if plan['ppo'] != parent['ppo'] or plan['resources'] != parent['resources']:
        raise ValueError('PPO or resources differ from the parent plan')
    if plan['safety_stop'] != parent['safety_stop'] or plan['common']['outcome'] != parent['arm']['outcome'] \
            or plan['common']['planner'] != parent['arm']['planner']:
        raise ValueError('safety stop, outcome or planner differ from the parent plan')
    construction = plan['seeds']['updater_construction']
    if (construction['actor_and_critic_seed'], construction['optimizer_seed']) != \
            (parent['seeds']['initial_critic_seed'], parent['seeds']['optimizer_seed']):
        raise ValueError('updater constructor seeds differ from the parent plan')
    ks = list(range(s['first_update'], s['last_update'] + 1))
    if [e['k'] for e in plan['population']['train']] != ks:
        raise ValueError('training scenes do not cover the scheduled updates')
    if not smoke:
        if plan['population']['train'] != parent['population']['train'][ks[0] - 1:ks[-1]]:
            raise ValueError('training scenes differ from the parent plan')
        if plan['population']['validation'] != parent['population']['validation']:
            raise ValueError('validation cells differ from the parent plan')
        if plan['k24_reference']['cells'] != list(range(len(plan['population']['validation']))):
            raise ValueError('k24 reference cells differ from the validation cells')
        if len(plan['k24_reference']['sha256']) != len(plan['k24_reference']['cells']):
            raise ValueError('every k24 reference cell needs a bound SHA-256')
        used = {c['seed'] for name in ('train', 'validation', 'test') for c in parent['population'][name]}
        if {c['seed'] for c in plan['population']['test']} & used:
            raise ValueError('final-test seeds are not fresh')
        if plan['seeds']['collection_seed_base'] != parent['seeds']['collection_seed_base'] \
                or plan['seeds']['event_seed_base'] != parent['seeds']['event_seed_base']:
            raise ValueError('action or event seeds differ from the parent plan')
        parent_ids = [RC.event_id(e) for e in WT.events(parent)]
        for key, index in plan['seeds']['event_index'].items():
            if parent_ids[index] != key + '_W':
                raise ValueError('event seed index differs from the parent event list: ' + key)
    needed = {'%s_k%02d' % e[:2] for e in events(plan) if e[0] != 'final_test'}
    if not needed <= set(plan['seeds']['event_index']):
        raise ValueError('an event has no planned seed')
    if plan['arm_order'] != list(ARMS) or set(plan['arms']) != set(ARMS):
        raise ValueError('arms must be CTRL then SEARCH')
    ctrl, search = reward_config(plan, 'CTRL'), reward_config(plan, 'SEARCH')
    if ctrl.reward_version != 'simple_v1' or search.reward_version != 'simple_search_v1':
        raise ValueError('arm reward versions differ from the plan')
    simple = {k: getattr(OR.RewardConfig(), k) for k in OR.SIMPLE_FIELDS}
    if {k: getattr(ctrl, k) for k in OR.SIMPLE_FIELDS} != simple or \
            {k: getattr(search, k) for k in OR.SIMPLE_FIELDS} != simple:
        raise ValueError('simple_v1 coefficients differ from their defaults')
    term = plan['search_term']
    if (search.simple_k_search, search.simple_search_cap) != (term['k'], term['cap']) or term['k'] <= 0:
        raise ValueError('search coefficients differ from the plan')
    gae = inspect.signature(SR.finite_horizon_gae).parameters
    if gae['gamma'].default != plan['ppo']['gamma'] or gae['lam'].default != plan['ppo']['gae_lambda']:
        raise ValueError('PPO GAE defaults differ from the plan')
    launch = plan['launch']
    if not (0 < launch['internal_limit_s'] < launch['hard_limit_s']) \
            or not launch['command'].startswith('timeout -k 30 %d ' % launch['hard_limit_s']):
        raise ValueError('launch limits are inconsistent')
    rule = plan['decision']
    condition, report = rule['safety_condition'], rule['relative_safety_report']
    if (condition['id'] != SAFETY_RULE or condition['policy'] != 'SEARCH'
            or condition['events'] != ['crash', 'target_collision'] or condition['per_density'] is not True
            or rule['absolute_safety_caps'] != SAFETY_CAPS
            or report['id'] != RELATIVE_RULE or report['decisive'] is not False or not 0 < report['alpha'] < 1):
        raise ValueError('decision rule differs from amendment A2')
    return plan


def events(plan):
    s = plan['schedule']
    out = [('validation', s['first_update'] - 1, 'CTRL')]
    for arm in plan['arm_order']:
        for k in range(s['first_update'], s['last_update'] + 1):
            out.append(('update', k, arm))
            if k in s['validate_at']:
                out.append(('validation', k, arm))
    out.append(('final_test', s['last_update'], 'all'))
    return out


def event_seed(plan, event):
    """The parent's seed for the same (kind, k), identical in both arms; the final test has its own."""
    kind, k, _ = event
    if kind == 'final_test':
        return plan['seeds']['final_test_event_seed']
    return plan['seeds']['event_seed_base'] + plan['seeds']['event_index']['%s_k%02d' % (kind, k)]


def train_spec(plan, k):
    """The training scene of update k (this plan's list starts at first_update, not at k=1 as in RC.train_spec)."""
    spec = plan['population']['train'][k - plan['schedule']['first_update']]
    if spec['k'] != k:
        raise ValueError('training scene index mismatch')
    return dict(seed=spec['seed'], bars=spec['bars'], n=spec['n'], offset=spec['offset'])


# ----------------------------------------------------------------------------------------------- checks
def canonical(value):
    return json.dumps(value, sort_keys=True)


def load_record(path):
    return json.loads(Path(path).read_text())


def parity(record, reference, keys, diagnostic_keys=()):
    """Exact equality of the named fields of two RESULT.json records, both read from disk (same writer)."""
    checked, differ, missing = [], [], []
    for key in keys:
        checked.append(key)
        if key not in record or key not in reference:
            missing.append(key)
        elif canonical(record[key]) != canonical(reference[key]):
            differ.append(key)
    for key in diagnostic_keys:
        name = 'reward_diagnostics.' + key
        checked.append(name)
        a, b = record.get('reward_diagnostics', {}), reference.get('reward_diagnostics', {})
        if key not in a or key not in b:
            missing.append(name)
        elif canonical(a[key]) != canonical(b[key]):
            differ.append(name)
    return dict(equal=not differ and not missing, checked=checked, differ=differ, missing=missing)


def audit(record, reward_cfg):
    """WT.reward_audit with the arm's exact term set, plus the search bounds (0 <= episode sum <= cap)."""
    search = reward_cfg.reward_version == 'simple_search_v1'
    try:
        result = WT.reward_audit(record, term_names=OR.SIMPLE_SEARCH_TERMS if search else OR.SIMPLE_TERMS)
    except ValueError as error:
        raise ValueError('INVALID_PARITY: P3 %s' % error) from error
    if search:
        valid = ~np.asarray(record['per_env']['prior_route_excluded'], bool)
        sums = np.asarray(record['reward_diagnostics']['per_env_terms']['search'], float)[valid]
        if not np.isfinite(sums).all() or sums.min() < 0 or sums.max() > reward_cfg.simple_search_cap + SEARCH_CAP_SLACK:
            raise ValueError('INVALID_PARITY: P3 search term outside [0, cap]')
        result['search_episode_sum'] = dict(min=float(sums.min()), max=float(sums.max()), mean=float(sums.mean()),
                                            positive=int((sums > 0).sum()),
                                            at_cap=int((sums >= reward_cfg.simple_search_cap - SEARCH_CAP_SLACK).sum()))
    return result


def outcome_name(code):
    return OR.OUTCOME_NAMES[code] if 0 <= code < len(OR.OUTCOME_NAMES) else str(code)


def episodes(records):
    """Per density, prior-route exclusions removed: success, outcome, ever detected, first detection time (s).

    A never-detected episode is NaN in a cell record in memory (the bench's tensor, via tolist) and None in its
    RESULT.json (clean_nan). Both count as never detected and are stored as None."""
    out = {}
    for r in records:
        per = r['per_env']
        d = out.setdefault(str(r['bars']), dict(success=[], outcome=[], detected=[], t_first_det=[]))
        for i, excluded in enumerate(per['prior_route_excluded']):
            if excluded:
                continue
            t = per['t_first_det'][i]
            seen = t is not None and bool(np.isfinite(t))
            d['success'].append(per['outcome'][i] == OR.SUCCESS)
            d['outcome'].append(per['outcome'][i])
            d['detected'].append(seen)
            d['t_first_det'].append(float(t) if seen else None)
    return out


def detection_times(times, horizon_s):
    """Time to first detection; never-detected episodes (None or non-finite) are censored at the horizon."""
    found = [t is not None and bool(np.isfinite(t)) for t in times]
    censored = np.asarray([t if f else horizon_s for t, f in zip(times, found)], float)
    seen = np.asarray([t for t, f in zip(times, found) if f], float)
    return dict(n=len(times), detected=int(len(seen)), never_detected=len(times) - int(len(seen)),
                censored_median_s=float(np.median(censored)) if len(times) else None,
                censored_mean_s=float(censored.mean()) if len(times) else None,
                detected_median_s=float(np.median(seen)) if len(seen) else None, horizon_s=horizon_s)


SAFETY_EVENTS = dict(crash=OR.CRASH, target_collision=OR.TARGET_COLLISION)


def relative_safety(final, dens, alpha):
    """Amendment A1's test, reported only since A2: per density and event, SEARCH vs CTRL on the paired test
    episodes (exact two-sided McNemar). SEARCH is less safe where SEARCH-only events > CTRL-only events, p < alpha."""
    out = {}
    for d in dens:
        s, c = final['SEARCH']['episodes'][d]['outcome'], final['CTRL']['episodes'][d]['outcome']
        for name, code in SAFETY_EVENTS.items():
            test = RC.paired([o == code for o in s], [o == code for o in c])
            test.update(search_rate=test['a'] / test['n'], ctrl_rate=test['b'] / test['n'],
                        search_less_safe=test['only_a'] > test['only_b'] and test['mcnemar_exact_p'] < alpha)
            out.setdefault(d, {})[name] = test
    return out


def absolute_safety(final, caps):
    """Amendment A2 (absolute_caps_v2): per policy and density, the CRASH and TARGET_COLLISION rates of the test
    episodes (prior-route exclusions removed, RC.density_summary) against their caps; a rate equal to its cap passes."""
    by_density = {name: {d: dict(crash_rate=v['crash_rate'], target_collision_rate=v['target_collision_rate'],
                                 crash_within_cap=v['crash_rate'] <= caps['crash'],
                                 target_collision_within_cap=v['target_collision_rate'] <= caps['target_collision'])
                         for d, v in final[name]['summary'].items()} for name in final}
    status = {name: 'SAFETY_OK' if all(v['crash_within_cap'] and v['target_collision_within_cap']
                                       for v in per.values()) else 'SAFETY_ABOVE_CAP'
              for name, per in by_density.items()}
    return status, by_density


def decide(final, stops, horizon_s, rule):
    """The plan's fixed DEV labels as amended by A1 and A2 (rule = plan['decision']); everything else is reported.
    SEARCH_BETTER_DEV needs SEARCH within both absolute caps at each density; A1's relative test decides nothing."""
    dens = sorted(final['SEARCH']['episodes'])
    if any(sorted(final[name]['summary']) != dens or sorted(final[name]['episodes']) != dens for name in final):
        raise ValueError('every policy needs the same test densities')
    pool = lambda name, key: sum((final[name]['episodes'][d][key] for d in dens), [])
    primary = RC.paired(pool('SEARCH', 'success'), pool('CTRL', 'success'))
    absolute, absolute_by_density = absolute_safety(final, rule['absolute_safety_caps'])
    within_caps = absolute['SEARCH'] == 'SAFETY_OK'
    relative = relative_safety(final, dens, rule['relative_safety_report']['alpha'])
    less_safe = any(t['search_less_safe'] for per in relative.values() for t in per.values())
    better = primary['only_a'] > primary['only_b'] and primary['mcnemar_exact_p'] < .05
    worse = primary['only_b'] > primary['only_a'] and primary['mcnemar_exact_p'] < .05
    label = ('SEARCH_BETTER_DEV' if within_caps else 'SEARCH_UNSAFE_DEV') if better else \
        'SEARCH_WORSE_DEV' if worse else 'NO_DETECTED_DIFFERENCE_DEV'
    stopped = {arm: stop for arm, stop in stops.items() if stop}
    label += ''.join('+%s_STOPPED_K%02d' % (arm, stop['k']) for arm, stop in sorted(stopped.items()))
    names = list(final)
    mechanism = dict(
        never_detected_search_vs_ctrl=RC.paired([not x for x in pool('SEARCH', 'detected')],
                                                [not x for x in pool('CTRL', 'detected')]),
        first_detection={name: detection_times(pool(name, 't_first_det'), horizon_s) for name in names},
        never_detected_timeouts={name: int(sum(o == OR.TIMEOUT and not det for o, det in
                                               zip(pool(name, 'outcome'), pool(name, 'detected'))))
                                 for name in names},
        outcome_counts={name: {d: {outcome_name(c): int(final[name]['episodes'][d]['outcome'].count(c))
                                   for c in sorted(set(final[name]['episodes'][d]['outcome']))}
                               for d in dens} for name in names})
    return dict(label=label, primary=primary, safety_rule=rule['safety_condition']['id'],
                safety_caps=rule['absolute_safety_caps'], search_within_caps=within_caps, absolute_safety=absolute,
                absolute_safety_by_density=absolute_by_density,
                relative_safety_rule=rule['relative_safety_report']['id'], relative_safety_decisive=False,
                search_less_safe_than_ctrl=less_safe, relative_safety=relative, arm_stops=stops,
                per_density={d: RC.paired(final['SEARCH']['episodes'][d]['success'],
                                          final['CTRL']['episodes'][d]['success']) for d in dens},
                vs_initial={arm: RC.paired(pool(arm, 'success'), pool('INITIAL', 'success')) for arm in ARMS},
                mechanism=mechanism,
                scope='DEV; one seed, one starting state, 12 updates per arm; label fixed by the plan and its '
                      'pre-data amendments A1 and A2 before the run')


# ----------------------------------------------------------------------------------------------- backend
class Backend(WT.NativeBackend):
    """WT.NativeBackend with the reward of the current event's arm (Runner.load_arm sets it before every event)."""

    def __init__(self, plan, out, device, steps):
        super().__init__(plan, out, device, steps)
        self.arm = None

    def key(self, spec):
        """Prepared scenes are keyed by arm too: the preparation identity contains the arm's reward."""
        return (self.arm,) + RC.NativeBackend.key(spec)

    def set_arm(self, arm):
        if arm not in ARMS:
            raise ValueError(arm)
        if arm != self.arm:
            self.join()                     # finish a pending prefetch, then never hand it to another arm
            self.ready.clear()
        self.arm = arm

    def reward_cfg(self):
        if self.arm not in ARMS:
            raise RuntimeError('backend arm not set')
        return reward_config(self.plan, self.arm)

    def base_cfg(self, spec):
        return dataclasses.replace(RC.NativeBackend.base_cfg(self, spec), reward_cfg=self.reward_cfg(),
                                   outcome_cfg=outcome_config(self.plan), planner_cfg=planner_config(self.plan))

    def _cell(self, updater, spec, directory, tag, stochastic, action_seed=None, next_spec=None):
        prepared, wait, info = self.scene(spec)
        if next_spec is not None:
            self.prefetch(next_spec)
        reward_cfg, outcome_cfg, planner_cfg = self.reward_cfg(), outcome_config(self.plan), planner_config(self.plan)
        record, rollout, small, _ = SRD.cell(
            updater, spec, self.device, directory, tag, stochastic=stochastic, action_seed=action_seed,
            steps=self.steps, prepared=prepared, preparation_wait=wait, preparation_info=info,
            timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S, reward_cfg=reward_cfg, outcome_cfg=outcome_cfg,
            planner_cfg=planner_cfg, telemetry_keys=(), kernel_log=RC.compact_kernel_log)
        if np.asarray(small['d_latch']).any():
            raise RuntimeError('INVALID_RULE: watch_v1 collection engaged the forbidden latch')
        config = record['config']
        for name, cfg in (('reward_cfg', reward_cfg), ('outcome_cfg', outcome_cfg), ('planner_cfg', planner_cfg)):
            if SI.jdump(SI.clean_nan(config[name])) != SI.jdump(SI.clean_nan(dataclasses.asdict(cfg))):
                raise RuntimeError('INVALID_RULE: cell ran another %s than the arm %s' % (name, self.arm))
        return record, rollout, info


def new_updater(plan, device):
    seeds = plan['seeds']['updater_construction']
    actor = ST.build_actor_model(seed=seeds['actor_and_critic_seed'])
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seeds['actor_and_critic_seed'])
        critic = SR.Critic()
    return SR.PPOUpdate(actor, device=device, seed=seeds['optimizer_seed'], critic=critic,
                        minibatch=plan['ppo']['minibatch'], actor_mask_overridden=plan['ppo']['actor_mask_overridden'])


# ----------------------------------------------------------------------------------------------- runner
class Runner:
    def __init__(self, plan, out, backend, *, device, make_updater, source_sha, plan_sha256, smoke=False,
                 tb=None, before_event=None, after_event=None, k24_reference=None, k24_reference_sha256=None,
                 initial_state=None):
        """k24_reference(_sha256) / initial_state: CPU-test injections only; production uses the plan's.
        before_event(eid) runs before an event starts (time limit); after_event(eid) admits a finished event."""
        self.plan = check_plan(plan, smoke)
        self.out, self.backend, self.device = Path(out), backend, device
        self.make_updater, self.tb = make_updater, tb
        self.before_event, self.after_event = before_event, after_event
        self.source_sha, self.plan_sha256, self.smoke = source_sha, plan_sha256, smoke
        self.k24_reference = k24_reference if k24_reference is not None else (
            None if smoke else self.plan['k24_reference']['validation'])
        self.k24_reference_sha256 = (k24_reference_sha256 if k24_reference is not None
                                     else self.plan['k24_reference']['sha256'])
        self.initial_state = initial_state or self.plan['initial_state']
        self.events = events(self.plan)
        self.state_path = self.out / 'STATE.json'
        self.updater = None

    def save_state(self):
        RC.write_atomic(self.state_path, self.state)

    def scalars(self, stage, k, values):
        if self.tb:
            self.tb.scalars(stage, k, values)

    # -- state
    def start(self, resume):
        if resume:
            for failure in sorted(self.out.glob('LAUNCH_*_ABORT.json')):
                verdict = str(json.loads(failure.read_text()).get('verdict'))
                if verdict.startswith('INVALID_'):
                    raise RuntimeError('%s in %s voided this run; automatic resume is forbidden'
                                       % (verdict, failure.name))
            self.state = json.loads(self.state_path.read_text())
            if (self.state.get('format') != STATE_FORMAT or self.state['source_sha'] != self.source_sha
                    or self.state['plan_sha256'] != self.plan_sha256 or self.state['smoke'] != self.smoke
                    or self.state.get('amendments') != self.plan['amendments']):
                raise RuntimeError('resume requires exact source SHA, plan and amendment bytes and mode')
            completed = self.state['completed']
            if completed != [RC.event_id(e) for e in self.events[:len(completed)]]:
                raise RuntimeError('completed events are not a valid deterministic prefix')
            if len(completed) < len(self.events):
                kind, k, who = self.events[len(completed)]
                if kind == 'final_test':
                    paths = [self.out / 'final'] if (self.out / 'final').exists() else []
                else:
                    paths = list((self.out / who).glob(RC.event_id((kind, k, who)) + '*'))
                for path in paths:
                    if '.aborted_' not in path.name:
                        path.rename(path.with_name(path.name + '.aborted_%d' % time.time_ns()))
        else:
            for arm in ARMS:
                (self.out / arm).mkdir(exist_ok=False)
            init = self.initial_state
            # Both arms load a copy inside the run folder, so the parent folder is not needed after the start.
            local = self.out / ('initial_k%02d_state.pth' % init['k'])
            SRD.disk_guard(self.out, os.path.getsize(init['path']) + 5_000_000)
            shutil.copyfile(init['path'], local)
            ref = dict(path=str(local), sha256=init['sha256'], actor_digest=init['actor_digest'])
            updater = self.make_updater()
            RC.load_full(updater, ref)                                   # SHA-256 of the copy checked inside
            if RC.tensor_digest(updater.actor.state_dict()) != init['actor_digest']:
                raise RuntimeError('initial actor digest differs from the plan')
            weights = self.save_weights(updater, self.out / ('initial_k%02d_weights.pth' % init['k']),
                                        arm='INITIAL', k=init['k'])
            self.state = dict(format=STATE_FORMAT, source_sha=self.source_sha, plan_sha256=self.plan_sha256,
                              amendments=self.plan['amendments'], smoke=self.smoke, completed=[], skipped=[],
                              event_seed={}, parity={}, final=None,
                              initial=dict(state=ref, copied_from=init['path'], weights=weights),
                              arms={arm: dict(k=init['k'], checkpoint=ref, updates=[], history=[], stopped=None)
                                    for arm in ARMS})
            self.save_state()
        self.updater = None

    def load_arm(self, arm):
        """A fresh updater holding the arm's current durable full state; the backend switches to the arm's reward."""
        ref = self.state['arms'][arm]['checkpoint']
        self.updater = None
        updater = self.make_updater()
        RC.load_full(updater, ref)
        if RC.tensor_digest(updater.actor.state_dict()) != ref['actor_digest']:
            raise RuntimeError('arm checkpoint actor digest mismatch')
        lr = (updater.actor_optimizer.param_groups[0]['lr'], updater.critic_optimizer.param_groups[0]['lr'])
        if lr != (self.plan['ppo']['actor_lr'], self.plan['ppo']['critic_lr']):
            raise RuntimeError('PPO learning rates differ from the plan')
        self.backend.set_arm(arm)
        self.updater = updater
        return updater

    def save_weights(self, updater, path, **meta):
        SRD.disk_guard(path.parent, 5_000_000)
        ST.save_checkpoint(updater.actor, str(path), dict(dev_search_reward=True, **meta))
        return dict(path=str(path), sha256=SI.sha_file(path), actor_digest=RC.tensor_digest(updater.actor.state_dict()))

    # -- loop
    def run(self, resume=False, pause_after_event=None):
        self.start(resume)
        for event in self.events:
            eid = RC.event_id(event)
            if eid in self.state['completed']:
                continue
            if self.before_event:
                self.before_event(eid)                      # the time limit stops the run before an event starts
            kind, k, who = event
            started = time.monotonic()
            seed = event_seed(self.plan, event)
            if kind == 'final_test':
                self.state['event_seed'][eid] = seed
                self.final_test(seed)
            elif self.state['arms'][who]['stopped']:
                self.state['skipped'].append(eid)                       # this arm stopped on safety earlier
            else:
                self.load_arm(who)                                      # before the seed: the constructor reseeds
                RC.seed_globals(seed)
                self.state['event_seed'][eid] = seed
                if kind == 'validation':
                    self.validation(k, who)
                else:
                    self.update(k, who)
            # Validate the measured event before admitting its completion marker.
            if self.after_event:
                self.after_event(eid)
            self.state['completed'].append(eid)
            self.state.setdefault('event_wall_s', {})[eid] = time.monotonic() - started
            self.save_state()
            self.rotate()
            self.scalars('00_status', k, dict(event_wall_s=self.state['event_wall_s'][eid], wall_epoch_s=time.time(),
                                             completed_events=len(self.state['completed'])))
            if self.tb:
                self.tb.flush()
            if pause_after_event == eid:
                return dict(verdict='PAUSED_DEV', last_event=eid)
        return dict(verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW', final=self.state['final'],
                    stops={arm: a['stopped'] for arm, a in self.state['arms'].items()})

    def rotate(self):
        """Delete superseded own full states only after STATE commits; each arm's current state survives."""
        keep = {a['checkpoint']['path'] for a in self.state['arms'].values()}
        for a in self.state['arms'].values():
            for update in a['updates']:
                ref = update.get('checkpoint')
                if ref and ref['path'] not in keep and not update.get('rotated'):
                    path = Path(ref['path'])
                    if self.out.resolve() in path.resolve().parents:
                        path.unlink(missing_ok=True)
                        update['rotated'] = True
        self.save_state()

    def record_diagnostics(self, records, stage, k):
        wm = WT.watch_metrics(records)
        self.scalars(stage + '_watch', k, dict(mean_watch_steps=wm['mean_watch_steps'],
                                              ever_watch_fraction=wm['ever_watch'] / max(1, wm['n']),
                                              **wm['loss_counts']))
        cfg = self.backend.reward_cfg()
        for record in records:
            result = audit(record, cfg)
            for code, group in result['by_outcome'].items():
                self.scalars(stage + '_reward_outcome_' + code, k, group['means'])
        self.scalars(stage + '_reward', k, {key: float(np.mean([r['reward_diagnostics']['means'][key]
                                                               for r in records]))
                                           for key in records[0]['reward_diagnostics']['means']})
        return wm

    def evaluate_cells(self, updater, directory, prefix, specs):
        return [self.backend.evaluate(updater, spec, directory, prefix + '_%d' % i, None)[0]
                for i, spec in enumerate(specs)]

    # -- events
    def update(self, k, arm):
        a, updater, s = self.state['arms'][arm], self.updater, self.plan['schedule']
        spec, tag = train_spec(self.plan, k), RC.event_id(('update', k, arm))
        # Prefetch only the same arm's next training scene; never across a validation or an arm switch.
        next_spec = train_spec(self.plan, k + 1) if k < s['last_update'] and k not in s['validate_at'] else None
        started = time.monotonic()
        record, rollout, info, _ = self.backend.collect(updater, spec, self.out / arm, tag, None,
                                                        self.plan['seeds']['collection_seed_base'] + k, next_spec)
        collected = time.monotonic()
        SRD.cpu_memory_phase(self.out / arm / tag, 'COLLECTED')
        if bool(rollout['d_latch'].any()):
            raise RuntimeError('INVALID_RULE: latch row in watch_v1 PPO')
        result_audit = audit(record, self.backend.reward_cfg())
        if k == s['first_update']:
            write_x(self.out / arm / (tag + '_FIRST_BATCH_AUDIT.json'), result_audit)
            if arm == 'SEARCH':
                self.parity_p2(tag)
        stop = RC.unsafe_batch(record['table'], spec['n'], self.plan['safety_stop']['training_batch_fraction'])
        if stop:
            a['stopped'] = dict(k=k, crash=record['table']['crash'],
                                target_collision=record['table']['target_collision'],
                                rule='before update; this arm only; its final policy is the state before this batch')
            result, ref = dict(verdict='SAFETY_STOP_DEV', optimizer_steps=0), a['checkpoint']
        else:
            remaining = self.plan['resources']['compute_timeout_s'] - record.get('compute_wall_s', 0.)
            if remaining <= 0:
                raise TimeoutError('INCOMPLETE_DEV: collection consumed batch deadline')
            SRD.cpu_memory_phase(self.out / arm / tag, 'BEFORE_UPDATE')
            with SRD.batch_timeout(remaining):
                result = updater.update(rollout, consume_rollout=self.plan['resources']['consume_rollout'],
                                        cpu_compaction_chunk_rows=self.plan['resources']['cpu_compaction_chunk_rows'])
            SRD.cpu_memory_phase(self.out / arm / tag, 'AFTER_UPDATE')
            if result.get('requires_abort'):
                write_x(self.out / arm / (tag + '_UPDATE_ABORT.json'), result)
                raise RuntimeError('INCOMPLETE_DEV: PPO requested abort')
            ref = RC.save_full(updater, self.out / arm / (tag + '_state.pth'), arm=arm, k=k)
            a['k'], a['checkpoint'] = k, ref
        del rollout
        SRD.cpu_memory_phase(self.out / arm / tag, 'ROLLOUT_RELEASED')
        pruned = self.backend.prune(info) if hasattr(self.backend, 'prune') else None
        wm = self.record_diagnostics([record], 'train_' + arm, k)
        receipt = dict(k=k, arm=arm, cell=record, reward_audit=result_audit, watch=wm, update=result, checkpoint=ref,
                       collection_s=collected - started, update_s=time.monotonic() - collected,
                       wall_s=time.monotonic() - started, pruned_scene_manifest=pruned)
        receipt_ref = write_x(self.out / arm / (tag + '_UPDATE.json'), receipt)
        a['updates'].append(dict(k=k, checkpoint=ref, receipt=receipt_ref, rollback=bool(result.get('rollback')),
                                 safety_stop=stop))
        table = record['table']
        self.scalars('train_' + arm, k, {x: table[y] for x, y in (
            ('success', 'success_rate'), ('crash', 'crash_rate'), ('target_collision', 'target_collision_rate'),
            ('intervention_share', 'intervention_share'))})
        self.scalars('optimizer_' + arm, k, dict(final_mean_kl=result.get('final_mean_kl'),
                                                 rollback=int(bool(result.get('rollback')))))
        self.scalars('timing_' + arm, k, {x: receipt[x] for x in ('collection_s', 'update_s', 'wall_s')})

    def parity_p2(self, tag):
        """SEARCH's first collection must equal CTRL's (same state and seeds); only the reward may differ."""
        first = self.plan['schedule']['first_update']
        ctrl = load_record(self.out / 'CTRL' / RC.event_id(('update', first, 'CTRL')) / 'RESULT.json')
        search = load_record(self.out / 'SEARCH' / tag / 'RESULT.json')
        check = parity(search, ctrl, P2_KEYS)
        self.state['parity']['P2'] = check
        write_x(self.out / 'SEARCH' / (tag + '_PARITY_P2.json'), check)
        if not check['equal']:
            self.save_state()
            raise RuntimeError('INVALID_PARITY: P2 SEARCH first collection differs from CTRL: %s'
                               % (check['differ'] + check['missing']))

    def parity_p1(self, count, tag):
        """CTRL validation at the initial k must equal the recorded k24 validation (production only)."""
        if self.k24_reference is None:
            check = dict(equal=None, verdict='SKIPPED_SMOKE', scope=self.plan['smoke']['P1'])
        else:
            cells = []
            for i in range(count):
                reference = Path(self.k24_reference % i)
                bound = self.k24_reference_sha256[i] if self.k24_reference_sha256 else None
                if bound is None or SI.sha_file(reference) != bound:
                    self.save_state()
                    raise RuntimeError('INVALID_PARITY: P1 reference cell %d is not the record bound by SHA-256' % i)
                own = load_record(self.out / 'CTRL' / (tag + '_%d' % i) / 'RESULT.json')
                cells.append(dict(cell=i, reference=str(reference), reference_sha256=bound,
                                  **parity(own, load_record(reference), P1_KEYS, P1_DIAGNOSTIC_KEYS)))
            equal = all(c['equal'] for c in cells)
            check = dict(equal=equal, cells=cells, verdict='REPRODUCED' if equal else 'DIFFERS')
        self.state['parity']['P1'] = check
        write_x(self.out / 'CTRL' / (tag + '_PARITY_P1.json'), check)
        if check['equal'] is False:
            self.save_state()
            raise RuntimeError('INVALID_PARITY: P1 CTRL validation k%02d differs from the recorded validation'
                               % self.initial_state['k'])

    def validation(self, k, arm):
        if hasattr(self.backend, 'join'):
            self.backend.join()
        tag = RC.event_id(('validation', k, arm))
        records = self.evaluate_cells(self.updater, self.out / arm, tag, self.plan['population']['validation'])
        if k == self.initial_state['k']:
            self.parity_p1(len(records), tag)
        summary = RC.density_summary(records)
        weights = self.save_weights(self.updater, self.out / arm / (tag + '_weights.pth'), arm=arm, k=k)
        entry = dict(k=k, arm=arm, summary=summary, weights=weights,
                     watch=self.record_diagnostics(records, 'validation_' + arm, k),
                     detection={d: detection_times(e['t_first_det'], self.plan['schedule']['steps'] * .1)
                                for d, e in episodes(records).items()},
                     cells=[dict(tag=r['tag'], scene_digest=r['scene_digest'], per_env=r['per_env']) for r in records])
        self.state['arms'][arm]['history'].append(dict(k=k, summary=summary, weights=weights))
        write_x(self.out / arm / (tag + '_VALIDATION.json'), entry)
        values = {'macro_success': RC.macro(summary, 'success_rate')}
        for bars, d in summary.items():
            values.update({key + '_bars' + bars: d[key] for key in ('success_rate', 'crash_rate',
                          'target_collision_rate', 'intervention_share')})
        self.scalars('00_validation_' + arm, k, values)

    def final_test(self, seed):
        if hasattr(self.backend, 'join'):
            self.backend.join()
        directory = self.out / 'final'
        directory.mkdir(exist_ok=False)
        policies = dict(INITIAL=self.state['initial']['weights'])
        for arm in ARMS:
            updater = self.load_arm(arm)
            policies[arm] = self.save_weights(updater, directory / ('%s_final_weights.pth' % arm), arm=arm,
                                              k=self.state['arms'][arm]['k'])
        self.updater = None
        self.backend.set_arm('CTRL')          # simple_v1 test reward for every policy; rewards do not change outcomes
        updater = self.make_updater()
        evaluated, final, signatures = {}, {}, None
        for name, ref in policies.items():
            digest = ref['actor_digest']
            if digest not in evaluated:
                if SI.sha_file(ref['path']) != ref['sha256']:
                    raise RuntimeError('final-test weights hash mismatch')
                updater.actor.load_state_dict(torch.load(ref['path'], map_location='cpu')['model'], strict=True)
                if RC.tensor_digest(updater.actor.state_dict()) != digest:
                    raise RuntimeError('actor digest mismatch')
                RC.seed_globals(seed)          # every policy starts its test cells from the same global RNG state
                records = self.evaluate_cells(updater, directory, 'final_test_' + name, self.plan['population']['test'])
                sig = [(r['seed'], r['bars'], r['offset'], r['scene_digest'], r['per_env']['prior_route_excluded'])
                       for r in records]
                if signatures is not None and signatures != sig:
                    raise RuntimeError('INVALID_PAIRING: test scenes or exclusions differ')
                signatures = sig
                evaluated[digest] = dict(evaluated_as=name, summary=RC.density_summary(records),
                                         episodes=episodes(records),
                                         watch=self.record_diagnostics(records, 'test_' + name, 0),
                                         cells=[dict(tag=r['tag'], scene_digest=r['scene_digest']) for r in records])
            final[name] = dict(weights=ref, **evaluated[digest])
        stops = {arm: a['stopped'] for arm, a in self.state['arms'].items()}
        result = dict(policies=final, decision=decide(final, stops, self.plan['schedule']['steps'] * .1,
                                                      self.plan['decision']),
                      amendments=self.plan['amendments'], verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
        record = write_x(directory / 'final_test_RESULT.json', result)
        self.state['final'] = dict(record=record, label=result['decision']['label'])


# ----------------------------------------------------------------------------------------------- main
def abort_verdict(error, host_fault, source_equal):
    """An abort's verdict: a host fault (or an unverifiable count) first, then a changed or unverifiable source,
    then the error's own INVALID_* token; otherwise INCOMPLETE_DEV (resumable)."""
    if host_fault is not False:
        return 'INVALID_HOST'
    if source_equal is not True:
        return 'INVALID_SOURCE'
    token = re.search(r'INVALID_[A-Z]+', error)
    return token.group(0) if token else 'INCOMPLETE_DEV'


def check_boot(out, launch, boot_id):
    """The kernel fault count restarts at a reboot, so a fault that ended an earlier boot cannot be compared:
    a launch after the first must run in the same boot as the one before it."""
    if launch:
        previous = json.loads((Path(out) / ('LAUNCH_%02d.json' % (launch - 1))).read_text()).get('boot_id')
        if previous != boot_id:
            raise RuntimeError('INVALID_HOST: the host rebooted since launch %02d (boot id %s, now %s); '
                               'a person must review before any resume' % (launch - 1, previous, boot_id))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--out', required=True)
    parser.add_argument('--tb-root', required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--plan', default=str(PLAN))
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--pause-after-event', help='engineering smoke only, exact event id')
    args = parser.parse_args(argv)
    source = SI.source_state()
    if not source['clean'] or source['sha'] != args.expected_sha:
        raise RuntimeError('clean committed expected source required')
    if args.pause_after_event and not args.smoke:
        raise ValueError('pause-after-event is restricted to DEV smoke')
    path = Path(args.plan).resolve()
    if path != PLAN or SI.sha_file(path) != PLAN_SHA256:
        raise ValueError('only the exact canonical committed plan is supported')
    for bound in (path,) + tuple(amendment for _, amendment, _ in AMENDMENTS):
        subprocess.run(['git', 'ls-files', '--error-unmatch', str(bound.relative_to(ROOT))],
                       cwd=ROOT, check=True, capture_output=True, timeout=30)
    plan = check_plan(plan_for_mode(canonical_plan(), args.smoke), args.smoke)
    if args.pause_after_event and args.pause_after_event not in [RC.event_id(e) for e in events(plan)]:
        raise ValueError('unknown pause event')
    if not str(args.device).startswith('cuda'):
        raise ValueError('native training and smoke must run on CUDA')
    SI.guard_schema(); SI.imports_inside_repo(); SI.determinism()
    torch.set_num_threads(1)
    resources = plan['resources']
    RC.configure_resources(resources)
    out, tb_root = SRD.outside_git_worktrees(args.out), SRD.outside_git_worktrees(args.tb_root)
    if args.resume:
        if not (out / 'STATE.json').is_file():
            raise RuntimeError('resume requires STATE.json')
    else:
        if shutil.disk_usage(out.parent if out.parent.exists() else ROOT).free < 3_500_000_000:
            raise RuntimeError('launch requires >=3.5 GB free disk')
        out.mkdir(parents=True, exist_ok=False)
    launch = len(list(out.glob('LAUNCH_[0-9][0-9].json')))
    boot_id = BOOT_ID.read_text().strip()
    check_boot(out, launch, boot_id)
    write_x(out / ('LAUNCH_%02d.json' % launch), dict(args=vars(args), plan=str(path), plan_sha256=PLAN_SHA256,
            amendments=plan['amendments'], effective_plan=plan, source=source, pid=os.getpid(), boot_id=boot_id,
            runtime=runtime_fingerprint(), started=time.time(), label='DEV'))
    manifest = SRD.source_manifest()
    before = SRD.kernel_snapshot(out / ('launch_%02d.before.kernel.log' % launch))
    SRD.ACTIVE_PREFETCH_STORE = PREP.PreparedSceneStore(ROOT, out,
        timeout_s=resources['preparation_timeout_s'], tape_workers=resources['tape_workers'],
        tape_chunk_size=resources['tape_chunk_size'], cpu_cores=tuple(resources['preparation_cpu_cores']),
        progress=resources['prepare_progress'], vm_limit_gib=resources['preparation_vm_gib'],
        geometry_cache_entries=resources['geometry_cache_entries'],
        native_segment_certificate=resources['native_segment_certificate'])
    SRD.ACTIVE_PREPARATION = SRD.ACTIVE_PREFETCH_STORE
    tb, host_tb = SI.TB(tb_root, 'search_reward'), SI.TB(tb_root, 'host')
    watchdog = SRD.StrictWatchdog(out, host_tb, 'search', period=5., gpu_max_mb=resources['GPU_watchdog_MiB'],
        max_rss_gib=resources['RSS_GiB'], min_disk_gb=resources['min_free_disk_GB'],
        min_avail_gib=resources['min_available_RAM_GiB'])
    backend = Backend(plan, out, args.device, plan['schedule']['steps'])

    def terminated(signum, frame):
        raise SystemExit('INCOMPLETE_DEV: SIGTERM; resume from durable STATE only')
    signal.signal(signal.SIGTERM, terminated)
    started = time.monotonic()

    def time_left(eid):
        # Checked before an event starts: an event that ends after the internal limit is still admitted.
        if time.monotonic() - started > plan['launch']['internal_limit_s']:
            raise TimeoutError('INCOMPLETE_DEV: launch time limit reached before %s (resumable)' % eid)

    def checked(eid):
        watchdog.assert_healthy()
        if SRD.source_manifest() != manifest or SI.source_state() != source:
            raise RuntimeError('INVALID_SOURCE: frozen source changed')
        if RC.compact_kernel_log(out / ('%s.%d.kernel.json' % (eid, launch))) != before:
            raise RuntimeError('INVALID_HOST: kernel fault count increased')
        SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch, last_event=eid)
    try:
        watchdog.startup_check(); watchdog.start(); SRD.ACTIVE_WATCHDOG = watchdog
        allocator = SRD.configure_cuda_allocator(resources, args.device)
        write_x(out / ('CUDA_ALLOCATOR_%02d.json' % launch), allocator)
        SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch)
        runner = Runner(plan, out, backend, device=args.device, source_sha=source['sha'], plan_sha256=PLAN_SHA256,
                        smoke=args.smoke, tb=tb, make_updater=lambda: new_updater(plan, args.device),
                        before_event=time_left, after_event=checked)
        result = runner.run(resume=args.resume, pause_after_event=args.pause_after_event)
        checked('closed')
        after = SRD.kernel_snapshot(out / ('launch_%02d.after.kernel.log' % launch))
        if before != after:
            raise RuntimeError('INVALID_HOST: kernel count changed')
        result.update(source=source, kernel_before=before, kernel_after=after, watchdog_peak=watchdog.peak,
                      launch=launch, finished=time.time())
        write_x(out / ('LAUNCH_%02d_DONE.json' % launch), result)
        SRD.status(out, verdict=result['verdict'], pid=os.getpid(), launch=launch)
        return 0
    except BaseException as exc:
        report = dict(error=repr(exc), launch=launch, watchdog_peak=watchdog.peak)
        try:
            report['kernel_after'] = SRD.kernel_snapshot(out / ('launch_%02d.error.kernel.log' % launch))
            report['host_fault'] = report['kernel_after'] != before
        except Exception as check_error:                      # an unreadable fault count cannot clear the host
            report['audit_error'], report['host_fault'] = repr(check_error), 'UNVERIFIED'
        try:
            report['source_manifest_equal'] = SRD.source_manifest() == manifest
        except Exception as check_error:
            report['source_audit_error'], report['source_manifest_equal'] = repr(check_error), 'UNVERIFIED'
        report['verdict'] = abort_verdict(repr(exc), report['host_fault'], report['source_manifest_equal'])
        write_x(out / ('LAUNCH_%02d_ABORT.json' % launch), report)
        SRD.status(out, verdict=report['verdict'], pid=os.getpid(), launch=launch, error=repr(exc))
        raise
    finally:
        backend.close(); watchdog.stop()
        if watchdog.ident is not None:
            watchdog.join(timeout=30)
        if watchdog.sentinel is not None:
            watchdog.sentinel.join(timeout=5)
        SRD.ACTIVE_WATCHDOG = SRD.ACTIVE_PREPARATION = SRD.ACTIVE_PREFETCH_STORE = None
        tb.close(); host_tb.close()


if __name__ == '__main__':
    raise SystemExit(main())
