#!/usr/bin/env python3
"""User-approved separate DEV episodic PPO versus PPO+success replay.

Requires reviewed committed source and the committed PLAN_SUCCESS_REPLAY JSON.
Launch through the bounded unit launcher; never use this as Isaac C1 evidence.
All raw outputs are exclusive. Only CURRENT_STATUS.json is replaceable status.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import copy
import dataclasses
import gc
import hashlib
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
import threading
import time

import numpy as np
import torch

from tools import vnext_student_imitation as SI
from tools import vnext_scene_preparation as PREP
from tools.runtime_fingerprint import runtime_fingerprint
from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import obs_builder as OB
from motar_vnext.imitation import actions as AC
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import success_replay as SR
from motar_vnext.imitation.reward_diagnostics import reward_diagnostics

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_2026-12-06.json'


class StrictWatchdog(SI.Watchdog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_sample_monotonic = None
        self.sentinel = None

    def run_check(self):
        sample, why = super().run_check()
        for key in ('gpu_used_mb', 'avail_gib', 'rss_gib', 'disk_free_gb'):
            if not math.isfinite(sample[key]):
                why.append('resource telemetry unavailable/nonfinite: ' + key)
        self.last_sample_monotonic = time.monotonic()
        return sample, why

    def _abort(self, error, sample=None):
        # Avoid TensorBoard or another resource query on the failure path.
        try:
            path = self.run_dir / ('ABORT_watchdog_%d_%d.json' % (os.getpid(), time.time_ns()))
            with path.open('x') as stream:
                stream.write(SI.jdump(dict(verdict='INCOMPLETE_DEV', reason=str(error), sample=sample,
                                           peak=self.peak, tag=self.tag)) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os._exit(86)

    def startup_check(self):
        try:
            sample, why = self.run_check()
            if why:
                raise RuntimeError('; '.join(why))
        except BaseException as exc:
            # Main has not started work yet; preserve ordinary exception handling
            # so it can record the enclosing kernel/source after snapshots.
            write_x(self.run_dir / 'ABORT_watchdog_startup.json',
                    dict(verdict='INCOMPLETE_DEV', reason=repr(exc), peak=self.peak))
            raise RuntimeError('INCOMPLETE_DEV: synchronous watchdog startup failed') from exc

    def run(self):
        try:
            while not self._halt.wait(self.period):
                sample, why = self.run_check()
                if why:
                    self._abort('; '.join(why), sample)
        except BaseException as exc:
            self._abort('watchdog query/thread exception: ' + repr(exc))

    def start(self):
        if self.last_sample_monotonic is None:
            raise RuntimeError('watchdog startup_check required before start')
        super().start()
        self.sentinel = threading.Thread(target=self._monitor, name='success-replay-watchdog-sentinel', daemon=True)
        self.sentinel.start()

    def _monitor(self):
        try:
            while not self._halt.wait(1.0):
                self.assert_healthy(check_sentinel=False)
        except BaseException as exc:
            self._abort('watchdog liveness failure: ' + repr(exc))

    def assert_healthy(self, check_sentinel=True):
        if not self.is_alive():
            raise RuntimeError('resource watchdog thread is not alive')
        if self.last_sample_monotonic is None or time.monotonic() - self.last_sample_monotonic > 60:
            raise RuntimeError('resource watchdog heartbeat stale beyond60s')
        if check_sentinel and (self.sentinel is None or not self.sentinel.is_alive()):
            raise RuntimeError('resource watchdog sentinel is not alive')


ACTIVE_WATCHDOG = None
ACTIVE_TAPE_WORKERS = 0
ACTIVE_PREPARATION = None
ACTIVE_PREFETCH_STORE = None
ACTIVE_PREPARATION_TIMEOUT_S = 1800
ACTIVE_COMPUTE_TIMEOUT_S = 1800
ACTIVE_EMPTY_CACHE_ON_FLUSH = False
ACTIVE_RELEASE_CELL_MEMORY = False
ACTIVE_CACHE_PRESSURE_MIB = None
ACTIVE_SEARCH_HEADING_CHUNK_SIZE = 0
ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE = 0
ACTIVE_LOS_ELEMENT_BUDGET = None
ACTIVE_CPU_MEMORY_PHASE_TRACE = False


def cpu_memory_phase(directory, phase):
    """Opt-in host-memory telemetry; never retains tensors or queries CUDA."""
    if not ACTIVE_CPU_MEMORY_PHASE_TRACE:
        return
    fields = {}
    for line in Path('/proc/self/status').read_text().splitlines():
        name, _, value = line.partition(':')
        if name in ('VmRSS', 'VmHWM'):
            fields[name + '_bytes'] = int(value.split()[0]) * 1024
    with (Path(directory) / 'CPU_MEMORY_PHASES.jsonl').open('a') as stream:
        stream.write(SI.jdump(dict(phase=phase, time_utc=time.time(), **fields)) + '\n')


def cuda_memory_settings(resources):
    fraction = resources.get('cuda_allocator_fraction')
    pressure = resources.get('cuda_cache_pressure_mib')
    if fraction is not None and (type(fraction) not in (int, float) or not math.isfinite(fraction)
                                 or not 0 < fraction <= 1):
        raise ValueError('cuda_allocator_fraction must be finite in (0,1]')
    if pressure is not None and (type(pressure) not in (int, float) or not math.isfinite(pressure)
                                 or pressure <= 0):
        raise ValueError('cuda_cache_pressure_mib must be positive finite')
    return None if fraction is None else float(fraction), pressure


def configure_cuda_allocator(resources, device):
    """Set an opt-in allocator bound before any model/live CUDA tensor exists."""
    fraction, pressure = cuda_memory_settings(resources)
    if fraction is None:
        return dict(enabled=False)
    if torch.device(device).type != 'cuda' or not torch.cuda.is_available():
        raise ValueError('cuda_allocator_fraction requires an available CUDA device')
    device = torch.device(device)
    if device.index is None:
        device = torch.device('cuda', torch.cuda.current_device())
    allocated = torch.cuda.memory_allocated(device)
    if allocated != 0:
        raise RuntimeError('CUDA allocator fraction must be configured before model/tensor allocation')
    torch.cuda.empty_cache()
    capacity = int(torch.cuda.get_device_properties(device).total_memory)
    torch.cuda.set_per_process_memory_fraction(fraction, device=device)
    return dict(enabled=True, fraction=fraction, device=str(device), total_device_bytes=capacity,
                allocator_limit_bytes=int(capacity*fraction), cache_pressure_mib=pressure,
                allocated_before=allocated, allocated_after=torch.cuda.memory_allocated(device),
                reserved_after=torch.cuda.memory_reserved(device),
                scope='PyTorch caching allocator only; whole-GPU watchdog remains independent')


def release_execution_memory(device, *, collect_cycles=False):
    """Release unreachable objects/unused allocator blocks, never live tensors."""
    started = time.monotonic()
    if collect_cycles:
        gc.collect()
    if torch.device(device).type != 'cuda' or not torch.cuda.is_available():
        return dict(cuda=False, wall_s=time.monotonic() - started)
    before = dict(allocated=torch.cuda.memory_allocated(device), reserved=torch.cuda.memory_reserved(device))
    torch.cuda.empty_cache()
    after = dict(allocated=torch.cuda.memory_allocated(device), reserved=torch.cuda.memory_reserved(device))
    return dict(cuda=True, before=before, after=after, wall_s=time.monotonic() - started)


def validate_prepared(prepared, cfg, offset, steps):
    PREP.validate_prepared(prepared, cfg, offset, steps)


class RoundScenePrefetch:
    """One owned CPU coordinator, at most one next scene, exact A/B cache.

    Always joins before validation, including safety-stop and exception paths.
    GPU main stays0-3,6-11; defaults coordinator/tapes12-15, never4/5.
    Cancellation kills only this coordinator's process group with a hard bound;
    it never waits for ProcessPoolExecutor.shutdown() on a stuck native route.
    """
    def __init__(self, indexed_specs, enabled=False, steps=600, tape_workers=4, cpu_cores=(12, 13, 14, 15),
                 store=None):
        if not isinstance(enabled, bool):
            raise ValueError('train_scene_prefetch must be boolean')
        if not cpu_cores or any(core in (4, 5) for core in cpu_cores):
            raise ValueError('prefetch CPU affinity cannot use prohibited cores4/5')
        self.specs, self.enabled = list(indexed_specs), enabled
        self.steps, self.tape_workers, self.cpu_cores = steps, tape_workers, cpu_cores
        self.store = store
        if enabled and store is None:
            raise ValueError('owned prefetch requires an explicit prepared scene store')
        self.request, self.next_index = None, 0

    def __enter__(self):
        if self.enabled:
            self._submit()
        return self

    def _submit(self):
        if self.request is not None:
            raise RuntimeError('prefetch depth would exceed one')
        if self.next_index < len(self.specs):
            _, spec = self.specs[self.next_index]
            cfg = dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], spec['n']), compute_critic=True)
            self.request = self.store.request(cfg, spec['offset'], self.steps)

    def take(self, index, spec):
        if not self.enabled:
            return None, 0.0, None
        if self.next_index >= len(self.specs) or self.specs[self.next_index] != (index, spec):
            raise ValueError('prefetch cells requested out of planned order')
        prepared, wait, info = self.request.take()
        self.request = None
        self.next_index += 1
        self._submit()
        return prepared, wait, info

    def __exit__(self, exc_type, exc, traceback):
        if self.request is not None:
            self.request.close()
            self.request = None


def outside_git_worktrees(path):
    """Reject every registered worktree and any other enclosing Git checkout."""
    path = Path(path).resolve()
    listing = subprocess.check_output(['git', 'worktree', 'list', '--porcelain'], cwd=ROOT, text=True)
    for line in listing.splitlines():
        if line.startswith('worktree '):
            tree = Path(line[len('worktree '):]).resolve()
            if path == tree or tree in path.parents:
                raise ValueError('output path is inside Git worktree: ' + str(tree))
    existing = path
    while not existing.exists():
        existing = existing.parent
    if not existing.is_dir():
        existing = existing.parent
    probe = subprocess.run(['git', '-C', str(existing), 'rev-parse', '--show-toplevel'],
                           capture_output=True, text=True, timeout=30)
    if probe.returncode == 0:
        raise ValueError('output path is inside another Git checkout: ' + probe.stdout.strip())
    if probe.returncode != 128 or 'not a git repository' not in probe.stderr.lower():
        raise RuntimeError('unable to establish output path Git boundary: ' + probe.stderr.strip())
    return path


def write_x(path, data):
    with Path(path).open('x') as stream:
        stream.write(SI.jdump(SI.clean_nan(data)) + '\n')


def status(out, **data):
    temporary = out / 'CURRENT_STATUS.tmp'
    with temporary.open('w') as stream:
        stream.write(SI.jdump(SI.clean_nan(dict(time_utc=time.time(), **data))) + '\n')
    os.replace(temporary, out / 'CURRENT_STATUS.json')


def disk_guard(path, prospective_bytes=0):
    free = shutil.disk_usage(Path(path)).free
    if free - int(prospective_bytes) < 2_000_000_000:
        raise RuntimeError('INCOMPLETE_DEV: diskreserve2GB, free=%d prospective=%d' % (free, prospective_bytes))


def save_npz(path, arrays):
    disk_guard(Path(path).parent, sum(a.nbytes for a in arrays.values()) + 1_000_000)
    with Path(path).open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    return dict(path=str(path), sha256=SI.sha_file(path), bytes=Path(path).stat().st_size)


def kernel_snapshot(path):
    query = subprocess.run(['journalctl', '-k', '-b', '0', '--no-pager'], capture_output=True,
                           text=True, encoding='utf-8', errors='strict', check=True, timeout=60)
    if not query.stdout.strip() or query.stdout.strip() == '-- No entries --':
        raise RuntimeError('INVALID_HOST: kernel journal unavailable')
    with Path(path).open('x', encoding='utf-8') as stream:
        stream.write(query.stdout)
    return sum(bool(re.search('Machine check|segfault|general protection', line))
               for line in query.stdout.splitlines())


def source_manifest():
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).split(b'\0')
    result = {}
    for raw in names:
        if not raw:
            continue
        name = os.fsdecode(raw)
        path = ROOT / name
        if path.is_symlink():
            item = {'kind': 'symlink', 'text': os.readlink(path)}
            item['target_sha256'] = SI.sha_file(path) if path.is_file() else 'UNAVAILABLE'
        else:
            if not path.is_file():
                raise RuntimeError('tracked regular file unavailable: ' + name)
            item = {'kind': 'regular', 'sha256': SI.sha_file(path)}
        result[name] = item
    return result


@contextmanager
def batch_timeout(seconds=1800):
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('batch timeout must be positive and finite')
    def handler(signum, frame):
        raise TimeoutError('INCOMPLETE_DEV: bounded stage timeout')
    if signal.getitimer(signal.ITIMER_REAL)[0] > 0:
        raise RuntimeError('nested batch alarm')
    old_handler = signal.signal(signal.SIGALRM, handler)
    signal.setitimer(signal.ITIMER_REAL, float(seconds))
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)


def prepare_input(cfg, offset, steps):
    if ACTIVE_PREPARATION is not None:
        return ACTIVE_PREPARATION.prepare(cfg, offset, steps)
    started = time.monotonic()
    with batch_timeout(ACTIVE_PREPARATION_TIMEOUT_S):
        prepared = BBB.prepare_counter_scene(cfg, offset, steps, tape_workers=ACTIVE_TAPE_WORKERS)
        validate_prepared(prepared, cfg, offset, steps)
    elapsed = time.monotonic() - started
    return prepared, elapsed, dict(prepare_s=elapsed, prefetch=False, cache_hit=False)


def row_digests(tensor):
    array = tensor.contiguous().numpy()
    return np.stack([np.frombuffer(hashlib.sha256(row.tobytes()).digest(), dtype=np.uint8) for row in array])


class PPORequester:
    def __init__(self, updater, stochastic=True, retain=True, empty_cache_on_flush=False,
                 cache_pressure_mib=None):
        self.updater, self.stochastic, self.retain = updater, stochastic, retain
        self.pending, self.chunks, self.small = [], [], []
        self.obs_digest, self.critic_digest = hashlib.sha256(), hashlib.sha256()
        self.frames = 0
        self.current = None
        self.empty_cache_on_flush = empty_cache_on_flush
        self.cache_release_calls, self.cache_release_s = 0, 0.0
        self.request_host_wall_s, self.flush_host_wall_s, self.flush_count = 0.0, 0.0, 0
        self.cache_pressure_mib = cache_pressure_mib
        self.pressure_checks, self.pressure_cache_releases, self.pressure_cache_release_s = 0, 0, 0.0

    @torch.no_grad()
    def __call__(self, step, out, pipe, sim):
        started = time.monotonic()
        obs = OB.pack_actor(out.actor).detach().clone()
        if self.stochastic:
            selected = SR.sample_action(self.updater.actor, obs, validate=False)
        else:
            action = ST.deterministic_action(self.updater.actor, obs)
            mu = ST.latent_mu(self.updater.actor, obs)
            selected = dict(actions=action, mus=mu, sigmas=self.updater.actor._std_like(mu),
                            neglogpacs=torch.zeros(obs.shape[0], device=obs.device))
        self.current = dict(obs=obs, actions=selected['actions'], old_neglogp=selected['neglogpacs'],
                            old_mu=selected['mus'], old_sigma=selected['sigmas'])
        request = AC.actions_to_request(selected['actions'], out.yaw)
        self.request_host_wall_s += time.monotonic() - started
        return request

    @torch.no_grad()
    def transition(self, step, event):
        if self.current is None:
            raise RuntimeError('transition without policy action')
        row = self.current
        self.current = None
        row.update(states=event['critic'], rewards=event['reward'], outcome=event['outcome'],
                   alive=event['alive_pre'], old_values=self.updater.predict_value(event['critic']),
                   mode=event['mode'], hold=event['hold'], contact=event['contact'],
                   d_latch=event['d_latch'], d_scan=event['d_scan'], d_enforced=event['d_enforced'],
                   reason=event['reason'], detected=event['detected'],
                   command_requested=event['command_requested'], command_filtered=event['command_filtered'],
                   command_applied=event['command_applied'], f_input=event['f_input'], f_output=event['f_output'])
        # Reward/judgement telemetry is detached bench output, never actor input.
        row.update({k: v for k, v in event.items()
                    if k.startswith('reward_term_') or k.startswith('judge_')})
        self.pending.append(row)
        self.frames += 1
        if len(self.pending) >= 50:
            self.flush()
        if self.cache_pressure_mib is not None and torch.device(self.updater.device).type == 'cuda':
            self.pressure_checks += 1
            if torch.cuda.memory_reserved(self.updater.device) > self.cache_pressure_mib*2**20:
                released = release_execution_memory(self.updater.device)
                self.pressure_cache_releases += int(released['cuda'])
                self.pressure_cache_release_s += released['wall_s']

    def flush(self):
        if not self.pending:
            return
        started = time.monotonic()
        data = {k: torch.stack([row[k] for row in self.pending]).detach().cpu() for k in self.pending[0]}
        self.pending.clear()
        for name, tensor in data.items():
            if tensor.is_floating_point() and not bool(torch.isfinite(tensor).all()):
                raise FloatingPointError('nonfinite rollout ' + name)
        t, n = data['alive'].shape
        obs_sha = row_digests(data['obs'].reshape(t * n, -1)).reshape(t, n, 32)
        critic_sha = row_digests(data['states'].reshape(t * n, -1)).reshape(t, n, 32)
        self.obs_digest.update(data['obs'].contiguous().numpy().tobytes())
        self.critic_digest.update(data['states'].contiguous().numpy().tobytes())
        small = {k: v.numpy() for k, v in data.items() if k not in ('obs', 'states')}
        small['native_done'] = small['alive'] & (small['outcome'] != SI.OR.NONE)
        small.update(obs_sha256=obs_sha, critic_sha256=critic_sha)
        self.small.append(small)
        if self.retain:
            self.chunks.append(data)
        if self.empty_cache_on_flush:
            released = release_execution_memory(self.updater.device)
            self.cache_release_calls += int(released['cuda'])
            self.cache_release_s += released['wall_s']
        self.flush_host_wall_s += time.monotonic() - started
        self.flush_count += 1

    def finish(self, prior_excluded):
        self.flush()
        small = {k: np.concatenate([c[k] for c in self.small], axis=0) for k in self.small[0]}
        small['prior_route_excluded'] = np.asarray(prior_excluded, dtype=np.bool_)
        small['valid_alive'] = small['alive'] & (~prior_excluded)[None, :]
        small['valid_done'] = small['native_done'] & (~prior_excluded)[None, :]
        rollout = None
        if self.retain:
            # Release each source column immediately after joining it. Keeping all
            # chunks alive until both full obs/state arrays are joined doubles
            # the >6GiB656x600 tape unnecessarily; values/order stay exact.
            rollout = {}
            for key in tuple(self.chunks[0]):
                column = [chunk.pop(key) for chunk in self.chunks]
                rollout[key] = torch.cat(column)
                del column
            self.chunks.clear()
            valid = torch.as_tensor(~prior_excluded, dtype=torch.bool)[None, :]
            rollout['alive'] &= valid
            rollout['done'] = rollout['alive'] & (rollout['outcome'] != SI.OR.NONE)
        return rollout, small


def cell(updater, spec, device, out, tag, *, stochastic, action_seed=None, steps=600, n=None,
         prepared=None, preparation_wait=0.0, preparation_info=None, timeout_s=None,
         reward_cfg=None, telemetry_keys=None, kernel_log=None, outcome_cfg=None, planner_cfg=None,
         search_speed_floor_mps=None, episode_extras=False):
    """One native batch. The trailing options default to the original A8 behaviour:
    reward_cfg=None keeps SI.bench_cfg's legacy reward; telemetry_keys=None saves every telemetry column
    (an empty tuple saves no per-step telemetry file); kernel_log=None writes full journal snapshots;
    outcome_cfg=None keeps the default OutcomeConfig ('follow' rule); planner_cfg=None keeps the default PlannerConfig
    (e.g. replace(PA.PlannerConfig(), stop_hold_latch=False) switches the STOP-HOLD latch off, 2026-12-07).
    search_speed_floor_mps: evaluation-only bench option (None = off). episode_extras adds per_env_extra
    (path_m, crash_class, route_fail_step, t_success) and the table's crash_class_counts."""
    if ACTIVE_WATCHDOG is not None:
        ACTIVE_WATCHDOG.assert_healthy()
    if ACTIVE_RELEASE_CELL_MEMORY:
        release_execution_memory(device, collect_cycles=True)
    kernel_log = kernel_snapshot if kernel_log is None else kernel_log
    n = int(spec['n'] if n is None else n)
    offset = int(spec['offset'])
    cfg = dataclasses.replace(SI.bench_cfg(int(spec['seed']), int(spec['bars']), n), compute_critic=True)
    if reward_cfg is not None:
        cfg = dataclasses.replace(cfg, reward_cfg=reward_cfg)
    if outcome_cfg is not None:
        cfg = dataclasses.replace(cfg, outcome_cfg=outcome_cfg)
    if planner_cfg is not None:
        cfg = dataclasses.replace(cfg, planner_cfg=planner_cfg)
    directory = out / tag
    directory.mkdir(exist_ok=False)
    before = kernel_log(directory / 'before.kernel.log')
    if action_seed is not None:
        torch.manual_seed(int(action_seed))
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(int(action_seed))
    rng_before = rng_state()
    req = PPORequester(updater, stochastic=stochastic, retain=stochastic,
                       empty_cache_on_flush=ACTIVE_EMPTY_CACHE_ON_FLUSH,
                       cache_pressure_mib=ACTIVE_CACHE_PRESSURE_MIB)
    if prepared is None:
        prepared, preparation_wait, preparation_info = prepare_input(cfg, offset, steps)
    else:
        validate_prepared(prepared, cfg, offset, steps)
    # CPU preparation has its own deadline; none of it consumes collection or
    # update time. The prepared scene remains the exact same native input.
    timeout_s = ACTIVE_COMPUTE_TIMEOUT_S if timeout_s is None else timeout_s
    compute_started = time.monotonic()
    with batch_timeout(timeout_s):
        prior_excluded = (prepared['tape'][2] <= steps).detach().cpu().numpy().astype(bool)
        write_x(directory / 'PREPARED.json', dict(config=dataclasses.asdict(cfg), spec=spec,
                                                 scene_digest=BBB.scene_digest(prepared),
                                                 prior_excluded=prior_excluded.tolist(), action_seed=action_seed))
        if int(prior_excluded.sum()) > .02 * n:
            raise RuntimeError('INVALID_EXCLUSIONS: fullhorizon route mask exceeds2%')
        floor = {} if search_speed_floor_mps is None else dict(search_speed_floor_mps=search_speed_floor_mps)
        native = BBB.run_batch_batched(cfg, device=device, prepared=prepared, env_offset=offset,
                                      max_steps=steps, requester_hook=req, transition_hook=req.transition,
                                      route_fail='exclude', sync_every=50,
                                      search_heading_chunk_size=ACTIVE_SEARCH_HEADING_CHUNK_SIZE,
                                      critic_occupancy_chunk_size=ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE,
                                      los_element_budget=ACTIVE_LOS_ELEMENT_BUDGET, **floor)
        rollout, small = req.finish(prior_excluded)
    if bool((native['outcome'] == SI.OR.NONE).any()):
        raise RuntimeError('INCOMPLETE_DEV: native outcomes missing')
    res = dict(native)
    res['outcome'] = native['outcome'].clone()
    res['outcome'][torch.as_tensor(prior_excluded)] = BBB.ROUTE_FAIL
    valid = ~prior_excluded
    ever_entry = ((small['hold'] > 0) & small['alive']).any(0) & valid
    success = res['outcome'].numpy() == SI.OR.SUCCESS
    table = SI.outcome_table(res)
    table['admissible_hold_entry'] = int(ever_entry.sum())
    table['success_conditional_entry'] = int((success & ever_entry).sum()) / max(1, int(ever_entry.sum()))
    active_rows = small['alive'] & valid[None, :]
    intervention = (small['reason'] != SI.SF.REASON_NONE) | np.isin(small['mode'], (SI.PA.RECOVER, SI.PA.HOLD))
    table['alive_step_intervention'] = float(intervention[active_rows].mean())
    table['alive_step_f_command_changed'] = float((np.linalg.norm(
        small['f_input'] - small['f_output'], axis=-1) > 1e-5)[active_rows].mean())
    per = SI.per_env(res, list(range(offset, offset + n)))
    per.update(native_outcome=native['outcome'].tolist(), prior_route_excluded=prior_excluded.tolist(),
               admissible_hold_entry=ever_entry.tolist(), contact_steps=native['contact_steps'].tolist())
    # watch_v1 per-episode counters (present only under OutcomeConfig.success_rule 'watch_v1')
    per.update({k: v.tolist() for k, v in native.items() if k.startswith('watch_') and isinstance(v, torch.Tensor)})
    if telemetry_keys is None:
        telemetry = save_npz(directory / 'telemetry.npz', small)
    elif telemetry_keys:
        telemetry = save_npz(directory / 'telemetry.npz', {k: small[k] for k in telemetry_keys if k in small})
    else:
        telemetry = dict(path=None, sha256=None, bytes=0, scope='per-step telemetry not saved for this cell')
    after = kernel_log(directory / 'after.kernel.log')
    if after != before:
        raise RuntimeError('INVALID_HOST: kernel count changed')
    record = dict(tag=tag, seed=spec['seed'], bars=spec['bars'], n=n, offset=offset, steps=steps,
                  table=table, per_env=per, telemetry=telemetry, config=dataclasses.asdict(cfg),
                  reward_diagnostics=reward_diagnostics(small),
                  native_reward_terms={k: v.tolist() for k, v in native['terms'].items()},
                  native_episode_return=native['return'].tolist(),
                  scene_digest=native['scene_digest'], observation_digest=req.obs_digest.hexdigest(),
                  critic_digest=req.critic_digest.hexdigest(), kernel_before=before, kernel_after=after,
                  runtime=runtime_fingerprint(),
                  preparation_wait_s=preparation_wait, preparation=preparation_info,
                  execution_memory=dict(flush_cache_releases=req.cache_release_calls,
                                        flush_cache_release_s=req.cache_release_s,
                                        pressure_checks=req.pressure_checks,
                                        pressure_cache_releases=req.pressure_cache_releases,
                                        pressure_cache_release_s=req.pressure_cache_release_s),
                  requester_host_timing=dict(request_host_wall_s=req.request_host_wall_s,
                                             flush_host_wall_s=req.flush_host_wall_s,
                                             flush_count=req.flush_count,
                                             scope='host dispatch/copy/hash time; not CUDA kernel timing'),
                  compute_wall_s=time.monotonic()-compute_started,
                  attempted_env_steps=n * int(native['steps']), valid_env_steps=int(
                      (small['alive'] & valid[None, :]).sum()), native_wall_s=native['wall_s'])
    if episode_extras:
        record.update(episode_extra_fields(native, prepared, valid, search_speed_floor_mps))
        record['table']['crash_class_counts'] = record['crash_class_counts']
    write_x(directory / 'RESULT.json', record)
    if ACTIVE_WATCHDOG is not None:
        ACTIVE_WATCHDOG.assert_healthy()
    return record, rollout, small, rng_before


TAPE_PREFIX_STEPS = 600


def tape_digests(tape, steps=None):
    """Per-env SHA-256 (16 hex) of the target tape (P, V, fail step). With steps: of its first steps + 1 points, the
    fail step read as that shorter tape would record it, so a longer tape's prefix digest equals the short tape's."""
    P, V, fail = (x.detach().cpu() for x in tape)
    if steps is not None:
        P, V = P[:steps + 1], V[:steps + 1]
        fail = torch.where(fail < steps, fail, torch.full_like(fail, steps + 1))
    out = []
    for e in range(P.shape[1]):
        h = hashlib.sha256()
        for part in (P[:, e], V[:, e], fail[e:e + 1].long()):
            h.update(part.contiguous().numpy().tobytes())
        out.append(h.hexdigest()[:16])
    return out


def episode_extra_fields(native, prepared, valid, search_speed_floor_mps):
    outcome = native['outcome']
    t_success = torch.where(outcome == SI.OR.SUCCESS, native['t_end'], torch.full_like(native['t_end'], float('nan')))
    valid_t = torch.as_tensor(valid, dtype=torch.bool)
    tape = prepared['tape']
    long_enough = tape is not None and tape[0].shape[0] > TAPE_PREFIX_STEPS
    extra = dict(path_m=native['path_m'].tolist(), crash_class=native['crash_class'].tolist(),
                 route_fail_step=tape[2].tolist(), t_success=t_success.tolist(), tape_sha256=tape_digests(tape),
                 tape_prefix_sha256=tape_digests(tape, TAPE_PREFIX_STEPS) if long_enough else None)
    return dict(per_env_extra=extra, tape_prefix_steps=TAPE_PREFIX_STEPS,
                crash_class_names=list(BB.CRASH_CLASS_NAMES),
                crash_class_counts=BB.crash_class_counts(native, valid_t),
                search_speed_floor_mps=search_speed_floor_mps)


def rng_state():
    return dict(python=random.getstate(), numpy=np.random.get_state(), torch_cpu=torch.get_rng_state(),
                torch_cuda=torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [])


def bank_state_external(bank, out):
    state = bank.state_dict()
    references = []
    for ep in state.pop('episodes'):
        ident = hashlib.sha256(str(ep['meta']['episode_id']).encode()).hexdigest()
        path = out / 'success_episodes' / (ident + '.npz')
        if not path.exists():
            arrays = {k: v for k, v in ep.items() if k != 'meta'}
            arrays['meta'] = np.frombuffer(json.dumps(ep['meta'], sort_keys=True).encode(), dtype=np.uint8)
            save_npz(path, arrays)
        references.append(dict(path=str(path), sha256=SI.sha_file(path)))
    state['episode_references'] = references
    return state


def checkpoint(updater, bank, out, name, **meta):
    path = out / (name + '.pth')
    meta['continuation_scope'] = 'numerical state; orchestration requires explicit hash-bound continuation plan'
    state = dict(ppo=updater.state_dict(), bank=bank_state_external(bank, out),
                 rng=rng_state(), metadata=meta, format='vnext-success-replay-full-dev-v1')
    buffer = io.BytesIO()
    torch.save(state, buffer)
    actual_bytes = buffer.tell()
    if actual_bytes > 25_000_000:
        raise RuntimeError('INCOMPLETE_DEV: serialized checkpoint exceeds25MB cap')
    disk_guard(out, actual_bytes + 1_000_000)
    with path.open('xb') as stream:
        stream.write(buffer.getbuffer())
    disk_guard(out)
    return dict(path=str(path), sha256=SI.sha_file(path), bytes=actual_bytes)


def load_dev_checkpoint(path, updater, bank, *, restore_rng=True):
    """Explicit numerical continuation from immutable episode references.

    Selection during an arm calls restore_policy instead, preserving monotonically
    advancing replay/shuffle/update RNG and accumulated legitimate success bank.
    This helper alone never changes orchestration. A resumed run must separately
    validate its explicit prefix/receipts through validate_continuation.
    """
    state = torch.load(str(path), map_location='cpu')
    if state.get('format') != 'vnext-success-replay-full-dev-v1':
        raise ValueError('not a complete episodic DEV checkpoint')
    stored_bank = copy.deepcopy(state['bank'])
    episodes = []
    for ref in stored_bank.pop('episode_references'):
        if SI.sha_file(ref['path']) != ref['sha256']:
            raise RuntimeError('checkpoint success experience hash mismatch')
        with np.load(ref['path'], allow_pickle=False) as data:
            ep = {k: data[k].copy() for k in data.files if k != 'meta'}
            ep['meta'] = json.loads(bytes(data['meta']).decode())
        episodes.append(ep)
    stored_bank['episodes'] = episodes
    updater.load_state_dict(state['ppo'])
    bank.load_state_dict(stored_bank)
    if restore_rng:
        random.setstate(state['rng']['python'])
        np.random.set_state(state['rng']['numpy'])
        torch.set_rng_state(state['rng']['torch_cpu'])
        if state['rng']['torch_cuda']:
            torch.cuda.set_rng_state_all(state['rng']['torch_cuda'])
    return state['metadata']


def bound_json(binding):
    if SI.sha_file(binding['path']) != binding['sha256']:
        raise RuntimeError('continuation input hash mismatch: ' + str(binding['path']))
    return json.loads(Path(binding['path']).read_text())


def validate_continuation(plan):
    """Only resume a completed prefix of A's first, unselected round.

    Old rollout rows never enter PPO again. Historical results stay in their
    original directory and are referenced as consumed work in the new result.
    """
    resume = plan.get('continuation')
    if resume is None:
        return None
    if resume.get('version') != 1 or resume.get('arm') != 'A':
        raise ValueError('unsupported continuation version or arm')
    completed = resume['completed_training_cells']
    if (not isinstance(completed, list) or not completed or any(type(i) is not int for i in completed)
            or completed != list(range(len(completed)))
            or len(completed) >= len([s for s in plan['population']['train_cells'] if s['round'] == 1])):
        raise ValueError('continuation must be a nonempty strict prefix of A round1')
    source_plan = bound_json(resume['source_plan'])
    for key in ('initial_checkpoint', 'arms', 'backend', 'ppo', 'replay', 'population', 'selection', 'analysis'):
        if source_plan[key] != plan[key]:
            raise ValueError('continuation changes frozen experiment field: ' + key)
    closure = bound_json(resume['closure'])
    counts = [closure[k] for k in ('kernel_before', 'kernel_after')]
    if (closure.get('rc') != 86 or closure.get('source_unchanged') is not True or closure.get('closure_errors')
            or any(type(c) is not int or c < 0 for c in counts) or counts[0] != counts[1]
            or any(closure[k]['sha'] != resume['source_sha'] or closure[k]['status'] for k in ('source_before', 'source_after'))
            or closure['source_before']['digest'] != closure['source_after']['digest']):
        raise RuntimeError('continuation source/host/resource-stop closure invalid')
    cpu_closure = bound_json(resume['cpu_group_closure'])
    if cpu_closure.get('ended') is not True or cpu_closure.get('active') != []:
        raise RuntimeError('continuation CPU descendants not closed')
    initial = bound_json(resume['initial_validation'])
    if len(initial['cells']) != len(plan['population']['validation']):
        raise ValueError('continuation initial validation population mismatch')
    for record, spec in zip(initial['cells'], plan['population']['validation']):
        _check_continuation_cell(record, spec)
    computed = validation_summary(initial['cells'])
    if (not computed['admissible'] or initial['admissible'] != computed['admissible']
            or list(initial['selection_key']) != list(computed['selection_key'])):
        raise ValueError('continuation initial validation summary invalid')
    gate = bound_json(resume['first_full_batch_gate'])
    if gate.get('accepted') is not True or gate.get('cell') != 'r1_train_00':
        raise ValueError('continuation first accepted-update gate missing')
    if len(resume['update_receipts']) != len(completed):
        raise ValueError('continuation prefix receipt count mismatch')
    receipts, previous = [], None
    for index, binding in zip(completed, resume['update_receipts']):
        receipt = bound_json(binding)
        spec = plan['population']['train_cells'][index]
        _check_continuation_cell(receipt['cell'], spec)
        if receipt['cell']['tag'] != 'r1_train_%02d' % index:
            raise ValueError('continuation training tag mismatch')
        update = receipt['update']
        if (any(update.get(k) for k in ('rollback', 'cutoff', 'requires_abort')) or not SR.finite_tree(update)
                or len(update.get('ppo_epochs', [])) != 4
                or any(update['optimizer_steps'][k]['accepted'] <= 0 for k in ('ppo_actor', 'ppo_critic'))):
            raise ValueError('continuation requires fully accepted completed PPO cells')
        if previous is not None and receipt['behavior']['sha256'] != previous['sha256']:
            raise ValueError('continuation checkpoint chain is discontinuous')
        for artifact in (receipt['behavior'], receipt['post']):
            if SI.sha_file(artifact['path']) != artifact['sha256']:
                raise RuntimeError('continuation training checkpoint hash mismatch')
        previous = receipt['post']
        receipts.append(receipt)
    if str(Path(gate['update_receipt']).resolve()) != str(Path(resume['update_receipts'][0]['path']).resolve()):
        raise ValueError('continuation first gate receipt mismatch')
    checkpoint_ref = resume['checkpoint']
    if checkpoint_ref['sha256'] != previous['sha256'] or str(Path(checkpoint_ref['path']).resolve()) != str(Path(previous['path']).resolve()):
        raise ValueError('continuation final checkpoint differs from completed prefix')
    if SI.sha_file(checkpoint_ref['path']) != checkpoint_ref['sha256']:
        raise RuntimeError('continuation checkpoint bytes changed')
    state = torch.load(checkpoint_ref['path'], map_location='cpu')
    meta = state.get('metadata', {})
    if (state.get('format') != 'vnext-success-replay-full-dev-v1' or meta.get('arm') != 'A'
            or meta.get('round') != 1 or meta.get('cell') != completed[-1]
            or meta.get('behavior') != receipts[-1]['behavior'] or not SR.finite_tree(state['ppo'])):
        raise ValueError('continuation checkpoint metadata/numerical state mismatch')
    for ref in state['bank']['episode_references']:
        if SI.sha_file(ref['path']) != ref['sha256']:
            raise RuntimeError('continuation success episode bytes changed')
    return dict(config=resume, initial=computed, receipts=receipts, next_index=len(completed))


def _check_continuation_cell(record, spec):
    if any(record[k] != spec[k] for k in ('seed', 'bars', 'n', 'offset')) or record['steps'] != 600:
        raise ValueError('continuation cell population mismatch')
    expected = dataclasses.asdict(dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], spec['n']), compute_critic=True))
    if SI.jdump(SI.clean_nan(record['config'])) != SI.jdump(SI.clean_nan(expected)):
        raise ValueError('continuation cell native configuration mismatch')
    counts = [record[k] for k in ('kernel_before', 'kernel_after')]
    if any(type(c) is not int or c < 0 for c in counts) or counts[0] != counts[1]:
        raise ValueError('continuation cell host closure invalid')
    telemetry = record['telemetry']
    if SI.sha_file(telemetry['path']) != telemetry['sha256']:
        raise RuntimeError('continuation native telemetry hash mismatch')


def continuation_storage_forecast(plan, continuation, out):
    first = continuation['receipts'][0]
    result_path = Path(first['cell']['telemetry']['path']).parent / 'RESULT.json'
    if json.loads(result_path.read_text()) != first['cell']:
        raise RuntimeError('continuation original native result differs from bound receipt')
    measured = (first['cell']['telemetry']['bytes'] + Path(first['post']['path']).stat().st_size
                + result_path.stat().st_size)
    remaining = 2 * len(plan['population']['train_cells']) - continuation['next_index']
    forecast = int(measured * remaining + 350_000_000)
    record = dict(first_cell_bytes=measured, remaining_training_cells=remaining,
            future_fixed_archive_eval_reserve=350_000_000, prospective_bytes=forecast,
            free_bytes=shutil.disk_usage(out).free,
            status='HEURISTIC_FORECAST_NOT_CAPACITY_PROOF; firstAcell neednot predictB/futuresuccesses',
            original_completed_receipt=continuation['config']['update_receipts'][0])
    write_x(out / 'A5STORAGE_FORECAST.json', record)
    disk_guard(out, forecast)
    return record


def policy_snapshot(updater):
    return {k: copy.deepcopy(v) for k, v in updater.state_dict().items()
            if k in ('actor', 'critic', 'actor_optimizer', 'critic_optimizer')}


def restore_policy(updater, state):
    updater.actor.load_state_dict(state['actor'], strict=True)
    updater.critic.load_state_dict(state['critic'], strict=True)
    updater.actor_optimizer.load_state_dict(state['actor_optimizer'])
    updater.critic_optimizer.load_state_dict(state['critic_optimizer'])
    updater.actor.eval()


def validation_summary(records):
    admissible = all(r['table']['crash_rate'] <= .02 and r['table']['target_collision_rate'] <= .02
                     for r in records)
    key = (float(np.mean([r['table']['success_rate'] for r in records])),
           -float(np.mean([r['table']['crash_rate'] + r['table']['target_collision_rate'] for r in records])),
           -float(np.mean([r['table']['intervention_share'] for r in records])))
    return dict(admissible=admissible, selection_key=key, cells=records)


def validation(updater, specs, device, out, prefix):
    records = [cell(updater, spec, device, out, prefix + '_%d' % i, stochastic=False)[0]
               for i, spec in enumerate(specs)]
    return validation_summary(records)


def add_successes(bank, rollout, small, record, behavior_sha):
    entries = []
    for env, outcome in enumerate(record['per_env']['outcome']):
        if outcome != SI.OR.SUCCESS:
            continue
        f_delta = np.linalg.norm(small['f_input'][:, env] - small['f_output'][:, env], axis=-1)
        entries.append(bank.add_episode(rollout['obs'][:, env].numpy(), rollout['actions'][:, env].numpy(),
                        small['mode'][:, env], outcome_code=outcome,
                        contact_steps=record['per_env']['contact_steps'][env],
                        episode_id='%d:%d' % (record['seed'], record['per_env']['gid'][env]),
                        bars=record['bars'], checkpoint_sha=behavior_sha, f_delta=f_delta,
                        d_latch=small['d_latch'][:, env], d_scan=small['d_scan'][:, env],
                        d_enforced=small['d_enforced'][:, env], alive=rollout['alive'][:, env].numpy(),
                        route_excluded=record['per_env']['prior_route_excluded'][env]))
    return entries


def weights(updater, out, name, **meta):
    path = out / (name + '_weights.pth')
    disk_guard(out, 5_000_000)
    ST.save_checkpoint(updater.actor, str(path), dict(dev_success_replay=True, **meta))
    return dict(path=str(path), sha256=SI.sha_file(path))


def new_updater(plan, device, minibatch=None):
    initial = plan['initial_checkpoint']
    if SI.sha_file(initial['path']) != initial['sha256']:
        raise RuntimeError('initial checkpoint bytes differ from plan')
    actor = ST.build_actor_model(seed=plan['selection']['initial_actor_seed'])
    state = torch.load(initial['path'], map_location='cpu')
    actor.load_state_dict(state['model'], strict=True)
    SI.determinism()
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(plan['selection']['initial_critic_seed'])
        critic = SR.Critic()
    updater = SR.PPOUpdate(actor, device=device, seed=plan['selection']['optimizer_seed_base'], critic=critic,
                           minibatch=plan['ppo']['minibatch'] if minibatch is None else minibatch)
    return updater


def run(args, plan, out, tb):
    if plan.get('capacity_only') and (not args.preflight or getattr(args, 'capacity_envs', None) is None):
        raise ValueError('capacity-only plan requires explicit declared candidate preflight; training prohibited')
    capacity_n = getattr(args, 'capacity_envs', None)
    if capacity_n is not None and (not args.preflight or capacity_n not in plan.get('capacity_probe', {}).get('candidates', [])):
        raise ValueError('capacity candidate not declared for this preflight')
    continuation = validate_continuation(plan)
    if continuation is not None and args.preflight:
        raise ValueError('continuation is a training run, not a preflight')
    updater = new_updater(plan, args.device, minibatch=4 * capacity_n) if capacity_n else new_updater(plan, args.device)
    if args.preflight:
        preflight_started = time.monotonic()
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
        n = capacity_n or 8
        bars = getattr(args, 'capacity_bars', 20) if capacity_n else 20
        steps = plan['capacity_probe']['steps'] if capacity_n else 20
        spec = dict(seed=93101 if capacity_n else 83101, bars=bars, n=n, offset=0)
        record, rollout, small, _ = cell(updater, spec, args.device, out, 'preflight', stochastic=True,
                                         action_seed=98000 if capacity_n else 88000, steps=steps, n=n)
        collection_finished = time.monotonic()
        result = updater.update(rollout)
        update_finished = time.monotonic()
        accepted = (not result.get('requires_abort') and not result.get('rollback') and not result.get('cutoff')
                    and SR.finite_tree(result) and result['optimizer_steps']['ppo_actor']['accepted'] > 0
                    and result['optimizer_steps']['ppo_critic']['accepted'] > 0
                    and len(result['ppo_epochs']) == 4)
        write_x(out / 'PREFLIGHT.json', dict(verdict='DEV_NUMERIC_COMPLETE' if accepted else 'DEV_NUMERIC_REJECTED',
                                           accepted_nonzero_update=accepted, cell=record, update=result,
                                           collection_s=collection_finished-preflight_started,
                                           update_s=update_finished-collection_finished,
                                           attempted_envsteps_per_s=n*steps/(update_finished-preflight_started),
                                           valid_envsteps_per_s=record['valid_env_steps']/(update_finished-preflight_started),
                                           torch_peak_allocated_mib=torch.cuda.max_memory_allocated()/2**20 if torch.cuda.is_available() else None,
                                           torch_peak_reserved_mib=torch.cuda.max_memory_reserved()/2**20 if torch.cuda.is_available() else None))
        if not accepted:
            raise RuntimeError('INCOMPLETE_DEV: preflight did not accept a finite nonzero PPO update')
        return dict(verdict='PREFLIGHT_DEV', rounds_completed=0)
    initial_snapshot = policy_snapshot(updater)
    reuse = plan.get('initial_validation_reuse')
    if continuation is not None:
        if reuse:
            raise ValueError('continuation supplies its own checked initial validation')
        initial = continuation['initial']
        write_x(out / 'CONTINUATION_IMPORT.json', dict(config=continuation['config'],
                consumed_training_cells=continuation['config']['completed_training_cells'],
                next_fresh_training_index=continuation['next_index'],
                old_rollout_rows_reused_for_ppo=0, incumbent='unchanged original initial'))
        write_x(out / 'FIRST_FULL_BATCH_GATE_IMPORTED.json', continuation['config']['first_full_batch_gate'])
    elif reuse:
        covered = {str(Path(b['path']).resolve()) for b in reuse['bindings']}
        if not {str(Path(reuse[k]).resolve()) for k in ('path', 'closure_path')} <= covered:
            raise RuntimeError('initial validation reuse requires both input hashes')
        for binding in reuse['bindings']:
            if SI.sha_file(binding['path']) != binding['sha256']:
                raise RuntimeError('initial validation reuse binding mismatch')
        if reuse['checkpoint_sha256'] != plan['initial_checkpoint']['sha256']:
            raise RuntimeError('initial validation reuse checkpoint mismatch')
        closure = json.loads(Path(reuse['closure_path']).read_text())
        counts = [closure[k] for k in ('kernel_before', 'kernel_after')]
        if (closure['source_unchanged'] is not True or any(type(c) is not int or c < 0 for c in counts)
                or counts[0] != counts[1] or any(closure[k]['sha'] != reuse['source_sha'] or closure[k]['status']
                                                for k in ('source_before', 'source_after'))):
            raise RuntimeError('initial validation reuse invalid source or host')
        initial = json.loads(Path(reuse['path']).read_text())
        if len(initial['cells']) != len(plan['population']['validation']):
            raise RuntimeError('initial validation reuse population mismatch')
        for rec, spec in zip(initial['cells'], plan['population']['validation']):
            if any(rec[k] != spec[k] for k in ('seed', 'bars', 'n', 'offset')) or rec['steps'] != 600:
                raise RuntimeError('initial validation reuse cell mismatch')
            expected_cfg = dataclasses.asdict(dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], spec['n']), compute_critic=True))
            if SI.jdump(SI.clean_nan(rec['config'])) != SI.jdump(SI.clean_nan(expected_cfg)):
                raise RuntimeError('initial validation reuse config mismatch')
        recomputed = validation_summary(initial['cells'])
        if initial['admissible'] != recomputed['admissible'] or list(initial['selection_key']) != list(recomputed['selection_key']):
            raise RuntimeError('initial validation reuse summary mismatch')
        initial = recomputed
        write_x(out / 'INITIAL_VALIDATION_REUSE.json', reuse)
    else:
        initial = validation(updater, plan['population']['validation'], args.device, out, 'initial_validation')
    write_x(out / 'INITIAL_VALIDATION.json', initial)
    if not initial['admissible']:
        return dict(verdict='BASELINE_UNSAFE_DEV', initial=initial, rounds_completed=0)
    arms = {}
    for arm in ('A', 'B'):
        if ACTIVE_RELEASE_CELL_MEMORY:
            del updater
            release_execution_memory(args.device, collect_cycles=True)
        updater = new_updater(plan, args.device)
        restore_policy(updater, initial_snapshot)
        armout = out / arm
        armout.mkdir(exist_ok=False)
        (armout / 'success_episodes').mkdir()
        bank = SR.SuccessReplay(seed=plan['selection']['replay_seed_base'],
                                allowed_bar_counts=plan['replay'].get('allowed_bar_counts', (20, 205)))
        incumbent = policy_snapshot(updater)
        incumbent_validation = initial
        previous = checkpoint(updater, bank, armout, 'initial', arm=arm)
        completed_cells = []
        if arm == 'A' and continuation is not None:
            load_dev_checkpoint(continuation['config']['checkpoint']['path'], updater, bank)
            previous = dict(continuation['config']['checkpoint'])
            completed_cells = continuation['config']['completed_training_cells']
            write_x(armout / 'CONTINUATION_RESTORED.json', dict(checkpoint=previous,
                    completed_training_cells=completed_cells, replay_rows=len(bank),
                    replay_episodes=len(bank.episodes), old_rollout_rows_reused_for_ppo=0))
        rounds, stopped = [], None
        for round_no in range(1, 4):
            train_specs = [(i, c) for i, c in enumerate(plan['population']['train_cells']) if c['round'] == round_no]
            train_receipts = list(continuation['receipts']) if arm == 'A' and round_no == 1 and continuation else []
            train_specs = [(i, c) for i, c in train_specs if i not in completed_cells]
            with RoundScenePrefetch(train_specs,
                    enabled=plan['resources'].get('train_scene_prefetch', False),
                    tape_workers=ACTIVE_TAPE_WORKERS, store=ACTIVE_PREFETCH_STORE) as prefetch:
                for global_index, spec in train_specs:
                    batch_started = time.monotonic()
                    tag = 'r%d_train_%02d' % (round_no, global_index)
                    status(out, verdict='RUNNING_DEV', arm=arm, round=round_no, cell=tag, behavior=previous)
                    prepared_next, prepare_wait, prepare_info = prefetch.take(global_index, spec)
                    if prepared_next is None:
                        cfg = dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], spec['n']), compute_critic=True)
                        prepared_next, prepare_wait, prepare_info = prepare_input(cfg, spec['offset'], 600)
                    compute_started = time.monotonic()
                    batch_deadline = compute_started + ACTIVE_COMPUTE_TIMEOUT_S
                    record, rollout, small, before_rng = cell(updater, spec, args.device, armout, tag, stochastic=True,
                            action_seed=plan['selection']['collection_seed_base'] + global_index,
                            prepared=prepared_next, preparation_wait=prepare_wait, preparation_info=prepare_info,
                            timeout_s=ACTIVE_COMPUTE_TIMEOUT_S)
                    cpu_memory_phase(armout / tag, 'collected')
                    admissions = add_successes(bank, rollout, small, record, previous['sha256'])
                    cpu_memory_phase(armout / tag, 'successes_admitted')
                    unsafe = (record['table']['crash'] >= math.ceil(.10 * spec['n']) or
                              record['table']['target_collision'] >= math.ceil(.10 * spec['n']))
                    if unsafe:
                        update = dict(verdict='SAFETY_STOP_DEV_' + arm, optimizer_steps=0)
                        stopped = update['verdict']
                    else:
                        seconds_left = batch_deadline - time.monotonic()
                        if seconds_left <= 0:
                            raise TimeoutError('INCOMPLETE_DEV: collection consumed whole batch timeout')
                        with batch_timeout(seconds_left):
                            update = updater.update(rollout, replay=bank,
                                     replay_steps=plan['replay']['steps_per_batch'] if arm == 'B' else 0,
                                     consume_rollout=plan['resources'].get('consume_rollout', False),
                                     cpu_compaction_chunk_rows=plan['resources'].get('cpu_compaction_chunk_rows', 0))
                        cpu_memory_phase(armout / tag, 'updated')
                        if update.get('requires_abort'):
                            write_x(armout / (tag + '_UPDATE_ABORT.json'),
                                    dict(cell=record, behavior=previous, update=update))
                            raise RuntimeError('INCOMPLETE_DEV: update exception; rejected receipt preserved')
                    previous_after = checkpoint(updater, bank, armout, tag + '_post', arm=arm, round=round_no,
                                                cell=global_index, behavior=previous, collection_rng_before=before_rng)
                    receipt = dict(cell=record, behavior=previous, post=previous_after, update=update,
                                   measured_cell_wall_s=time.monotonic()-batch_started,
                                   measured_compute_wall_s=time.monotonic()-compute_started,
                                   preparation_wait_s=prepare_wait,
                                   preparation_timeout_s=ACTIVE_PREPARATION_TIMEOUT_S,
                                   compute_timeout_s=ACTIVE_COMPUTE_TIMEOUT_S,
                                   admissions=admissions, replay_rows=len(bank), replay_episodes=len(bank.episodes),
                                   unique_eligible_episodes=bank.eligible_episodes_seen, repeated_draws=bank.draws)
                    write_x(armout / (tag + '_UPDATE.json'), receipt)
                    train_receipts.append(receipt)
                    previous = previous_after
                    if arm == 'A' and global_index == 0 and plan['resources'].get('require_first_accepted_update', False):
                        accepted_first = (not stopped and not any(update.get(k) for k in ('rollback', 'cutoff', 'requires_abort'))
                                          and update.get('optimizer_steps', {}).get('ppo_actor', {}).get('accepted', 0) > 0
                                          and update.get('optimizer_steps', {}).get('ppo_critic', {}).get('accepted', 0) > 0
                                          and len(update.get('ppo_epochs', [])) == 4)
                        write_x(out / 'FIRST_FULL_BATCH_GATE.json', dict(accepted=accepted_first,
                                cell=tag, update_receipt=str(armout / (tag + '_UPDATE.json')),
                                measured_cell_wall_s=receipt['measured_cell_wall_s']))
                        if not accepted_first:
                            raise RuntimeError('INCOMPLETE_DEV: first full600batch did not accept finite nonzero4epoch update')
                    if arm == 'A' and global_index == 0:
                        measured = record['telemetry']['bytes'] + Path(previous['path']).stat().st_size + \
                                   Path(armout / tag / 'RESULT.json').stat().st_size
                        # Preserve deterministic forecast and stop rather than silently
                        # dropping fields if the fixed96-cell protocol cannot fit.
                        remaining_cells = 2 * len(plan['population']['train_cells']) - 1
                        forecast = int(measured * remaining_cells + 350_000_000)
                        write_x(out / 'STORAGE_FORECAST.json', dict(first_cell_bytes=measured,
                                status='HEURISTIC_FORECAST_NOT_CAPACITY_PROOF; firstAcell neednot predictB/futuresuccesses',
                                remaining_training_cells=remaining_cells, future_fixed_archive_eval_reserve=350_000_000,
                                prospective_bytes=forecast, free_bytes=shutil.disk_usage(out).free))
                        disk_guard(out, forecast)
                    tb.scalars(arm, global_index, dict(success=record['table']['success_rate'],
                                                     crash=record['table']['crash_rate'], replay_rows=len(bank)))
                    diag = record['reward_diagnostics']
                    tb.scalars(arm + '/reward', global_index, diag['means'])
                    for epoch_record in update['ppo_epochs']:
                        tb.scalars(arm + '/optimizer', global_index * 4 + epoch_record['epoch'],
                                   {k: epoch_record[k] for k in ('actor_loss', 'critic_loss', 'mean_kl')})
                    del rollout, small, prepared_next, before_rng
                    if ACTIVE_RELEASE_CELL_MEMORY:
                        release_execution_memory(args.device, collect_cycles=True)
                    cpu_memory_phase(armout / tag, 'cell_released')
                    if stopped:
                        break
            candidate_state = policy_snapshot(updater)
            candidate_weights = weights(updater, armout, 'r%d_candidate' % round_no, arm=arm, round=round_no)
            candidate_validation = validation(updater, plan['population']['validation'], args.device, armout,
                                              'r%d_validation' % round_no)
            for eval_record in candidate_validation['cells']:
                tb.scalars(arm + '/round_validation', round_no,
                           {'success_bars%d' % eval_record['bars']: eval_record['table']['success_rate'],
                            'entry_bars%d' % eval_record['bars']: eval_record['table']['admissible_hold_entry'],
                            'success_given_entry_bars%d' % eval_record['bars']:
                            eval_record['table']['success_conditional_entry']})
            promote = candidate_validation['admissible'] and tuple(candidate_validation['selection_key']) > \
                      tuple(incumbent_validation['selection_key']) and stopped is None
            if promote:
                incumbent, incumbent_validation = candidate_state, candidate_validation
            restore_policy(updater, incumbent)
            previous = checkpoint(updater, bank, armout, 'r%d_selected' % round_no, arm=arm, round=round_no)
            archive = armout / ('r%d_success_bank.npz' % round_no)
            disk_guard(armout, 25_000_000)
            bank.save_archive(archive)
            round_record = dict(round=round_no, train=train_receipts, candidate=candidate_weights,
                                validation=candidate_validation, promoted=promote, selected=previous,
                                bank_archive=dict(path=str(archive), sha256=SI.sha_file(archive)), stopped=stopped)
            write_x(armout / ('ROUND%d.json' % round_no), round_record)
            rounds.append(round_record)
            if stopped:
                break
        final_weights = weights(updater, armout, 'selected_final', arm=arm)
        tests = [cell(updater, spec, args.device, armout, 'test_%d' % i, stochastic=False)[0]
                 for i, spec in enumerate(plan['population']['test'])]
        arms[arm] = dict(rounds=rounds, stopped=stopped, final_weights=final_weights, test=tests)
        write_x(armout / 'ARM_DONE.json', arms[arm])
    complete = all(len(arms[a]['rounds']) == 3 and not arms[a]['stopped'] for a in arms)
    return dict(verdict='COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW' if complete else 'INCOMPLETE_DEV',
                initial=initial, arms=arms)


def main(argv=None):
    global ACTIVE_WATCHDOG, ACTIVE_TAPE_WORKERS, ACTIVE_PREPARATION, ACTIVE_PREFETCH_STORE
    global ACTIVE_PREPARATION_TIMEOUT_S, ACTIVE_COMPUTE_TIMEOUT_S
    global ACTIVE_EMPTY_CACHE_ON_FLUSH, ACTIVE_RELEASE_CELL_MEMORY, ACTIVE_CACHE_PRESSURE_MIB
    global ACTIVE_SEARCH_HEADING_CHUNK_SIZE
    global ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE, ACTIVE_LOS_ELEMENT_BUDGET
    global ACTIVE_CPU_MEMORY_PHASE_TRACE
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--out', required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--tb-root', required=True)
    parser.add_argument('--device', default='cuda')
    parser.add_argument('--plan', default=str(PLAN))
    parser.add_argument('--capacity-envs', type=int)
    parser.add_argument('--capacity-bars', type=int, choices=(20, 205), default=205)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight', action='store_true')
    mode.add_argument('--run', action='store_true')
    args = parser.parse_args(argv)
    state = SI.source_state()
    if not state['clean'] or state['sha'] != args.expected_sha:
        raise RuntimeError('expected committed clean source')
    SI.guard_schema()
    SI.imports_inside_repo()
    SI.determinism()
    torch.set_num_threads(1)
    plan_path = Path(args.plan).resolve()
    if ROOT not in plan_path.parents or not plan_path.is_file():
        raise ValueError('plan must be a committed file inside this source worktree')
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(plan_path.relative_to(ROOT))],
                   cwd=ROOT, check=True, capture_output=True, timeout=30)
    plan = json.loads(plan_path.read_text())
    ACTIVE_TAPE_WORKERS = int(plan['resources'].get('tape_workers', 0))
    if not 0 <= ACTIVE_TAPE_WORKERS <= 4:
        raise ValueError('tape_workers must be between0and4')
    resources = plan['resources']
    for name in ('cuda_empty_cache_on_flush', 'release_cell_memory', 'cpu_memory_phase_trace'):
        if type(resources.get(name, False)) is not bool:
            raise ValueError(name + ' must be boolean')
    ACTIVE_EMPTY_CACHE_ON_FLUSH = resources.get('cuda_empty_cache_on_flush', False)
    ACTIVE_RELEASE_CELL_MEMORY = resources.get('release_cell_memory', False)
    ACTIVE_CPU_MEMORY_PHASE_TRACE = resources.get('cpu_memory_phase_trace', False)
    compaction_rows = resources.get('cpu_compaction_chunk_rows', 0)
    if type(compaction_rows) is not int or compaction_rows < 0:
        raise ValueError('cpu_compaction_chunk_rows must be a nonnegative integer')
    if compaction_rows and resources.get('consume_rollout') is not True:
        raise ValueError('CPU compaction requires consume_rollout')
    _, ACTIVE_CACHE_PRESSURE_MIB = cuda_memory_settings(resources)
    ACTIVE_SEARCH_HEADING_CHUNK_SIZE = resources.get('search_heading_chunk_size', 0)
    if type(ACTIVE_SEARCH_HEADING_CHUNK_SIZE) is not int or ACTIVE_SEARCH_HEADING_CHUNK_SIZE < 0:
        raise ValueError('search_heading_chunk_size must be a nonnegative integer')
    ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE = resources.get('critic_occupancy_chunk_size', 0)
    if type(ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE) is not int or ACTIVE_CRITIC_OCCUPANCY_CHUNK_SIZE < 0:
        raise ValueError('critic_occupancy_chunk_size must be a nonnegative integer')
    ACTIVE_LOS_ELEMENT_BUDGET = resources.get('los_element_budget')
    if ACTIVE_LOS_ELEMENT_BUDGET is not None and (type(ACTIVE_LOS_ELEMENT_BUDGET) is not int or ACTIVE_LOS_ELEMENT_BUDGET <= 0):
        raise ValueError('los_element_budget must be a positive integer')
    continuation = validate_continuation(plan)
    ACTIVE_PREPARATION_TIMEOUT_S = float(resources.get('preparation_timeout_s', 1800))
    ACTIVE_COMPUTE_TIMEOUT_S = float(resources.get('compute_timeout_s', 1800))
    if any(not math.isfinite(v) or v <= 0 for v in (ACTIVE_PREPARATION_TIMEOUT_S, ACTIVE_COMPUTE_TIMEOUT_S)):
        raise ValueError('preparation/compute timeouts must be positive finite seconds')
    preparation_mode = resources.get('preparation_mode', 'native')
    if preparation_mode not in ('native', 'owned_cache'):
        raise ValueError('unknown preparation_mode')
    out = outside_git_worktrees(args.out)
    tb_root = outside_git_worktrees(args.tb_root)
    out.mkdir(exist_ok=False)
    disk_guard(out, 100_000_000)
    if continuation is not None:
        continuation_storage_forecast(plan, continuation, out)
    if preparation_mode == 'owned_cache' or resources.get('train_scene_prefetch', False):
        ACTIVE_PREFETCH_STORE = PREP.PreparedSceneStore(ROOT, out, timeout_s=ACTIVE_PREPARATION_TIMEOUT_S,
                tape_workers=ACTIVE_TAPE_WORKERS, tape_chunk_size=resources.get('tape_chunk_size'),
                cpu_cores=tuple(resources.get('preparation_cpu_cores', (12, 13, 14, 15))),
                progress=resources.get('prepare_progress', False),
                vm_limit_gib=resources.get('preparation_vm_gib', 8),
                geometry_cache_entries=resources.get('geometry_cache_entries', 0),
                native_segment_certificate=resources.get('native_segment_certificate', False))
        if preparation_mode == 'owned_cache':
            ACTIVE_PREPARATION = ACTIVE_PREFETCH_STORE
    write_x(out / 'PLAN_BINDING.json', dict(path=str(plan_path), sha256=SI.sha_file(plan_path), args=vars(args), source=state,
                                          runtime=runtime_fingerprint()))
    manifest = source_manifest()
    write_x(out / 'SOURCE_BEFORE.json', manifest)
    before = kernel_snapshot(out / 'before.kernel.log')
    tb = SI.TB(Path(args.tb_root), out.name)
    watchdog = StrictWatchdog(out, tb, out.name, period=.5 if args.capacity_envs else 5.0, gpu_max_mb=plan['resources']['GPU_watchdog_MiB'], max_rss_gib=15, min_disk_gb=2, min_avail_gib=3)
    try:
        watchdog.startup_check()
        watchdog.start()
        ACTIVE_WATCHDOG = watchdog
        watchdog.assert_healthy()
        if resources.get('prepare_first_training_before_gpu', False) and not args.preflight:
            if preparation_mode != 'owned_cache':
                raise ValueError('prepare_first_training_before_gpu requires owned_cache')
            first_index = continuation['next_index'] if continuation else 0
            first_spec = plan['population']['train_cells'][first_index]
            first_cfg = dataclasses.replace(SI.bench_cfg(first_spec['seed'], first_spec['bars'], first_spec['n']),
                                            compute_critic=True)
            status(out, verdict='CPU_PREPARING_FIRST_TRAIN', pid=os.getpid(), spec=first_spec)
            first_prepared, first_wait, first_info = prepare_input(first_cfg, first_spec['offset'], 600)
            write_x(out / 'PREPARATION_PREFLIGHT.json', dict(spec=first_spec, steps=600,
                    scene_digest=BBB.scene_digest(first_prepared), preparation=first_info,
                    preparation_wait_s=first_wait, actor_loaded=False, optimizer_updates=0))
            del first_prepared
            watchdog.assert_healthy()
        write_x(out / 'CUDA_ALLOCATOR.json', configure_cuda_allocator(resources, args.device))
        status(out, verdict='STARTING_DEV', pid=os.getpid(), mode='preflight' if args.preflight else 'training')
        result = run(args, plan, out, tb)
        watchdog.assert_healthy()
        after = kernel_snapshot(out / 'after.kernel.log')
        end_manifest = source_manifest()
        write_x(out / 'SOURCE_AFTER.json', end_manifest)
        if before != after:
            raise RuntimeError('INVALID_HOST: kernel count changed')
        if not SI.source_state()['clean'] or SI.source_state()['sha'] != args.expected_sha or end_manifest != manifest:
            raise RuntimeError('INVALID_SOURCE: source changed')
        result.update(source=state, strict_kernel_before=before, strict_kernel_after=after,
                      watchdog_peak=watchdog.peak, finished_utc=time.time())
        write_x(out / 'UNIT_DONE.json', result)
        status(out, verdict=result['verdict'], pid=os.getpid())
        return 0
    except BaseException as exc:
        after_error = {}
        try:
            error_count = kernel_snapshot(out / 'error_after.kernel.log')
            after_error['kernel_after'] = error_count
            if error_count != before:
                after_error['host_fault'] = True
        except Exception as audit_exc:
            after_error['kernel_error'] = repr(audit_exc)
            after_error['host_fault'] = True
        try:
            error_manifest = source_manifest()
            write_x(out / 'SOURCE_ERROR_AFTER.json', error_manifest)
            after_error['source_manifest_equal'] = error_manifest == manifest
            after_error['source_state'] = SI.source_state()
        except Exception as audit_exc:
            after_error['source_error'] = repr(audit_exc)
        label = str(exc).split(':', 1)[0]
        source_state = after_error.get('source_state', {})
        source_invalid = (after_error.get('source_manifest_equal') is False or 'source_error' in after_error
                          or not source_state.get('clean', False) or source_state.get('sha') != args.expected_sha)
        verdict = ('INVALID_HOST' if after_error.get('host_fault') else 'INVALID_SOURCE' if source_invalid else
                   label if label in ('INVALID_HOST', 'INVALID_EXCLUSIONS', 'INVALID_SOURCE') else 'INCOMPLETE_DEV')
        write_x(out / 'UNIT_ABORT.json', dict(verdict=verdict, error=repr(exc), watchdog_peak=watchdog.peak,
                                            after_error=after_error))
        status(out, verdict=verdict, error=repr(exc), pid=os.getpid())
        raise
    finally:
        watchdog.stop()
        if watchdog.ident is not None:
            watchdog.join(timeout=30)
        if watchdog.sentinel is not None:
            watchdog.sentinel.join(timeout=5)
        ACTIVE_WATCHDOG = None
        ACTIVE_PREPARATION = None
        ACTIVE_PREFETCH_STORE = None
        tb.close()


if __name__ == '__main__':
    raise SystemExit(main())
