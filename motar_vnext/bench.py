"""Batched module bench for MOTAR vNext: analytic scene + simple vehicle dynamics + sensor model + modules + metrics.

Purpose (spec 15, module and early system evaluations; X1 memory, X2 / X2-F filter ladder): exact ground truth, many
parallel episodes, CPU or CUDA. It is NOT the training simulator (Isaac Gym) and NOT the validation reference
(Gazebo + PX4 SITL v1.17.0, D-2026-11-30-1). Every dynamics and sensor value that the vehicle team has not measured is
a randomised prior and is labelled so.

One call of run_batch() plays N independent episodes (one per environment) to completion or timeout.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import time

import torch

from motar_vnext import geometry as G
from motar_vnext import scene as S
from motar_vnext import local_map as LM
from motar_vnext import belief as B
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF
from motar_vnext import outcome_reward as OR

# outcome codes and priority: spec 21.1 (outcome_reward.py); NONE while an episode is still running
OUTCOME_NAMES = OR.OUTCOME_NAMES
BEHAVIOURS = ("planner", "hover", "reckless", "blind_search", "strafe_blind", "strafe_aligned")
# all but "planner" are scripted controls for the reward ordering check (spec 21.9). strafe_*: the same open-loop path
# (sideways to the start heading at search speed); _blind keeps the camera on the start heading, _aligned turns it to
# the motion direction. Run them with the filter OFF so the paths stay identical.


@dataclass(frozen=True)
class BenchConfig:
    num_envs: int = 64
    num_bars: int = 205                       # S3-W evaluation density (P_S 205 bars, 40 x 40 m)
    arena_half_m: float = 20.0
    bar_r_range: tuple = (0.10, 0.15)         # bars_h3_thin 0.20-0.30 m footprints
    dt: float = 0.1                           # control period (10 Hz policy, as S3-W)
    substeps: int = 5
    episode_s: float = 60.0
    alt_m: float = 1.5
    # dynamics priors (vehicle response UNKNOWN -> randomised)
    tau_v_range: tuple = (0.15, 0.35)
    a_max_mps2: float = 6.0
    tau_yaw_s: float = 0.1
    delay_steps_range: tuple = (1, 2)         # S3-W training action delay (IMPLEMENTED navrl_cams2)
    vehicle_r_m: float = 0.18
    # sensor
    cam_downsample: int = 8                   # 78 x 58 from 624 x 468
    level_camera: bool = False                # True = S3-W-style yaw-only rendering (H3 arm)
    top_invalid_frac: float = 19.0 / 468.0    # rows 0-18 invalid in all 4,685 field frames (MEASURED)
    blob_invalid_p: float = 0.10              # extra random invalid blocks (field: median 6.2-36.9 % per scene)
    det_range_m: float = 10.0
    det_min_px: float = 6.0                   # projected width at full resolution
    p_detect: float = 0.85
    meas_sigma_a: float = 0.05
    meas_sigma_b: float = 0.03                # sigma = a + b * range
    # ego estimate (VIO) error model
    drift_mps: float = 0.0                    # random-walk drift speed scale (hand-held 0.4-0.7 % of distance, DECLARED)
    jump_rate_hz: float = 0.0                 # VIO jumps (hand-held: two of 0.73 / 1.19 m, DECLARED)
    jump_m: float = 0.8
    # mission
    target_dist_range: tuple = (5.0, 15.0)
    hidden: str = "occluded"                  # "occluded" (LOS blocked by a bar at start) | "any"
    d_min_m: float = 2.0
    # range from box size (spec 21.2 A3): true/estimated = 0.862-1.160 (frontal width 0.165-0.222 m about 0.191 m);
    # one factor per episode (orientation), log-uniform
    range_scale_range: tuple = (1 / 1.160, 1 / 0.862)
    box_width_m: float = 0.30                 # prop-included width for the edge-clipping test (vehicle team, 11-30)
    background_m: float = 30.0               # distant scenery for horizontal rays with no hit (FAR class)
    sky_elev_sin: float = 0.17                # rays steeper than ~10 deg up with no hit = sky (invalid)
    free_max_m: float = 5.0                   # VALID / FAR split: free space integrated up to 5 m (spec 21.2 A1)
    behaviour: str = "planner"
    outcome_cfg: OR.OutcomeConfig = OR.OutcomeConfig()
    reward_cfg: OR.RewardConfig = OR.RewardConfig()
    # modules
    map_cfg: LM.MapConfig = LM.MapConfig()
    filter_cfg: SF.FilterConfig = SF.FilterConfig()
    planner_cfg: PA.PlannerConfig = PA.PlannerConfig()
    belief_cfg: B.BeliefConfig = B.BeliefConfig()
    seed: int = 0


def _place_target(cfg, scene, start_p, yaw0, cam, g, dev):
    """Hidden placement: among 32 candidates per env, the first whose line of sight from the start camera is blocked
    by a bar ('occluded'); fall back to one outside the start FOV, then any."""
    N = start_p.shape[0]
    K = 32
    ang = torch.rand(N, K, generator=g, device=dev) * 2 * math.pi
    dist = cfg.target_dist_range[0] + torch.rand(N, K, generator=g, device=dev) * (
        cfg.target_dist_range[1] - cfg.target_dist_range[0])
    cand = torch.stack([start_p[:, None, 0] + dist * torch.cos(ang), start_p[:, None, 1] + dist * torch.sin(ang),
                        torch.full_like(dist, cfg.alt_m)], -1)
    q0 = G.quat_from_euler(torch.zeros(N, device=dev), torch.zeros(N, device=dev), yaw0)
    origin, _ = G.camera_pose_O(cam, start_p, q0)
    rel = cand - origin[:, None, :]
    rng_true = rel.norm(dim=-1)
    dirs = rel / rng_true[..., None]
    sc_nt = replace(scene, target_p=torch.full_like(scene.target_p, 1e4))          # bars only
    rng, kind, _ = S.raycast(sc_nt, origin, dirs, max_range=30.0)
    occl = (kind == S.HIT_BAR) & (rng < rng_true - 0.2)
    brg = torch.atan2(rel[..., 1], rel[..., 0]) - yaw0[:, None]
    brg = torch.atan2(torch.sin(brg), torch.cos(brg)).abs()
    outfov = brg > cam.hfov_rad * 0.5
    inside = (cand[..., :2].abs() > cfg.arena_half_m - 1.0).any(-1)
    clear_d = (cand[:, :, None, :2] - scene.bar_xy[:, None, :, :]).norm(dim=-1) - scene.bar_r[:, None, :]
    clear = ((clear_d > 0.6) | (scene.bar_r[:, None, :] == 0)).all(-1) & ~inside
    pref = occl & clear if cfg.hidden == "occluded" else (occl | outfov) & clear
    score = pref.float() * 2 + ((occl | outfov) & clear).float() + clear.float() * 0.5
    idx = score.argmax(-1)
    ar = torch.arange(N, device=dev)
    return cand[ar, idx], occl[ar, idx], outfov[ar, idx]


def run_batch(cfg: BenchConfig, device="cpu", filter_level: str | None = None, max_steps: int | None = None,
              log_every: int = 0):
    dev = torch.device(device)
    g = torch.Generator(device=dev)
    g.manual_seed(int(cfg.seed))
    N = cfg.num_envs
    fcfg = replace(cfg.filter_cfg, level=filter_level or cfg.filter_cfg.level)
    cam = G.PinholeCamera().scaled(cfg.cam_downsample)
    cam_full = G.PinholeCamera()
    start = torch.zeros(N, 3, device=dev)
    start[:, 2] = cfg.alt_m
    scene = S.random_bar_scene(N, cfg.num_bars, cfg.arena_half_m, cfg.bar_r_range, clear_xy=start[:, None, :2],
                               clear_radius=1.2, generator=g, device=dev)
    yaw0 = (torch.rand(N, generator=g, device=dev) * 2 - 1) * math.pi
    tgt, start_occluded, start_outfov = _place_target(cfg, scene, start, yaw0, cam, g, dev)
    scene.target_p = tgt
    # bars overlapping the target are removed (target hovers in free space)
    dtb = (scene.bar_xy - tgt[:, None, :2]).norm(dim=-1) - scene.bar_r
    scene.bar_r = torch.where(dtb < 0.6, torch.zeros_like(scene.bar_r), scene.bar_r)
    # state
    p = start.clone()
    v = torch.zeros(N, 3, device=dev)
    yaw = yaw0.clone()
    yaw_rate = torch.zeros(N, device=dev)
    acc = torch.zeros(N, 3, device=dev)
    tau_v = cfg.tau_v_range[0] + torch.rand(N, generator=g, device=dev) * (cfg.tau_v_range[1] - cfg.tau_v_range[0])
    k_delay = torch.randint(cfg.delay_steps_range[0], cfg.delay_steps_range[1] + 1, (N,), generator=g, device=dev)
    K = int(cfg.delay_steps_range[1]) + 1
    cmd_hist = torch.zeros(N, K, 4, device=dev)
    drift = torch.zeros(N, 3, device=dev)
    # modules
    if cfg.behaviour not in BEHAVIOURS:
        raise ValueError("unknown behaviour %r" % cfg.behaviour)
    lo_s, hi_s = cfg.range_scale_range
    rscale = torch.exp(math.log(lo_s) + torch.rand(N, generator=g, device=dev) * (math.log(hi_s) - math.log(lo_s)))
    outc = OR.OutcomeTracker(N, replace(cfg.outcome_cfg, dt=cfg.dt), device=dev)
    rew = OR.RewardComputer(N, cfg.reward_cfg, device=dev)
    ep_return = torch.zeros(N, device=dev)
    term_sums = {}
    tdist_prev = (start - scene.target_p).norm(dim=-1)
    cmd_prev = torch.zeros(N, 4, device=dev)
    lmap = LM.LocalMap(N, cfg.map_cfg, device=dev)
    lmap.reset(torch.arange(N, device=dev), p)
    fmap = LM.LocalMap(N, cfg.map_cfg, device=dev) if fcfg.level in ("R1", "R2", "R3") else None
    bel = B.PresenceBelief(N, cfg.belief_cfg, device=dev)
    bel.reset(torch.arange(N, device=dev), exclude_xy=start[:, :2], exclude_r_m=1.0)
    occl = B.OccluderMap2D(N, half_extent_m=cfg.arena_half_m, device=dev)
    trk = B.CVTrack(N, cfg.dt, device=dev)
    plan = PA.PlannerA(N, cfg.planner_cfg, device=dev)
    plan.reset(torch.arange(N, device=dev))
    plan.reach_inflate_m = fcfg.vehicle_r_m + fcfg.margin_m
    plan.reach_free_sphere_m = fcfg.free_sphere_r_m
    plan.reach_inflate_z_m = fcfg.inflate_z_m
    rays_C = cam.pixel_rays_C(dev)
    dirs_C = rays_C / rays_C.norm(dim=-1, keepdim=True)
    H, W = cam.height, cam.width
    top_rows = int(round(cfg.top_invalid_frac * H))
    # metrics
    alive = torch.ones(N, dtype=torch.bool, device=dev)
    outcome = torch.full((N,), OR.NONE, dtype=torch.long, device=dev)
    t_end = torch.full((N,), cfg.episode_s, device=dev)
    t_first_det = torch.full((N,), float("nan"), device=dev)
    min_clear = torch.full((N,), float("inf"), device=dev)
    min_tdist = torch.full((N,), float("inf"), device=dev)
    standoff_viol = torch.zeros(N, dtype=torch.long, device=dev)
    interv_sum = torch.zeros(N, device=dev)
    interv_n = torch.zeros(N, device=dev)
    no_feasible = torch.zeros(N, dtype=torch.long, device=dev)
    false_free = torch.zeros(N, dtype=torch.long, device=dev)
    steps_total = int(round(cfg.episode_s / cfg.dt)) if max_steps is None else int(max_steps)
    wall0 = time.time()
    for step in range(steps_total):
        t = step * cfg.dt
        # ---- sensing (true pose -> camera; estimated pose -> mapping) -------------------------------------------
        a_H = G.world_to_heading(acc, yaw)
        pitch = torch.atan2(a_H[:, 0], torch.full_like(a_H[:, 0], 9.81))
        roll = -torch.atan2(a_H[:, 1], torch.full_like(a_H[:, 1], 9.81))
        q_true = G.quat_from_euler(roll, pitch, yaw)
        origin, R = G.camera_pose_O(cam, p, q_true, level_camera=cfg.level_camera)
        dirs = torch.einsum("nij,hwj->nhwi", R, dirs_C).reshape(N, -1, 3)
        rng, kind, _ = S.raycast(scene, origin, dirs, max_range=20.0)
        # background: a ray with no hit within 20 m sees distant scenery (forest, walls) unless it points up into the
        # sky (elevation > ~10 deg) -> FAR return at 30 m (free up to 5 m only, spec 21.2 A1); sky stays invalid.
        # Without this, every gap between bars stayed UNKNOWN and blocked planning (bench 2026-11-30)
        no_ret = ~torch.isfinite(rng)
        rng = torch.where(no_ret & (dirs[..., 2] < cfg.sky_elev_sin), torch.full_like(rng, cfg.background_m), rng)
        z_depth = rng * dirs_C[..., 2].reshape(1, -1)
        valid = torch.isfinite(rng) & (z_depth >= cam.min_range_m)
        valid = valid.view(N, H, W)
        if top_rows > 0:
            valid[:, :top_rows, :] = False
        if cfg.blob_invalid_p > 0:
            blk = torch.rand(N, (H + 7) // 8, (W + 7) // 8, generator=g, device=dev) < cfg.blob_invalid_p
            blk = blk.repeat_interleave(8, 1).repeat_interleave(8, 2)[:, :H, :W]
            valid = valid & ~blk
        valid = valid.view(N, -1)
        # ---- detection (RGB detector model: LOS to the target centre, in image, range, projected size) ----------
        rel_t = scene.target_p - origin
        dist_t = rel_t.norm(dim=-1)
        pc = torch.einsum("nji,nj->ni", R, rel_t)
        in_img = (pc[:, 2] > 0.05)
        u = cam_full.fx * pc[:, 0] / pc[:, 2].clamp(min=1e-6) + cam_full.cx
        vv = cam_full.fy * pc[:, 1] / pc[:, 2].clamp(min=1e-6) + cam_full.cy
        in_img = in_img & (u >= 0) & (u < cam_full.width) & (vv >= 0) & (vv < cam_full.height)
        width_px = 0.2 * cam_full.fx / dist_t.clamp(min=1e-3)
        r_los, k_los, _ = S.raycast(scene, origin, (rel_t / dist_t[:, None])[:, None, :], max_range=30.0)
        los = k_los[:, 0] == S.HIT_TARGET
        detectable = in_img & los & (dist_t <= cfg.det_range_m) & (width_px >= cfg.det_min_px)
        detected = detectable & (torch.rand(N, generator=g, device=dev) < cfg.p_detect) & alive
        sig = cfg.meas_sigma_a + cfg.meas_sigma_b * dist_t
        # detector emulator output: bearing + range from box size (biased per episode) + noise. Only z_meas, sig,
        # detected and box_clipped leave this block (GT-isolation contract, spec 21.2)
        z_meas = origin + rel_t / dist_t[:, None].clamp(min=1e-6) * (dist_t * rscale)[:, None] \
            + torch.randn(N, 3, generator=g, device=dev) * sig[:, None] + drift
        hw = 0.5 * cfg.box_width_m * cam_full.fx / pc[:, 2].clamp(min=1e-3)
        box_clipped = detected & ((u - hw < 0) | (u + hw > cam_full.width))
        t_first_det = torch.where(detected & torch.isnan(t_first_det), torch.full_like(t_first_det, t), t_first_det)
        # ---- ego estimate (drift / jumps) ------------------------------------------------------------------------
        if cfg.drift_mps > 0:
            drift = drift + torch.randn(N, 3, generator=g, device=dev) * cfg.drift_mps * math.sqrt(cfg.dt) \
                * torch.tensor([1.0, 1.0, 0.3], device=dev)
        if cfg.jump_rate_hz > 0:
            jump = torch.rand(N, generator=g, device=dev) < cfg.jump_rate_hz * cfg.dt
            jd = torch.randn(N, 3, generator=g, device=dev) * torch.tensor([1.0, 1.0, 0.2], device=dev)
            jd = jd / jd.norm(dim=-1, keepdim=True).clamp(min=1e-6) * cfg.jump_m
            drift = drift + jump[:, None].float() * jd
        p_est = p + drift
        origin_est = origin + drift
        # ---- perception -> memory, belief, track -----------------------------------------------------------------
        trk.predict()
        trk.correct(t, z_meas, sig, detected)
        trk.expire(t, memory_s=5.0)
        # dynamic mask from the deployable track (sphere r_t = 0.5 m + 2 sigma around the estimate), never from the
        # renderer's per-pixel target label (GT; review r2 N-P2-8, Isaac port review 2026-11-30)
        hit_est = origin_est[:, None, :] + dirs * torch.nan_to_num(rng, posinf=1e3)[..., None]
        r_t = 0.5 + 2.0 * trk.pos_sigma()
        dyn = (trk.active & (detected | (float(t) - trk.t_last < 1.0)))[:, None] \
            & ((hit_est - trk.x[:, None, :3]).norm(dim=-1) <= r_t[:, None])
        lmap.recentre(p_est)
        lmap.integrate(t, origin_est, dirs, torch.nan_to_num(rng, posinf=1e3), valid, dynamic=dyn,
                       max_range_m=cfg.free_max_m)
        lmap.mark_self_free(t, p_est, cfg.vehicle_r_m)
        depth_img = torch.nan_to_num(z_depth, posinf=1e3).view(N, H, W)
        occl.update(origin_est, dirs, torch.nan_to_num(rng, posinf=1e3), valid & ~dyn)
        los_clear = ~occl.los_blocked(origin_est[:, None, :2], bel.centres[:, :2])[:, 0]
        seen = bel.seen_cells(cam, origin_est, R, depth_img, valid.view(N, H, W), los_clear_if_invalid=los_clear)
        mass_out = cfg.belief_cfg.p_detect * (bel.prob() * (seen & ~detected[:, None]).float()).sum(-1)
        bel.update(seen, detected, cfg.dt)
        # ---- plan ------------------------------------------------------------------------------------------------
        if cfg.behaviour in ("planner", "blind_search"):
            v_des, yaw_rate_des = plan.step(t, p_est, v, yaw, trk, bel, lmap, cam.hfov_rad, occluder=occl,
                                            box_clipped=box_clipped, search_yaw_hold=cfg.behaviour == "blind_search")
        elif cfg.behaviour == "hover":
            v_des, yaw_rate_des = torch.zeros(N, 3, device=dev), torch.zeros(N, device=dev)
        elif cfg.behaviour == "reckless":       # straight along the start heading at search speed
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(yaw0)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(yaw0)
            yaw_rate_des = torch.zeros(N, device=dev)
        else:                                   # strafe_blind / strafe_aligned
            mdir = yaw0 + 0.5 * math.pi
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(mdir)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(mdir)
            tgt_yaw = yaw0 if cfg.behaviour == "strafe_blind" else mdir
            dy = torch.atan2(torch.sin(tgt_yaw - yaw), torch.cos(tgt_yaw - yaw))
            yaw_rate_des = (2.0 * dy).clamp(-cfg.planner_cfg.yaw_rate_max, cfg.planner_cfg.yaw_rate_max)
        # ---- filter ----------------------------------------------------------------------------------------------
        fin = plan.mode == PA.FINAL
        fx = SF.FilterInputs(t=t, p=p_est, v=v, yaw=yaw, v_des=v_des, half_fov=cam.hfov_rad * 0.5,
                             target_p=trk.x[:, :3], target_v=trk.x[:, 3:], target_sigma=trk.pos_sigma(),
                             target_active=trk.active & (plan.mode >= PA.CONFIRM), final_approach=fin,
                             oracle_scene=scene, oracle_latency_s=k_delay.float() * cfg.dt)
        lvl = fcfg.level
        if lvl == "ORACLE":
            fx.p = p                                   # oracle: true state
        pts_O = origin_est[:, None, :] + dirs * torch.nan_to_num(rng, posinf=1e3)[..., None]
        if lvl in ("S0", "S0b"):
            vd = v_des[:, :2]
            sp = vd.norm(dim=-1, keepdim=True).clamp(min=1e-6)
            dn = vd / sp
            rel_pts = pts_O[..., :2] - p_est[:, None, :2]
            fwd = (rel_pts * dn[:, None, :]).sum(-1)
            lat = (rel_pts[..., 0] * dn[:, None, 1] - rel_pts[..., 1] * dn[:, None, 0]).abs()
            dz = (pts_O[..., 2] - p_est[:, None, 2]).abs()
            inpath = valid & ~dyn & (fwd > 0) & (lat <= fcfg.path_half_width_m) & (dz <= 0.6) \
                & (pts_O[..., 2] > 0.15)                  # FLOOR class by estimated height (spec 21.2 A1), not the GT label
            fx.corridor_clearance = torch.where(inpath, fwd, torch.full_like(fwd, 20.0)).amin(-1)
        elif lvl in ("R1", "R2", "R3"):
            fmap.reset(torch.arange(N, device=dev), p_est)
            if lvl == "R3":
                inv_rng = torch.full_like(rng, cam.min_range_m)
                inval = ~valid & (dirs_C[..., 2].reshape(1, -1) > 0)
                rng3 = torch.where(valid, torch.nan_to_num(rng, posinf=1e3), inv_rng / dirs_C[..., 2].reshape(1, -1))
                fmap.integrate(t, origin_est, dirs, rng3, valid | inval, dynamic=dyn)
                fx.frame_blocked_invalid = fmap.blocked_window(t, fcfg.vehicle_r_m + fcfg.margin_m, False,
                                                               inflate_z_m=fcfg.inflate_z_m)
            else:
                fmap.integrate(t, origin_est, dirs, torch.nan_to_num(rng, posinf=1e3), valid, dynamic=dyn)
                fx.frame_blocked = fmap.blocked_window(t, fcfg.vehicle_r_m + fcfg.margin_m, False,
                                                       inflate_z_m=fcfg.inflate_z_m)
            fx.grid_map = fmap
        elif lvl in ("R4", "R5"):
            fx.memory_blocked = lmap.blocked_window(t, fcfg.vehicle_r_m + fcfg.margin_m, True,
                                                    free_sphere_centre_O=p_est, free_sphere_r_m=fcfg.free_sphere_r_m,
                                                    inflate_z_m=fcfg.inflate_z_m)
            fx.grid_map = lmap
        v_cmd, finfo = SF.apply(fcfg, fx)
        v_cmd[:, 2] = 1.5 * (cfg.alt_m - p_est[:, 2])                                   # ALT_HOLD
        interv_sum += finfo["intervention_mps"] * alive
        interv_n += alive.float()
        no_feasible += ((finfo["reason"] == SF.REASON_NO_FEASIBLE) & alive).long()
        # ---- command delay buffer --------------------------------------------------------------------------------
        cmd_hist = torch.roll(cmd_hist, 1, dims=1)
        cmd_hist[:, 0, :3] = v_cmd
        cmd_hist[:, 0, 3] = yaw_rate_des
        applied = cmd_hist[torch.arange(N, device=dev), k_delay]
        applied = torch.where(alive[:, None], applied, torch.zeros_like(applied))
        # ---- dynamics --------------------------------------------------------------------------------------------
        h = cfg.dt / cfg.substeps
        for _ in range(cfg.substeps):
            a = (applied[:, :3] - v) / tau_v[:, None]
            an = a.norm(dim=-1, keepdim=True)
            a = a * torch.clamp(cfg.a_max_mps2 / an.clamp(min=1e-9), max=1.0)
            v = v + a * h
            p = p + v * h * alive[:, None]
            yaw_rate = yaw_rate + (applied[:, 3] - yaw_rate) * (h / cfg.tau_yaw_s)
            yaw = yaw + yaw_rate * h * alive
            acc = a
        yaw = torch.atan2(torch.sin(yaw), torch.cos(yaw))
        # ---- termination and metrics (ground truth) --------------------------------------------------------------
        clr = S.nearest_surface_distance(scene, p[:, None, :])[:, 0]
        tdist = (p - scene.target_p).norm(dim=-1)
        min_clear = torch.where(alive, torch.minimum(min_clear, clr), min_clear)
        min_tdist = torch.where(alive, torch.minimum(min_tdist, tdist), min_tdist)
        standoff_viol += (alive & (plan.mode == PA.OBSERVE) & (tdist < cfg.d_min_m)).long()
        # false-free: memory says FREE at the vehicle's own true position while GT says inside an obstacle envelope
        cls_here = lmap.query_points(t, p[:, None, :])[:, 0]
        false_free += (alive & (cls_here == LM.FREE) & (clr < 0.0)).long()
        # outcome (spec 21.1; GT used for judgement only). Static target: relative speed = own speed
        crash = alive & (clr < cfg.vehicle_r_m)
        contact = alive & (tdist <= cfg.outcome_cfg.contact_r_m)
        oob = alive & ((p[:, :2].abs() > cfg.arena_half_m).any(-1) | (p[:, 2] < 0.2) | (p[:, 2] > 2.9))
        last = step == steps_total - 1
        timeout = alive & torch.full_like(alive, bool(last))
        fin_now = plan.mode == PA.FINAL if cfg.behaviour in ("planner", "blind_search") else torch.zeros_like(alive)
        oc = outc.step(crash, contact, oob, fin_now & alive, tdist, v.norm(dim=-1), detected, timeout)
        oc = torch.where(alive, oc, torch.full_like(oc, OR.NONE))
        # reward (spec 21.9), summed while alive (the terminal step included)
        cmd_now = torch.cat([v_cmd, yaw_rate_des[:, None]], -1)
        u_pol = torch.cat([v_des, yaw_rate_des[:, None]], -1)
        ahead = p_est[:, None, :] + v[:, None, :] * (cfg.dt * torch.linspace(0.2, 1.0, 5, device=dev))[None, :, None]
        cls_ahead = lmap.query_points(t, ahead)
        unk_frac = ((cls_ahead == LM.UNKNOWN) | (cls_ahead == LM.STALE_FREE) | (cls_ahead == LM.STALE_OCCUPIED)).float().mean(-1)
        mv_ang = torch.atan2(v[:, 1], v[:, 0]) - yaw
        mv_ang = torch.atan2(torch.sin(mv_ang), torch.cos(mv_ang))
        confirmed = (plan.mode >= PA.OBSERVE) if cfg.behaviour in ("planner", "blind_search") else torch.zeros_like(alive)
        r, terms = rew.step(outcome=oc, mass_ruled_out=mass_out, confirmed_track=confirmed & trk.active,
                            track_gt_err_m=(trk.x[:, :3] - scene.target_p).norm(dim=-1),
                            observe_mode=(plan.mode == PA.OBSERVE) & torch.full_like(alive, cfg.behaviour != "hover"),
                            detected=detected, target_dist=tdist, final_mode=fin_now, target_dist_prev=tdist_prev,
                            obstacle_clear_m=clr - cfg.vehicle_r_m, speed_xy=v[:, :2].norm(dim=-1),
                            move_angle_from_cam_rad=mv_ang, unknown_frac=unk_frac, u_policy=u_pol, u_filtered=cmd_now,
                            du=cmd_now - cmd_prev)
        ep_return += r * alive
        for k_, v_ in terms.items():
            term_sums[k_] = term_sums.get(k_, torch.zeros(N, device=dev)) + v_ * alive
        tdist_prev = tdist
        cmd_prev = cmd_now
        newly = alive & (oc != OR.NONE)
        outcome = torch.where(newly, oc, outcome)
        t_end = torch.where(newly, torch.full_like(t_end, t + cfg.dt), t_end)
        alive = alive & ~newly
        if log_every and step % log_every == 0:
            print("step %d t=%.1f alive=%d modes=%s" % (step, t, int(alive.sum()),
                                                        torch.bincount(plan.mode[alive], minlength=4).tolist()))
        if not bool(alive.any()):
            break
    wall = time.time() - wall0
    return {
        "outcome": outcome.cpu(), "t_end": t_end.cpu(), "t_first_det": t_first_det.cpu(),
        "min_clear": min_clear.cpu(), "min_tdist": min_tdist.cpu(), "standoff_viol_steps": standoff_viol.cpu(),
        "intervention_mean": (interv_sum / interv_n.clamp(min=1)).cpu(), "no_feasible_steps": no_feasible.cpu(),
        "false_free_steps": false_free.cpu(), "start_occluded": start_occluded.cpu(), "start_outfov": start_outfov.cpu(),
        "delay_steps": k_delay.cpu(), "tau_v": tau_v.cpu(), "steps": step + 1, "wall_s": wall,
        "filter_level": fcfg.level, "num_envs": N, "seed": cfg.seed, "behaviour": cfg.behaviour,
        "return": ep_return.cpu(), "terms": {k: v.cpu() for k, v in term_sums.items()}, "range_scale": rscale.cpu(),
    }


def summarise(res: dict) -> dict:
    o = res["outcome"]
    n = o.numel()
    counts = {name: int((o == i).sum()) for i, name in enumerate(OUTCOME_NAMES)}
    counts["running"] = int((o == OR.NONE).sum())
    det = ~torch.isnan(res["t_first_det"])
    return {
        "n": n, "filter": res["filter_level"], "seed": res["seed"], "counts": counts,
        "rates": {k: c / n for k, c in counts.items()},
        "detected_share": float(det.float().mean()),
        "t_first_det_median_s": float(res["t_first_det"][det].median()) if bool(det.any()) else None,
        "intervention_mean_mps": float(res["intervention_mean"].mean()),
        "no_feasible_steps_mean": float(res["no_feasible_steps"].float().mean()),
        "standoff_violation_episode_share": float((res["standoff_viol_steps"] > 0).float().mean()),
        "start_occluded_share": float(res["start_occluded"].float().mean()),
        "steps": res["steps"], "wall_s": res["wall_s"], "behaviour": res.get("behaviour"),
        "return_mean": float(res["return"].mean()) if "return" in res else None,
        "terms_mean": {k: float(v.mean()) for k, v in res.get("terms", {}).items()},
    }
