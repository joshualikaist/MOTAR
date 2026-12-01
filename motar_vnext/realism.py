"""Simulation-only outdoor priors. No semantic information is sent to the pipeline.

Widths are measured; primitive thickness, wobble frequencies, sky distribution and
obstacle motion are explicit modelling priors, not calibrated flight dynamics.
"""
import math
import torch
from motar_vnext import geometry as G


def rotate(q, v, inverse=False):
    q = q / q.norm(dim=-1, keepdim=True).clamp(min=1e-12)
    xyz = -q[..., :3] if inverse else q[..., :3]
    xyz, v = torch.broadcast_tensors(xyz, v)
    t = 2 * torch.cross(xyz, v, dim=-1)
    return v + q[..., 3:4] * t + torch.cross(xyz, t, dim=-1)


def target_attitude(v, acc, t, phase, wobble_deg=5.0):
    yaw = torch.atan2(v[:, 1], v[:, 0])
    ah = G.world_to_heading(acc, yaw)
    amp = math.radians(wobble_deg)
    wobble = torch.stack([torch.sin(2*math.pi*.7*t+phase[:,0]),torch.sin(2*math.pi*.9*t+phase[:,1])],-1)
    wobble = wobble/wobble.norm(dim=-1,keepdim=True).clamp(min=1)*amp
    roll = -torch.atan2(ah[:,1],torch.full_like(yaw,9.81))+wobble[:,0]
    pitch = torch.atan2(ah[:,0],torch.full_like(yaw,9.81))+wobble[:,1]
    return G.quat_from_euler(roll, pitch, yaw)


def quad_range(origin, dirs, centre, q, half):
    """Exact union of thin body, two diagonal arms and four motor/prop boxes.

    Empty gaps see the scene behind the drone; there is no solid bounding box.
    Prop discs are thin square supports (prior), not a mesh of spinning blades.
    """
    ro = rotate(q, origin - centre, inverse=True)
    rd = rotate(q[:, None], dirs, inverse=True)
    width = 2 * half[:, 0]
    best = torch.full(dirs.shape[:2], float('inf'), device=dirs.device, dtype=dirs.dtype)
    # Relative centres / half sizes in units of frontal width.
    parts = [(0, 0, 0, .16, .12, .08, 0),
             (0, 0, 0, .48, .025, .025, math.pi/4),
             (0, 0, 0, .48, .025, .025, -math.pi/4)]
    parts += [(x*.32, y*.32, .04, .18, .18, .015, 0) for x in (-1, 1) for y in (-1, 1)]
    for x,y,z,hx,hy,hz,ang in parts:
        c, s = math.cos(ang), math.sin(ang)
        rel = ro - width[:, None] * torch.tensor([x,y,z], device=ro.device, dtype=ro.dtype)
        o = torch.stack([c*rel[:,0]+s*rel[:,1], -s*rel[:,0]+c*rel[:,1], rel[:,2]], -1)[:, None]
        d = torch.stack([c*rd[...,0]+s*rd[...,1], -s*rd[...,0]+c*rd[...,1], rd[...,2]], -1)
        h = width[:,None,None] * torch.tensor([hx,hy,hz], device=ro.device, dtype=ro.dtype)
        parallel = d.abs() < 1e-12
        safe_d = torch.where(parallel, torch.ones_like(d), d)
        a, b = (-h-o)/safe_d, (h-o)/safe_d
        lo = torch.where(parallel, torch.full_like(a, -float('inf')), torch.minimum(a,b)).amax(-1)
        hi = torch.where(parallel, torch.full_like(b, float('inf')), torch.maximum(a,b)).amin(-1)
        miss = (parallel & (o.abs() > h)).any(-1)
        entry = torch.where(lo > 1e-6, lo, hi)
        best = torch.minimum(best, torch.where(~miss & (hi >= lo) & (entry > 1e-6), entry, torch.full_like(entry, float('inf'))))
    return best


def sky_false_ranges(rng, sky, generator, probability=.027):
    """2.7% ray prior, motivated by field bin counts, NOT a calibrated pixel rate.

    Draws are fixed in number. Only no-hit upward rays may acquire a false near
    return; real surfaces retain their nearest depth. Range prior U[.5, 5] m.
    """
    if not 0 <= probability <= 1:
        raise ValueError('sky false-depth probability outside [0,1]')
    u = torch.rand(rng.shape, generator=generator, device=rng.device)
    r = .5 + 4.5 * torch.rand(rng.shape, generator=generator, device=rng.device)
    return torch.where(sky & (u < probability), r, rng)


class MovingObstacles:
    """Analytic moving AABBs, visible and collision-tested, separate from static bars.

    Sinusoidal paths stay inside fixed swept boxes. Target routing uses those
    swept boxes, so cooperative targets cannot hit a moving obstacle. Priors:
    0.3m half width, 0.6m amplitude, 0.25rad/s (max 0.15m/s).
    """
    def __init__(self, n, count, lo, hi, generator, device):
        self.count = count
        u = torch.rand(n, count, 2, generator=generator, device=device)
        self.centre = lo[:,None,:] + 2 + u * (hi-lo-4)[:,None,:]
        self.phase = torch.rand(n,count, generator=generator, device=device) * 2*math.pi
        self.half = torch.full_like(self.centre, .3)

    def xy(self, t):
        off = torch.zeros_like(self.centre)
        off[...,0] = .6 * torch.sin(.25*t + self.phase)
        return self.centre + off

    def boxes(self, t, altitude=1.5):
        xy = self.xy(t)
        z = torch.full_like(xy[...,:1], altitude)
        p = torch.cat([xy,z], -1)
        h = torch.cat([self.half, torch.full_like(z,1.5)], -1)
        return p-h, p+h

    def route_geometry(self):
        h = self.half.clone()
        h[...,0] += .6
        return self.centre, h


def swept_cylinder_clearance(p0,p1,c0,c1,radius,dt):
    """Relative swept centre segment; sine/chord deviation bounded by a dt²/8."""
    rel=p0[:,None,:2]-c0
    dv=(p1-p0)[:,None,:2]-(c1-c0)
    u=(-(rel*dv).sum(-1)/dv.square().sum(-1).clamp(min=1e-12)).clamp(0,1)
    return (rel+u[...,None]*dv).norm(dim=-1)-radius-.6*.25**2*dt**2/8
