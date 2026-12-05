"""Privileged C1' teacher: planner A's E_A (LocalMotionA) with stage-dependent ground truth (D-2026-12-02-2, spec 23.2).

Stages (the mode is the pipeline's non-learned D, shared by teacher and student):
- SEARCH / RE_SEARCH: the viewpoint choice uses the STUDENT'S OWN presence belief (pipe.belief, built from the
  student's observations) and the deployable occluder map; GT obstacle occupancy corrects already observed cells
  before inflation. UNKNOWN / STALE_FREE space still blocks; map_unknown_blocks=False is rejected. Every primitive
  is tested in bounded chunks, with no nearest-K truncation. The GT target is NEVER used: the
  accessor returns the deployable track bit-exactly for these modes.
- CONFIRM: deployable track (no GT target).
- OBSERVE / FINAL with a confirmed deployable track: permitted GT target relative state (position in the estimated
  frame, velocity and acceleration) replaces the track. With no permitted GT modes (T0), the same private latch and
  approach law use the measured track. Tracking confirmation and actual GT use are separate signals.
- SCAN, STOP-HOLD latch, RECOVER / HOLD: the executed command is D's; the label is still the teacher's request but
  the sample carries an override bit (BC weight 0 by default).

The teacher keeps its own LocalMotionA instance (its own viewpoint commitment, futility memory and schedule), so the
pipeline's deployable sub-goal, which the student sees in actor_vec (subgoal_rel_H / subgoal_heading), is unchanged.
Labels = the teacher's pre-filter request converted to the policy action space (actions.request_to_actions).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch

from motar_vnext import local_map as LM
from motar_vnext import pipeline as PL
from motar_vnext import planner_a as PA
from motar_vnext.imitation import actions as AC
from motar_vnext.imitation import privilege as PV


@dataclass(frozen=True)
class TeacherConfig:
    gt_map: bool = True                       # SEARCH reach grid from GT occupancy (else the measured grid)
    map_unknown_blocks: bool = True           # measured unknown still blocks the GT reach grid (consistent with F)
    gt_target_modes: tuple = PV.GT_TARGET_MODES_DEFAULT
    k_near: int = 24                          # primitive chunk size; every primitive is tested
    vmax: float = AC.VMAX_MPS
    yaw_rate_max: float = AC.YAW_RATE_MAX
    label_clip: float | None = AC.LABEL_CLIP
    trailing_approach: bool = True            # confirmed moving-target approach; False replays radial-only teacher
    trail_follow: bool = False                # opt-in breadcrumb trailing in FINAL from the deployable track (DEV 2026-12-04)
    # Opt-in (DEV 2026-12-04, default OFF): in SEARCH / RE_SEARCH, once a committed move has started, the camera yaw is
    # decoupled from the travel direction and points at the heading (within search_yaw_scan_max_off_deg of travel) that
    # reveals the most not-yet-seen belief mass from the current position (planner_a.LocalMotionA._scan_heading).
    search_yaw_scan: bool = False
    search_yaw_scan_max_off_deg: float = 90.0


@dataclass
class TeacherOutput:
    v_des: torch.Tensor          # [N, 3] O-frame request (pre-filter)
    yaw_rate: torch.Tensor       # [N]
    actions: torch.Tensor        # [N, 4] label in [-1, 1]^4 (clipped to label_clip)
    priv: torch.Tensor           # [N] uint8 privilege flags actually used
    override: torch.Tensor       # [N] uint8 override bits (D's command executes, not the label)
    window_k_short: torch.Tensor  # [N] compatibility flag, false: all primitives are tested
    latched: torch.Tensor         # expert-only latch; never written to student's D state
    known: torch.Tensor           # actual GT target use only; F may substitute GT/zero sigma iff this is true


def _overlap_1d(c, half, lo, hi):
    return (c + half >= lo) & (c - half <= hi)


def _window_occupancy_chunk(lmap: LM.LocalMap, prims: dict, k_near: int = 24):
    """Window-order bool [N, X, Y, Z]: voxels that a GT primitive overlaps (conservative cell overlap, not a centre
    test, so a 0.10 m bar on 0.10 m voxels is never missed), and [N] bool 'k_near too small' (the (k+1)-th nearest
    primitive's surface is within the window's half diagonal). Exact difference arithmetic (no cdist / matmul: TF32)."""
    X, Y, Z = lmap.cfg.dims
    v = lmap.cfg.voxel_m
    N = lmap.N
    dev = lmap.origin.device
    ax = (lmap.origin[:, 0:1] + torch.arange(X, device=dev)[None, :]).float() * v + 0.5 * v     # [N, X] centres
    ay = (lmap.origin[:, 1:2] + torch.arange(Y, device=dev)[None, :]).float() * v + 0.5 * v
    az = lmap.cfg.z0_m + (torch.arange(Z, device=dev).float() + 0.5) * v                         # [Z]
    cx = 0.5 * (ax[:, 0] + ax[:, -1])
    cy = 0.5 * (ay[:, 0] + ay[:, -1])
    half_diag = 0.5 * math.hypot(X * v, Y * v)
    if prims["kind"] == "cylinder":
        pxy, r = prims["xy"], prims["r"]
        valid = r > 0
        reach = torch.sqrt((pxy[..., 0] - cx[:, None]) ** 2 + (pxy[..., 1] - cy[:, None]) ** 2) - r
        z_lo, z_hi = prims["z_lo"], prims["z_hi"]
    elif prims["kind"] == "box":
        lo, hi = prims["lo"], prims["hi"]
        pxy = 0.5 * (lo[..., :2] + hi[..., :2])
        hxy = 0.5 * (hi[..., :2] - lo[..., :2])
        valid = (hxy > 0).all(-1)
        reach = torch.sqrt((pxy[..., 0] - cx[:, None]) ** 2 + (pxy[..., 1] - cy[:, None]) ** 2) - hxy.norm(dim=-1)
        z_lo, z_hi = lo[..., 2], hi[..., 2]
    else:
        raise ValueError("unknown primitive kind %r" % prims["kind"])
    reach = torch.where(valid, reach, torch.full_like(reach, float("inf")))
    K = reach.shape[1]
    k = min(int(k_near), K)
    order = torch.topk(reach, min(k + 1, K), dim=1, largest=False)
    idx = order.indices[:, :k]
    short = torch.zeros(N, dtype=torch.bool, device=dev)
    if K > k:
        short = order.values[:, k] <= half_diag
    g = lambda x: torch.gather(x, 1, idx)                                          # noqa: E731
    zl, zh = g(z_lo), g(z_hi)
    ok = torch.gather(valid, 1, idx)
    zin = _overlap_1d(az[None, None, :], 0.5 * v, zl[..., None], zh[..., None])     # [N, k, Z]
    if prims["kind"] == "cylinder":
        bx, by, br = g(pxy[..., 0]), g(pxy[..., 1]), g(r)
        dx = ((ax[:, :, None] - bx[:, None, :]).abs() - 0.5 * v).clamp(min=0.0)    # [N, X, k] distance to the cell
        dy = ((ay[:, :, None] - by[:, None, :]).abs() - 0.5 * v).clamp(min=0.0)    # [N, Y, k]
        xy_in = (dx[:, :, None, :] ** 2 + dy[:, None, :, :] ** 2) <= (br ** 2)[:, None, None, :]   # [N, X, Y, k]
    else:
        bx, by = g(pxy[..., 0]), g(pxy[..., 1])
        hx, hy = g(hxy[..., 0]), g(hxy[..., 1])
        inx = _overlap_1d(ax[:, :, None], 0.5 * v, (bx - hx)[:, None, :], (bx + hx)[:, None, :])     # [N, X, k]
        iny = _overlap_1d(ay[:, :, None], 0.5 * v, (by - hy)[:, None, :], (by + hy)[:, None, :])
        xy_in = inx[:, :, None, :] & iny[:, None, :, :]
    xy_in = xy_in & ok[:, None, None, :]
    occ = (xy_in[..., None] & zin[:, None, None, :, :]).any(3)                       # [N, X, Y, Z]
    return occ, short


def gt_window_occupancy(lmap: LM.LocalMap, prims: dict, k_near: int = 24):
    """Exact conservative overlap, with bounded temporary storage, over ALL primitives.

    k_near is retained as the public chunk-size option; no nearest-K truncation is allowed.
    The compatibility adequacy flag is always false because no primitive is omitted.
    """
    if int(k_near) < 1:
        raise ValueError("k_near chunk size must be positive")
    key = "r" if prims["kind"] == "cylinder" else "lo"
    count = prims[key].shape[1]
    occ = torch.zeros((lmap.N,) + tuple(lmap.cfg.dims), dtype=torch.bool, device=lmap.origin.device)
    for start in range(0, count, int(k_near)):
        chunk = {k: (x[:, start:start + int(k_near)] if torch.is_tensor(x) else x)
                 for k, x in prims.items()}
        cells, _ = _window_occupancy_chunk(lmap, chunk, int(k_near))
        occ |= cells
    return occ, torch.zeros(lmap.N, dtype=torch.bool, device=lmap.origin.device)


class PrivilegedTeacher:
    """Planner-A teacher with stage-dependent privilege. Call reset(env_ids) with the pipeline's reset and act() once
    per step after pipe.step() (before pipe.command())."""

    def __init__(self, num_envs: int, pipe: PL.VNextPipeline, cfg: TeacherConfig = TeacherConfig(),
                 belief_provider=None):
        self.cfg, self.N = cfg, int(num_envs)
        # Opt-in SEARCH belief (default None = the student's own pipe.belief, unchanged teacher). A provider has
        # update(out, pipe, active) -> object with pooled(); it receives deployable inputs only, never the GTView
        # (imitation/nmf_belief.py, DEV 2026-12-03).
        self.belief_provider = belief_provider
        if not cfg.map_unknown_blocks:
            raise ValueError("Teacher GT map may correct observed cells only; unknown must block")
        if set(cfg.gt_target_modes) - set(PV.GT_TARGET_MODES_DEFAULT):
            raise ValueError("GT target allowed only in confirmed OBSERVE/FINAL")
        self.device = pipe.device
        pc = pipe.cfg.planner_cfg
        self.core = PA.PrivilegedTeacherA(self.N, pc, device=self.device,
                                        trailing_approach=cfg.trailing_approach, trail_follow=cfg.trail_follow,
                                        trail_dt_s=pipe.cfg.dt if hasattr(pipe.cfg, "dt") else 0.1)
        self.motion = self.core.motion
        if cfg.search_yaw_scan:
            if not 0.0 < cfg.search_yaw_scan_max_off_deg <= 180.0:
                raise ValueError("search_yaw_scan_max_off_deg must be in (0, 180]")
            self.motion.yaw_scan = True
            self.motion.yaw_scan_max_off = math.radians(cfg.search_yaw_scan_max_off_deg)
        self.motion.reach_inflate_m = pipe.motion.reach_inflate_m
        self.motion.reach_free_sphere_m = pipe.motion.reach_free_sphere_m
        self.motion.reach_inflate_z_m = pipe.motion.reach_inflate_z_m
        self.recover_enable = bool(pc.recover_enable)

    def reset(self, env_ids):
        self.core.reset(env_ids)
        if self.belief_provider is not None:
            self.belief_provider.reset(env_ids)

    @property
    def latched(self):
        return self.core.latched

    def reach_grid(self, out: PL.PipelineStep, pipe: PL.VNextPipeline, gt: PV.GTView, use_mask: torch.Tensor):
        """The teacher's inflated reach grid (window order) and the k_near adequacy flag."""
        fc = pipe.cfg.filter_cfg
        inflate = fc.vehicle_r_m + fc.margin_m
        lmap = pipe.lmap
        k = int(math.ceil(inflate / lmap.cfg.voxel_m - 1e-6))
        kz = int(math.ceil(fc.inflate_z_m / lmap.cfg.voxel_m - 1e-6))
        occ, short = gt_window_occupancy(lmap, gt.obstacles(use_mask), self.cfg.k_near)
        # Mask BEFORE inflation: unseen GT geometry must not alter a carved free sphere
        # or any neighbour of an observed cell. n_obs is ring ordered; occupancy is window ordered.
        occ = occ & lmap.window_order(lmap.n_obs > 0)
        blk = PL._dilate_bool(occ, k, kz)
        if self.cfg.map_unknown_blocks:            # measured unknown only (measured occupied replaced by FREE)
            cls = out.cls
            cls_u = torch.where((cls == LM.OCCUPIED) | (cls == LM.STALE_OCCUPIED), torch.full_like(cls, LM.FREE), cls)
            blk = blk | PL.blocked_grid(lmap, cls_u, inflate, True, free_sphere_centre_O=out.p_est,
                                        free_sphere_r_m=pipe.reach_fs, inflate_z_m=fc.inflate_z_m)
        return blk, short

    def act(self, out: PL.PipelineStep, pipe: PL.VNextPipeline, gt: PV.GTView, alive: torch.Tensor | None = None):
        cfg = self.cfg
        N = self.N
        mode = pipe.modes.mode
        alive = torch.ones(N, dtype=torch.bool, device=self.device) if alive is None else alive
        srch = PA.mode_in(mode, PA.SEARCHING_MODES)
        if cfg.gt_map:
            blk, short = self.reach_grid(out, pipe, gt, srch & alive)
        else:
            blk, short = out.blocked, torch.zeros(N, dtype=torch.bool, device=self.device)
        tp_meas, tv_meas = pipe.track.x[:, :3], pipe.track.x[:, 3:]
        track_confirmed = pipe.modes.confirmed & alive
        track_p, track_v, used_gt = gt.target_state_est(mode, tp_meas, tv_meas, confirmed=track_confirmed)
        gt.flags &= ~((~alive).to(torch.uint8) * PV.PRIV_GT_TARGET)     # dead envs: nothing used
        if self.belief_provider is None:
            search_belief = pipe.belief
            gt.mark(srch & alive, PV.PRIV_STUDENT_BELIEF)
        else:
            search_belief = self.belief_provider.update(out, pipe, active=alive)
            gt.mark(srch & alive, PV.PRIV_NMF_BELIEF)
        gt.mark(PA.mode_in(mode, PA.TRACKING_MODES) & ~used_gt & alive, PV.PRIV_MEASURED_TRACK)
        rec_wp = pipe.modes.recover_wp if self.recover_enable else None
        sg = self.motion.subgoal(out.t, mode, out.p_est, out.yaw, search_belief, pipe.lmap, pipe.cam.hfov_rad,
                                 occluder=pipe.occl, track_p=track_p, blk=blk, entered=pipe.modes.entered,
                                 recover_wp=rec_wp)
        # target_p/v are already selected by GTView; for T0 they are exact measured fallbacks.
        # The private latch/trailing law needs a confirmed track, not permission to use GT.
        v_des, yaw_rate, _ = self.core.act(
            mode=mode, confirmed=track_confirmed, p=out.p_est, v=out.v_est, yaw=out.yaw,
            track_p=tp_meas, track_v=tv_meas, subgoal=sg, target_p=track_p, target_v=track_v,
            target_acc=gt.target_acc_est(used_gt), det_now=out.det_valid, clipped=out.clipped_now)
        a = AC.request_to_actions(v_des, yaw_rate, out.yaw, cfg.vmax, cfg.yaw_rate_max, cfg.label_clip)
        ovr = torch.zeros(N, dtype=torch.uint8, device=self.device)
        ovr |= (mode == PA.SCAN).to(torch.uint8) * PV.OVR_SCAN
        ovr |= (self.latched & (mode == PA.FINAL)).to(torch.uint8) * PV.OVR_LATCH
        ovr |= PA.mode_in(mode, (PA.RECOVER, PA.HOLD)).to(torch.uint8) * PV.OVR_RECOVER
        ovr |= (~alive).to(torch.uint8) * PV.OVR_DEAD
        priv = gt.flags.clone() * alive.to(torch.uint8)
        return TeacherOutput(v_des=v_des, yaw_rate=yaw_rate, actions=a, priv=priv, override=ovr,
                             window_k_short=short & srch, latched=self.latched.clone(), known=used_gt)
