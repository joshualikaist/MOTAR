"""Safety-filter ladder for MOTAR vNext (spec section 4A; module F's safety layer).

The ladder adds one change at a time to the filter that S3-W was evaluated with, so each change's contribution can be
measured (user request 2026-11-30: "can the six limits be fixed in the existing filter?").

  S0   existing: riskcap law (aerial_gym/task/navrl_task/speed_governor.py apply_speed_governor, loaded by path, S0T
       receipt values) + the camsafe blind cap (1 m/s outside +-hfov/2). NOTE (IMPLEMENTED, speed_governor.py:465-475):
       riskcap never caps below fixed_cap_mps (2.0 m/s); it is a speed ceiling, not a stopping rule.
  S0b  speed-only done with stopping distance: the same module's `stopcap` law (largest v with
       usable >= v*reaction + v^2/(2*brake)) + blind cap. Direction unchanged.
  R1   + direction change: candidate headings and speeds; the candidate nearest the request whose straight stopping
       corridor is clear (frame-only obstacles, invalid = free) is executed.
  R2   + prediction: the check is a rollout from the state predicted after the latency (current velocity), a
       first-order velocity response to the candidate for one control period, then braking at a_max.
  R3   + invalid depth treated as a near obstacle (at MinZ along the invalid pixel's ray) instead of free.
  R4   + persistent local memory (LocalMap) with UNKNOWN blocking outside a small free sphere; blind cap removed.
  R5   + keep-out sphere around the tracked drone (predicted position + 2 sigma + d_min; shrinks to the final-approach
       radius in FINAL_APPROACH).
  ORACLE  R2-style rollout checked against ground-truth geometry with the true state and the true delay.
(R6 of the spec, intervention feedback to learning, changes nothing for a non-learned planner and is an output here.)
Every level returns the intervention magnitude |v_out - v_des| and the reason code (spec 6 ExecutionFeedback).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
import math
import pathlib

import torch

LEVELS = ("OFF", "S0", "S0b", "R1", "R2", "R3", "R4", "R5", "ORACLE")
REASON_NONE, REASON_SCALED, REASON_REDIRECTED, REASON_BRAKE, REASON_NO_FEASIBLE = 0, 1, 2, 3, 4

_SG = None


def _speed_governor_module():
    """speed_governor.py loaded by path (pure torch + dataclasses; no aerial_gym package import, no isaacgym)."""
    global _SG
    if _SG is None:
        path = pathlib.Path(__file__).resolve().parents[1] / "aerial_gym/task/navrl_task/speed_governor.py"
        spec = importlib.util.spec_from_file_location("_vnext_speed_governor", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SG = mod
    return _SG


@dataclass(frozen=True)
class FilterConfig:
    level: str = "R4"
    # S0 / S0b laws: S0T evaluation receipt values (margin 0.45, reaction 0.1, slow 3.0, release 5.0, free 2.5);
    # brake 2.0 = module default (no override in the S3-W receipt, [V/I] in the hierarchy report).
    hard_margin_m: float = 0.45
    reaction_s: float = 0.1
    slow_distance_m: float = 3.0
    release_distance_m: float = 5.0
    free_speed_cap_mps: float = 2.5
    fixed_cap_mps: float = 2.0
    path_half_width_m: float = 0.45
    brake_mps2: float = 2.0
    blind_mps: float = 1.0
    # R1+ candidate set and checks
    angles_deg: tuple = (0, 15, -15, 30, -30, 45, -45, 60, -60, 90, -90, 135, -135, 180)
    scales: tuple = (1.0, 0.75, 0.5, 0.25)
    vehicle_r_m: float = 0.20          # body + props radius (prop tip-to-tip ~0.36-0.37 m, INFERRED photo)
    margin_m: float = 0.10
    inflate_z_m: float = 0.10          # vertical inflation (vehicle half height ~0.05 m + margin)
    latency_s: float = 0.20            # prediction latency (p95 capture->result 185 ms DECLARED + transport UNKNOWN)
    tau_v_s: float = 0.25              # first-order velocity response prior (vehicle response UNKNOWN)
    control_period_s: float = 0.1
    check_dt_s: float = 0.05
    horizon_s: float = 2.5
    free_sphere_r_m: float = 0.60          # >= vehicle_r + margin + the inflation, else the narrow FOV blocks every start
    d_min_target_m: float = 2.0
    final_keepout_m: float = 0.52      # (0.40 contact + 0.05) / 0.862: the target estimate can be 16 % too far (spec 21.2)
    min_range_m: float = 0.315         # OAK-D MinZ (R3)
    invalid_check_range_m: float = 3.0


def candidate_set(v_des_xy: torch.Tensor, cfg: FilterConfig) -> torch.Tensor:
    """[N, C, 2] candidates: rotations and scalings of the request, plus zero (brake). Index 0 = the request."""
    ang = torch.tensor([math.radians(a) for a in cfg.angles_deg], device=v_des_xy.device)
    sc = torch.tensor(cfg.scales, device=v_des_xy.device)
    c, s = torch.cos(ang), torch.sin(ang)
    vx, vy = v_des_xy[:, 0:1], v_des_xy[:, 1:2]
    rot = torch.stack([vx * c - vy * s, vx * s + vy * c], -1)                     # [N, A, 2]
    cand = (rot[:, None, :, :] * sc[None, :, None, None]).reshape(v_des_xy.shape[0], -1, 2)
    zero = torch.zeros_like(v_des_xy)[:, None, :]
    return torch.cat([cand, zero], 1)


def straight_corridor_points(p: torch.Tensor, cand_xy: torch.Tensor, cfg: FilterConfig) -> torch.Tensor:
    """R1: points along each candidate direction from p out to the stopping distance v*t_r + v^2/(2a). [N, C, M, 3]."""
    speed = cand_xy.norm(dim=-1)                                                  # [N, C]
    d_stop = speed * cfg.reaction_s + speed ** 2 / (2 * cfg.brake_mps2)
    M = max(2, int(math.ceil(cfg.horizon_s / cfg.check_dt_s)))
    frac = torch.linspace(0.0, 1.0, M, device=p.device)
    dirn = cand_xy / speed.clamp(min=1e-6)[..., None]
    dist = d_stop[..., None] * frac                                                # [N, C, M]
    xy = p[:, None, None, :2] + dirn[:, :, None, :] * dist[..., None]
    z = p[:, None, None, 2:3].expand(-1, cand_xy.shape[1], M, 1)
    return torch.cat([xy, z], -1)


def rollout_points(p: torch.Tensor, v: torch.Tensor, cand_xy: torch.Tensor, cfg: FilterConfig, latency_s=None):
    """R2+: positions [N, C, M, 3] of: hold the current velocity for the latency, first-order response to the candidate
    for one control period, then brake at brake_mps2 to rest (horizontal; altitude held)."""
    N, C, _ = cand_xy.shape
    lat = cfg.latency_s if latency_s is None else latency_s
    lat = torch.as_tensor(lat, dtype=p.dtype, device=p.device).reshape(-1)
    lat = (lat.expand(N) if lat.numel() == 1 else lat)[:, None, None]             # [N, 1, 1]
    dt = cfg.check_dt_s
    M = max(2, int(math.ceil(cfg.horizon_s / dt)))
    pos = p[:, None, :2].expand(N, C, 2).clone()
    vel = v[:, None, :2].expand(N, C, 2).clone()
    out = []
    t = 0.0
    for _ in range(M):
        sp = vel.norm(dim=-1, keepdim=True)
        a_resp = (cand_xy - vel) / cfg.tau_v_s
        a_brake = -vel / sp.clamp(min=1e-6) * torch.minimum(sp / dt, torch.full_like(sp, cfg.brake_mps2))
        acc = torch.where(t < lat, torch.zeros_like(vel),
                          torch.where(t < lat + cfg.control_period_s, a_resp, a_brake))
        amag = acc.norm(dim=-1, keepdim=True)
        acc = acc * torch.clamp(cfg.brake_mps2 * 2.0 / amag.clamp(min=1e-9), max=1.0)   # accel limit 2*brake (prior)
        vel = vel + acc * dt
        pos = pos + vel * dt
        out.append(pos.clone())
        t += dt
    xy = torch.stack(out, 2)                                                      # [N, C, M, 2]
    z = p[:, None, None, 2:3].expand(N, C, M, 1)
    return torch.cat([xy, z], -1)


def blind_cap(v_xy: torch.Tensor, yaw: torch.Tensor, half_fov: float, blind_mps: float) -> torch.Tensor:
    bearing = torch.atan2(v_xy[:, 1], v_xy[:, 0]) - yaw
    bearing = torch.atan2(torch.sin(bearing), torch.cos(bearing)).abs()
    sp = v_xy.norm(dim=-1)
    out = (bearing > half_fov) & (sp > 1e-6)
    scale = torch.where(out, (blind_mps / sp.clamp(min=1e-9)).clamp(max=1.0), torch.ones_like(sp))
    return v_xy * scale[:, None]


@dataclass
class FilterInputs:
    t: float
    p: torch.Tensor                   # [N, 3] estimated position (O)
    v: torch.Tensor                   # [N, 3] estimated velocity (O)
    yaw: torch.Tensor                 # [N]
    v_des: torch.Tensor               # [N, 3] requested velocity (O); vz ignored (ALT_HOLD)
    half_fov: float
    corridor_clearance: torch.Tensor | None = None   # [N] for S0/S0b: nearest valid frame point in the command corridor
    frame_blocked: torch.Tensor | None = None        # window grid [N,X,Y,Z] (R1, R2): frame-only obstacles, inflated
    frame_blocked_invalid: torch.Tensor | None = None  # (R3): frame obstacles + invalid rays at MinZ, inflated
    memory_blocked: torch.Tensor | None = None       # (R4, R5): memory occupied + unknown (free sphere), inflated
    grid_map: object | None = None                   # the LocalMap whose window the grids above use
    target_p: torch.Tensor | None = None             # [N, 3] tracked drone (R5)
    target_v: torch.Tensor | None = None
    target_sigma: torch.Tensor | None = None         # [N]
    target_active: torch.Tensor | None = None        # [N] bool
    final_approach: torch.Tensor | None = None       # [N] bool
    oracle_scene: object | None = None               # BarScene (ORACLE only)
    oracle_latency_s: torch.Tensor | None = None     # [N] true delay (ORACLE only)


def apply(cfg: FilterConfig, x: FilterInputs):
    """Returns v_out [N, 3] (vz = 0, ALT_HOLD), info dict (intervention_mps, reason, feasible_share)."""
    if cfg.level not in LEVELS:
        raise ValueError("unknown filter level %r" % cfg.level)
    N = x.p.shape[0]
    dev = x.p.device
    v_des_xy = x.v_des[:, :2]
    lvl = cfg.level
    info = {}
    if lvl == "OFF":                     # filter-OFF arm (user rule 2026-11-25): command passes unchanged
        out_xy = v_des_xy.clone()
        reason = torch.full((N,), REASON_NONE, dtype=torch.long, device=dev)
        feas_share = torch.ones(N, device=dev)
    elif lvl in ("S0", "S0b"):
        SG = _speed_governor_module()
        gcfg = SG.SpeedGovernorConfig(mode="riskcap" if lvl == "S0" else "stopcap",
                                      fixed_cap_mps=cfg.fixed_cap_mps, free_speed_cap_mps=cfg.free_speed_cap_mps,
                                      path_half_width_m=cfg.path_half_width_m, hard_margin_m=cfg.hard_margin_m,
                                      slow_distance_m=cfg.slow_distance_m, release_distance_m=cfg.release_distance_m,
                                      brake_mps2=cfg.brake_mps2, reaction_s=cfg.reaction_s)
        clr = x.corridor_clearance if x.corridor_clearance is not None else torch.full((N,), 20.0, device=dev)
        out_xy, _ = SG.apply_speed_governor(v_des_xy, clr, gcfg)
        out_xy = blind_cap(out_xy, x.yaw, x.half_fov, cfg.blind_mps)
        reason = torch.where((out_xy - v_des_xy).norm(dim=-1) > 1e-6, REASON_SCALED, REASON_NONE)
        feas_share = torch.ones(N, device=dev)
    else:
        cand = candidate_set(v_des_xy, cfg)                                       # [N, C, 2]
        if lvl in ("R1",):
            pts = straight_corridor_points(x.p, cand, cfg)
        elif lvl == "ORACLE":
            pts = None
        else:
            pts = rollout_points(x.p, x.v, cand, cfg)
        if lvl == "ORACLE":
            from motar_vnext.scene import nearest_surface_distance
            pts = rollout_points(x.p, x.v, cand, cfg, latency_s=x.oracle_latency_s)   # true per-env delay
            C, M = pts.shape[1], pts.shape[2]
            d = nearest_surface_distance(x.oracle_scene, pts.reshape(N, C * M, 3)).reshape(N, C, M)
            blocked = (d < cfg.vehicle_r_m + 0.02).any(-1)
        else:
            grid = {"R1": x.frame_blocked, "R2": x.frame_blocked, "R3": x.frame_blocked_invalid,
                    "R4": x.memory_blocked, "R5": x.memory_blocked}[lvl]
            C, M = pts.shape[1], pts.shape[2]
            hit = x.grid_map.window_lookup(grid, pts.reshape(N, C * M, 3)).reshape(N, C, M)
            blocked = hit.any(-1)
        if lvl == "R5" and x.target_p is not None:
            r = torch.where(x.final_approach, torch.full((N,), cfg.final_keepout_m, device=dev),
                            torch.full((N,), cfg.d_min_target_m, device=dev))
            M = pts.shape[2]
            tt = (torch.arange(M, device=dev).float() + 1) * cfg.check_dt_s
            tp = x.target_p[:, None, None, :] + x.target_v[:, None, None, :] * tt[None, None, :, None]
            dd = (pts - tp).norm(dim=-1)
            rr = (r + 2.0 * x.target_sigma)[:, None, None]
            blocked = blocked | ((dd < rr).any(-1) & x.target_active[:, None])
        feasible = ~blocked
        feasible[:, -1] = True   # brake is always executable; whether it is safe is recorded as NO_FEASIBLE
        cost = (cand - v_des_xy[:, None, :]).norm(dim=-1)
        cost = torch.where(feasible, cost, torch.full_like(cost, float("inf")))
        idx = cost.argmin(-1)
        out_xy = cand[torch.arange(N, device=dev), idx]
        if lvl in ("R1", "R2", "R3"):
            out_xy = blind_cap(out_xy, x.yaw, x.half_fov, cfg.blind_mps)
        brake_unsafe = blocked[:, -1]
        reason = torch.where(idx == 0, REASON_NONE, REASON_REDIRECTED)
        reason = torch.where(idx == cand.shape[1] - 1, REASON_BRAKE, reason)
        reason = torch.where((idx == cand.shape[1] - 1) & brake_unsafe, REASON_NO_FEASIBLE, reason)
        feas_share = feasible[:, :-1].float().mean(-1)
    v_out = torch.zeros_like(x.v_des)
    v_out[:, :2] = out_xy
    info["intervention_mps"] = (out_xy - v_des_xy).norm(dim=-1)
    info["reason"] = reason
    info["feasible_share"] = feas_share
    return v_out, info
