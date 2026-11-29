"""Planner A: the non-learned baseline for D (mission modes) and E (local motion) of structure R (spec 3-4, 9).

Modes: SEARCH -> CONFIRM -> OBSERVE -> FINAL -> (bench ends the episode). A lost track sends OBSERVE back to SEARCH
with the belief collapsed around the last track (RE-SEARCH); FINAL falls back to OBSERVE.
SEARCH picks a viewpoint (position candidate x heading) by expected revealed belief mass per unit time, a geometric
observation prediction (spec 8 function 3): the cells in the candidate FOV and detection range, without occlusion
reasoning beyond the map (v0). Position candidates must be reachable along known-FREE space (map query).
OBSERVE keeps the drone at the standoff d_obs, centred in view. FINAL closes with the latency-compensated distance law
of spec H8: v_close = min(v_max, sqrt(v_term^2 + 2 a_f (d_eff - r_end))), d_eff = d - v_close_prev * t_l.
Inputs are deployable estimates only (estimated pose, track, belief, map).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch

from motar_vnext import local_map as LM

SEARCH, CONFIRM, OBSERVE, FINAL = 0, 1, 2, 3


@dataclass(frozen=True)
class PlannerConfig:
    v_search_mps: float = 1.2
    step_m: float = 1.5                  # position candidate distance
    n_dirs: int = 8
    n_headings: int = 12
    yaw_gain: float = 2.0
    yaw_rate_max: float = 1.5708         # 90 deg/s (S3-W scale; PX4 offboard limit 200 deg/s, our cap)
    det_range_m: float = 10.0
    confirm_hits: int = 3
    observe_d_m: float = 3.0
    observe_gain: float = 0.8
    observe_vmax: float = 1.0
    observe_hold_s: float = 2.0
    final_start_d_m: float = 3.5
    final_r_end_m: float = 0.5
    final_v_term: float = 0.25
    final_a_f: float = 0.5
    final_vmax: float = 1.0
    latency_s: float = 0.2
    lost_observe_s: float = 1.0
    lost_final_s: float = 0.5
    hysteresis: float = 1.1


class PlannerA:
    def __init__(self, num_envs: int, cfg: PlannerConfig = PlannerConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.mode = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.mode_since = torch.zeros(num_envs, device=device)
        self.prev_choice = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.v_close_prev = torch.zeros(num_envs, device=device)
        self.reach_inflate_m = 0.30          # = filter vehicle_r + margin (bench sets it from the filter config)
        self.reach_free_sphere_m = 0.35
        self.reach_inflate_z_m = 0.10        # vertical: vehicle half height + margin

    def reset(self, env_ids):
        self.mode[env_ids] = SEARCH
        self.mode_since[env_ids] = 0.0
        self.prev_choice[env_ids] = 0
        self.v_close_prev[env_ids] = 0.0

    def _set_mode(self, mask, m, t):
        changed = mask & (self.mode != m)
        self.mode = torch.where(mask, torch.full_like(self.mode, m), self.mode)
        self.mode_since = torch.where(changed, torch.full_like(self.mode_since, float(t)), self.mode_since)

    def step(self, t: float, p, v, yaw, track, belief, lmap, hfov: float, occluder=None):
        cfg = self.cfg
        N, dev = self.N, p.device
        since_det = float(t) - track.t_last
        # ---- mode transitions -----------------------------------------------------------------------------------
        self._set_mode((self.mode == SEARCH) & track.active & (track.hits >= 1), CONFIRM, t)
        self._set_mode((self.mode == CONFIRM) & (track.hits >= cfg.confirm_hits), OBSERVE, t)
        self._set_mode((self.mode == CONFIRM) & ~track.active, SEARCH, t)
        tp = track.x[:, :3]
        rel = tp - p
        d = rel[:, :2].norm(dim=-1)
        lost_obs = (self.mode == OBSERVE) & (since_det > cfg.lost_observe_s)
        if bool(lost_obs.any()):
            belief.collapse_to(lost_obs, tp[:, :2], sigma_m=2.0)
        self._set_mode(lost_obs, SEARCH, t)
        go_final = (self.mode == OBSERVE) & ((float(t) - self.mode_since) >= cfg.observe_hold_s) \
            & (d <= cfg.final_start_d_m) & (since_det < 0.3)
        self._set_mode(go_final, FINAL, t)
        self._set_mode((self.mode == FINAL) & (since_det > cfg.lost_final_s), OBSERVE, t)
        # ---- commands -------------------------------------------------------------------------------------------
        v_des = torch.zeros(N, 3, device=dev)
        yaw_target = yaw.clone()
        # SEARCH: viewpoint choice
        srch = self.mode == SEARCH
        if bool(srch.any()):
            vt, yt = self._search(t, p, yaw, belief, lmap, hfov, occluder)
            v_des = torch.where(srch[:, None], vt, v_des)
            yaw_target = torch.where(srch, yt, yaw_target)
        bearing = torch.atan2(rel[:, 1], rel[:, 0])
        trk = (self.mode == CONFIRM) | (self.mode == OBSERVE) | (self.mode == FINAL)
        yaw_target = torch.where(trk, bearing, yaw_target)
        u = rel[:, :2] / d.clamp(min=1e-6)[:, None]
        obs = self.mode == OBSERVE
        vo = (cfg.observe_gain * (d - cfg.observe_d_m)).clamp(-cfg.observe_vmax, cfg.observe_vmax)
        v_des[:, :2] = torch.where(obs[:, None], u * vo[:, None], v_des[:, :2])
        fin = self.mode == FINAL
        d_eff = d - self.v_close_prev * cfg.latency_s
        vc = torch.sqrt((cfg.final_v_term ** 2 + 2 * cfg.final_a_f * (d_eff - cfg.final_r_end_m)).clamp(min=0.0))
        vc = torch.minimum(vc, torch.full_like(vc, cfg.final_vmax))
        vc = torch.where(d_eff <= cfg.final_r_end_m, torch.zeros_like(vc), vc)
        v_des[:, :2] = torch.where(fin[:, None], track.x[:, 3:5] + u * vc[:, None], v_des[:, :2])
        self.v_close_prev = torch.where(fin, vc, torch.zeros_like(vc))
        dy = torch.atan2(torch.sin(yaw_target - yaw), torch.cos(yaw_target - yaw))
        yaw_rate = (cfg.yaw_gain * dy).clamp(-cfg.yaw_rate_max, cfg.yaw_rate_max)
        return v_des, yaw_rate

    def _search(self, t, p, yaw, belief, lmap, hfov, occluder=None):
        cfg = self.cfg
        N, dev = self.N, p.device
        ang = torch.arange(cfg.n_dirs, device=dev).float() * (2 * math.pi / cfg.n_dirs)
        offs = torch.cat([torch.zeros(1, 2, device=dev),
                          torch.stack([torch.cos(ang), torch.sin(ang)], -1) * cfg.step_m], 0)   # [Pc, 2]
        Pc = offs.shape[0]
        pos = p[:, None, :2] + offs[None]                                                     # [N, Pc, 2]
        # reachability: straight segment through known FREE space (current position always reachable)
        frac = torch.linspace(0.15, 1.0, 8, device=dev)
        seg = p[:, None, None, :2] + offs[None, :, None, :] * frac[None, None, :, None]       # [N, Pc, 8, 2]
        segz = torch.cat([seg, p[:, None, None, 2:3].expand(N, Pc, 8, 1)], -1)
        # the same inflated "occupied or unknown" grid the R4/R5 filter uses (review: planner and filter must agree)
        blk = lmap.blocked_window(t, inflate_m=self.reach_inflate_m, unknown_blocks=True,
                                  free_sphere_centre_O=p, free_sphere_r_m=self.reach_free_sphere_m,
                                  inflate_z_m=self.reach_inflate_z_m)
        reach = ~lmap.window_lookup(blk, segz.reshape(N, -1, 3)).reshape(N, Pc, 8).any(-1)
        reach[:, 0] = True
        heads = torch.arange(cfg.n_headings, device=dev).float() * (2 * math.pi / cfg.n_headings)
        prob = belief.prob()                                                                   # [N, Cn]
        cxy = belief.centres[:, :2]                                                            # [Cn, 2]
        rel = cxy[None, None] - pos[:, :, None, :]                                             # [N, Pc, Cn, 2]
        dist = rel.norm(dim=-1)
        brg = torch.atan2(rel[..., 1], rel[..., 0])
        inr = (dist <= cfg.det_range_m) & (dist > 0.5)
        # occlusion by MEASURED surfaces anywhere in the arena (coarse 2-D occluder map, search only)
        blocked = occluder.los_blocked(pos, cxy) if occluder is not None else torch.zeros(
            N, Pc, cxy.shape[0], dtype=torch.bool, device=dev)
        dd = brg[:, :, None, :] - heads[None, None, :, None]                                    # [N, Pc, H, Cn]
        dd = torch.atan2(torch.sin(dd), torch.cos(dd)).abs()
        vis = (dd <= hfov * 0.5) & (inr & ~blocked)[:, :, None, :]
        gain = (vis.float() * prob[:, None, None, :]).sum(-1)                                   # [N, Pc, H]
        turn = torch.atan2(torch.sin(heads[None, None, :] - yaw[:, None, None]),
                           torch.cos(heads[None, None, :] - yaw[:, None, None])).abs() / cfg.yaw_rate_max
        move = (offs.norm(dim=-1) / cfg.v_search_mps)[None, :, None]
        score = gain / (1.0 + turn + move)
        score = torch.where(reach[:, :, None], score, torch.full_like(score, -1.0))
        flat = score.reshape(N, -1)
        flat = flat + (torch.nn.functional.one_hot(self.prev_choice, flat.shape[1]).float()
                       * (cfg.hysteresis - 1.0) * flat.clamp(min=0))
        choice = flat.argmax(-1)
        self.prev_choice = choice
        pi, hi = choice // cfg.n_headings, choice % cfg.n_headings
        tgt = pos[torch.arange(N, device=dev), pi]
        vxy = tgt - p[:, :2]
        nrm = vxy.norm(dim=-1, keepdim=True)
        vxy = vxy / nrm.clamp(min=1e-6) * torch.minimum(nrm, torch.full_like(nrm, cfg.v_search_mps))
        v = torch.zeros(N, 3, device=dev)
        v[:, :2] = torch.where((pi == 0)[:, None], torch.zeros_like(vxy), vxy)
        return v, heads[hi]
