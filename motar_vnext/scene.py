"""Analytic batched scene for module benches: vertical bars (cylinders), floor, optional ceiling, one target drone (box).

Why a separate analytic scene: the module evaluations of the spec (section 15: map accuracy, unknown handling, memory
retention, ego-motion sensitivity, filter ladder) need exact ground truth and many parallel environments. Vertical bars
have a closed-form ray intersection, so depth images and GT occupancy come from the same geometry with no renderer
approximation. The S3-W simulator instead upsamples a 40x24 raycast bilinearly (evidence/03 S1). This scene is a
measurement tool for modules. It does not replace Isaac Gym (training dynamics) or Gazebo (the user's validation
reference).

All distances are exact difference norms, never torch.cdist (AGENTS.md TF32 pitfall).
"""
from __future__ import annotations

from dataclasses import dataclass

import torch

HIT_NONE, HIT_FLOOR, HIT_CEILING, HIT_BAR, HIT_TARGET = -1, 0, 1, 2, 3


@dataclass
class BarScene:
    """Batched scene. N environments, K bars each (inactive bars have radius 0)."""

    bar_xy: torch.Tensor          # [N, K, 2] m, O
    bar_r: torch.Tensor           # [N, K] m (0 = inactive)
    bar_h: torch.Tensor           # [N, K] m (bars stand on z = 0)
    target_p: torch.Tensor        # [N, 3] m, O, centre of the target drone box
    target_half: torch.Tensor     # [N, 3] m, half extents (axis-aligned)
    floor: bool = True
    ceiling_z: float | None = None
    target_q: torch.Tensor | None = None
    target_quad: bool = False

    @property
    def num_envs(self) -> int:
        return self.bar_xy.shape[0]

    def to(self, device):
        return BarScene(self.bar_xy.to(device), self.bar_r.to(device), self.bar_h.to(device), self.target_p.to(device),
                        self.target_half.to(device), self.floor, self.ceiling_z,
                        None if self.target_q is None else self.target_q.to(device), self.target_quad)


def random_bar_scene(num_envs: int, num_bars: int, arena_half: float = 20.0, r_range=(0.10, 0.15),
                     height: float = 3.0, target_alt: float = 1.5, clear_xy=None, clear_radius: float = 1.0,
                     generator: torch.Generator | None = None, device=None) -> BarScene:
    """Uniform random bar layout in [-arena_half, arena_half]^2. Bars whose centre lies within clear_radius (+ r) of any
    point in clear_xy [N, M, 2] are moved to a far inactive position (radius 0), so starts and targets are not inside
    bars. Bar radii 0.10-0.15 m = the bars_h3_thin pool's 0.20-0.30 m footprints (IMPLEMENTED in the S3-W line)."""
    g = generator
    xy = (torch.rand(num_envs, num_bars, 2, generator=g, device=device) * 2 - 1) * arena_half
    r = r_range[0] + torch.rand(num_envs, num_bars, generator=g, device=device) * (r_range[1] - r_range[0])
    if clear_xy is not None:
        d = (xy[:, :, None, :] - clear_xy[:, None, :, :].to(xy)).norm(dim=-1)        # exact norms
        bad = (d < (clear_radius + r[:, :, None])).any(-1)
        r = torch.where(bad, torch.zeros_like(r), r)
    h = torch.full_like(r, height)
    tp = torch.zeros(num_envs, 3, device=device)
    tp[:, 2] = target_alt
    half = torch.tensor([0.10, 0.10, 0.04], device=device).expand(num_envs, 3).clone()  # ~0.2 m frontal (MEASURED 0.165-0.222)
    return BarScene(xy, r, h, tp, half)


def _nearest_bars(scene: BarScene, origin: torch.Tensor, k: int):
    """Indices of the k nearest active bars to each origin (exact xy norms)."""
    d = (scene.bar_xy - origin[:, None, :2]).norm(dim=-1) - scene.bar_r
    d = torch.where(scene.bar_r > 0, d, torch.full_like(d, float("inf")))
    k = min(k, d.shape[1])
    return torch.topk(d, k, dim=1, largest=False).indices                          # [N, k]


def raycast(scene: BarScene, origin: torch.Tensor, dirs: torch.Tensor, max_range: float, k_near: int = 96,
            chunk: int = 4096):
    """Ray casting against the scene.

    origin [N, 3], dirs [N, P, 3] unit vectors in O. Returns range [N, P] (inf = no hit within max_range),
    hit_kind [N, P] (HIT_*), bar_id [N, P] (-1 unless HIT_BAR). Only the k_near nearest bars are tested; callers that
    need exactness beyond max_range must raise k_near (the bench checks the k-th bar's distance)."""
    N, P, _ = dirs.shape
    dev = dirs.device
    idx = _nearest_bars(scene, origin, k_near)                                     # [N, k]
    bxy = torch.gather(scene.bar_xy, 1, idx[..., None].expand(-1, -1, 2))          # [N, k, 2]
    br = torch.gather(scene.bar_r, 1, idx)
    bh = torch.gather(scene.bar_h, 1, idx)
    rng = torch.full((N, P), float("inf"), device=dev)
    kind = torch.full((N, P), HIT_NONE, dtype=torch.long, device=dev)
    bar_id = torch.full((N, P), -1, dtype=torch.long, device=dev)
    o = origin
    for s in range(0, P, chunk):
        d = dirs[:, s:s + chunk]                                                   # [N, p, 3]
        p = d.shape[1]
        best = torch.full((N, p), float("inf"), device=dev)
        bkind = torch.full((N, p), HIT_NONE, dtype=torch.long, device=dev)
        bid = torch.full((N, p), -1, dtype=torch.long, device=dev)
        # cylinders: |o_xy + t d_xy - c|^2 = r^2, entry root, z within [0, h]
        oc = o[:, None, :2] - bxy                                                  # [N, k, 2]
        dxy = d[..., :2]                                                           # [N, p, 2]
        a = (dxy * dxy).sum(-1)[:, :, None]                                        # [N, p, 1]
        b = 2.0 * torch.einsum("npi,nki->npk", dxy, oc)                            # [N, p, k]
        c = ((oc * oc).sum(-1) - br * br)[:, None, :]                              # [N, 1, k]
        disc = b * b - 4 * a * c
        ok = (disc >= 0) & (a > 1e-12) & (br[:, None, :] > 0)
        sq = torch.sqrt(disc.clamp(min=0))
        t0 = (-b - sq) / (2 * a.clamp(min=1e-12))
        t1 = (-b + sq) / (2 * a.clamp(min=1e-12))
        t = torch.where(t0 > 1e-6, t0, t1)                                         # inside a bar -> exit root
        z = o[:, None, None, 2] + t * d[..., 2:3]
        ok = ok & (t > 1e-6) & (z >= 0) & (z <= bh[:, None, :])
        t = torch.where(ok, t, torch.full_like(t, float("inf")))
        tmin, targ = t.min(-1)
        hit = torch.isfinite(tmin)
        best = torch.where(hit, tmin, best)
        bkind = torch.where(hit, torch.full_like(bkind, HIT_BAR), bkind)
        bid = torch.where(hit, torch.gather(idx, 1, targ), bid)
        # floor z = 0
        if scene.floor:
            tf = -o[:, None, 2] / d[..., 2].clamp(max=-1e-9)
            okf = (d[..., 2] < -1e-9) & (tf > 0) & (tf < best)
            best = torch.where(okf, tf, best)
            bkind = torch.where(okf, torch.full_like(bkind, HIT_FLOOR), bkind)
            bid = torch.where(okf, torch.full_like(bid, -1), bid)
        if scene.ceiling_z is not None:
            tc = (scene.ceiling_z - o[:, None, 2]) / d[..., 2].clamp(min=1e-9)
            okc = (d[..., 2] > 1e-9) & (tc > 0) & (tc < best)
            best = torch.where(okc, tc, best)
            bkind = torch.where(okc, torch.full_like(bkind, HIT_CEILING), bkind)
            bid = torch.where(okc, torch.full_like(bid, -1), bid)
        # target box (slab method)
        lo = (scene.target_p - scene.target_half)[:, None, :]
        hi = (scene.target_p + scene.target_half)[:, None, :]
        inv = 1.0 / torch.where(d.abs() < 1e-12, torch.full_like(d, 1e-12), d)
        ta = (lo - o[:, None, :]) * inv
        tb = (hi - o[:, None, :]) * inv
        tnear = torch.minimum(ta, tb).max(-1).values
        tfar = torch.maximum(ta, tb).min(-1).values
        okt = (tfar >= tnear) & (tfar > 1e-6) & (tnear < best)
        tt = torch.where(tnear > 1e-6, tnear, tfar)
        if scene.target_quad:
            from motar_vnext.realism import quad_range
            q = scene.target_q
            if q is None:
                q = torch.zeros(N,4,device=dev); q[:,3] = 1
            tt = quad_range(o, d, scene.target_p, q, scene.target_half)
            okt = torch.isfinite(tt)
        okt = okt & (tt < best)
        best = torch.where(okt, tt, best)
        bkind = torch.where(okt, torch.full_like(bkind, HIT_TARGET), bkind)
        bid = torch.where(okt, torch.full_like(bid, -1), bid)
        far = best > max_range
        best = torch.where(far, torch.full_like(best, float("inf")), best)
        bkind = torch.where(far, torch.full_like(bkind, HIT_NONE), bkind)
        bid = torch.where(far, torch.full_like(bid, -1), bid)
        rng[:, s:s + p], kind[:, s:s + p], bar_id[:, s:s + p] = best, bkind, bid
    return rng, kind, bar_id


def nearest_surface_distance(scene: BarScene, points: torch.Tensor, k_near: int = 32) -> torch.Tensor:
    """Exact distance [N, M] from points [N, M, 3] to the nearest bar surface (xy distance minus radius, within the
    bar height; above a bar the 3-D distance to its top disc rim is approximated by the xy/z combination), the floor
    (z) and the ceiling. Ground truth for collision and filter-oracle checks."""
    N, M, _ = points.shape
    centre = points.mean(1)
    idx = _nearest_bars(scene, centre, k_near)
    bxy = torch.gather(scene.bar_xy, 1, idx[..., None].expand(-1, -1, 2))
    br = torch.gather(scene.bar_r, 1, idx)
    bh = torch.gather(scene.bar_h, 1, idx)
    dxy = (points[:, :, None, :2] - bxy[:, None, :, :]).norm(dim=-1) - br[:, None, :]       # [N, M, k]
    above = (points[..., 2:3] - bh[:, None, :]).clamp(min=0)
    d = torch.sqrt(dxy.clamp(min=0) ** 2 + above ** 2)
    d = torch.where((dxy < 0) & (above == 0), dxy, d)                                         # inside: negative
    d = torch.where(br[:, None, :] > 0, d, torch.full_like(d, float("inf"))).min(-1).values
    if scene.floor:
        d = torch.minimum(d, points[..., 2])
    if scene.ceiling_z is not None:
        d = torch.minimum(d, scene.ceiling_z - points[..., 2])
    return d


def exact_surface_distance(scene,points,cap_m=.3,chunk=512):
    """Capped exact distance with a conservative query-box exclusion certificate.

    A bar excluded here is farther than cap from the bounding box of ALL query
    points; it cannot intersect any candidate. No fixed nearest-neighbour count.
    """
    n,m,_=points.shape
    if scene.bar_r.shape[1]==0:
        d=torch.full_like(points[...,0],float(cap_m))
        if scene.floor: d=torch.minimum(d,points[...,2])
        if scene.ceiling_z is not None: d=torch.minimum(d,scene.ceiling_z-points[...,2])
        return d.clamp(max=cap_m)
    lo,hi=points[...,:2].amin(1),points[...,:2].amax(1)
    centre,half=(lo+hi)*.5,(hi-lo)*.5
    gap=((scene.bar_xy-centre[:,None]).abs()-half[:,None]).clamp(min=0).norm(dim=-1)-scene.bar_r
    keep=(gap<=cap_m)&(scene.bar_r>0)
    k=max(1,int(keep.sum(-1).max()))
    idx=keep.int().topk(min(k,scene.bar_r.shape[1]),dim=1).indices
    xy=scene.bar_xy.gather(1,idx[...,None].expand(-1,-1,2))
    rr=scene.bar_r.gather(1,idx); hh=scene.bar_h.gather(1,idx); active=keep.gather(1,idx)
    result=[]
    for i in range(0,m,chunk):
        pt=points[:,i:i+chunk]
        dxy=(pt[:,:,None,:2]-xy[:,None]).norm(dim=-1)-rr[:,None]
        above=(pt[...,2:3]-hh[:,None]).clamp(min=0)
        d=torch.sqrt(dxy.clamp(min=0).square()+above.square())
        d=torch.where((dxy<0)&(above==0),dxy,d)
        d=torch.where(active[:,None],d,torch.full_like(d,float(cap_m))).amin(-1)
        if scene.floor: d=torch.minimum(d,pt[...,2])
        if scene.ceiling_z is not None: d=torch.minimum(d,scene.ceiling_z-pt[...,2])
        result.append(d.clamp(max=cap_m))
    return torch.cat(result,1)
