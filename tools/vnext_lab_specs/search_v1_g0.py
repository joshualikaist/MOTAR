"""search_v1 gate G0 data collection (first run by docs/evidence/vnext_search_v1_g0_2026-12-08/run_g0.py, under the
preregistration docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md; that record is unchanged).

Arms on k24 validation cells 0-3 with rule set C. The actor runs in every arm; PLANNER and SPIN replace its command.
  POLICY:  the k24 actor (must equal the port check's ON cells, the G0 recorder parity check);
  PLANNER: planner A motion (the scripted teacher search), same mode and filter layers;
  SPIN:    v = 0, yaw rate = +YAW_RATE_MAX (known-bad search control).
BeliefRecorder copies the PRE-update belief probability and seen mask of each step and stores per-step, per-env
scalars in G0_REC.npz; nothing is written back.
"""

from tools.vnext_lab import Arm, Experiment, Recorder, sha256
from tools.vnext_lab_specs import K24_ACTOR, PORT_ON, RULE_C_FILTER, RULE_C_PLANNER

CELLS = (0, 1, 2, 3)
LOCAL_R_M = 1.5
TELEMETRY_KEYS = ('alive', 'valid_alive', 'native_done', 'outcome', 'mode', 'detected', 'd_scan', 'reason',
                  'contact', 'judge_sighted', 'judge_visible', 'judge_distance', 'judge_watching',
                  'command_applied', 'prior_route_excluded')
REC_KEYS = ('alive', 'det_valid', 'mass_ruled_out', 'hazard_pre', 'gt_in_grid', 'p_gt', 'mass_above_gt',
            'mass_local', 'n_local', 'n_region', 'seen_gt', 'seen_cells', 'entropy', 'dist_xy', 'p_x', 'p_y',
            'tgt_x', 'tgt_y', 'yaw', 'cell_err_m')


class BeliefRecorder(Recorder):
    name = "g0_belief"

    def install(self):
        from motar_vnext import gpu_port as GP
        self._cls, self._orig = GP.DeterministicPresenceBelief, GP.DeterministicPresenceBelief.update
        self.pre, self.rows, self.updates = None, [], 0
        orig, rec = self._orig, self

        def recording_update(belief, seen, detected, dt, occluder=None):
            # Copies only; the original update runs unchanged on the same arguments.
            rec.pre = (belief, belief.prob().detach().clone(), seen.detach().clone())
            rec.updates += 1
            return orig(belief, seen, detected, dt, occluder=occluder)
        self._cls.update = recording_update

    def uninstall(self):
        self._cls.update = self._orig

    def begin_cell(self, arm, tag, spec):
        self.pre, self.rows, self.updates = None, [], 0

    def on_request(self, step, out, pipe, sim):
        import torch
        with torch.no_grad():
            self.rows.append(self._row(step, out, pipe, sim))

    def _row(self, step, out, pipe, sim):
        import torch
        if self.pre is None:
            raise RuntimeError('RECORDER: no belief update captured before requester call at step %d' % step)
        bel, pre, seen = self.pre
        self.pre = None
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
        return torch.stack([row[k].float() for k in REC_KEYS], -1).cpu()

    def end_cell(self, cell_dir):
        import numpy as np
        import torch
        rec = torch.stack(self.rows).numpy()                                   # [T, N, K]
        path = cell_dir / 'G0_REC.npz'
        np.savez(path, rec=rec, keys=np.array(REC_KEYS))
        return dict(rec_shape=list(rec.shape), belief_updates=self.updates, rec_sha256=sha256(path))


EXPERIMENT = Experiment(
    name="search_v1_g0",
    question="Does the belief survival signal of search_v1 predict detections (gate G0)?",
    actor=K24_ACTOR,
    arms=(
        Arm("POLICY", CELLS, planner=RULE_C_PLANNER, filter=RULE_C_FILTER, reference=PORT_ON, must_match=True),
        Arm("PLANNER", CELLS, planner=RULE_C_PLANNER, filter=RULE_C_FILTER, command="planner"),
        Arm("SPIN", CELLS, planner=RULE_C_PLANNER, filter=RULE_C_FILTER, command="spin"),
    ),
    telemetry_keys=TELEMETRY_KEYS,
    recorders=(BeliefRecorder(),),
    parameters=dict(local_r_m=LOCAL_R_M, rec_keys=list(REC_KEYS)),
)
