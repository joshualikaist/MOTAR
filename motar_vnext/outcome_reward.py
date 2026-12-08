"""Outcome judgement and reward for MOTAR vNext (spec 21.1 and 21.9).

Outcome priority (user rule 2026-11-30: a miss is a miss of the target drone only; every obstacle must be avoided):
CRASH (obstacle) > TARGET_COLLISION (centre distance <= 0.30 m) > OUT_OF_BOUNDS > SUCCESS / SAFE_MISS (stop-and-hold)
> TIMEOUT.

D-2026-12-04-2 (user 2026-12-04, new runs only): CONTACT (centre distance <= 0.40 m) is no longer a failure outcome.
It is reported on every episode by ContactRecorder (steps, onsets, and who closed the distance: our vehicle or the
target, from the closing-speed components on the line of sight at contact onset). Contact never ends an episode, never
pays a reward, and a contact step still breaks a running stop-and-hold (the follow band stays (0.40, 0.70]; see
OutcomeTracker.step). The CONTACT outcome code remains for replays of runs recorded before the decision
(OutcomeConfig.contact_terminal=True restores CRASH > CONTACT > OUT_OF_BOUNDS > ...). The relative-speed limit of the
hold is 0.30 m/s (was 0.15 m/s, carried over from the static-target rule D-2026-11-30-2).

D-2026-12-04-3 (user 2026-12-04, amends D-2026-12-04-2): centre distance <= TARGET_COLLISION_R_M (0.30 m, provisional,
to be replaced by the vehicle team's measured prop-tip reach, request R5-3; simulation: the two collision shapes
overlap) IS a failure, outcome TARGET_COLLISION, judged right after obstacle CRASH and before every other outcome. It
ends the episode with the terminal reward r_target_collision. 0.30 m < distance <= 0.40 m stays the reported CONTACT
flag (close approach), not a failure.

D-2026-12-04-4 (user 2026-12-04): a small capped per-step shaping penalty applies while the centre distance is in
(0.30, 0.40] m (RewardConfig.k_close / cap_close / close_band_m), so the policy itself learns not to close in; the
safety filter stays an auxiliary backstop. A contact step during a hold restarts the hold (as implemented), and the
TARGET_COLLISION terminal reward stays -15.

D-2026-12-04-7 (user 2026-12-04, new runs only): the SAFE_MISS hold in (0.70, 0.85] m counts a step only if the drone is
not closing on the target, range rate >= -OutcomeConfig.safe_miss_max_closing_mps (0.05 m/s, provisional). The range
rate is the per-step change of the judged centre distance over dt, (d_t - d_{t-1}) / dt, from the distances the caller
passes. The decision compares the change itself, d_t - d_{t-1} < -(limit * dt) = closing, so it needs only one
elementwise IEEE subtraction and a comparison with a scalar: identical on CPU and CUDA for identical inputs (no
division, whose CUDA scalar path multiplies by the reciprocal; no TF32-sensitive op). A closing step restarts the
SAFE_MISS hold and the episode continues, so it can still become SUCCESS. The first judged step after a reset has no
previous distance; it is not judged as closing (no evidence), so a completed hold still needs every later step of the
hold to be non-closing. OutcomeConfig.safe_miss_closing_gate=False replays the previous rule exactly. SUCCESS,
TARGET_COLLISION, contact, CRASH, rewards and the legacy band/majority path are unchanged.

watch_v1 (user decision 2026-12-07, opt-in: OutcomeConfig.success_rule='watch_v1'; the default 'follow' keeps every rule
above byte for byte). A step is WATCHING when, judged on GT at the post-step pose: the step is safe (no crash, contact,
target collision or out-of-bounds), watch_r_min_m (0.40) <= centre distance <= watch_r_max_m (0.80), the target is
FULLY in frame (all 8 corners of its oriented body box project in front of the camera and inside the full-resolution
image with watch_margin_px) and its line of sight is unblocked (watch_los). SUCCESS when the cumulative (not
consecutive) count of watching steps reaches ceil(watch_s / dt) (10 at 1 s, 0.1 s). There is no FINAL-mode, latch,
relative-speed or detector requirement and no SAFE_MISS outcome; TARGET_COLLISION, CRASH, OUT_OF_BOUNDS and TIMEOUT
are unchanged (priority CRASH > TARGET_COLLISION > OUT_OF_BOUNDS > SUCCESS > TIMEOUT). The bench computes the geometry
(bench.gt_target_watch_geometry); WatchJudge holds the predicate and the per-episode counters. RewardConfig
reward_version='simple_v1' (approach after first sight, first_sight, watch, terminal, time) goes with it.

simple_search_v1 (D-2026-12-08-2, DEV, opt-in): simple_v1 unchanged plus one deployable search term (RewardConfig
comments). It needs the step's belief mass_ruled_out, the pipeline detection flag and the start-up SCAN override flag
(RewardComputer.step scan_override); it uses no ground truth.

Ground truth may be used here (judgement and reward only). Nothing in this module is an actor input.
All tensors are batched over environments [N]. Pure torch, CPU or CUDA.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch

NONE, CRASH, CONTACT, OUT_OF_BOUNDS, SUCCESS, SAFE_MISS, TIMEOUT = -1, 0, 1, 2, 3, 4, 5
# FINAL_REACHED (2026-12-01, X2-F review r2 item 1): the bench option end_at_final ends an episode at FINAL_APPROACH
# entry; priority CRASH > CONTACT > OUT_OF_BOUNDS > FINAL_REACHED > TIMEOUT (bench.run_batch). No terminal reward.
FINAL_REACHED = 6
# TARGET_COLLISION (D-2026-12-04-3): our vehicle and the target collide (centre distance <= target_collision_r_m)
TARGET_COLLISION = 7
OUTCOME_NAMES = ("crash", "contact", "out_of_bounds", "success", "safe_miss", "timeout", "final_reached",
                 "target_collision")
# D-2026-12-04-3: provisional; replace with the measured prop-tip reach (vehicle team request R5-3) when it arrives
TARGET_COLLISION_R_M = 0.30
# OutcomeConfig.success_rule values: 'follow' = the stop-and-hold rule (default, unchanged); 'watch_v1' = 2026-12-07
SUCCESS_RULES = ("follow", "watch_v1")
WATCH_LOS_MODES = ("corners", "centre")
# bench.gt_target_watch_geometry output; every value is a [N] bool tensor (GT, judgement / reward only)
WATCH_GEOMETRY_KEYS = ("centre_in_frame", "box_in_frame", "centre_los", "corners_los")


@dataclass(frozen=True)
class OutcomeConfig:
    contact_r_m: float = 0.40          # [user 2026-11-30, D-2026-11-30-3]
    success_r_m: float = 0.70          # [user 2026-11-30, D-2026-11-30-2]
    safe_miss_r_m: float = 0.85        # provisional (D-2026-11-30-4)
    stop_speed_mps: float = 0.30       # D-2026-12-04-2 (user 2026-12-04); 0.15 before, recorded runs keep 0.15
    hold_s: float = 1.0                # D-2026-12-02-2: follow for 1 s after rule-stop entry
    hold_entry_r_m: float | None = 0.60 # None replays the former band/majority rule (set hold_s=2 explicitly)
    det_frac_min: float = 0.80
    zone_window_s: float = 1.0         # majority window when the hold straddles 0.70 m
    dt: float = 0.1
    # D-2026-12-04-2: contact is reported (ContactRecorder), not an outcome. True = the pre-decision rule (CONTACT ends
    # the episode as a failure, priority CRASH > CONTACT > OUT_OF_BOUNDS), for replays of runs recorded before it.
    contact_terminal: bool = False
    # D-2026-12-04-3: centre distance <= this is the TARGET_COLLISION failure (None = no such outcome). Ignored with
    # contact_terminal=True: the pre-decision rule had one CONTACT failure at contact_r_m, which contains it.
    target_collision_r_m: float | None = 0.30   # = TARGET_COLLISION_R_M (a literal so the design page reads it; tested)
    # D-2026-12-04-7: a SAFE_MISS hold step needs range rate (d_t - d_{t-1}) / dt >= -safe_miss_max_closing_mps (not
    # closing on the target); a closing step restarts the SAFE_MISS hold. False = the previous rule (replays).
    safe_miss_closing_gate: bool = True
    safe_miss_max_closing_mps: float = 0.05     # provisional (D-2026-12-04-7)
    # watch_v1 (user decision 2026-12-07; module docstring). 'follow' = everything above, unchanged. With 'watch_v1' the
    # follow / SAFE_MISS fields above are not used (contact_r_m and target_collision_r_m still are, through the bench).
    success_rule: str = "follow"
    watch_r_min_m: float = 0.40         # centre distance band of a watching step, both ends inclusive
    watch_r_max_m: float = 0.80
    watch_s: float = 1.0                # cumulative watching time for SUCCESS -> ceil(watch_s / dt) steps
    watch_margin_px: float = 8.0        # every box corner (and, for the diagnostics, the centre) at least this many
                                        # pixels inside the 624 x 468 full-resolution image
    watch_min_depth_m: float = 0.05     # every corner at least this far in front of the camera (optical z)
    # 'corners' = the camera -> target-centre ray AND the 8 camera -> box-corner rays are unblocked (the same point set
    # as the frame test, so a target half hidden behind a bar is not 'watched'); 'centre' = the centre ray only
    # (bench.gt_target_visible's test)
    watch_los: str = "corners"
    watch_near_m: float = 1.0           # diagnostics only: distance-lost steps up to this range are also counted apart

    def __post_init__(self):
        if self.success_rule not in SUCCESS_RULES:
            raise ValueError("unknown success_rule %r" % (self.success_rule,))
        if self.watch_los not in WATCH_LOS_MODES:
            raise ValueError("unknown watch_los %r" % (self.watch_los,))
        vals = (self.watch_r_min_m, self.watch_r_max_m, self.watch_s, self.watch_margin_px, self.watch_min_depth_m,
                self.watch_near_m)
        if not all(math.isfinite(float(x)) for x in vals):
            raise ValueError("watch_v1 parameters must be finite")
        if not (0.0 < self.watch_r_min_m < self.watch_r_max_m) or self.watch_s <= 0 or self.watch_margin_px < 0 \
                or self.watch_min_depth_m <= 0:
            raise ValueError("watch_v1 needs 0 < watch_r_min_m < watch_r_max_m, watch_s > 0, margin >= 0, depth > 0")


# per-episode contact attribution (D-2026-12-04-2): who closed the distance at contact onset
CONTACT_BY_NONE, CONTACT_BY_OWN, CONTACT_BY_TARGET = 0, 1, 2
CONTACT_BY_NAMES = ("none", "own", "target")


def contact_closing_speeds(los_vec, v_own, v_target):
    """Closing-speed components on the line of sight (GT, judgement / reporting only).

    los_vec [N, 3] = p_target - p_own; u = los_vec / |los_vec|. own = v_own . u (> 0: our vehicle moves toward the
    target), target = -v_target . u (> 0: the target moves toward our vehicle). own + target = -d|los|/dt, the rate at
    which the centre distance closes."""
    u = los_vec / los_vec.norm(dim=-1, keepdim=True).clamp(min=1e-9)
    return (v_own * u).sum(-1), -(v_target * u).sum(-1)


def swept_min_distance(rel_prev, rel_now):
    """Closest centre distance over one step with both bodies' motion linearised (the segment rel_prev -> rel_now of
    the relative position, as the Isaac task's swept capture test), so a fast pass cannot tunnel between samples."""
    seg = rel_now - rel_prev
    tc = (-(rel_prev * seg).sum(-1) / (seg * seg).sum(-1).clamp(min=1e-9)).clamp(0.0, 1.0)
    return (rel_prev + tc[..., None] * seg).norm(dim=-1)


class ContactRecorder:
    """Per-episode CONTACT record (D-2026-12-04-2). Contact = centre distance <= contact_r_m (the caller's test, the
    same one that used to end the episode). Per environment: contact steps, contact onsets (a step in contact after a
    step not in contact), onsets attributed to our vehicle / to the target, and the first onset's attribution, closing
    speeds and time. Attribution at onset: the larger closing-speed component (contact_closing_speeds) on the line of
    sight of the last pre-contact sample (the caller passes it, so a fast pass that crosses the centre within one step
    is still attributed with the approach geometry); a tie goes to our vehicle. Both components are recorded, so
    another attribution rule can be applied afterwards. D-2026-12-04-3: the first TARGET_COLLISION step (the caller's
    collision mask) gets the same attribution record (collision_by, collision_own_close / collision_target_close).
    Nothing here is an actor or reward input."""

    def __init__(self, num_envs: int, device=None):
        self.N = num_envs
        z = lambda: torch.zeros(num_envs, dtype=torch.long, device=device)   # noqa: E731
        self.steps, self.onsets, self.own_onsets, self.target_onsets = z(), z(), z(), z()
        self.first_by = z()
        self.first_own_close = torch.full((num_envs,), float("nan"), device=device)
        self.first_target_close = torch.full((num_envs,), float("nan"), device=device)
        self.first_t = torch.full((num_envs,), float("nan"), device=device)
        self.prev = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.collision_by = z()
        self.collision_own_close = torch.full((num_envs,), float("nan"), device=device)
        self.collision_target_close = torch.full((num_envs,), float("nan"), device=device)

    def reset(self, env_ids):
        for x in (self.steps, self.onsets, self.own_onsets, self.target_onsets, self.first_by, self.collision_by):
            x[env_ids] = 0
        for x in (self.first_own_close, self.first_target_close, self.first_t, self.collision_own_close,
                  self.collision_target_close):
            x[env_ids] = float("nan")
        self.prev[env_ids] = False

    def step(self, contact, los_vec, v_own, v_target, alive=None, t=None, collision=None):
        """contact [N] bool; los_vec [N, 3] = p_target - p_own at the last pre-contact sample (start of the step);
        v_own, v_target [N, 3] true velocities. alive None = every env. collision [N] bool or None: the
        TARGET_COLLISION test of this step (D-2026-12-04-3; a collision step is also a contact step for the caller).
        Returns the onset mask [N]."""
        live = torch.ones_like(contact) if alive is None else alive
        c = contact & live
        onset = c & ~self.prev
        own, tgt = contact_closing_speeds(los_vec, v_own, v_target)
        by_own = own >= tgt
        first = onset & (self.onsets == 0)
        self.steps += c.long()
        self.onsets += onset.long()
        self.own_onsets += (onset & by_own).long()
        self.target_onsets += (onset & ~by_own).long()
        self.first_by = torch.where(first, torch.where(by_own, torch.full_like(self.first_by, CONTACT_BY_OWN),
                                                       torch.full_like(self.first_by, CONTACT_BY_TARGET)),
                                    self.first_by)
        self.first_own_close = torch.where(first, own.to(self.first_own_close.dtype), self.first_own_close)
        self.first_target_close = torch.where(first, tgt.to(self.first_target_close.dtype), self.first_target_close)
        if t is not None:
            self.first_t = torch.where(first, torch.full_like(self.first_t, float(t)), self.first_t)
        if collision is not None:
            col = collision & live & (self.collision_by == CONTACT_BY_NONE)
            self.collision_by = torch.where(col, torch.where(by_own, torch.full_like(self.collision_by, CONTACT_BY_OWN),
                                                             torch.full_like(self.collision_by, CONTACT_BY_TARGET)),
                                            self.collision_by)
            self.collision_own_close = torch.where(col, own.to(self.collision_own_close.dtype), self.collision_own_close)
            self.collision_target_close = torch.where(col, tgt.to(self.collision_target_close.dtype),
                                                      self.collision_target_close)
        self.prev = torch.where(live, c, self.prev)
        return onset

    def records(self) -> dict:
        """Per-env tensors (CPU) for result dictionaries; 'contact' = the episode had at least one contact step."""
        return {"contact": (self.steps > 0).cpu(), "contact_steps": self.steps.cpu(),
                "contact_onsets": self.onsets.cpu(), "contact_own_onsets": self.own_onsets.cpu(),
                "contact_target_onsets": self.target_onsets.cpu(), "contact_first_by": self.first_by.cpu(),
                "contact_first_own_close_mps": self.first_own_close.cpu(),
                "contact_first_target_close_mps": self.first_target_close.cpu(),
                "contact_first_t_s": self.first_t.cpu(), "target_collision_by": self.collision_by.cpu(),
                "target_collision_own_close_mps": self.collision_own_close.cpu(),
                "target_collision_target_close_mps": self.collision_target_close.cpu()}


def summarise_contacts(rec: dict) -> dict:
    """Episode-level contact summary of ContactRecorder.records() (or the same keys of a bench result)."""
    n = int(rec["contact"].numel())
    ep = rec["contact"].bool()
    by = rec["contact_first_by"]
    return {"episodes": n, "contact_episodes": int(ep.sum()),
            "contact_episode_share": float(ep.float().mean()) if n else None,
            "first_by_own": int((ep & (by == CONTACT_BY_OWN)).sum()),
            "first_by_target": int((ep & (by == CONTACT_BY_TARGET)).sum()),
            "onsets": int(rec["contact_onsets"].sum()), "own_onsets": int(rec["contact_own_onsets"].sum()),
            "target_onsets": int(rec["contact_target_onsets"].sum()), "contact_steps": int(rec["contact_steps"].sum()),
            "target_collision_by_own": int((rec["target_collision_by"] == CONTACT_BY_OWN).sum())
            if "target_collision_by" in rec else None,
            "target_collision_by_target": int((rec["target_collision_by"] == CONTACT_BY_TARGET).sum())
            if "target_collision_by" in rec else None}


class WatchJudge:
    """watch_v1 predicate and per-episode counters (user decision 2026-12-07; GT, judgement and reward only, never an
    actor or latch input).

    step() per env: watching = alive & safe & band & frame & los, with band = watch_r_min_m <= d <= watch_r_max_m,
    frame = geometry['box_in_frame'] (all 8 oriented box corners in front of the camera and inside the image with the
    margin) and los = geometry['centre_los'] (& geometry['corners_los'] when watch_los == 'corners').
    sighted = alive & frame & los (the target fully in frame with its line of sight unblocked, at any distance; the
    simple_v1 reward's first sight). watch_steps is CUMULATIVE over the episode (never reset by a lost step).
    Counters of steps that are not watching, each 'lost only to' one cause (every other condition holds):
      lost_frame            safe & band & los & ~frame (a corner out of frame / margin or behind the camera)
      lost_frame_corner     lost_frame & centre_in_frame (the centre was in frame with the same margin)
      lost_occlusion        safe & band & frame & ~los
      lost_occlusion_corner lost_occlusion & centre_los (only a corner ray blocked; watch_los 'corners' only)
      lost_distance         safe & frame & los & ~band (any distance; d < watch_r_min_m is contact with the defaults)
      lost_distance_near    lost_distance & d <= watch_near_m
      lost_unsafe           band & frame & los & ~safe (crash / contact / target collision / out of bounds)
    first_sight_step / first_watch_step: index of the first sighted / watching judged step since reset (-1 = never)."""

    COUNTERS = ("watch_steps", "lost_frame", "lost_frame_corner", "lost_occlusion", "lost_occlusion_corner",
                "lost_distance", "lost_distance_near", "lost_unsafe", "band_safe_steps")

    def __init__(self, num_envs: int, cfg: OutcomeConfig, device=None):
        if not (math.isfinite(cfg.dt) and cfg.dt > 0):
            raise ValueError("dt must be finite and positive")
        self.cfg, self.N = cfg, num_envs
        self.steps_needed = max(1, int(math.ceil(cfg.watch_s / cfg.dt - 1e-9)))
        for name in self.COUNTERS:
            setattr(self, name, torch.zeros(num_envs, dtype=torch.long, device=device))
        self.step_index = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.first_sight_step = torch.full((num_envs,), -1, dtype=torch.long, device=device)
        self.first_watch_step = torch.full((num_envs,), -1, dtype=torch.long, device=device)
        self.watching = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.sighted = torch.zeros(num_envs, dtype=torch.bool, device=device)

    def reset(self, env_ids):
        for name in self.COUNTERS + ("step_index",):
            getattr(self, name)[env_ids] = 0
        self.first_sight_step[env_ids] = -1
        self.first_watch_step[env_ids] = -1
        self.watching[env_ids] = False
        self.sighted[env_ids] = False

    def _check(self, safe, target_dist, geometry, alive):
        if not isinstance(geometry, dict) or set(geometry) != set(WATCH_GEOMETRY_KEYS):
            raise ValueError("watch_v1 requires the GT watch geometry %s" % (WATCH_GEOMETRY_KEYS,))
        for name, value in list(geometry.items()) + [("safe", safe)] + ([] if alive is None else [("alive", alive)]):
            if not isinstance(value, torch.Tensor) or value.dtype != torch.bool or value.shape != (self.N,):
                raise ValueError("watch_v1 input %s must be a bool tensor of shape (%d,)" % (name, self.N))
        if not isinstance(target_dist, torch.Tensor) or target_dist.shape != (self.N,):
            raise ValueError("watch_v1 target_dist must have shape (%d,)" % self.N)

    def step(self, *, safe, target_dist, geometry, alive=None):
        """Returns (watching [N], sighted [N]); updates the counters of live envs only."""
        self._check(safe, target_dist, geometry, alive)
        c = self.cfg
        live = torch.ones_like(safe) if alive is None else alive
        band = (target_dist >= c.watch_r_min_m) & (target_dist <= c.watch_r_max_m)
        frame = geometry["box_in_frame"]
        corners_ok = geometry["corners_los"] if c.watch_los == "corners" else torch.ones_like(frame)
        los = geometry["centre_los"] & corners_ok
        safe_l = safe & live
        watching = safe_l & band & frame & los
        sighted = live & frame & los
        lost_frame = safe_l & band & los & ~frame
        lost_occ = safe_l & band & frame & ~los
        lost_dist = safe_l & frame & los & ~band
        upd = {"watch_steps": watching, "lost_frame": lost_frame,
               "lost_frame_corner": lost_frame & geometry["centre_in_frame"],
               "lost_occlusion": lost_occ, "lost_occlusion_corner": lost_occ & geometry["centre_los"],
               "lost_distance": lost_dist, "lost_distance_near": lost_dist & (target_dist <= c.watch_near_m),
               "lost_unsafe": live & ~safe & band & frame & los, "band_safe_steps": safe_l & band}
        for name, mask in upd.items():
            setattr(self, name, getattr(self, name) + mask.long())
        self.first_sight_step = torch.where(sighted & (self.first_sight_step < 0), self.step_index, self.first_sight_step)
        self.first_watch_step = torch.where(watching & (self.first_watch_step < 0), self.step_index, self.first_watch_step)
        self.step_index = self.step_index + live.long()
        self.watching, self.sighted = watching, sighted
        return watching, sighted

    def records(self) -> dict:
        """Per-env CPU tensors for result dictionaries, keys prefixed 'watch_'."""
        out = {("watch_" + k if not k.startswith("watch_") else k): getattr(self, k).cpu() for k in self.COUNTERS}
        out.update(watch_first_sight_step=self.first_sight_step.cpu(), watch_first_watch_step=self.first_watch_step.cpu(),
                   watch_steps_needed=self.steps_needed)
        return out


class OutcomeTracker:
    """Per-environment stop-and-hold state and the prioritised outcome (success_rule 'follow'), or the watch_v1 rule."""

    def __init__(self, num_envs: int, cfg: OutcomeConfig = OutcomeConfig(), device=None, diagnostic_hook=None):
        self.cfg, self.N = cfg, num_envs
        if not (math.isfinite(cfg.dt) and cfg.dt > 0 and math.isfinite(cfg.hold_s) and cfg.hold_s > 0):
            raise ValueError("hold_s and dt must be finite and positive")
        if cfg.hold_entry_r_m is None and not cfg.contact_terminal:
            raise ValueError("the legacy band/majority rule (hold_entry_r_m=None) is a pre-D-2026-12-04-2 replay and "
                             "needs contact_terminal=True")
        self.watch = None
        if cfg.success_rule == "watch_v1":
            if cfg.contact_terminal:
                raise ValueError("watch_v1 is a post-D-2026-12-04-2 rule: contact is reported, not terminal")
            if diagnostic_hook is not None:
                raise ValueError("the hold diagnostic hook records the follow rule only")
            self.watch = WatchJudge(num_envs, cfg, device=device)
        # last step's watch_v1 predicate (all False under 'follow'); the simple_v1 reward reads these
        self.watching_now = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.sighted_now = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.diagnostic_hook = diagnostic_hook  # evaluation-only detached records; default OFF
        self.hold_steps_needed = max(1, int(math.ceil(cfg.hold_s / cfg.dt - 1e-9)))
        if self.watch is not None:
            # watch_v1: hold = the cumulative watching steps, so hold / hold_steps_needed is the progress to SUCCESS
            self.hold_steps_needed = self.watch.steps_needed
        self.win = max(1, int(round(cfg.zone_window_s / cfg.dt)))
        self.hold = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.hold_det = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.zone_hist = torch.zeros(num_envs, self.win, dtype=torch.bool, device=device)   # True = success zone
        self.miss_hold = torch.zeros_like(self.hold)
        self.miss_det = torch.zeros_like(self.hold_det)
        # D-2026-12-04-7: previous judged centre distance (NaN = none since reset) and the last range rate [m/s]
        self.prev_dist = torch.full((num_envs,), float("nan"), device=device)
        self.range_rate = torch.full((num_envs,), float("nan"), device=device)
        if self.watch is not None:
            self.hold = self.watch.watch_steps

    def reset(self, env_ids):
        self.hold[env_ids] = 0
        self.hold_det[env_ids] = 0
        self.zone_hist[env_ids] = False
        self.miss_hold[env_ids] = 0
        self.miss_det[env_ids] = 0
        self.prev_dist[env_ids] = float("nan")
        self.range_rate[env_ids] = float("nan")
        self.watching_now[env_ids] = False
        self.sighted_now[env_ids] = False
        if self.watch is not None:
            self.watch.reset(env_ids)
            self.hold = self.watch.watch_steps

    def step(self, crash, contact, out_of_bounds, final_mode, target_dist, rel_speed, detected, timeout,
             target_visible=None, *, stop_latched=None, box_clipped=None, target_collision=None, watch_geometry=None,
             alive=None):
        """All inputs [N]; booleans except target_dist / rel_speed (float). Returns outcome codes [N] (NONE = continue).

        target_visible (GT, judgement only): target centre inside the camera field of view AND the line of sight from
        the camera to the target not blocked by any obstacle. User rule 2026-11-30 (D-2026-11-30-7): a stop 0.6 m away
        through a wall or bar is not a success; the hold counts only steps where the target is visible. None = not
        supplied for legacy replays only. New-rule callers must supply visibility, the deployable STOP-HOLD latch,
        and clipping; missing inputs fail closed for SUCCESS. Entry is <=0.60 m; the following 1 s must remain in
        (0.40, 0.70], visible, in FINAL and latched, at low RELATIVE speed. SAFE_MISS is a separate hold in (0.70,0.85],
        counted only on steps that are not closing on the target (D-2026-12-04-7, OutcomeConfig.safe_miss_closing_gate;
        range rate from successive target_dist).
        GT distance/visibility are judgement inputs only, never used to engage the controller's latch.

        contact (D-2026-12-04-2): with contact_terminal False (default) a contact step returns no outcome and the
        episode continues; it still breaks a running SUCCESS / SAFE_MISS hold (the hold restarts and SUCCESS needs a
        new <=0.60 m entry after the contact ends), so a stop that touches the target never counts towards the
        1 s hold. CRASH still comes first on every step, including a contact step and the final hold step.
        Report contact with ContactRecorder.

        target_collision (D-2026-12-04-3): [N] bool, the caller's collision test (point and swept) at
        cfg.target_collision_r_m; None = the point test target_dist <= target_collision_r_m. It is TARGET_COLLISION,
        priority right after CRASH, unless target_collision_r_m is None or contact_terminal is True.

        watch_v1 (success_rule 'watch_v1'): watch_geometry = bench.gt_target_watch_geometry(...) (GT, required) and
        alive [N] (None = every env); final_mode, rel_speed, detected, target_visible, stop_latched and box_clipped are
        not used. Both keywords are ignored under 'follow'."""
        c = self.cfg
        if c.target_collision_r_m is None or c.contact_terminal:
            tcol = torch.zeros_like(crash)
        else:
            tcol = target_dist <= c.target_collision_r_m if target_collision is None else target_collision
            contact = contact | tcol                       # a collision is also contact (breaks a running hold)
        if self.watch is not None:
            out = self._step_watch(crash, contact, out_of_bounds, target_dist, timeout, watch_geometry, alive)
        elif c.hold_entry_r_m is not None:
            out = self._step_follow(crash, contact, out_of_bounds, final_mode, target_dist, rel_speed, detected,
                                    timeout, target_visible, stop_latched, box_clipped)
        else:
            out = self._step_legacy(crash, contact, out_of_bounds, final_mode, target_dist, rel_speed, detected,
                                    timeout, target_visible)
        # D-2026-12-04-3: CRASH > TARGET_COLLISION > everything else
        return torch.where(tcol & ~crash, torch.full_like(out, TARGET_COLLISION), out)

    def _step_watch(self, crash, contact, out_of_bounds, target_dist, timeout, geometry, alive):
        """watch_v1: SUCCESS on the watching step that brings the cumulative count to steps_needed. No SAFE_MISS;
        contact (incl. a target collision) only makes the step unsafe. Priority CRASH > (TARGET_COLLISION, applied by
        step()) > OUT_OF_BOUNDS > SUCCESS > TIMEOUT."""
        if geometry is None:
            raise ValueError("watch_v1 requires watch_geometry (bench.gt_target_watch_geometry)")
        safe = ~crash & ~contact & ~out_of_bounds
        watching, sighted = self.watch.step(safe=safe, target_dist=target_dist, geometry=geometry, alive=alive)
        self.watching_now, self.sighted_now = watching, sighted
        self.hold = self.watch.watch_steps
        success = watching & (self.watch.watch_steps >= self.watch.steps_needed)
        out = torch.full((self.N,), NONE, dtype=torch.long, device=target_dist.device)
        for mask, code in ((timeout, TIMEOUT), (success, SUCCESS), (out_of_bounds, OUT_OF_BOUNDS), (crash, CRASH)):
            out = torch.where(mask, torch.full_like(out, code), out)
        return out

    def watch_records(self) -> dict:
        """watch_v1 per-episode counters (WatchJudge.records); {} under 'follow'."""
        return {} if self.watch is None else self.watch.records()

    def _step_follow(self, crash, contact, out_of_bounds, final_mode, target_dist, rel_speed, detected, timeout,
                     target_visible, stop_latched, box_clipped):
        c = self.cfg
        false = torch.zeros_like(final_mode)
        visible = false if target_visible is None else target_visible
        latched = false if stop_latched is None else stop_latched
        unclipped = false if box_clipped is None else ~box_clipped
        safe = ~crash & ~contact & ~out_of_bounds
        base = final_mode & visible & safe & (rel_speed <= c.stop_speed_mps)
        follow = base & latched & unclipped & (target_dist > c.contact_r_m) & (target_dist <= c.success_r_m)
        entry = follow & detected & unclipped & (target_dist <= c.hold_entry_r_m)
        holding = follow & ((self.hold > 0) | entry)
        if self.diagnostic_hook is not None:
            hold_before, det_before = self.hold.clone(), self.hold_det.clone()
        self.hold = torch.where(holding, self.hold + 1, torch.zeros_like(self.hold))
        self.hold_det = torch.where(holding, self.hold_det + detected.long(), torch.zeros_like(self.hold_det))
        done = self.hold >= self.hold_steps_needed
        det_ok = self.hold_det.float() >= c.det_frac_min * self.hold.float()
        stop_success = done & det_ok
        bad = done & ~det_ok
        self.hold = torch.where(bad, torch.zeros_like(self.hold), self.hold)
        self.hold_det = torch.where(bad, torch.zeros_like(self.hold_det), self.hold_det)
        # A miss never supplies entry credit for a later success. A 0.65 m stop without an earlier <=0.60 entry
        # is neither SUCCESS nor SAFE_MISS, so the episode continues.
        missing = base & (target_dist > c.success_r_m) & (target_dist <= c.safe_miss_r_m)
        # D-2026-12-04-7: per-step distance change (NaN on the first step after a reset); range_rate is for logging,
        # the decision uses the change itself (one subtraction + scalar comparison: the same on CPU and CUDA)
        delta = target_dist - self.prev_dist.to(target_dist.dtype)
        self.range_rate = delta / c.dt
        self.prev_dist = target_dist.detach().clone()          # keeps the caller's dtype (float32 or float64)
        if c.safe_miss_closing_gate:
            # closing: rate < -limit (rate == -limit still counts); NaN (first step after a reset) is not closing
            missing = missing & ~(delta < -(c.safe_miss_max_closing_mps * c.dt))
        self.miss_hold = torch.where(missing, self.miss_hold + 1, torch.zeros_like(self.miss_hold))
        self.miss_det = torch.where(missing, self.miss_det + detected.long(), torch.zeros_like(self.miss_det))
        done_miss = self.miss_hold >= self.hold_steps_needed
        miss_det_ok = self.miss_det.float() >= c.det_frac_min * self.miss_hold.float()
        stop_miss = done_miss & miss_det_ok
        bad_miss = done_miss & ~miss_det_ok
        self.miss_hold = torch.where(bad_miss, torch.zeros_like(self.miss_hold), self.miss_hold)
        self.miss_det = torch.where(bad_miss, torch.zeros_like(self.miss_det), self.miss_det)
        out = torch.full((self.N,), NONE, dtype=torch.long, device=target_dist.device)
        contact_out = contact if c.contact_terminal else torch.zeros_like(contact)   # D-2026-12-04-2
        for mask, code in ((timeout, TIMEOUT), (stop_miss, SAFE_MISS), (stop_success, SUCCESS),
                           (out_of_bounds, OUT_OF_BOUNDS), (contact_out, CONTACT), (crash, CRASH)):
            out = torch.where(mask, torch.full_like(out, code), out)
        if self.diagnostic_hook is not None:
            values = dict(final=final_mode, visible=visible, safe=safe, latched=latched, unclipped=unclipped,
                          distance=target_dist, rel_speed=rel_speed, detected=detected, crash=crash, contact=contact,
                          out_of_bounds=out_of_bounds, timeout=timeout, base=base, follow=follow, entry=entry,
                          holding=holding, done=done, det_ok=det_ok, bad_detection=bad, stop_success=stop_success,
                          hold_before=hold_before, det_before=det_before, hold_after=self.hold,
                          det_after=self.hold_det, stop_miss=stop_miss)
            self.diagnostic_hook({k: v.detach().clone() for k, v in values.items()})
        return out

    def _step_legacy(self, crash, contact, out_of_bounds, final_mode, target_dist, rel_speed, detected, timeout,
                     target_visible):
        """Explicit static-design replay; does not implement D-2026-12-02-2."""
        c = self.cfg
        out = torch.full((self.N,), NONE, dtype=torch.long, device=target_dist.device)
        # stop-and-hold bookkeeping (only counts while nothing worse happened this step)
        in_band = (target_dist > c.contact_r_m) & (target_dist <= c.safe_miss_r_m)
        holding = final_mode & in_band & (rel_speed <= c.stop_speed_mps)
        if target_visible is not None:
            holding = holding & target_visible
        self.hold = torch.where(holding, self.hold + 1, torch.zeros_like(self.hold))
        self.hold_det = torch.where(holding, self.hold_det + detected.long(), torch.zeros_like(self.hold_det))
        succ_zone = target_dist <= c.success_r_m
        self.zone_hist = torch.cat([self.zone_hist[:, 1:], succ_zone[:, None]], dim=1)
        self.zone_hist = torch.where(holding[:, None], self.zone_hist, torch.zeros_like(self.zone_hist))
        done_hold = self.hold >= self.hold_steps_needed
        det_ok = self.hold_det.float() >= c.det_frac_min * self.hold.float()
        n_win = min(self.win, self.hold_steps_needed)
        majority_success = self.zone_hist[:, -n_win:].sum(dim=1) * 2 > n_win
        stop_success = done_hold & det_ok & majority_success
        stop_miss = done_hold & det_ok & ~majority_success
        # a completed hold with poor detection is not a result: restart the hold
        bad = done_hold & ~det_ok
        self.hold = torch.where(bad, torch.zeros_like(self.hold), self.hold)
        self.hold_det = torch.where(bad, torch.zeros_like(self.hold_det), self.hold_det)
        # priority: later assignments are overwritten by earlier (higher-priority) ones
        contact_out = contact if c.contact_terminal else torch.zeros_like(contact)   # D-2026-12-04-2
        for mask, code in ((timeout, TIMEOUT), (stop_miss, SAFE_MISS), (stop_success, SUCCESS),
                           (out_of_bounds, OUT_OF_BOUNDS), (contact_out, CONTACT), (crash, CRASH)):
            out = torch.where(mask, torch.full_like(out, code), out)
        return out


SIMPLE_FIELDS = ("simple_k_approach", "simple_approach_floor_m", "simple_r_first_sight", "simple_r_watch",
                 "simple_r_success", "simple_r_crash", "simple_r_target_collision", "simple_r_oob", "simple_r_timeout",
                 "simple_r_time")
SIMPLE_TERMINAL_FIELDS = {SUCCESS: "simple_r_success", CRASH: "simple_r_crash",
                          TARGET_COLLISION: "simple_r_target_collision", OUT_OF_BOUNDS: "simple_r_oob",
                          TIMEOUT: "simple_r_timeout"}
SIMPLE_TERMS = ("approach", "first_sight", "watch", "terminal", "time")
SIMPLE_SEARCH_FIELDS = ("simple_k_search", "simple_search_cap")
SIMPLE_SEARCH_TERMS = SIMPLE_TERMS + ("search",)
REWARD_VERSIONS = ("legacy", "band_v1", "potential_v1", "simple_v1", "simple_search_v1")


@dataclass(frozen=True)
class RewardConfig:
    # terminal (spec 21.9)
    r_crash: float = -20.0
    r_contact: float = -15.0           # paid only for the CONTACT outcome, i.e. pre-D-2026-12-04-2 replays
    r_target_collision: float = -15.0  # D-2026-12-04-3; the former contact penalty (spec 21.9: always negative,
                                       # less bad than an obstacle crash)
    r_oob: float = -5.0
    r_success: float = 10.0
    r_safe_miss: float = 4.0
    r_timeout: float = 0.0
    # step terms
    k_info: float = 5.0
    cap_info: float = 5.0
    first_detect_aligned: bool = True
    r_first_detect: float = 2.0
    first_detect_gt_m: float = 0.5
    first_detect_rel: float = 0.25
    r_observe: float = 0.05
    cap_observe: float = 3.0
    observe_band: tuple = (2.0, 3.5)
    k_observe_near: float = 0.1
    k_approach: float = 1.0
    k_overshoot: float = 5.0
    d_star_m: float = 0.60             # [user 2026-11-30, D-2026-11-30-4]
    k_clear: float = 0.01               # per step; 600 steps at zero clearance -> -6 (first bench run: 0.2 gave -5 per safe episode)
    clear_ref_m: float = 0.5
    r_blind: float = 0.005
    blind_half_angle_deg: float = 28.0
    blind_min_speed: float = 0.3
    k_unknown: float = 0.01
    k_filter: float = 0.01
    k_smooth: float = 0.005
    # D-2026-12-04-4: close-approach shaping while target_dist is in close_band_m = (TARGET_COLLISION_R_M, contact
    # radius] = (0.30, 0.40] m, any mode. Per step -k_close, at most cap_close per episode. 0.05 = r_observe, the
    # smallest step reward magnitude in this table: 1 s in the band costs 0.5. The cap 2.0 (2 s) keeps the episode
    # total far below r_success (+10) and |r_target_collision| (15), so a success after a brief contact stays clearly
    # positive and colliding (-15, episode ends) is never cheaper than lingering in the band. Inside FINAL the
    # overshoot term k_overshoot (d* - d) already applies as well. k_close = 0 = no penalty (pre-decision replays).
    k_close: float = 0.05
    cap_close: float = 2.0
    close_band_m: tuple = (TARGET_COLLISION_R_M, 0.40)
    # Opt-in development candidates; historical runs retain legacy arithmetic/term keys.
    # band_v1 changes the objective by moving only the overshoot boundary to the contact radius.
    # potential_v1 adds bounded discounted potential shaping to band_v1. Its gamma MUST match PPO.
    reward_version: str = "legacy"
    shaping_gamma: float = 0.99
    # simple_v1 (user decision 2026-12-07; needs OutcomeConfig.success_rule 'watch_v1'). Five terms, GT used for the
    # reward only, every other field above unused:
    #   approach    = simple_k_approach * (max(d_prev, floor) - max(d, floor)), signed (leaving and coming back nets
    #                 zero), paid only on steps AFTER the first step on which the target was sighted (fully in frame
    #                 with an unblocked line of sight, OutcomeTracker.sighted_now), so no pay for unobservable progress
    #   first_sight = simple_r_first_sight once, on the first sighted step
    #   watch       = simple_r_watch per watching step (OutcomeTracker.watching_now, the outcome's own predicate)
    #   terminal    = SUCCESS +10, CRASH / TARGET_COLLISION / OUT_OF_BOUNDS -10, TIMEOUT 0; any other outcome code
    #                 (CONTACT, SAFE_MISS, FINAL_REACHED: impossible under watch_v1) gives a NaN reward (fail closed)
    #   time        = simple_r_time every step
    # At most (steps_needed - 1) * 0.2 = 1.8 watch reward before SUCCESS < 10, so hovering never beats success.
    simple_k_approach: float = 1.0
    simple_approach_floor_m: float = 0.60
    simple_r_first_sight: float = 1.0
    simple_r_watch: float = 0.2
    simple_r_success: float = 10.0
    simple_r_crash: float = -10.0
    simple_r_target_collision: float = -10.0
    simple_r_oob: float = -10.0
    simple_r_timeout: float = 0.0
    simple_r_time: float = -0.005
    # simple_search_v1 (D-2026-12-08-2, DEV): the five simple_v1 terms, computed exactly as above, plus
    #   search = min(simple_k_search * max(mass_ruled_out, 0) * e, simple_search_cap - search paid so far), >= 0
    # with e = 1 only while the pipeline has not detected the target on this or any earlier step of the episode and
    # the step is not a start-up SCAN override (the D layer's command, not the policy's). mass_ruled_out is the
    # pipeline's p_detect x belief mass in the cells seen this step (0 on a detection frame): deployable, no GT.
    # k 5 and cap 5 are the legacy search-information coefficients (k_info, cap_info); the cap keeps the episode
    # total at half the success reward. Unused (and ignored) under every other reward_version.
    simple_k_search: float = 5.0
    simple_search_cap: float = 5.0

    def __post_init__(self):
        if self.reward_version not in REWARD_VERSIONS:
            raise ValueError("unknown reward_version")
        if not math.isfinite(self.shaping_gamma) or not 0 < self.shaping_gamma <= 1:
            raise ValueError("shaping_gamma must be finite and in (0, 1]")
        simple = [getattr(self, f) for f in SIMPLE_FIELDS]
        if not all(isinstance(x, (int, float)) and math.isfinite(float(x)) for x in simple):
            raise ValueError("simple_v1 coefficients must be finite numbers")
        search = [getattr(self, f) for f in SIMPLE_SEARCH_FIELDS]
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))
                   and float(x) >= 0.0 for x in search):
            raise ValueError("simple_search_v1 coefficients must be finite non-negative numbers")

    def positive_step_upper_bound(self, final_start_m: float = 2.6) -> float:   # planner_a final_start_d_m
        """Analytic bound on the summed positive step reward of one episode (spec 21.9 ordering check 3). The approach
        term pays only new closest distances, so it is bounded by k_a * (first FINAL distance - d*) <= this value.
        Potential shaping telescopes only as a signed discounted sum. Without an episode-length bound its
        positive-only sum is not bounded, so the legacy ordering check must not be applied to potential_v1.
        simple_v1's signed approach telescopes too (its positive-only sum is not bounded either).
        """
        if self.reward_version in ("potential_v1", "simple_v1", "simple_search_v1"):
            raise ValueError("%s has no episode-length-independent positive-only reward bound" % self.reward_version)
        return self.cap_info + self.r_first_detect + self.cap_observe + self.k_approach * (final_start_m - self.d_star_m)


TERMINAL_FIELDS = {CRASH: "r_crash", CONTACT: "r_contact", OUT_OF_BOUNDS: "r_oob", SUCCESS: "r_success",
                   SAFE_MISS: "r_safe_miss", TIMEOUT: "r_timeout", TARGET_COLLISION: "r_target_collision"}


class RewardComputer:
    """Step + terminal reward with per-episode caps; returns the total and every term for logging."""

    def __init__(self, num_envs: int, cfg: RewardConfig = RewardConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.info_sum = torch.zeros(num_envs, device=device)
        self.observe_sum = torch.zeros(num_envs, device=device)
        self.close_sum = torch.zeros(num_envs, device=device)               # D-2026-12-04-4 penalty paid so far
        self.detect_paid = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.d_best = torch.full((num_envs,), float("inf"), device=device)   # closest FINAL distance paid so far
        self.potential_prev = torch.zeros(num_envs, device=device)
        self.sight_seen = torch.zeros(num_envs, dtype=torch.bool, device=device)   # simple_v1: sighted before
        self.search_sum = torch.zeros(num_envs, device=device)                        # simple_search_v1: paid so far
        self.search_found = torch.zeros(num_envs, dtype=torch.bool, device=device)   # simple_search_v1: detected before

    def reset(self, env_ids):
        self.info_sum[env_ids] = 0.0
        self.observe_sum[env_ids] = 0.0
        self.close_sum[env_ids] = 0.0
        self.detect_paid[env_ids] = False
        self.d_best[env_ids] = float("inf")
        self.potential_prev[env_ids] = 0.0
        self.sight_seen[env_ids] = False
        self.search_sum[env_ids] = 0.0
        self.search_found[env_ids] = False

    def _step_simple(self, *, outcome, target_dist, target_dist_prev, watching, sighted, search=None):
        """simple_v1 (RewardConfig comments). Inputs are validated before any state changes.

        search=None is simple_v1 exactly. simple_search_v1 passes search=(mass_ruled_out, detected, scan_override):
        the five simple_v1 terms are computed by the same arithmetic and the search term is added to their total."""
        c = self.cfg
        checks = [("watching", watching, torch.bool), ("sighted", sighted, torch.bool), ("outcome", outcome, None),
                  ("target_dist", target_dist, None), ("target_dist_prev", target_dist_prev, None)]
        if search is not None:
            if not isinstance(search, tuple) or len(search) != 3:
                raise ValueError("simple_search_v1 requires (mass_ruled_out, detected, scan_override)")
            checks += [("mass_ruled_out", search[0], None), ("detected", search[1], torch.bool),
                       ("scan_override", search[2], torch.bool)]
        for name, value, dtype in checks:
            if not isinstance(value, torch.Tensor) or value.shape != (self.N,) \
                    or value.device != self.sight_seen.device or (dtype is not None and value.dtype != dtype):
                raise ValueError("%s requires %s: a tensor of shape (%d,) on the reward device%s"
                                 % (c.reward_version, name, self.N, "" if dtype is None else " with dtype bool"))
        if search is not None and (not search[0].is_floating_point() or not bool(torch.isfinite(search[0]).all())):
            raise ValueError("simple_search_v1 requires a finite floating mass_ruled_out")
        floor = c.simple_approach_floor_m
        gain = c.simple_k_approach * (torch.clamp(target_dist_prev, min=floor) - torch.clamp(target_dist, min=floor))
        z = torch.zeros(self.N, device=target_dist.device, dtype=target_dist.dtype)
        terms = {"approach": torch.where(self.sight_seen, gain, z)}            # sighted on an EARLIER step only
        first = sighted & ~self.sight_seen
        self.sight_seen = self.sight_seen | sighted
        terms["first_sight"] = first.to(z.dtype) * c.simple_r_first_sight
        terms["watch"] = watching.to(z.dtype) * c.simple_r_watch
        term_r = torch.where(outcome == NONE, z, torch.full_like(z, float("nan")))
        for code, field in SIMPLE_TERMINAL_FIELDS.items():
            term_r = torch.where(outcome == code, torch.full_like(z, getattr(c, field)), term_r)
        terms["terminal"] = term_r
        terms["time"] = torch.full_like(z, c.simple_r_time)
        total = terms["approach"] + terms["first_sight"] + terms["watch"] + terms["terminal"] + terms["time"]
        if search is not None:
            mass, detected, scan = search
            found = self.search_found | detected                    # a detection on this step already ends the term
            eligible = ~found & ~scan
            raw = torch.where(eligible, c.simple_k_search * mass.to(z.dtype).clamp(min=0.0), z)
            pay = torch.minimum(raw, (c.simple_search_cap - self.search_sum).clamp(min=0.0))
            self.search_sum = self.search_sum + pay
            self.search_found = found
            terms["search"] = pay
            total = total + pay
        return total, terms

    def _potential(self, *, outcome, target_dist, final_mode, rel_speed, target_visible, hold_fraction, shaping_safe):
        """Candidate reward-only privileged inputs; validate before mutating any episode state.

        Phi is in [0, 3]. ALL terminal outcomes (including timeout) have zero Phi. With reset Phi=0,
        sum_t gamma**t (gamma*Phi[t+1]-Phi[t]) = 0 for a complete episode. This is not an extra
        success bonus; truncating the reward stream before its terminal cancellation breaks that property.
        hold_fraction must come from the native hold tracker, not an independently estimated duration.
        """
        fields = dict(outcome=outcome, target_dist=target_dist, final_mode=final_mode, rel_speed=rel_speed,
                      target_visible=target_visible, hold_fraction=hold_fraction, shaping_safe=shaping_safe)
        for name, value in fields.items():
            if not isinstance(value, torch.Tensor) or value.shape != (self.N,):
                raise ValueError(f"potential_v1 requires {name} tensor shape ({self.N},)")
            if value.device != self.potential_prev.device or not bool(torch.isfinite(value).all()):
                raise ValueError(f"potential_v1 requires finite {name} on reward device")
        for name in ("final_mode", "target_visible", "shaping_safe"):
            if fields[name].dtype != torch.bool:
                raise ValueError(f"potential_v1 requires boolean {name}")
        if bool((target_dist < 0).any()) or bool((rel_speed < 0).any()):
            raise ValueError("potential_v1 distance and relative speed must be nonnegative")
        qd = torch.exp(-(target_dist - 0.55).abs() / 1.0)
        qn = torch.exp(-((target_dist - 0.55) / 0.5) ** 2)
        qv = torch.exp(-(rel_speed / 0.3) ** 2)
        eligible = target_visible & final_mode & shaping_safe & (target_dist > self.cfg.close_band_m[1])
        eligible = eligible & (outcome == NONE)
        return torch.where(eligible, qd + qn * qv + hold_fraction.clamp(0.0, 1.0), torch.zeros_like(qd))

    def step(self, *, outcome, mass_ruled_out, confirmed_track, track_gt_err_m, observe_mode, detected, target_dist,
             final_mode, target_dist_prev, obstacle_clear_m, speed_xy, move_angle_from_cam_rad, unknown_frac,
             u_policy, u_filtered, du, rel_speed=None, target_visible=None, hold_fraction=None, shaping_safe=None,
             watching=None, sighted=None, scan_override=None):
        c, terms = self.cfg, {}
        if c.reward_version == "simple_v1":
            # watching / sighted: OutcomeTracker.watching_now / sighted_now of this step (watch_v1); the other inputs
            # are accepted for the callers' common signature and not used
            return self._step_simple(outcome=outcome, target_dist=target_dist, target_dist_prev=target_dist_prev,
                                     watching=watching, sighted=sighted)
        if c.reward_version == "simple_search_v1":
            # simple_v1 plus the search term: mass_ruled_out (pipeline), detected (pipeline det_valid) and
            # scan_override (this step's start-up SCAN override, finfo["d_scan"]); all three are required
            return self._step_simple(outcome=outcome, target_dist=target_dist, target_dist_prev=target_dist_prev,
                                     watching=watching, sighted=sighted,
                                     search=(mass_ruled_out, detected, scan_override))
        potential_next = None
        if c.reward_version == "potential_v1":
            potential_next = self._potential(outcome=outcome, target_dist=target_dist, final_mode=final_mode,
                                            rel_speed=rel_speed, target_visible=target_visible,
                                            hold_fraction=hold_fraction, shaping_safe=shaping_safe)
        blind = (speed_xy > c.blind_min_speed) & (move_angle_from_cam_rad.abs() > c.blind_half_angle_deg * torch.pi / 180)
        z = torch.zeros(self.N, device=target_dist.device)
        # search information (deployable signal), capped
        info = c.k_info * mass_ruled_out.clamp(min=0.0)
        info = torch.minimum(info, (c.cap_info - self.info_sum).clamp(min=0.0))
        self.info_sum = self.info_sum + info
        terms["info"] = info
        # first confirmed detection, only if it is the real target (GT check against detector-gain exploitation)
        # the gate scales with range: range from box size carries up to 16 % bias (spec 21.2), so a fixed 0.5 m gate
        # would never pay a correct confirmation beyond ~3 m (Isaac port review 2026-11-30)
        gate = torch.clamp(c.first_detect_rel * target_dist, min=c.first_detect_gt_m)
        pay = confirmed_track & ~self.detect_paid & (track_gt_err_m <= gate)
        if c.first_detect_aligned:
            pay = pay & ~blind
        self.detect_paid = self.detect_paid | pay
        terms["first_detect"] = pay.float() * c.r_first_detect
        # observe band, capped; too close while observing
        lo, hi = c.observe_band
        obs_ok = observe_mode & detected & (target_dist >= lo) & (target_dist <= hi)
        obs = torch.minimum(obs_ok.float() * c.r_observe, (c.cap_observe - self.observe_sum).clamp(min=0.0))
        self.observe_sum = self.observe_sum + obs
        terms["observe"] = obs
        terms["observe_near"] = -c.k_observe_near * (observe_mode & (target_dist < lo)).float() * (lo - target_dist)
        # final approach: pay only for a NEW closest distance down to d* (leaving FINAL and re-entering cannot farm
        # it, so the per-episode bound holds); penalty below d*
        start = final_mode & torch.isinf(self.d_best)
        self.d_best = torch.where(start, torch.maximum(target_dist_prev, torch.full_like(z, c.d_star_m)), self.d_best)
        d_clip = torch.clamp(target_dist, min=c.d_star_m)
        gain = c.k_approach * (self.d_best - d_clip).clamp(min=0.0)
        self.d_best = torch.where(final_mode, torch.minimum(self.d_best, d_clip), self.d_best)
        overshoot_boundary = c.d_star_m if c.reward_version == "legacy" else c.close_band_m[1]
        over = -c.k_overshoot * (overshoot_boundary - target_dist).clamp(min=0.0)
        terms["approach"] = torch.where(final_mode, gain + over, z)
        # obstacle margin shaping (the policy must learn avoidance itself; the filter is auxiliary)
        terms["clear"] = -c.k_clear * ((c.clear_ref_m - obstacle_clear_m).clamp(min=0.0) / c.clear_ref_m) ** 2
        blind = (speed_xy > c.blind_min_speed) & (move_angle_from_cam_rad.abs() > c.blind_half_angle_deg * torch.pi / 180)
        terms["blind"] = -c.r_blind * blind.float()
        terms["unknown"] = -c.k_unknown * unknown_frac.clamp(0.0, 1.0)
        terms["filter"] = -c.k_filter * (u_policy - u_filtered).norm(dim=-1)
        terms["smooth"] = -c.k_smooth * (du ** 2).sum(dim=-1)
        # D-2026-12-04-4: close approach (0.30, 0.40] m, capped per episode (never on a TARGET_COLLISION step: <= 0.30)
        lo_c, hi_c = c.close_band_m
        in_close = (target_dist > lo_c) & (target_dist <= hi_c)
        close = torch.minimum(in_close.float() * c.k_close, (c.cap_close - self.close_sum).clamp(min=0.0))
        self.close_sum = self.close_sum + close
        terms["close"] = -close
        term_r = z.clone()
        for code, field in TERMINAL_FIELDS.items():
            term_r = torch.where(outcome == code, torch.full_like(z, getattr(c, field)), term_r)
        terms["terminal"] = term_r
        if potential_next is not None:
            terms["potential"] = c.shaping_gamma * potential_next - self.potential_prev
            self.potential_prev = potential_next.detach().clone()
        total = sum(terms.values())
        return total, terms
