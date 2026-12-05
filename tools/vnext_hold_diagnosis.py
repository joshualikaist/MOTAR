#!/usr/bin/env python3
"""Logging-only T/T0 DEV evaluation. Requires a committed run plan and clean source; never trains.

Each invocation writes a fresh exclusive output directory. Use the unit launcher for timeout-k, VM limits,
source freeze and enclosing kernel journals. This driver also uses the existing resource watchdog/receipt.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
from pathlib import Path
import re
import subprocess

import torch

from tools import vnext_student_imitation as SI
from motar_vnext import bench_batched as BBB
from motar_vnext.imitation import hold_diagnostic as HD


def kernel_snapshot(path):
    query = subprocess.run(['journalctl', '-k', '-b', '0', '--no-pager'], check=True,
                           capture_output=True, text=True, timeout=60)
    # Fail closed on an unreadable journal; do not inherit the older driver's return-code-blind query.
    if not query.stdout.strip() or query.stdout.strip() == '-- No entries --':
        raise RuntimeError('kernel journal unavailable')
    with Path(path).open('x') as f:
        f.write(query.stdout)
    return sum(bool(re.search('Machine check|segfault|general protection', line))
               for line in query.stdout.splitlines())


class DiagnosticRequester(SI.make_requester_cls()):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.observation_digest = hashlib.sha256()
        self.label_digest = hashlib.sha256()

    def flush(self):
        # The existing 50-frame flush boundary; all frames, including dead rows, hashed in temporal order.
        for row in self._stage:
            self.observation_digest.update(row['obs'].detach().cpu().contiguous().numpy().tobytes())
            self.label_digest.update(row['action'].detach().cpu().contiguous().numpy().tobytes())
        super().flush()


def result_digest(res, *, include_wall=False):
    """Exact native values, excluding only the two named timing paths unless include_wall=True.

    Target preparation is repeated per process, so target_records.plan_wall_s is also nondeterministic.
    Never use this exclusion for any simulation-time or policy metric.
    """
    h = hashlib.sha256()

    def visit(x, path=()):
        if torch.is_tensor(x):
            h.update(str((str(x.dtype), tuple(x.shape))).encode())
            h.update(x.cpu().contiguous().numpy().tobytes())
        elif isinstance(x, dict):
            for key in sorted(x):
                child = path + (key,)
                if not include_wall and child in (('wall_s',), ('target_records', 'plan_wall_s')):
                    continue
                h.update(str(key).encode()); visit(x[key], child)
        elif isinstance(x, (tuple, list)):
            for v in x:
                visit(v, path)
        else:
            h.update(repr(x).encode())
    visit(res)
    return h.hexdigest()


@torch.no_grad()
def run_cell(seed, bars, n, steps, device, policy, diagnostic, out_dir):
    cfg = SI.bench_cfg(seed, bars, n)
    tc = SI.teacher_cfg(policy)
    SI.check_teacher_binding(tc)
    req = DiagnosticRequester(None, device=device, env_gids=torch.arange(n, device=device), seed=seed,
                              teacher_cfg=tc, flush_every=50, record_stride=20)
    trace = HD.HoldTrace(steps, n) if diagnostic else None
    prep = BBB.prepare_counter_scene(cfg, 0, steps, tape_workers=0)
    res = BBB.run_batch_batched(cfg, device=device, rng='counter', max_steps=steps, requester_hook=req,
                                sync_every=50, route_fail='exclude', prepared=prep, record=True,
                                hold_diagnostic=trace)
    req.flush()
    if req.teacher is None or bool(req.teacher.overflow.any()):
        raise RuntimeError('missing teacher or occupancy overflow')
    table = SI.outcome_table(res)
    if bool((res['outcome'] == SI.OR.NONE).any()):
        raise RuntimeError('incomplete episode outcomes')
    if table['route_fail_excluded'] > .02 * n:
        raise RuntimeError('route failures exceed2%')
    arrays = trace.save(out_dir / ('trace_%d.npz' % bars)) if trace else None
    summary = None if arrays is None else HD.summarize(
        arrays, dataclasses.replace(cfg.outcome_cfg, dt=cfg.dt), res['outcome'].numpy(), res['route_failed'].numpy())
    return dict(seed=seed, bars=bars, n=n, steps=res['steps'], config=dataclasses.asdict(cfg),
                scene_digest=res['scene_digest'], table=table, per_env=SI.per_env(res, list(range(n))),
                result_digest=result_digest(res), observation_digest=req.observation_digest.hexdigest(),
                full_result_digest=result_digest(res, include_wall=True),
                native_field_digests={k: result_digest({k: v}) for k, v in res.items() if k != 'wall_s'},
                full_field_digests={k: result_digest({k: v}, include_wall=True) for k, v in res.items()},
                recorded_wall_times=dict(wall_s=res['wall_s'],
                                         plan_wall_s=res['target_records']['plan_wall_s']),
                label_digest=req.label_digest.hexdigest(), requester=req.summary(), diagnostic=summary,
                trace_sha256=None if arrays is None else SI.sha_file(out_dir / ('trace_%d.npz' % bars)))


def main(argv=None):
    p = argparse.ArgumentParser(__doc__)
    p.add_argument('--out', required=True); p.add_argument('--expected-sha', required=True)
    p.add_argument('--policy', choices=('T', 'T0'), required=True)
    p.add_argument('--diagnostic', action='store_true')
    p.add_argument('--seeds', default='7301:20,7302:205')
    p.add_argument('--n', type=int, default=128); p.add_argument('--steps', type=int, default=600)
    p.add_argument('--device', default='cuda'); p.add_argument('--tb-root', required=True)
    args = p.parse_args(argv)
    st = SI.source_state()
    if not st['clean'] or st['sha'] != args.expected_sha:
        raise RuntimeError('expected committed clean source')
    if args.n < 1 or args.n > 128 or args.steps < 1 or args.steps > 600:
        raise ValueError('diagnostic size outside bounded DEV contract')
    SI.guard_schema(); SI.imports_inside_repo(); SI.determinism(); torch.set_num_threads(1)
    out = Path(args.out); out.mkdir(exist_ok=False)
    kernel_before = kernel_snapshot(out / 'internal_before.kernel.log')
    receipt = SI.Receipt(out, 'eval', args)
    if receipt.k0 != kernel_before:
        raise RuntimeError('kernel snapshot disagreement')
    tb = SI.TB(Path(args.tb_root), out.name)
    wd = SI.Watchdog(out, tb, out.name)
    wd.start()
    try:
        cells = []
        for seed, bars in SI.parse_seeds(args.seeds):
            print('CELL_START policy=%s bars=%d seed=%d diagnostic=%s' %
                  (args.policy, bars, seed, args.diagnostic), flush=True)
            cell = run_cell(seed, bars, args.n, args.steps, args.device, args.policy, args.diagnostic, out)
            cells.append(cell)
            print('CELL_DONE policy=%s bars=%d success=%d n=%d' %
                  (args.policy, bars, cell['table']['success'], cell['table']['n']), flush=True)
        kernel_after = kernel_snapshot(out / 'internal_after.kernel.log')
        if kernel_after != kernel_before:
            raise RuntimeError('kernel fault increase')
        finish = receipt.finish(verdict='DONE', cells=cells, teacher_id=SI.teacher_identity(st['sha'],
                                SI.teacher_cfg(args.policy)), watchdog_peak=wd.peak,
                                strict_kernel_before=kernel_before, strict_kernel_after=kernel_after)
        if not finish['host_valid']:
            raise RuntimeError('internal kernel receipt invalid')
    except BaseException as e:
        if not receipt.path.exists():
            receipt.finish(verdict='ERROR', error=repr(e), watchdog_peak=wd.peak)
        raise
    finally:
        wd.stop(); wd.join(timeout=10); tb.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
