"""Planner A: the non-learned baseline for D (mission modes) and E (local motion) of structure R (spec 3-4, 9).

Modes: SEARCH -> CONFIRM -> OBSERVE -> FINAL -> (bench ends the episode). A lost track sends OBSERVE back to SEARCH
with the belief collapsed around the last track (RE-SEARCH); FINAL falls back to OBSERVE.
SEARCH picks a viewpoint (position candidate x heading) by expected revealed belief mass per unit time, a geometric
observation prediction (spec 8 function 3): the cells in the candidate FOV and detection range, without occlusion
reasoning beyond the map (v0). Position candidates must be reachable along known-FREE space (map query).
OBSERVE keeps the drone at the standoff d_obs, centred in view. FINAL closes with the latency-compensated distance law
of spec H8: v_close = min(v_max, sqrt(v_term^2 + 2 a_f (d_eff - d*))), d_eff = d - v_close_prev * t_l, on the
nominal range estimate (spec 21.6; the conservative lower bound is for the filter keep-out only).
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
    yaw_rate_max: float = 1.5708         # 90 deg/s, our cap (user 2026-11-30, D-2026-11-30-6; PX4 limits offboard only by
                                         # MC_YAWRATE_MAX 200 deg/s). 60 deg/s was the CAM-S2b contract, not vNext
    det_range_m: float = 10.0
    confirm_hits: int = 3
    observe_d_m: float = 2.5             # OBSERVE band [2.0, 3.5] m (spec 21.5)
    observe_gain: float = 0.8
    observe_vmax: float = 1.0
    observe_hold_s: float = 3.0          # confirmed track held in OBSERVE before FINAL (spec 21.5)
    final_start_d_m: float = 2.6         # FINAL entry distance (spec 21.5; 20.1 had 2.0 with OBSERVE at 3.0)
    final_r_end_m: float = 0.60          # stop target d* (user 2026-11-30, D-2026-11-30-4)
    final_v_term: float = 0.10
    final_a_f: float = 0.5
    final_vmax: float = 0.5
    latency_s: float = 0.2
    lost_observe_s: float = 1.0
    lost_final_s: float = 0.3
    final_target_vmax: float = 0.2      # static-target rule: no FINAL if the track moves faster (spec 20.1)
    hysteresis: float = 1.1
    fov_move_half_deg: float = 28.0     # move only along the camera heading (HFOV/2 - 5 deg, spec 21.6)
    min_gain: float = 1e-4              # below this every viewpoint is 'exhausted' -> frontier fallback


class PlannerA:
    def __init__(self, num_envs: int, cfg: PlannerConfig = PlannerConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        self.mode = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.mode_since = torch.zeros(num_envs, device=device)
        self.prev_choice = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.v_close_prev = torch.zeros(num_envs, device=device)
        self.commit_until = torch.full((num_envs,), -1.0, device=device)   # SEARCH move commitment (spec 21.6)
        self.futile = None        # [N, Cn] times a cell was predicted visible from here but not actually seen
        self.reach_inflate_m = 0.30          # = filter vehicle_r + margin (bench sets it from the filter config)
        self.reach_free_sphere_m = 0.35
        self.reach_inflate_z_m = 0.10        # vertical: vehicle half height + margin

    def reset(self, env_ids):
        self.mode[env_ids] = SEARCH
        self.mode_since[env_ids] = 0.0
        self.prev_choice[env_ids] = 0
        self.v_close_prev[env_ids] = 0.0
        self.commit_until[env_ids] = -1.0
        if self.futile is not None:
            self.futile[env_ids] = 0

    def _set_mode(self, mask, m, t):
        changed = mask & (self.mode != m)
        self.mode = torch.where(mask, torch.full_like(self.mode, m), self.mode)
        self.mode_since = torch.where(changed, torch.full_like(self.mode_since, float(t)), self.mode_since)

    def step(self, t: float, p, v, yaw, track, belief, lmap, hfov: float, occluder=None, box_clipped=None,
             search_yaw_hold: bool = False):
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
        clipped = box_clipped if box_clipped is not None else torch.zeros(N, dtype=torch.bool, device=dev)
        slow = track.x[:, 3:5].norm(dim=-1) <= cfg.final_target_vmax
        go_final = (self.mode == OBSERVE) & ((float(t) - self.mode_since) >= cfg.observe_hold_s) \
            & (d <= cfg.final_start_d_m) & (since_det < 0.3) & slow & ~clipped
        self._set_mode(go_final, FINAL, t)
        # FINAL aborts (spec 20.1, 22.3): detection lost, box clipped at the image edge (range from size invalid,
        # target closer than ~0.45 m), or the track starts moving
        abort = (self.mode == FINAL) & ((since_det > cfg.lost_final_s) | clipped | ~slow)
        self._set_mode(abort, OBSERVE, t)
        # ---- commands -------------------------------------------------------------------------------------------
        v_des = torch.zeros(N, 3, device=dev)
        yaw_target = yaw.clone()
        # SEARCH: viewpoint choice
        srch = self.mode == SEARCH
        if bool(srch.any()):
            vt, yt = self._search(t, p, yaw, belief, lmap, hfov, occluder)
            v_des = torch.where(srch[:, None], vt, v_des)
            if not search_yaw_hold:                 # search_yaw_hold: scripted 'blind' control behaviour only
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
        """Viewpoint choice (spec 21.6): candidates are 'turn to heading h and stay' or 'turn to h, then move forward
        along h by step_m'. Motion is only ever along the camera heading (the corridor must be known FREE in the map, so
        the vehicle never flies into space it has not seen); a move starts only once the heading error is within
        fov_move_half_deg. Score = expected revealed belief mass / (1 + turn time + move time)."""
        cfg = self.cfg
        N, dev = self.N, p.device
        heads = torch.arange(cfg.n_headings, device=dev).float() * (2 * math.pi / cfg.n_headings)   # [H]
        Hn = heads.shape[0]
        fwd = torch.stack([torch.cos(heads), torch.sin(heads)], -1) * cfg.step_m                 # [H, 2]
        offs = torch.cat([torch.zeros(1, 2, device=dev), fwd], 0)                                 # [1 + H, 2]
        Pc = offs.shape[0]
        pos = p[:, None, :2] + offs[None]                                                         # [N, Pc, 2]
        frac = torch.linspace(0.15, 1.0, 8, device=dev)
        seg = p[:, None, None, :2] + offs[None, :, None, :] * frac[None, None, :, None]           # [N, Pc, 8, 2]
        segz = torch.cat([seg, p[:, None, None, 2:3].expand(N, Pc, 8, 1)], -1)
        # the same inflated "occupied or unknown" grid the R4/R5 filter uses (review: planner and filter must agree)
        blk = lmap.blocked_window(t, inflate_m=self.reach_inflate_m, unknown_blocks=True,
                                  free_sphere_centre_O=p, free_sphere_r_m=self.reach_free_sphere_m,
                                  inflate_z_m=self.reach_inflate_z_m)
        reach = ~lmap.window_lookup(blk, segz.reshape(N, -1, 3)).reshape(N, Pc, 8).any(-1)
        reach[:, 0] = True
        prob = belief.prob()                                                                       # [N, Cn]
        cxy = belief.centres[:, :2]                                                                # [Cn, 2]
        rel = cxy[None, None] - pos[:, :, None, :]                                                 # [N, Pc, Cn, 2]
        dist = rel.norm(dim=-1)
        brg = torch.atan2(rel[..., 1], rel[..., 0])
        inr = (dist <= cfg.det_range_m) & (dist > 0.5)
        blocked = occluder.los_blocked(pos, cxy) if occluder is not None else torch.zeros(
            N, Pc, cxy.shape[0], dtype=torch.bool, device=dev)
        dd = brg[:, :, None, :] - heads[None, None, :, None]                                        # [N, Pc, H, Cn]
        dd = torch.atan2(torch.sin(dd), torch.cos(dd)).abs()
        vis = (dd <= hfov * 0.5) & (inr & ~blocked)[:, :, None, :]
        # futility discount: the 2-D occluder model can predict a cell visible that the depth never shows (thin or
        # unmapped occluders, invalid pixels). Each time the current view predicted a cell visible but the belief update
        # did not see it, its weight halves, so the planner does not stare at it forever (bench 2026-11-30).
        if self.futile is None or self.futile.shape != prob.shape:
            self.futile = torch.zeros_like(prob, dtype=torch.uint8)
        last_seen = getattr(belief, "last_seen", None)
        if last_seen is not None:
            dd0 = torch.atan2(torch.sin(brg[:, 0] - yaw[:, None]), torch.cos(brg[:, 0] - yaw[:, None])).abs()
            vis_now = (dd0 <= hfov * 0.5) & inr[:, 0] & ~blocked[:, 0]
            miss = vis_now & ~last_seen
            self.futile = torch.where(miss, (self.futile + 1).clamp(max=20), self.futile)
            self.futile = torch.where(last_seen, torch.zeros_like(self.futile), self.futile)
        w = prob * torch.pow(0.5, self.futile.float())
        gain = (vis.float() * w[:, None, None, :]).sum(-1)                                          # [N, Pc, H]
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
        exhausted = score.reshape(N, -1).amax(-1) < cfg.min_gain
        score = torch.where(exhausted[:, None, None], fb, score)
        score = torch.where(reach[:, :, None] & allowed[None], score, torch.full_like(score, -1.0))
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
        pi, hi = choice // Hn, choice % Hn
        h_sel = heads[hi]
        tgt = pos[torch.arange(N, device=dev), pi]
        vxy = tgt - p[:, :2]
        nrm = vxy.norm(dim=-1, keepdim=True)
        vxy = vxy / nrm.clamp(min=1e-6) * torch.minimum(nrm, torch.full_like(nrm, cfg.v_search_mps))
        herr = torch.atan2(torch.sin(h_sel - yaw), torch.cos(h_sel - yaw)).abs()
        go = (pi > 0) & (herr <= math.radians(cfg.fov_move_half_deg))
        v = torch.zeros(N, 3, device=dev)
        v[:, :2] = torch.where(go[:, None], vxy, torch.zeros_like(vxy))
        return v, h_sel
