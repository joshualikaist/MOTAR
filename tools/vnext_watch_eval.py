#!/usr/bin/env python3
"""DEV evaluation of the watch_v1 success rule and the STOP-HOLD latch switch (no training).

Plan: docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_EVAL_2026-12-07.md / .json (fixed before data).

Conditions (plan 'conditions'), every one on the same prepared scenes (paired by seed, bars, env offset and the prepared
target tape; scene digests are compared across conditions):
  student (run_T1/dagger_best.pth, deterministic actions) through tools/vnext_success_replay.cell, the A8 /
  reward-contrast evaluation path, with OutcomeConfig / PlannerConfig / RewardConfig set per condition;
  teacher T as tools/vnext_student_imitation eval arm T: imitation/dagger_batched.BatchedImitationRequester with
  beta 1 and TeacherConfig() (the teacher's own private latch; D's latch is not used for executed-teacher rows).
R0 replays one recorded reward-contrast validation cell (seed 122001, 170 bars, offset 0, follow rule, latch ON,
legacy reward) and must equal its per-episode outcomes, returns and observation digest before any other cell runs.

GT isolation (AGENTS.md observation contract): this driver never calls the student. The student is called only inside
vnext_success_replay.PPORequester on OB.pack_actor(out.actor); the judgement (OutcomeTracker, watch_v1 geometry) and
the reward read GT inside the bench only. The teacher's GT view stays inside the requester.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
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
from tools import vnext_scene_preparation as PREP
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD
from tools.runtime_fingerprint import runtime_fingerprint
from motar_vnext import bench_batched as BBB
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext.imitation import dagger_batched as DB
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_EVAL_2026-12-07.json'
POLICIES = ('student', 'teacher')
WATCH_KEYS = ('watch_steps', 'watch_lost_frame', 'watch_lost_frame_corner', 'watch_lost_occlusion',
              'watch_lost_occlusion_corner', 'watch_lost_distance', 'watch_lost_distance_near', 'watch_lost_unsafe',
              'watch_band_safe_steps', 'watch_first_sight_step', 'watch_first_watch_step')


# ----------------------------------------------------------------------------------------------- configuration
def condition_configs(cond):
    """(outcome_cfg, planner_cfg, reward_cfg) of a plan condition; every other bench field is SI.bench_cfg's."""
    if cond['policy'] not in POLICIES:
        raise ValueError('unknown policy %r' % cond['policy'])
    oc = OR.OutcomeConfig(success_rule=cond['success_rule'])
    pc = dataclasses.replace(PA.PlannerConfig(), stop_hold_latch=bool(cond['latch']))
    rc = OR.RewardConfig(reward_version=cond['reward_version'])
    if cond['success_rule'] == 'follow' and (oc != OR.OutcomeConfig() or rc != OR.RewardConfig()
                                             or pc != PA.PlannerConfig()):
        raise ValueError('a follow-rule condition must be the native default configuration')
    return oc, pc, rc


def check_plan(plan):
    ids = [c['id'] for c in plan['conditions']]
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate condition ids')
    for c in plan['conditions']:
        oc, _, rc = condition_configs(c)
        if c['success_rule'] == 'watch_v1':           # the plan binds the judgement parameters it was written with
            got = {k: v for k, v in dataclasses.asdict(oc).items() if k == 'success_rule' or k.startswith('watch_')}
            if got != plan['outcome_watch_v1']:
                raise ValueError('watch_v1 parameters differ from the plan: %s' % got)
        if c['reward_version'] == 'simple_v1':
            if {k: getattr(rc, k) for k in OR.SIMPLE_FIELDS} != plan['reward_simple_v1']:
                raise ValueError('simple_v1 coefficients differ from the plan')
    repro = plan['reproduction']
    for spec in plan['cells'] + ([] if repro is None else [repro['spec']]):
        if set(spec) != {'seed', 'bars', 'n', 'offset'}:
            raise ValueError('cell spec fields')
    if repro is None and not plan.get('smoke_mode'):
        raise ValueError('the R0 reproduction may be skipped in the smoke only')
    if repro is not None and repro['condition'] not in ids:
        raise ValueError('reproduction condition unknown')
    for a, b in plan['paired_comparisons']:
        if a not in ids or b not in ids:
            raise ValueError('paired comparison of an unknown condition')
    if sorted(plan['student_triple']) != sorted(c['id'] for c in plan['conditions'] if c['policy'] == 'student'):
        raise ValueError('student_triple must list the student conditions')
    return plan


def plan_for_mode(plan, smoke):
    if not smoke:
        return plan
    merged = json.loads(json.dumps(plan))
    merged.update(plan['smoke']['overrides'])
    merged['smoke_mode'] = True
    return merged


def cell_tag(spec):
    return 's%d_b%d_o%d' % (spec['seed'], spec['bars'], spec['offset'])


def new_updater(plan, device):
    """The DAgger-best actor (bytes bound by the plan) with a seeded critic; only predict_value is used here."""
    ck = plan['checkpoint']
    if SI.sha_file(ck['path']) != ck['sha256']:
        raise RuntimeError('checkpoint bytes differ from the plan')
    actor = ST.build_actor_model(seed=plan['seeds']['actor_init_seed'])
    actor.load_state_dict(torch.load(ck['path'], map_location='cpu')['model'], strict=True)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(plan['seeds']['critic_seed'])
        critic = SR.Critic()
    return SR.PPOUpdate(actor, device=device, seed=plan['seeds']['optimizer_seed'], critic=critic, minibatch=2624)


def gpu_compute_apps():
    q = subprocess.run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader'],
                       capture_output=True, text=True, timeout=60, check=True)
    return [line.strip() for line in q.stdout.splitlines() if line.strip()]


def check_gpu_free(allowed):
    apps = gpu_compute_apps()
    other = [a for a in apps if a.split(',')[1].strip() not in allowed]
    if other:
        raise RuntimeError('INCOMPLETE_DEV: another GPU compute process is running: %s' % other)
    return apps


# ----------------------------------------------------------------------------------------------- cells
def teacher_cell(spec, device, out, tag, cond, prepared, preparation_info, steps):
    """Teacher T on a prepared scene (eval arm T of tools/vnext_student_imitation: beta 1, TeacherConfig())."""
    if SRD.ACTIVE_WATCHDOG is not None:
        SRD.ACTIVE_WATCHDOG.assert_healthy()
    if SRD.ACTIVE_RELEASE_CELL_MEMORY:
        SRD.release_execution_memory(device, collect_cycles=True)
    oc, pc, rc = condition_configs(cond)
    n, offset = int(spec['n']), int(spec['offset'])
    cfg = dataclasses.replace(SI.bench_cfg(int(spec['seed']), int(spec['bars']), n), outcome_cfg=oc, planner_cfg=pc,
                              reward_cfg=rc)
    SRD.validate_prepared(prepared, cfg, offset, steps)
    directory = out / tag
    directory.mkdir(exist_ok=False)
    before = RC.compact_kernel_log(directory / 'before.kernel.log')
    prior_excluded = (prepared['tape'][2] <= steps).detach().cpu().numpy().astype(bool)
    SRD.write_x(directory / 'PREPARED.json', dict(config=dataclasses.asdict(cfg), spec=spec,
                                                  scene_digest=BBB.scene_digest(prepared),
                                                  prior_excluded=prior_excluded.tolist(), teacher='T'))
    if int(prior_excluded.sum()) > .02 * n:
        raise RuntimeError('INVALID_EXCLUSIONS: fullhorizon route mask exceeds2%')
    dev = torch.device(device)
    gids = torch.arange(offset, offset + n, device=dev)
    req = DB.BatchedImitationRequester(None, device=dev, env_gids=gids, student=None, beta=1.0, seed=int(spec['seed']),
                                       teacher_cfg=SI.teacher_cfg('T'))
    started = time.monotonic()
    with SRD.batch_timeout(SRD.ACTIVE_COMPUTE_TIMEOUT_S):
        native = BBB.run_batch_batched(cfg, device=dev, rng='counter', env_offset=offset, max_steps=steps,
                                       requester_hook=req, sync_every=50, route_fail='exclude', prepared=prepared,
                                       search_heading_chunk_size=SRD.ACTIVE_SEARCH_HEADING_CHUNK_SIZE,
                                       los_element_budget=SRD.ACTIVE_LOS_ELEMENT_BUDGET)
        req.flush()
    if req.teacher is not None and bool(req.teacher.overflow.any()):
        raise RuntimeError('INCOMPLETE_DEV: teacher GT occupancy overflow (kmax)')
    if bool((native['outcome'] == OR.NONE).any()):
        raise RuntimeError('INCOMPLETE_DEV: native outcomes missing')
    res = dict(native)
    res['outcome'] = native['outcome'].clone()
    res['outcome'][torch.as_tensor(prior_excluded)] = BBB.ROUTE_FAIL
    table = SI.outcome_table(res)
    per = SI.per_env(res, list(range(offset, offset + n)))
    per.update(native_outcome=native['outcome'].tolist(), prior_route_excluded=prior_excluded.tolist(),
               contact_steps=native['contact_steps'].tolist())
    per.update({k: v.tolist() for k, v in native.items() if k.startswith('watch_') and isinstance(v, torch.Tensor)})
    after = RC.compact_kernel_log(directory / 'after.kernel.log')
    if after != before:
        raise RuntimeError('INVALID_HOST: kernel count changed')
    record = dict(tag=tag, seed=spec['seed'], bars=spec['bars'], n=n, offset=offset, steps=steps, table=table,
                  per_env=per, config=dataclasses.asdict(cfg), teacher_summary=req.summary(),
                  native_reward_terms={k: v.tolist() for k, v in native['terms'].items()},
                  native_episode_return=native['return'].tolist(), scene_digest=native['scene_digest'],
                  kernel_before=before, kernel_after=after, runtime=runtime_fingerprint(),
                  preparation=preparation_info, compute_wall_s=time.monotonic() - started,
                  native_wall_s=native['wall_s'])
    SRD.write_x(directory / 'RESULT.json', record)
    return record


def run_cell(plan, cond, spec, device, out, updater, prepared, info, steps):
    """One condition on one prepared scene; returns the RESULT record (RESULT.json is the durable copy)."""
    cdir = out / cond['id']
    cdir.mkdir(exist_ok=True)
    tag = cell_tag(spec)
    done = cdir / tag / 'RESULT.json'
    if done.exists():                                      # resume: completed cells are kept, never rerun
        return json.loads(done.read_text())
    if (cdir / tag).exists():                              # an interrupted cell: renamed aside, never deleted
        k = 0
        while (cdir / ('%s.partial_%d' % (tag, k))).exists():
            k += 1
        (cdir / tag).rename(cdir / ('%s.partial_%d' % (tag, k)))
    oc, pc, rc = condition_configs(cond)
    if cond['policy'] == 'teacher':
        return teacher_cell(spec, device, cdir, tag, cond, prepared, info, steps)
    record, _, _, _ = SRD.cell(updater, spec, device, cdir, tag, stochastic=False, steps=steps, prepared=prepared,
                               preparation_info=info, reward_cfg=rc, outcome_cfg=oc, planner_cfg=pc,
                               telemetry_keys=(), kernel_log=RC.compact_kernel_log)
    return record


def check_reproduction(record, plan):
    """R0: the follow / latch-ON / legacy path of this source must equal the recorded cell."""
    ref_info = plan['reproduction']['reference']
    path = Path(ref_info['path'])
    if SI.sha_file(path) != ref_info['sha256']:
        raise RuntimeError('reproduction reference bytes differ from the plan')
    ref = json.loads(path.read_text())
    checks = {
        'native_outcome': record['per_env']['native_outcome'] == ref['per_env']['native_outcome'],
        't_end': record['per_env']['t_end'] == ref['per_env']['t_end'],
        'native_episode_return': record['native_episode_return'] == ref['native_episode_return'],
        'observation_digest': record['observation_digest'] == ref['observation_digest'],
        'scene_digest': record['scene_digest'] == ref['scene_digest'],
        'table_success': record['table']['success'] == ref['table']['success'],
    }
    return dict(verdict='REPRODUCED' if all(checks.values()) else 'NOT_REPRODUCED', checks=checks,
                reference=ref_info, success=record['table']['success'], crash=record['table']['crash'],
                target_collision=record['table']['target_collision'])


# ----------------------------------------------------------------------------------------------- analysis
def wilson(k, n):
    return SI.wilson(k, n) if n else [None, None]


def _arr(records, key, source='per_env', dtype=None):
    """Concatenated per-episode values; dtype float maps JSON null (a cleaned NaN / inf) to NaN."""
    parts = [r[source][key] if source else r[key] for r in records]
    if dtype is float:
        return np.concatenate([np.array([np.nan if x is None else x for x in p], dtype=float) for p in parts])
    return np.concatenate([np.asarray(p) for p in parts])


def condition_table(records):
    """Pooled per-episode table of one condition at one density (records = its cells)."""
    oc = _arr(records, 'outcome')
    valid = oc != BBB.ROUTE_FAIL
    n = int(valid.sum())
    t = dict(n=n, route_fail_excluded=int((~valid).sum()))
    for i, name in enumerate(OR.OUTCOME_NAMES):
        k = int((oc[valid] == i).sum())
        t[name] = k
        t[name + '_rate'] = k / n if n else None
        t[name + '_wilson95'] = wilson(k, n)
    contact = _arr(records, 'contact_steps')[valid] > 0
    t['contact_episodes'] = int(contact.sum())
    t['contact_episode_rate'] = float(contact.mean()) if n else None
    interv, share = _arr(records, 'interv_steps')[valid], _arr(records, 'share_steps')[valid]
    alive, scan = _arr(records, 'alive_steps')[valid], _arr(records, 'scan_steps')[valid]
    latched = _arr(records, 'latched_steps')[valid]
    t['intervention_share'] = float(interv.sum() / max(1, share.sum()))           # F reason or D RECOVER/HOLD, no SCAN
    t['latch_step_share'] = float(latched.sum() / max(1, alive.sum()))
    t['scan_step_share'] = float(scan.sum() / max(1, alive.sum()))
    t['latched_episode_rate'] = float((latched > 0).mean()) if n else None
    tend = _arr(records, 't_end', dtype=float)[valid]
    succ = oc[valid] == OR.SUCCESS
    t['median_time_to_success_s'] = float(np.median(tend[succ])) if succ.any() else None
    mt = _arr(records, 'min_tdist', dtype=float)[valid]
    t['min_dist_le_1_0_rate'] = float((mt <= 1.0).mean()) if n else None
    t['min_dist_le_0_6_rate'] = float((mt <= 0.6).mean()) if n else None
    t['ever_final_rate'] = float(np.isfinite(_arr(records, 't_first_final', dtype=float)[valid]).mean()) if n else None
    ret = _arr(records, 'native_episode_return', source=None, dtype=float)[valid]
    t['return_mean'] = float(ret.mean()) if n else None
    terms = {}
    for k in records[0]['native_reward_terms']:
        terms[k] = float(_arr(records, k, source='native_reward_terms', dtype=float)[valid].mean())
    t['reward_terms_mean'] = terms
    if 'watch_steps' in records[0]['per_env']:
        w = {k: _arr(records, k)[valid] for k in WATCH_KEYS}
        ws = w['watch_steps']
        t['watch'] = dict(
            steps_needed=10,
            episodes_any_watch=int((ws > 0).sum()),
            episodes_any_watch_rate=float((ws > 0).mean()) if n else None,
            watch_steps_quantiles={str(q): float(np.quantile(ws, q)) for q in (0.25, 0.5, 0.75, 0.9)
                                   } if n else None,
            watch_steps_hist={'0': int((ws == 0).sum()), '1-3': int(((ws >= 1) & (ws <= 3)).sum()),
                              '4-6': int(((ws >= 4) & (ws <= 6)).sum()), '7-9': int(((ws >= 7) & (ws <= 9)).sum()),
                              '10': int((ws >= 10).sum())},
            steps_total={k: int(v.sum()) for k, v in w.items() if k not in ('watch_first_sight_step',
                                                                             'watch_first_watch_step')},
            episodes_with_lost={k: int((w[k] > 0).sum()) for k in ('watch_lost_frame', 'watch_lost_frame_corner',
                                                                   'watch_lost_occlusion',
                                                                   'watch_lost_occlusion_corner',
                                                                   'watch_lost_distance_near', 'watch_lost_unsafe')},
            ever_sighted_rate=float((w['watch_first_sight_step'] >= 0).mean()) if n else None)
    return t


def paired(a, b):
    """Success pairs over the same valid episodes: (both, a only, b only, neither) and the exact McNemar p."""
    both = int((a & b).sum())
    ao, bo = int((a & ~b).sum()), int((~a & b).sum())
    return dict(both=both, a_only=ao, b_only=bo, neither=int((~a & ~b).sum()),
                mcnemar_p=SI.mcnemar_exact(ao, bo), difference_pp=100.0 * (bo - ao) / max(1, len(a)))


def analyse(out, plan):
    conds = [c['id'] for c in plan['conditions']]
    by = {}
    for cid in conds:
        for spec in plan['cells']:
            path = out / cid / cell_tag(spec) / 'RESULT.json'
            if not path.exists():
                raise RuntimeError('missing cell ' + str(path))
            by.setdefault(cid, {}).setdefault(spec['bars'], []).append(json.loads(path.read_text()))
    densities = sorted({s['bars'] for s in plan['cells']})
    # pairing: identical scene digests and exclusions across conditions, cell by cell
    for d in densities:
        for i, rec in enumerate(by[conds[0]][d]):
            for cid in conds[1:]:
                other = by[cid][d][i]
                if other['scene_digest'] != rec['scene_digest'] or \
                        other['per_env']['prior_route_excluded'] != rec['per_env']['prior_route_excluded']:
                    raise RuntimeError('pairing broken: %s %d cell %d' % (cid, d, i))
    tables = {cid: {str(d): condition_table(by[cid][d]) for d in densities} for cid in conds}
    for cid in conds:
        tables[cid]['pooled'] = condition_table([r for d in densities for r in by[cid][d]])
    succ = {cid: {d: _arr(by[cid][d], 'outcome') == OR.SUCCESS for d in densities} for cid in conds}
    valid = {d: _arr(by[conds[0]][d], 'outcome') != BBB.ROUTE_FAIL for d in densities}
    pairs = {}
    for a, b in plan['paired_comparisons']:
        pairs['%s_vs_%s' % (a, b)] = {str(d): paired(succ[a][d][valid[d]], succ[b][d][valid[d]]) for d in densities}
        pairs['%s_vs_%s' % (a, b)]['pooled'] = paired(np.concatenate([succ[a][d][valid[d]] for d in densities]),
                                                       np.concatenate([succ[b][d][valid[d]] for d in densities]))
    triple = {}
    s_ids = plan['student_triple']
    for d in densities + ['pooled']:
        ds = densities if d == 'pooled' else [d]
        x = [np.concatenate([succ[c][dd][valid[dd]] for dd in ds]) for c in s_ids]
        pattern = {}
        for bits in range(8):
            m = np.ones_like(x[0])
            for j in range(3):
                m = m & (x[j] if (bits >> (2 - j)) & 1 else ~x[j])
            pattern[''.join('S' if (bits >> (2 - j)) & 1 else '-' for j in range(3))] = int(m.sum())
        triple[str(d)] = pattern
    return dict(tables=tables, paired=pairs, student_triple=dict(order=s_ids, patterns=triple))


# ----------------------------------------------------------------------------------------------- main
def main(argv=None):
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--out', required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--plan', default=str(PLAN))
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--analyse-only', action='store_true')
    args = parser.parse_args(argv)
    state = SI.source_state()
    if not state['clean'] or state['sha'] != args.expected_sha:
        raise RuntimeError('expected committed clean source')
    plan_path = Path(args.plan).resolve()
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(plan_path.relative_to(ROOT))],
                   cwd=ROOT, check=True, capture_output=True, timeout=30)
    plan_sha = SI.sha_file(plan_path)
    plan = check_plan(plan_for_mode(json.loads(plan_path.read_text()), args.smoke))
    out = SRD.outside_git_worktrees(args.out)
    if args.analyse_only:
        summary = analyse(out, plan)
        SRD.write_x(out / ('ANALYSIS_%d.json' % time.time_ns()), dict(summary, plan_sha256=plan_sha, source=state))
        print(json.dumps(summary['tables'], indent=1, default=str)[:4000])
        return 0
    SI.guard_schema()
    SI.imports_inside_repo()
    SI.determinism()
    torch.set_num_threads(1)
    resources = plan['resources']
    RC.configure_resources(resources)
    if args.resume:
        if not (out / 'LAUNCH_00.json').exists():
            raise RuntimeError('resume requires an existing run directory')
    else:
        out.mkdir(parents=True, exist_ok=False)
    SRD.disk_guard(out, 100_000_000)
    apps = check_gpu_free(tuple(resources['allowed_gpu_processes']))
    launch_no = len(sorted(out.glob('LAUNCH_[0-9][0-9].json')))
    SRD.write_x(out / ('LAUNCH_%02d.json' % launch_no), dict(
        plan=str(plan_path), plan_sha256=plan_sha, smoke=args.smoke, args=vars(args), source=state,
        runtime=runtime_fingerprint(), pid=os.getpid(), started=time.time(), gpu_compute_apps=apps,
        checkpoint=plan['checkpoint']))
    manifest = SRD.source_manifest()
    before = SRD.kernel_snapshot(out / ('launch_%02d.before.kernel.log' % launch_no))
    store = PREP.PreparedSceneStore(
        ROOT, out, timeout_s=SRD.ACTIVE_PREPARATION_TIMEOUT_S, tape_workers=SRD.ACTIVE_TAPE_WORKERS,
        tape_chunk_size=resources.get('tape_chunk_size'), cpu_cores=tuple(resources['preparation_cpu_cores']),
        progress=resources.get('prepare_progress', False), vm_limit_gib=resources.get('preparation_vm_gib', 8),
        geometry_cache_entries=resources.get('geometry_cache_entries', 0),
        native_segment_certificate=resources.get('native_segment_certificate', False))
    host_tb = SI.TB(SRD.outside_git_worktrees(plan['outputs']['tb']), 'watch_eval_host')
    watchdog = SRD.StrictWatchdog(out, host_tb, 'watch_eval', period=5.0, gpu_max_mb=resources['GPU_watchdog_MiB'],
                                  max_rss_gib=resources['RSS_GiB'], min_disk_gb=resources['min_free_disk_GB'],
                                  min_avail_gib=resources['min_available_RAM_GiB'])
    steps = plan['steps']
    pending = None

    def terminated(signum, frame):
        raise SystemExit('INCOMPLETE_DEV: SIGTERM received (outer timeout or operator)')
    signal.signal(signal.SIGTERM, terminated)
    try:
        watchdog.startup_check()
        watchdog.start()
        SRD.ACTIVE_WATCHDOG = watchdog
        SRD.configure_cuda_allocator(resources, args.device)
        SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch_no)
        updater = new_updater(plan, args.device)
        conds = {c['id']: c for c in plan['conditions']}
        base_cfg = lambda s: dataclasses.replace(SI.bench_cfg(s['seed'], s['bars'], s['n']),  # noqa: E731
                                                 compute_critic=True)
        # R0: reproduction of a recorded cell (follow, latch ON, legacy) before anything else (skipped in the smoke)
        r0 = plan['reproduction']
        repro = dict(verdict='NOT_RUN_SMOKE')
        if r0 is not None:
            prepared, _, info = store.prepare(base_cfg(r0['spec']), r0['spec']['offset'], steps)
            rec = run_cell(plan, dict(conds[r0['condition']], id='R0'), r0['spec'], args.device, out, updater,
                           prepared, info, steps)
            repro = check_reproduction(rec, plan)
            if not (out / 'R0' / 'REPRODUCTION.json').exists():
                SRD.write_x(out / 'R0' / 'REPRODUCTION.json', repro)
            print(json.dumps(dict(R0=repro['verdict'], checks=repro['checks'])), flush=True)
            if repro['verdict'] != 'REPRODUCED':
                raise RuntimeError('STOPPED_R0_NOT_REPRODUCED: the native follow path differs from the recorded cell')
            del prepared
        cells = plan['cells']
        for i, spec in enumerate(cells):
            if pending is not None:
                prepared, _, info = pending.take()
                pending = None
            else:
                prepared, _, info = store.prepare(base_cfg(spec), spec['offset'], steps)
            if i + 1 < len(cells):                       # prefetch the next scene on the preparation cores
                nxt = cells[i + 1]
                pending = store.request(base_cfg(nxt), nxt['offset'], steps)
            for cond in plan['conditions']:
                rec = run_cell(plan, cond, spec, args.device, out, updater, prepared, info, steps)
                t = rec['table']
                print(json.dumps(dict(cell=cell_tag(spec), condition=cond['id'], success=t['success'],
                                      crash=t['crash'], target_collision=t['target_collision'], n=t['n'])),
                      flush=True)
                watchdog.assert_healthy()
                SRD.status(out, verdict='RUNNING_DEV', pid=os.getpid(), launch=launch_no,
                           last_cell=[cond['id'], cell_tag(spec)])
            del prepared
        summary = analyse(out, plan)
        watchdog.assert_healthy()
        after = SRD.kernel_snapshot(out / ('launch_%02d.after.kernel.log' % launch_no))
        end_manifest = SRD.source_manifest()
        if before != after:
            raise RuntimeError('INVALID_HOST: kernel count changed')
        if not SI.source_state()['clean'] or SI.source_state()['sha'] != args.expected_sha or end_manifest != manifest:
            raise RuntimeError('INVALID_SOURCE: source changed')
        result = dict(verdict='COMPLETE_DEV', reproduction=repro, plan_sha256=plan_sha, source=state,
                      kernel_before=before, kernel_after=after, watchdog_peak=watchdog.peak, finished=time.time(),
                      launch=launch_no, **summary)
        SRD.write_x(out / ('LAUNCH_%02d_DONE.json' % launch_no), result)
        SRD.status(out, verdict='COMPLETE_DEV', pid=os.getpid(), launch=launch_no)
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
                            label if label in ('INVALID_HOST', 'INVALID_EXCLUSIONS', 'INVALID_SOURCE',
                                               'STOPPED_R0_NOT_REPRODUCED') else 'INCOMPLETE_DEV')
        SRD.write_x(out / ('LAUNCH_%02d_ABORT.json' % launch_no), error)
        SRD.status(out, verdict=error['verdict'], error=repr(exc), pid=os.getpid(), launch=launch_no)
        raise
    finally:
        if pending is not None:
            pending.close()
        watchdog.stop()
        if watchdog.ident is not None:
            watchdog.join(timeout=30)
        if watchdog.sentinel is not None:
            watchdog.sentinel.join(timeout=5)
        SRD.ACTIVE_WATCHDOG = None
        host_tb.close()


if __name__ == '__main__':
    raise SystemExit(main())
