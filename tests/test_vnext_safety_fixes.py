"""Opt-in safety-filter fixes of 2026-12-05 (motar_vnext/safety_filter.py, module docstring "Opt-in fixes"; DEV unit
docs/evidence/vnext_2026-11-30/imitation_engineering/SAFETY_FIX_AB_2026-12-05.md). Pure torch, CPU.

Every negative check has a positive control (AGENTS.md "checks must be non-vacuous"):
- OFF identity: with the new fields at their defaults, R6 / R5 / R4 outputs (command, reason, feasible share and the R6
  candidate masks) equal those of the safety_filter.py of the base commit d9c593b3, loaded from git, on cases that
  exercise held-velocity and in-flight rollouts, C-H arcs, the target keep-out (OBSERVE and FINAL) and the escape rule;
  positive control: switching either fix on changes the same digest;
- (a) brake_model 'first_order': the furthest point of the model rollout bounds bench.dynamics_step (the plant) over
  tau 0.15-0.35 s, delay 1-2 steps and a grid of speeds / candidates; positive control: the 'const' model falls short
  of the plant at tau 0.35. Decision change: a vehicle at 1 m/s toward a mapped bar whose brake 'const' accepts and
  'first_order' rejects, and the plant (tau 0.35, delay 2) braking from there does reach HARD;
- (b) target_escape_priority: a hovering vehicle facing a target closing at 1.2 m/s, surrounded by never-observed
  space: OFF is NO_FEASIBLE, ON selects an escape that increases the predicted separation (FINAL too); a receding target
  leaves the output equal to OFF; with an OBSERVED bar beside the vehicle no admitted candidate enters SOFT around it
  (the one heading into HARD is vetoed) while escapes away from it are admitted;
- no ground truth: the new code paths name no oracle / scene / true-state field, and poisoned oracle fields of
  FilterInputs change nothing with both fixes on.
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS = pathlib.Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from motar_vnext import bench as BN             # noqa: E402
from motar_vnext import local_map as LM         # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
import test_vnext_filter_v2 as FV               # noqa: E402

BASE_SHA = "d9c593b36b5799e000bdd39e9644d980ce31832d"
FAR = (30.0, -30.0, 0.10)                        # a bar outside every map window (BarScene needs one)
ON_A = dict(brake_model="first_order")
ON_B = dict(target_escape_priority=True)


def base_module():
    """safety_filter.py of the base commit, loaded from git under a private name (None when git cannot show it)."""
    try:
        src = subprocess.check_output(["git", "show", BASE_SHA + ":motar_vnext/safety_filter.py"], cwd=ROOT,
                                      stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError):
        return None
    tmp = tempfile.NamedTemporaryFile("wb", suffix="_sf_base.py", delete=False)
    tmp.write(src)
    tmp.close()
    name = "_vnext_sf_base_d9c593b3"
    spec = importlib.util.spec_from_file_location(name, tmp.name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                       # dataclasses resolves the module by name
    try:
        spec.loader.exec_module(mod)
    finally:
        pathlib.Path(tmp.name).unlink()
    return mod


def cold_map(bars, yaws, p=(0.0, 0.0, 1.5)):
    """LocalMap after frames from one position at the given yaws (everything else never observed)."""
    scene = FV.bars_scene(bars)
    m = LM.LocalMap(1, LM.MapConfig())
    pt = torch.tensor([list(p)])
    m.reset(torch.tensor([0]), pt)
    m.recentre(pt)
    for y in yaws:
        FV.integrate(m, scene, pt, y)
    return m, pt


def target_inputs(m, p, tv=(-1.2, 0.0, 0.0), tp=(1.6, 0.0, 1.5), fin=False, v_des=(-0.5, 0.0, 0.0), v=(0.0, 0.0, 0.0)):
    return SF.FilterInputs(t=0.0, p=p, v=torch.tensor([list(v)]), yaw=torch.zeros(1), v_des=torch.tensor([list(v_des)]),
                           half_fov=FV.CAM.hfov_rad / 2, grid_map=m, map_classes=m.classes(0.0),
                           target_p=torch.tensor([list(tp)]), target_v=torch.tensor([list(tv)]),
                           target_sigma=torch.zeros(1), target_active=torch.ones(1, dtype=torch.bool),
                           final_approach=torch.tensor([fin]))


KO = dict(level="R6", r6_target_keepout=True, d_min_target_m=2.0, free_sphere_r_m=0.20)


def cases():
    """(cfg, FilterInputs) pairs covering the paths the fixes touch (all fields at their defaults)."""
    out = []
    dm = FV.approach_map(FV.bars_scene([FV.BAR_DEADLOCK]), FV.APPROACH)
    for p0, v0 in (((1.56, 0.0), (0.0, 0.0)), ((1.05, 0.0), (1.0, 0.0)), ((0.6, 0.0), (0.5, 0.3))):
        p = torch.tensor([[p0[0], p0[1], 1.5]])
        dm.recentre(p)
        v = torch.tensor([[v0[0], v0[1], 0.0]])
        for vd in ((0.5, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.8, 0.0), (1.5, -0.5, 0.0)):
            for fs in (0.60, 0.20):
                fc = SF.FilterConfig(level="R6", free_sphere_r_m=fs)
                x = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=torch.tensor([list(vd)]),
                                    half_fov=FV.CAM.hfov_rad / 2, grid_map=dm, map_classes=dm.classes(0.0))
                out.append((fc, x))
            # in-flight commands and a yaw rate (C-H arcs)
            x2 = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.tensor([0.1]), v_des=torch.tensor([list(vd)]),
                                 half_fov=FV.CAM.hfov_rad / 2, grid_map=dm, map_classes=dm.classes(0.0),
                                 yaw_rate_cmd=torch.tensor([0.4]),
                                 sent_cmds_H=torch.tensor([[[v0[0], v0[1], 0.3], [v0[0] * 0.9, v0[1], 0.2],
                                                            [0.2, 0.0, 0.0]]]))
            out.append((SF.FilterConfig(level="R6", free_sphere_r_m=0.20), x2))
            for lvl in ("R4", "R5"):
                fc = SF.FilterConfig(level=lvl, free_sphere_r_m=0.60)
                x3 = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=torch.tensor([list(vd)]),
                                     half_fov=FV.CAM.hfov_rad / 2, grid_map=dm, sent_cmds_H=x2.sent_cmds_H,
                                     target_p=torch.tensor([[p0[0] + 1.5, 0.3, 1.5]]),
                                     target_v=torch.tensor([[-1.0, 0.0, 0.0]]), target_sigma=torch.full((1,), 0.05),
                                     target_active=torch.ones(1, dtype=torch.bool),
                                     final_approach=torch.zeros(1, dtype=torch.bool))
                x3.memory_blocked = PL.blocked_grid(dm, dm.classes(0.0), fc.vehicle_r_m + fc.margin_m, True,
                                                    free_sphere_centre_O=p, free_sphere_r_m=0.60,
                                                    inflate_z_m=fc.inflate_z_m)
                out.append((fc, x3))
    cm, cp = cold_map([FAR], [0.0])
    for fin in (False, True):
        for tv in ((-1.2, 0.0, 0.0), (1.2, 0.0, 0.0), (-0.6, 0.6, 0.0)):
            for mode in ("either", "brake"):
                out.append((SF.FilterConfig(**KO, target_keepout_rollout=mode), target_inputs(cm, cp, tv=tv, fin=fin)))
    return out


def digest(apply_fn, items, **flags):
    h = hashlib.sha256()
    for fc, x in items:
        v, info = apply_fn(replace(fc, **flags) if flags else fc, x)
        parts = [v, info["reason"], info["feasible_share"], info["intervention_mps"], info["nonbrake_feasible"]]
        if "r6" in info:
            parts += [info["r6"]["normal_ok"], info["r6"]["escape_ok"], info["r6"]["gain"]]
        for t in parts:
            h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


class OffIdentityTest(unittest.TestCase):
    def test_defaults_equal_base_commit(self):
        base = base_module()
        if base is None:
            self.skipTest("git object %s not available" % BASE_SHA)
        items = cases()
        self.assertGreater(len(items), 60)
        reasons = set()
        for fc, x in items:
            v_new, i_new = SF.apply(fc, x)
            v_old, i_old = base.apply(fc, x)
            self.assertTrue(torch.equal(v_new, v_old))
            self.assertTrue(torch.equal(i_new["reason"], i_old["reason"]))
            self.assertTrue(torch.equal(i_new["feasible_share"], i_old["feasible_share"]))
            if "r6" in i_new:
                for k in ("normal_ok", "escape_ok", "gain", "inside_soft"):
                    self.assertTrue(torch.equal(i_new["r6"][k], i_old["r6"][k]), msg=k)
                self.assertEqual(set(i_new["r6"]), set(i_old["r6"]))      # no new detail keys when OFF
            reasons.add(int(i_new["reason"][0]))
        # the cases are not trivial: several reasons occur (NONE, REDIRECTED, NO_FEASIBLE, ESCAPE at least)
        self.assertTrue({SF.REASON_NONE, SF.REASON_REDIRECTED, SF.REASON_NO_FEASIBLE, SF.REASON_ESCAPE} <= reasons,
                        msg=str(reasons))
        d_off = digest(SF.apply, items)
        self.assertEqual(d_off, digest(base.apply, items))
        # positive control: each fix changes the digest of the same cases
        self.assertNotEqual(digest(SF.apply, items, **ON_A), d_off)
        self.assertNotEqual(digest(SF.apply, items, **ON_B), d_off)

    def test_unknown_brake_model_rejected(self):
        fc, x = cases()[0]
        with self.assertRaises(ValueError):
            SF.apply(replace(fc, brake_model="linear"), x)


def plant_path(v0, u, inflight, tau, k, steps=40):
    """bench.dynamics_step from rest offset 0 with velocity v0 [2]: the plant applies, per 0.1 s period, the in-flight
    commands still pending under delay k (the k most recent, oldest first), then u for one period, then zero."""
    cfg = BN.BenchConfig(num_envs=1, command_frame="O")
    seq = list(inflight[-k:]) + [u] + [(0.0, 0.0)] * steps
    p = torch.zeros(1, 3)
    v = torch.tensor([[v0[0], v0[1], 0.0]])
    yaw, yr = torch.zeros(1), torch.zeros(1)
    alive = torch.ones(1, dtype=torch.bool)
    pts = []
    for c in seq:
        applied = torch.tensor([[c[0], c[1], 0.0, 0.0]])
        p, v, yaw, yr, _ = BN.dynamics_step(p, v, yaw, yr, applied, torch.tensor([tau]), alive, cfg)
        pts.append(p[0, :2].clone())
    return torch.stack(pts)


def model_path(v0, u, inflight, cfg):
    fc = replace(cfg, horizon_s=6.0)
    x = SF.FilterInputs(t=0.0, p=torch.zeros(1, 3), v=torch.tensor([[v0[0], v0[1], 0.0]]), yaw=torch.zeros(1),
                        v_des=torch.zeros(1, 3), half_fov=1.0,
                        sent_cmds_H=torch.tensor([[[c[0], c[1], 0.0] for c in reversed(inflight)]]))
    pts = SF.rollout_points(x.p, x.v, torch.tensor([[list(u)]]), fc, inflight=SF.inflight_of(fc, x, fc.latency_s))
    return pts[0, 0, :, :2]


class BrakeModelBoundTest(unittest.TestCase):
    def test_first_order_bounds_the_plant_prior(self):
        fo = SF.FilterConfig(level="R6", **ON_A)
        const = SF.FilterConfig(level="R6")
        worst = {}                                         # (model, direction class) -> min(model reach - plant reach)
        n = 0
        for sp in (0.3, 0.5, 1.0, 1.5, 2.0, 2.5):
            v0 = (sp, 0.0)
            for u in ((0.0, 0.0), (0.5 * sp, 0.0), (sp, 0.0), (min(2.5, 1.25 * sp), 0.0), (0.0, 1.0), (-0.5, 0.5),
                      (-1.0, 0.0)):
                for infl in (((sp, 0.0), (sp, 0.0)), ((sp, 0.0), (0.5 * sp, 0.0)), ((0.5 * sp, 0.0), (0.0, 0.0))):
                    paths = {"fo": model_path(v0, u, infl, fo), "const": model_path(v0, u, infl, const)}
                    dirs = [("v0", torch.tensor([1.0, 0.0]))]
                    if math.hypot(*u) > 0:
                        dirs.append(("u_rev" if u[0] < 0 else "u_fwd", torch.tensor(u) / math.hypot(*u)))
                    for tau in (0.15, 0.20, 0.25, 0.30, 0.35):
                        for k in (1, 2):
                            pl = plant_path(v0, u, infl, tau, k)
                            for dn, e in dirs:
                                reach = float((pl @ e).max())
                                for name, mp in paths.items():
                                    key = (name, dn, tau == 0.35)
                                    worst[key] = min(worst.get(key, 9.0), float((mp @ e).max()) - reach)
                                n += 1
        self.assertGreater(n, 1000)
        for dn in ("v0", "u_fwd"):                          # first_order reaches at least as far as every plant
            for slow in (True, False):
                self.assertGreaterEqual(worst[("fo", dn, slow)], -1e-4, msg=(dn, slow))
        self.assertLess(worst[("const", "v0", True)], -0.05)     # positive control: const stops >= 5 cm short
        # reversing candidates: a response / delay gap both models share; (a) does not widen it (documented limit)
        for slow in (True, False):
            self.assertGreaterEqual(worst[("fo", "u_rev", slow)], worst[("const", "u_rev", slow)] - 0.002)
            self.assertGreater(worst[("fo", "u_rev", slow)], -0.08)

    def test_o1_like_brake_decision_changes(self):
        scene = FV.bars_scene([FV.BAR_DEADLOCK])            # bar surface x = 1.82, voxel box face 1.80
        m = FV.approach_map(scene, (0.0, 0.3, 0.6, 0.9))
        changed = 0
        for x0 in (1.0, 1.05, 1.1):
            p = torch.tensor([[x0, 0.0, 1.5]])
            m.recentre(p)
            v = torch.tensor([[1.0, 0.0, 0.0]])
            _, _, ic = FV.filt("R6", m, p, v, v.clone(), fs=0.20)
            _, out_f, iff = FV.filt("R6", m, p, v, v.clone(), fs=0.20, **ON_A)
            self.assertTrue(bool(ic["r6"]["normal_ok"][0, -1]), msg=x0)        # const: braking is safe
            self.assertFalse(bool(iff["r6"]["normal_ok"][0, -1]), msg=x0)      # first_order: it is not
            changed += int((ic["r6"]["normal_ok"][0] & ~iff["r6"]["normal_ok"][0]).sum())
            # the plant (tau 0.35, delay 2) braking from here comes inside SOFT of the mapped box (face x = 1.80), and
            # from x0 >= 1.1 inside HARD: 'const' accepted a brake the plant cannot keep clear
            pl = plant_path((1.0, 0.0), (0.0, 0.0), ((1.0, 0.0), (1.0, 0.0)), 0.35, 2) + torch.tensor([x0, 0.0])
            clear = 1.80 - float(pl[:, 0].max())
            self.assertLess(clear, SF.FilterConfig().soft_r_m, msg=x0)
            if x0 >= 1.1:
                self.assertLess(clear, SF.FilterConfig().hard_r_m, msg=x0)
        self.assertGreater(changed, 50)
        # positive control: well before the bar both models accept the request
        p = torch.tensor([[0.6, 0.0, 1.5]])
        m.recentre(p)
        v = torch.tensor([[1.0, 0.0, 0.0]])
        for kw in ({}, ON_A):
            _, _, info = FV.filt("R6", m, p, v, v.clone(), fs=0.20, **kw)
            self.assertEqual(int(info["reason"][0]), SF.REASON_NONE)


class TargetEscapeTest(unittest.TestCase):
    def setUp(self):
        self.m, self.p = cold_map([FAR], [0.0])

    def test_closing_target_frozen_off_escapes_on(self):
        for fin in (False, True):
            for flags in ({}, ON_A):
                x = target_inputs(self.m, self.p, fin=fin)
                v_off, i_off = SF.apply(SF.FilterConfig(**KO, **flags), x)
                self.assertEqual(int(i_off["reason"][0]), SF.REASON_NO_FEASIBLE)       # positive control: frozen
                fc = SF.FilterConfig(**KO, **ON_B, **flags)
                v_on, i_on = SF.apply(fc, x)
                d = i_on["r6"]
                self.assertTrue(bool(d["target_threat"][0]))
                self.assertGreater(int(d["target_escape_ok"][0].sum()), 0)
                self.assertTrue(bool(d["target_escape_sel"][0]))
                self.assertEqual(int(i_on["reason"][0]), SF.REASON_ESCAPE)
                sp = float(v_on[0, :2].norm())
                self.assertGreater(sp, 0.1)
                self.assertLessEqual(sp, fc.target_escape_vmax_mps + 1e-6)
                # predicted separation of the selection (escape-hold rollout) beats braking by the gain
                cand = v_on[:, None, :2]
                pe = SF.rollout_points(x.p, x.v, cand, replace(fc, control_period_s=fc.escape_hold_s))
                pb = SF.rollout_points(x.p, x.v, torch.zeros(1, 1, 2), fc)
                tt = (torch.arange(pe.shape[2]) + 1) * fc.check_dt_s
                tp = x.target_p[:, None, :] + x.target_v[:, None, :] * tt[None, :, None]
                s_sel = float((pe[0, 0] - tp[0]).norm(dim=-1).min())
                s_brk = float((pb[0, 0] - tp[0]).norm(dim=-1).min())
                self.assertGreater(s_sel, s_brk + fc.target_escape_gain_m, msg=(fin, flags))

    def test_receding_or_inactive_target_unchanged(self):
        n = 0
        for tv, active in (((1.2, 0.0, 0.0), True), ((-1.2, 0.0, 0.0), False), ((0.1, -0.1, 0.0), True)):
            x = target_inputs(self.m, self.p, tv=tv)
            x.target_active = torch.tensor([active])
            v_off, i_off = SF.apply(SF.FilterConfig(**KO), x)
            v_on, i_on = SF.apply(SF.FilterConfig(**KO, **ON_B), x)
            self.assertFalse(bool(i_on["r6"]["target_threat"][0]))
            self.assertTrue(torch.equal(v_off, v_on))
            self.assertTrue(torch.equal(i_off["reason"], i_on["reason"]))
            n += 1
        self.assertEqual(n, 3)

    def test_threat_never_displaces_a_feasible_candidate(self):
        # review r1 P1-1: FINAL, a target closing from 3 m ahead and a safe redirect available. The target escape must
        # leave F's choice alone (it only replaces a brake selection); positive control: the threat is detected
        m = FV.approach_map(FV.bars_scene([FAR]), FV.APPROACH)
        n_threat = 0
        for ang in (0.0, 90.0):
            for fin in (True,):
                p = torch.tensor([[0.9, 0.0, 1.5]])
                m.recentre(p)
                vd = (0.8 * math.cos(math.radians(ang)), 0.8 * math.sin(math.radians(ang)), 0.0)
                x = target_inputs(m, p, tp=(3.9, 0.0, 1.5), fin=fin, v_des=vd)
                v_off, i_off = SF.apply(SF.FilterConfig(**KO), x)
                self.assertNotEqual(int(i_off["reason"][0]), SF.REASON_NO_FEASIBLE)
                self.assertGreater(float(v_off[0, :2].norm()), 0.1)            # OFF moves (a feasible candidate)
                v_on, i_on = SF.apply(SF.FilterConfig(**KO, **ON_B), x)
                n_threat += int(i_on["r6"]["target_threat"][0])
                self.assertTrue(torch.equal(v_off, v_on), msg=(ang, fin))
                self.assertTrue(torch.equal(i_off["reason"], i_on["reason"]))
                self.assertFalse(bool(i_on["r6"]["target_escape_sel"][0]))
        self.assertGreater(n_threat, 0)

    def test_ring_shape_without_keepout(self):
        # the ring is present whenever the flag is set, so teacher (keep-out on) and student (off) infos have one shape
        x = target_inputs(self.m, self.p)
        _, i_ko = SF.apply(SF.FilterConfig(**KO, **ON_B), x)
        _, i_no = SF.apply(replace(SF.FilterConfig(**KO, **ON_B), r6_target_keepout=False), x)
        self.assertEqual(i_ko["r6"]["candidates"].shape, i_no["r6"]["candidates"].shape)
        self.assertFalse(bool(i_no["r6"]["target_escape_ok"].any()))
        self.assertTrue(bool(i_ko["r6"]["target_escape_ok"].any()))
        # flag on without the keep-out equals flag off in value on every R6 case (review r2 P3-B)
        n = 0
        for fc, xc in cases():
            if fc.level != "R6":
                continue
            v_a, i_a = SF.apply(replace(fc, r6_target_keepout=False), xc)
            v_b, i_b = SF.apply(replace(fc, r6_target_keepout=False, **ON_B), xc)
            self.assertTrue(torch.equal(v_a, v_b))
            self.assertTrue(torch.equal(i_a["reason"], i_b["reason"]))
            self.assertTrue(torch.equal(i_a["feasible_share"], i_b["feasible_share"]))
            n += 1
        self.assertGreater(n, 40)

    def test_observed_bar_still_vetoes(self):
        # bar beside the vehicle at +y, observed (yaw +90 deg frame), voxel box face at y = 0.40; target closing in +x
        m, p = cold_map([FAR, (0.0, 0.50, 0.10)], [math.pi / 2, 0.0])
        fc = SF.FilterConfig(**KO, **ON_B)
        x = target_inputs(m, p)
        _, i_off = SF.apply(SF.FilterConfig(**KO), x)
        self.assertEqual(int(i_off["reason"][0]), SF.REASON_NO_FEASIBLE)
        v, info = SF.apply(fc, x)
        d = info["r6"]
        ok, cand = d["target_escape_ok"][0], d["candidates"][0]
        away = cand[:, 1] < -0.05
        toward = cand[:, 1] > 0.05
        self.assertGreater(int((ok & away).sum()), 3)                 # positive control: escapes away are admitted
        # independent recomputation on both rollouts of every candidate: none that enters SOFT around the observed
        # bar is admitted, while many toward it do enter (non-vacuous); the 1.0 m/s one straight at it reaches HARD
        occ, _ = SF.band_slabs(m, m.classes(0.0), p[:, 2], fc.inflate_z_m)
        C = cand.shape[0]
        dmin = torch.full((C,), 9.0)
        for hold in (fc.control_period_s, fc.escape_hold_s):
            pts = SF.rollout_points(p, x.v, cand[None], replace(fc, control_period_s=hold))
            (dm,) = SF.slab_distance([occ], m.origin, 0.1, pts[..., :2].reshape(1, -1, 2), 0.30)
            dmin = torch.minimum(dmin, dm.reshape(C, -1).amin(-1))
        enters = dmin < fc.soft_r_m - 1e-6
        self.assertEqual(int((ok & enters).sum()), 0)
        self.assertGreater(int((enters & toward).sum()), 5)
        i_up = int(((cand - torch.tensor([0.0, 1.0])).norm(dim=-1)).argmin())
        self.assertLess(float((cand[i_up] - torch.tensor([0.0, 1.0])).norm()), 1e-4)
        self.assertLess(float(dmin[i_up]), fc.hard_r_m)
        self.assertFalse(bool(ok[i_up]))
        i_sel = int((cand - v[0, :2]).norm(dim=-1).argmin())                  # the executed command
        self.assertTrue(bool(ok[i_sel]) and not bool(enters[i_sel]))
        self.assertEqual(int(info["reason"][0]), SF.REASON_ESCAPE)


class Poison:
    """Any use raises: stands in for ground-truth fields that the deployable rule must not read."""
    def __getattr__(self, name):
        raise AssertionError("ground-truth field read: %s" % name)


class NoGroundTruthTest(unittest.TestCase):
    def test_new_code_names_no_ground_truth(self):
        for fn in (SF.target_escape_admission, SF._fo_step):
            src = inspect.getsource(fn)
            body = src.split('"""')[-1]                               # code after the docstring
            for word in ("oracle", "scene", "p_true", "gt[", "gt_", "GT", "teacher", "_sim", "privilege"):
                self.assertNotIn(word, body, msg=(fn.__name__, word))
        self.assertIn("x.target_p", inspect.getsource(SF.target_escape_admission))   # it does read the track input

    def test_poisoned_oracle_fields_change_nothing(self):
        m, p = cold_map([FAR], [0.0])
        fc = SF.FilterConfig(**KO, **ON_A, **ON_B)
        x = target_inputs(m, p)
        v0, i0 = SF.apply(fc, x)
        self.assertEqual(int(i0["reason"][0]), SF.REASON_ESCAPE)       # the fixes are active in this case
        x.oracle_scene = Poison()
        x.oracle_latency_s = torch.full((1,), float("nan"))
        v1, i1 = SF.apply(fc, x)
        self.assertTrue(torch.equal(v0, v1))
        self.assertTrue(torch.equal(i0["reason"], i1["reason"]))
        # positive control: the poison does fire when a level that reads it is asked for
        with self.assertRaises(AssertionError):
            SF.apply(replace(fc, level="R6_ORACLE"), x)


if __name__ == "__main__":
    unittest.main()
