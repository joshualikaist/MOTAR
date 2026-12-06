"""Owned, bounded CPU scene preparation for the success-replay DEV runner.

No Tensor/Queue IPC: a spawned process writes a hashed, atomic cache entry and
returns only a small JSON receipt. Each coordinator owns its own process group,
including native tape workers; cancellation never waits for an executor to exit.
The cache is simulation input only, never rollout experience or policy output.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback
import uuid


FORMAT = 'vnext-prepared-scene-v1'


def _json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _write_atomic(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.partial.' + str(os.getpid()))
    with temporary.open('xb') as stream:
        stream.write(_json_bytes(value) + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(str(temporary), str(path))


def _active_group_members(group):
    """Linux process group inventory; zombies cannot execute preparation work."""
    members = []
    for stat in Path('/proc').glob('[0-9]*/stat'):
        try:
            content = stat.read_text()
            fields = content[content.rfind(')') + 2:].split()
            if int(fields[2]) == group and fields[0] != 'Z':
                members.append(int(stat.parent.name))
        except (FileNotFoundError, ProcessLookupError):
            pass
    return members


def _process_identity(pid):
    try:
        value = Path('/proc/%d/stat' % pid).read_text()
        fields = value[value.rfind(')') + 2:].split()
        return dict(pid=pid, start=fields[19], state=fields[0])
    except (FileNotFoundError, ProcessLookupError):
        return None


def _same_live_process(identity):
    current = _process_identity(identity['pid'])
    return current is not None and current['start'] == identity['start'] and current['state'] != 'Z'


def _write_once(path, value):
    try:
        with Path(path).open('xb') as stream:
            stream.write(_json_bytes(value) + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        pass


def _guardian_main(request_path):
    """Independent stdlib-only supervisor: also works after driver os._exit()."""
    request = json.loads(Path(request_path).read_text())
    job = Path(request_path).parent
    owner, parent = request['owner'], request['parent']
    group_owned = False
    _write_atomic(job / 'GUARD_READY.json', dict(process=_process_identity(os.getpid()),
                  pgid=os.getpgrp(), owner=owner, parent=parent, deadline=request['deadline']))
    while True:
        try:
            group_owned |= os.getpgid(owner['pid']) == owner['pid']
        except ProcessLookupError:
            pass
        marker = job / 'START.json'
        if marker.exists():
            saved = json.loads(marker.read_text())
            group_owned |= saved.get('pid') == owner['pid'] and saved.get('pgid') == owner['pid']
        owner_live = _same_live_process(owner)
        active = _active_group_members(owner['pid']) if group_owned else ([owner['pid']] if owner_live else [])
        if not owner_live and not active:
            _write_once(job / 'GUARD_DONE.json', dict(reason='OWNER_AND_DESCENDANTS_ENDED', finished=time.time()))
            return 0
        reason = ('PARENT_GONE' if not _same_live_process(parent) else
                  'CPU_PREPARATION_TIMEOUT' if time.monotonic() >= request['deadline'] else
                  'OWNER_DIED_WITH_ACTIVE_DESCENDANTS' if not owner_live else None)
        if reason:
            receipt = dict(reason=reason, owner=owner, parent=parent, group_owned=group_owned,
                           elapsed_s=time.monotonic()-request['started'], timeout_s=request['timeout_s'],
                           active_before=active, finished=time.time())
            _write_once(job / 'GUARD_ABORT.json', receipt)
            if reason == 'CPU_PREPARATION_TIMEOUT':
                _write_once(job / 'TIMEOUT.json', dict(receipt, verdict='INCOMPLETE_DEV', stage='CPU_PREPARATION'))
            for sig, grace in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 2.0)):
                if not active:
                    break
                try:
                    if group_owned:
                        os.killpg(owner['pid'], sig)
                    elif _same_live_process(owner):
                        os.kill(owner['pid'], sig)
                except ProcessLookupError:
                    pass
                until = time.monotonic() + grace
                while time.monotonic() < until:
                    active = _active_group_members(owner['pid']) if group_owned else (
                        [owner['pid']] if _same_live_process(owner) else [])
                    if not active:
                        break
                    time.sleep(.05)
            _write_once(job / 'GUARD_CLEANUP.json', dict(receipt, active_after=active))
            return 1 if active else 0
        time.sleep(.1)


def source_identity(root):
    """Bind every tracked Python file plus HEAD, not just the caller module."""
    root = Path(root).resolve()
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=str(root)).split(b'\0')
    hashes = {}
    for raw in names:
        if not raw or not raw.endswith(b'.py'):
            continue
        name = os.fsdecode(raw)
        path = root / name
        if path.is_symlink():
            hashes[name] = dict(link=os.readlink(path), target_sha256=_sha(path) if path.is_file() else 'UNAVAILABLE')
        elif path.is_file():
            hashes[name] = _sha(path)
        else:
            raise RuntimeError('source identity Python file unavailable: ' + name)
    if not hashes:
        raise RuntimeError('source identity requires tracked Python files')
    return dict(head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=str(root), text=True).strip(),
                tracked_python_sha256=hashlib.sha256(_json_bytes(hashes)).hexdigest())


def preparation_identity(cfg, offset, steps, source, tape_workers=0, tape_chunk_size=None, geometry_cache_entries=0,
                         native_segment_certificate=False):
    # JSON round-trip makes tuple/list normalisation identical in memory and
    # after loading the manifest; no numeric value is changed.
    return json.loads(_json_bytes(dict(format=FORMAT, config=dataclasses.asdict(cfg), env_offset=int(offset),
                env_gids=list(range(int(offset), int(offset) + cfg.num_envs)),
                steps=int(steps), source=source, tape_workers=int(tape_workers),
                tape_chunk_size=tape_chunk_size, geometry_cache_entries=geometry_cache_entries,
                native_segment_certificate=native_segment_certificate)))


def identity_key(identity):
    return hashlib.sha256(_json_bytes(identity)).hexdigest()


def validate_prepared(prepared, cfg, offset, steps):
    """Reject malformed cache payloads before they reach the native simulator."""
    import torch
    n, bars = cfg.num_envs, cfg.num_bars + cfg.moving_obstacles
    if (prepared['num_envs'] != n or prepared['seed'] != cfg.seed
            or prepared['env_offset'] != offset or prepared['steps'] != steps):
        raise ValueError('prepared scene does not match exact cell identity')
    scene = prepared['scene']
    shapes = [(scene.bar_xy, (n, bars, 2)), (scene.bar_r, (n, bars)), (scene.bar_h, (n, bars)),
              (scene.target_p, (n, 3)), (scene.target_half, (n, 3)),
              (prepared['phase'], (n, 2)), (prepared['yaw0'], (n,)),
              (prepared['start_occluded'], (n,)), (prepared['start_outfov'], (n,))]
    tape = prepared['tape']
    if cfg.target_motion == 'route':
        if not isinstance(tape, (list, tuple)) or len(tape) != 3:
            raise ValueError('prepared route tape missing')
        shapes += [(tape[0], (steps + 1, n, 3)), (tape[1], (steps + 1, n, 3)), (tape[2], (n,))]
        if tape[2].dtype != torch.long or bool(((tape[2] < 0) | (tape[2] > steps + 1)).any()):
            raise ValueError('prepared route failure mask invalid')
    elif tape is not None:
        raise ValueError('static scene unexpectedly contains a target tape')
    if cfg.moving_obstacles:
        dyn = prepared['dynobs']
        shapes += [(dyn['centre'], (n, cfg.moving_obstacles, 2)),
                   (dyn['phase'], (n, cfg.moving_obstacles)), (dyn['half'], (n, cfg.moving_obstacles, 2))]
    elif prepared['dynobs'] is not None:
        raise ValueError('unexpected moving obstacles')
    for tensor, shape in shapes:
        if not isinstance(tensor, torch.Tensor) or tensor.device.type != 'cpu' or tuple(tensor.shape) != shape:
            raise ValueError('prepared CPU tensor shape mismatch: ' + repr(shape))
        if tensor.is_floating_point() and not bool(torch.isfinite(tensor).all()):
            raise ValueError('nonfinite prepared CPU tensor')
    if not math.isfinite(float(prepared['t_sup'])):
        raise ValueError('nonfinite target support')


def load_cached(entry, identity, cfg):
    import torch
    from motar_vnext import bench_batched as BBB
    entry = Path(entry)
    manifest = json.loads((entry / 'MANIFEST.json').read_text())
    if manifest['identity'] != identity or manifest['key'] != identity_key(identity):
        raise ValueError('prepared scene cache identity mismatch')
    payload = entry / 'prepared.pth'
    if manifest['bytes'] != payload.stat().st_size or manifest['sha256'] != _sha(payload):
        raise ValueError('prepared scene cache content hash mismatch')
    if identity['native_segment_certificate']:
        from motar_vnext import segment_certificate as SC
        # SC.load revalidates the external shared library and its sidecar even
        # when this process has already loaded it. A changed compiler artifact
        # must not silently inherit a previously prepared scene's provenance.
        artifact = json.loads(_json_bytes(SC.load(entry.parent.parent / 'certificate_kernel').artifact))
        if not artifact or artifact != manifest.get('native_certificate'):
            raise ValueError('prepared scene cache native certificate artifact mismatch')
    prepared = torch.load(str(payload), map_location='cpu')
    validate_prepared(prepared, cfg, identity['env_offset'], identity['steps'])
    if BBB.scene_digest(prepared) != manifest['scene_digest']:
        raise ValueError('prepared scene cache scene digest mismatch')
    return prepared, manifest


def _prepare_worker(job_dir, cache_dir, identity, cfg, cpu_cores, progress, vm_limit_gib):
    job = Path(job_dir)
    try:
        os.setsid()
        os.environ['CUDA_VISIBLE_DEVICES'] = ''
        for key in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
            os.environ[key] = '1'
        os.sched_setaffinity(0, set(cpu_cores))
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        requested = int(vm_limit_gib * 2**30)
        # Retain any tighter inherited limit; spawned route workers inherit it.
        resource.setrlimit(resource.RLIMIT_AS, (min(requested, soft) if soft != resource.RLIM_INFINITY else requested,
                                               hard))
        _write_atomic(job / 'START.json', dict(pid=os.getpid(), pgid=os.getpgrp(),
                      affinity=sorted(os.sched_getaffinity(0)), cuda_visible_devices='',
                      vm_limit_bytes=resource.getrlimit(resource.RLIMIT_AS)[0],
                      process=_process_identity(os.getpid()), started=time.time()))
        import torch
        from motar_vnext import bench_batched as BBB
        torch.set_num_threads(1)
        started = time.monotonic()
        native_artifact = None
        if identity['native_segment_certificate']:
            from motar_vnext import segment_certificate as SC
            native_artifact = json.loads(_json_bytes(
                SC.load(Path(cache_dir).parent / 'certificate_kernel').artifact))
            if not native_artifact:
                raise ValueError('native certificate artifact unavailable')
        entry = Path(cache_dir) / identity_key(identity)
        cache_hit = entry.exists()
        if cache_hit:
            prepared, manifest = load_cached(entry, identity, cfg)
        else:
            estimated_bytes = cfg.num_envs * ((identity['steps'] + 1) * 24 + cfg.num_bars * 16) + 10_000_000
            if shutil.disk_usage(cache_dir).free < 2_000_000_000 + estimated_bytes:
                raise RuntimeError('prepared scene cache disk reserve below2GB')
            kwargs = dict(tape_workers=identity['tape_workers'])
            if identity['tape_chunk_size'] is not None:
                kwargs['tape_chunk_size'] = identity['tape_chunk_size']
            if identity['geometry_cache_entries']:
                kwargs['geometry_cache_entries'] = identity['geometry_cache_entries']
            if identity['native_segment_certificate']:
                kwargs['native_certificate_dir'] = str(Path(cache_dir).parent / 'certificate_kernel')
            if progress:
                kwargs['tape_progress_dir'] = str(job / 'tape_progress')
            _write_atomic(job / 'CURRENT.json', dict(stage='PREPARING_NATIVE_SCENE', pid=os.getpid(),
                          seed=cfg.seed, n=cfg.num_envs, bars=cfg.num_bars, started=time.time()))
            prepared = BBB.prepare_counter_scene(cfg, identity['env_offset'], identity['steps'], **kwargs)
            validate_prepared(prepared, cfg, identity['env_offset'], identity['steps'])
            temporary = job / 'cache_entry'
            temporary.mkdir(exist_ok=False)
            payload = temporary / 'prepared.pth'
            with payload.open('xb') as stream:
                torch.save(prepared, stream)
                stream.flush()
                os.fsync(stream.fileno())
            manifest = dict(identity=identity, key=identity_key(identity), sha256=_sha(payload),
                            bytes=payload.stat().st_size, scene_digest=BBB.scene_digest(prepared),
                            native_certificate=native_artifact,
                            native_prepare_s=time.monotonic() - started, created=time.time())
            _write_atomic(temporary / 'MANIFEST.json', manifest)
            # A complete directory is the commit point. Partial preparations are
            # retained under their unique job, never treated as usable cache.
            os.rename(str(temporary), str(entry))
        _write_atomic(job / 'RESULT.json', dict(entry=str(entry), key=identity_key(identity),
                      cache_hit=cache_hit, prepare_s=time.monotonic() - started,
                      native_prepare_s=manifest['native_prepare_s'], worker_pid=os.getpid(),
                      native_certificate=manifest.get('native_certificate'),
                      worker_affinity=sorted(os.sched_getaffinity(0)), cuda_visible_devices='',
                      finished_monotonic=time.monotonic()))
    except BaseException as exc:
        _write_atomic(job / 'ERROR.json', dict(error=repr(exc), traceback=traceback.format_exc(), pid=os.getpid()))
        raise


class ScenePreparation:
    """One explicitly owned spawn process with a hard cleanup bound."""
    def __init__(self, cfg, offset, steps, *, cache_dir, job_dir, source, timeout_s=1800,
                 tape_workers=0, tape_chunk_size=None, cpu_cores=(12, 13, 14, 15), progress=False,
                 vm_limit_gib=8, geometry_cache_entries=0, native_segment_certificate=False):
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError('preparation timeout must be positive and finite')
        if not cpu_cores or any(c in (4, 5) for c in cpu_cores):
            raise ValueError('preparation affinity cannot use prohibited cores4/5')
        if type(tape_workers) is not int or not 0 <= tape_workers <= 4:
            raise ValueError('tape_workers must be an integer0..4')
        if tape_chunk_size is not None and (type(tape_chunk_size) is not int or tape_chunk_size < 1):
            raise ValueError('tape_chunk_size must be positive integer or None')
        if not math.isfinite(vm_limit_gib) or vm_limit_gib <= 0:
            raise ValueError('preparation VM limit must be positive finite GiB')
        if type(geometry_cache_entries) is not int or geometry_cache_entries < 0:
            raise ValueError('geometry_cache_entries must be nonnegative integer')
        if type(native_segment_certificate) is not bool:
            raise ValueError('native_segment_certificate must be boolean')
        self.cfg, self.offset, self.steps = cfg, offset, steps
        self.timeout_s, self.cpu_cores = float(timeout_s), tuple(cpu_cores)
        self.progress = progress
        self.vm_limit_gib = vm_limit_gib
        self.cache_dir, self.job_dir = Path(cache_dir), Path(job_dir)
        self.identity = preparation_identity(cfg, offset, steps, source, tape_workers, tape_chunk_size,
                                             geometry_cache_entries, native_segment_certificate)
        self.process, self.started, self.guardian = None, None, None

    def start(self):
        if self.process is not None:
            raise RuntimeError('preparation already started')
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.job_dir.mkdir(parents=True, exist_ok=False)
        _write_atomic(self.job_dir / 'REQUEST.json', self.identity)
        self.process = mp.get_context('spawn').Process(target=_prepare_worker, args=(
            str(self.job_dir), str(self.cache_dir), self.identity, self.cfg, self.cpu_cores, self.progress,
            self.vm_limit_gib))
        self.started = time.monotonic()
        self.process.start()
        # The guardian starts in the parent immediately after spawn. Therefore
        # it covers bootstrap imports as well as native preparation, independently
        # of when the GPU consumer next calls take(). It has no Torch dependency.
        try:
            owner = _process_identity(self.process.pid)
            parent = _process_identity(os.getpid())
            if owner is None or parent is None:
                raise RuntimeError('INCOMPLETE_DEV: preparation process identity unavailable')
            _write_atomic(self.job_dir / 'GUARD_REQUEST.json', dict(owner=owner, parent=parent,
                          timeout_s=self.timeout_s, started=self.started, deadline=self.started+self.timeout_s))
            with (self.job_dir / 'GUARD.log').open('xb') as log:
                self.guardian = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()),
                    '--guardian', str(self.job_dir / 'GUARD_REQUEST.json')],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            deadline = time.monotonic()+5
            while not (self.job_dir / 'GUARD_READY.json').is_file():
                if self.guardian.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('INCOMPLETE_DEV: CPU preparation guardian startup failed')
                time.sleep(.02)
        except BaseException:
            self.close()
            raise
        return self

    def close(self):
        process = self.process
        if process is None:
            return
        # setsid is executed before native work starts. Only this exact child's
        # process group can receive a group signal; never the caller's group.
        pid = process.pid
        group_owned = False
        try:
            group_owned = os.getpgid(pid) == pid
        except ProcessLookupError:
            start = self.job_dir / 'START.json'
            if start.is_file():
                saved = json.loads(start.read_text())
                group_owned = saved.get('pid') == pid and saved.get('pgid') == pid
        for sig, grace in ((signal.SIGTERM, 5.0), (signal.SIGKILL, 2.0)):
            if group_owned and not _active_group_members(pid):
                break
            try:
                if group_owned:
                    os.killpg(pid, sig)
                elif process.is_alive():
                    os.kill(pid, sig)
            except ProcessLookupError:
                pass
            process.join(timeout=grace)
            # Even after the leader exits, KILL the owned group to reap native
            # tape workers whose executor was interrupted during shutdown.
            if not group_owned and not process.is_alive():
                break
        # A coordinator can die first while one of its native grandchildren is
        # still unwinding. Poll only our own group, with a separate finite bound.
        remaining = _active_group_members(pid) if group_owned else ([pid] if process.is_alive() else [])
        deadline = time.monotonic() + 2.0
        while remaining and time.monotonic() < deadline:
            time.sleep(.02)
            remaining = _active_group_members(pid) if group_owned else ([pid] if process.is_alive() else [])
        if process.is_alive():
            raise RuntimeError('INCOMPLETE_DEV: owned CPU preparation survived bounded SIGKILL')
        _write_atomic(self.job_dir / 'CLEANUP.json', dict(pid=pid, group_owned=group_owned,
                      exitcode=process.exitcode, parent_reaped=True, active_group_members=remaining,
                      finished=time.time()))
        self.process = None
        if self.guardian is not None:
            try:
                self.guardian.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.guardian.terminate()
                try:
                    self.guardian.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.guardian.kill()
                    self.guardian.wait(timeout=2)
            self.guardian = None
        if remaining:
            raise RuntimeError('INCOMPLETE_DEV: owned CPU descendants survived bounded SIGKILL')

    def take(self):
        if self.process is None or self.started is None:
            raise RuntimeError('preparation not started')
        wait_started = time.monotonic()
        try:
            while self.process.is_alive():
                remaining = self.timeout_s - (time.monotonic() - self.started)
                if remaining <= 0:
                    _write_once(self.job_dir / 'TIMEOUT.json', dict(verdict='INCOMPLETE_DEV',
                                  timeout_s=self.timeout_s, elapsed_s=time.monotonic()-self.started,
                                  pid=self.process.pid, stage='CPU_PREPARATION'))
                    raise TimeoutError('INCOMPLETE_DEV: CPU preparation timeout; progress=' + str(self.job_dir))
                self.process.join(timeout=min(.25, remaining))
            if self.process.exitcode != 0:
                if (self.job_dir / 'TIMEOUT.json').exists():
                    raise TimeoutError('INCOMPLETE_DEV: CPU preparation guardian timeout; evidence=' + str(self.job_dir))
                raise RuntimeError('INCOMPLETE_DEV: CPU preparation worker failed; evidence=' + str(self.job_dir))
            result = json.loads((self.job_dir / 'RESULT.json').read_text())
            worker_elapsed = result['finished_monotonic'] - self.started
            if not math.isfinite(worker_elapsed) or worker_elapsed < 0 or worker_elapsed > self.timeout_s:
                raise TimeoutError('INCOMPLETE_DEV: CPU preparation completed outside its preparation budget')
            expected_entry = self.cache_dir / identity_key(self.identity)
            if result['entry'] != str(expected_entry) or result['key'] != identity_key(self.identity):
                raise ValueError('preparation worker returned unexpected cache reference')
            load_started = time.monotonic()
            prepared, manifest = load_cached(expected_entry, self.identity, self.cfg)
            phase_elapsed = worker_elapsed + time.monotonic()-load_started
            if phase_elapsed > self.timeout_s:
                raise TimeoutError('INCOMPLETE_DEV: CPU preparation/load exceeded preparation timeout')
            result.update(preparation_total_s=phase_elapsed,
                          prefetch_idle_s=max(0., load_started-result['finished_monotonic']),
                          cache_sha256=manifest['sha256'], job_dir=str(self.job_dir),
                          cache_identity=self.identity)
            return prepared, time.monotonic()-wait_started, result
        finally:
            self.close()


class PreparedSceneStore:
    """Shared exact-input cache; each request still has its own process receipt."""
    def __init__(self, root, output, *, timeout_s=1800, tape_workers=0, tape_chunk_size=None,
                 cpu_cores=(12, 13, 14, 15), progress=False, vm_limit_gib=8, geometry_cache_entries=0,
                 native_segment_certificate=False):
        self.output = Path(output)
        self.source = source_identity(root)
        self.options = dict(timeout_s=timeout_s, tape_workers=tape_workers,
                            tape_chunk_size=tape_chunk_size, cpu_cores=cpu_cores, progress=progress,
                            vm_limit_gib=vm_limit_gib, geometry_cache_entries=geometry_cache_entries,
                            native_segment_certificate=native_segment_certificate)

    def request(self, cfg, offset, steps):
        return ScenePreparation(cfg, offset, steps, cache_dir=self.output / 'prepared_scenes',
                                job_dir=self.output / 'preparation_jobs' / uuid.uuid4().hex,
                                source=self.source, **self.options).start()

    def prepare(self, cfg, offset, steps):
        return self.request(cfg, offset, steps).take()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--guardian':
        raise SystemExit(_guardian_main(sys.argv[2]))
    raise SystemExit('This module is used by the DEV runner; only --guardian is a standalone mode.')
