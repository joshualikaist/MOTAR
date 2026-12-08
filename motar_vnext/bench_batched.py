"""Batched (GPU) bench path: bench.run_batch with every environment in lock-step and no per-env Python in the step loop
(D-2026-12-04-6; GPU port 2026-12-04). bench.run_batch stays the CPU reference, byte-unchanged.

Modes
- rng='legacy' (CPU only): the torch.Generator streams of bench.run_batch in the same order, the original raycast,
  detector emulator and GTRouteTarget stepped in the loop. The result must equal bench.run_batch byte for byte (Level A
  of the equivalence check: proves the restructuring changed nothing).
- rng='counter' (CPU or CUDA): rng.CounterRNG keyed by (seed, stream, global env id, step, slot): identical numbers on
  every device and for every N / env_offset. The moving target uses one numpy generator per env (FINDING 2026-12-04:
  the shared generator couples envs) and its trajectory is precomputed on the CPU before the loop for the whole episode
  (it never depends on our vehicle; a target route failure is recorded with its step and raised only if the env is still
  alive then, as in the original, at the next sync boundary). Level B compares counter CPU with counter CUDA.

Host synchronisation in the counter loop: one `alive.any()` every `sync_every` steps (early exit and deferred error
flags). TF32 is switched off and asserted. Differences from run_batch other than the RNG: trace hooks reduced to the
per-step decision record (`record=True`), no det_hook / f_io digests.
"""
from __future__ import annotations

import copy
from dataclasses import replace
import math
import time

import numpy as np
import torch

from motar_vnext import bench as BB
from motar_vnext import detector_emulator as DE
from motar_vnext import geometry as G
from motar_vnext import gpu_port as GP
from motar_vnext import local_map as LM
from motar_vnext import moving_target as MT
from motar_vnext import obs_builder as OB
from motar_vnext import outcome_reward as OR
from motar_vnext import pipeline as PL
from motar_vnext import planner_a as PA
from motar_vnext import realism as REAL
from motar_vnext import rng as RNG
from motar_vnext import safety_filter as SF
from motar_vnext import scene as S


ROUTE_FAIL = -2            # outcome code of an env excluded by route_fail='exclude' (NONE = -1 is still running)


class _Legacy:
    """bench.run_batch's generators and draw order."""

    def __init__(self, seed, dev):
        self.g = torch.Generator(device=dev); self.g.manual_seed(int(seed))
        self.g_depth = torch.Generator(device=dev); self.g_depth.manual_seed(int(seed) + BB.STREAM_DEPTH)
        self.g_det = torch.Generator(device=dev); self.g_det.manual_seed(int(seed) + BB.STREAM_DET)
        self.g_ego = torch.Generator(device=dev); self.g_ego.manual_seed(int(seed) + BB.STREAM_EGO)
        self.g_real = None


def _random_bar_scene_u(N, cfg, start, u_xy, u_r, dev):
    """scene.random_bar_scene with given uniforms (same arithmetic)."""
    xy = (u_xy * 2 - 1) * cfg.arena_half_m
    r = cfg.bar_r_range[0] + u_r * (cfg.bar_r_range[1] - cfg.bar_r_range[0])
    clear_xy = start[:, None, :2]
    d = (xy[:, :, None, :] - clear_xy[:, None, :, :].to(xy)).norm(dim=-1)
    bad = (d < (1.2 + r[:, :, None])).any(-1)
    r = torch.where(bad, torch.zeros_like(r), r)
    h = torch.full_like(r, 3.0)
    tp = torch.zeros(N, 3, device=dev)
    tp[:, 2] = 1.5
    half = torch.tensor([0.10, 0.10, 0.04], device=dev).expand(N, 3).clone()
    return S.BarScene(xy, r, h, tp, half)


def _place_target_u(cfg, scene, start_p, yaw0, cam, ang_u, dist_u, dev, raycast_fn):
    """bench._place_target with given uniforms and raycast (same arithmetic and the same CPU route-room predicate)."""
    N = start_p.shape[0]
    ang = ang_u * 2 * math.pi
    dist = cfg.target_dist_range[0] + dist_u * (cfg.target_dist_range[1] - cfg.target_dist_range[0])
    cand = torch.stack([start_p[:, None, 0] + dist * torch.cos(ang), start_p[:, None, 1] + dist * torch.sin(ang),
                        torch.full_like(dist, cfg.alt_m)], -1)
    q0 = G.quat_from_euler(torch.zeros(N, device=dev), torch.zeros(N, device=dev), yaw0)
    origin, _ = G.camera_pose_O(cam, start_p, q0)
    rel = cand - origin[:, None, :]
    rng_true = rel.norm(dim=-1)
    dirs = rel / rng_true[..., None]
    sc_nt = replace(scene, target_p=torch.full_like(scene.target_p, 1e4))
    rng, kind, _ = raycast_fn(sc_nt, origin, dirs, max_range=30.0)
    occl = (kind == S.HIT_BAR) & (rng < rng_true - 0.2)
    brg = torch.atan2(rel[..., 1], rel[..., 0]) - yaw0[:, None]
    brg = torch.atan2(torch.sin(brg), torch.cos(brg)).abs()
    outfov = brg > cam.hfov_rad * 0.5
    inside = (cand[..., :2].abs() > cfg.arena_half_m - 1.0).any(-1)
    clear_d = (cand[:, :, None, :2] - scene.bar_xy[:, None, :, :]).norm(dim=-1) - scene.bar_r[:, None, :]
    clear = ((clear_d > 0.6) | (scene.bar_r[:, None, :] == 0)).all(-1) & ~inside
    if cfg.target_motion == "route":
        mc = cfg.moving_target_cfg
        sup = support_bound(cfg)                        # counter mode: config bound, not the batch maximum
        ext = scene.bar_r[:, None, :] + sup + mc.tracking_margin_m
        dxy = (cand[:, :, None, :2] - scene.bar_xy[:, None, :, :]).abs()
        in_box = (dxy <= ext[..., None]).all(-1) & (scene.bar_r[:, None, :] > 0)
        lim = cfg.arena_half_m - mc.boundary_margin_m - sup
        clear = clear & ~in_box.any(-1) & (cand[..., :2].abs() < lim).all(-1)
        arena_hi = torch.full((N, 2), cfg.arena_half_m, device=dev)
        # CPU predicate, evaluated only for candidates that passed the cheap tests (the result is masked by `clear`)
        room = MT.route_start_room_mask(cand[..., :2], scene.bar_xy, scene.bar_r[..., None].expand(-1, -1, 2),
                                        -arena_hi, arena_hi, sup, cfg=mc)
        clear &= room
    pref = occl & clear if cfg.hidden == "occluded" else (occl | outfov) & clear
    score = pref.float() * 2 + ((occl | outfov) & clear).float() + clear.float() * 0.5
    if not bool(clear.any(-1).all()):
        raise RuntimeError("target placement exhausted candidates; obstacle deletion forbidden")
    idx = score.argmax(-1)
    ar = torch.arange(N, device=dev)
    return cand[ar, idx], occl[ar, idx], outfov[ar, idx]


def _tape_one(cfg, bar_xy, bar_r, target_p, t_sup, speed_u, steps, seed, gid, progress=None, geometry_cache_entries=0,
              native_certificate_dir=None):
    """Target tape of ONE env (its own GTRouteTarget and generator): nothing another env does can change it."""
    mt = GP.BatchedRouteTarget(1, cfg.moving_target_cfg, seed=int(seed) + BB.STREAM_TARGET, env_gids=[gid])
    if geometry_cache_entries:
        mt.enable_geometry_cache(geometry_cache_entries)
    if native_certificate_dir is not None:
        mt.enable_native_certificate(native_certificate_dir)
    ah = torch.full((1, 2), cfg.arena_half_m)
    P = torch.zeros(steps + 1, 1, 3)
    V = torch.zeros(steps + 1, 1, 3)
    P[:] = target_p.reshape(1, 1, 3)
    fail = steps + 1
    if progress is not None:
        progress("reset", gid=int(gid))
    try:
        mt.reset_with_speed_u(torch.arange(1), target_p.reshape(1, 3), bar_xy[None], bar_r[None, :, None].expand(-1, -1, 2),
                              -ah, ah, t_sup, speed_u.reshape(1))
    except RuntimeError:
        return P, V, 0, mt.records()                         # no route-safe start: route failure at step 0
    P[0] = mt.p
    alive = torch.ones(1, dtype=torch.bool)
    for k in range(steps):
        if progress is not None and k % 50 == 0:
            progress("step", gid=int(gid), step=k)
        try:
            p, v = mt.step(cfg.dt, alive)
        except RuntimeError:
            fail = k
            P[k + 1:] = P[k]                                 # frozen after the failure (never read while alive)
            break
        P[k + 1], V[k + 1] = p, v
    return P, V, fail, mt.records()


def _tape_chunk(cfg, bar_xy, bar_r, target_p, t_sup, speed_u, steps, seed, env_gids, progress_dir=None,
                geometry_cache_entries=0, native_certificate_dir=None):
    """Target tapes of a subset of envs, one independent target per env (CPU)."""
    cfg.moving_target_cfg.validate(cfg.dt)
    n = bar_xy.shape[0]
    P = torch.zeros(steps + 1, n, 3)
    V = torch.zeros(steps + 1, n, 3)
    fail = torch.full((n,), steps + 1, dtype=torch.long)
    keys = ("speed", "plan_fail", "routes", "start_fallback", "floor_relaxed", "lookahead_growths", "tail_backtracks")
    rec = {k: [] for k in keys}
    calls, wall = 0, 0.0
    # Optional execution telemetry never changes route draws, failures or tape values.
    stream = stack_stream = None
    if progress_dir is not None:
        import faulthandler
        import json
        import os
        from pathlib import Path
        directory = Path(progress_dir)
        directory.mkdir(parents=True, exist_ok=True)
        stream = (directory / ("worker_%d.jsonl" % os.getpid())).open("a", buffering=1)
        stack_stream = (directory / ("stack_%d.log" % os.getpid())).open("a")

    def progress(event, **fields):
        stream.write(json.dumps(dict(event=event, time=time.time(), **fields)) + "\n")

    for e in range(n):
        started = time.monotonic()
        if stream is not None:
            progress("env_start", gid=int(env_gids[e]))
            faulthandler.dump_traceback_later(30, repeat=True, file=stack_stream)
        try:
            Pe, Ve, fe, r = _tape_one(cfg, bar_xy[e], bar_r[e], target_p[e], t_sup, speed_u[e], steps, seed, env_gids[e],
                                     progress=progress if stream is not None else None,
                                     geometry_cache_entries=geometry_cache_entries,
                                     native_certificate_dir=native_certificate_dir)
        finally:
            if stream is not None:
                faulthandler.cancel_dump_traceback_later()
        if stream is not None:
            progress("env_end", gid=int(env_gids[e]), wall_s=time.monotonic()-started,
                     fail_step=int(fe), plan_calls=r["plan_calls"], plan_wall_s=r["plan_wall_s"])
        P[:, e], V[:, e], fail[e] = Pe[:, 0], Ve[:, 0], fe
        for k in keys:
            rec[k].append(r[k][0])
        calls += r["plan_calls"]
        wall += r["plan_wall_s"]
    if stream is not None:
        stream.close()
        stack_stream.close()
    return P, V, fail, {k: torch.stack(v) for k, v in rec.items()}, calls, wall


def target_tape(cfg, scene, t_sup, speed_u, steps, seed, env_gids, workers: int = 0,
                chunk_size: int | None = None, progress_dir=None, geometry_cache_entries=0,
                native_certificate_dir=None):
    """Precompute the moving target (CPU, per-env generators): p [T+1, N, 3], v [T+1, N, 3] (index k = after k steps)
    and fail_step [N] (first step whose route failed; T+1 = none). The target never depends on our vehicle.
    workers > 0: env chunks in a ProcessPoolExecutor (a dead worker raises BrokenProcessPool, never hangs); the result
    is identical to workers = 0 (per-env generators)."""
    N = scene.bar_xy.shape[0]
    bxy, br = scene.bar_xy.detach().cpu(), scene.bar_r.detach().cpu()
    tp, su = scene.target_p.detach().cpu(), torch.as_tensor(speed_u).detach().cpu()
    gids = [int(g) for g in env_gids]
    if chunk_size is not None and (isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size < 1):
        raise ValueError("target tape chunk_size must be a positive integer")
    if workers <= 0 or N < 2 * max(1, workers):
        P, V, fail, rec, calls, wall = _tape_chunk(cfg, bxy, br, tp, t_sup, su, steps, seed, gids, progress_dir,
                                                geometry_cache_entries, native_certificate_dir)
        rec.update(plan_calls=calls, plan_wall_s=wall)
        return P, V, fail, rec
    import concurrent.futures as cf
    import multiprocessing as mp
    bounds = ([round(i * N / workers) for i in range(workers + 1)] if chunk_size is None
              else list(range(0, N, chunk_size)) + [N])
    parts = [None] * (len(bounds)-1)
    with cf.ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
        futs = {ex.submit(_tape_chunk, cfg, bxy[a:b], br[a:b], tp[a:b], t_sup, su[a:b], steps, seed, gids[a:b], progress_dir,
                          geometry_cache_entries, native_certificate_dir): i
                for i, (a, b) in enumerate(zip(bounds[:-1], bounds[1:]))}
        for f in cf.as_completed(futs):
            parts[futs[f]] = f.result()
    P = torch.cat([x[0] for x in parts], 1)
    V = torch.cat([x[1] for x in parts], 1)
    fail = torch.cat([x[2] for x in parts])
    rec = {k: torch.cat([x[3][k] for x in parts]) for k in parts[0][3]}
    rec.update(plan_calls=sum(x[4] for x in parts), plan_wall_s=sum(x[5] for x in parts))
    return P, V, fail, rec


def _place_dynobs(cfg, scene, start, dynobs, t_sup, moving, proposal_u):
    """bench.run_batch's moving-obstacle placement loop (reset time), then BB.join_dynobs (returns the route bars)."""
    N = start.shape[0]
    dev = start.device
    ah = torch.full((N, 2), cfg.arena_half_m, device=dev)
    target_extent = .95 + t_sup + (cfg.moving_target_cfg.tracking_margin_m if moving else 0.)
    for attempt in range(129):
        bad = (dynobs.centre - start[:, None, :2]).norm(dim=-1) < 2
        delta = (dynobs.centre - scene.target_p[:, None, :2]).abs()
        bad |= (delta <= target_extent).all(-1)
        if moving and not bool(bad.any()):
            xy = torch.cat([scene.bar_xy, dynobs.centre], 1)
            half = torch.cat([scene.bar_r[..., None].expand(-1, -1, 2), torch.full_like(dynobs.centre, .95)], 1)
            room = MT.route_start_room_mask(scene.target_p[:, None, :2], xy, half, -ah, ah, t_sup,
                                            cfg=cfg.moving_target_cfg)[:, 0]
            bad |= ~room[:, None]
        if not bool(bad.any()):
            break
        if attempt == 128:
            raise RuntimeError("moving obstacle placement exhausted candidates; deletion forbidden")
        proposal = -ah[:, None, :] + 2 + proposal_u(attempt) * (2 * ah - 4)[:, None, :]
        dynobs.centre = torch.where(bad[..., None], proposal, dynobs.centre)
    return BB.join_dynobs(cfg, scene, dynobs.centre)


def support_bound(cfg: BB.BenchConfig) -> float:
    """Counter mode: the target's xy support radius from the LARGEST target the config can draw (bench.run_batch uses
    the batch maximum, which couples envs). Conservative: >= every env's own support."""
    if cfg.target_quad:
        w = .222
        return MT.xy_support_from_half([w / 2, w / 2, w * .08])
    return MT.xy_support_from_half([0.10, 0.10, 0.04])


def _place_dynobs_per_env(cfg, scene, start, dynobs, t_sup, moving, proposal_u):
    """Counter mode: _place_dynobs with each env's acceptance decided by its own tests only (the batch version runs
    the route-room test only once no env fails the cheap test, which couples envs). An env keeps re-drawing with its
    own attempt index until both tests pass."""
    N = start.shape[0]
    ah = torch.full((N, 2), cfg.arena_half_m)
    target_extent = .95 + t_sup + (cfg.moving_target_cfg.tracking_margin_m if moving else 0.)
    done = torch.zeros(N, dtype=torch.bool)
    for attempt in range(129):
        bad = (dynobs.centre - start[:, None, :2]).norm(dim=-1) < 2
        delta = (dynobs.centre - scene.target_p[:, None, :2]).abs()
        bad |= (delta <= target_extent).all(-1)
        cheap_env = bad.any(-1)
        room_fail = torch.zeros(N, dtype=torch.bool)
        check = ~cheap_env & ~done
        if moving and bool(check.any()):
            ids = check.nonzero().flatten()
            xy = torch.cat([scene.bar_xy[ids], dynobs.centre[ids]], 1)
            half = torch.cat([scene.bar_r[ids][..., None].expand(-1, -1, 2), torch.full_like(dynobs.centre[ids], .95)], 1)
            room = MT.route_start_room_mask(scene.target_p[ids][:, None, :2], xy, half, -ah[ids], ah[ids], t_sup,
                                            cfg=cfg.moving_target_cfg)[:, 0]
            room_fail[ids] = ~room
        redraw = ((bad | room_fail[:, None]) & ~done[:, None])          # as the batch rule: room failure redraws all
        done |= ~cheap_env & ~room_fail
        if bool(done.all()):
            break
        if attempt == 128:
            raise RuntimeError("moving obstacle placement exhausted candidates; deletion forbidden")
        proposal = -ah[:, None, :] + 2 + proposal_u(attempt) * (2 * ah - 4)[:, None, :]
        dynobs.centre = torch.where(redraw[..., None], proposal, dynobs.centre)
    return BB.join_dynobs(cfg, scene, dynobs.centre)


def scene_digest(prep: dict) -> list:
    """Per-env SHA-256 (16 hex) of the prepared scene: bars, target start and tape, yaw0, moving obstacles."""
    import hashlib
    sc = prep["scene"]
    out = []
    for e in range(prep["num_envs"]):
        h = hashlib.sha256()
        for t in (sc.bar_xy[e], sc.bar_r[e], sc.bar_h[e], sc.target_p[e], sc.target_half[e], prep["yaw0"][e],
                  prep["phase"][e]):
            h.update(t.detach().cpu().contiguous().numpy().tobytes())
        if prep["tape"] is not None:
            for t in prep["tape"]:
                h.update(t[..., e].detach().cpu().contiguous().numpy().tobytes() if t.dim() == 1
                         else t[:, e].detach().cpu().contiguous().numpy().tobytes())
        if prep["dynobs"] is not None:
            for k in ("centre", "phase"):
                h.update(prep["dynobs"][k][e].contiguous().numpy().tobytes())
        out.append(h.hexdigest()[:16])
    return out


def prepare_counter_scene(cfg: BB.BenchConfig, env_offset: int = 0, steps: int | None = None, tape_workers: int = 0,
                          scene_hook=None, tape_chunk_size: int | None = None, tape_progress_dir=None,
                          geometry_cache_entries=0, native_certificate_dir=None) -> dict:
    """Everything simulation-side that precedes the step loop, for rng='counter', computed on the CPU whatever the run
    device (scenes are then identical on every device by construction, and the next batch can be prepared in the
    background while the GPU runs). Returns CPU tensors."""
    N = cfg.num_envs
    steps = int(round(cfg.episode_s / cfg.dt)) if steps is None else int(steps)
    C = RNG.CounterRNG(cfg.seed, torch.arange(env_offset, env_offset + N))
    start = torch.zeros(N, 3)
    start[:, 2] = cfg.alt_m
    cam = G.PinholeCamera().scaled(cfg.cam_downsample)
    scene = _random_bar_scene_u(N, cfg, start, C.uniform("scene_xy", 0, (cfg.num_bars, 2)),
                                C.uniform("scene_r", 0, (cfg.num_bars,)), "cpu")
    phase = C.uniform("real_phase", 0, (2,)) * 2 * math.pi
    scene.target_quad = cfg.target_quad
    if cfg.target_quad:
        width = .165 + C.uniform("real_width", 0) * (.222 - .165)
        scene.target_half = torch.stack([width / 2, width / 2, width * .08], -1)
    yaw0 = (C.uniform("yaw0", 0) * 2 - 1) * math.pi
    tgt, occl, outfov = _place_target_u(cfg, scene, start, yaw0, cam, C.uniform("place_ang", 0, (32,)),
                                        C.uniform("place_dist", 0, (32,)), "cpu", GP.raycast_ew)
    scene.target_p = tgt
    if scene_hook is not None:
        scene_hook(scene)
    moving = cfg.target_motion == "route"
    t_sup = support_bound(cfg)
    dyn = None
    n_dyn = BB.dynobs_count(cfg)
    route = scene
    if n_dyn:
        ah = torch.full((N, 2), cfg.arena_half_m)
        d = REAL.MovingObstacles.__new__(REAL.MovingObstacles)
        d.count = n_dyn
        d.centre = -ah[:, None, :] + 2 + C.uniform("dynobs_u", 0, (n_dyn, 2)) * (2 * ah - 4)[:, None, :]
        d.phase = C.uniform("dynobs_phase", 0, (n_dyn,)) * 2 * math.pi
        d.half = torch.full_like(d.centre, .3)
        route_xy, route_r = _place_dynobs_per_env(cfg, scene, start, d, t_sup, moving,
                                                  lambda attempt: C.uniform("dynobs_retry", attempt, (n_dyn, 2)))
        if cfg.moving_obstacles:
            dyn = {"centre": d.centre, "phase": d.phase, "half": d.half}
        else:
            route = copy.copy(scene)
            route.bar_xy, route.bar_r = route_xy, route_r
    tape = records = None
    if moving:
        P, V, fail, records = target_tape(cfg, route, t_sup, C.uniform("target_speed", 0), steps, cfg.seed,
                                          list(range(env_offset, env_offset + N)), workers=tape_workers,
                                          chunk_size=tape_chunk_size, progress_dir=tape_progress_dir,
                                          geometry_cache_entries=geometry_cache_entries,
                                          native_certificate_dir=native_certificate_dir)
        tape = (P, V, fail)
    return {"num_envs": N, "env_offset": int(env_offset), "steps": steps, "seed": int(cfg.seed), "scene": scene,
            "phase": phase, "yaw0": yaw0, "start_occluded": occl, "start_outfov": outfov, "t_sup": t_sup,
            "dynobs": dyn, "tape": tape, "target_records": records}


def run_batch_batched(cfg: BB.BenchConfig, device="cpu", **kw):
    """Play cfg.num_envs episodes in lock-step. Returns bench.run_batch's result dict (+ 'decisions' with record=True:
    per-step mode, F reason, executed command, alive, det_valid as CPU tensors [T, N, ...]). Keywords: rng ('counter' |
    'legacy'), env_offset, filter_level, max_steps, sync_every, record, requester_hook, teacher_belief, scene_hook,
    bad_control. On CUDA the shared modules build their constants on the device (gpu_port.device_constants)."""
    with GP.device_constants(device):
        return _run_batch_batched(cfg, device, **kw)


def _run_batch_batched(cfg: BB.BenchConfig, device="cpu", rng: str = "counter", env_offset: int = 0,
                       filter_level: str | None = None, max_steps: int | None = None, sync_every: int = 50,
                       record: bool = False, requester_hook=None, teacher_belief=None, scene_hook=None,
                       bad_control: str | None = None, tape_workers: int = 0, route_fail: str = "raise",
                       prepared: dict | None = None, hold_diagnostic=None, transition_hook=None,
                       search_heading_chunk_size: int = 0, critic_occupancy_chunk_size: int = 0,
                       los_element_budget: int | None = None, search_speed_floor_mps=None):
    BB.check_speed_floor(search_speed_floor_mps)
    if type(search_heading_chunk_size) is not int or search_heading_chunk_size < 0:
        raise ValueError('search_heading_chunk_size must be a nonnegative integer')
    if type(critic_occupancy_chunk_size) is not int or critic_occupancy_chunk_size < 0:
        raise ValueError('critic_occupancy_chunk_size must be a nonnegative integer')
    if los_element_budget is not None and (type(los_element_budget) is not int or los_element_budget <= 0):
        raise ValueError('los_element_budget must be a positive integer')
    if rng not in ("legacy", "counter"):
        raise ValueError("rng must be 'legacy' or 'counter'")
    dev = torch.device(device)
    if rng == "legacy" and dev.type != "cpu":
        raise ValueError("legacy RNG reproduces bench.run_batch on the CPU only")
    GP.disable_tf32()
    GP.assert_tf32_off()
    N = cfg.num_envs
    legacy = rng == "legacy"
    L = _Legacy(cfg.seed, dev) if legacy else None
    gids = torch.arange(env_offset, env_offset + N, device=dev)
    C = RNG.CounterRNG(cfg.seed, gids)
    raycast_fn = S.raycast if legacy else GP.raycast_ew
    fcfg = replace(cfg.filter_cfg, level=filter_level or cfg.filter_cfg.level)
    if bad_control == "hard_r":                 # known-bad control for the equivalence check (must FAIL)
        fcfg = replace(fcfg, hard_r_m=fcfg.hard_r_m + 0.05, soft_r_m=fcfg.soft_r_m + 0.05)
    cam = G.PinholeCamera().scaled(cfg.cam_downsample)
    cam_full = G.PinholeCamera()
    start = torch.zeros(N, 3, device=dev)
    start[:, 2] = cfg.alt_m
    steps_total = int(round(cfg.episode_s / cfg.dt)) if max_steps is None else int(max_steps)
    # ---- scene (simulation side) -----------------------------------------------------------------------------------
    if cfg.target_motion not in BB.TARGET_MOTIONS:
        raise ValueError("unknown target_motion %r" % cfg.target_motion)
    moving = cfg.target_motion == "route"
    dynobs = None
    t_vel = torch.zeros(N, 3, device=dev)
    mtgt = None
    tape = None
    target_records = None
    if legacy:
        scene = S.random_bar_scene(N, cfg.num_bars, cfg.arena_half_m, cfg.bar_r_range, clear_xy=start[:, None, :2],
                                   clear_radius=1.2, generator=L.g, device=dev)
        L.g_real = torch.Generator(device=dev).manual_seed(int(cfg.seed) + 10_000_003)
        phase = torch.rand(N, 2, generator=L.g_real, device=dev) * 2 * math.pi
        scene.target_quad = cfg.target_quad
        if cfg.target_quad:
            uw = torch.rand(N, generator=L.g_real, device=dev)
            width = .165 + uw * (.222 - .165)
            scene.target_half = torch.stack([width / 2, width / 2, width * .08], -1)
        yaw0 = (torch.rand(N, generator=L.g, device=dev) * 2 - 1) * math.pi
        tgt, start_occluded, start_outfov = BB._place_target(cfg, scene, start, yaw0, cam, L.g, dev)
        scene.target_p = tgt
        if scene_hook is not None:
            scene_hook(scene)
        t_sup = MT.xy_support_from_half(scene.target_half.amax(0).tolist())
        n_dyn = BB.dynobs_count(cfg)
        route_xy, route_r = scene.bar_xy, scene.bar_r
        if n_dyn:
            ah = torch.full((N, 2), cfg.arena_half_m, device=dev)
            dynobs = REAL.MovingObstacles(N, n_dyn, -ah, ah, L.g_real, dev)
            route_xy, route_r = _place_dynobs(cfg, scene, start, dynobs, t_sup, moving, lambda attempt: torch.rand(
                N, n_dyn, 2, generator=L.g_real, device=dev))
            if not cfg.moving_obstacles:
                dynobs = None
        if moving:
            g_tgt = torch.Generator(device=dev)
            g_tgt.manual_seed(int(cfg.seed) + BB.STREAM_TARGET)
            mtgt = MT.GTRouteTarget(N, cfg.moving_target_cfg, device=dev, seed=int(cfg.seed) + BB.STREAM_TARGET)
            cfg.moving_target_cfg.validate(cfg.dt)
            ah = torch.full((N, 2), cfg.arena_half_m, device=dev)
            mtgt.reset(torch.arange(N, device=dev), scene.target_p, route_xy,
                       route_r[..., None].expand(-1, -1, 2), -ah, ah, t_sup, generator=g_tgt)
    else:
        prep = prepared if prepared is not None else prepare_counter_scene(
            cfg, env_offset, steps_total, tape_workers=tape_workers, scene_hook=scene_hook)
        if prep["num_envs"] != N or prep["env_offset"] != int(env_offset) or prep["steps"] < steps_total \
                or prep["seed"] != int(cfg.seed):
            raise ValueError("prepared scene does not match this batch")
        digest0 = scene_digest(prep)                  # before the loop: the loop updates moving obstacles in place
        sc0 = prep["scene"]
        scene = S.BarScene(sc0.bar_xy.to(dev, copy=True), sc0.bar_r.to(dev, copy=True), sc0.bar_h.to(dev, copy=True),
                           sc0.target_p.to(dev, copy=True), sc0.target_half.to(dev, copy=True), sc0.floor, sc0.ceiling_z,
                           None, cfg.target_quad)     # copies: the caller's prepared scene is never mutated
        scene.target_quad = cfg.target_quad
        phase, yaw0 = prep["phase"].to(dev), prep["yaw0"].to(dev)
        start_occluded, start_outfov = prep["start_occluded"].to(dev), prep["start_outfov"].to(dev)
        t_sup = prep["t_sup"]
        if prep["dynobs"] is not None:
            dynobs = REAL.MovingObstacles.__new__(REAL.MovingObstacles)
            dynobs.count = cfg.moving_obstacles
            dynobs.centre, dynobs.phase, dynobs.half = (prep["dynobs"][k].to(dev) for k in ("centre", "phase", "half"))
        if moving:
            tape = tuple(x.to(dev) for x in prep["tape"])
            target_records = prep["target_records"]
            scene.target_p = tape[0][0].clone()
    t_min_clear = torch.full((N,), float("inf"), device=dev)
    t_coll_steps = torch.zeros(N, dtype=torch.long, device=dev)
    tdist_end = torch.full((N,), float("nan"), device=dev)
    rel_speed_end = torch.full((N,), float("nan"), device=dev)
    if legacy:
        los_fn = DE.bar_scene_los(scene, max_range_m=cfg.detector_cfg.det_range_m + 2.0)
        los_gt = DE.bar_scene_los(scene, max_range_m=4.0 * cfg.arena_half_m)
    else:
        los_fn = GP.bar_scene_los_ew(scene, max_range_m=cfg.detector_cfg.det_range_m + 2.0)
        los_gt = GP.bar_scene_los_ew(scene, max_range_m=4.0 * cfg.arena_half_m)
    p = start.clone()
    v = torch.zeros(N, 3, device=dev)
    yaw = yaw0.clone()
    yaw_rate = torch.zeros(N, device=dev)
    acc = torch.zeros(N, 3, device=dev)
    if legacy:
        tau_v = cfg.tau_v_range[0] + torch.rand(N, generator=L.g, device=dev) * (cfg.tau_v_range[1] - cfg.tau_v_range[0])
        k_delay = torch.randint(cfg.delay_steps_range[0], cfg.delay_steps_range[1] + 1, (N,), generator=L.g, device=dev)
    else:
        tau_v = cfg.tau_v_range[0] + C.uniform("tau_v", 0) * (cfg.tau_v_range[1] - cfg.tau_v_range[0])
        k_delay = C.randint("delay", 0, cfg.delay_steps_range[0], cfg.delay_steps_range[1])
    K = int(cfg.delay_steps_range[1]) + 1
    cmd_hist = torch.zeros(N, K, 4, device=dev)
    drift = torch.zeros(N, 3, device=dev)
    if cfg.behaviour not in BB.BEHAVIOURS:
        raise ValueError("unknown behaviour %r" % cfg.behaviour)
    planner_like = cfg.behaviour in BB.PLANNER_BEHAVIOURS
    teacher = None
    if requester_hook is not None and cfg.behaviour != "planner":
        raise ValueError("requester_hook needs behaviour planner")
    if cfg.behaviour == "teacher" and (fcfg.level in SF.GT_LEVELS or fcfg.level == "R6_ORACLE_L"):
        raise ValueError("canonical teacher qualification requires observed-map R6, not a hidden-geometry oracle")
    if not planner_like and cfg.planner_cfg.recover_enable:
        cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, recover_enable=False))
    if legacy:
        rscale = DE.sample_range_scale(N, cfg.detector_cfg, generator=L.g, device=dev)
    else:
        lo, hi = cfg.detector_cfg.range_scale_range
        rscale = torch.exp(math.log(lo) + C.uniform("range_scale", 0) * (math.log(hi) - math.log(lo)))
    watch_rule = BB.check_watch_config(cfg)                         # watch_v1 / simple_v1 (2026-12-07, opt-in)
    outc = OR.OutcomeTracker(N, replace(cfg.outcome_cfg, dt=cfg.dt), device=dev,
                            diagnostic_hook=None if hold_diagnostic is None else hold_diagnostic.outcome)
    contact_rec = OR.ContactRecorder(N, device=dev)
    rew = OR.RewardComputer(N, replace(cfg.reward_cfg, k_close=0.0) if cfg.outcome_cfg.contact_terminal
                            else cfg.reward_cfg, device=dev)
    ep_return = torch.zeros(N, device=dev)
    term_sums = {}
    tdist_prev = (start - scene.target_p).norm(dim=-1)
    cmd_prev = torch.zeros(N, 4, device=dev)
    pipe = GP.BatchedPipeline(N, BB.pipeline_config(cfg, fcfg), cam=cam, cam_full=cam_full, device=dev)
    pipe.motion.search_heading_chunk_size = search_heading_chunk_size
    if los_element_budget is not None:
        pipe.occl.execution_max_elems = los_element_budget
    pipe.reset(torch.arange(N, device=dev), start)
    if cfg.behaviour == "teacher":
        from motar_vnext.imitation.teacher import PrivilegedTeacher
        TeacherCls = PrivilegedTeacher if legacy else GP.batched_teacher_class()
        teacher = TeacherCls(N, pipe, belief_provider=None if teacher_belief is None else teacher_belief(N, pipe))
        pipe.mask_hint = "all"
    dirs_C = pipe.dirs_C
    H, W = cam.height, cam.width
    top_rows = int(round(cfg.top_invalid_frac * H))
    alive = torch.ones(N, dtype=torch.bool, device=dev)
    outcome = torch.full((N,), OR.NONE, dtype=torch.long, device=dev)
    t_end = torch.full((N,), float(cfg.episode_s), dtype=p.dtype, device=dev)
    t_first_det = torch.full((N,), float("nan"), device=dev)
    min_clear = torch.full((N,), float("inf"), device=dev)
    min_tdist = torch.full((N,), float("inf"), device=dev)
    zl = lambda dt=torch.long: torch.zeros(N, dtype=dt, device=dev)            # noqa: E731
    standoff_viol, no_feasible, false_free, latched_steps = zl(), zl(), zl(), zl()
    interv_sum = torch.zeros(N, device=dev)
    interv_n = torch.zeros(N, device=dev)
    n_reasons = len(SF.REASON_NAMES)
    reason_counts = torch.zeros(N, n_reasons, dtype=torch.long, device=dev)
    recover_steps, hold_steps, interv_steps, alive_steps = zl(), zl(), zl(), zl()
    pre_final_steps, pre_final_interv = zl(), zl()
    ever_final = zl(torch.bool)
    t_first_final = torch.full((N,), float("nan"), device=dev)
    inside_hard_steps, inside_soft_steps = zl(), zl()
    dl_steps = max(1, int(round(cfg.deadlock_run_s / cfg.dt)))
    dl_run, dl_run_max, dl_runs_ge, nh_run, nh_run_max, nh_runs_ge = zl(), zl(), zl(), zl(), zl(), zl()
    scan_steps, share_steps = zl(), zl()
    end_mode = torch.full((N,), -1, dtype=torch.long, device=dev)
    pre_search_steps, pre_search_interv, pre_track_steps, pre_track_interv = zl(), zl(), zl(), zl()
    t_first_move = torch.full((N,), float("nan"), device=dev)
    crash_class = torch.full((N,), BB.CRASH_CLASS_NONE, dtype=torch.long, device=dev)
    path_m = torch.zeros(N, device=dev)
    D_COUNTERS = ("recover_entries", "recover_exits", "recover_timeouts", "scan_entries", "scan_done", "scan_timeouts",
                  "scan_handoffs")
    d_snap = {k: getattr(pipe.modes, k).clone() for k in D_COUNTERS}
    route_fail_alive = zl(torch.bool)
    if route_fail not in ("raise", "exclude"):
        raise ValueError("route_fail must be 'raise' (bench.run_batch behaviour) or 'exclude'")
    if route_fail == "exclude" and legacy:
        raise ValueError("route_fail='exclude' needs the precomputed target (rng='counter')")
    route_failed = zl(torch.bool)
    rec = {k: [] for k in ("mode", "reason", "cmd", "alive", "det_valid")} if record else None
    critic = None
    teacher_mask = None
    pl_mask_b = torch.full_like(alive, planner_like)
    ones3 = torch.tensor([1.0, 1.0, 0.3], device=dev)
    jscale = torch.tensor([1.0, 1.0, 0.2], device=dev)
    lin5 = cfg.dt * torch.linspace(0.2, 1.0, 5, device=dev)
    ar = torch.arange(N, device=dev)
    last_t_vel = t_vel
    if dev.type == "cuda":
        torch.cuda.synchronize(dev)
    wall0 = time.time()
    step = -1
    for step in range(steps_total):
        t = step * cfg.dt
        if tape is not None and route_fail == "exclude":
            # opt-in (DEV / training data): an env whose target route fails at this step ends here with outcome
            # ROUTE_FAIL and is excluded; bench.run_batch instead aborts the whole batch (route_fail='raise')
            rf = alive & (tape[2] <= step)
            route_failed |= rf
            outcome = torch.where(rf, torch.full_like(outcome, ROUTE_FAIL), outcome)
            t_end = torch.where(rf, torch.full_like(t_end, t), t_end)
            alive = alive & ~rf
        if dynobs is not None:
            scene.bar_xy[:, -cfg.moving_obstacles:] = dynobs.xy(t)
            scene.bar_r[:, -cfg.moving_obstacles:] = .3
        if cfg.target_quad:
            ta = torch.zeros_like(t_vel) if step == 0 else (t_vel - last_t_vel) / cfg.dt
            scene.target_q = REAL.target_attitude(t_vel, ta, t, phase, cfg.target_wobble_deg)
        q_true, origin, R = BB.true_camera(cam, p, acc, yaw, cfg.level_camera)
        dirs = PL.rotate_dirs(R, dirs_C)
        rng_, kind, _ = raycast_fn(scene, origin, dirs, max_range=20.0)
        no_ret = ~torch.isfinite(rng_)
        rng_ = torch.where(no_ret & (dirs[..., 2] < cfg.sky_elev_sin), torch.full_like(rng_, cfg.background_m), rng_)
        if cfg.sky_false_p > 0:
            sky = no_ret & (dirs[..., 2] >= cfg.sky_elev_sin)
            if legacy:
                rng_ = REAL.sky_false_ranges(rng_, sky, L.g_real, cfg.sky_false_p)
            else:
                P_ = rng_.shape[1]
                u = C.uniform("sky_u", step, (P_,))
                rr = .5 + 4.5 * C.uniform("sky_r", step, (P_,))
                rng_ = torch.where(sky & (u < cfg.sky_false_p), rr, rng_)
        z_depth = rng_ * dirs_C[:, 2].reshape(1, -1)
        valid = torch.isfinite(rng_) & (z_depth >= cam.min_range_m)
        valid = valid.view(N, H, W)
        if top_rows > 0:
            valid[:, :top_rows, :] = False
        if cfg.blob_invalid_p > 0:
            bshape = ((H + 7) // 8, (W + 7) // 8)
            ub = torch.rand((N,) + bshape, generator=L.g_depth, device=dev) if legacy else C.uniform("blob", step, bshape)
            blk = ub < cfg.blob_invalid_p
            blk = blk.repeat_interleave(8, 1).repeat_interleave(8, 2)[:, :H, :W]
            valid = valid & ~blk
        depth_z = torch.where(valid, torch.nan_to_num(z_depth, posinf=0.0).view(N, H, W), torch.zeros(N, H, W, device=dev))
        if legacy:
            det = DE.emulate(cfg.detector_cfg, cam_full, scene.target_p, scene.target_half, origin, R, los_fn, rscale,
                             generator=L.g_det, active=alive, target_q=scene.target_q if cfg.target_quad else None)
        else:
            noise = {"n_det": C.uniform("det_n_det", step), "n_box": C.normal("det_n_box", step, (3,)),
                     "n_conf": C.normal("det_n_conf", step), "n_fp": C.uniform("det_n_fp", step),
                     "n_fpbox": C.uniform("det_n_fpbox", step, (4,))}
            det = GP.emulate_noise(cfg.detector_cfg, cam_full, scene.target_p, scene.target_half, origin, R, los_fn,
                                   rscale, noise, active=alive, target_q=scene.target_q if cfg.target_quad else None)
        if cfg.drift_mps > 0:
            nd = torch.randn(N, 3, generator=L.g_ego, device=dev) if legacy else C.normal("ego_drift", step, (3,))
            drift = drift + nd * cfg.drift_mps * math.sqrt(cfg.dt) * ones3
        if cfg.jump_rate_hz > 0:
            if legacy:
                jump = torch.rand(N, generator=L.g_ego, device=dev) < cfg.jump_rate_hz * cfg.dt
                jd = torch.randn(N, 3, generator=L.g_ego, device=dev) * jscale
            else:
                jump = C.uniform("ego_jump", step) < cfg.jump_rate_hz * cfg.dt
                jd = C.normal("ego_jd", step, (3,)) * jscale
            jd = jd / jd.norm(dim=-1, keepdim=True).clamp(min=1e-6) * cfg.jump_m
            drift = drift + jump[:, None].float() * jd
        p_est = p + drift
        frame = PL.SensorFrame(t=t, p_est=p_est, q_est=q_true, v_est=v, yaw_rate_est=yaw_rate, depth_z=depth_z,
                               depth_valid=valid, det=det)
        out = pipe.step(frame, build_obs=True)
        mode = out.mode
        det_valid = out.det_valid & alive
        t_first_det = torch.where(det_valid & torch.isnan(t_first_det), torch.full_like(t_first_det, t), t_first_det)
        t_acc = torch.zeros_like(t_vel) if step == 0 else (t_vel - last_t_vel) / cfg.dt
        sim = {"t": t, "dt": cfg.dt, "alive": alive, "p_est": p_est, "p_true": p,
               "v_true": v, "yaw_true": yaw, "scene": scene, "target_p": scene.target_p,
               "target_v": t_vel, "target_acc": t_acc, "k_delay": k_delay}
        request = None
        if requester_hook is not None:
            request = requester_hook(step, out, pipe, sim)
            if isinstance(request, BB.BenchRequest):
                v_des, yaw_rate_des = request.v_des, request.yaw_rate
            else:
                v_des, yaw_rate_des = request
                request = None
        elif teacher is not None:
            from motar_vnext.imitation.privilege import GTView
            tout = teacher.act(out, pipe, GTView(sim, N, device=dev,
                                                gt_target_modes=teacher.cfg.gt_target_modes), alive=alive)
            request = BB.BenchRequest(tout.v_des, tout.yaw_rate, torch.ones_like(alive), tout.latched, tout.known)
            v_des, yaw_rate_des = request.v_des, request.yaw_rate
        elif planner_like:
            v_des, yaw_rate_des = pipe.motion_a(out, search_yaw_hold=cfg.behaviour == "blind_search")
        elif cfg.behaviour == "hover":
            v_des, yaw_rate_des = torch.zeros(N, 3, device=dev), torch.zeros(N, device=dev)
        elif cfg.behaviour == "reckless":
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(yaw0)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(yaw0)
            yaw_rate_des = torch.zeros(N, device=dev)
        else:
            mdir = yaw0 + 0.5 * math.pi
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(mdir)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(mdir)
            tgt_yaw = yaw0 if cfg.behaviour == "strafe_blind" else mdir
            dy = torch.atan2(torch.sin(tgt_yaw - yaw), torch.cos(tgt_yaw - yaw))
            yaw_rate_des = (2.0 * dy).clamp(-cfg.planner_cfg.yaw_rate_max, cfg.planner_cfg.yaw_rate_max)
        v_des = BB.search_speed_floor(v_des, mode, out.yaw, search_speed_floor_mps)
        if fcfg.level in SF.GT_LEVELS:
            oracle = {"scene": scene, "latency_s": k_delay.float() * cfg.dt, "p_true": p}
        elif fcfg.level == "R6_ORACLE_L":
            oracle = {"latency_s": k_delay.float() * cfg.dt}
        else:
            oracle = None
        teacher_mask = None if request is None else request.teacher_mask
        if teacher_mask is not None:
            teacher_mask = teacher_mask.to(device=dev, dtype=torch.bool)
            oracle = {"teacher_mask": teacher_mask, "p_true": p, "teacher_known": request.teacher_known,
                      "teacher_latched": request.teacher_latched,
                      "teacher_target": {"p": scene.target_p, "v": t_vel}}
            if teacher is None:
                pipe.mask_hint = getattr(request, "mask_hint", None)
        u_pol = torch.cat([v_des, yaw_rate_des[:, None]], -1)
        allow_latch = planner_like if teacher_mask is None else ~teacher_mask
        v_cmd, yaw_cmd, finfo = pipe.command(out, v_des, yaw_rate_des, allow_latch=allow_latch, oracle=oracle)
        executed_latch = finfo["d_latch"]
        if requester_hook is not None and hasattr(requester_hook, "after_command"):
            requester_hook.after_command(step, out, pipe, sim, finfo, request)
        latched_steps += (executed_latch & alive).long()
        interv_sum += finfo["intervention_mps"] * alive
        interv_n += alive.float()
        no_feasible += ((finfo["reason"] == SF.REASON_NO_FEASIBLE) & alive).long()
        reason_counts += torch.nn.functional.one_hot(finfo["reason"], n_reasons) * alive[:, None].long()
        d_ovr = finfo["d_override"] & pl_mask_b
        recover_steps += ((mode == PA.RECOVER) & alive & pl_mask_b).long()
        hold_steps += ((mode == PA.HOLD) & alive & pl_mask_b).long()
        interv_now = (finfo["reason"] != SF.REASON_NONE) | d_ovr
        scan_now = finfo["scan"] & alive
        scan_steps += scan_now.long()
        interv_steps += (interv_now & alive & ~scan_now).long()
        alive_steps += alive.long()
        share_steps += (alive & ~scan_now).long()
        ever_final = ever_final | ((mode == PA.FINAL) & pl_mask_b & alive)
        t_first_final = torch.where(ever_final & torch.isnan(t_first_final), torch.full_like(t_first_final, t),
                                    t_first_final)
        pre = alive & ~ever_final & ~scan_now
        pre_final_steps += pre.long()
        pre_final_interv += (pre & interv_now).long()
        trk_phase = PA.mode_in(mode, (PA.CONFIRM, PA.OBSERVE)) & pl_mask_b
        pre_track_steps += (pre & trk_phase).long()
        pre_track_interv += (pre & trk_phase & interv_now).long()
        pre_search_steps += (pre & ~trk_phase).long()
        pre_search_interv += (pre & ~trk_phase & interv_now).long()
        zero_xy = v_cmd[:, :2].norm(dim=-1) < 1e-6
        hold_now = (mode == PA.HOLD) & pl_mask_b
        req_move = v_des[:, :2].norm(dim=-1) > 1e-6
        dl_now, nh_now = BB.deadlock_step(alive, zero_xy, scan_now, finfo["reason"], hold_now, req_move)
        dl_run = torch.where(dl_now, dl_run + 1, torch.zeros_like(dl_run))
        dl_run_max = torch.maximum(dl_run_max, dl_run)
        dl_runs_ge += (dl_run == dl_steps).long()
        nh_run = torch.where(nh_now, nh_run + 1, torch.zeros_like(nh_run))
        nh_run_max = torch.maximum(nh_run_max, nh_run)
        nh_runs_ge += (nh_run == dl_steps).long()
        t_first_move = torch.where(alive & torch.isnan(t_first_move) & ~zero_xy, torch.full_like(t_first_move, t),
                                   t_first_move)
        if "r6" in finfo:
            inside_hard_steps += (finfo["r6"]["inside_hard"] & alive).long()
            inside_soft_steps += (finfo["r6"]["inside_soft"] & alive).long()
        if cfg.compute_critic:
            inside = OB.discs_inside_fn(scene.bar_xy, scene.bar_r, scene.bar_h, p[:, 2],
                                        point_chunk_size=critic_occupancy_chunk_size)
            clr0 = S.nearest_surface_distance(scene, p[:, None, :])[:, 0]
            critic = pipe.critic_state(out, target_p=scene.target_p, target_v=t_vel, p_true=p, yaw_true=yaw,
                                       min_clear_m=clr0 - cfg.vehicle_r_m, occ_inside_fn=inside)
        cmd_hist = torch.roll(cmd_hist, 1, dims=1)
        cmd_hist[:, 0, :3] = finfo["v_cmd_H"] if cfg.command_frame == "H" else v_cmd
        cmd_hist[:, 0, 3] = yaw_cmd
        applied = cmd_hist[ar, k_delay]
        applied = torch.where(alive[:, None], applied, torch.zeros_like(applied))
        if hold_diagnostic is not None:
            # t: record before dynamics/target tape advance; GT is evaluation-only and never fed back.
            hold_diagnostic.command(alive=alive, mode=mode, confirmed=pipe.modes.confirmed,
                                    track_active=pipe.track.active, track=pipe.track.x, p_true=p, p_est=p_est,
                                    v_true=v, target_p=scene.target_p, target_v=t_vel, yaw=yaw,
                                    r_box=out.r_box_now, requested=torch.cat([v_des, yaw_rate_des[:, None]], -1),
                                    filtered=torch.cat([v_cmd, yaw_cmd[:, None]], -1), applied=applied,
                                    f_in=finfo['u_f_in'], f_out=finfo['u_f_out'], reason=finfo['reason'],
                                    intervention=finfo['intervention_mps'], delay=k_delay,
                                    requested_latch=(torch.zeros_like(alive) if request is None
                                                     or request.teacher_latched is None else request.teacher_latched),
                                    teacher_known=(torch.zeros_like(alive) if request is None
                                                   or request.teacher_known is None else request.teacher_known))
        if record:
            rec["mode"].append(mode.to(torch.int8)); rec["reason"].append(finfo["reason"].to(torch.int8))
            rec["cmd"].append(torch.cat([v_cmd[:, :2], yaw_cmd[:, None]], -1)); rec["alive"].append(alive.clone())
            rec["det_valid"].append(det_valid.clone())
        last_t_vel = t_vel.clone()
        p_prev = p.clone()
        rel_prev = p - scene.target_p
        p, v, yaw, yaw_rate, acc = BB.dynamics_step(p, v, yaw, yaw_rate, applied, tau_v, alive, cfg)
        dyn_clear = None
        if dynobs is not None:
            c0, c1 = dynobs.xy(t), dynobs.xy(t + cfg.dt)
            dyn_clear = REAL.swept_cylinder_clearance(p_prev, p, c0, c1, .3, cfg.dt).amin(-1)
            scene.bar_xy[:, -cfg.moving_obstacles:] = c1
        if moving:
            if legacy:
                tp, t_vel = mtgt.step(cfg.dt, alive)
                scene.target_p = tp.clone()
                t_vel = t_vel.clone()
            else:
                scene.target_p = tape[0][step + 1].clone()
                t_vel = tape[1][step + 1].clone()
                route_fail_alive |= alive & (tape[2] <= step)
            t_clr = S.nearest_surface_distance(scene, scene.target_p[:, None, :])[:, 0] - t_sup
            t_min_clear = torch.where(alive, torch.minimum(t_min_clear, t_clr), t_min_clear)
            t_coll_steps += (alive & (t_clr < 0.0)).long()
        clr = S.nearest_surface_distance(scene, p[:, None, :])[:, 0]
        if dyn_clear is not None:
            clr = torch.minimum(clr, dyn_clear)
        tdist = (p - scene.target_p).norm(dim=-1)
        min_clear = torch.where(alive, torch.minimum(min_clear, clr), min_clear)
        min_tdist = torch.where(alive, torch.minimum(min_tdist, tdist), min_tdist)
        path_m += alive * v[:, :2].norm(dim=-1) * cfg.dt
        surf_cls = BB.surface_class(scene, p, cfg.moving_obstacles if dynobs is not None else 0, dyn_clear)
        standoff_viol += (alive & (mode == PA.OBSERVE) & (tdist < cfg.d_min_m) & pl_mask_b).long()
        cls_here = PL.query_classes(pipe.lmap, out.cls, p[:, None, :])[:, 0]
        false_free += (alive & (cls_here == LM.FREE) & (clr < 0.0)).long()
        crash = alive & (clr < cfg.vehicle_r_m)
        rel_now = p - scene.target_p
        seg = rel_now - rel_prev
        tc = (-(rel_prev * seg).sum(-1) / (seg * seg).sum(-1).clamp(min=1e-9)).clamp(0.0, 1.0)
        seg_d = (rel_prev + tc[:, None] * seg).norm(dim=-1)
        swept = (seg_d <= cfg.outcome_cfg.contact_r_m) & torch.full_like(alive, moving)
        contact = alive & ((tdist <= cfg.outcome_cfg.contact_r_m) | swept)
        r_col = None if cfg.outcome_cfg.contact_terminal else cfg.outcome_cfg.target_collision_r_m
        tcol = None if r_col is None else alive & ((tdist <= r_col) | ((seg_d <= r_col) & torch.full_like(alive, moving)))
        rel_speed = (v - t_vel).norm(dim=-1)
        contact_rec.step(contact, -rel_prev, v, t_vel, alive=alive, t=t + cfg.dt, collision=tcol)
        oob = alive & ((p[:, :2].abs() > cfg.arena_half_m).any(-1) | (p[:, 2] < 0.2) | (p[:, 2] > 2.9))
        last = step == steps_total - 1
        timeout = alive & torch.full_like(alive, bool(last))
        fin_now = (mode == PA.FINAL) & pl_mask_b
        _, origin_j, R_j = BB.true_camera(cam, p, acc, yaw, cfg.level_camera)
        tvis = BB.gt_target_visible(cam_full, origin_j, R_j, scene.target_p, los_gt)
        wgeom = None
        if watch_rule:       # watch_v1: the oriented box at the judged instant (the next frame's attitude, same formula)
            tq_j = REAL.target_attitude(t_vel, (t_vel - last_t_vel) / cfg.dt, (step + 1) * cfg.dt, phase,
                                        cfg.target_wobble_deg) if cfg.target_quad else None
            wgeom = BB.watch_geometry_cfg(cfg, cam_full, origin_j, R_j, scene, tq_j, los_gt)
        oc = outc.step(crash, contact, oob, fin_now & alive, tdist, rel_speed, det_valid, timeout,
                       target_visible=tvis, stop_latched=executed_latch, box_clipped=out.clipped_now,
                       target_collision=tcol, watch_geometry=wgeom, alive=alive)
        if hold_diagnostic is not None:
            # t+dt: exact judgement geometry; mode/detection/latch remain from frame t as in the native rule.
            hold_diagnostic.judgement(alive=alive, p_true=p, v_true=v, target_p=scene.target_p, target_v=t_vel,
                                     outcome=oc, target_collision=torch.zeros_like(alive) if tcol is None else tcol)
        if cfg.end_at_final:
            oc = BB.final_reached_outcome(oc, fin_now, alive)
        oc = torch.where(alive, oc, torch.full_like(oc, OR.NONE))
        cmd_now = torch.cat([v_cmd, yaw_cmd[:, None]], -1)
        ahead = p_est[:, None, :] + v[:, None, :] * lin5[None, :, None]
        cls_ahead = PL.query_classes(pipe.lmap, out.cls, ahead)
        unk_frac = ((cls_ahead == LM.UNKNOWN) | (cls_ahead == LM.STALE_FREE)
                    | (cls_ahead == LM.STALE_OCCUPIED)).float().mean(-1)
        mv_ang = torch.atan2(v[:, 1], v[:, 0]) - yaw
        mv_ang = torch.atan2(torch.sin(mv_ang), torch.cos(mv_ang))
        confirmed = PA.mode_in(mode, (PA.OBSERVE, PA.FINAL)) & pl_mask_b
        r, terms = rew.step(outcome=oc, mass_ruled_out=out.mass_ruled_out, confirmed_track=confirmed & pipe.track.active,
                            track_gt_err_m=(pipe.track.x[:, :3] - scene.target_p).norm(dim=-1),
                            observe_mode=(mode == PA.OBSERVE) & pl_mask_b, detected=det_valid, target_dist=tdist,
                            final_mode=fin_now, target_dist_prev=tdist_prev, obstacle_clear_m=clr - cfg.vehicle_r_m,
                            speed_xy=v[:, :2].norm(dim=-1), move_angle_from_cam_rad=mv_ang, unknown_frac=unk_frac,
                            u_policy=finfo["u_f_in"] if cfg.reward_filter_f_only else u_pol,
                            u_filtered=finfo["u_f_out"] if cfg.reward_filter_f_only else cmd_now,
                            du=cmd_now - cmd_prev,
                            rel_speed=rel_speed, target_visible=tvis,
                            hold_fraction=outc.hold.float() / outc.hold_steps_needed,
                            shaping_safe=alive & ~crash & ~contact & ~oob,
                            watching=outc.watching_now if watch_rule else None,
                            sighted=outc.sighted_now if watch_rule else None,
                            scan_override=finfo["d_scan"])
        # Optional DEV learning recorder. Every tensor is detached and cloned: the callback cannot change
        # native dynamics, reward, D/F or outcome state. Critic is the PRE-transition privileged training input;
        # reward/outcome/hold are POST-transition. The actor observation is owned by the requester, never here.
        if transition_hook is not None:
            snapshot = {
                "alive_pre": alive, "critic": critic, "reward": r, "outcome": oc, "mode": mode,
                "executed_latch": executed_latch, "hold": outc.hold,
                "command_requested": u_pol, "command_filtered": cmd_now, "command_applied": applied,
                "f_input": finfo["u_f_in"], "f_output": finfo["u_f_out"],
                "d_latch": finfo["d_latch"], "d_scan": finfo["d_scan"],
                "d_enforced": finfo["d_enforced"], "reason": finfo["reason"],
                "detected": det_valid, "contact": contact,
                "judge_distance": tdist, "judge_relative_speed": rel_speed,
                "judge_visible": tvis, "judge_clipped": out.clipped_now,
                "judge_final": fin_now, "judge_safe": ~crash & ~contact & ~oob,
            }
            if watch_rule:                                       # watch_v1 judgement (GT; never an actor input)
                snapshot.update(judge_watching=outc.watching_now, judge_sighted=outc.sighted_now)
            snapshot.update({"reward_term_" + k: v for k, v in terms.items()})
            transition_hook(step, {k: None if v is None else v.detach().clone() for k, v in snapshot.items()})
        ep_return += r * alive
        for k_, v_ in terms.items():
            term_sums[k_] = term_sums.get(k_, torch.zeros(N, device=dev)) + v_ * alive
        tdist_prev = tdist
        cmd_prev = cmd_now
        newly = alive & (oc != OR.NONE)
        for k_ in D_COUNTERS:
            d_snap[k_] = torch.where(alive, getattr(pipe.modes, k_), d_snap[k_])
        end_mode = torch.where(newly, mode, end_mode)
        tdist_end = torch.where(newly, tdist, tdist_end)
        rel_speed_end = torch.where(newly, rel_speed, rel_speed_end)
        crash_class = torch.where(newly & (oc == OR.CRASH), surf_cls, crash_class)
        outcome = torch.where(newly, oc, outcome)
        t_end = torch.where(newly, torch.full_like(t_end, t + cfg.dt), t_end)
        alive = alive & ~newly
        if legacy or (step + 1) % sync_every == 0 or step == steps_total - 1:
            if teacher is not None and hasattr(teacher, "overflow") and bool(teacher.overflow.any()):
                raise RuntimeError("teacher GT occupancy: more than kmax bars touch the map window (no truncation)")
            if bool(route_fail_alive.any()):
                ids = route_fail_alive.nonzero().flatten().tolist()
                raise RuntimeError("moving target route failure while alive (global env ids %s); stationary fallback "
                                   "forbidden" % [int(gids[i]) for i in ids])
            if not bool(alive.any()):
                break
    if dev.type == "cuda":
        torch.cuda.synchronize(dev)
    wall = time.time() - wall0
    res = {
        "outcome": outcome.cpu(), "t_end": t_end.cpu(), "t_first_det": t_first_det.cpu(),
        "min_clear": min_clear.cpu(), "min_tdist": min_tdist.cpu(), "standoff_viol_steps": standoff_viol.cpu(),
        "intervention_mean": (interv_sum / interv_n.clamp(min=1)).cpu(), "no_feasible_steps": no_feasible.cpu(),
        "false_free_steps": false_free.cpu(), "start_occluded": start_occluded.cpu(), "start_outfov": start_outfov.cpu(),
        "delay_steps": k_delay.cpu(), "tau_v": tau_v.cpu(), "steps": step + 1, "wall_s": wall,
        "filter_level": "R6" if teacher is not None else fcfg.level,
        "student_filter_level": fcfg.level,
        "teacher_filter_level": "R6" if teacher_mask is not None else None, "num_envs": N, "seed": cfg.seed,
        "behaviour": cfg.behaviour,
        "return": ep_return.cpu(), "terms": {k: v_.cpu() for k, v_ in term_sums.items()}, "range_scale": rscale.cpu(),
        "latched_steps": latched_steps.cpu(), "critic_last": None if critic is None else critic.cpu(),
        "reason_counts": reason_counts.cpu(), "recover_steps": recover_steps.cpu(), "hold_steps": hold_steps.cpu(),
        "interv_steps": interv_steps.cpu(), "alive_steps": alive_steps.cpu(), "pre_final_steps": pre_final_steps.cpu(),
        "pre_final_interv_steps": pre_final_interv.cpu(), "t_first_final": t_first_final.cpu(),
        "recover_entries": d_snap["recover_entries"].cpu(), "recover_exits": d_snap["recover_exits"].cpu(),
        "recover_timeouts": d_snap["recover_timeouts"].cpu(), "inside_hard_steps": inside_hard_steps.cpu(),
        "inside_soft_steps": inside_soft_steps.cpu(), "dt": cfg.dt,
        "deadlock_run_max_steps": dl_run_max.cpu(), "deadlock_runs_ge": dl_runs_ge.cpu(), "deadlock_run_steps": dl_steps,
        "nfhold_run_max_steps": nh_run_max.cpu(), "nfhold_runs_ge": nh_runs_ge.cpu(),
        "scan_steps": scan_steps.cpu(), "end_mode": end_mode.cpu(),
        "share_steps": share_steps.cpu(),
        "scan_entries": d_snap["scan_entries"].cpu(), "scan_done": d_snap["scan_done"].cpu(),
        "scan_handoffs": d_snap["scan_handoffs"].cpu(),
        "scan_timeouts": d_snap["scan_timeouts"].cpu(), "t_first_move": t_first_move.cpu(),
        "pre_search_steps": pre_search_steps.cpu(), "pre_search_interv_steps": pre_search_interv.cpu(),
        "pre_track_steps": pre_track_steps.cpu(), "pre_track_interv_steps": pre_track_interv.cpu(),
        "command_frame": cfg.command_frame, "end_at_final": cfg.end_at_final, "planner_like": planner_like,
        "realism": {"target_quad": cfg.target_quad, "sky_false_p": cfg.sky_false_p,
                    "moving_obstacles": cfg.moving_obstacles},
        "target_motion": cfg.target_motion, "target_min_clear": t_min_clear.cpu(),
        "target_bar_collision_steps": t_coll_steps.cpu(), "tdist_end": tdist_end.cpu(),
        "rel_speed_end": rel_speed_end.cpu(),
        "target_records": (None if mtgt is None else mtgt.records()) if legacy else target_records,
        "contact_terminal": bool(cfg.outcome_cfg.contact_terminal),
        "safe_miss_closing_gate": bool(cfg.outcome_cfg.safe_miss_closing_gate),   # D-2026-12-04-7 (same OutcomeTracker)
        **contact_rec.records(),
        "rng": rng, "env_offset": int(env_offset), "device": str(dev), "route_fail": route_fail,
        "route_failed": route_failed.cpu(),
        "scene_digest": None if legacy else digest0, "support_m": float(t_sup),
        **({"success_rule": cfg.outcome_cfg.success_rule, **outc.watch_records()} if watch_rule else {}),
        "crash_class": crash_class.cpu(), "path_m": path_m.cpu(),
    }
    if record:
        res["decisions"] = {k: torch.stack(v_).cpu() for k, v_ in rec.items()}
    return res
