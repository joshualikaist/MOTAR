"""search_v1 G0 data collection (preregistration docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md).

cwd = PYTHONPATH = the MOTAR-vnext worktree; argv[1] = expected clean HEAD SHA (argv[1] == 'SMOKE' runs one 32-env,
60-step cell per arm into a scratch folder, without the clean-tree check; smoke output is never evidence).

Arms on the k24 validation cells 0-3 (seeds 142001/142002, 170/205 bars, 128 envs), rule set C ON (repository flags
final_clip_grace_frames=5, final_exit_keepout_ramp_s=3.0, target_escape_priority, target_escape_known_first):
  POLICY  - k24 PPO actor, deterministic (the port-check ON configuration);
  PLANNER - planner A motion (pipe.motion_a, the scripted teacher search), same D/F layer;
  SPIN    - v = 0, yaw rate = +AC.YAW_RATE_MAX (known-bad search control), same D/F layer.
The requester still runs the actor in every arm (deterministic, no RNG); PLANNER and SPIN replace its command.

Recorder (read-only): DeterministicPresenceBelief.update is wrapped in this process to copy the PRE-update belief
probability and the seen mask of each step (the same tensors pipeline.step uses for mass_ruled_out); the requester
then reads the GT target position from the bench's sim dict and stores per-step, per-env scalars (G0_REC.npz).
Nothing is written back to any pipeline, belief, scene or RNG state. POLICY per_env must equal the port check's ON
cells (recorder parity), else VOID.
"""
import dataclasses, hashlib, json, sys, time
from pathlib import Path
import numpy as np
import torch

ROOT = Path('/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext')
BASE = Path('/home/fair/motar_tmp/vnext_search_v1_g0_20261208')
PORT = Path('/home/fair/motar_tmp/vnext_watch_k24_rule_port_20261208')
RUN = Path('/home/fair/motar_tmp/vnext_watch_train_20261208/run_r2')
K24 = dict(path=str(RUN / 'W/update_k24_W_state.pth'),
           sha256='79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972')
ACTOR_DIGEST = '34e306fac7cc79e70b5aa7a29d754dafe087f048e0e6864ce0ddcb33b8416b27'
DEVICE = 'cuda:0'
PLANNER_ON = dict(final_clip_grace_frames=5, final_exit_keepout_ramp_s=3.0)
FILTER_ON = dict(target_escape_priority=True, target_escape_known_first=True)
ARMS = ('POLICY', 'PLANNER', 'SPIN')
LOCAL_R_M = 1.5
TELEMETRY_KEYS = ('alive', 'valid_alive', 'native_done', 'outcome', 'mode', 'detected', 'd_scan', 'reason',
                  'contact', 'judge_sighted', 'judge_visible', 'judge_distance', 'judge_watching',
                  'command_applied', 'prior_route_excluded')
REC_KEYS = ('alive', 'det_valid', 'mass_ruled_out', 'hazard_pre', 'gt_in_grid', 'p_gt', 'mass_above_gt',
            'mass_local', 'n_local', 'n_region', 'seen_gt', 'seen_cells', 'entropy', 'dist_xy', 'p_x', 'p_y',
            'tgt_x', 'tgt_y', 'yaw', 'cell_err_m')

from tools import vnext_watch_train as WT
from tools import vnext_reward_contrast as RC
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD
from tools import vnext_scene_preparation as PREP
from motar_vnext import gpu_port as GP
from motar_vnext.imitation import actions as AC


class Recorder:
    def __init__(self):
        self.pre, self.rows, self.updates = None, [], 0

    def reset(self):
        self.pre, self.rows, self.updates = None, [], 0


REC = Recorder()
_ORIG_UPDATE = GP.DeterministicPresenceBelief.update


def _recording_update(self, seen, detected, dt, occluder=None):
    # Copies only; the original update runs unchanged on the same arguments.
    REC.pre = (self, self.prob().detach().clone(), seen.detach().clone())
    REC.updates += 1
    return _ORIG_UPDATE(self, seen, detected, dt, occluder=occluder)


GP.DeterministicPresenceBelief.update = _recording_update


@torch.no_grad()
def record(step, out, pipe, sim):
    if REC.pre is None:
        raise RuntimeError('RECORDER: no belief update captured before requester call at step %d' % step)
    bel, pre, seen = REC.pre
    REC.pre = None
    if bel is not pipe.belief:
        raise RuntimeError('RECORDER: captured update is not the pipeline belief')
    if not torch.equal(sim['p_est'], sim['p_true']):
        raise RuntimeError('RECORDER: estimated and true position differ (drift on); belief frame != world frame')
    n, c, h = bel.n, bel.cfg.cell_m, bel.cfg.half_extent_m
    tp = sim['target_p'][:, :2].float()
    ci = torch.floor((tp[:, 0] + h) / c).long()
    cj = torch.floor((tp[:, 1] + h) / c).long()
    gin = (ci >= 0) & (ci < n) & (cj >= 0) & (cj < n)
    idx = ci.clamp(0, n - 1) * n + cj.clamp(0, n - 1)
    cell_err = (bel.centres[idx, :2] - tp).abs().max(-1).values           # <= c/2 for in-grid targets
    p_gt = pre.gather(1, idx[:, None])[:, 0]
    above = (pre * (pre > p_gt[:, None])).sum(-1)
    loc = (bel.centres[None, :, :2] - tp[:, None, :]).norm(dim=-1) <= LOCAL_R_M
    region = bel.region
    seenf = seen.float()
    p = sim['p_true']
    row = dict(alive=sim['alive'].float(), det_valid=out.det_valid.float(),
               mass_ruled_out=out.mass_ruled_out.float(),
               hazard_pre=float(bel.cfg.p_detect) * (pre * seenf).sum(-1),
               gt_in_grid=gin.float(), p_gt=p_gt, mass_above_gt=above,
               mass_local=(pre * loc.float()).sum(-1), n_local=(loc & region).sum(-1).float(),
               n_region=region.sum(-1).float(), seen_gt=seenf.gather(1, idx[:, None])[:, 0],
               seen_cells=seenf.sum(-1), entropy=-(pre * torch.log(pre.clamp_min(1e-30))).sum(-1),
               dist_xy=(p[:, :2] - tp).norm(dim=-1), p_x=p[:, 0], p_y=p[:, 1], tgt_x=tp[:, 0], tgt_y=tp[:, 1],
               yaw=sim['yaw_true'].float(), cell_err_m=cell_err)
    REC.rows.append(torch.stack([row[k].float() for k in REC_KEYS], -1).cpu())


ARM = {'name': None}


class G0Requester(SRD.PPORequester):
    @torch.no_grad()
    def __call__(self, step, out, pipe, sim):
        request = super().__call__(step, out, pipe, sim)       # actor runs in every arm (deterministic)
        record(step, out, pipe, sim)
        if ARM['name'] == 'POLICY':
            return request
        if ARM['name'] == 'PLANNER':
            return pipe.motion_a(out, search_yaw_hold=False)
        if ARM['name'] == 'SPIN':
            v, w = request
            return torch.zeros_like(v), torch.full_like(w, float(AC.YAW_RATE_MAX))
        raise RuntimeError('unknown arm %r' % ARM['name'])


def per_env(path):
    return json.loads(Path(path).read_text())['per_env']


def ndiff(a, b):
    keys = sorted(set(a) | set(b))
    return {k: sum(x != y for x, y in zip(a.get(k) or [], b.get(k) or [])) + abs(len(a.get(k) or []) - len(b.get(k) or []))
            for k in keys}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    smoke = sys.argv[1] == 'SMOKE'
    source = SI.source_state()
    if not smoke and (not source['clean'] or source['sha'] != sys.argv[1]):
        raise RuntimeError('clean expected source required: %r' % source)
    out_dir = BASE / ('smoke_%d' % int(time.time()) if smoke else 'run')
    out_dir.mkdir(parents=True, exist_ok=False)
    plan = WT.check_plan(WT.plan_for_mode(WT.canonical_plan(), False), False)
    SI.guard_schema(); SI.imports_inside_repo(); SI.determinism()
    torch.set_num_threads(1)
    res = plan['resources']
    RC.configure_resources(res)
    store = PREP.PreparedSceneStore(ROOT, out_dir, timeout_s=res['preparation_timeout_s'],
        tape_workers=res['tape_workers'], tape_chunk_size=res['tape_chunk_size'],
        cpu_cores=tuple(res['preparation_cpu_cores']), progress=res['prepare_progress'],
        vm_limit_gib=res['preparation_vm_gib'], geometry_cache_entries=res['geometry_cache_entries'],
        native_segment_certificate=res['native_segment_certificate'])
    SRD.ACTIVE_PREFETCH_STORE = SRD.ACTIVE_PREPARATION = store
    allocator = SRD.configure_cuda_allocator(res, DEVICE)
    updater = WT.new_updater(plan, DEVICE)
    meta = RC.load_full(updater, K24)
    digest = RC.tensor_digest(updater.actor.state_dict())
    if digest != ACTOR_DIGEST:
        raise RuntimeError('actor digest mismatch %s' % digest)
    backend = WT.NativeBackend(plan, out_dir, DEVICE, plan['schedule']['steps'])
    orig_bench_cfg, orig_req = SI.bench_cfg, SRD.PPORequester

    def bench_cfg(*a, **kw):
        cfg = orig_bench_cfg(*a, **kw)
        return dataclasses.replace(cfg, filter_cfg=dataclasses.replace(cfg.filter_cfg, **FILTER_ON))
    SI.bench_cfg = bench_cfg
    SRD.PPORequester = G0Requester
    pcfg = dataclasses.replace(WT.planner_config(plan), **PLANNER_ON)
    specs = plan['population']['validation']
    cells = [0] if smoke else [0, 1, 2, 3]
    summary = dict(source=source, smoke=smoke, meta=meta, actor_digest=digest, allocator=allocator,
                   planner_on=PLANNER_ON, filter_on=FILTER_ON, spin_yaw_rate=float(AC.YAW_RATE_MAX),
                   local_r_m=LOCAL_R_M, rec_keys=list(REC_KEYS), cells=[])
    try:
        for arm in ARMS:
            ARM['name'] = arm
            cdir = out_dir / ('cells_' + arm)
            cdir.mkdir(exist_ok=False)
            for i in cells:
                spec = dict(specs[i])
                steps = backend.steps
                if smoke:
                    spec['n'], steps = 32, 60
                started = time.monotonic()
                prepared, wait, info = (None, 0.0, None) if smoke else backend.scene(spec)
                tag = '%s_%d' % (arm, i)
                REC.reset()
                record_, _, _, _ = SRD.cell(updater, spec, DEVICE, cdir, tag, stochastic=False, steps=steps,
                                            prepared=prepared, preparation_wait=wait, preparation_info=info,
                                            timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S,
                                            reward_cfg=WT.reward_config(plan), outcome_cfg=WT.outcome_config(plan),
                                            planner_cfg=pcfg, telemetry_keys=TELEMETRY_KEYS,
                                            kernel_log=RC.compact_kernel_log)
                rec = torch.stack(REC.rows).numpy()                       # [T, N, K]
                rec_path = cdir / tag / 'G0_REC.npz'
                np.savez(rec_path, rec=rec, keys=np.array(REC_KEYS))
                cell = dict(tag=tag, arm=arm, spec=spec, steps=steps, rec_shape=list(rec.shape),
                            belief_updates=REC.updates, rec_sha256=sha256(rec_path),
                            result_sha256=sha256(cdir / tag / 'RESULT.json'),
                            telemetry_sha256=sha256(cdir / tag / 'telemetry.npz'),
                            scene_digest=record_['scene_digest'], wall_s=time.monotonic() - started,
                            table=record_['table'])
                if arm == 'POLICY' and not smoke:
                    ref = PORT / 'cells_ON' / ('ON_%d' % i) / 'RESULT.json'
                    nd = ndiff(per_env(cdir / tag / 'RESULT.json'), per_env(ref))
                    obs_ref = json.loads(ref.read_text()).get('observation_digest')
                    obs_new = json.loads((cdir / tag / 'RESULT.json').read_text()).get('observation_digest')
                    cell.update(parity_reference=str(ref), parity_per_env_equal=not any(nd.values()),
                                parity_n_diff={k: v for k, v in nd.items() if v},
                                parity_observation_digest_equal=obs_new == obs_ref)
                summary['cells'].append(cell)
                (out_dir / 'G0_RUN_SUMMARY.json').write_text(json.dumps(summary, indent=1, default=str))
                print(json.dumps({k: cell.get(k) for k in ('tag', 'rec_shape', 'belief_updates', 'parity_per_env_equal',
                                                            'parity_observation_digest_equal', 'wall_s')}), flush=True)
                if arm == 'POLICY' and not smoke and not (cell['parity_per_env_equal']
                                                          and cell['parity_observation_digest_equal']):
                    raise RuntimeError('RECORDER_PARITY_FAILED %s' % tag)
    finally:
        SI.bench_cfg, SRD.PPORequester = orig_bench_cfg, orig_req
    print('DONE', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
