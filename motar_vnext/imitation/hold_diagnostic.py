"""Bounded evaluation-only records of actual hold predicates. No actor or control inputs.

command_* is frame t; judge_* geometry is frame t+dt. rule_* records the exact OutcomeTracker locals,
whose mode/detection/latch/clipping are from t. Default bench/OutcomeTracker paths never instantiate this class.
"""
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch

from motar_vnext import outcome_reward as OR, planner_a as PA


class HoldTrace:
    def __init__(self, max_steps, num_envs):
        self.max_steps, self.num_envs = int(max_steps), int(num_envs)
        self.events = {name: [] for name in ('command', 'rule', 'judge')}

    def _record(self, name, values):
        if len(self.events[name]) >= self.max_steps:
            raise RuntimeError('hold trace step cap exceeded')
        row = {}
        for key, value in values.items():
            if not torch.is_tensor(value) or value.shape[0] != self.num_envs:
                raise ValueError('invalid hold trace tensor: %s_%s' % (name, key))
            row[key] = value.detach().clone()
        self.events[name].append(row)

    def command(self, **values):
        self._record('command', values)

    def outcome(self, values):
        self._record('rule', values)

    def judgement(self, **values):
        self._record('judge', values)

    def arrays(self):
        sizes = [len(v) for v in self.events.values()]
        if len(set(sizes)) != 1 or not sizes[0]:
            raise RuntimeError('incomplete hold trace event pairing')
        return {name + '_' + key: torch.stack([row[key] for row in rows]).cpu().numpy()
                for name, rows in self.events.items() for key in rows[0]}

    def save(self, path):
        arrays = self.arrays()
        with Path(path).open('xb') as f:
            np.savez_compressed(f, **arrays)
        return arrays


def summarize(arrays, cfg, outcomes, route_failed):
    """Descriptive, fixed before measurement. Check predicates against their recorded actual values.

    Blocker counts overlap: each is a failed necessary condition, not an independent cause. A joint bitmask
    preserves this distinction. No intervention here is evidence that changing F would improve the outcome.
    """
    a = arrays
    r = lambda key: a['rule_' + key]
    valid = ~np.asarray(route_failed, dtype=bool)
    alive = a['judge_alive'].astype(bool) & valid[None, :]
    final = r('final') & alive
    distance, speed = r('distance'), r('rel_speed')
    needed = max(1, int(np.ceil(cfg.hold_s / cfg.dt - 1e-9)))
    checks = {}

    def check(name, x, y):
        checks[name] = bool(np.array_equal(x, y))
        if not checks[name]:
            raise RuntimeError('diagnostic consistency failure: ' + name)

    safe = ~r('crash') & ~r('contact') & ~r('out_of_bounds')
    base = r('final') & r('visible') & safe & (speed <= cfg.stop_speed_mps)
    follow = base & r('latched') & r('unclipped') & (distance > cfg.contact_r_m) & (distance <= cfg.success_r_m)
    entry = follow & r('detected') & (distance <= cfg.hold_entry_r_m)
    holding = follow & ((r('hold_before') > 0) | entry)
    candidate = np.where(holding, r('hold_before') + 1, 0)
    det_candidate = np.where(holding, r('det_before') + r('detected'), 0)
    done = candidate >= needed
    det_ok = det_candidate.astype(np.float32) >= cfg.det_frac_min * candidate.astype(np.float32)
    bad = done & ~det_ok
    for key, expected in dict(safe=safe, base=base, follow=follow, entry=entry, holding=holding,
                              done=done, det_ok=det_ok, bad_detection=bad, stop_success=done & det_ok,
                              hold_after=np.where(bad, 0, candidate),
                              det_after=np.where(bad, 0, det_candidate)).items():
        check(key, r(key), expected)
    check('aligned_alive', a['command_alive'], a['judge_alive'])
    check('distance_from_post_geometry', np.isclose(distance, np.linalg.norm(
        a['judge_p_true'] - a['judge_target_p'], axis=-1), rtol=1e-5, atol=1e-6), np.ones_like(distance, bool))
    check('speed_from_post_geometry', np.isclose(speed, np.linalg.norm(
        a['judge_v_true'] - a['judge_target_v'], axis=-1), rtol=1e-5, atol=1e-6), np.ones_like(speed, bool))
    # State continuity is checked for all rows, including already dead rows which the native tracker still visits.
    check('hold_state_continuity', r('hold_before')[1:], r('hold_after')[:-1])
    check('det_state_continuity', r('det_before')[1:], r('det_after')[:-1])
    success = np.asarray(outcomes) == OR.SUCCESS
    check('success_has_actual_predicate', success & valid,
          (r('stop_success') & alive & (a['judge_outcome'] == OR.SUCCESS)).any(0))
    failed = valid & ~success
    ever_final = final.any(0)
    ever_entry = (entry & alive).any(0)
    entered = (r('holding') & alive).any(0)
    reached = ((distance <= cfg.hold_entry_r_m) & final).any(0)
    ever_latch = (r('latched') & alive).any(0)
    resets = alive & (r('hold_before') > 0) & ~holding
    predicates = dict(not_final=~r('final'), not_visible=~r('visible'), crash=r('crash'), contact=r('contact'),
                      out_of_bounds=r('out_of_bounds'), speed_high=speed > cfg.stop_speed_mps,
                      not_latched=~r('latched'), clipped=~r('unclipped'),
                      distance_low=distance <= cfg.contact_r_m, distance_high=distance > cfg.success_r_m)
    mask = np.zeros_like(distance, dtype=np.uint16)
    for i, value in enumerate(predicates.values()):
        mask |= value.astype(np.uint16) << i

    def counts_by_mask(selection):
        values, counts = np.unique(mask[selection], return_counts=True)
        return {str(int(k)): int(v) for k, v in zip(values, counts)}

    def quantiles(values, selection):
        x = values[selection & np.isfinite(values)]
        return {'n': int(x.size), 'p50': float(np.median(x)) if x.size else None,
                'p90': float(np.quantile(x, .9)) if x.size else None,
                'p99': float(np.quantile(x, .99)) if x.size else None}

    shifted_gt = a['command_target_p'] + a['command_p_est'] - a['command_p_true']
    pos_err = np.linalg.norm(a['command_track'][..., :3] - shifted_gt, axis=-1)
    vel_err = np.linalg.norm(a['command_track'][..., 3:] - a['command_target_v'], axis=-1)
    estimated_range = np.linalg.norm(a['command_track'][..., :3] - a['command_p_est'], axis=-1)
    true_pre_range = np.linalg.norm(a['command_target_p'] - a['command_p_true'], axis=-1)
    range_error = estimated_range - true_pre_range
    track_valid = alive & a['command_track_active'] & a['command_confirmed']
    f_delta = np.linalg.norm(a['command_f_in'][..., :2] - a['command_f_out'][..., :2], axis=-1)
    used = final & r('latched')
    close = final & (distance > cfg.contact_r_m) & (distance <= cfg.hold_entry_r_m)
    close_track = final & track_valid & (true_pre_range <= 1.0)
    per_env = []
    for i in range(valid.size):
        per_env.append(dict(gid=i, valid=bool(valid[i]), outcome=int(outcomes[i]),
                            ever_final=bool(ever_final[i]), ever_latched=bool(ever_latch[i]),
                            final_distance_le_entry=bool(reached[i]), entered=bool(ever_entry[i]),
                            max_hold=int(np.max(np.where(alive[:, i], candidate[:, i], 0))),
                            resets=int(resets[:, i].sum()), det_fraction_resets=int((bad[:, i] & alive[:, i]).sum())))
    return dict(scope='DEV descriptive logging only', outcome_cfg=asdict(cfg), checks=checks,
                n=int(valid.sum()), excluded=int((~valid).sum()),
                funnel=dict(final=int(ever_final.sum()), executed_latch=int(ever_latch.sum()),
                            final_distance_le_entry=int(reached.sum()), admissible_entry=int(ever_entry.sum()),
                            hold_started=int(entered.sum()), success=int((success & valid).sum())),
                exclusive_episodes=dict(no_final=int((valid & ~ever_final).sum()),
                                        final_no_entry=int((failed & ever_final & ~ever_entry).sum()),
                                        entered_no_success=int((failed & ever_entry).sum()),
                                        success=int((success & valid).sum())),
                final_steps=int(final.sum()), latched_final_steps=int(used.sum()),
                final_close_steps=int(close.sum()),
                final_failed_predicates={k: int((v & final).sum()) for k, v in predicates.items()},
                close_final_failed_predicates={k: int((v & close).sum()) for k, v in predicates.items()},
                latched_final_failed_predicates={k: int((v & used).sum()) for k, v in predicates.items()},
                reset_events=int(resets.sum()), reset_predicates={k: int((v & resets).sum()) for k, v in predicates.items()},
                reset_joint_masks=counts_by_mask(resets), final_joint_masks=counts_by_mask(final),
                mask_bits=list(predicates), det_fraction_resets=int((bad & alive).sum()),
                track_error_final=dict(position_m=quantiles(pos_err, final & track_valid),
                                      velocity_mps=quantiles(vel_err, final & track_valid),
                                      abs_range_m=quantiles(np.abs(range_error), final & track_valid),
                                      signed_range_m=quantiles(range_error, final & track_valid)),
                track_error_within_1m=dict(position_m=quantiles(pos_err, close_track),
                                          velocity_mps=quantiles(vel_err, close_track),
                                          signed_range_m=quantiles(range_error, close_track)),
                judged_final=dict(distance_m=quantiles(distance, final), relative_speed_mps=quantiles(speed, final)),
                filter_final=dict(changed_xy_steps=int(((f_delta > 1e-6) & final).sum()),
                                  xy_delta_mps=quantiles(f_delta, final),
                                  at_reset_changed=int(((f_delta > 1e-6) & resets).sum())), per_env=per_env)
