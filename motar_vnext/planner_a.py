"""Planner A: the non-learned baseline for D (mission modes) and E (local motion) of structure R (spec 3-4, 9).

Isaac port stage 1 (2026-11-30, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md) splits it in two:

- `ModeMachine` (D, spec 21.5 table): SEARCH -> CONFIRM (one detection with confidence >= 0.5) -> OBSERVE (3 of the last
  5 frames detected) or back to SEARCH (not confirmed within 0.5 s); OBSERVE -> RE_SEARCH after 1.0 s without detection
  (belief re-seeded as a Gaussian about the last track estimate, sigma = 1 m + 1.5 m/s x time since the last detection;
  the rate is the moving target's speed bound since 2026-12-02, 0.5 m/s before);
  RE_SEARCH -> CONFIRM on a detection, -> SEARCH after 5 s (belief re-seeded again with the same sigma law);
  OBSERVE <-> FINAL with the entry and abort rules of the previous planner (OBSERVE held 3 s, horizontal track distance
  <= 2.6 m, detection within 0.3 s, box not clipped; abort on 0.3 s without detection or a clipped box; F's NO_FEASIBLE
  optional, default off). Moving target (D-2026-12-01-5, 2026-12-02): the static-target rule 'track speed <= 0.2 m/s'
  (spec 20.1, `final_target_vmax`) is withdrawn (default None); 0.2 reproduces it for replays.
  STOP-HOLD latch (D/F, `stop_hold_latch`, default ON; adopted by the user 2026-11-30): in FINAL it engages only on a
  detection in this frame whose box is not clipped and whose centre-distance estimate satisfies
  r_hat <= d* (0.60 m) with the estimated closing speed <= latch_v_settle (rule 'settle', 2026-12-01; earlier rules
  'response' and 'legacy' r_hat - v_close * t_lat <= d* remain for replays); then the non-learned layer holds the
  standoff in the target's frame and yaws to the track bearing until FINAL is left on a spec 21.5 abort. OFF: the
  policy / planner command passes. Moving target (D-2026-12-01-5, 2026-12-02): the closing speed is RELATIVE,
  (v_est - track_v) . u (`latch_frame` 'relative'; 'ego' = v_est . u, the pre-2026-12-02 rule for replays), and the
  held command is velocity matching, track_v + u x final_hold_speed(d, relative closing speed) (`latch_hold` 'match';
  'zero' = zero horizontal velocity, replays). With a hovering target both reduce to the previous behaviour except
  that 'match' keeps the hold law's small correction toward final_hold_target_m instead of an exact zero.
  RECOVER (2026-11-30, filter v2 work; `recover_enable`, default OFF so the stage-1 behaviour is unchanged): any mode
  -> RECOVER when F has reported NO_FEASIBLE for >= recover_after_s (0.5 s) in a row. RECOVER retraces the vehicle's
  own estimated positions of the last 10 s (recover_history_n = 100 updates at 10 Hz, recorded outside RECOVER /
  HOLD) backwards at <= recover_v_mps (0.3 m/s), yawing to the motion direction; it ends when F has reported a feasible
  non-brake candidate for recover_clear_s (1 s) in a row, returning to the previous mode (OBSERVE for FINAL, spec
  21.5's FINAL abort row; SEARCH if the track is no longer active). After recover_max_s (5 s) in RECOVER: HOLD (zero horizontal
  velocity, zero yaw rate), left by the same 1 s clear rule. NOT IMPLEMENTED (documented): HOLD on a VIO jump / stale
  odometry / stale command path, and the spec's extra FINAL entry conditions (altitude difference <= 0.1 m, map line
  of sight free, VIO quality). Their mode slots exist so the observation schema does not change when they are added.
  SCAN (2026-12-01, D-2026-12-01-2; `scan_enable`, default None = on with an R6 filter level, resolved by the pipeline): the start-up scan that goes with R6's
  0.20 m free sphere. At reset (episode start), on request after a map reset (`request_scan`, the pipeline's
  `reset_map`) and, with RECOVER on, after a RECOVER timeout (instead of going straight to HOLD), D rotates the vehicle
  in place (zero horizontal velocity, yaw rate scan_yaw_rate <= the 90 deg/s cap) and accumulates |yaw change| of the
  estimated yaw between updates; once the accumulated turn reaches scan_turn_rad (one full turn, about 4 s at
  90 deg/s) it hands over: SEARCH after a start-up / map-reset scan; after a RECOVER-timeout scan the RECOVER return
  mode if F reported a feasible non-brake candidate in the last step, else HOLD. Bound scan_max_s (8 s): the scan hands
  over even if the turn is incomplete (counted in scan_timeouts). Detections during SCAN update the track, belief and
  confirmation history. A confirmed, current, unclipped detection may hand a startup scan to OBSERVE
  (`scan_confirm_handoff`; false reproduces the full-scan replay); a single hit does not interrupt it.
  F's NO_FEASIBLE does not start
  RECOVER during SCAN. The non-learned layer (pipeline.command) applies the scan to every requester, so a learned or
  scripted command is overridden while the mode is SCAN (like the STOP-HOLD latch).
  Opt-in FINAL refinements (2026-12-08, DEV rule A/B ~/motar_tmp/vnext_watch_k24_rule_ab_20261208; defaults = the rules
  above exactly): `final_clip_grace_frames` n > 1: a clipped box aborts FINAL only on its n-th consecutive clipped frame
  (a frame without a clipped box restarts the count; 0.3 s without detection still aborts as before); FINAL entry and the
  SCAN hand-off keep requiring an unclipped box. `final_exit_keepout_ramp_s` > 0: after a FINAL exit (FINAL -> any
  non-FINAL mode) `keepout_frac` [N] rises linearly from 0 to 1 over that time and resets to 1 in FINAL and in SEARCH /
  RE_SEARCH; the pipeline passes it to F (FilterInputs.target_keepout_frac), whose non-FINAL target keep-out radius then
  grows from final_keepout_m (0.52 m) to d_min_target_m (2.0 m) instead of jumping (safety_filter docstring, (c)).
- `LocalMotionA` (E_A): the scripted local motion. SEARCH / RE_SEARCH pick a viewpoint (position candidate x heading) by
  expected revealed belief mass per unit time on a 1 m pooled belief, recomputed every `search_every_steps` steps (the
  choice is held in between, with a per-step reachability check of the held move); motion is only along the camera
  heading. OBSERVE keeps the standoff d_obs, since 2026-12-02 in the target's frame: track_v + u x the standoff
  correction (`observe_track_ff`; False = the static law u x correction); FINAL closes with the latency-compensated law of spec H8 on the nominal range
  estimate; since v4 (2026-12-01) by default as a closed-loop hold on the measured closing speed (final_law 'hold').
  The STOP-HOLD trigger predicts the stop point from the measured closing speed with the vehicle response and braking
  distance (stop_hold_rule 'response'); the user's rule (D-2026-11-30-7: stop when the predicted stop point is within
  d* = 0.60 m, target detected this frame, box not clipped) is otherwise unchanged.
- `PlannerA`: thin wrapper (D then E_A then the latch) with the previous call signature.
Inputs are deployable estimates only (estimated pose, track, belief, map).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch

from motar_vnext import diag as DG
from motar_vnext import local_map as LM

SEARCH, CONFIRM, OBSERVE, FINAL, RE_SEARCH, HOLD, RECOVER, SCAN = 0, 1, 2, 3, 4, 5, 6, 7
MODE_NAMES = ("SEARCH", "CONFIRM", "OBSERVE", "FINAL", "RE_SEARCH", "HOLD", "RECOVER", "SCAN")
SCAN_NONE, SCAN_STARTUP, SCAN_AFTER_RECOVER = 0, 1, 2     # ModeMachine.scan_kind
NUM_MODES = len(MODE_NAMES)
TRACKING_MODES = (CONFIRM, OBSERVE, FINAL)
TIME_EPS = 1e-4     # s; times are float32 tensors, so an exact-boundary step must not flip by one step
SEARCHING_MODES = (SEARCH, RE_SEARCH)


def mode_in(mode: torch.Tensor, modes) -> torch.Tensor:
    out = torch.zeros_like(mode, dtype=torch.bool)
    for m in modes:
        out = out | (mode == m)
    return out


def _wrap(a):
    return torch.atan2(torch.sin(a), torch.cos(a))


def final_hold_speed(d, v_close, cfg):
    """FINAL hold law 'hold' (PlannerConfig comment): signed closing-speed command toward the target."""
    target = cfg.final_r_end_m if cfg.final_hold_target_m is None else cfg.final_hold_target_m
    e = d - target - v_close * cfg.final_look_ahead_s
    fwd = torch.minimum(torch.minimum(torch.full_like(e, cfg.final_vmax), cfg.final_kp * e),
                        torch.sqrt(2 * cfg.final_a_brake * e.clamp(min=0.0)))
    back = torch.clamp(cfg.final_kp * e, min=-cfg.final_v_back)
    return torch.where(e > 0, fwd, back)


def stop_travel(v_close, cfg):
    """Predicted travel after a zero command at closing speed v_close >= 0 (STOP-HOLD trigger)."""
    if cfg.stop_hold_rule == "legacy":
        return v_close * cfg.latency_s
    if cfg.stop_hold_rule == "response":
        return v_close * (cfg.latch_t_resp_s + v_close / (2.0 * cfg.latch_a_stop))
    if cfg.stop_hold_rule == "settle":
        return torch.zeros_like(v_close)
    raise ValueError("unknown stop_hold_rule %r" % cfg.stop_hold_rule)


def scan_rate(cfg) -> float:
    """SCAN yaw rate (rad/s): scan_yaw_rate within the yaw-rate cap."""
    return float(min(abs(cfg.scan_yaw_rate), cfg.yaw_rate_max))


@dataclass(frozen=True)
class PlannerConfig:
    v_search_mps: float = 1.2
    step_m: float = 1.5                  # position candidate distance
    n_dirs: int = 8
    n_headings: int = 12
    follow_acc_ff_s: float = 0.45        # bounded deployable track-acceleration response lead
    yaw_gain: float = 2.0
    yaw_rate_max: float = 1.5708         # 90 deg/s, our cap (user 2026-11-30, D-2026-11-30-6; PX4 limits offboard only by
                                         # MC_YAWRATE_MAX 200 deg/s). 60 deg/s was the CAM-S2b contract, not vNext
    det_range_m: float = 10.0
    confirm_hits: int = 3                # 3 of the last confirm_window frames (spec 21.3)
    confirm_window: int = 5
    confirm_timeout_s: float = 0.5       # CONFIRM -> SEARCH (spec 21.5)
    conf_min: float = 0.5                # detection confidence for SEARCH -> CONFIRM (spec 21.5)
    observe_d_m: float = 2.5             # OBSERVE band [2.0, 3.5] m (spec 21.5)
    observe_gain: float = 0.8
    observe_vmax: float = 1.0            # standoff correction cap RELATIVE to the track (track_v is added on top since
                                         # 2026-12-02; the total is capped by the pipeline's v_xy_cap_mps = 2.0 m/s, so a
                                         # 1.5 m/s target leaves >= 0.5 m/s of relative authority)
    confirm_track_ff: bool = True       # match velocity during confirmation, avoiding a stationary intercept
    observe_track_ff: bool = True        # OBSERVE adds the track velocity (moving target); False = static law (replays)
    observe_hold_s: float = 3.0          # confirmed track held in OBSERVE before FINAL (spec 21.5)
    final_start_d_m: float = 2.6         # FINAL entry distance (spec 21.5; 20.1 had 2.0 with OBSERVE at 3.0)
    final_r_end_m: float = 0.60          # stop target d* (user 2026-11-30, D-2026-11-30-4)
    final_v_term: float = 0.10
    final_a_f: float = 0.5
    final_vmax: float = 0.5              # FINAL closing-speed cap RELATIVE to the track (command = track_v + u x vc)
    latency_s: float = 0.2               # latency budget (actor observation t_lat, filter); NOT the FINAL stop look-ahead
    # FINAL stop law v4 (2026-12-01, user-approved correction before C1; Isaac ordering run2/run3 evidence): the legacy
    # law used the previous COMMANDED closing speed x 0.2 s and a latched zero, which overshot d* by ~0.1-0.2 m under the
    # Isaac response (dead time delay+1 steps, two lags ~0.23 s / 0.14 s; fitted on run2 logs). 'hold': closed-loop hold
    # on the MEASURED (estimated) closing speed: e = d - d* - v_c * final_look_ahead_s, command
    # min(final_vmax, final_kp e, sqrt(2 final_a_brake e)) for e > 0 and max(-final_v_back, final_kp e) otherwise.
    # 'legacy' reproduces the pre-v4 law (historical replays only).
    final_law: str = "hold"
    final_look_ahead_s: float = 0.5
    final_kp: float = 1.2
    final_a_brake: float = 0.4
    final_v_back: float = 0.3
    # STOP-HOLD trigger v4: r_now - v_c * (latch_t_resp_s + v_c / (2 latch_a_stop)) <= d* (the predicted stop point of a
    # zero command: response travel + braking distance); 'legacy': r_now - v_c * latency_s <= d* (pre-v4).
    # STOP-HOLD trigger v5 'settle' (2026-12-01, user-approved after the v4 DEV run, evidence
    # docs/evidence/vnext_2026-11-30/isaac_order_dev4/RESULT.md): the v4 'response' trigger fired while the vehicle was
    # still closing (A_FINAL SAFE_MISS: latch at 0.34 m/s, true 0.86 m) and, with the detector's +-16 % range factor,
    # stopped early in 14.9 % of episodes. 'settle': the hold law does the approach; the latch only confirms arrival:
    # r_now <= d* AND v_close <= latch_v_settle (target visible, box not clipped, as before). The hold law aims at
    # final_hold_target_m (0.57 m) so the vehicle actually gets inside d* = 0.60 m; 0.57 / 0.84 = 0.68 m and
    # 0.57 / 1.16 = 0.49 m keep the whole range-factor span inside SUCCESS (arithmetic, not measured).
    # 'response' (v4) and 'legacy' (pre-v4) remain for replays.
    stop_hold_rule: str = "settle"
    latch_t_resp_s: float = 0.4
    latch_a_stop: float = 1.5
    latch_v_settle: float = 0.10
    final_hold_target_m: float = 0.57
    lost_observe_s: float = 1.0
    lost_final_s: float = 0.3
    # static-target rule of spec 20.1 (no FINAL if the track moves faster than this): WITHDRAWN by D-2026-12-01-5 (moving
    # target 1.0-1.5 m/s). None = no gate (default); 0.2 reproduces the pre-2026-12-02 rule for replays only
    final_target_vmax: float | None = None
    # STOP-HOLD in the target's frame (D-2026-12-01-5, 2026-12-02): 'relative' closing speed (v_est - track_v) . u for the
    # latch; 'ego' = v_est . u (pre-2026-12-02, replays). Held command 'match' = track_v + u x final_hold_speed(d, v_c_rel);
    # 'zero' = zero horizontal velocity (pre-2026-12-02, replays)
    latch_frame: str = "relative"
    latch_hold: str = "match"
    research_s: float = 5.0             # RE_SEARCH -> SEARCH (spec 21.5)
    research_sigma0_m: float = 1.0      # re-seed sigma = sigma0 + rate x time since the last detection (spec 21.5)
    research_sigma_rate_mps: float = 1.5  # target speed bound (D-2026-12-01-5: 1.0-1.5 m/s); 0.5 before 2026-12-02
    reseed_on_research_entry: bool = True   # interpretation (see module docstring of pipeline.py)
    reseed_on_research_exit: bool = True
    abort_on_no_feasible: bool = False  # spec 21.5 FINAL abort on F's NO_FEASIBLE; off = the previous rules
    # opt-in FINAL refinements of 2026-12-08 (module docstring; defaults = the previous rules exactly)
    final_clip_grace_frames: int = 0    # > 1: FINAL -> OBSERVE on a clipped box only on its n-th consecutive clipped
                                        # frame (5 = 0.5 s at 10 Hz, the DEV A/B setting); entry stays strict
    final_exit_keepout_ramp_s: float = 0.0   # > 0: keepout_frac ramps 0 -> 1 over this time after a FINAL exit (3.0 in
                                        # the DEV A/B); 0 = None, F's non-FINAL keep-out jumps to d_min_target_m
    stop_hold_latch: bool = True        # D/F STOP-HOLD latch (port plan risk 4); False = command passes
    hysteresis: float = 1.1
    fov_move_half_deg: float = 28.0     # move only along the camera heading (HFOV/2 - 5 deg, spec 21.6)
    min_gain: float = 1e-4              # below this every viewpoint is 'exhausted' -> frontier fallback
    fallback_tiebreak: bool = False     # True: every reachable allowed move gets a strictly positive fallback score, so
                                        # the move exactly opposite the belief mass no longer ties with 'stay' (motar-5la.18)
    search_every_steps: int = 5         # viewpoint choice recomputed every k steps (port plan: scaling)
    search_pool_m: float = 1.0          # belief pooled to this cell size for the viewpoint choice
    reach_check: bool = True            # False: E_A's own map reachability test off (X2-F requester, review r2 N-P2-7)
    # RECOVER / HOLD (D; 2026-11-30). Off by default: the stage-1 mode machine is unchanged unless enabled
    recover_enable: bool = False
    recover_after_s: float = 0.5        # NO_FEASIBLE in a row before RECOVER (spec 21.5 'all modes -> RECOVER')
    recover_clear_s: float = 1.0        # feasible non-brake candidate in a row before RECOVER / HOLD ends
    recover_max_s: float = 5.0          # RECOVER bound, then HOLD
    recover_v_mps: float = 0.3          # retrace speed cap
    recover_gain: float = 2.0           # retrace speed = min(v, gain x distance to the waypoint)
    recover_reach_m: float = 0.15       # a history waypoint closer than this is passed
    recover_history_n: int = 100        # 10 s of estimated positions at 10 Hz
    # OBSERVE speed limited by the map clearance (2026-11-30): |v_obs| <= min(observe_vmax, k (clearance - margin))
    observe_clear_limit: bool = False
    observe_clear_k: float = 1.0        # 1/s
    observe_clear_margin_m: float = 0.30
    # SCAN: start-up scan (D-2026-12-01-2; goes with R6's 0.20 m free sphere). Off by default like RECOVER
    scan_enable: bool | None = None     # None = auto: the pipeline turns it on with an R6 level (D-2026-12-01-2);
                                        # a ModeMachine built directly treats None as off
    scan_yaw_rate: float = 1.5708       # rad/s (90 deg/s); clamped to yaw_rate_max
    scan_turn_rad: float = 6.283185     # accumulated |yaw change| that completes the scan: one full turn (2 pi)
    scan_max_s: float = 8.0             # bound: hand over after this even if the turn is incomplete
    scan_after_recover: bool = True     # with RECOVER on: RECOVER timeout -> SCAN (then HOLD unless F is clear)
    scan_confirm_handoff: bool = True  # moving target: keep a confirmed, currently visible track instead of turning away


class ModeMachine:
    """D: mode transitions of spec 21.5 (batched, no host sync) and the STOP-HOLD latch."""

    def __init__(self, num_envs: int, cfg: PlannerConfig = PlannerConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.mode = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.mode_since = torch.zeros(num_envs, device=device)
        self.det_hist = torch.zeros(num_envs, cfg.confirm_window, dtype=torch.bool, device=device)
        self.t_last_det = torch.full((num_envs,), -1e9, device=device)
        self.last_est_xy = torch.zeros(num_envs, 2, device=device)
        self.latched = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.entered = torch.zeros(num_envs, dtype=torch.bool, device=device)   # mode changed in the last update
        self.confirmed = torch.zeros(num_envs, dtype=torch.bool, device=device)
        # RECOVER / HOLD state and the pose history (estimated xy, ring buffer, frozen during RECOVER / HOLD)
        Hn = int(cfg.recover_history_n)
        self.hist = torch.zeros(num_envs, Hn, 2, device=device)
        self.hist_w = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.hist_n = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.rec_ptr = torch.zeros(num_envs, dtype=torch.long, device=device)      # age index of the retrace waypoint
        self.recover_wp = torch.zeros(num_envs, 2, device=device)
        self.recover_exhausted = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.prev_mode = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.nf_dur = torch.zeros(num_envs, device=device)
        self.clear_dur = torch.zeros(num_envs, device=device)
        self.recover_entries = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.recover_exits = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.recover_timeouts = torch.zeros(num_envs, dtype=torch.long, device=device)
        # SCAN state: accumulated |yaw change|, elapsed time, the yaw of the previous update, kind and return mode
        self.scan_acc = torch.zeros(num_envs, device=device)
        self.scan_elapsed = torch.zeros(num_envs, device=device)
        self.scan_yaw_prev = torch.zeros(num_envs, device=device)
        self.scan_prev_ok = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.scan_kind = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.scan_return = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.scan_entries = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.scan_done = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.scan_timeouts = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.scan_handoffs = torch.zeros(num_envs, dtype=torch.long, device=device)
        self._t_prev = None
        self.final_entry_gates = None  # per-step deployable gate masks, diagnostic only
        # opt-in FINAL refinements (final_clip_grace_frames, final_exit_keepout_ramp_s)
        self.clip_run = torch.zeros(num_envs, dtype=torch.long, device=device)      # consecutive clipped frames
        self.clip_abort_deferred = torch.zeros(num_envs, dtype=torch.long, device=device)  # FINAL steps kept by grace
        self.final_exit_t = torch.full((num_envs,), -float("inf"), device=device)   # last FINAL exit (-inf: none)
        self.keepout_frac = None       # [N] in [0, 1] with final_exit_keepout_ramp_s > 0, else None

    def reset(self, env_ids, t: float = 0.0):
        """Fresh D state for env_ids at time t (the pipeline's internal, rebased time; 0 at a batch start)."""
        self.mode[env_ids] = SCAN if self.cfg.scan_enable else SEARCH
        self.mode_since[env_ids] = float(t)
        self.det_hist[env_ids] = False
        self.t_last_det[env_ids] = -1e9
        self.last_est_xy[env_ids] = 0.0
        self.latched[env_ids] = False
        self.entered[env_ids] = True
        self.confirmed[env_ids] = False
        self.hist[env_ids] = 0.0
        self.hist_w[env_ids] = 0
        self.hist_n[env_ids] = 0
        self.rec_ptr[env_ids] = 0
        self.recover_wp[env_ids] = 0.0
        self.recover_exhausted[env_ids] = False
        self.prev_mode[env_ids] = SEARCH
        self.nf_dur[env_ids] = 0.0
        self.clear_dur[env_ids] = 0.0
        self.recover_entries[env_ids] = 0
        self.recover_exits[env_ids] = 0
        self.recover_timeouts[env_ids] = 0
        self.scan_acc[env_ids] = 0.0
        self.scan_elapsed[env_ids] = 0.0
        self.scan_prev_ok[env_ids] = False
        self.scan_kind[env_ids] = SCAN_STARTUP if self.cfg.scan_enable else SCAN_NONE
        self.scan_return[env_ids] = SEARCH
        self.scan_entries[env_ids] = 1 if self.cfg.scan_enable else 0
        self.scan_done[env_ids] = 0
        self.scan_timeouts[env_ids] = 0
        self.scan_handoffs[env_ids] = 0
        self.clip_run[env_ids] = 0
        self.clip_abort_deferred[env_ids] = 0
        self.final_exit_t[env_ids] = -float("inf")
        if self.keepout_frac is not None:
            self.keepout_frac[env_ids] = 1.0

    def shift_time(self, dt_s: float):
        """Time rebase (pipeline.VNextPipeline): subtract dt_s from every stored absolute time (sentinels kept)."""
        for name in ("mode_since", "t_last_det", "final_exit_t"):
            x = getattr(self, name)
            setattr(self, name, torch.where(x > -1e8, x - float(dt_s), x))
        if self._t_prev is not None:
            self._t_prev = self._t_prev - float(dt_s)

    def _start_scan(self, mask, t, kind: int, ret=None):
        """Enter SCAN for the envs in mask (bool [N]); the yaw reference is taken at the next update."""
        self._set(mask, SCAN, t)
        self.scan_acc = torch.where(mask, torch.zeros_like(self.scan_acc), self.scan_acc)
        self.scan_elapsed = torch.where(mask, torch.zeros_like(self.scan_elapsed), self.scan_elapsed)
        self.scan_prev_ok = self.scan_prev_ok & ~mask
        self.scan_kind = torch.where(mask, torch.full_like(self.scan_kind, int(kind)), self.scan_kind)
        r = torch.full_like(self.scan_return, SEARCH) if ret is None else ret
        self.scan_return = torch.where(mask, r, self.scan_return)
        self.scan_entries = self.scan_entries + mask.long()

    def request_scan(self, env_ids, t: float = 0.0):
        """Start a scan for env_ids (after a map reset; pipeline.reset_map). It returns to SEARCH. No-op unless
        scan_enable."""
        if not self.cfg.scan_enable:
            return
        mask = torch.zeros(self.N, dtype=torch.bool, device=self.mode.device)
        mask[env_ids] = True
        self.latched = self.latched & ~mask
        self._start_scan(mask, t, SCAN_STARTUP)

    def _scan_update(self, t, dt, yaw, filter_clear, track_active, confirmed_visible=None):
        """Accumulate the turn of SCAN envs and hand over when it is complete (or after scan_max_s)."""
        cfg = self.cfg
        insc = self.mode == SCAN
        if yaw is not None:
            d = _wrap(yaw - self.scan_yaw_prev).abs()
            self.scan_acc = torch.where(insc & self.scan_prev_ok, self.scan_acc + d, self.scan_acc)
            self.scan_yaw_prev = yaw.detach().clone()
            self.scan_prev_ok = insc.clone()
        self.scan_elapsed = torch.where(insc, self.scan_elapsed + dt, torch.zeros_like(self.scan_elapsed))
        handoff = torch.zeros_like(insc) if confirmed_visible is None else (
            insc & bool(cfg.scan_confirm_handoff) & (self.scan_kind == SCAN_STARTUP)
            & confirmed_visible & track_active)
        done = insc & ~handoff & (self.scan_acc >= cfg.scan_turn_rad - 1e-4)
        tout = insc & ~handoff & ~done & (self.scan_elapsed >= cfg.scan_max_s - TIME_EPS)
        finish = done | tout | handoff
        self.scan_done = self.scan_done + done.long()
        self.scan_timeouts = self.scan_timeouts + tout.long()
        self.scan_handoffs = self.scan_handoffs + handoff.long()
        fc = filter_clear if filter_clear is not None else torch.zeros_like(insc)
        after_rec = self.scan_kind == SCAN_AFTER_RECOVER
        ret = torch.where(after_rec, torch.where(fc, self._return_mode(track_active), torch.full_like(self.mode, HOLD)),
                          self.scan_return)
        ret = torch.where(handoff, torch.full_like(ret, OBSERVE), ret)
        for m in range(NUM_MODES):
            if m != SCAN:
                self._set(finish & (ret == m), m, t)
        self.scan_kind = torch.where(finish, torch.full_like(self.scan_kind, SCAN_NONE), self.scan_kind)

    def _set(self, mask, m, t):
        changed = mask & (self.mode != m)
        self.mode = torch.where(mask, torch.full_like(self.mode, m), self.mode)
        self.mode_since = torch.where(changed, torch.full_like(self.mode_since, float(t)), self.mode_since)
        self.entered = self.entered | changed

    def _sigma(self, t):
        c = self.cfg
        return c.research_sigma0_m + c.research_sigma_rate_mps * (float(t) - self.t_last_det).clamp(min=0.0, max=60.0)

    def history_by_age(self):
        """Pose history ordered by age [N, Hn, 2] (age 0 = newest) and the number of valid entries [N]."""
        Hn = self.hist.shape[1]
        slots = torch.remainder(self.hist_w[:, None] - 1 - torch.arange(Hn, device=self.hist.device)[None, :], Hn)
        return torch.gather(self.hist, 1, slots[..., None].expand(-1, -1, 2)), self.hist_n

    def _return_mode(self, track_active):
        """Mode after RECOVER / HOLD: the previous mode; OBSERVE for FINAL (spec 21.5 FINAL abort row); SEARCH when a
        tracking mode's track is no longer active."""
        pm = self.prev_mode
        out = torch.where(pm == FINAL, torch.full_like(pm, OBSERVE), pm)
        out = torch.where(mode_in(pm, (HOLD, RECOVER, SCAN)), torch.full_like(pm, SEARCH), out)
        lost = mode_in(out, TRACKING_MODES) & ~track_active
        return torch.where(lost, torch.full_like(out, SEARCH), out)

    def _recover_update(self, t, dt, p_est, no_feasible, filter_clear, track_active):
        cfg = self.cfg
        dev = self.mode.device
        busy = mode_in(self.mode, (RECOVER, HOLD))
        # pose history (estimated position; frozen while RECOVER / HOLD so the retrace pointer stays valid)
        rec = ~busy
        Hn = self.hist.shape[1]
        ar = torch.arange(self.N, device=dev)
        cur = self.hist[ar, self.hist_w]
        self.hist[ar, self.hist_w] = torch.where(rec[:, None], p_est[:, :2], cur)
        self.hist_w = torch.where(rec, torch.remainder(self.hist_w + 1, Hn), self.hist_w)
        self.hist_n = torch.where(rec, (self.hist_n + 1).clamp(max=Hn), self.hist_n)
        nf = no_feasible if no_feasible is not None else torch.zeros_like(busy)
        fc = filter_clear if filter_clear is not None else torch.zeros_like(busy)
        scanning = self.mode == SCAN                # the scan commands zero translation; no RECOVER from SCAN
        self.nf_dur = torch.where(nf & ~busy & ~scanning, self.nf_dur + dt, torch.zeros_like(self.nf_dur))
        self.clear_dur = torch.where(fc & busy, self.clear_dur + dt, torch.zeros_like(self.clear_dur))
        # exit (RECOVER or HOLD): a feasible non-brake candidate for recover_clear_s in a row
        leave = busy & (self.clear_dur >= cfg.recover_clear_s - TIME_EPS)
        self.recover_exits = self.recover_exits + (leave & (self.mode == RECOVER)).long()
        ret = self._return_mode(track_active)
        for m in range(NUM_MODES):
            self._set(leave & (ret == m), m, t)
        self.clear_dur = torch.where(leave, torch.zeros_like(self.clear_dur), self.clear_dur)
        # RECOVER bound -> HOLD
        timeout = (self.mode == RECOVER) & ((t - self.mode_since) >= cfg.recover_max_s - TIME_EPS)
        self.recover_timeouts = self.recover_timeouts + timeout.long()
        to_scan = timeout & bool(cfg.scan_enable and cfg.scan_after_recover)
        self._set(timeout & ~to_scan, HOLD, t)
        self._start_scan(to_scan, t, SCAN_AFTER_RECOVER)
        # entry: NO_FEASIBLE for recover_after_s in a row, from any mode but RECOVER / HOLD / SCAN
        enter = (self.nf_dur >= cfg.recover_after_s - TIME_EPS) & ~mode_in(self.mode, (RECOVER, HOLD, SCAN)) & ~leave
        self.prev_mode = torch.where(enter, self.mode, self.prev_mode)
        self.recover_entries = self.recover_entries + enter.long()
        self._set(enter, RECOVER, t)
        self.nf_dur = torch.where(enter, torch.zeros_like(self.nf_dur), self.nf_dur)
        self.rec_ptr = torch.where(enter, torch.zeros_like(self.rec_ptr), self.rec_ptr)
        # retrace waypoint: the newest history entry, not newer than the current pointer, at least recover_reach_m away
        H_age, n = self.history_by_age()
        d_all = (H_age - p_est[:, None, :2]).norm(dim=-1)                                       # [N, Hn]
        age = torch.arange(Hn, device=dev)[None, :]
        ok = (age >= self.rec_ptr[:, None]) & (age < n[:, None]) & (d_all >= cfg.recover_reach_m)
        has = ok.any(-1)
        first = torch.where(has, ok.float().argmax(-1), (n - 1).clamp(min=0))
        inrec = self.mode == RECOVER
        self.rec_ptr = torch.where(inrec, torch.maximum(first, self.rec_ptr), self.rec_ptr)
        wp = H_age[ar, self.rec_ptr.clamp(max=Hn - 1)]
        self.recover_exhausted = inrec & ~has
        self.recover_wp = torch.where((inrec & has)[:, None], wp, p_est[:, :2])

    def update(self, t: float, *, det_now, clipped, track_active, track_p, track_v, p_est, belief=None,
               no_feasible=None, filter_clear=None, yaw=None):
        """One step of the table. det_now [N]: a detection with confidence >= conf_min this frame (the caller applies
        the threshold); clipped [N]: that detection's box touches the image edge; track_* from the KF; p_est [N, 3];
        no_feasible / filter_clear [N]: F's NO_FEASIBLE and 'feasible non-brake candidate' of the previous command;
        yaw [N]: estimated yaw (SCAN accumulates its change; without it a scan ends only by scan_max_s)."""
        cfg = self.cfg
        t = float(t)
        dt = 0.0 if self._t_prev is None else max(0.0, t - self._t_prev)
        self._t_prev = t
        self.entered = torch.zeros_like(self.entered)
        mode_before = self.mode
        grace = int(cfg.final_clip_grace_frames)
        if grace > 1:                          # opt-in: a clipped box aborts FINAL only on its grace-th clipped frame
            self.clip_run = torch.where(clipped, self.clip_run + 1, torch.zeros_like(self.clip_run))
            clipped_abort = clipped & (self.clip_run >= grace)
            self.clip_abort_deferred = self.clip_abort_deferred + ((self.mode == FINAL) & clipped & ~clipped_abort).long()
        else:
            clipped_abort = clipped
        self.det_hist = torch.cat([self.det_hist[:, 1:], det_now[:, None]], 1)
        self.t_last_det = torch.where(det_now, torch.full_like(self.t_last_det, t), self.t_last_det)
        confirmed = self.det_hist.sum(1) >= cfg.confirm_hits
        self.confirmed = confirmed
        since_det = t - self.t_last_det
        # SEARCH / RE_SEARCH -> CONFIRM
        self._set(mode_in(self.mode, SEARCHING_MODES) & det_now, CONFIRM, t)
        # CONFIRM -> OBSERVE (3 of 5); CONFIRM -> SEARCH (not confirmed within 0.5 s)
        self._set((self.mode == CONFIRM) & confirmed, OBSERVE, t)
        self._set((self.mode == CONFIRM) & ~confirmed & ((t - self.mode_since) >= cfg.confirm_timeout_s - TIME_EPS),
                  SEARCH, t)
        # OBSERVE -> RE_SEARCH (1.0 s without detection), belief re-seeded about the last estimate
        lost = (self.mode == OBSERVE) & (since_det > cfg.lost_observe_s + TIME_EPS)
        self.last_est_xy = torch.where(lost[:, None], track_p[:, :2], self.last_est_xy)
        if belief is not None and cfg.reseed_on_research_entry:
            belief.reseed(lost, self.last_est_xy, self._sigma(t))
        self._set(lost, RE_SEARCH, t)
        # OBSERVE -> FINAL (entry rules of the previous planner)
        rel = track_p - p_est
        d = rel[:, :2].norm(dim=-1)
        if cfg.final_target_vmax is None:      # withdrawn static-target gate (D-2026-12-01-5)
            slow = torch.ones_like(clipped)
        else:
            slow = track_v[:, :2].norm(dim=-1) <= cfg.final_target_vmax
        self.final_entry_gates = {
            "observe": self.mode == OBSERVE,
            "dwell": (t - self.mode_since) >= cfg.observe_hold_s - TIME_EPS,
            "distance": d <= cfg.final_start_d_m,
            "recent_detection": since_det < 0.3,
            "target_speed": slow,
            "unclipped": ~clipped,
            "active": track_active,
        }
        go_final = torch.ones_like(clipped)
        for passed in self.final_entry_gates.values():
            go_final = go_final & passed
        self._set(go_final, FINAL, t)
        # FINAL -> OBSERVE (spec 20.1, 21.5, 22.3)
        nf = no_feasible if (no_feasible is not None and cfg.abort_on_no_feasible) else torch.zeros_like(clipped)
        abort = (self.mode == FINAL) & ((since_det > cfg.lost_final_s + TIME_EPS) | clipped_abort | ~slow | nf)
        self._set(abort, OBSERVE, t)
        # RE_SEARCH -> SEARCH after research_s, belief re-seeded again
        expired = (self.mode == RE_SEARCH) & ((t - self.mode_since) >= cfg.research_s - TIME_EPS)
        if belief is not None and cfg.reseed_on_research_exit:
            belief.reseed(expired, self.last_est_xy, self._sigma(t))
        self._set(expired, SEARCH, t)
        if cfg.recover_enable:
            self._recover_update(t, dt, p_est, no_feasible, filter_clear, track_active)
        if cfg.scan_enable:
            self._scan_update(t, dt, yaw, filter_clear, track_active,
                              confirmed_visible=confirmed & det_now & ~clipped)
        self.latched = self.latched & (self.mode == FINAL)
        ramp = float(cfg.final_exit_keepout_ramp_s or 0.0)
        if ramp > 0.0:                         # opt-in keep-out ramp after a FINAL exit (module docstring)
            now_final = self.mode == FINAL
            exit_now = (mode_before == FINAL) & ~now_final
            self.final_exit_t = torch.where(exit_now, torch.full_like(self.final_exit_t, t), self.final_exit_t)
            off = now_final | mode_in(self.mode, SEARCHING_MODES)
            self.final_exit_t = torch.where(off, torch.full_like(self.final_exit_t, -float("inf")), self.final_exit_t)
            self.keepout_frac = ((t - self.final_exit_t) / ramp).clamp(0.0, 1.0)
        else:
            self.keepout_frac = None
        return {"confirmed": confirmed, "since_det": since_det}

    def stop_hold(self, v_des, yaw_rate, *, p_est, v_est, yaw, track_p, det_now, clipped, r_now, track_v=None):
        """STOP-HOLD latch (user decision 2026-11-30: adopted). It may ENGAGE only when all hold in this frame:
        mode FINAL, (a) a detection in THIS frame (det_now: confidence-thresholded detector output, not a track
        prediction), (b) that box is not clipped at the image edge, (c) r_now - v_close * t_lat <= d* (0.60 m), with r_now
        the centre distance measured from this frame's box and v_close the estimated closing speed (>= 0) toward the
        track. So the target must be in view with a clear line of sight; a stop 0.6 m 'through' a bar cannot latch.
        Moving target (2026-12-02): v_close is relative to track_v [N, 3] (latch_frame 'relative'; track_v None = a
        hovering track) and, while latched, the command matches the track velocity plus the hold law's correction
        (latch_hold 'match'); 'ego' / 'zero' reproduce the previous rule.
        While latched: the held command, yaw rate toward the track bearing. It stays latched until FINAL is left
        on a spec 21.5 abort (update()). With stop_hold_latch False the commands pass and it never latches."""
        cfg = self.cfg
        if not cfg.stop_hold_latch:
            self.latched = torch.zeros_like(self.latched)
            return v_des, yaw_rate
        fin = self.mode == FINAL
        rel = track_p[:, :2] - p_est[:, :2]
        d = rel.norm(dim=-1)
        u = rel / d.clamp(min=1e-6)[:, None]
        if cfg.latch_frame not in ("relative", "ego") or cfg.latch_hold not in ("match", "zero"):
            raise ValueError("unknown latch_frame %r / latch_hold %r" % (cfg.latch_frame, cfg.latch_hold))
        tv = torch.zeros_like(v_est[:, :2]) if track_v is None else track_v[:, :2]
        v_rel = v_est[:, :2] - tv if cfg.latch_frame == "relative" else v_est[:, :2]
        v_c_signed = (v_rel * u).sum(-1)
        v_close = v_c_signed.clamp(min=0.0)
        trigger = fin & det_now & ~clipped & (r_now - stop_travel(v_close, cfg) <= cfg.final_r_end_m)
        if cfg.stop_hold_rule == "settle":
            trigger = trigger & (v_close <= cfg.latch_v_settle)
        self.latched = (self.latched | trigger) & fin
        v_out = v_des.clone()
        if cfg.latch_hold == "match":
            v_c_hold = ((v_est[:, :2] - tv) * u).sum(-1)
            held = tv + u * final_hold_speed(d, v_c_hold, cfg)[:, None]
        else:
            held = torch.zeros_like(v_des[:, :2])
        v_out[:, :2] = torch.where(self.latched[:, None], held, v_des[:, :2])
        dy = _wrap(torch.atan2(rel[:, 1], rel[:, 0]) - yaw)
        yr = (cfg.yaw_gain * dy).clamp(-cfg.yaw_rate_max, cfg.yaw_rate_max)
        return v_out, torch.where(self.latched, yr, yaw_rate)


@dataclass
class SubGoal:
    xy: torch.Tensor          # [N, 2] O
    heading: torch.Tensor     # [N] desired yaw
    v_search: torch.Tensor    # [N, 3] search velocity request (zero outside SEARCH / RE_SEARCH or when not moving)


class LocalMotionA:
    """E_A: scripted local motion and the search sub-goal (viewpoint choice)."""

    def __init__(self, num_envs: int, cfg: PlannerConfig = PlannerConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.prev_choice = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.v_close_prev = torch.zeros(num_envs, device=device)
        self.commit_until = torch.full((num_envs,), -1.0, device=device)   # SEARCH move commitment (spec 21.6)
        self.pending = torch.ones(num_envs, dtype=torch.bool, device=device)  # no valid choice since (re)entering search
        self.futile = None        # [N, Cn] times a cell was predicted visible from here but not actually seen
        self.reach_inflate_m = 0.30          # = filter vehicle_r + margin (bench sets it from the filter config)
        self.reach_free_sphere_m = 0.35
        self.reach_inflate_z_m = 0.10        # vertical: vehicle half height + margin
        self._k = 0                          # sub-goal call counter (search schedule; Python int, no host sync)
        # Opt-in yaw scan while translating (teacher only, DEV 2026-12-04; default OFF = unchanged arithmetic). Set by
        # imitation.teacher.PrivilegedTeacher from TeacherConfig.search_yaw_scan on the teacher's own instance.
        self.yaw_scan = False
        # Execution-only opt-in: bound temporary [N, positions, headings, cells]
        # tensors while retaining each cell-axis reduction and heading order.
        self.search_heading_chunk_size = 0
        self.yaw_scan_max_off = math.radians(90.0)
        self.move_started = torch.zeros(num_envs, dtype=torch.bool, device=device)
        dev = device
        heads = torch.arange(cfg.n_headings, device=dev).float() * (2 * math.pi / cfg.n_headings)
        self.heads = heads
        fwd = torch.stack([torch.cos(heads), torch.sin(heads)], -1) * cfg.step_m
        self.offs = torch.cat([torch.zeros(1, 2, device=dev), fwd], 0)       # [1 + H, 2]

    def shift_time(self, dt_s: float):
        """Time rebase: commit_until is an absolute time."""
        self.commit_until = self.commit_until - float(dt_s)

    def reset(self, env_ids):
        self.prev_choice[env_ids] = 0
        self.move_started[env_ids] = False
        self.v_close_prev[env_ids] = 0.0
        self.commit_until[env_ids] = -1.0
        self.pending[env_ids] = True
        if self.futile is not None:
            self.futile[env_ids] = 0

    # ---- search: futility, scoring, command --------------------------------------------------------------------
    def _blocked(self, t, p, lmap, blk):
        if blk is not None:
            return blk
        return lmap.blocked_window(t, inflate_m=self.reach_inflate_m, unknown_blocks=True,
                                   free_sphere_centre_O=p, free_sphere_r_m=self.reach_free_sphere_m,
                                   inflate_z_m=self.reach_inflate_z_m)

    def update_futility(self, p, yaw, prob, cxy, last_seen, hfov, occluder=None):
        """Per-step futility discount of the current view (spec 21.6 bench fix 2026-11-30): each time the current view
        predicted a cell visible but the belief update did not see it, its weight halves; a seen cell resets it."""
        cfg = self.cfg
        if self.futile is None or self.futile.shape != prob.shape:
            self.futile = torch.zeros_like(prob, dtype=torch.uint8)
        if last_seen is None:
            return
        N = p.shape[0]
        rel0 = cxy[None] - p[:, None, :2]                                                         # [N, Cn, 2]
        dist0 = rel0.norm(dim=-1)
        brg0 = torch.atan2(rel0[..., 1], rel0[..., 0])
        inr0 = (dist0 <= cfg.det_range_m) & (dist0 > 0.5)
        blocked0 = occluder.los_blocked(p[:, None, :2], cxy)[:, 0] if occluder is not None else torch.zeros(
            N, cxy.shape[0], dtype=torch.bool, device=p.device)
        dd0 = torch.atan2(torch.sin(brg0 - yaw[:, None]), torch.cos(brg0 - yaw[:, None])).abs()
        vis_now = (dd0 <= hfov * 0.5) & inr0 & ~blocked0
        miss = vis_now & ~last_seen
        self.futile = torch.where(miss, (self.futile + 1).clamp(max=20), self.futile)
        self.futile = torch.where(last_seen, torch.zeros_like(self.futile), self.futile)

    def _search(self, t, p, yaw, prob, cxy, last_seen, lmap, hfov, occluder=None, blk=None, update_futility=True):
        """Viewpoint choice (spec 21.6): candidates are 'turn to heading h and stay' or 'turn to h, then move forward
        along h by step_m'. Motion is only ever along the camera heading (the corridor must be known FREE in the map, so
        the vehicle never flies into space it has not seen); a move starts only once the heading error is within
        fov_move_half_deg. Score = expected revealed belief mass / (1 + turn time + move time).
        Same arithmetic as the previous PlannerA._search (equivalence test); prob / cxy may be a pooled belief."""
        cfg = self.cfg
        N, dev = self.N, p.device
        heads, offs = self.heads, self.offs
        Hn = heads.shape[0]
        Pc = offs.shape[0]
        pos = p[:, None, :2] + offs[None]                                                         # [N, Pc, 2]
        frac = torch.linspace(0.15, 1.0, 8, device=dev)
        seg = p[:, None, None, :2] + offs[None, :, None, :] * frac[None, None, :, None]           # [N, Pc, 8, 2]
        segz = torch.cat([seg, p[:, None, None, 2:3].expand(N, Pc, 8, 1)], -1)
        # the same inflated "occupied or unknown" grid the R4/R5 filter uses (review: planner and filter must agree)
        if cfg.reach_check:
            blkw = self._blocked(t, p, lmap, blk)
            reach = ~lmap.window_lookup(blkw, segz.reshape(N, -1, 3)).reshape(N, Pc, 8).any(-1)
        else:                               # X2-F requester: no own map check (review r2 N-P2-7)
            reach = torch.ones(N, Pc, dtype=torch.bool, device=dev)
        reach[:, 0] = True
        rel = cxy[None, None] - pos[:, :, None, :]                                                 # [N, Pc, Cn, 2]
        dist = rel.norm(dim=-1)
        brg = torch.atan2(rel[..., 1], rel[..., 0])
        inr = (dist <= cfg.det_range_m) & (dist > 0.5)
        blocked = occluder.los_blocked(pos, cxy) if occluder is not None else torch.zeros(
            N, Pc, cxy.shape[0], dtype=torch.bool, device=dev)
        if self.futile is None or self.futile.shape != prob.shape:
            self.futile = torch.zeros_like(prob, dtype=torch.uint8)
        if update_futility and last_seen is not None:
            dd0 = torch.atan2(torch.sin(brg[:, 0] - yaw[:, None]), torch.cos(brg[:, 0] - yaw[:, None])).abs()
            vis_now = (dd0 <= hfov * 0.5) & inr[:, 0] & ~blocked[:, 0]
            miss = vis_now & ~last_seen
            self.futile = torch.where(miss, (self.futile + 1).clamp(max=20), self.futile)
            self.futile = torch.where(last_seen, torch.zeros_like(self.futile), self.futile)
        w = prob * torch.pow(0.5, self.futile.float())
        chunk = self.search_heading_chunk_size
        if type(chunk) is not int or chunk < 0:
            raise ValueError('search_heading_chunk_size must be a nonnegative integer')
        if chunk == 0:
            dd = brg[:, :, None, :] - heads[None, None, :, None]                                    # [N, Pc, H, Cn]
            dd = torch.atan2(torch.sin(dd), torch.cos(dd)).abs()
            vis = (dd <= hfov * 0.5) & (inr & ~blocked)[:, :, None, :]
            gain = (vis.float() * w[:, None, None, :]).sum(-1)                                      # [N, Pc, H]
        else:
            gain = torch.empty(N, Pc, Hn, dtype=w.dtype, device=dev)
            valid_cells = inr & ~blocked
            for first in range(0, Hn, chunk):
                last = min(first + chunk, Hn)
                dd = brg[:, :, None, :] - heads[None, None, first:last, None]
                dd = torch.atan2(torch.sin(dd), torch.cos(dd)).abs()
                vis = (dd <= hfov * 0.5) & valid_cells[:, :, None, :]
                gain[:, :, first:last] = (vis.float() * w[:, None, None, :]).sum(-1)
                del dd, vis
        # a forward position j (1..H) is only combined with its own heading j-1
        allowed = torch.zeros(Pc, Hn, dtype=torch.bool, device=dev)
        allowed[0, :] = True
        allowed[torch.arange(1, Pc, device=dev), torch.arange(Hn, device=dev)] = True
        turn = torch.atan2(torch.sin(heads[None, None, :] - yaw[:, None, None]),
                           torch.cos(heads[None, None, :] - yaw[:, None, None])).abs() / cfg.yaw_rate_max
        move = (offs.norm(dim=-1) / cfg.v_search_mps)[None, :, None]
        score = gain / (1.0 + turn + move)
        # frontier fallback: when no viewpoint reveals anything (mass in detection range exhausted), move along the
        # reachable heading closest to the direction of the remaining belief mass
        cen = (prob[:, :, None] * cxy[None]).sum(1)                                                 # [N, 2]
        to_c = torch.atan2(cen[:, 1] - p[:, 1], cen[:, 0] - p[:, 0])
        fb = torch.zeros_like(score)
        fb[:, 1:, :] = (1.0 + torch.cos(heads[None, :] - to_c[:, None]))[:, :, None].expand(N, Hn, Hn) * 1e-3
        if cfg.fallback_tiebreak:           # strictly positive, same order (alignment with the mass direction)
            fb[:, 1:, :] = fb[:, 1:, :] + 1e-6
        # exhaustion is judged on the valid (reachable and allowed) candidates only: an unreachable high-gain viewpoint
        # must not suppress the fallback, or the searcher hovers in place (SEARCH_COUNTER_2026-12-02, motar-5la.18)
        valid = reach[:, :, None] & allowed[None]
        exhausted = torch.where(valid, score, torch.full_like(score, -1.0)).reshape(N, -1).amax(-1) < cfg.min_gain
        score = torch.where(exhausted[:, None, None], fb, score)
        score = torch.where(valid, score, torch.full_like(score, -1.0))
        flat = score.reshape(N, -1)
        flat = flat + (torch.nn.functional.one_hot(self.prev_choice, flat.shape[1]).float()
                       * (cfg.hysteresis - 1.0) * flat.clamp(min=0))
        choice = flat.argmax(-1)
        # commitment: keep a chosen move until its time budget runs out or it becomes unreachable
        prev_ok = flat.gather(1, self.prev_choice[:, None])[:, 0] >= 0
        keep = (float(t) < self.commit_until) & prev_ok & (self.prev_choice // Hn > 0)
        choice = torch.where(keep, self.prev_choice, choice)
        new_move = ~keep & (choice // Hn > 0)
        budget = turn.reshape(N, Hn).gather(1, (choice % Hn)[:, None])[:, 0] + cfg.step_m / cfg.v_search_mps + 0.5
        self.commit_until = torch.where(new_move, torch.full_like(self.commit_until, float(t)) + budget,
                                        torch.where(keep, self.commit_until, torch.full_like(self.commit_until, -1.0)))
        self.prev_choice = choice
        if self.yaw_scan:                   # a started move survives only while its commitment is kept
            self.move_started = self.move_started & keep
        return self._search_command(p, yaw, choice)

    def _scan_heading(self, p, yaw, prob, cxy, hfov, occluder, travel):
        """Yaw target while translating (opt-in yaw scan): among the n_headings headings within yaw_scan_max_off of the
        travel heading, the one whose camera view from the CURRENT position reveals the most futility-discounted belief
        mass per unit turn time (same visibility model as _search: FOV, 0.5 m < range <= det_range, measured-occluder line
        of sight). Deployable inputs only (belief, occluder map, estimated pose). Exact differences (no cdist)."""
        cfg = self.cfg
        heads = self.heads
        rel = cxy[None] - p[:, None, :2]                                                            # [N, Cn, 2]
        dist = rel.norm(dim=-1)
        brg = torch.atan2(rel[..., 1], rel[..., 0])
        inr = (dist <= cfg.det_range_m) & (dist > 0.5)
        blocked = occluder.los_blocked(p[:, None, :2], cxy)[:, 0] if occluder is not None else torch.zeros_like(inr)
        fut = self.futile if self.futile is not None and self.futile.shape == prob.shape else torch.zeros_like(prob)
        w = prob * torch.pow(0.5, fut.float()) * (inr & ~blocked).float()
        dd = torch.atan2(torch.sin(brg[:, None, :] - heads[None, :, None]),
                         torch.cos(brg[:, None, :] - heads[None, :, None])).abs()                  # [N, H, Cn]
        gain = ((dd <= hfov * 0.5).float() * w[:, None, :]).sum(-1)                                  # [N, H]
        turn = torch.atan2(torch.sin(heads[None] - yaw[:, None]), torch.cos(heads[None] - yaw[:, None])).abs() \
            / cfg.yaw_rate_max
        off = torch.atan2(torch.sin(heads[None] - travel[:, None]), torch.cos(heads[None] - travel[:, None])).abs()
        score = torch.where(off <= self.yaw_scan_max_off + 1e-6, gain / (1.0 + turn), torch.full_like(gain, -1.0))
        return heads[score.argmax(-1)]

    def _search_command(self, p, yaw, choice, reach_ok=None):
        cfg = self.cfg
        N, dev = self.N, p.device
        Hn = self.heads.shape[0]
        pos = p[:, None, :2] + self.offs[None]
        pi, hi = choice // Hn, choice % Hn
        h_sel = self.heads[hi]
        tgt = pos[torch.arange(N, device=dev), pi]
        vxy = tgt - p[:, :2]
        nrm = vxy.norm(dim=-1, keepdim=True)
        vxy = vxy / nrm.clamp(min=1e-6) * torch.minimum(nrm, torch.full_like(nrm, cfg.v_search_mps))
        herr = torch.atan2(torch.sin(h_sel - yaw), torch.cos(h_sel - yaw)).abs()
        # safety invariant: translate only along the camera heading, through a corridor known FREE in the map (no flight
        # into unseen space); v = 0 while turning toward a chosen move is therefore by design, not a stall
        go = (pi > 0) & (herr <= math.radians(cfg.fov_move_half_deg))
        if self.yaw_scan:                   # once a committed move has started (aligned with the corridor), the camera may
            go = (pi > 0) & ((herr <= math.radians(cfg.fov_move_half_deg)) | self.move_started)   # look elsewhere
        if reach_ok is not None:
            go = go & reach_ok
        if self.yaw_scan:
            self.move_started = self.move_started | go
        v = torch.zeros(N, 3, device=dev)
        v[:, :2] = torch.where(go[:, None], vxy, torch.zeros_like(vxy))
        return v, h_sel

    def _held_reach(self, t, p, lmap, blk):
        """Reachability of the held move only (8 corridor points), checked every step between recomputations."""
        N, dev = self.N, p.device
        Hn = self.heads.shape[0]
        pi = self.prev_choice // Hn
        if not self.cfg.reach_check:
            return torch.ones(N, dtype=torch.bool, device=dev)
        frac = torch.linspace(0.15, 1.0, 8, device=dev)
        off = self.offs[pi]                                                                        # [N, 2]
        seg = p[:, None, :2] + off[:, None, :] * frac[None, :, None]                               # [N, 8, 2]
        segz = torch.cat([seg, p[:, None, 2:3].expand(N, 8, 1)], -1)
        blkw = self._blocked(t, p, lmap, blk)
        return ~lmap.window_lookup(blkw, segz).any(-1) | (pi == 0)

    def subgoal(self, t, mode, p, yaw, belief, lmap, hfov, occluder=None, track_p=None, blk=None, entered=None,
                recover_wp=None):
        """Sub-goal for every env (spec 21.6 'mode-specific sub-goals'): SEARCH / RE_SEARCH = the chosen viewpoint
        (position, heading) with its search velocity; CONFIRM = hold, face the track; OBSERVE = the standoff point;
        FINAL = the stop point at d*. The viewpoint choice is recomputed for all envs every search_every_steps calls
        (no host sync); an env that has (re)entered search since the last recomputation holds still until the next
        one."""
        cfg = self.cfg
        N, dev = self.N, p.device
        prob, cxy, seen = belief.pooled(cfg.search_pool_m)
        srch = mode_in(mode, SEARCHING_MODES)
        if entered is not None:
            self.pending = self.pending | (entered & srch)
        every = max(1, int(cfg.search_every_steps))
        recompute = (self._k % every) == 0
        self._k += 1
        self.update_futility(p, yaw, prob, cxy, seen, hfov, occluder)
        if recompute:
            v_s, h_s = self._search(t, p, yaw, prob, cxy, seen, lmap, hfov, occluder, blk=blk, update_futility=False)
            self.pending = torch.zeros_like(self.pending)
        else:
            v_s, h_s = self._search_command(p, yaw, self.prev_choice, reach_ok=self._held_reach(t, p, lmap, blk))
        v_s = torch.where(self.pending[:, None], torch.zeros_like(v_s), v_s)
        h_s = torch.where(self.pending, yaw, h_s)
        if self.yaw_scan:                   # translating: point the camera at the best not-yet-seen belief sector
            moving = srch & ~self.pending & (v_s[:, :2].abs().sum(-1) > 0)
            h_s = torch.where(moving, self._scan_heading(p, yaw, prob, cxy, hfov, occluder, h_s), h_s)
        Hn = self.heads.shape[0]
        pos_s = p[:, :2] + self.offs[self.prev_choice // Hn]
        pos_s = torch.where(self.pending[:, None], p[:, :2], pos_s)          # 'turn and stay' (pi = 0) gives p itself
        xy, head = pos_s, h_s
        if track_p is not None:
            rel = track_p[:, :2] - p[:, :2]
            d = rel.norm(dim=-1)
            u = rel / d.clamp(min=1e-6)[:, None]
            brg = torch.atan2(rel[:, 1], rel[:, 0])
            xy = torch.where((mode == CONFIRM)[:, None], p[:, :2], xy)
            xy = torch.where((mode == OBSERVE)[:, None], track_p[:, :2] - u * cfg.observe_d_m, xy)
            xy = torch.where((mode == FINAL)[:, None], track_p[:, :2] - u * cfg.final_r_end_m, xy)
            head = torch.where(mode_in(mode, TRACKING_MODES), brg, head)
        if recover_wp is not None:          # RECOVER: the retrace waypoint, heading = motion direction; HOLD: stay
            rec = mode == RECOVER
            rel_w = recover_wp - p[:, :2]
            far = rel_w.norm(dim=-1) > 1e-3
            xy = torch.where(rec[:, None], recover_wp, xy)
            head = torch.where(rec & far, torch.atan2(rel_w[:, 1], rel_w[:, 0]), torch.where(rec, yaw, head))
            hold = mode == HOLD
            xy = torch.where(hold[:, None], p[:, :2], xy)
            head = torch.where(hold, yaw, head)
        scan = mode == SCAN                 # SCAN: stay, heading = the current yaw (the yaw rate is fixed in act())
        xy = torch.where(scan[:, None], p[:, :2], xy)
        head = torch.where(scan, yaw, head)
        v_s = torch.where(srch[:, None], v_s, torch.zeros_like(v_s))
        return SubGoal(xy=xy, heading=head, v_search=v_s)

    # ---- command ---------------------------------------------------------------------------------------------------
    def act(self, mode, p, yaw, track_p, track_v, sg: SubGoal, search_yaw_hold: bool = False, clearance=None, v=None, track_acc=None):
        """E_A command (O-frame velocity [N, 3], yaw rate [N]) from the mode, the track and the sub-goal. clearance [N]:
        map distance to the nearest occupied voxel (OBSERVE speed limit, when observe_clear_limit). v [N, 3]: the
        estimated vehicle velocity (required in FINAL by final_law 'hold': measured closing speed)."""
        cfg = self.cfg
        N, dev = self.N, p.device
        v_des = torch.zeros(N, 3, device=dev)
        yaw_target = yaw.clone()
        srch = mode_in(mode, SEARCHING_MODES)
        v_des = torch.where(srch[:, None], sg.v_search, v_des)
        if not search_yaw_hold:                 # search_yaw_hold: scripted 'blind' control behaviour only
            yaw_target = torch.where(srch, sg.heading, yaw_target)
        rel = track_p - p
        d = rel[:, :2].norm(dim=-1)
        bearing = torch.atan2(rel[:, 1], rel[:, 0])
        trk = mode_in(mode, TRACKING_MODES)
        yaw_target = torch.where(trk, bearing, yaw_target)
        u = rel[:, :2] / d.clamp(min=1e-6)[:, None]
        if cfg.confirm_track_ff:
            v_des[:,:2] = torch.where((mode == CONFIRM)[:,None], track_v[:,:2], v_des[:,:2])
        obs = mode == OBSERVE
        vo = (cfg.observe_gain * (d - cfg.observe_d_m)).clamp(-cfg.observe_vmax, cfg.observe_vmax)
        if cfg.observe_clear_limit and clearance is not None:
            cap = (cfg.observe_clear_k * (clearance - cfg.observe_clear_margin_m)).clamp(min=0.0, max=cfg.observe_vmax)
            vo = torch.maximum(torch.minimum(vo, cap), -cap)
        v_obs = u * vo[:, None]
        if cfg.observe_track_ff:            # standoff in the target's frame (moving target, 2026-12-02)
            v_obs = track_v[:, :2] + v_obs
        v_des[:, :2] = torch.where(obs[:, None], v_obs, v_des[:, :2])
        fin = mode == FINAL
        if cfg.final_law == "legacy":
            d_eff = d - self.v_close_prev * cfg.latency_s
            vc = torch.sqrt((cfg.final_v_term ** 2 + 2 * cfg.final_a_f * (d_eff - cfg.final_r_end_m)).clamp(min=0.0))
            vc = torch.minimum(vc, torch.full_like(vc, cfg.final_vmax))
            vc = torch.where(d_eff <= cfg.final_r_end_m, torch.zeros_like(vc), vc)
        elif cfg.final_law == "hold":
            if v is None:
                if bool(fin.any()):
                    raise ValueError("final_law 'hold' needs the estimated velocity v in FINAL")
                v_c = torch.zeros_like(d)
            else:
                v_c = ((v[:, :2] - track_v[:, :2]) * u).sum(-1)
            vc = final_hold_speed(d, v_c, cfg)
        else:
            raise ValueError("unknown final_law %r" % cfg.final_law)
        v_des[:, :2] = torch.where(fin[:, None], track_v[:, :2] + u * vc[:, None], v_des[:, :2])
        self.v_close_prev = torch.where(fin, vc, torch.zeros_like(vc))
        rec = mode == RECOVER               # retrace toward the sub-goal waypoint at <= recover_v_mps, facing the motion
        v_rec, _ = self.recover_hold_command(mode, p, yaw, sg)
        v_des[:, :2] = torch.where(rec[:, None], v_rec[:, :2], v_des[:, :2])
        yaw_target = torch.where(rec, sg.heading, yaw_target)
        if track_acc is not None:
            v_des[:,:2] += torch.where(trk[:,None],track_acc[:,:2]*cfg.follow_acc_ff_s,torch.zeros_like(v_des[:,:2]))
        dy = torch.atan2(torch.sin(yaw_target - yaw), torch.cos(yaw_target - yaw))
        yaw_rate = (cfg.yaw_gain * dy).clamp(-cfg.yaw_rate_max, cfg.yaw_rate_max)
        if v is not None:
            rv = track_v[:,:2]-v[:,:2]
            bearing_rate = (rel[:,0]*rv[:,1]-rel[:,1]*rv[:,0])/d.square().clamp(min=.25)
            yaw_rate = torch.where(trk,(yaw_rate+bearing_rate).clamp(-cfg.yaw_rate_max,cfg.yaw_rate_max),yaw_rate)
        scan = mode == SCAN                 # SCAN: zero translation (v_des stays 0), constant yaw rate
        yaw_rate = torch.where(scan, torch.full_like(yaw_rate, scan_rate(cfg)), yaw_rate)
        return v_des, yaw_rate


    def recover_hold_command(self, mode, p, yaw, sg: SubGoal):
        """D's own command in RECOVER (retrace toward sg.xy at <= recover_v_mps, yaw toward sg.heading) and HOLD (zero),
        pure (no state change). act() uses it for RECOVER; pipeline.command applies it to any requester when
        PipelineConfig.enforce_recover_hold. Returns (v [N, 3] O-frame, yaw rate [N]); other modes: zeros."""
        cfg = self.cfg
        rec = mode == RECOVER
        rel_w = sg.xy - p[:, :2]
        dw = rel_w.norm(dim=-1)
        vr = torch.minimum(torch.full_like(dw, cfg.recover_v_mps), cfg.recover_gain * dw)
        v = torch.zeros(p.shape[0], 3, device=p.device, dtype=p.dtype)
        v[:, :2] = torch.where(rec[:, None], rel_w / dw.clamp(min=1e-6)[:, None] * vr[:, None], v[:, :2])
        dy = torch.atan2(torch.sin(sg.heading - yaw), torch.cos(sg.heading - yaw))
        yr = torch.where(rec, (cfg.yaw_gain * dy).clamp(-cfg.yaw_rate_max, cfg.yaw_rate_max), torch.zeros_like(dy))
        return v, yr


class PlannerA:
    """Thin wrapper with the previous call signature: D (ModeMachine) -> E_A (LocalMotionA) -> STOP-HOLD latch.
    The detection of this step is read from the track (t_last == t); a caller with a DetectorOutput should use
    pipeline.VNextPipeline instead, which feeds the confidence-thresholded detection directly."""

    def __init__(self, num_envs: int, cfg: PlannerConfig = PlannerConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.modes = ModeMachine(num_envs, cfg, device=device)
        self.motion = LocalMotionA(num_envs, cfg, device=device)

    # attributes of the previous class, forwarded
    @property
    def mode(self):
        return self.modes.mode

    @property
    def mode_since(self):
        return self.modes.mode_since

    def __getattr__(self, name):
        if name in ("reach_inflate_m", "reach_free_sphere_m", "reach_inflate_z_m", "futile", "prev_choice",
                    "commit_until", "v_close_prev"):
            return getattr(self.__dict__["motion"], name)
        raise AttributeError(name)

    def __setattr__(self, name, value):
        if name in ("reach_inflate_m", "reach_free_sphere_m", "reach_inflate_z_m"):
            setattr(self.motion, name, value)
        else:
            object.__setattr__(self, name, value)

    def reset(self, env_ids):
        self.modes.reset(env_ids)
        self.motion.reset(env_ids)

    def step(self, t: float, p, v, yaw, track, belief, lmap, hfov: float, occluder=None, box_clipped=None,
             search_yaw_hold: bool = False):
        N, dev = self.N, p.device
        det_now = track.active & (track.t_last >= float(t) - 1e-3)   # t_last is float32
        clipped = box_clipped if box_clipped is not None else torch.zeros(N, dtype=torch.bool, device=dev)
        self.modes.update(t, det_now=det_now, clipped=clipped & det_now, track_active=track.active,
                          track_p=track.x[:, :3], track_v=track.x[:, 3:], p_est=p, belief=belief, yaw=yaw)
        sg = self.motion.subgoal(t, self.modes.mode, p, yaw, belief, lmap, hfov, occluder, track.x[:, :3],
                                 entered=self.modes.entered)
        v_des, yaw_rate = self.motion.act(self.modes.mode, p, yaw, track.x[:, :3], track.x[:, 3:], sg,
                                          search_yaw_hold=search_yaw_hold, v=v)
        # the previous signature carries no box range: the corrected track's centre distance stands in for r_now here
        # (the pipeline uses this frame's box measurement)
        r_now = (track.x[:, :3] - p).norm(dim=-1)
        return self.modes.stop_hold(v_des, yaw_rate, p_est=p, v_est=v, yaw=yaw, track_p=track.x[:, :3],
                                    det_now=det_now, clipped=clipped & det_now, r_now=r_now, track_v=track.x[:, 3:])


class PrivilegedTeacherA:
    """Simulation-only expert labels. Never an actor input or a deployable API.

    SEARCH/RE_SEARCH use E_A unchanged. Target GT is used only after a confirmed
    deployable detection in a tracking mode (D-2026-12-02-1). The expert latch is
    kept separate from the student's latch, map, belief and observation state.
    """
    # Breadcrumb trailing (opt-in, DEV 2026-12-04, user-approved step 1; FINAL_DIAG / UNK_DIAG records): in FINAL, while
    # the DEPLOYABLE track is farther than trail_min_d_m and moving, steer toward the track's own position delta s ago
    # instead of the straight line to the target. Every quantity of this branch is deployable (track history, track
    # velocity, estimated pose); no GT. trail_dt_s is the act() call period.
    TRAIL_MIN_D_M = 1.0
    TRAIL_MAX_S = 3.0
    TRAIL_GAIN = 0.8

    def __init__(self,num_envs,cfg=PlannerConfig(),device=None,*,trailing_approach=False,trail_follow=False,
                 trail_dt_s=0.1):
        self.motion=LocalMotionA(num_envs,cfg,device=device)
        self.cfg=cfg
        self.trailing_approach = bool(trailing_approach)
        self.latched=torch.zeros(num_envs,dtype=torch.bool,device=device)
        self.trail_follow = bool(trail_follow)
        self.trail_dt_s = float(trail_dt_s)
        if self.trail_follow:
            H = int(round(self.TRAIL_MAX_S / self.trail_dt_s)) + 1
            self.crumbs = torch.zeros(num_envs, H, 2, device=device)       # [N, H, 2] track xy, index 0 = newest
            self.n_crumbs = torch.zeros(num_envs, dtype=torch.long, device=device)

    def reset(self, env_ids):
        self.motion.reset(env_ids)
        self.latched[env_ids] = False
        if self.trail_follow:
            self.crumbs[env_ids] = 0.0
            self.n_crumbs[env_ids] = 0

    def breadcrumb(self, p, track_p, track_v):
        """(p_ref [N, 2], delta_steps [N]): the stored track position delta ago, delta = clamp((d - final_hold_target)
        / |track_v|, 0, TRAIL_MAX_S) with d the estimated distance to the track (deployable inputs only); the oldest
        stored position when the history is shorter."""
        d = (track_p[:, :2] - p[:, :2]).norm(dim=-1)
        sp = track_v[:, :2].norm(dim=-1).clamp(min=1e-6)
        hold = self.cfg.final_r_end_m if self.cfg.final_hold_target_m is None else self.cfg.final_hold_target_m
        delay = ((d - hold) / sp).clamp(0.0, self.TRAIL_MAX_S)
        k = torch.round(delay / self.trail_dt_s).long()
        k = torch.minimum(k, (self.n_crumbs - 1).clamp(min=0))
        ar = torch.arange(p.shape[0], device=p.device)
        return self.crumbs[ar, k], k

    def act(self,*,mode,confirmed,p,v,yaw,track_p,track_v,subgoal,target_p,target_v,target_acc,det_now,clipped):
        if self.trail_follow:                   # deployable track history (every call, every mode)
            self.crumbs = torch.cat([track_p[:, None, :2], self.crumbs[:, :-1]], 1)
            self.n_crumbs = (self.n_crumbs + 1).clamp(max=self.crumbs.shape[1])
        known=mode_in(mode,(OBSERVE,FINAL))&confirmed
        tp=torch.where(known[:,None],target_p,track_p)
        tv=torch.where(known[:,None],target_v,track_v)
        ta=torch.where(known[:,None],target_acc,torch.zeros_like(target_acc))
        vel,yr=self.motion.act(mode,p,yaw,tp,tv,subgoal,v=v,track_acc=ta)
        rel=tp-p; d=rel[:,:2].norm(dim=-1)
        close=((v[:,:2]-tv[:,:2])*rel[:,:2]/d.clamp(min=1e-6)[:,None]).sum(-1)
        self.latched &= (mode==FINAL)&known
        self.latched |= (mode==FINAL)&known&det_now&~clipped&(d<=self.cfg.final_r_end_m)&(close.abs()<=self.cfg.latch_v_settle)
        if self.trailing_approach:
            # Face the target while approaching its trailing side, so following
            # motion is more compatible with the camera's observed free space.
            # The measured-map filter still checks every requested maneuver.
            speed = tv[:, :2].norm(dim=-1)
            offset = -rel[:, :2] / d.clamp(min=1e-6)[:, None]
            behind = -tv[:, :2] / speed.clamp(min=1e-6)[:, None]
            alignment = (offset * behind).sum(-1)
            cross = offset[:, 0]*behind[:, 1] - offset[:, 1]*behind[:, 0]
            angle = torch.atan2(cross, alignment)
            tangent = torch.stack([-offset[:, 1], offset[:, 0]], -1)
            orbit = (.8*angle).clamp(-1., 1.)
            arrange = ((mode == OBSERVE) | (alignment < .5)) & ~self.latched
            standoff = (self.cfg.observe_gain*(d-self.cfg.observe_d_m)).clamp(
                -self.cfg.observe_vmax, self.cfg.observe_vmax)
            radial = torch.where(arrange, standoff, final_hold_speed(d, close, self.cfg))
            trial = (tv[:, :2] - offset*radial[:, None] + tangent*orbit[:, None]
                     + ta[:, :2]*self.cfg.follow_acc_ff_s)
            # Once latched, retain the hold radius rather than asking to return
            # to OBSERVE's standoff. Unconfirmed/slow targets keep the fallback.
            use = known & (speed > .2)
            vel = vel.clone()
            vel[:, :2] = torch.where(use[:, None], trial, vel[:, :2])
            if self.trail_follow:
                p_ref, k_ref = self.breadcrumb(p, track_p, track_v)
                tvd = track_v[:, :2]
                d_trk = (track_p[:, :2] - p[:, :2]).norm(dim=-1)
                corr = self.TRAIL_GAIN * (p_ref - p[:, :2])
                corr = corr * (self.cfg.final_vmax / corr.norm(dim=-1, keepdim=True).clamp(min=1e-9)).clamp(max=1.0)
                crumb = (known & (mode == FINAL) & ~self.latched & (tvd.norm(dim=-1) > .2)
                         & (d_trk > self.TRAIL_MIN_D_M) & (self.n_crumbs > 1))
                vel[:, :2] = torch.where(crumb[:, None], tvd + corr, vel[:, :2])
                if DG.SINK is not None:
                    DG.emit("teacher_crumb", crumb=crumb, p_ref=p_ref, k_ref=k_ref, d_trk=d_trk)
            if DG.SINK is not None:            # opt-in diagnosis (diag.py); read-only, default OFF
                DG.emit("teacher_trailing", d=d, close=close, alignment=alignment, angle=angle, arrange=arrange,
                        radial=radial, orbit=orbit, use=use, latched=self.latched)
        return vel,yr,known
