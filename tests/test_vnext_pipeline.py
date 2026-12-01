"""CPU tests of the vNext Isaac-port stage 1 (docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md): detector emulator
(the only GT entry), VNextPipeline, ModeMachine (spec 21.5 rows), STOP-HOLD latch, obs_builder schema and crops, and the
scaling rewrites' equivalence with the previous implementation (frozen copies below, from HEAD 1c989b6).

T-GT1: two bench runs with identical seeds, run B moves the hidden target inside its occluded region and moves bars that
never come within sensor range: the packed actor observations are byte-identical at every step before the target first
reaches the sensors (an emulator detection or a valid depth pixel on the target) in either run. Positive controls: a bar
moved inside the camera range, and a perturbed DetectorOutput, change the bytes (non-zero counts).
Every negative check has a positive control (AGENTS.md "Checks must be non-vacuous"). Pure torch; no aerial_gym import.
"""
import math
import pathlib
import sys
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import geometry as G           # noqa: E402
from motar_vnext import scene as S              # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import belief as B             # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import detector_emulator as DE  # noqa: E402
from motar_vnext import obs_builder as OB       # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402
from motar_vnext import bench as Bn             # noqa: E402


# ==== frozen reference copies of the previous implementation (HEAD 1c989b6), for equivalence tests only ==============
def old_los_blocked(occl, from_xy, to_xy, samples=16, skip_end_m=0.4):
    N, Pc, _ = from_xy.shape
    Cn = to_xy.shape[0]
    fr = (torch.arange(samples, device=from_xy.device).float() + 0.5) / samples
    out = torch.zeros(N, Pc, Cn, dtype=torch.bool, device=from_xy.device)
    for k in range(Pc):
        a = from_xy[:, k, None, None, :]
        seg = a + (to_xy[None, :, None, :] - a) * fr[None, None, :, None]
        L = (to_xy[None, :, :] - from_xy[:, k, None, :]).norm(dim=-1)
        keep = fr[None, None, :] * L[..., None] < (L[..., None] - skip_end_m)
        idx, inside = occl._idx(seg)
        env = torch.arange(N, device=seg.device)[:, None, None].expand_as(idx)
        hit = occl.occ.view(-1)[(env * occl.n * occl.n + idx).reshape(-1)].reshape(idx.shape)
        out[:, k] = (hit & inside & keep).any(-1)
    return out


class _OldOccluder:
    def __init__(self, occl):
        self.o = occl

    def los_blocked(self, from_xy, to_xy, samples=16, skip_end_m=0.4):
        return old_los_blocked(self.o, from_xy, to_xy, samples, skip_end_m)


def old_seen_cells(bel, cam, origin_O, R_O_C, depth_z, depth_valid, los_clear_if_invalid=None):
    rel = bel.centres[None] - origin_O[:, None, :]
    pc = torch.einsum("nji,ncj->nci", R_O_C, rel)
    z = pc[..., 2]
    u = cam.fx * pc[..., 0] / z.clamp(min=1e-6) + cam.cx
    v = cam.fy * pc[..., 1] / z.clamp(min=1e-6) + cam.cy
    inimg = (z > 0.1) & (u >= 0) & (u <= cam.width - 1) & (v >= 0) & (v <= cam.height - 1)
    dist = rel.norm(dim=-1)
    inrange = dist <= bel.cfg.det_range_m
    ui, vi = u.round().long().clamp(0, cam.width - 1), v.round().long().clamp(0, cam.height - 1)
    N = depth_z.shape[0]
    env = torch.arange(N, device=depth_z.device)[:, None].expand_as(ui)
    dz = depth_z[env, vi, ui]
    dv = depth_valid[env, vi, ui]
    unocc = dv & (dz >= z - bel.cfg.occlusion_tol_m)
    if los_clear_if_invalid is not None:
        unocc = unocc | (~dv & los_clear_if_invalid)
    return inimg & inrange & unocc


def old_correct(tr, t, z, meas_sigma, detected):
    new = detected & ~tr.active
    tr.x[new, :3] = z[new]
    tr.x[new, 3:] = 0
    P0 = torch.eye(6, device=tr.x.device).repeat(int(new.sum()), 1, 1)
    P0[:, :3, :3] *= (meas_sigma[new] ** 2)[:, None, None]
    tr.P[new] = P0
    upd = detected & tr.active
    if bool(upd.any()):
        H = torch.zeros(3, 6, device=tr.x.device)
        H[:, :3] = torch.eye(3)
        P = tr.P[upd]
        R = torch.eye(3, device=tr.x.device)[None] * (meas_sigma[upd] ** 2)[:, None, None]
        S_ = H @ P @ H.T + R
        K = P @ H.T @ torch.linalg.inv(S_)
        innov = z[upd] - tr.x[upd, :3]
        tr.x[upd] = tr.x[upd] + (K @ innov[..., None])[..., 0]
        I = torch.eye(6, device=tr.x.device)
        tr.P[upd] = (I - K @ H) @ P
    tr.active = tr.active | detected
    tr.hits = torch.where(detected, tr.hits + 1, tr.hits)
    tr.t_last = torch.where(detected, torch.full_like(tr.t_last, float(t)), tr.t_last)


class OldSearchState:
    """State + verbatim body of the previous PlannerA._search."""

    def __init__(self, N, cfg, device=None):
        self.cfg, self.N = cfg, N
        self.prev_choice = torch.zeros(N, dtype=torch.long, device=device)
        self.commit_until = torch.full((N,), -1.0, device=device)
        self.futile = None
        self.reach_inflate_m = 0.30
        self.reach_free_sphere_m = 0.60
        self.reach_inflate_z_m = 0.10

    def _search(self, t, p, yaw, belief, lmap, hfov, occluder=None):
        cfg = self.cfg
        N, dev = self.N, p.device
        heads = torch.arange(cfg.n_headings, device=dev).float() * (2 * math.pi / cfg.n_headings)
        Hn = heads.shape[0]
        fwd = torch.stack([torch.cos(heads), torch.sin(heads)], -1) * cfg.step_m
        offs = torch.cat([torch.zeros(1, 2, device=dev), fwd], 0)
        Pc = offs.shape[0]
        pos = p[:, None, :2] + offs[None]
        frac = torch.linspace(0.15, 1.0, 8, device=dev)
        seg = p[:, None, None, :2] + offs[None, :, None, :] * frac[None, None, :, None]
        segz = torch.cat([seg, p[:, None, None, 2:3].expand(N, Pc, 8, 1)], -1)
        blk = lmap.blocked_window(t, inflate_m=self.reach_inflate_m, unknown_blocks=True,
                                  free_sphere_centre_O=p, free_sphere_r_m=self.reach_free_sphere_m,
                                  inflate_z_m=self.reach_inflate_z_m)
        reach = ~lmap.window_lookup(blk, segz.reshape(N, -1, 3)).reshape(N, Pc, 8).any(-1)
        reach[:, 0] = True
        prob = belief.prob()
        cxy = belief.centres[:, :2]
        rel = cxy[None, None] - pos[:, :, None, :]
        dist = rel.norm(dim=-1)
        brg = torch.atan2(rel[..., 1], rel[..., 0])
        inr = (dist <= cfg.det_range_m) & (dist > 0.5)
        blocked = occluder.los_blocked(pos, cxy) if occluder is not None else torch.zeros(
            N, Pc, cxy.shape[0], dtype=torch.bool, device=dev)
        dd = brg[:, :, None, :] - heads[None, None, :, None]
        dd = torch.atan2(torch.sin(dd), torch.cos(dd)).abs()
        vis = (dd <= hfov * 0.5) & (inr & ~blocked)[:, :, None, :]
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
        gain = (vis.float() * w[:, None, None, :]).sum(-1)
        allowed = torch.zeros(Pc, Hn, dtype=torch.bool, device=dev)
        allowed[0, :] = True
        allowed[torch.arange(1, Pc, device=dev), torch.arange(Hn, device=dev)] = True
        turn = torch.atan2(torch.sin(heads[None, None, :] - yaw[:, None, None]),
                           torch.cos(heads[None, None, :] - yaw[:, None, None])).abs() / cfg.yaw_rate_max
        move = (offs.norm(dim=-1) / cfg.v_search_mps)[None, :, None]
        score = gain / (1.0 + turn + move)
        cen = (prob[:, :, None] * cxy[None]).sum(1)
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


# ==== helpers ========================================================================================================
CAM = G.PinholeCamera().scaled(8)
CAM_FULL = G.PinholeCamera()


def bars_scene(bars, target=(30.0, 30.0, 1.5), N=1):
    """bars: list of (x, y, r) shared by the N envs."""
    xy = torch.tensor([[[x, y] for x, y, _ in bars]] * N)
    r = torch.tensor([[rr for _, _, rr in bars]] * N)
    return S.BarScene(bar_xy=xy, bar_r=r, bar_h=torch.full_like(r, 3.0), target_p=torch.tensor([list(target)] * N),
                      target_half=torch.tensor([[0.10, 0.10, 0.04]] * N))


def render_frame(scene, p, yaw, invalid_blobs=False, gen=None):
    """Depth z-image [N, H, W] (0 where invalid), validity, camera pose, dirs and kinds for vehicle poses."""
    N = p.shape[0]
    q = G.quat_from_euler(torch.zeros(N), torch.zeros(N), yaw)
    origin, R = G.camera_pose_O(CAM, p, q)
    rays = CAM.pixel_rays_C()
    dC = (rays / rays.norm(dim=-1, keepdim=True)).reshape(-1, 3)
    dirs = PL.rotate_dirs(R, dC)
    rng, kind, _ = S.raycast(scene, origin, dirs, max_range=20.0)
    rng = torch.where(~torch.isfinite(rng) & (dirs[..., 2] < 0.17), torch.full_like(rng, 30.0), rng)
    z = rng * dC[:, 2][None]
    valid = torch.isfinite(rng) & (z >= CAM.min_range_m)
    if invalid_blobs:
        valid = valid & (torch.rand(valid.shape, generator=gen) > 0.15)
    H, W = CAM.height, CAM.width
    depth = torch.where(valid, torch.nan_to_num(z, posinf=0.0), torch.zeros_like(z)).view(N, H, W)
    return q, origin, R, depth, valid.view(N, H, W), dirs, rng, kind


def frame_for(scene, p, yaw, det=None, t=0.0):
    q, origin, R, depth, valid, *_ = render_frame(scene, p, yaw)
    N = p.shape[0]
    return PL.SensorFrame(t=t, p_est=p, q_est=q, v_est=torch.zeros(N, 3), yaw_rate_est=torch.zeros(N),
                          depth_z=depth, depth_valid=valid, det=det if det is not None else DE.empty_output(N))


def actor_bytes(out):
    return [bytes(x.numpy().tobytes()) for x in OB.pack_actor(out.actor)]


# ==== item 5: equivalence with the previous implementation ==========================================================
class EquivalenceTest(unittest.TestCase):
    def test_los_blocked_batched_equals_loop(self):
        g = torch.Generator().manual_seed(3)
        occ = B.OccluderMap2D(3)
        occ.occ = torch.rand(occ.occ.shape, generator=g) < 0.02
        bel = B.PresenceBelief(3)
        frm = (torch.rand(3, 13, 2, generator=g) * 2 - 1) * 15
        to = bel.centres[:, :2]
        ref = old_los_blocked(occ, frm, to)
        for max_elems in (1 << 21, 5000, 1):            # one chunk, several chunks, one cell per chunk
            new = occ.los_blocked(frm, to, max_elems=max_elems)
            self.assertTrue(torch.equal(ref, new), msg="max_elems %d" % max_elems)
        self.assertGreater(int(ref.sum()), 100)                         # non-vacuous: both outcomes present
        self.assertGreater(int((~ref).sum()), 100)
        # per-env targets equal the shared-target result on the same cells
        per = to[None].expand(3, -1, -1)[:, :200]
        self.assertTrue(torch.equal(occ.los_blocked(frm[:, :2], per), ref[:, :2, :200]))

    def test_seen_cells_window_equals_dense(self):
        g = torch.Generator().manual_seed(5)
        bars = [(2.0 + 0.9 * k, (-1) ** k * 0.7 * k, 0.15) for k in range(8)] + [(-3.0, 1.0, 0.12)]
        sc = bars_scene(bars, N=2)
        p = torch.tensor([[0.0, 0.0, 1.5], [1.0, -2.0, 1.5]])
        yaw = torch.tensor([0.1, 1.9])
        q, origin, R, depth, valid, dirs, rng, kind = render_frame(sc, p, yaw, invalid_blobs=True, gen=g)
        bel = B.PresenceBelief(2)
        occ = B.OccluderMap2D(2)
        occ.update(origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(2, -1))
        los_full = ~old_los_blocked(occ, origin[:, None, :2], bel.centres[:, :2])[:, 0]
        ref = old_seen_cells(bel, CAM, origin, R, depth, valid, los_clear_if_invalid=los_full)
        new_a = bel.seen_cells(CAM, origin, R, depth, valid, occluder=occ)
        new_b = bel.seen_cells(CAM, origin, R, depth, valid, los_clear_if_invalid=los_full)
        self.assertTrue(torch.equal(new_a, new_b))
        self.assertTrue(torch.equal(ref, new_a), msg="differing cells %d" % int((ref != new_a).sum()))
        self.assertGreater(int(ref.sum()), 20)                          # non-vacuous
        # a cell beyond the detection range is never seen (the window bound): positive/negative split exists
        far = (bel.centres[None, :, :2] - origin[:, None, :2]).norm(dim=-1) > 10.5
        self.assertEqual(int((new_a & far).sum()), 0)
        self.assertGreater(int(far.sum()), 0)

    def test_cvtrack_correct_sync_free_equals_masked(self):
        g = torch.Generator().manual_seed(7)
        a, b = B.CVTrack(5, 0.1), B.CVTrack(5, 0.1)
        n_upd = 0
        for k in range(12):
            det = torch.rand(5, generator=g) < 0.6
            z = torch.randn(5, 3, generator=g) * 3
            sig = 0.05 + torch.rand(5, generator=g) * 0.3
            a.predict()
            b.predict()
            n_upd += int((det & a.active).sum())
            old_correct(a, k * 0.1, z.clone(), sig.clone(), det.clone())
            b.correct(k * 0.1, z.clone(), sig.clone(), det.clone())
            self.assertTrue(torch.allclose(a.x, b.x, rtol=0, atol=1e-6), msg="step %d" % k)
            self.assertTrue(torch.allclose(a.P, b.P, rtol=0, atol=1e-6), msg="step %d" % k)
            self.assertTrue(torch.equal(a.active, b.active) and torch.equal(a.hits, b.hits)
                            and torch.equal(a.t_last, b.t_last))
            a.expire(k * 0.1, 0.35)
            b.expire(k * 0.1, 0.35)
        self.assertGreater(n_upd, 5)                                       # updates happened (non-vacuous)

    def _search_world(self, N=3):
        bars = [(2.5, 0.3, 0.15), (3.5, -1.5, 0.12), (-2.0, 2.5, 0.15), (5.0, 4.0, 0.15), (1.5, -3.0, 0.12)]
        sc = bars_scene(bars, N=N)
        p = torch.tensor([[0.0, 0.0, 1.5], [0.4, 0.2, 1.5], [-0.3, 0.5, 1.5]])[:N]
        lmap = LM.LocalMap(N)
        lmap.reset(torch.arange(N), p)
        bel = B.PresenceBelief(N)
        bel.reset(torch.arange(N), exclude_xy=p[:, :2])
        occ = B.OccluderMap2D(N)
        return sc, p, lmap, bel, occ

    def test_search_equals_previous(self):
        cfg = PA.PlannerConfig()
        N = 3
        sc, p, lmap, bel, occ = self._search_world(N)
        old = OldSearchState(N, cfg)
        new = PA.LocalMotionA(N, cfg)
        new.reach_inflate_m, new.reach_free_sphere_m, new.reach_inflate_z_m = 0.30, 0.60, 0.10
        yaws = [torch.tensor([0.0, 0.5, -1.0]), torch.tensor([0.4, 1.0, -0.6]), torch.tensor([0.9, 1.4, -0.2]),
                torch.tensor([1.5, 2.0, 0.3]), torch.tensor([2.0, 2.6, 0.8])]
        moved = 0
        for k, yaw in enumerate(yaws):
            t = 0.1 * k
            q, origin, R, depth, valid, dirs, rng, kind = render_frame(sc, p, yaw)
            lmap.integrate(t, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1), max_range_m=5.0)
            lmap.mark_self_free(t, p, 0.18)
            occ.update(origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1))
            seen = bel.seen_cells(CAM, origin, R, depth, valid, occluder=occ)
            bel.update(seen, torch.zeros(N, dtype=torch.bool), 0.1)
            v0, h0 = old._search(t, p, yaw, bel, lmap, CAM.hfov_rad, occluder=_OldOccluder(occ))
            prob, cxy, ls = bel.pooled(1.0)
            v1, h1 = new._search(t, p, yaw, prob, cxy, ls, lmap, CAM.hfov_rad, occluder=occ, update_futility=True)
            self.assertTrue(torch.equal(v0, v1) and torch.equal(h0, h1), msg="step %d" % k)
            self.assertTrue(torch.equal(old.prev_choice, new.prev_choice))
            self.assertTrue(torch.equal(old.commit_until, new.commit_until))
            self.assertTrue(torch.equal(old.futile, new.futile))
            moved += int((v1[:, :2].norm(dim=-1) > 0).sum())
            # the shared blocked grid of the pipeline gives the same choice as the internal one
            blk = PL.blocked_grid(lmap, lmap.classes(t), 0.30, True, free_sphere_centre_O=p, free_sphere_r_m=0.60,
                                  inflate_z_m=0.10)
            self.assertTrue(torch.equal(blk, lmap.blocked_window(t, 0.30, True, free_sphere_centre_O=p,
                                                                 free_sphere_r_m=0.60, inflate_z_m=0.10)))
        self.assertGreater(int(new.futile.sum()) + moved, 0)               # non-vacuous: state evolved

    def test_scheduled_search_every_step_matches_direct(self):
        """search_every_steps = 1 through subgoal() gives the direct _search command (no hold, no pending)."""
        cfg = replace(PA.PlannerConfig(), search_every_steps=1)
        N = 3
        sc, p, lmap, bel, occ = self._search_world(N)
        a = PA.LocalMotionA(N, cfg)
        b = PA.LocalMotionA(N, cfg)
        for m in (a, b):
            m.reach_inflate_m, m.reach_free_sphere_m, m.reach_inflate_z_m = 0.30, 0.60, 0.10
        mode = torch.zeros(N, dtype=torch.long)
        for k in range(3):
            yaw = torch.tensor([0.3 * k, 0.5, -1.0 + 0.2 * k])
            t = 0.1 * k
            q, origin, R, depth, valid, dirs, rng, kind = render_frame(sc, p, yaw)
            lmap.integrate(t, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1), max_range_m=5.0)
            occ.update(origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1))
            bel.update(bel.seen_cells(CAM, origin, R, depth, valid, occluder=occ), torch.zeros(N, dtype=torch.bool), 0.1)
            sg = a.subgoal(t, mode, p, yaw, bel, lmap, CAM.hfov_rad, occ, None, entered=None)
            prob, cxy, ls = bel.pooled(1.0)
            v, h = b._search(t, p, yaw, prob, cxy, ls, lmap, CAM.hfov_rad, occluder=occ, update_futility=True)
            self.assertTrue(torch.equal(sg.v_search, v) and torch.equal(sg.heading, h))

    def test_blocked_grid_and_query_equal_localmap(self):
        g = torch.Generator().manual_seed(11)
        N = 2
        m = LM.LocalMap(N)
        p = torch.tensor([[0.3, -0.2, 1.5], [5.05, 2.0, 1.4]])
        m.reset(torch.arange(N), p)
        # sparse realistic map: mostly free, ~1 % occupied, ~0.5 % unknown, ~1 % stale
        r = torch.rand(m.log_odds.shape, generator=g)
        m.log_odds = torch.where(r < 0.01, torch.full_like(r, 3.0), torch.full_like(r, -1.5))
        m.n_obs = (torch.rand(m.n_obs.shape, generator=g) > 0.005).to(torch.uint8)
        m.last_obs_t = torch.where(torch.rand(r.shape, generator=g) < 0.01, torch.zeros_like(r), torch.full_like(r, 14.0))
        t = 15.0
        cls = m.classes(t)
        for inflate, unk, r_s, kz in ((0.30, True, 0.60, 0.10), (0.0, True, 0.0, None), (0.25, False, 0.0, None),
                                      (0.30, True, 0.35, 0.0)):
            ref = m.blocked_window(t, inflate, unk, free_sphere_centre_O=p, free_sphere_r_m=r_s, inflate_z_m=kz)
            new = PL.blocked_grid(m, cls, inflate, unk, free_sphere_centre_O=p, free_sphere_r_m=r_s, inflate_z_m=kz)
            self.assertTrue(torch.equal(ref, new), msg=str((inflate, unk, r_s, kz)))
            self.assertGreater(int(ref.sum()), 0)
            self.assertGreater(int((~ref).sum()), 0)
        pts = (torch.rand(N, 500, 3, generator=g) * 2 - 1) * torch.tensor([4.0, 4.0, 1.5]) + p[:, None, :]
        self.assertTrue(torch.equal(m.query_points(t, pts), PL.query_classes(m, cls, pts)))

    def test_pooled_belief(self):
        bel = B.PresenceBelief(2)
        bel.reset(torch.arange(2))
        prob, cxy, _ = bel.pooled(1.0)
        self.assertTrue(torch.equal(prob, bel.prob()) and torch.equal(cxy, bel.centres[:, :2]))   # identity at 1 m
        fine = B.PresenceBelief(2, B.BeliefConfig(cell_m=0.25))
        fine.reset(torch.arange(2), exclude_xy=torch.zeros(2, 2))
        pp, pc, _ = fine.pooled(1.0)
        self.assertEqual(tuple(pp.shape), (2, 1600))
        self.assertTrue(torch.allclose(pp.sum(-1), torch.ones(2), atol=1e-5))
        self.assertTrue(torch.allclose(pc, bel.centres[:, :2]))


# ==== detector emulator =============================================================================================
class EmulatorTest(unittest.TestCase):
    def _cam_pose(self, N):
        p = torch.zeros(N, 3)
        p[:, 2] = 1.5
        q = G.quat_from_euler(torch.zeros(N), torch.zeros(N), torch.zeros(N))
        return G.camera_pose_O(CAM_FULL, p, q)

    def test_detection_rate_range_and_zero_when_hidden(self):
        N = 600
        origin, R = self._cam_pose(N)
        tgt = torch.tensor([[5.0, 0.0, 1.5]]).repeat(N, 1)
        half = torch.tensor([[0.10, 0.10, 0.04]]).repeat(N, 1)
        g = torch.Generator().manual_seed(1)
        s = torch.full((N,), 0.9)
        open_los = lambda o, pts: torch.zeros(pts.shape[:2], dtype=torch.bool)    # noqa: E731
        shut_los = lambda o, pts: torch.ones(pts.shape[:2], dtype=torch.bool)     # noqa: E731
        out = DE.emulate(DE.DetectorConfig(), CAM_FULL, tgt, half, origin, R, open_los, s, generator=g)
        rate = float(out.detected.float().mean())
        self.assertAlmostEqual(rate, 0.85, delta=0.06)
        d = out.detected
        Z = DE.r_hat_box(out.w[d], CAM_FULL.fx)
        z_true = (tgt - origin)[0, 0]
        self.assertAlmostEqual(float(Z.median() / (z_true * 0.9)), 1.0, delta=0.03)      # r_hat = Z * s
        self.assertFalse(bool(out.clipped[d].any()))
        out_h = DE.emulate(DE.DetectorConfig(), CAM_FULL, tgt, half, origin, R, shut_los, s, generator=g)
        self.assertEqual(int(out_h.detected.sum()), 0)                       # fully occluded: never
        for f in ("u", "v", "w", "h", "conf"):                                 # a non-detection carries nothing
            self.assertEqual(float(getattr(out_h, f).abs().sum()), 0.0)
        self.assertFalse(bool(out_h.clipped.any()))
        # bearing helper recovers the target direction (positive control for the deployable path)
        pm, rm, _ = DE.box_measurement(out, CAM_FULL, origin, R)
        err = (pm[d] - tgt[d]).norm(dim=-1)
        self.assertLess(float(err.median()), 0.15 * 5.0)

    def test_partial_occlusion_and_edge_clip(self):
        N = 400
        origin, R = self._cam_pose(N)
        half = torch.tensor([[0.10, 0.10, 0.04]]).repeat(N, 1)
        s = torch.ones(N)
        g = torch.Generator().manual_seed(2)
        half_los = lambda o, pts: torch.arange(pts.shape[1])[None].expand(pts.shape[0], -1) < 5   # noqa: E731
        tgt = torch.tensor([[5.0, 0.0, 1.5]]).repeat(N, 1)
        out = DE.emulate(DE.DetectorConfig(), CAM_FULL, tgt, half, origin, R, half_los, s, generator=g)
        self.assertLess(float(out.detected.float().mean()), 0.5)               # 5/9 blocked: p_d 0.85 * 0.29
        self.assertGreater(float(out.detected.float().mean()), 0.1)
        # target near the left image edge at 1.0 m: prop-inclusive extent touches the border -> clipped
        open_los = lambda o, pts: torch.zeros(pts.shape[:2], dtype=torch.bool)   # noqa: E731
        edge = torch.tensor([[1.0, 0.60, 1.5]]).repeat(N, 1)
        oe = DE.emulate(DE.DetectorConfig(), CAM_FULL, edge, half, origin, R, open_los, s, generator=g)
        self.assertGreater(int(oe.detected.sum()), 0)
        self.assertTrue(bool(oe.clipped[oe.detected].all()))
        centre = torch.tensor([[2.0, 0.0, 1.5]]).repeat(N, 1)
        oc = DE.emulate(DE.DetectorConfig(), CAM_FULL, centre, half, origin, R, open_los, s, generator=g)
        self.assertFalse(bool(oc.clipped[oc.detected].any()))                   # control: centred, 2 m: not clipped


# ==== D: mode machine rows (spec 21.5) ===============================================================================
class ModeMachineTest(unittest.TestCase):
    def setUp(self):
        self.N = 2
        self.bel = B.PresenceBelief(self.N)
        self.bel.reset(torch.arange(self.N))
        self.mm = PA.ModeMachine(self.N)
        self.mm.reset(torch.arange(self.N))
        self.t = 0.0
        self.track_p = torch.tensor([[2.0, 0.0, 1.5], [2.0, 0.0, 1.5]])
        self.track_v = torch.zeros(self.N, 3)
        self.p = torch.tensor([[0.0, 0.0, 1.5], [0.0, 0.0, 1.5]])

    def step(self, det, clipped=(False, False), track_p=None, track_v=None, no_feasible=None):
        self.mm.update(self.t, det_now=torch.tensor(det), clipped=torch.tensor(clipped),
                       track_active=torch.ones(self.N, dtype=torch.bool),
                       track_p=self.track_p if track_p is None else track_p,
                       track_v=self.track_v if track_v is None else track_v, p_est=self.p, belief=self.bel,
                       no_feasible=no_feasible)
        self.t = round(self.t + 0.1, 6)
        return self.mm.mode.tolist()

    def to_observe(self):
        for _ in range(3):
            m = self.step((True, True))
        self.assertEqual(m, [PA.OBSERVE, PA.OBSERVE])

    def to_final(self):
        self.to_observe()
        for _ in range(30):
            m = self.step((True, True))
        self.assertEqual(m, [PA.FINAL, PA.FINAL])

    def test_valid_detection_threshold(self):
        det = DE.empty_output(2)
        det.detected = torch.tensor([True, True])
        det.conf = torch.tensor([0.6, 0.4])
        self.assertEqual((det.detected & (det.conf >= PA.PlannerConfig().conf_min)).tolist(), [True, False])

    def test_search_to_confirm(self):
        self.assertEqual(self.step((True, False)), [PA.CONFIRM, PA.SEARCH])

    def test_confirm_to_observe_needs_3_of_5(self):
        self.step((True, True))
        self.step((False, True))
        m = self.step((True, False))
        self.assertEqual(m, [PA.CONFIRM, PA.CONFIRM])           # 2 of 5 each
        m = self.step((True, True))
        self.assertEqual(m, [PA.OBSERVE, PA.OBSERVE])           # 3 of 5

    def test_confirm_to_search_timeout(self):
        m = self.step((True, True))                             # t = 0.0: both CONFIRM
        for _ in range(4):                                      # t = 0.1 .. 0.4
            m = self.step((False, True))
        # env 0: one detection then nothing; env 1 confirmed meanwhile (positive control)
        self.assertEqual(m, [PA.CONFIRM, PA.OBSERVE])           # env 0: 0.4 s in CONFIRM, not yet
        m = self.step((False, True))                            # t = 0.5
        self.assertEqual(m, [PA.SEARCH, PA.OBSERVE])            # 0.5 s without confirmation

    def test_observe_to_research_and_reseed(self):
        self.to_observe()
        m = self.step((True, False))
        for _ in range(9):
            m = self.step((True, False))
        self.assertEqual(m, [PA.OBSERVE, PA.OBSERVE])           # env 1: 1.0 s without detection, not > 1.0 s
        p_before = self.bel.prob().clone()
        m = self.step((True, False))
        self.assertEqual(m, [PA.OBSERVE, PA.RE_SEARCH])
        self.assertTrue(torch.equal(self.bel.prob()[0], p_before[0]))        # env 0 untouched
        c = self.bel.centres[self.bel.prob()[1].argmax(), :2]
        self.assertLess(float((c - self.track_p[1, :2]).norm()), 1.0)        # mass about the last estimate

    def test_observe_to_final_and_negative(self):
        self.to_observe()
        clip = (False, True)
        for _ in range(29):
            m = self.step((True, True), clipped=clip)
        self.assertEqual(m, [PA.OBSERVE, PA.OBSERVE])           # 2.9 s
        m = self.step((True, True), clipped=clip)
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # 3.0 s; env 1 blocked by the clipped box
        far = torch.tensor([[2.0, 0.0, 1.5], [3.0, 0.0, 1.5]])
        self.setUp()
        self.to_observe()
        for _ in range(31):
            m = self.step((True, True), track_p=far)
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # env 1: 3.0 m > 2.6 m

    def test_final_aborts(self):
        self.to_final()
        m = self.step((True, False))
        m = self.step((True, False))
        m = self.step((True, False))
        self.assertEqual(m, [PA.FINAL, PA.FINAL])               # 0.3 s without detection: not > 0.3 s
        m = self.step((True, False))
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # lost
        self.setUp()
        self.to_final()
        m = self.step((True, True), clipped=(False, True))
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # clipped box
        self.setUp()
        self.to_final()
        tv = torch.tensor([[0.0, 0.0, 0.0], [0.3, 0.0, 0.0]])
        m = self.step((True, True), track_v=tv)
        self.assertEqual(m, [PA.FINAL, PA.FINAL])               # moving track: no abort since D-2026-12-01-5
        self.setUp()
        self.mm = PA.ModeMachine(self.N, replace(PA.PlannerConfig(), final_target_vmax=0.2))   # pre-2026-12-02 rule
        self.mm.reset(torch.arange(self.N))
        self.to_final()
        m = self.step((True, True), track_v=tv)
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # replay rule: moving track aborts
        self.setUp()
        self.mm = PA.ModeMachine(self.N, replace(PA.PlannerConfig(), abort_on_no_feasible=True))
        self.mm.reset(torch.arange(self.N))
        self.to_final()
        m = self.step((True, True), no_feasible=torch.tensor([False, True]))
        self.assertEqual(m, [PA.FINAL, PA.OBSERVE])             # optional NO_FEASIBLE abort

    def _to_research(self):
        self.to_observe()
        for _ in range(11):
            m = self.step((False, False))
        self.assertEqual(m, [PA.RE_SEARCH, PA.RE_SEARCH])

    def test_research_to_confirm(self):
        self._to_research()
        self.assertEqual(self.step((True, False)), [PA.CONFIRM, PA.RE_SEARCH])

    def test_research_to_search_after_5s(self):
        self._to_research()
        for _ in range(49):
            m = self.step((False, False))
        self.assertEqual(m, [PA.RE_SEARCH, PA.RE_SEARCH])       # 4.9 s
        m = self.step((False, False))
        self.assertEqual(m, [PA.SEARCH, PA.SEARCH])             # 5.0 s
        # re-seeded with sigma = 1 + 0.5 * (time since detection ~ 6.1 s) ~ 4 m: broad, centred on the estimate
        pr = self.bel.prob()[0]
        c = (pr[:, None] * self.bel.centres[:, :2]).sum(0)
        self.assertLess(float((c - self.track_p[0, :2]).norm()), 1.0)
        self.assertLess(float(pr.max()), 0.02)


# ==== STOP-HOLD latch ===============================================================================================
class StopHoldTest(unittest.TestCase):
    """User decision 2026-11-30: the latch engages only on THIS frame's detection, with an unclipped box, and
    r_hat - v t_lat <= d* (0.60 m); it holds (yaw to the bearing) until a spec 21.5 abort leaves FINAL."""

    def _mm(self, on=True, n=5):
        # pinned to the original 'legacy' trigger formula this test was written for; the engagement conditions it checks
        # (this frame's detection, unclipped box, FINAL only, hold until abort) apply to every rule ('settle' is
        # covered by PlannerFinalStopSettleTest)
        # (and to the pre-2026-12-02 ego-frame / zero hold; the moving-target hold is in test_vnext_moving_target.py)
        mm = PA.ModeMachine(n, replace(PA.PlannerConfig(), stop_hold_latch=on, stop_hold_rule="legacy",
                                       latch_frame="ego", latch_hold="zero"))
        mm.reset(torch.arange(n))
        mm.mode[:] = PA.FINAL
        mm.mode[2] = PA.OBSERVE
        return mm

    def test_latch_engagement_conditions(self):
        n = 5
        p = torch.zeros(n, 3)
        track = torch.tensor([[0.65, 0.0, 0.0], [1.0, 0.0, 0.0], [0.65, 0.0, 0.0], [0.65, 0.0, 0.0], [0.65, 0.0, 0.0]])
        v = torch.tensor([[0.3, 0.0, 0.0]] * n)
        yaw = torch.zeros(n)
        cmd = torch.tensor([[0.5, 0.0, 0.0]] * n)
        yr = torch.full((n,), 0.4)
        # env 0: positive (0.65 - 0.3 * 0.2 = 0.59 <= 0.60); env 1: 1.0 m; env 2: not FINAL;
        # env 3: no detection this frame (track prediction only); env 4: clipped box
        det = torch.tensor([True, True, True, False, True])
        clip = torch.tensor([False, False, False, False, True])
        r_now = torch.tensor([0.65, 1.0, 0.65, float("inf"), 0.65])
        mm = self._mm(True)
        vo, yo = mm.stop_hold(cmd, yr, p_est=p, v_est=v, yaw=yaw, track_p=track, det_now=det, clipped=clip, r_now=r_now)
        self.assertEqual(mm.latched.tolist(), [True, False, False, False, False])
        self.assertEqual(vo[0, :2].abs().sum().item(), 0.0)
        self.assertTrue(torch.equal(vo[1:], cmd[1:]) and torch.equal(yo[1:], yr[1:]))
        self.assertAlmostEqual(float(yo[0]), 0.0, places=6)              # yaw to the (dead-ahead) track
        # env 3 with a track prediction at 0.65 m and r_now from the track would latch if (a) were not required
        vo3, _ = mm.stop_hold(cmd, yr, p_est=p, v_est=v, yaw=yaw, track_p=track, det_now=det,
                              clipped=clip, r_now=torch.tensor([0.65, 1.0, 0.65, 0.65, 0.65]))
        self.assertEqual(mm.latched.tolist(), [True, False, False, False, False])
        # once latched it holds without a detection in later frames while FINAL lasts (estimate drifts to 0.7 m)
        vo, _ = mm.stop_hold(cmd, yr, p_est=p, v_est=torch.zeros(n, 3), yaw=yaw, track_p=track,
                             det_now=torch.zeros(n, dtype=torch.bool), clipped=torch.zeros(n, dtype=torch.bool),
                             r_now=torch.full((n,), float("inf")))
        self.assertTrue(bool(mm.latched[0]))
        self.assertEqual(vo[0, :2].abs().sum().item(), 0.0)
        # abort (no detection for > 0.3 s) leaves FINAL and clears the latch; the command passes again
        mm.update(10.0, det_now=torch.zeros(n, dtype=torch.bool), clipped=torch.zeros(n, dtype=torch.bool),
                  track_active=torch.ones(n, dtype=torch.bool), track_p=track, track_v=torch.zeros(n, 3), p_est=p)
        self.assertEqual(int(mm.mode[0]), PA.OBSERVE)
        self.assertFalse(bool(mm.latched[0]))
        vo, _ = mm.stop_hold(cmd, yr, p_est=p, v_est=v, yaw=yaw, track_p=track, det_now=det, clipped=clip, r_now=r_now)
        self.assertTrue(torch.equal(vo[0], cmd[0]))
        # switch OFF: the command passes in FINAL at 0.65 m with a clean detection
        mm_off = self._mm(False)
        vo, yo = mm_off.stop_hold(cmd, yr, p_est=p, v_est=v, yaw=yaw, track_p=track, det_now=det, clipped=clip,
                                  r_now=r_now)
        self.assertTrue(torch.equal(vo, cmd) and torch.equal(yo, yr))
        self.assertFalse(bool(mm_off.latched.any()))

    def _box(self, n, w_px, detected=True, clipped=False):
        d = DE.empty_output(n)
        d.detected = torch.full((n,), detected)
        d.u = torch.full((n,), CAM_FULL.cx)
        d.v = torch.full((n,), CAM_FULL.cy)
        d.w = torch.full((n,), float(w_px))
        d.h = torch.full((n,), 0.4 * w_px)
        d.conf = torch.full((n,), 0.9 if detected else 0.0)
        d.clipped = torch.full((n,), clipped)
        return d

    def test_pipeline_command_latch_uses_this_frame_box(self):
        sc = bars_scene([(25.0, 25.0, 0.1)], N=2)
        # zero hold (pre-2026-12-02) so the sent command is exactly 0; the engagement conditions are rule-independent
        pcfg = replace(PL.PipelineConfig(), filter_cfg=replace(PL.PipelineConfig().filter_cfg, level="OFF"),
                       planner_cfg=replace(PL.PipelineConfig().planner_cfg, latch_hold="zero"))
        p = torch.tensor([[0.0, 0.0, 1.5], [0.0, 0.0, 1.5]])
        v_des = torch.tensor([[0.4, 0.0, 0.0], [0.4, 0.0, 0.0]])
        w_close = CAM_FULL.fx * 0.191 / 0.45          # camera Z 0.45 m -> centre distance ~0.53 m
        results = {}
        for name, det in (("clean", self._box(2, w_close)), ("clipped", self._box(2, w_close, clipped=True)),
                          ("none", self._box(2, w_close, detected=False))):
            pipe = PL.VNextPipeline(2, pcfg)
            pipe.reset(torch.arange(2), p)
            out = pipe.step(frame_for(sc, p, torch.zeros(2), det=det))
            pipe.modes.mode[:] = PA.FINAL
            pipe.track.x[:, :3] = torch.tensor([[0.53, 0.0, 1.5], [0.53, 0.0, 1.5]])
            pipe.track.active[:] = True
            v_on, _, _ = pipe.command(out, v_des, torch.zeros(2), allow_latch=True)
            results[name] = (pipe.modes.latched.tolist(), float(v_on[:, :2].abs().sum()))
            if name == "clean":
                self.assertTrue(bool((out.r_box_now < 0.6).all()))
                self.assertEqual(float(pipe.prev_cmd_H[0, 0]), 0.0)          # what was sent enters the next obs
                v_off, _, _ = pipe.command(out, v_des, torch.zeros(2), allow_latch=False)
                self.assertTrue(torch.allclose(v_off[:, :2], v_des[:, :2]))
        self.assertEqual(results["clean"], ([True, True], 0.0))
        self.assertEqual(results["clipped"][0], [False, False])                # box at the image edge: no latch
        self.assertEqual(results["none"][0], [False, False])                   # no detection this frame: no latch
        self.assertGreater(results["none"][1], 0.0)

    def test_gt_target_visible_for_judgement(self):
        sc = bars_scene([(2.0, 0.0, 0.15)], target=(4.0, 0.0, 1.5), N=3)
        sc.target_p = torch.tensor([[4.0, 0.0, 1.5], [4.0, 1.5, 1.5], [-3.0, 0.0, 1.5]])
        p = torch.tensor([[0.0, 0.0, 1.5]] * 3)
        q, origin, R = Bn.true_camera(CAM, p, torch.zeros(3, 3), torch.zeros(3))
        vis = Bn.gt_target_visible(CAM_FULL, origin, R, sc.target_p, DE.bar_scene_los(sc, max_range_m=80.0))
        self.assertEqual(vis.tolist(), [False, True, False])     # behind the bar / in view and clear / behind the camera


# ==== observation builder ===========================================================================================
class ObsBuilderTest(unittest.TestCase):
    def test_schema_shapes_and_dtypes(self):
        self.assertEqual(OB.ACTOR_VEC_DIM, 40)                 # 8 mode slots (SCAN, 2026-12-01) + track_vel_H (v2, 2026-12-02)
        self.assertEqual(OB.ACTOR_FLAT_DIM, 2 * 1024 + 1024 + 40)
        self.assertEqual(OB.CRITIC_DIM, 40 + 3 + 3 + 1 + 1024)
        sc = bars_scene([(2.0, 0.5, 0.15), (3.0, -1.0, 0.12)], N=2)
        pipe = PL.VNextPipeline(2)
        p = torch.tensor([[0.0, 0.0, 1.5], [0.5, 0.5, 1.5]])
        pipe.reset(torch.arange(2), p)
        out = pipe.step(frame_for(sc, p, torch.tensor([0.0, 0.7])))
        for key in ("actor_map", "actor_belief", "actor_vec"):
            self.assertEqual(tuple(out.actor[key].shape[1:]), tuple(OB.SCHEMA[key]["shape"]), msg=key)
            self.assertEqual(out.actor[key].dtype, OB.SCHEMA[key]["dtype"])
        flat = OB.pack_actor(out.actor)
        self.assertEqual(tuple(flat.shape), (2, OB.ACTOR_FLAT_DIM))
        back = OB.unpack_actor(flat)
        self.assertTrue(all(torch.equal(back[k], out.actor[k]) for k in back))
        inside = OB.discs_inside_fn(sc.bar_xy, sc.bar_r, sc.bar_h, p[:, 2])
        crit = pipe.critic_state(out, target_p=sc.target_p, target_v=torch.zeros(2, 3), p_true=p,
                                 yaw_true=torch.tensor([0.0, 0.7]), min_clear_m=torch.ones(2), occ_inside_fn=inside)
        self.assertEqual(tuple(crit.shape), (2, OB.CRITIC_DIM))
        self.assertEqual(crit.dtype, OB.SCHEMA["critic"]["dtype"])
        self.assertTrue(torch.isfinite(flat).all() and torch.isfinite(crit).all())
        self.assertTrue(torch.equal(crit[:, :OB.ACTOR_VEC_DIM], out.actor["actor_vec"]))   # actor vec, no map copy

    def _crop_centroid(self, bar_xy, yaw):
        sc = bars_scene([(bar_xy[0], bar_xy[1], 0.15)])
        p = torch.tensor([[0.0, 0.0, 1.5]])
        m = LM.LocalMap(1)
        m.reset(torch.tensor([0]), p)
        q, origin, R, depth, valid, dirs, rng, kind = render_frame(sc, p, torch.tensor([yaw]))
        m.integrate(0.0, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(1, -1), max_range_m=5.0)
        crop = OB.map_crop(m, m.classes(0.0), p, torch.tensor([yaw]))
        occ = crop[0, 0] > 0
        ij = occ.nonzero().float()
        xy = (ij + 0.5) * OB.MAP_CROP_RES_M - 0.5 * OB.MAP_CROP_N * OB.MAP_CROP_RES_M
        return crop, xy.mean(0), int(occ.sum())

    def test_heading_crop_rotation_known_bar(self):
        c0, cen0, n0 = self._crop_centroid((2.0, 0.8), 0.0)
        c1, cen1, n1 = self._crop_centroid((-0.8, 2.0), math.pi / 2)        # same bar in the heading frame
        self.assertGreater(n0, 0)
        self.assertGreater(n1, 0)
        for cen in (cen0, cen1):
            self.assertAlmostEqual(float(cen[0]), 1.9, delta=0.2)          # bar front face ~1.85 m ahead
            self.assertAlmostEqual(float(cen[1]), 0.8, delta=0.2)          # left of the heading (+y_H)
        self.assertLess(float((cen0 - cen1).norm()), 0.15)
        # free in front of the bar (both channels 0), unknown behind the vehicle (outside the FOV)
        i_free, j_free = int((1.0 + 3.2) / 0.2), int((0.0 + 3.2) / 0.2)
        self.assertEqual(c0[0, :, i_free, j_free].tolist(), [0.0, 0.0])
        i_back = int((-2.5 + 3.2) / 0.2)
        self.assertEqual(c0[0, :, i_back, j_free].tolist(), [0.0, 1.0])

    def test_gt_crop_and_belief_crop(self):
        sc = bars_scene([(1.0, -1.0, 0.15)])
        p = torch.tensor([[0.0, 0.0, 1.5]])
        fn = OB.discs_inside_fn(sc.bar_xy, sc.bar_r, sc.bar_h, p[:, 2])
        crop = OB.gt_occupancy_crop(fn, p, torch.tensor([0.0]))
        i, j = int((1.0 + 3.2) / 0.2), int((-1.0 + 3.2) / 0.2)
        self.assertEqual(float(crop[0, i, j]), 1.0)
        self.assertEqual(float(crop.sum()) > 0 and float(crop[0, 16, 16]) == 0.0, True)
        crop90 = OB.gt_occupancy_crop(fn, p, torch.tensor([math.pi / 2]))      # bar now at x_H=-1, y_H=-1
        self.assertEqual(float(crop90[0, int((-1.0 + 3.2) / 0.2), j]), 1.0)
        bel = B.PresenceBelief(1)
        bel.reset(torch.tensor([0]))
        q = OB.belief_crop(bel.prob(), 40, 1.0, 20.0, p, torch.tensor([0.3]))
        self.assertTrue(torch.allclose(q, torch.full_like(q, 0.5), atol=1e-4))   # uniform belief reads 0.5


# ==== GT isolation ==================================================================================================
class _ArmedProxy:
    """Forwards only the allowed attributes; any other attribute (ground truth or undeclared) raises."""

    GT_NAMES = ("target_p", "target_half", "target_v", "scene", "p_true", "q_true", "range_scale", "kind")

    def __init__(self, obj, allowed):
        object.__setattr__(self, "_obj", obj)
        object.__setattr__(self, "_allowed", tuple(allowed))

    def __getattr__(self, name):
        if name in self._allowed:
            return getattr(self._obj, name)
        raise AssertionError("pipeline read a non-deployable attribute: %s" % name)


class GTIsolationTest(unittest.TestCase):
    def test_emulator_boundary_pipeline_reads_only_deployable_fields(self):
        sc = bars_scene([(2.0, 0.5, 0.15), (3.0, -1.0, 0.12)], target=(4.0, 0.2, 1.5), N=2)
        p = torch.tensor([[0.0, 0.0, 1.5], [0.5, 0.5, 1.5]])
        yaw = torch.tensor([0.0, 0.3])
        q, origin, R, *_ = render_frame(sc, p, yaw)
        det = DE.emulate(DE.DetectorConfig(), CAM_FULL, sc.target_p, sc.target_half, origin, R, DE.bar_scene_los(sc),
                         torch.ones(2), generator=torch.Generator().manual_seed(0))
        frame = frame_for(sc, p, yaw, det=det)
        frame.target_p = sc.target_p            # GT riding along on the frame object: must never be read
        frame.scene = sc
        proxy = _ArmedProxy(frame, PL.FRAME_FIELDS)
        proxy_det = _ArmedProxy(det, DE.DETECTOR_FIELDS)
        self.assertTrue(bool(det.detected.any()))           # the detector output is non-trivial here
        plain = PL.VNextPipeline(2)
        armed = PL.VNextPipeline(2)
        for pp in (plain, armed):
            pp.reset(torch.arange(2), p)
        frame_armed = _ArmedProxy(PL.SensorFrame(**{f: getattr(frame, f) for f in PL.FRAME_FIELDS[:-1]},
                                                 det=proxy_det), PL.FRAME_FIELDS)
        out_a = armed.step(frame_armed)                                   # must not raise
        out_p = plain.step(frame)
        self.assertEqual(actor_bytes(out_a), actor_bytes(out_p))
        # positive controls: the proxy is armed
        with self.assertRaises(AssertionError):
            _ = proxy.target_p
        with self.assertRaises(AssertionError):
            _ = frame_armed.scene

        class Leaky(PL.VNextPipeline):
            def _step(self, frm, build_obs):
                _ = frm.target_p
                return super()._step(frm, build_obs)
        leaky = Leaky(2)
        leaky.reset(torch.arange(2), p)
        with self.assertRaises(AssertionError):
            leaky.step(frame_armed)
        # static check: the deployable modules never import the scene / renderer
        for mod in ("pipeline.py", "planner_a.py", "belief.py", "obs_builder.py"):
            src = (ROOT / "motar_vnext" / mod).read_text()
            for bad in ("import scene", "scene as S", "DE.emulate", "S.raycast", "bar_scene_los"):
                self.assertNotIn(bad, src, msg="%s: %s" % (mod, bad))

    def test_t_gt1_hidden_target_moves_do_not_change_actor_bytes(self):
        cfg = Bn.BenchConfig(num_envs=4, seed=3)
        steps = 90
        tr_a = {}
        Bn.run_batch(cfg, filter_level="R4", max_steps=steps, trace=tr_a)
        P = torch.stack(tr_a["p"], 0)                                           # [T, N, 3] true path of run A
        info = {"moved_targets": 0, "moved_bars": 0}

        def hook_b(scene):
            N = scene.num_envs
            start = torch.tensor([[0.0, 0.0, 1.5]]).repeat(N, 1)
            los = DE.bar_scene_los(scene)
            base = scene.target_p.clone()
            moved = torch.zeros(N, dtype=torch.bool)
            for rad in (0.4, 0.8):                       # a new position inside the occluded region, bar-free
                for k in range(8):
                    a = k * math.pi / 4
                    c = base + torch.tensor([rad * math.cos(a), rad * math.sin(a), 0.0])
                    clr = (scene.bar_xy - c[:, None, :2]).norm(dim=-1) - scene.bar_r
                    clr = torch.where(scene.bar_r > 0, clr, torch.full_like(clr, 1e9)).min(-1).values
                    hidden = los(start, c[:, None, :])[:, 0]
                    ok = ~moved & hidden & (clr > 0.6) & (c[:, :2].abs().max(-1).values < 19.0)
                    scene.target_p[ok] = c[ok]
                    moved |= ok
            info["moved_targets"] = int(moved.sum())
            # bars that stay > 21.5 m from run A's whole path (raycast range 20 m) move by 0.5 m
            for e in range(N):
                dpath = (scene.bar_xy[e][:, None, :] - P[:, e, None, :2].transpose(0, 1)).norm(dim=-1).min(-1).values
                far = (dpath > 21.5) & (scene.bar_r[e] > 0)
                scene.bar_xy[e, far, 0] += 0.5
                info["moved_bars"] += int(far.sum())

        tr_b = {}
        Bn.run_batch(cfg, filter_level="R4", max_steps=steps, scene_hook=hook_b, trace=tr_b)
        self.assertGreater(info["moved_targets"], 0)
        self.assertGreater(info["moved_bars"], 0)
        N = cfg.num_envs
        T = min(len(tr_a["actor"]), len(tr_b["actor"]))
        windows = []
        for e in range(N):
            w = T
            for k in range(T):
                if bool(tr_a["det"][k][e] or tr_b["det"][k][e] or tr_a["target_in_depth"][k][e]
                        or tr_b["target_in_depth"][k][e]):
                    w = k
                    break
            windows.append(w)
        compared = 0
        for e in range(N):
            for k in range(windows[e]):
                self.assertEqual(tr_a["actor"][k][e].numpy().tobytes(), tr_b["actor"][k][e].numpy().tobytes(),
                                 msg="env %d step %d" % (e, k))
                compared += 1
        self.assertGreaterEqual(compared, 60, msg="windows %s" % windows)    # non-vacuous

        # positive control 1: a bar moved inside the camera range changes the bytes
        def hook_c(scene):                              # every bar within 6 m of the start moves by 0.3 m
            near = (scene.bar_xy.norm(dim=-1) < 6.0) & (scene.bar_r > 0)
            scene.bar_xy[near] += torch.tensor([0.3, 0.3])
        tr_c = {}
        Bn.run_batch(cfg, filter_level="R4", max_steps=20, scene_hook=hook_c, trace=tr_c)
        diff_c = sum(int(tr_a["actor"][k][e].numpy().tobytes() != tr_c["actor"][k][e].numpy().tobytes())
                     for e in range(N) for k in range(min(20, windows[e])))
        self.assertGreater(diff_c, 0)

        # positive control 2: a perturbed DetectorOutput changes the bytes
        def det_hook(step, det):
            if step == 2:
                det = DE.DetectorOutput(detected=torch.ones_like(det.detected), u=torch.full_like(det.u, 300.0),
                                        v=torch.full_like(det.v, 240.0), w=torch.full_like(det.w, 20.0),
                                        h=torch.full_like(det.h, 8.0), conf=torch.full_like(det.conf, 0.9),
                                        clipped=torch.zeros_like(det.clipped))
            return det
        tr_d = {}
        Bn.run_batch(cfg, filter_level="R4", max_steps=6, det_hook=det_hook, trace=tr_d)
        diff_d = sum(int(tr_a["actor"][k][e].numpy().tobytes() != tr_d["actor"][k][e].numpy().tobytes())
                     for e in range(N) for k in range(min(6, windows[e])))
        self.assertGreater(diff_d, 0)


class PlannerWrapperTest(unittest.TestCase):
    def test_planner_a_wrapper_previous_signature(self):
        N = 2
        sc = bars_scene([(2.5, 0.3, 0.15), (-2.0, 2.0, 0.15)], N=N)
        p = torch.tensor([[0.0, 0.0, 1.5], [0.0, 0.0, 1.5]])
        lmap = LM.LocalMap(N)
        lmap.reset(torch.arange(N), p)
        bel = B.PresenceBelief(N)
        bel.reset(torch.arange(N), exclude_xy=p[:, :2])
        occ = B.OccluderMap2D(N)
        trk = B.CVTrack(N, 0.1)
        plan = PA.PlannerA(N)
        plan.reset(torch.arange(N))
        plan.reach_inflate_m = 0.30                       # forwarded to LocalMotionA
        self.assertEqual(plan.motion.reach_inflate_m, 0.30)
        for k in range(3):
            t = 0.1 * k
            yaw = torch.zeros(N)
            q, origin, R, depth, valid, dirs, rng, kind = render_frame(sc, p, yaw)
            lmap.integrate(t, origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1), max_range_m=5.0)
            occ.update(origin, dirs, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1))
            det = torch.tensor([k == 2, False])
            trk.predict()
            trk.correct(t, torch.tensor([[4.0, 0.0, 1.5], [0.0, 0.0, 0.0]]), torch.full((N,), 0.1), det)
            bel.update(bel.seen_cells(CAM, origin, R, depth, valid, occluder=occ), det, 0.1)
            v, yr = plan.step(t, p, torch.zeros(N, 3), yaw, trk, bel, lmap, CAM.hfov_rad, occluder=occ)
            self.assertEqual(tuple(v.shape), (N, 3))
            self.assertEqual(tuple(yr.shape), (N,))
        self.assertEqual(plan.mode.tolist(), [PA.CONFIRM, PA.SEARCH])   # detection at t = 0.2 for env 0 only


class Stage3InterfaceTest(unittest.TestCase):
    """2026-12-01 (Isaac stage 3): band crop, reset time, time rebase, F-only vs D override reporting."""

    def test_band_crop_takes_exactly_the_layers_of_the_band(self):
        g = torch.Generator().manual_seed(11)
        for voxel in (0.10, 0.20):
            cfg = replace(LM.MapConfig(), voxel_m=voxel, dims=(32 if voxel == 0.2 else 64, 32 if voxel == 0.2 else 64,
                                                                12 if voxel == 0.2 else 24))
            lm = LM.LocalMap(2, cfg)
            p = torch.tensor([[0.13, -0.07, 1.5], [1.02, 0.4, 1.37]])
            lm.reset(torch.arange(2), p)
            cls = torch.randint(0, 5, lm.log_odds.shape, generator=g)
            yaw = torch.tensor([0.3, -2.0])
            crop = OB.map_crop_band(lm, cls, p, yaw)
            self.assertEqual(tuple(crop.shape), (2,) + OB.ACTOR_MAP_SHAPE)
            # brute force from the definition: every layer whose box meets [z - 0.15, z + 0.15]
            xy = OB.heading_points(p[:, :2], yaw, OB.MAP_CROP_N, OB.MAP_CROP_RES_M, OB.MAP_SUB)
            X, Y, Z = cfg.dims
            for e in range(2):
                layers = [k for k in range(-2, Z + 2) if cfg.z0_m + (k + 1) * voxel > float(p[e, 2]) - 0.15 + 1e-9
                          and cfg.z0_m + k * voxel <= float(p[e, 2]) + 0.15 + 1e-9]
                self.assertGreaterEqual(len(layers), 2)
                pts = xy[e].reshape(-1, 2)
                ref_o = torch.zeros(pts.shape[0], dtype=torch.bool)
                ref_u = torch.zeros(pts.shape[0], dtype=torch.bool)
                for k in layers:
                    q = torch.cat([pts, torch.full((pts.shape[0], 1), cfg.z0_m + (k + 0.5) * voxel)], -1)
                    c = PL.query_classes(lm, cls, q[None].expand(2, -1, -1))[e]
                    ref_o |= (c == LM.OCCUPIED) | (c == LM.STALE_OCCUPIED)
                    ref_u |= (c == LM.UNKNOWN) | (c == LM.STALE_FREE)
                n = OB.MAP_CROP_N
                ss = OB.MAP_SUB * OB.MAP_SUB
                self.assertTrue(torch.equal(crop[e, 0].bool(), ref_o.reshape(n, n, ss).any(-1)), voxel)
                self.assertTrue(torch.equal(crop[e, 1].bool(), ref_u.reshape(n, n, ss).any(-1)), voxel)
                self.assertGreater(int(crop[e, 0].sum()), 0)                       # non-vacuous
        # the bench crop stays the default; "band" is selectable; an unknown name is refused
        self.assertEqual(PL.PipelineConfig().actor_map_crop, "bench")
        with self.assertRaises(ValueError):
            PL.VNextPipeline(1, PL.PipelineConfig(actor_map_crop="nope"))
        pb = PL.VNextPipeline(1, PL.PipelineConfig(actor_map_crop="band"))
        sc = bars_scene([(2.0, 0.3, 0.15)])
        p1 = torch.tensor([[0.0, 0.0, 1.5]])
        pb.reset(torch.tensor([0]), p1)
        out = pb.step(frame_for(sc, p1, torch.zeros(1)))
        self.assertTrue(torch.equal(out.actor["actor_map"], OB.map_crop_band(pb.lmap, out.cls, p1, torch.zeros(1))))

    def test_reset_time_and_rebase(self):
        sc = bars_scene([(2.5, 0.4, 0.15), (-1.5, 1.0, 0.12)])
        pc = replace(PA.PlannerConfig(), scan_enable=True)

        def run(t0, rebase):
            pipe = PL.VNextPipeline(1, PL.PipelineConfig(planner_cfg=pc, time_rebase_s=rebase))
            p, yaw = torch.tensor([[0.0, 0.0, 1.5]]), torch.zeros(1)
            pipe.reset(torch.tensor([0]), p, t=t0)
            modes, cmds, tint = [], [], []
            for k in range(60):
                out = pipe.step(frame_for(sc, p, yaw, t=t0 + 0.1 * k), build_obs=False)
                v, yr = pipe.motion_a(out)
                vc, yc, info = pipe.command(out, v, yr)
                yaw = yaw + 0.1 * yc
                modes.append(int(out.mode[0]))
                cmds.append(torch.cat([vc[0], yc]))
                tint.append(out.t)
            return modes, torch.stack(cmds), tint, pipe
        m0, c0, t0i, _ = run(0.0, 600.0)
        t_big = 600.0 * 166667 - 3.0                                               # crosses a rebase boundary
        m1, c1, t1i, pipe1 = run(t_big, 600.0)
        self.assertEqual(m0, m1)                                                   # same behaviour at 1e8 s
        self.assertTrue(torch.allclose(c0, c1, atol=1e-5))
        self.assertLess(max(t1i), 600.0)
        self.assertGreater(pipe1.t_epoch, 0.0)
        self.assertLess(t1i[-1], t1i[0])                                           # the boundary was crossed
        self.assertIn(PA.SEARCH, m0)                                               # the scan ended (non-vacuous)
        # reset(t) starts the mode clock at t
        pipe = PL.VNextPipeline(1, PL.PipelineConfig())
        pipe.reset(torch.tensor([0]), torch.tensor([[0.0, 0.0, 1.5]]), t=12.5)
        self.assertAlmostEqual(float(pipe.modes.mode_since[0]), 12.5, places=4)
        # positive control: float32 absolute times at 1e8 s cannot time CONFIRM's 0.5 s
        mm = PA.ModeMachine(1, PA.PlannerConfig())
        mm.reset(torch.tensor([0]), t=1e8)
        bel = B.PresenceBelief(1)
        bel.reset(torch.arange(1))
        modes = []
        for k in range(20):
            mm.update(1e8 + 0.1 * k, det_now=torch.tensor([k == 0]), clipped=torch.zeros(1, dtype=torch.bool),
                      track_active=torch.ones(1, dtype=torch.bool), track_p=torch.zeros(1, 3), track_v=torch.zeros(1, 3),
                      p_est=torch.zeros(1, 3), belief=bel)
            modes.append(int(mm.mode[0]))
        self.assertEqual(modes[6], PA.CONFIRM)                                     # should be SEARCH after 0.5 s

    def test_command_reports_f_and_d_parts(self):
        from motar_vnext import safety_filter as SF
        sc = bars_scene([(1.2, 0.0, 0.15)])
        p = torch.tensor([[0.0, 0.0, 1.5]])
        cfg = PL.PipelineConfig(planner_cfg=replace(PA.PlannerConfig(), scan_enable=True, recover_enable=True),
                                filter_cfg=SF.FilterConfig(level="R6"))
        pipe = PL.VNextPipeline(1, cfg)
        pipe.reset(torch.tensor([0]), p)
        out = pipe.step(frame_for(sc, p, torch.zeros(1)), build_obs=False)
        req = torch.tensor([[0.0, -0.8, 0.0]])
        _, _, info = pipe.command(out, req, torch.zeros(1), allow_latch=False)
        self.assertTrue(bool(info["d_scan"][0]))                                   # D changed it ...
        self.assertFalse(bool(info["f_intervened"][0]))                            # ... F did not
        self.assertTrue(torch.allclose(info["u_f_in"], info["u_f_out"]))           # F-only penalty input: zero
        pipe.modes._set(torch.tensor([True]), PA.SEARCH, 0.1)
        for _ in range(3):
            out = pipe.step(frame_for(sc, p, torch.zeros(1), t=0.1), build_obs=False)
        v = torch.tensor([[1.5, 0.0, 0.0]])
        _, _, info = pipe.command(out, v, torch.zeros(1), allow_latch=False)
        self.assertFalse(bool(info["d_scan"][0]))
        # a fast request toward the bar 1 m ahead at speed is changed by F (positive control)
        out.v_est = torch.tensor([[1.5, 0.0, 0.0]])
        _, _, info = pipe.command(out, v, torch.zeros(1), allow_latch=False)
        self.assertTrue(bool(info["f_intervened"][0]))
        self.assertGreater(float((info["u_f_in"] - info["u_f_out"]).norm()), 0.1)
        self.assertAlmostEqual(float((info["u_f_in"] - info["u_f_out"])[0, :2].norm()),
                               float(info["intervention_mps"][0]), places=5)
        # RECOVER / HOLD: reported always; enforced on any requester only with enforce_recover_hold
        for enforce in (False, True):              # F off here: only D's part is under test
            pp = PL.VNextPipeline(1, replace(cfg, enforce_recover_hold=enforce,
                                             filter_cfg=SF.FilterConfig(level="OFF")))
            pp.reset(torch.tensor([0]), p)
            o = pp.step(frame_for(sc, p, torch.zeros(1)), build_obs=False)
            pp.modes._set(torch.tensor([True]), PA.HOLD, 0.0)
            vc, yc, info = pp.command(o, torch.tensor([[0.0, -0.5, 0.0]]), torch.tensor([0.4]), allow_latch=False)
            self.assertTrue(bool(info["d_recover_hold"][0]))
            self.assertEqual(bool(info["d_enforced"][0]), enforce)
            self.assertEqual(float(vc[0, :2].norm()) == 0.0, enforce)              # HOLD: zero only when enforced

    def test_bench_filter_penalty_counts_f_only(self):
        res = {}
        for f_only in (True, False):
            cfg = Bn.BenchConfig(num_envs=2, seed=4, behaviour="reckless", reward_filter_f_only=f_only)
            cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, scan_enable=True))
            res[f_only] = Bn.run_batch(cfg, filter_level="OFF", max_steps=30)       # 30 steps: inside the scan
        self.assertEqual(float(res[True]["terms"]["filter"].abs().sum()), 0.0)     # the scan is D, not F
        self.assertLess(float(res[False]["terms"]["filter"].sum()), -0.1)          # legacy input counted it


class BenchSmokeTest(unittest.TestCase):
    def test_bench_runs_planner_and_critic(self):
        cfg = Bn.BenchConfig(num_envs=2, seed=1, compute_critic=True)
        tr = {}
        res = Bn.run_batch(cfg, filter_level="R4", max_steps=12, trace=tr)
        sm = Bn.summarise(res)
        self.assertEqual(sm["n"], 2)
        self.assertEqual(len(tr["target_visible"]), 12)                      # GT visibility reaches the judgement
        self.assertEqual(tr["target_visible"][0].dtype, torch.bool)
        self.assertEqual(tuple(res["critic_last"].shape), (2, OB.CRITIC_DIM))
        res2 = Bn.run_batch(cfg, filter_level="R4", max_steps=12)
        self.assertTrue(torch.equal(res["return"], res2["return"]))          # reproducible


class PlannerFinalStopV4Test(unittest.TestCase):
    """v4 FINAL stop law and STOP-HOLD trigger (user-approved runtime correction, 2026-12-01). Positive and negative
    controls: unit shape, the user's rule (detection this frame, box not clipped, predicted stop within d*), and the
    closing distance on the speed-response model fitted from the Isaac ordering run2 logs (dead time delay+1 steps,
    two lags alpha 0.35 / 0.5 per 0.1 s), where the legacy law and trigger reach contact and the v4 ones do not."""

    V4 = dict(stop_hold_rule="response", final_hold_target_m=None)

    def test_law_and_trigger_shape(self):
        cfg = replace(PA.PlannerConfig(), **self.V4)
        self.assertEqual((cfg.final_law, cfg.stop_hold_rule), ("hold", "response"))
        self.assertEqual(cfg.latency_s, 0.2)                        # the actor-observation t_lat is unchanged
        d = torch.tensor([3.0, 1.0, 0.62, 0.55])
        vc = torch.tensor([0.5, 0.4, 0.0, 0.0])
        c = PA.final_hold_speed(d, vc, cfg)
        self.assertAlmostEqual(float(c[0]), cfg.final_vmax)
        e1 = 1.0 - 0.60 - 0.4 * cfg.final_look_ahead_s
        self.assertAlmostEqual(float(c[1]), min(cfg.final_vmax, cfg.final_kp * e1, math.sqrt(2 * cfg.final_a_brake * e1)),
                               places=6)
        self.assertAlmostEqual(float(c[2]), cfg.final_kp * 0.02, places=6)
        self.assertAlmostEqual(float(c[3]), -cfg.final_kp * 0.05, places=6)      # inside d*: back away
        v = torch.tensor([0.5])
        self.assertAlmostEqual(float(PA.stop_travel(v, cfg)), 0.5 * (0.4 + 0.5 / 3.0), places=6)
        self.assertAlmostEqual(float(PA.stop_travel(v, replace(cfg, stop_hold_rule="legacy"))), 0.1, places=6)
        with self.assertRaises(ValueError):
            PA.stop_travel(v, replace(cfg, stop_hold_rule="nope"))

    def _latch(self, cfg, r, v, det=True, clipped=False):
        m = PA.ModeMachine(1, cfg)
        m.mode[:] = PA.FINAL
        p = torch.zeros(1, 3)
        track = torch.tensor([[r, 0.0, 0.0]])
        v_out, _ = m.stop_hold(torch.tensor([[v, 0.0, 0.0]]), torch.zeros(1), p_est=p, v_est=torch.tensor([[v, 0.0, 0.0]]),
                               yaw=torch.zeros(1), track_p=track, det_now=torch.tensor([det]),
                               clipped=torch.tensor([clipped]), r_now=torch.tensor([r]))
        return bool(m.latched[0]), float(v_out[0, 0])

    def test_trigger_keeps_the_users_rule(self):
        cfg = replace(PA.PlannerConfig(), **self.V4)
        self.assertEqual(self._latch(cfg, 0.85, 0.5), (True, 0.0))      # predicted stop 0.567 <= 0.60: hold (positive)
        self.assertFalse(self._latch(cfg, 0.95, 0.5)[0])                # predicted stop 0.667 > 0.60: no hold
        self.assertFalse(self._latch(replace(cfg, stop_hold_rule="legacy"), 0.85, 0.5)[0])   # legacy: 0.75 > d*
        self.assertFalse(self._latch(cfg, 0.85, 0.5, det=False)[0])     # no detection this frame: never
        self.assertFalse(self._latch(cfg, 0.85, 0.5, clipped=True)[0])  # clipped box: never
        self.assertFalse(self._latch(replace(cfg, stop_hold_latch=False), 0.5, 0.0)[0])

    @staticmethod
    def _model(cfg, n=200, seed=3):
        """1D FINAL closing on the fitted Isaac response (perfect estimates), planner law + trigger. Returns min d."""
        g = torch.Generator().manual_seed(seed)
        d = 1.5 + torch.rand(n, generator=g) * 1.1
        dead = torch.randint(1, 3, (n,), generator=g) + 1
        a1 = 0.35 * (0.7 + 0.6 * torch.rand(n, generator=g))
        a2 = 0.5 * (0.7 + 0.6 * torch.rand(n, generator=g))
        hist = torch.zeros(n, 6)
        x = torch.zeros(n)
        v = torch.zeros(n)
        vprev = torch.zeros(n)
        latched = torch.zeros(n, dtype=torch.bool)
        dmin = d.clone()
        for _ in range(250):
            if cfg.final_law == "hold":
                c = PA.final_hold_speed(d, v, cfg)
            else:
                de = d - vprev * cfg.latency_s
                c = torch.sqrt((cfg.final_v_term ** 2 + 2 * cfg.final_a_f * (de - 0.60)).clamp(min=0.0)).clamp(
                    max=cfg.final_vmax)
                c = torch.where(de <= 0.60, torch.zeros_like(c), c)
                vprev = c
            latched = latched | (d - PA.stop_travel(v.clamp(min=0.0), cfg) <= cfg.final_r_end_m)
            c = torch.where(latched, torch.zeros_like(c), c)
            hist = torch.roll(hist, 1, 1)
            hist[:, 0] = c
            x = x + a1 * (hist[torch.arange(n), dead] - x)
            v = v + a2 * (x - v)
            d = d - v * 0.1
            dmin = torch.minimum(dmin, d)
        return dmin

    def test_closing_distance_on_the_fitted_response(self):
        new = self._model(replace(PA.PlannerConfig(), **self.V4))
        old = self._model(replace(PA.PlannerConfig(), final_law="legacy", stop_hold_rule="legacy"))
        self.assertGreater(float(new.min()), 0.55)                   # v4: rests near d*, far from 0.40 m
        self.assertLess(float((new - 0.60).abs().median()), 0.05)
        self.assertGreater(int((old <= 0.40).sum()), 0)               # negative control: legacy reaches contact
        self.assertLess(float(old.median()), 0.50)

    def test_act_needs_velocity_in_final(self):
        cfg = PA.PlannerConfig()
        lm = PA.LocalMotionA(1, cfg)
        sg = PA.SubGoal(xy=torch.zeros(1, 2), heading=torch.zeros(1), v_search=torch.zeros(1, 3))
        args = (torch.tensor([PA.FINAL]), torch.zeros(1, 3), torch.zeros(1), torch.tensor([[1.0, 0.0, 0.0]]),
                torch.zeros(1, 3), sg)
        with self.assertRaises(ValueError):
            lm.act(*args)
        v_des, _ = lm.act(*args, v=torch.zeros(1, 3))
        self.assertGreater(float(v_des[0, 0]), 0.0)                 # closes toward the target from 1 m
        v_des, _ = lm.act(*args, v=torch.tensor([[1.0, 0.0, 0.0]]))  # fast closing: brake / back off
        self.assertLess(float(v_des[0, 0]), 0.0)


class PlannerFinalStopSettleTest(unittest.TestCase):
    """v5 STOP-HOLD trigger 'settle' (user-approved 2026-12-01 after the v4 DEV run): the hold law approaches toward
    final_hold_target_m (0.57 m); the latch only confirms arrival (r_now <= d* and v_close <= latch_v_settle, target
    visible, box not clipped). Closed-loop check on the fitted Isaac response WITH the detector's multiplicative range
    factor (0.84-1.16): every episode must end inside SUCCESS (0.40 < true d <= 0.70); negative control: the v4
    'response' trigger stops early (true d > 0.70) for low range factors under the same model."""

    def test_defaults_and_trigger(self):
        cfg = PA.PlannerConfig()
        self.assertEqual((cfg.stop_hold_rule, cfg.final_hold_target_m, cfg.latch_v_settle, cfg.final_r_end_m),
                         ("settle", 0.57, 0.10, 0.60))
        lt = PlannerFinalStopV4Test._latch
        lat, v_held = lt(None, cfg, 0.58, 0.05)                         # arrived and settled: hold (positive)
        self.assertTrue(lat)                                             # held command (hovering track, 'match'): the
        self.assertAlmostEqual(v_held, float(PA.final_hold_speed(torch.tensor([0.58]), torch.tensor([0.05]), cfg)[0]),
                               places=6)                                 # hold law's correction toward 0.57 m
        self.assertFalse(lt(None, cfg, 0.58, 0.30)[0])                # inside d* but still closing: no hold yet
        self.assertFalse(lt(None, cfg, 0.85, 0.50)[0])                # v4 would latch here (predicted stop 0.567)
        self.assertFalse(lt(None, cfg, 0.65, 0.0)[0])                 # outside d*: never
        self.assertFalse(lt(None, cfg, 0.58, 0.05, det=False)[0])     # no detection this frame: never
        self.assertFalse(lt(None, cfg, 0.58, 0.05, clipped=True)[0])  # clipped box: never
        self.assertAlmostEqual(float(PA.final_hold_speed(torch.tensor([0.57]), torch.tensor([0.0]), cfg)[0]), 0.0)

    @staticmethod
    def _model(cfg, n=400, seed=5):
        """1D FINAL closing on the fitted Isaac response; the planner sees d_est = scale x d_true (scale ~ U[0.84,
        1.16], the detector range factor) for both the hold law and the latch. Returns (true terminal d, true min d,
        latched, scale)."""
        g = torch.Generator().manual_seed(seed)
        d = 1.5 + torch.rand(n, generator=g) * 1.1
        scale = 0.84 + 0.32 * torch.rand(n, generator=g)
        dead = torch.randint(1, 3, (n,), generator=g) + 1
        a1 = 0.35 * (0.7 + 0.6 * torch.rand(n, generator=g))
        a2 = 0.5 * (0.7 + 0.6 * torch.rand(n, generator=g))
        hist = torch.zeros(n, 6)
        x = torch.zeros(n)
        v = torch.zeros(n)
        latched = torch.zeros(n, dtype=torch.bool)
        dmin = d.clone()
        for _ in range(400):
            de = d * scale
            ve = v * scale
            c = PA.final_hold_speed(de, ve, cfg)
            trig = de - PA.stop_travel(ve.clamp(min=0.0), cfg) <= cfg.final_r_end_m
            if cfg.stop_hold_rule == "settle":
                trig = trig & (ve.clamp(min=0.0) <= cfg.latch_v_settle)
            latched = latched | trig
            c = torch.where(latched, torch.zeros_like(c), c)
            hist = torch.roll(hist, 1, 1)
            hist[:, 0] = c
            x = x + a1 * (hist[torch.arange(n), dead] - x)
            v = v + a2 * (x - v)
            d = d - v * 0.1
            dmin = torch.minimum(dmin, d)
        return d, dmin, latched, scale

    def test_success_band_under_range_factor(self):
        d, dmin, lat, scale = self._model(PA.PlannerConfig())
        self.assertTrue(bool(lat.all()))                              # every episode latches (no timeout)
        self.assertGreater(float(dmin.min()), 0.40)                   # never contact
        self.assertLessEqual(float(d.max()), 0.70)                    # never an early stop (SAFE_MISS)
        d4, _, lat4, scale4 = self._model(replace(PA.PlannerConfig(), stop_hold_rule="response",
                                                  final_hold_target_m=None))
        self.assertGreater(int((d4 > 0.70).sum()), 0)                 # negative control: v4 stops early


if __name__ == "__main__":
    unittest.main()
