#!/usr/bin/env python3
"""DEV single-arm continuous PPO for the fixed watch_v1 / simple_v1 plan.

No historical reward, outcome or checkpoint is changed. Every event is durable;
resume requires the exact plan, mode and source and restores both Adam states
and the updater's shuffle/CPU/CUDA RNG. No incumbent restore or success replay.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import inspect
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

import numpy as np
import torch

from tools import vnext_reward_contrast as RC
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD
from tools import vnext_scene_preparation as PREP
from tools.runtime_fingerprint import runtime_fingerprint
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.json'
PLAN_SHA256 = 'c049cd1cef4ecec4a06ee59de43ef2aaa133a3a59f19d3e1f71df3731267ec88'
STATE_FORMAT = 'vnext-watch-train-state-v1'
write_atomic, write_x = RC.write_atomic, RC.write_x
tensor_digest, seed_globals = RC.tensor_digest, RC.seed_globals
train_spec, event_id = RC.train_spec, RC.event_id
density_summary, macro, paired = RC.density_summary, RC.macro, RC.paired


def canonical_plan():
    """Byte binding plus full typed equality below covers *every* plan field."""
    if SI.sha_file(PLAN) != PLAN_SHA256:
        raise ValueError('canonical plan bytes changed; a dated amendment is required')
    return json.loads(PLAN.read_text())


def plan_for_mode(plan, smoke=False):
    out = copy.deepcopy(plan)
    if not smoke:
        return out
    overrides = plan['smoke']['overrides']
    for key in ('updates', 'validate_every', 'steps'):
        out['schedule'][key] = overrides['schedule.' + key]
    out['ppo']['minibatch'] = overrides['ppo.minibatch']
    out['seeds'].update(initial_critic_seed=149001, optimizer_seed=149002,
                        collection_seed_base=149010, event_seed_base=149020)
    out['population']['train'] = [dict(k=k, seed=149030 + k, bars=c['bars'],
                                      n=overrides['train n'], offset=0)
                                  for k, c in enumerate(plan['population']['train'][:2], 1)]
    # Non-overlapping offsets even in the engineering population; all smoke seeds
    # are fresh 149001..149104 and never enter the production paired population.
    for name, base in (('validation', 149050), ('test', 149070)):
        n = overrides[name + ' n']
        seeds = {seed: base + i for i, seed in enumerate(sorted({c['seed'] for c in plan['population'][name]}))}
        out['population'][name] = [dict(seed=seeds[c['seed']], bars=c['bars'], n=n,
                                       offset=c['offset'] // c['n'] * n)
                                   for c in plan['population'][name]]
    return out


def check_plan(plan, smoke=False):
    expected = plan_for_mode(canonical_plan(), smoke)
    # JSON canonicalisation preserves bool/int distinctions (True != 1 in JSON)
    # and detects missing, extra and altered nested fields, including resources.
    if json.dumps(plan, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('plan differs from its immutable canonical contract or declared smoke transform')
    reward = reward_config(plan)
    expected_coefficients = dict(simple_k_approach=1., simple_approach_floor_m=.6,
                                 simple_r_first_sight=1., simple_r_watch=.2, simple_r_success=10.,
                                 simple_r_crash=-10., simple_r_target_collision=-10., simple_r_oob=-10.,
                                 simple_r_timeout=0., simple_r_time=-.005)
    if any(getattr(reward, k) != v for k, v in expected_coefficients.items()):
        raise ValueError('simple_v1 default coefficients differ from the fixed plan')
    gae = inspect.signature(SR.finite_horizon_gae).parameters
    if gae['gamma'].default != plan['ppo']['gamma'] or gae['lam'].default != plan['ppo']['gae_lambda']:
        raise ValueError('PPO GAE defaults differ from the plan')
    bars = np.random.default_rng(20261208).integers(165, 206, size=48).tolist()
    if [c['bars'] for c in plan['population']['train']] != bars[:len(plan['population']['train'])]:
        raise ValueError('training bar draw differs')
    return plan


def reward_config(plan):
    return OR.RewardConfig(reward_version=plan['arm']['reward']['reward_version'])


def outcome_config(plan):
    return OR.OutcomeConfig(**plan['arm']['outcome'])


def planner_config(plan):
    return dataclasses.replace(PA.PlannerConfig(), **plan['arm']['planner'])


def events(plan):
    out = [('validation', 0, 'W')]
    s = plan['schedule']
    for k in range(1, s['updates'] + 1):
        out.append(('update', k, 'W'))
        if k % s['validate_every'] == 0:
            out.append(('validation', k, 'W'))
    out.append(('final_test', s['updates'], 'all'))
    return out


def reward_audit(record, term_names=OR.SIMPLE_TERMS):
    """Native per-step accounting already checked by cell; recheck episode sums
    and emit term means by actual outcome *before* the first optimizer call.
    term_names: the exact term set of the reward version (simple_v1 here;
    tools/vnext_search_train.py passes OR.SIMPLE_SEARCH_TERMS for its SEARCH arm)."""
    diag = record['reward_diagnostics']
    valid = ~np.asarray(record['per_env']['prior_route_excluded'], bool)
    outcome = np.asarray(record['per_env']['native_outcome'])
    returns = np.asarray(diag['per_env_return'], float)
    terms = {k: np.asarray(v, float) for k, v in diag['per_env_terms'].items()}
    if not valid.any() or not terms or returns.shape != valid.shape or outcome.shape != valid.shape:
        raise ValueError('empty or malformed reward audit')
    if any(v.shape != returns.shape or not np.isfinite(v[valid]).all() for v in terms.values()):
        raise ValueError('nonfinite or malformed reward terms')
    native_returns = np.asarray(record['native_episode_return'], float)
    discounted = np.asarray(diag['per_env_discounted_return'], float)
    native_terms = {k: np.asarray(v, float) for k, v in record['native_reward_terms'].items()}
    # New diagnostics replay the native float32 addition order from the step
    # tape. Historical records keep their original strict float64 comparison.
    replay = diag.get('native_float32')
    expected_return = returns if replay is None else np.asarray(replay['episode_return'], float)
    expected_terms = terms if replay is None else {k: np.asarray(v, float) for k, v in replay['terms'].items()}
    if (expected_return.shape != returns.shape or not np.isfinite(expected_return[valid]).all()
            or set(expected_terms) != set(terms)
            or any(v.shape != returns.shape or not np.isfinite(v[valid]).all()
                   for v in expected_terms.values())):
        raise ValueError('malformed native float32 replay')
    def matches(a, b):
        return np.array_equal(a[valid], b[valid]) if replay is not None else np.allclose(
            a[valid], b[valid], rtol=1e-5, atol=1e-4)
    if (not diag.get('terms_sum_matches_total') or not np.isfinite(returns[valid]).all()
            or set(terms) != set(term_names)
            or not np.allclose(sum(terms.values())[valid], returns[valid], rtol=1e-5, atol=1e-4)
            or native_returns.shape != returns.shape
            or discounted.shape != returns.shape or not np.isfinite(discounted[valid]).all()
            or not matches(native_returns, expected_return)
            or set(native_terms) != set(terms)
            or any(v.shape != returns.shape or not matches(v, expected_terms[k])
                   for k, v in native_terms.items())):
        raise ValueError('native reward terms do not sum to total')
    split = {}
    for code in sorted(set(outcome[valid].tolist())):
        keep = valid & (outcome == code)
        split[str(code)] = dict(n=int(keep.sum()), means={k: float(v[keep].mean()) for k, v in terms.items()},
                                episode_return=float(returns[keep].mean()),
                                discounted_return=float(np.asarray(diag['per_env_discounted_return'])[keep].mean()))
    return dict(verdict='PASS', valid_episodes=int(valid.sum()), terms_sum_matches_total=True,
                native_matches_telemetry=True, by_outcome=split,
                native_sum_mode='legacy_float64_tolerance' if replay is None else 'exact_sequential_float32',
                max_native_float64_difference=float(np.abs(native_returns - returns)[valid].max()),
                max_sum_error=float(np.abs(sum(terms.values()) - returns)[valid].max()))


def watch_metrics(records):
    """Native WatchJudge counts, never the abandoned FINAL/hold predicates."""
    steps, counts = [], {}
    for record in records:
        per = record['per_env']
        keep = ~np.asarray(per['prior_route_excluded'], bool)
        if 'watch_steps' not in per:
            raise ValueError('watch_v1 native counters missing')
        steps.extend(np.asarray(per['watch_steps'])[keep].tolist())
        for key, values in per.items():
            if key.startswith('watch_') and key not in ('watch_steps', 'watch_first_sight_step', 'watch_first_watch_step'):
                if isinstance(values, list):
                    counts[key] = counts.get(key, 0) + int(np.asarray(values)[keep].sum())
    hist = {str(x): steps.count(x) for x in sorted(set(steps))}
    return dict(n=len(steps), mean_watch_steps=float(np.mean(steps)) if steps else None,
                ever_watch=sum(x > 0 for x in steps), watch_steps_histogram=hist, loss_counts=counts)


def decide(final):
    I, W = final['initial'], final['W_final']
    keys = sorted(I['success_by_density'])
    pooled = paired(sum((W['success_by_density'][d] for d in keys), []),
                    sum((I['success_by_density'][d] for d in keys), []))
    safety = all(v['crash_rate'] <= .02 and v['target_collision_rate'] <= .02 for v in W['summary'].values())
    learns = pooled['only_a'] > pooled['only_b'] and pooled['mcnemar_exact_p'] < .05
    return dict(label=('W_LEARNS_DEV' if safety else 'W_UNSAFE_DEV') if learns else 'NO_LEARNING_DEV',
                primary_macro_success=macro(W['summary'], 'success_rate'), safety_met=safety,
                final_vs_initial_pooled=pooled,
                final_vs_initial_per_density={d: paired(W['success_by_density'][d], I['success_by_density'][d])
                                             for d in keys},
                scope='DEV; one seed/checkpoint; PPO+simple_v1 joint intervention; best is not decisive')


class NativeBackend(RC.NativeBackend):
    def base_cfg(self, spec):
        return dataclasses.replace(super().base_cfg(spec), reward_cfg=reward_config(self.plan),
                                   outcome_cfg=outcome_config(self.plan), planner_cfg=planner_config(self.plan))

    def _cell(self, updater, spec, directory, tag, stochastic, action_seed=None, next_spec=None):
        prepared, wait, info = self.scene(spec)
        if next_spec is not None:
            self.prefetch(next_spec)
        record, rollout, small, _ = SRD.cell(
            updater, spec, self.device, directory, tag, stochastic=stochastic, action_seed=action_seed,
            steps=self.steps, prepared=prepared, preparation_wait=wait, preparation_info=info,
            timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S, reward_cfg=reward_config(self.plan),
            outcome_cfg=outcome_config(self.plan), planner_cfg=planner_config(self.plan),
            # Native per-env counters + term sums are sufficient for watch_v1;
            # no large per-step files and no unbounded rollout archive.
            telemetry_keys=(), kernel_log=RC.compact_kernel_log)
        if np.asarray(small['d_latch']).any():
            raise RuntimeError('INVALID_RULE: watch_v1 collection engaged the forbidden latch')
        return record, rollout, info

    def collect(self, updater, spec, directory, tag, reward_cfg, action_seed, next_spec=None):
        r, rollout, info = self._cell(updater, spec, directory, tag, True, action_seed, next_spec)
        return r, rollout, info, None

    def evaluate(self, updater, spec, directory, tag, reward_cfg):
        r, _, _ = self._cell(updater, spec, directory, tag, False)
        return r, None


def new_updater(plan, device):
    initial = plan['initial_checkpoint']
    if SI.sha_file(initial['path']) != initial['sha256']:
        raise RuntimeError('initial checkpoint hash differs from the plan')
    actor = ST.build_actor_model(seed=plan['seeds']['initial_critic_seed'])
    actor.load_state_dict(torch.load(initial['path'], map_location='cpu')['model'], strict=True)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(plan['seeds']['initial_critic_seed'])
        critic = SR.Critic()
    updater = SR.PPOUpdate(actor, device=device, seed=plan['seeds']['optimizer_seed'], critic=critic,
                           minibatch=plan['ppo']['minibatch'], actor_mask_overridden=True)
    if updater.actor_optimizer.param_groups[0]['lr'] != plan['ppo']['actor_lr'] or \
            updater.critic_optimizer.param_groups[0]['lr'] != plan['ppo']['critic_lr']:
        raise RuntimeError('PPO learning rates differ from fixed plan')
    return updater


class Runner:
    def __init__(self, plan, out, backend, *, device, make_updater, source_sha, plan_sha256,
                 smoke=False, tb=None, after_event=None):
        self.plan = check_plan(plan, smoke)
        self.out, self.backend, self.device = Path(out), backend, device
        self.make_updater, self.tb, self.after_event = make_updater, tb, after_event
        self.source_sha, self.plan_sha256, self.smoke = source_sha, plan_sha256, smoke
        self.events = events(plan)
        self.state_path = self.out / 'STATE.json'

    def save_state(self):
        write_atomic(self.state_path, self.state)

    def start(self, resume):
        if resume:
            for failure in self.out.glob('LAUNCH_*_ABORT.json'):
                if json.loads(failure.read_text()).get('verdict') in ('INVALID_HOST', 'INVALID_SOURCE'):
                    raise RuntimeError('invalid host/source voided this run; automatic resume is forbidden')
            self.state = json.loads(self.state_path.read_text())
            if (self.state.get('format') != STATE_FORMAT or self.state['source_sha'] != self.source_sha
                    or self.state['plan_sha256'] != self.plan_sha256 or self.state['smoke'] != self.smoke):
                raise RuntimeError('resume requires exact source SHA, plan bytes and mode')
            completed = self.state['completed']
            if completed != [event_id(e) for e in self.events[:len(completed)]]:
                raise RuntimeError('completed events are not a valid deterministic prefix')
            if len(completed) < len(self.events):
                eid = event_id(self.events[len(completed)])
                paths = list((self.out / 'W').glob(eid + '*'))
                if eid == 'final_test' and (self.out / 'final').exists():
                    paths.append(self.out / 'final')
                for path in paths:
                    if '.aborted_' not in path.name:
                        path.rename(path.with_name(path.name + '.aborted_%d' % time.time_ns()))
        else:
            (self.out / 'W').mkdir(exist_ok=False)
            self.updater = self.make_updater()
            ref = RC.save_full(self.updater, self.out / 'W' / 'initial_state.pth', arm='W', k=0)
            self.state = dict(format=STATE_FORMAT, source_sha=self.source_sha, plan_sha256=self.plan_sha256,
                              smoke=self.smoke, completed=[], k=0, checkpoint=ref, initial_checkpoint=ref,
                              history=[], updates=[], best=None, stopped=None, final=None)
            self.save_state()
        self.updater = self.make_updater()
        RC.load_full(self.updater, self.state['checkpoint'])

    def scalars(self, stage, k, values):
        if self.tb:
            self.tb.scalars(stage, k, values)

    def run(self, resume=False, pause_after_event=None):
        self.start(resume)
        for index, event in enumerate(self.events):
            eid = event_id(event)
            if eid in self.state['completed']:
                continue
            if self.state['stopped']:
                break
            seed_globals(self.plan['seeds']['event_seed_base'] + index)
            started = time.monotonic()
            kind, k, _ = event
            if kind == 'validation':
                self.validation(k)
            elif kind == 'update':
                self.update(k)
            else:
                self.final_test()
            # Validate the measured event before admitting its checkpoint or
            # completion marker. An exception leaves the prior STATE durable.
            if self.after_event:
                self.after_event(eid)
            self.state['completed'].append(eid)
            self.state.setdefault('event_wall_s', {})[eid] = time.monotonic() - started
            self.save_state()
            self.rotate()
            self.scalars('00_status', k, dict(completed_updates=self.state['k'],
                                             remaining_updates=self.plan['schedule']['updates'] - self.state['k'],
                                             event_wall_s=self.state['event_wall_s'][eid],
                                             wall_epoch_s=time.time()))
            if self.tb:
                self.tb.flush()
            if pause_after_event == eid:
                return dict(verdict='PAUSED_DEV', last_event=eid)
        if self.state['stopped']:
            return dict(verdict='SAFETY_STOP_DEV', stopped=self.state['stopped'],
                        final_checkpoint=self.state['checkpoint'], decision='NOT_RUN')
        return dict(verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW', final=self.state['final'])

    def rotate(self):
        """Only delete own durable superseded states after STATE atomically commits.
        Initial, latest and current best actors survive. Receipts retain hashes."""
        keep = {self.state['checkpoint']['path'], self.state['initial_checkpoint']['path']}
        if self.state.get('initial'):
            keep.add(self.state['initial']['weights']['path'])
        if self.state['best']:
            keep.add(self.state['best']['weights']['path'])
        for update in self.state['updates']:
            ref = update.get('checkpoint')
            if ref and ref['path'] not in keep:
                path = Path(ref['path'])
                if self.out.resolve() in path.resolve().parents:
                    path.unlink(missing_ok=True)
                    update['rotated'] = True
        for entry in self.state['history']:
            ref = entry['weights']
            if ref['path'] not in keep:
                path = Path(ref['path'])
                if self.out.resolve() in path.resolve().parents:
                    path.unlink(missing_ok=True)
                    entry['rotated'] = True
        self.save_state()

    def record_diagnostics(self, records, stage, k):
        wm = watch_metrics(records)
        self.scalars(stage + '_watch', k, dict(mean_watch_steps=wm['mean_watch_steps'],
                                              ever_watch_fraction=wm['ever_watch'] / max(1, wm['n']),
                                              **wm['loss_counts']))
        for value, count in wm['watch_steps_histogram'].items():
            self.scalars(stage + '_watch_histogram', k, {'steps_' + value: count})
        if records and 'reward_diagnostics' in records[0]:
            for record in records:
                audit = reward_audit(record)
                for code, group in audit['by_outcome'].items():
                    self.scalars(stage + '_reward_outcome_' + code, k, group['means'])
            self.scalars(stage + '_reward', k, {key: float(np.mean([r['reward_diagnostics']['means'][key]
                                                                   for r in records]))
                                              for key in records[0]['reward_diagnostics']['means']})
        return wm

    def update(self, k):
        spec, tag = train_spec(self.plan, k), event_id(('update', k, 'W'))
        # Never leave a next-scene worker active while preparing evaluation cells.
        next_spec = train_spec(self.plan, k + 1) if (k < self.plan['schedule']['updates']
                    and k % self.plan['schedule']['validate_every']) else None
        started = time.monotonic()
        record, rollout, info, _ = self.backend.collect(self.updater, spec, self.out / 'W', tag,
                         reward_config(self.plan), self.plan['seeds']['collection_seed_base'] + k, next_spec)
        collected = time.monotonic()
        SRD.cpu_memory_phase(self.out / 'W' / tag, 'COLLECTED')
        if bool(rollout['d_latch'].any()):
            raise RuntimeError('INVALID_RULE: latch row in watch_v1 PPO')
        audit = reward_audit(record)
        if k == 1:
            write_x(self.out / 'W' / (tag + '_FIRST_BATCH_AUDIT.json'), audit)
        stop = RC.unsafe_batch(record['table'], spec['n'], self.plan['safety_stop']['training_batch_fraction'])
        if stop:
            self.state['stopped'] = dict(k=k, crash=record['table']['crash'],
                                         target_collision=record['table']['target_collision'],
                                         rule='before update; final checkpoint is state before this batch')
            result = dict(verdict='SAFETY_STOP_DEV', optimizer_steps=0)
            ref = self.state['checkpoint']
        else:
            remaining = self.plan['resources']['compute_timeout_s'] - record.get('compute_wall_s', 0.)
            if remaining <= 0:
                raise TimeoutError('INCOMPLETE_DEV: collection consumed batch deadline')
            SRD.cpu_memory_phase(self.out / 'W' / tag, 'BEFORE_UPDATE')
            with SRD.batch_timeout(remaining):
                result = self.updater.update(rollout, consume_rollout=self.plan['resources']['consume_rollout'],
                    cpu_compaction_chunk_rows=self.plan['resources']['cpu_compaction_chunk_rows'])
            SRD.cpu_memory_phase(self.out / 'W' / tag, 'AFTER_UPDATE')
            if result.get('requires_abort'):
                write_x(self.out / 'W' / (tag + '_UPDATE_ABORT.json'), result)
                raise RuntimeError('INCOMPLETE_DEV: PPO requested abort')
            ref = RC.save_full(self.updater, self.out / 'W' / (tag + '_state.pth'), arm='W', k=k)
            self.state['k'], self.state['checkpoint'] = k, ref
        del rollout
        SRD.cpu_memory_phase(self.out / 'W' / tag, 'ROLLOUT_RELEASED')
        pruned = self.backend.prune(info) if hasattr(self.backend, 'prune') else None
        wm = self.record_diagnostics([record], 'train', k)
        receipt = dict(k=k, cell=record, reward_audit=audit, watch=wm, update=result, checkpoint=ref,
                       collection_s=collected - started, update_s=time.monotonic() - collected,
                       wall_s=time.monotonic() - started, pruned_scene_manifest=pruned)
        receipt_ref = write_x(self.out / 'W' / (tag + '_UPDATE.json'), receipt)
        self.state['updates'].append(dict(k=k, checkpoint=ref, receipt=receipt_ref,
                                          rollback=bool(result.get('rollback')), safety_stop=stop))
        table = record['table']
        self.scalars('train', k, {x: table[y] for x, y in (('success', 'success_rate'), ('crash', 'crash_rate'),
                      ('target_collision', 'target_collision_rate'), ('intervention_share', 'intervention_share'))})
        for epoch in result.get('ppo_epochs', []):
            self.scalars('optimizer_epoch', (k - 1) * 4 + epoch['epoch'],
                         {x: epoch[x] for x in ('actor_loss', 'critic_loss', 'mean_kl')})
        self.scalars('optimizer', k, dict(final_mean_kl=result.get('final_mean_kl'),
                     rollback=int(bool(result.get('rollback'))), **result.get('actor_mask_overridden', {})))
        self.scalars('timing', k, {x: receipt[x] for x in ('collection_s', 'update_s', 'wall_s')})

    def evaluate_cells(self, updater, directory, prefix, specs):
        records = []
        for i, spec in enumerate(specs):
            r, _ = self.backend.evaluate(updater, spec, directory, prefix + '_%d' % i, reward_config(self.plan))
            records.append(r)
        return records

    def weights(self, path, **meta):
        SRD.disk_guard(path.parent, 5_000_000)
        ST.save_checkpoint(self.updater.actor, str(path), dict(dev_watch_train=True, **meta))
        return dict(path=str(path), sha256=SI.sha_file(path), actor_digest=tensor_digest(self.updater.actor.state_dict()))

    def validation(self, k):
        self.backend.join() if hasattr(self.backend, 'join') else None
        tag = event_id(('validation', k, 'W'))
        records = self.evaluate_cells(self.updater, self.out / 'W', tag, self.plan['population']['validation'])
        summary = density_summary(records)
        entry = dict(k=k, summary=summary, weights=self.weights(self.out / 'W' / (tag + '_weights.pth'), k=k),
                     watch=self.record_diagnostics(records, 'validation', k),
                     cells=[dict(tag=r['tag'], scene_digest=r['scene_digest'], per_env=r['per_env']) for r in records])
        if k == 0:
            self.state['initial'] = entry
        self.state['history'].append(entry)
        self.state['best'] = RC.best_entry(self.state['history'])
        write_x(self.out / 'W' / (tag + '_VALIDATION.json'), entry)
        values = {'macro_success': macro(summary, 'success_rate')}
        for bars, d in summary.items():
            values.update({key + '_bars' + bars: d[key] for key in ('success_rate', 'crash_rate',
                          'target_collision_rate', 'intervention_share')})
        self.scalars('00_validation', k, values)
        self.scalars('00_status', k, dict(validation_macro_success=values['macro_success']))

    def final_test(self):
        self.backend.join() if hasattr(self.backend, 'join') else None
        directory = self.out / 'final'
        directory.mkdir(exist_ok=False)
        initial = self.state['initial']['weights']
        policies = dict(initial=initial, W_final=self.weights(directory / 'final_weights.pth', k=self.state['k']))
        best = self.state['best']
        policies['W_best'] = best['weights'] if best else initial
        updater, evaluated, final = self.make_updater(), {}, {}
        signatures = None
        for name, ref in policies.items():
            digest = ref['actor_digest']
            if digest not in evaluated:
                if SI.sha_file(ref['path']) != ref['sha256']:
                    raise RuntimeError('final-test weights hash mismatch')
                updater.actor.load_state_dict(torch.load(ref['path'], map_location='cpu')['model'], strict=True)
                if tensor_digest(updater.actor.state_dict()) != digest:
                    raise RuntimeError('actor digest mismatch')
                records = self.evaluate_cells(updater, directory, 'final_test_' + name, self.plan['population']['test'])
                sig = [(r['seed'], r['bars'], r['offset'], r['scene_digest'], r['per_env']['prior_route_excluded'])
                       for r in records]
                if signatures is not None and signatures != sig:
                    raise RuntimeError('INVALID_PAIRING: test scenes or exclusions differ')
                signatures = sig
                by_density = {}
                for r in records:
                    by_density.setdefault(str(r['bars']), []).extend(
                        bool(o == OR.SUCCESS) for o, excluded in zip(r['per_env']['outcome'],
                             r['per_env']['prior_route_excluded']) if not excluded)
                evaluated[digest] = dict(evaluated_as=name, summary=density_summary(records),
                    success_by_density=by_density, watch=self.record_diagnostics(records, 'test_' + name, 0),
                    cells=[dict(tag=r['tag'], scene_digest=r['scene_digest']) for r in records])
            final[name] = dict(weights=ref, **evaluated[digest])
        result = dict(policies=final, decision=decide(final),
                      best_fallback='NO_ADMISSIBLE_CHECKPOINT' if best is None else
                                    'INITIAL_SELECTED' if best['k'] == 0 else None,
                      verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
        result['record'] = write_x(directory / 'final_test_RESULT.json', result)
        self.state['final'] = result


def main(argv=None):
    parser = argparse.ArgumentParser(__doc__)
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
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(path.relative_to(ROOT))],
                   cwd=ROOT, check=True, capture_output=True, timeout=30)
    plan = check_plan(plan_for_mode(canonical_plan(), args.smoke), args.smoke)
    if args.pause_after_event and args.pause_after_event not in [event_id(e) for e in events(plan)]:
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
    write_x(out / ('LAUNCH_%02d.json' % launch), dict(args=vars(args), plan=str(path),
        plan_sha256=PLAN_SHA256, effective_plan=plan, source=source, pid=os.getpid(),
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
    tb, host_tb = SI.TB(tb_root, 'W'), SI.TB(tb_root, 'host')
    watchdog = SRD.StrictWatchdog(out, host_tb, 'watch', period=5., gpu_max_mb=resources['GPU_watchdog_MiB'],
        max_rss_gib=resources['RSS_GiB'], min_disk_gb=resources['min_free_disk_GB'],
        min_avail_gib=resources['min_available_RAM_GiB'])
    backend = NativeBackend(plan, out, args.device, plan['schedule']['steps'])
    def terminated(signum, frame):
        raise SystemExit('INCOMPLETE_DEV: SIGTERM; resume from durable STATE only')
    signal.signal(signal.SIGTERM, terminated)
    started = time.monotonic()
    def checked(eid):
        watchdog.assert_healthy()
        if time.monotonic() - started > 64800:
            raise TimeoutError('INCOMPLETE_DEV: fixed launch 64800-second limit')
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
        runner = Runner(plan, out, backend, device=args.device, source_sha=source['sha'],
                        plan_sha256=PLAN_SHA256, smoke=args.smoke, tb=tb,
                        make_updater=lambda: new_updater(plan, args.device), after_event=checked)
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
        audit = dict(error=repr(exc), verdict='INCOMPLETE_DEV', launch=launch, watchdog_peak=watchdog.peak)
        try:
            audit['kernel_after'] = SRD.kernel_snapshot(out / ('launch_%02d.error.kernel.log' % launch))
            audit['host_fault'] = audit['kernel_after'] != before
            audit['source_manifest_equal'] = SRD.source_manifest() == manifest
            if audit['host_fault']:
                audit['verdict'] = 'INVALID_HOST'
            elif not audit['source_manifest_equal']:
                audit['verdict'] = 'INVALID_SOURCE'
        except Exception as check_error:
            audit['audit_error'] = repr(check_error)
        write_x(out / ('LAUNCH_%02d_ABORT.json' % launch), audit)
        SRD.status(out, verdict=audit['verdict'], pid=os.getpid(), launch=launch, error=repr(exc))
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
