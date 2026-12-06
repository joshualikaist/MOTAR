#!/usr/bin/env python3
"""DEV continuous two-arm reward contrast: L = legacy reward, P = potential_v1 reward.

Both arms start from the same checkpoint and fresh critic, use the same PPO hyper-parameters and the
opt-in actor mask for D-overridden rows, and train on the same scene for update k (L first, then P).
Training is continuous: no incumbent restore. Validation every `validate_every` updates selects a
separate best-by-validation checkpoint per arm; the final test runs once on fresh seeds.

Requires the committed PLAN_REWARD_CONTRAST JSON, a clean committed source tree and the same source
SHA on every resume. Ground truth reaches reward, critic and evaluation only, never the actor.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import inspect
import io
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import signal
import subprocess
import time

import numpy as np
import torch

from tools import vnext_student_imitation as SI
from tools import vnext_scene_preparation as PREP
from tools import vnext_success_replay as SRD
from tools.runtime_fingerprint import runtime_fingerprint
from motar_vnext import outcome_reward as OR
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_REWARD_CONTRAST_2026-12-07.json'
AMENDMENT = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_REWARD_CONTRAST_A1_2026-12-07.json'
ARMS = ('L', 'P')
STATE_FORMAT = 'vnext-reward-contrast-state-v1'
CKPT_FORMAT = 'vnext-reward-contrast-ckpt-v1'
KERNEL_PATTERN = 'Machine check|segfault|general protection'
# Saved per-step columns of evaluation cells (validation/test). Training cells save no per-step file:
# their per-episode outcomes, tables and reward diagnostics stay in RESULT.json (disk budget, see plan).
EVAL_TELEMETRY_KEYS = ('alive', 'valid_alive', 'valid_done', 'native_done', 'prior_route_excluded', 'outcome',
                       'mode', 'hold', 'contact', 'd_latch', 'd_scan', 'd_enforced', 'reason', 'detected',
                       'rewards', 'actions', 'judge_distance', 'judge_relative_speed', 'judge_visible',
                       'judge_clipped', 'judge_final', 'judge_safe')


# ----------------------------------------------------------------------------------------------- pure helpers
def reward_config(arm, plan):
    """Exact reward configuration of an arm; P's shaping discount must equal the PPO discount."""
    gamma = plan['ppo']['gamma']
    version = plan['arms'][arm]['reward_version']
    if version == 'legacy':
        cfg = OR.RewardConfig()
        if cfg != SI.bench_cfg(1, 20, 1).reward_cfg:
            raise ValueError('legacy reward differs from the native bench default')
        return cfg
    cfg = OR.RewardConfig(reward_version=version, shaping_gamma=plan['arms'][arm]['shaping_gamma'])
    if cfg.shaping_gamma != gamma:
        raise ValueError('shaping_gamma must equal the PPO gamma')
    return cfg


def check_plan(plan):
    s = plan['schedule']
    updates, every = s['updates_per_arm'], s['validate_every']
    if type(updates) is not int or updates < 1 or type(every) is not int or every < 1:
        raise ValueError('updates_per_arm and validate_every must be positive integers')
    if set(plan['arms']) != set(ARMS):
        raise ValueError('arms must be exactly L and P')
    if plan['arms']['L']['reward_version'] != 'legacy' or plan['arms']['P']['reward_version'] != 'potential_v1':
        raise ValueError('L must be legacy and P potential_v1')
    for arm in ARMS:
        reward_config(arm, plan)
    gae = inspect.signature(SR.finite_horizon_gae).parameters
    if gae['gamma'].default != plan['ppo']['gamma'] or gae['lam'].default != plan['ppo'].get('gae_lambda', 0.95):
        raise ValueError('PPOUpdate GAE discount/lambda differ from the plan')
    if plan['ppo'].get('actor_mask_overridden') is not True or plan['ppo'].get('success_replay') is not False:
        raise ValueError('both arms use actor_mask_overridden=True and no success replay')
    train = plan['population']['train']
    if [c['k'] for c in train] != list(range(1, updates + 1)):
        raise ValueError('one training scene per update k=1..updates_per_arm')
    lo, hi = plan['population']['train_bars_range']
    if any(not lo <= c['bars'] <= hi for c in train) or len({c['seed'] for c in train}) != len(train):
        raise ValueError('training bars outside range or repeated training seed')
    for name in ('validation', 'test'):
        cells = plan['population'][name]
        if not cells or any(set(c) != {'seed', 'bars', 'n', 'offset'} for c in cells):
            raise ValueError(name + ' cells need seed/bars/n/offset')
    seeds = [{c['seed'] for c in plan['population'][k]} for k in ('validation', 'test')]
    seeds.append({c['seed'] for c in train})
    if seeds[0] & seeds[1] or seeds[0] & seeds[2] or seeds[1] & seeds[2]:
        raise ValueError('train/validation/test seeds must be disjoint')
    return plan


def validation_points(plan):
    s = plan['schedule']
    points = list(range(s['validate_every'], s['updates_per_arm'] + 1, s['validate_every']))
    if not points or points[-1] != s['updates_per_arm']:
        points.append(s['updates_per_arm'])
    return points


def events(plan):
    """Deterministic event order: shared k=0 validation, then per k update L, update P, and on validation
    points validation L, validation P; final test last."""
    points = set(validation_points(plan))
    out = [('validation', 0, 'shared')]
    for k in range(1, plan['schedule']['updates_per_arm'] + 1):
        out += [('update', k, arm) for arm in ARMS]
        if k in points:
            out += [('validation', k, arm) for arm in ARMS]
    out.append(('final_test', plan['schedule']['updates_per_arm'], 'all'))
    return out


def event_id(event):
    kind, k, who = event
    return 'final_test' if kind == 'final_test' else '%s_k%02d_%s' % (kind, k, who)


def train_spec(plan, k):
    spec = plan['population']['train'][k - 1]
    if spec['k'] != k:
        raise ValueError('training scene index mismatch')
    return dict(seed=spec['seed'], bars=spec['bars'], n=spec['n'], offset=spec['offset'])


def unsafe_batch(table, n, fraction=0.10):
    limit = math.ceil(fraction * n)
    return table['crash'] >= limit or table['target_collision'] >= limit


def density_summary(records):
    """Aggregate evaluation cells by density from per-episode outcomes (route-excluded episodes dropped)."""
    by = {}
    for r in records:
        by.setdefault(int(r['bars']), []).append(r)
    out = {}
    for bars, rs in sorted(by.items()):
        outcome, entry, contact_eps, interv, share = [], [], 0, 0, 0
        for r in rs:
            per = r['per_env']
            keep = [not x for x in per['prior_route_excluded']]
            outcome += [o for o, v in zip(per['outcome'], keep) if v]
            entry += [bool(e) for e, v in zip(per['admissible_hold_entry'], keep) if v]
            contacts = r['table'].get('contacts', {})
            contact_eps += int(contacts.get('contact_episodes', 0)) if isinstance(contacts, dict) else 0
            interv += r['table']['interv_steps_sum']
            share += r['table']['share_steps_sum']
        outcome, entry = np.asarray(outcome), np.asarray(entry, dtype=bool)
        n = len(outcome)
        success = outcome == OR.SUCCESS
        count = lambda code: int((outcome == code).sum())
        out[str(bars)] = dict(
            n=n, success=int(success.sum()), success_rate=float(success.mean()) if n else None,
            crash=count(OR.CRASH), crash_rate=count(OR.CRASH) / n if n else None,
            target_collision=count(OR.TARGET_COLLISION),
            target_collision_rate=count(OR.TARGET_COLLISION) / n if n else None,
            safe_miss=count(OR.SAFE_MISS), safe_miss_rate=count(OR.SAFE_MISS) / n if n else None,
            timeout=count(OR.TIMEOUT), contact_episodes=contact_eps,
            contact_episode_rate=contact_eps / n if n else None,
            entry=int(entry.sum()), entry_rate=float(entry.mean()) if n else None,
            success_given_entry=(int((success & entry).sum()) / int(entry.sum())) if entry.any() else None,
            intervention_share=interv / share if share else None,
            success_wilson95=SI.wilson(int(success.sum()), n))
    return out


def macro(summary, key):
    values = [d[key] for d in summary.values()]
    return float(np.mean(values)) if values and all(v is not None for v in values) else None


def selection_key(summary, k, crash_max=0.02, tc_max=0.02):
    """Admissible = CRASH and TARGET_COLLISION <= 2 % at every density. Order: macro success, then lower
    macro (CRASH+TC), then lower macro intervention, then earlier k."""
    admissible = all(d['crash_rate'] <= crash_max and d['target_collision_rate'] <= tc_max for d in summary.values())
    collisions = float(np.mean([d['crash_rate'] + d['target_collision_rate'] for d in summary.values()]))
    interventions = macro(summary, 'intervention_share')
    return admissible, (macro(summary, 'success_rate'), -collisions, -(interventions or 0.0), -k)


def best_entry(history, rule=None):
    """history: list of dict(k, summary, ...). Best admissible entry, or None.

    Original plan: admissible = CRASH and TC <= 2 % at every density. Amendment A1 (rule with
    'selection_relative_margin'): per density CRASH/TC <= max(2 %, initial k=0 rate + margin), so a
    baseline at 1.5-3 % TC does not make every checkpoint inadmissible. The result records whether the
    best is the initial policy (initial_fallback)."""
    best = None
    initial = next((h['summary'] for h in history if h['k'] == 0), None)
    for entry in history:
        if rule is not None and 'selection_relative_margin' in rule and initial is not None:
            m, cap = rule['selection_relative_margin'], rule['selection_abs_max']
            admissible = all(d['crash_rate'] <= max(cap, initial[b]['crash_rate'] + m) + 1e-12 and
                             d['target_collision_rate'] <= max(cap, initial[b]['target_collision_rate'] + m) + 1e-12
                             for b, d in entry['summary'].items())
            key = selection_key(entry['summary'], entry['k'])[1]
        else:
            admissible, key = selection_key(entry['summary'], entry['k'])
        if admissible and (best is None or tuple(key) > tuple(best[1])):
            best = (entry, key)
    if best is None:
        return None
    return dict(k=best[0]['k'], key=list(best[1]), weights=best[0]['weights'], initial_fallback=best[0]['k'] == 0)


def entry_funnel(cells, outcome_cfg=None):
    """Split non-successful valid episodes into never-entered vs entered-then-broken, with overlapping reasons.

    cells: list of dict(small=<cell telemetry dict, arrays [T,N]>, outcome=<per-env native outcome list>,
    bars=int). Geometry/visibility/speed are post-step (t+dt) judge values; mode/clipping/latch/detection are
    the values the native hold judgement used at that step. Descriptive only, not causal.
    """
    c = outcome_cfg or OR.OutcomeConfig()
    total = {}

    def bump(group, key, mask):
        total.setdefault(group, {})
        total[group][key] = total[group].get(key, 0) + int(mask.sum())

    for cell in cells:
        s = cell['small']
        alive = np.asarray(s['valid_alive'], dtype=bool)
        valid = ~np.asarray(s['prior_route_excluded'], dtype=bool)
        outcome = np.asarray(cell['outcome'])
        hold = np.asarray(s['hold'])
        d = np.asarray(s['judge_distance'], dtype=np.float64)
        v = np.asarray(s['judge_relative_speed'], dtype=np.float64)
        vis = np.asarray(s['judge_visible'], dtype=bool)
        clip = np.asarray(s['judge_clipped'], dtype=bool)
        fin = np.asarray(s['judge_final'], dtype=bool)
        safe = np.asarray(s['judge_safe'], dtype=bool)
        latch = np.asarray(s['d_latch'], dtype=bool)
        det = np.asarray(s['detected'], dtype=bool)
        group = 'bars%d' % int(cell['bars'])
        considered = valid & (outcome != OR.SUCCESS)
        entered = ((hold > 0) & alive).any(0)
        ever_final = (fin & alive).any(0)
        bump(group, 'episodes_valid', valid)
        bump(group, 'success', valid & (outcome == OR.SUCCESS))
        bump(group, 'non_success', considered)
        never = considered & ~entered
        bump(group, 'never_entered', never)
        bump(group, 'never_entered/never_final', never & ~ever_final)
        nf = never & ever_final
        bump(group, 'never_entered/ever_final', nf)
        fd = np.where(fin & alive, d, np.inf)
        closest = fd.argmin(0)
        cols = np.arange(d.shape[1])
        at = lambda a: a[closest, cols]
        ever_latch = (latch & alive).any(0)
        in_entry_band = (fin & alive & (d > c.contact_r_m) & (d <= c.hold_entry_r_m)).any(0)
        reasons = {
            'distance_never_le_entry_0.60': fd.min(0) > c.hold_entry_r_m,
            'closest_within_contact_band_le_0.40': fd.min(0) <= c.contact_r_m,
            'never_in_entry_band_0.40_0.60': ~in_entry_band,
            'rel_speed_gt_stop_at_closest': at(v) > c.stop_speed_mps,
            'target_not_visible_at_closest': ~at(vis),
            'not_detected_at_closest': ~at(det),
            'clipped_by_filter_at_closest': at(clip),
            'unsafe_at_closest': ~at(safe),
            'not_latched_at_closest': ~at(latch),
            'latch_never_engaged': ~ever_latch,
        }
        for name, mask in reasons.items():
            bump(group, 'never_entered/ever_final/' + name, nf & mask)
        broken = considered & entered
        bump(group, 'entered', valid & entered)
        bump(group, 'entered_non_success', broken)
        prev = np.vstack([np.zeros_like(hold[:1]), hold[:-1]])
        breaks = (prev > 0) & (hold == 0) & alive
        has_break = breaks.any(0)
        bump(group, 'entered_non_success/ended_while_holding_no_break', broken & ~has_break)
        first = breaks.argmax(0)
        b = lambda a: a[first, cols]
        follow_ok = (b(fin) & b(vis) & b(safe) & (b(v) <= c.stop_speed_mps) & b(latch) & ~b(clip)
                     & (b(d) > c.contact_r_m) & (b(d) <= c.success_r_m))
        at_break = {
            'distance_gt_0.70': b(d) > c.success_r_m,
            'distance_le_0.40': b(d) <= c.contact_r_m,
            'rel_speed_gt_stop': b(v) > c.stop_speed_mps,
            'target_not_visible': ~b(vis),
            'clipped_by_filter': b(clip),
            'latch_released': ~b(latch),
            'left_final': ~b(fin),
            'unsafe_contact': ~b(safe),
            'detection_fraction_reset': follow_ok,
        }
        bump(group, 'entered_non_success/broken', broken & has_break)
        for name, mask in at_break.items():
            bump(group, 'entered_non_success/broken/first_break/' + name, broken & has_break & mask)
        for code, name in ((OR.CRASH, 'crash'), (OR.TARGET_COLLISION, 'target_collision'),
                           (OR.SAFE_MISS, 'safe_miss'), (OR.TIMEOUT, 'timeout')):
            bump(group, 'entered_non_success/outcome/' + name, broken & (outcome == code))
            bump(group, 'never_entered/outcome/' + name, never & (outcome == code))
    overall = {}
    for counts in total.values():
        for key, value in counts.items():
            overall[key] = overall.get(key, 0) + value
    total['all'] = overall
    return dict(counts=total, thresholds=dict(entry_m=c.hold_entry_r_m, contact_m=c.contact_r_m,
                                              success_m=c.success_r_m, stop_speed_mps=c.stop_speed_mps),
                scope='descriptive; reasons overlap; closest approach over FINAL alive steps; first break only')


def paired(a, b):
    """a, b: per-episode success lists on identical scenes. Exact McNemar with discordant pair counts."""
    a, b = np.asarray(a, dtype=bool), np.asarray(b, dtype=bool)
    if a.shape != b.shape:
        raise ValueError('paired outcomes need identical episode lists')
    only_a, only_b = int((a & ~b).sum()), int((~a & b).sum())
    return dict(n=int(a.size), a=int(a.sum()), b=int(b.sum()), only_a=only_a, only_b=only_b,
                diff=(int(a.sum()) - int(b.sum())) / a.size if a.size else None,
                mcnemar_exact_p=SI.mcnemar_exact(only_a, only_b))


def decide(final, rule):
    """Descriptive DEV labels fixed by the plan before any data. final[policy]['summary'] per density;
    final[policy]['success_by_density'][bars] = per-episode success lists in a fixed episode order.

    Amendment A1 (rule with 'relative_safety_margin'): P_PROMISING_DEV needs P-L macro >= p_minus_l_min and,
    per density, P's CRASH and TC rates <= L's + margin; absolute <= 2 % safety is a separate per-policy label."""
    def safe(summary):
        return all(d['crash_rate'] <= rule['crash_max'] and d['target_collision_rate'] <= rule['tc_max']
                   for d in summary.values())
    L, P, I = final['L_final'], final['P_final'], final['initial']
    diff = macro(P['summary'], 'success_rate') - macro(L['summary'], 'success_rate')
    p_safe, l_safe = safe(P['summary']), safe(L['summary'])
    relative = None
    if 'relative_safety_margin' in rule:
        m = rule['relative_safety_margin']
        relative = all(P['summary'][b]['crash_rate'] <= L['summary'][b]['crash_rate'] + m + 1e-12 and
                       P['summary'][b]['target_collision_rate'] <= L['summary'][b]['target_collision_rate'] + m + 1e-12
                       for b in L['summary'])
        contrast = 'P_PROMISING_DEV' if diff >= rule['p_minus_l_min'] - 1e-12 and relative else 'NO_CLEAR_GAIN_DEV'
    else:
        contrast = 'P_PROMISING_DEV' if diff >= rule['p_minus_l_min'] and p_safe else 'NO_CLEAR_GAIN_DEV'
    pooled_l = sum((L['success_by_density'][d] for d in sorted(L['success_by_density'])), [])
    pooled_i = sum((I['success_by_density'][d] for d in sorted(I['success_by_density'])), [])
    learn = paired(pooled_l, pooled_i)
    per_density = {d: paired(L['success_by_density'][d], I['success_by_density'][d])
                   for d in sorted(L['success_by_density'])}
    learns = learn['only_a'] > learn['only_b'] and learn['mcnemar_exact_p'] < rule['mcnemar_alpha']
    learning = 'L_PPO_LEARNS_DEV' if learns else 'NO_LEARNING_DEV'
    p_vs_l = {d: paired(P['success_by_density'][d], L['success_by_density'][d]) for d in sorted(P['success_by_density'])}
    safety_labels = {name: ('SAFETY_OK' if safe(pol['summary']) else 'SAFETY_ABOVE_2PCT')
                     for name, pol in final.items()}
    return dict(contrast_label=contrast, learning_label=learning, p_minus_l_macro_success=diff,
                p_relative_safety_met=relative, safety_labels=safety_labels, rule=dict(rule),
                p_safety_met=p_safe, l_safety_met=l_safe, l_final_vs_initial_pooled=learn,
                l_final_vs_initial_per_density=per_density, p_final_vs_l_final_per_density=p_vs_l,
                scope='DEV, one seed pair, one training scene sequence; descriptive labels fixed in the plan')


def tensor_digest(state_dict):
    h = hashlib.sha256()
    for key in sorted(state_dict):
        value = state_dict[key]
        h.update(key.encode())
        if torch.is_tensor(value):
            h.update(value.detach().cpu().contiguous().numpy().tobytes())
        else:
            h.update(repr(value).encode())
    return h.hexdigest()


# ----------------------------------------------------------------------------------------------- persistence
def write_atomic(path, data):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w') as stream:
        stream.write(SI.jdump(SI.clean_nan(data)) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def write_x(path, data):
    with Path(path).open('x') as stream:
        stream.write(SI.jdump(SI.clean_nan(data)) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    return dict(path=str(path), sha256=SI.sha_file(path))


def save_full(updater, path, **meta):
    state = dict(format=CKPT_FORMAT, ppo=updater.state_dict(), meta=meta)
    buffer = io.BytesIO()
    torch.save(state, buffer)
    SRD.disk_guard(Path(path).parent, buffer.tell() + 1_000_000)
    with Path(path).open('xb') as stream:
        stream.write(buffer.getbuffer())
        stream.flush()
        os.fsync(stream.fileno())
    return dict(path=str(path), sha256=SI.sha_file(path), bytes=buffer.tell(),
                actor_digest=tensor_digest(updater.actor.state_dict()))


def load_full(updater, ref):
    if SI.sha_file(ref['path']) != ref['sha256']:
        raise RuntimeError('checkpoint hash mismatch: ' + ref['path'])
    state = torch.load(ref['path'], map_location='cpu')
    if state.get('format') != CKPT_FORMAT:
        raise ValueError('not a reward-contrast checkpoint')
    updater.load_state_dict(state['ppo'])
    return state['meta']


def seed_globals(seed):
    random.seed(seed)
    np.random.seed(seed % 2**32)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def compact_kernel_log(path):
    """Kernel fault count with only the matching lines kept (full journals are ~1.8 MB per snapshot)."""
    query = subprocess.run(['journalctl', '-k', '-b', '0', '--no-pager'], capture_output=True, text=True,
                           encoding='utf-8', errors='strict', check=True, timeout=60)
    if not query.stdout.strip() or query.stdout.strip() == '-- No entries --':
        raise RuntimeError('INVALID_HOST: kernel journal unavailable')
    lines = query.stdout.splitlines()
    matched = [line for line in lines if re.search(KERNEL_PATTERN, line)]
    write_x(Path(path), dict(count=len(matched), journal_lines=len(lines),
                             journal_sha256=hashlib.sha256(query.stdout.encode()).hexdigest(),
                             matched=matched, scope='compact: matching lines only'))
    return len(matched)


# ----------------------------------------------------------------------------------------------- backend
class NativeBackend:
    """Native batched bench through tools/vnext_success_replay.cell (exact A8 cell path)."""

    def __init__(self, plan, out, device, steps, smoke=False):
        self.plan, self.out, self.device, self.steps = plan, Path(out), device, steps
        self.pending, self.ready = {}, {}

    @staticmethod
    def key(spec):
        return (spec['seed'], spec['bars'], spec['n'], spec['offset'])

    def base_cfg(self, spec):
        return dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], spec['n']), compute_critic=True)

    def prefetch(self, spec):
        if SRD.ACTIVE_PREFETCH_STORE is None or self.pending or self.key(spec) in self.ready:
            return
        self.pending[self.key(spec)] = SRD.ACTIVE_PREFETCH_STORE.request(self.base_cfg(spec), spec['offset'],
                                                                         self.steps)

    def join(self):
        """Finish any prefetch before other preparation (one owned preparation at a time)."""
        for key, request in list(self.pending.items()):
            self.ready[key] = request.take()
            del self.pending[key]

    def scene(self, spec):
        key = self.key(spec)
        if key in self.ready:
            return self.ready.pop(key)
        if key in self.pending:
            self.join()
            return self.ready.pop(key)
        self.join()
        return SRD.prepare_input(self.base_cfg(spec), spec['offset'], self.steps)

    def prune(self, info):
        """Remove a consumed training scene's cache entry (its manifest is kept under pruned_scenes/)."""
        entry = Path(info['entry']) if info and info.get('entry') else None
        if entry is None or self.out not in entry.parents or not (entry / 'MANIFEST.json').exists():
            return None
        keep = self.out / 'pruned_scenes'
        keep.mkdir(exist_ok=True)
        target = keep / (entry.name + '.MANIFEST.json')
        if not target.exists():
            shutil.copyfile(entry / 'MANIFEST.json', target)
        shutil.rmtree(entry)
        return str(target)

    def collect(self, updater, spec, directory, tag, reward_cfg, action_seed, next_spec=None):
        prepared, wait, info = self.scene(spec)
        if next_spec is not None:
            self.prefetch(next_spec)
        record, rollout, small, _ = SRD.cell(updater, spec, self.device, directory, tag, stochastic=True,
                                         action_seed=action_seed, steps=self.steps, prepared=prepared,
                                         preparation_wait=wait, preparation_info=info,
                                         timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S, reward_cfg=reward_cfg,
                                         telemetry_keys=(), kernel_log=compact_kernel_log)
        # Step-0 observation rows precede any action, so they must be identical for L and P at the same k.
        obs0 = hashlib.sha256(np.ascontiguousarray(small['obs_sha256'][0]).tobytes()).hexdigest()
        return record, rollout, info, obs0

    def evaluate(self, updater, spec, directory, tag, reward_cfg):
        prepared, wait, info = self.scene(spec)
        record, _, small, _ = SRD.cell(updater, spec, self.device, directory, tag, stochastic=False,
                                       steps=self.steps, prepared=prepared, preparation_wait=wait,
                                       preparation_info=info, reward_cfg=reward_cfg,
                                       telemetry_keys=EVAL_TELEMETRY_KEYS, kernel_log=compact_kernel_log)
        return record, small

    def close(self):
        for request in self.pending.values():
            request.close()
        self.pending.clear()


def new_updater(plan, device):
    initial = plan['initial_checkpoint']
    if SI.sha_file(initial['path']) != initial['sha256']:
        raise RuntimeError('initial checkpoint bytes differ from plan')
    actor = ST.build_actor_model(seed=plan['seeds']['initial_actor_seed'])
    actor.load_state_dict(torch.load(initial['path'], map_location='cpu')['model'], strict=True)
    SI.determinism()
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(plan['seeds']['initial_critic_seed'])
        critic = SR.Critic()
    return SR.PPOUpdate(actor, device=device, seed=plan['seeds']['optimizer_seed'], critic=critic,
                        minibatch=plan['ppo']['minibatch'], actor_mask_overridden=plan['ppo']['actor_mask_overridden'])


# ----------------------------------------------------------------------------------------------- runner
class Runner:
    def __init__(self, plan, out, backend, *, device, make_updater, tb=None, update_kwargs=None,
                 source_sha=None, plan_sha256=None, after_event=None):
        self.plan, self.out, self.backend, self.device = check_plan(plan), Path(out), backend, device
        self.make_updater, self.tb = make_updater, tb
        self.update_kwargs = dict(update_kwargs or {})
        self.source_sha, self.plan_sha256 = source_sha, plan_sha256
        self.after_event = after_event
        self.events = events(plan)
        self.state_path = self.out / 'STATE.json'
        self.updaters = {}

    # -- state
    def fresh_state(self):
        return dict(format=STATE_FORMAT, plan_sha256=self.plan_sha256, source_sha=self.source_sha,
                    completed=[], arms={arm: dict(k=0, checkpoint=None, stopped=None, history=[], updates=[])
                                        for arm in ARMS}, initial=None, final=None)

    def save_state(self):
        write_atomic(self.state_path, self.state)

    def start(self, resume):
        if resume:
            self.state = json.loads(self.state_path.read_text())
            if self.state.get('format') != STATE_FORMAT:
                raise ValueError('not a reward-contrast state')
            if self.state['plan_sha256'] != self.plan_sha256 or self.state['source_sha'] != self.source_sha:
                raise RuntimeError('resume requires the same plan bytes and source SHA')
            done = set(self.state['completed'])
            for event in self.events:
                eid = event_id(event)
                if eid in done:
                    continue
                # Partial outputs of the interrupted event are kept, renamed aside; the event reruns from the
                # last saved state with the same scene, seeds and updater state.
                for path in sorted(self.out.glob('*/' + eid + '*'), reverse=True):
                    if '.aborted_' not in path.name:
                        path.rename(path.with_name(path.name + '.aborted_%d' % time.time_ns()))
                break
        else:
            self.state = self.fresh_state()
            for arm in ARMS:
                (self.out / arm).mkdir(exist_ok=False)
            (self.out / 'shared').mkdir(exist_ok=False)
            base = self.make_updater()
            ref = save_full(base, self.out / 'shared' / 'initial_state.pth', arm='shared', k=0)
            self.state['initial_checkpoint'] = ref
            for arm in ARMS:
                self.state['arms'][arm]['checkpoint'] = ref
            self.save_state()
        for arm in ARMS:
            self.updaters[arm] = self.make_updater()
            load_full(self.updaters[arm], self.state['arms'][arm]['checkpoint'])
        digests = {arm: tensor_digest(self.updaters[arm].actor.state_dict()) for arm in ARMS}
        if not resume and len(set(digests.values())) != 1:
            raise RuntimeError('arms must start from the identical actor')

    def run(self, resume=False, max_events=None):
        self.start(resume)
        done, ran = set(self.state['completed']), 0
        for index, event in enumerate(self.events):
            eid = event_id(event)
            if eid in done:
                continue
            if max_events is not None and ran >= max_events:
                return dict(verdict='PAUSED_DEV', next_event=eid)
            seed_globals(self.plan['seeds']['event_seed_base'] + index)
            started = time.monotonic()
            kind, k, who = event
            if kind == 'validation':
                self.validation(k, who)
            elif kind == 'update':
                self.update(k, who)
            else:
                self.final_test()
            self.state['completed'].append(eid)
            self.state.setdefault('event_wall_s', {})[eid] = time.monotonic() - started
            self.save_state()
            if kind == 'update':
                self.rotate(who, k)
            ran += 1
            if self.after_event is not None:
                self.after_event(eid)
        return dict(verdict=self.state['final']['verdict'], final=self.state['final'])

    def rotate(self, arm, k):
        """Keep the newest full state, every validation-point state and the shared initial state."""
        points = set(validation_points(self.plan))
        for update in self.state['arms'][arm]['updates']:
            ref = update.get('checkpoint')
            if (ref and update['k'] < k and update['k'] not in points and not update.get('rotated')
                    and ref['path'] != self.state['arms'][arm]['checkpoint']['path']):
                Path(ref['path']).unlink(missing_ok=True)
                update['rotated'] = True
        self.save_state()

    # -- events
    def scalars(self, arm, stage, step, values):
        if self.tb is not None:
            self.tb[arm].scalars(stage, step, values)

    def update(self, k, arm):
        arm_state = self.state['arms'][arm]
        if arm_state['stopped']:
            arm_state['updates'].append(dict(k=k, skipped='ARM_STOPPED'))
            return
        updater, spec = self.updaters[arm], train_spec(self.plan, k)
        directory, tag = self.out / arm, event_id(('update', k, arm))
        # The last active arm for this k prefetches scene k+1 and afterwards drops scene k from the cache.
        last_active = arm == [a for a in ARMS if not self.state['arms'][a]['stopped']][-1]
        next_spec = (train_spec(self.plan, k + 1) if last_active and k < self.plan['schedule']['updates_per_arm']
                     else None)
        started = time.monotonic()
        record, rollout, info, obs0 = self.backend.collect(updater, spec, directory, tag, reward_config(arm, self.plan),
                                                           self.plan['seeds']['collection_seed_base'] + k, next_spec)
        collected = time.monotonic()
        pairing = self.check_pairing(k, arm, record, obs0)
        stop = unsafe_batch(record['table'], spec['n'], self.plan['safety_stop']['training_batch_fraction'])
        if stop:
            update = dict(verdict='SAFETY_STOP_DEV_' + arm, optimizer_steps=0)
            arm_state['stopped'] = dict(k=k, crash=record['table']['crash'],
                                        target_collision=record['table']['target_collision'])
        else:
            # As in A8: collection plus PPO update share one per-batch budget; preparation has its own.
            remaining = self.update_kwargs.get('batch_timeout_s', 1e9) - record.get('compute_wall_s', 0.0)
            if remaining <= 0:
                raise TimeoutError('INCOMPLETE_DEV: collection consumed whole batch timeout')
            with SRD.batch_timeout(remaining):
                update = updater.update(rollout, consume_rollout=self.update_kwargs.get('consume_rollout', False),
                                        cpu_compaction_chunk_rows=self.update_kwargs.get('cpu_compaction_chunk_rows', 0))
            if update.get('requires_abort'):
                write_x(directory / (tag + '_UPDATE_ABORT.json'), dict(cell=record, update=update))
                raise RuntimeError('INCOMPLETE_DEV: update exception; rejected receipt preserved')
        del rollout
        updated = time.monotonic()
        if last_active and hasattr(self.backend, 'prune'):
            pruned = self.backend.prune(info)
        else:
            pruned = None
        ref = save_full(updater, directory / (tag + '_state.pth'), arm=arm, k=k)
        receipt = dict(event=tag, arm=arm, k=k, spec=spec, reward_version=self.plan['arms'][arm]['reward_version'],
                       cell=record, update=update, checkpoint=ref, scene_digest=record.get('scene_digest'),
                       collection_s=collected - started, update_s=updated - collected,
                       wall_s=time.monotonic() - started, pruned_scene_manifest=pruned, obs0_digest=obs0,
                       observation_digest=record.get('observation_digest'), pairing=pairing)
        receipt_ref = write_x(directory / (tag + '_UPDATE.json'), receipt)
        arm_state['k'], arm_state['checkpoint'] = k, ref
        arm_state['updates'].append(dict(k=k, checkpoint=ref, receipt=receipt_ref,
                                         scene_digest=record.get('scene_digest'), obs0_digest=obs0,
                                         observation_digest=record.get('observation_digest'),
                                         rollback=bool(update.get('rollback')), safety_stop=stop))
        table = record['table']
        self.scalars(arm, 'train', k, dict(success=table['success_rate'], crash=table['crash_rate'],
                                           target_collision=table['target_collision_rate'],
                                           entry=table['admissible_hold_entry'] / max(1, table['n']),
                                           success_given_entry=table['success_conditional_entry'],
                                           intervention_share=table['intervention_share'],
                                           safe_miss=table['safe_miss_rate']))
        self.scalars(arm, 'reward', k, record['reward_diagnostics']['means'])
        for epoch in update.get('ppo_epochs', []):
            self.scalars(arm, 'optimizer_epoch', (k - 1) * 4 + epoch['epoch'],
                         {name: epoch[name] for name in ('actor_loss', 'critic_loss', 'mean_kl')})
        masked = update.get('actor_mask_overridden', {})
        self.scalars(arm, 'optimizer', k, dict(final_mean_kl=update.get('final_mean_kl'),
                                               final_mean_kl_all_rows=update.get('final_mean_kl_all_rows'),
                                               rollback=float(bool(update.get('rollback'))),
                                               actor_rows=masked.get('actor_rows'), masked_rows=masked.get('masked_rows')))
        self.scalars(arm, 'timing', k, dict(update_wall_s=receipt['wall_s'], collection_s=receipt['collection_s'],
                                            ppo_update_s=receipt['update_s']))

    def check_pairing(self, k, arm, record, obs0):
        """Fail closed unless the other arm's completed update k used the same scene and step-0 observations
        (and, at k=1 where both policies are identical, the same whole-episode observation digest)."""
        other = [u for a in ARMS if a != arm for u in self.state['arms'][a]['updates']
                 if u['k'] == k and 'skipped' not in u]
        if not other:
            return dict(checked=False, reason='first arm for this k or other arm stopped')
        o = other[0]
        if o['scene_digest'] != record.get('scene_digest') or o['obs0_digest'] != obs0:
            raise RuntimeError('INVALID_PAIRING: L/P scene or step-0 observation digest differs at k=%d' % k)
        whole = None
        if k == 1:
            whole = o['observation_digest'] == record.get('observation_digest')
            if not whole:
                raise RuntimeError('INVALID_PAIRING: k=1 observation digests differ for identical initial policies')
        return dict(checked=True, scene=True, obs0=True, k1_whole_episode=whole)

    def evaluate_cells(self, updater, directory, prefix, reward_cfg, specs):
        records, smalls = [], []
        for i, spec in enumerate(specs):
            record, small = self.backend.evaluate(updater, spec, directory, '%s_%d' % (prefix, i), reward_cfg)
            records.append(record)
            smalls.append(dict(small=small, outcome=record['per_env']['native_outcome'], bars=spec['bars']))
        return records, smalls

    def weights(self, updater, path, **meta):
        SRD.disk_guard(Path(path).parent, 5_000_000)
        ST.save_checkpoint(updater.actor, str(path), dict(dev_reward_contrast=True, **meta))
        return dict(path=str(path), sha256=SI.sha_file(path), actor_digest=tensor_digest(updater.actor.state_dict()))

    def validation(self, k, who):
        arms = ARMS if who == 'shared' else (who,)
        if who != 'shared' and self.state['arms'][who]['stopped']:
            self.state['arms'][who]['history'].append(dict(k=k, skipped='ARM_STOPPED'))
            return
        updater = self.updaters[arms[0]]
        directory = self.out / ('shared' if who == 'shared' else who)
        tag = event_id(('validation', k, who))
        reward_cfg = reward_config('L' if who == 'shared' else who, self.plan)
        if hasattr(self.backend, 'join'):
            self.backend.join()
        records, smalls = self.evaluate_cells(updater, directory, tag, reward_cfg, self.plan['population']['validation'])
        summary = density_summary(records)
        weights = self.weights(updater, directory / (tag + '_weights.pth'), k=k, arm=who)
        entry = dict(k=k, summary=summary, weights=weights,
                     cells=[dict(tag=r['tag'], seed=r['seed'], bars=r['bars'], offset=r['offset'],
                                 telemetry=r['telemetry'], scene_digest=r['scene_digest']) for r in records])
        if k == 0:
            funnel = entry_funnel(smalls)
            entry['entry_funnel'] = write_x(directory / (tag + '_ENTRY_FUNNEL.json'), funnel)
            self.state['initial'] = entry
        write_x(directory / (tag + '_VALIDATION.json'), entry)
        for arm in arms:
            history = self.state['arms'][arm]['history']
            history.append(entry)
            self.state['arms'][arm]['best'] = best_entry([h for h in history if 'summary' in h], self.plan['decision'])
            for bars, d in summary.items():
                self.scalars(arm, 'validation', k, {
                    'success_bars' + bars: d['success_rate'], 'entry_bars' + bars: d['entry_rate'],
                    'success_given_entry_bars' + bars: d['success_given_entry'],
                    'crash_bars' + bars: d['crash_rate'], 'target_collision_bars' + bars: d['target_collision_rate'],
                    'contact_episode_bars' + bars: d['contact_episode_rate'],
                    'safe_miss_bars' + bars: d['safe_miss_rate'],
                    'intervention_share_bars' + bars: d['intervention_share']})
            self.scalars(arm, 'validation', k, {'macro_success': macro(summary, 'success_rate')})

    def final_test(self):
        if hasattr(self.backend, 'join'):
            self.backend.join()
        directory = self.out / 'final'
        directory.mkdir(exist_ok=True)
        policies, fallback = {'initial': self.state['initial']['weights']}, {}
        for arm in ARMS:
            policies[arm + '_final'] = self.weights(self.updaters[arm], directory / ('final_test_%s_final_weights.pth' % arm),
                                                    k=self.state['arms'][arm]['k'], arm=arm, role='final')
            best = self.state['arms'][arm].get('best')
            # P3-7: say explicitly when "best" is the initial policy (selected k=0 or nothing admissible).
            fallback[arm + '_best'] = ('NO_ADMISSIBLE_CHECKPOINT' if best is None else
                                       'INITIAL_SELECTED' if best.get('initial_fallback') else None)
            policies[arm + '_best'] = best['weights'] if best else policies['initial']
        reward_cfg = reward_config('L', self.plan)
        evaluated, final = {}, {}
        updater = self.make_updater()
        for name, weights in policies.items():
            digest = weights['actor_digest']
            if digest not in evaluated:
                if SI.sha_file(weights['path']) != weights['sha256']:
                    raise RuntimeError('policy weights hash mismatch: ' + name)
                updater.actor.load_state_dict(torch.load(weights['path'], map_location='cpu')['model'], strict=True)
                updater.actor.eval()
                if tensor_digest(updater.actor.state_dict()) != digest:
                    raise RuntimeError('loaded actor differs from recorded digest: ' + name)
                records, _ = self.evaluate_cells(updater, directory, 'final_test_' + name, reward_cfg,
                                                 self.plan['population']['test'])
                by_density = {}
                for record in records:
                    per = record['per_env']
                    by_density.setdefault(str(record['bars']), []).extend(
                        bool(o == OR.SUCCESS) for o, x in zip(per['outcome'], per['prior_route_excluded']) if not x)
                evaluated[digest] = dict(evaluated_as=name, summary=density_summary(records),
                                         success_by_density=by_density,
                                         cells=[dict(tag=r['tag'], telemetry=r['telemetry'],
                                                     scene_digest=r['scene_digest']) for r in records])
            final[name] = dict(weights=weights, **evaluated[digest])
        if any(len(set(len(v) for v in (final[p]['success_by_density'][d] for p in final))) != 1
               for d in final['initial']['success_by_density']):
            raise RuntimeError('paired test populations differ between policies')
        decision = decide(final, self.plan['decision'])
        result = dict(policies={k: {x: v[x] for x in ('weights', 'evaluated_as', 'summary', 'cells')}
                                for k, v in final.items()},
                      macro_success={k: macro(v['summary'], 'success_rate') for k, v in final.items()},
                      decision=decision, best_fallback=fallback,
                      best={arm: self.state['arms'][arm].get('best') for arm in ARMS}, stopped={arm: self.state['arms'][arm]['stopped'] for arm in ARMS},
                      verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW')
        result['final_test'] = write_x(directory / 'final_test_RESULT.json', dict(result, paired_success=
                                       {k: v['success_by_density'] for k, v in final.items()}))
        self.state['final'] = result
        for arm in ARMS:
            self.scalars(arm, 'final_test', 0, {'macro_success_final': result['macro_success'][arm + '_final'],
                                                 'macro_success_best': result['macro_success'][arm + '_best']})


# ----------------------------------------------------------------------------------------------- main
def configure_resources(resources):
    """Same execution-memory options as the A8 driver (tools/vnext_success_replay.main)."""
    SRD.ACTIVE_TAPE_WORKERS = int(resources.get('tape_workers', 0))
    SRD.ACTIVE_EMPTY_CACHE_ON_FLUSH = resources.get('cuda_empty_cache_on_flush', False)
    SRD.ACTIVE_RELEASE_CELL_MEMORY = resources.get('release_cell_memory', False)
    SRD.ACTIVE_CPU_MEMORY_PHASE_TRACE = resources.get('cpu_memory_phase_trace', False)
    _, SRD.ACTIVE_CACHE_PRESSURE_MIB = SRD.cuda_memory_settings(resources)
    SRD.ACTIVE_SEARCH_HEADING_CHUNK_SIZE = resources.get('search_heading_chunk_size', 0)
    SRD.ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE = resources.get('critic_occupancy_chunk_size', 0)
    SRD.ACTIVE_LOS_ELEMENT_BUDGET = resources.get('los_element_budget')
    SRD.ACTIVE_PREPARATION_TIMEOUT_S = float(resources.get('preparation_timeout_s', 1800))
    SRD.ACTIVE_COMPUTE_TIMEOUT_S = float(resources.get('compute_timeout_s', 1800))
    for name in ('cuda_empty_cache_on_flush', 'release_cell_memory', 'cpu_memory_phase_trace', 'consume_rollout'):
        if type(resources.get(name, False)) is not bool:
            raise ValueError(name + ' must be boolean')
    if any(c in (4, 5) for c in resources['preparation_cpu_cores']):
        raise ValueError('cores 4/5 are prohibited')


def apply_amendment(plan, amendment, plan_sha256):
    """Pre-data amendment: replaces only the decision/selection rule fields it names; plan bytes stay unchanged."""
    if amendment.get('amends', {}).get('sha256') != plan_sha256:
        raise ValueError('amendment does not bind this plan')
    merged = copy.deepcopy(plan)
    merged['decision'].update(amendment['decision'])
    merged['amendment'] = dict(id=amendment['id'], fields=sorted(amendment['decision']))
    return merged


def plan_for_mode(plan, smoke):
    if not smoke:
        return plan
    merged = copy.deepcopy(plan)
    for key, value in plan['smoke']['overrides'].items():
        section, name = key.split('.')
        merged[section][name] = value
    return merged


def main(argv=None):
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--out', required=True)
    parser.add_argument('--tb-root', required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--plan', default=str(PLAN))
    parser.add_argument('--amendment', default=str(AMENDMENT))
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--max-events', type=int)
    args = parser.parse_args(argv)
    state = SI.source_state()
    if not state['clean'] or state['sha'] != args.expected_sha:
        raise RuntimeError('expected committed clean source')
    SI.guard_schema()
    SI.imports_inside_repo()
    SI.determinism()
    torch.set_num_threads(1)
    plan_path = Path(args.plan).resolve()
    if ROOT not in plan_path.parents:
        raise ValueError('plan must be a committed file inside this source worktree')
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(plan_path.relative_to(ROOT))],
                   cwd=ROOT, check=True, capture_output=True, timeout=30)
    amendment_path = Path(args.amendment).resolve()
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(amendment_path.relative_to(ROOT))],
                   cwd=ROOT, check=True, capture_output=True, timeout=30)
    base_sha = SI.sha_file(plan_path)
    amendment_sha = SI.sha_file(amendment_path)
    # State binds plan and amendment bytes together; resume needs both unchanged.
    plan_sha = hashlib.sha256((base_sha + ':' + amendment_sha).encode()).hexdigest()
    plan = apply_amendment(json.loads(plan_path.read_text()), json.loads(amendment_path.read_text()), base_sha)
    plan = check_plan(plan_for_mode(plan, args.smoke))
    resources = plan['resources']
    configure_resources(resources)
    out = SRD.outside_git_worktrees(args.out)
    tb_root = SRD.outside_git_worktrees(args.tb_root)
    if args.resume:
        if not (out / 'STATE.json').exists():
            raise RuntimeError('resume requires an existing STATE.json')
    else:
        out.mkdir(parents=True, exist_ok=False)
    SRD.disk_guard(out, 100_000_000)
    launches = sorted(out.glob('LAUNCH_[0-9][0-9].json'))
    launch_no = len(launches)
    write_x(out / ('LAUNCH_%02d.json' % launch_no), dict(plan=str(plan_path), plan_sha256=plan_sha, smoke=args.smoke,
            plan_file_sha256=base_sha, amendment=str(amendment_path), amendment_sha256=amendment_sha,
            decision_rule=plan['decision'],
            args=vars(args), source=state, runtime=runtime_fingerprint(), pid=os.getpid(), started=time.time()))
    manifest = SRD.source_manifest()
    before = SRD.kernel_snapshot(out / ('launch_%02d.before.kernel.log' % launch_no))
    SRD.ACTIVE_PREFETCH_STORE = PREP.PreparedSceneStore(
        ROOT, out, timeout_s=SRD.ACTIVE_PREPARATION_TIMEOUT_S, tape_workers=SRD.ACTIVE_TAPE_WORKERS,
        tape_chunk_size=resources.get('tape_chunk_size'), cpu_cores=tuple(resources['preparation_cpu_cores']),
        progress=resources.get('prepare_progress', False), vm_limit_gib=resources.get('preparation_vm_gib', 8),
        geometry_cache_entries=resources.get('geometry_cache_entries', 0),
        native_segment_certificate=resources.get('native_segment_certificate', False))
    SRD.ACTIVE_PREPARATION = SRD.ACTIVE_PREFETCH_STORE
    tb = {arm: SI.TB(tb_root, arm) for arm in ARMS}
    host_tb = SI.TB(tb_root, 'host')
    watchdog = SRD.StrictWatchdog(out, host_tb, 'contrast', period=5.0, gpu_max_mb=resources['GPU_watchdog_MiB'],
                                  max_rss_gib=resources['RSS_GiB'], min_disk_gb=resources['min_free_disk_GB'],
                                  min_avail_gib=resources['min_available_RAM_GiB'])
    steps = plan['schedule']['steps']
    backend = NativeBackend(plan, out, args.device, steps)
    def terminated(signum, frame):
        # P3-9: `timeout` sends SIGTERM; raise so the handler below writes LAUNCH_xx_ABORT.json and the status.
        raise SystemExit('INCOMPLETE_DEV: SIGTERM received (outer timeout or operator); STATE.json is authoritative')
    signal.signal(signal.SIGTERM, terminated)
    try:
        watchdog.startup_check()
        watchdog.start()
        SRD.ACTIVE_WATCHDOG = watchdog
        if not args.resume:
            write_x(out / 'CUDA_ALLOCATOR.json', SRD.configure_cuda_allocator(resources, args.device))
        else:
            SRD.configure_cuda_allocator(resources, args.device)
        SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch_no)

        def after_event(eid):
            watchdog.assert_healthy()
            SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch_no, last_event=eid)

        runner = Runner(plan, out, backend, device=args.device, make_updater=lambda: new_updater(plan, args.device),
                        tb=tb, update_kwargs=dict(batch_timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S,
                                                  consume_rollout=resources.get('consume_rollout', False),
                                                  cpu_compaction_chunk_rows=resources.get('cpu_compaction_chunk_rows', 0)),
                        source_sha=state['sha'], plan_sha256=plan_sha, after_event=after_event)
        result = runner.run(resume=args.resume, max_events=args.max_events)
        watchdog.assert_healthy()
        after = SRD.kernel_snapshot(out / ('launch_%02d.after.kernel.log' % launch_no))
        end_manifest = SRD.source_manifest()
        if before != after:
            raise RuntimeError('INVALID_HOST: kernel count changed')
        if not SI.source_state()['clean'] or SI.source_state()['sha'] != args.expected_sha or end_manifest != manifest:
            raise RuntimeError('INVALID_SOURCE: source changed')
        result.update(source=state, kernel_before=before, kernel_after=after, watchdog_peak=watchdog.peak,
                      finished=time.time(), launch=launch_no)
        write_x(out / ('LAUNCH_%02d_DONE.json' % launch_no), result)
        SRD.status(out, verdict=result['verdict'], pid=os.getpid(), launch=launch_no)
        return 0
    except BaseException as exc:
        error = dict(error=repr(exc), launch=launch_no, watchdog_peak=watchdog.peak)
        try:
            error['kernel_after'] = SRD.kernel_snapshot(out / ('launch_%02d.error.kernel.log' % launch_no))
            error['host_fault'] = error['kernel_after'] != before
            error['source_manifest_equal'] = SRD.source_manifest() == manifest
        except Exception as audit:  # noqa: BLE001
            error['audit_error'] = repr(audit)
        label = str(exc).split(':', 1)[0]
        error['verdict'] = ('INVALID_HOST' if error.get('host_fault') else
                            'INVALID_SOURCE' if error.get('source_manifest_equal') is False else
                            label if label in ('INVALID_HOST', 'INVALID_EXCLUSIONS', 'INVALID_SOURCE') else
                            'INCOMPLETE_DEV')
        write_x(out / ('LAUNCH_%02d_ABORT.json' % launch_no), error)
        SRD.status(out, verdict=error['verdict'], error=repr(exc), pid=os.getpid(), launch=launch_no)
        raise
    finally:
        backend.close()
        watchdog.stop()
        if watchdog.ident is not None:
            watchdog.join(timeout=30)
        if watchdog.sentinel is not None:
            watchdog.sentinel.join(timeout=5)
        SRD.ACTIVE_WATCHDOG = None
        SRD.ACTIVE_PREPARATION = None
        SRD.ACTIVE_PREFETCH_STORE = None
        for writer in list(tb.values()) + [host_tb]:
            writer.close()


if __name__ == '__main__':
    raise SystemExit(main())
