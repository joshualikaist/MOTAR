"""CPU tests of the vNext moving target (D-2026-12-01-5, 2026-12-02).

- GT-routed target (motar_vnext.moving_target): speeds in 1.0-1.5 m/s, never closer than its support to a bar over many
  episodes (GT check); negative control: a straight-line mover through the same scenes collides (the check is not
  vacuous); configuration invariants refused.
- Planner A in the target's frame: the static-target FINAL gate (spec 20.1, final_target_vmax 0.2) is gone (positive)
  and reproducible on request (negative control); the STOP-HOLD latch uses the RELATIVE closing speed and holds by
  velocity matching; closed-loop 1D check on the fitted Isaac response model with a moving target (1.0-1.5 m/s, both
  directions) and the detector range factor: every episode latches, never contact, ends inside (0.40, 0.70] with a
  small relative speed; negative control: the pre-2026-12-02 latch (ego closing speed, zero hold) fails under the same
  model.
- Safety filter target keep-out on the predicted moving target: a head-on target blocks every brake-to-rest
  continuation (the old rule: NO_FEASIBLE) while the 'either' rule keeps an escape candidate; a followed target is
  not blocked by the 'either' rule but is by 'hold' alone.
- Bench integration: the route target moves, never touches a bar, feeds the critic its true velocity; 'static'
  reproduces a hovering target.
Pure torch / numpy; no aerial_gym package import.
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

from motar_vnext import scene as S              # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
from motar_vnext import moving_target as MT     # noqa: E402
from motar_vnext import obs_builder as OB       # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402
from motar_vnext import bench as Bn             # noqa: E402


def _safe_starts(mt, sc, half, lo, hi, sup, g):
    N = sc.bar_xy.shape[0]
    p0 = torch.zeros(N, 3)
    p0[:, 2] = 1.5
    for e in range(N):
        mt._set_geo(e, sc.bar_xy[e].numpy(), half[e].numpy(), lo[e].numpy(), hi[e].numpy(), sup)
        while True:
            xy = (torch.rand(2, generator=g) * 2 - 1) * 15.0
            if mt.point_safe(e, xy.numpy()):
                break
        p0[e, :2] = xy
    return p0


class RouteTargetTest(unittest.TestCase):
    def test_never_touches_a_bar_and_moves_at_the_episode_speed(self):
        N, steps = 24, 600                     # 24 episodes x 60 s at 205 bars
        g = torch.Generator().manual_seed(17)
        sc = S.random_bar_scene(N, 205, 20.0, generator=g)
        half = sc.bar_r[..., None].expand(-1, -1, 2)
        lo, hi = torch.full((N, 2), -20.0), torch.full((N, 2), 20.0)
        sup = MT.xy_support_from_half((0.10, 0.10, 0.04))
        mt = MT.GTRouteTarget(N, seed=3)
        p0 = _safe_starts(mt, sc, half, lo, hi, sup, g)
        mt.reset(torch.arange(N), p0, sc.bar_xy, half, lo, hi, sup, generator=g)
        self.assertTrue(bool(((mt.speed >= 1.0) & (mt.speed <= 1.5)).all()))
        self.assertEqual(int(mt.start_fallback.sum()), 0)
        clr_min = torch.full((N,), float("inf"))
        path = torch.zeros(N)
        vmax = 0.0
        prev = mt.p.clone()
        prev_v = mt.v.clone()
        for _ in range(steps):
            p, v = mt.step(0.1)
            self.assertLessEqual(float((v-prev_v).norm(dim=-1).max()), .1001)
            prev_v = v.clone()
            sc.target_p = p
            clr_min = torch.minimum(clr_min, S.nearest_surface_distance(sc, p[:, None, :])[:, 0] - sup)
            path += (p - prev)[:, :2].norm(dim=-1)
            prev = p.clone()
            vmax = max(vmax, float(v[:, :2].norm(dim=-1).max()))
        self.assertGreater(float(clr_min.min()), 0.0)                 # no target-bar contact in 24 x 600 steps
        self.assertLessEqual(vmax, 1.5 + 1e-4)
        self.assertGreater(float((path / (steps * 0.1)).min()), 0.5)  # every target really moves (mean speed)
        self.assertGreater(int(mt.routes.min()), 1)                   # goals are replaced (not one route)
        # negative control: straight-line motion at the same speeds through the same scenes hits bars (check not vacuous)
        sc2 = replace(sc, target_p=p0.clone())
        ang = torch.rand(N, generator=g) * 2 * math.pi
        vel = torch.stack([torch.cos(ang), torch.sin(ang), torch.zeros(N)], -1) * mt.speed[:, None]
        hits = 0
        for _ in range(steps):
            sc2.target_p = sc2.target_p + vel * 0.1
            hits += int((S.nearest_surface_distance(sc2, sc2.target_p[:, None, :])[:, 0] - sup < 0).sum())
        self.assertGreater(hits, 0)

    def test_config_invariants(self):
        MT.MovingTargetConfig().validate(0.1)
        with self.assertRaises(ValueError):
            replace(MT.MovingTargetConfig(), tracking_margin_m=0.2).validate(0.1)   # margin < carrot: not safe
        with self.assertRaises(ValueError):
            replace(MT.MovingTargetConfig(), carrot_m=0.1).validate(0.1)            # carrot < v_max dt
        self.assertEqual(MT.MovingTargetConfig().speed_range, (1.0, 1.5))


class FinalGateWithdrawnTest(unittest.TestCase):
    def _run(self, cfg, mode, track_v):
        m = PA.ModeMachine(1, cfg)
        m.mode[:] = mode
        m.mode_since[:] = 0.0
        m.det_hist[:] = True
        m.t_last_det[:] = 4.0
        m.update(4.0, det_now=torch.tensor([True]), clipped=torch.tensor([False]), track_active=torch.tensor([True]),
                 track_p=torch.tensor([[2.0, 0.0, 1.5]]), track_v=torch.tensor([track_v]),
                 p_est=torch.tensor([[0.0, 0.0, 1.5]]))
        return int(m.mode[0])

    def test_moving_track_enters_and_stays_in_final(self):
        cfg = PA.PlannerConfig()
        self.assertIsNone(cfg.final_target_vmax)
        self.assertEqual(self._run(cfg, PA.OBSERVE, [1.3, 0.0, 0.0]), PA.FINAL)     # positive: enters at 1.3 m/s
        self.assertEqual(self._run(cfg, PA.FINAL, [1.5, 0.0, 0.0]), PA.FINAL)       # no 'moving track' abort
        old = replace(cfg, final_target_vmax=0.2)                                   # negative control (replays)
        self.assertEqual(self._run(old, PA.OBSERVE, [1.3, 0.0, 0.0]), PA.OBSERVE)
        self.assertEqual(self._run(old, PA.FINAL, [1.5, 0.0, 0.0]), PA.OBSERVE)
        self.assertEqual(self._run(old, PA.OBSERVE, [0.1, 0.0, 0.0]), PA.FINAL)     # old rule still admits a hover


class RelativeLatchTest(unittest.TestCase):
    @staticmethod
    def _latch(cfg, r, v_e, v_t):
        m = PA.ModeMachine(1, cfg)
        m.mode[:] = PA.FINAL
        v_out, _ = m.stop_hold(torch.tensor([[v_e, 0.0, 0.0]]), torch.zeros(1), p_est=torch.zeros(1, 3),
                               v_est=torch.tensor([[v_e, 0.0, 0.0]]), yaw=torch.zeros(1),
                               track_p=torch.tensor([[r, 0.0, 0.0]]), det_now=torch.tensor([True]),
                               clipped=torch.tensor([False]), r_now=torch.tensor([r]),
                               track_v=torch.tensor([[v_t, 0.0, 0.0]]))
        return bool(m.latched[0]), float(v_out[0, 0])

    def test_latch_uses_the_relative_closing_speed(self):
        cfg = PA.PlannerConfig()
        self.assertEqual((cfg.latch_frame, cfg.latch_hold), ("relative", "match"))
        lat, v = self._latch(cfg, 0.58, 1.25, 1.20)          # following a 1.2 m/s target, relative closing 0.05
        self.assertTrue(lat)
        expect = 1.20 + float(PA.final_hold_speed(torch.tensor([0.58]), torch.tensor([0.05]), cfg)[0])
        self.assertAlmostEqual(v, expect, places=5)            # velocity matching + hold correction, not zero
        self.assertGreater(v, 1.0)
        self.assertFalse(self._latch(cfg, 0.58, 0.0, -1.0)[0])      # target closing at 1 m/s: never latch
        old = replace(cfg, latch_frame="ego", latch_hold="zero")    # negative control: pre-2026-12-02 rule
        self.assertFalse(self._latch(old, 0.58, 1.25, 1.20)[0])     # ego speed 1.25 > 0.10: never latches while following
        self.assertEqual(self._latch(old, 0.58, 0.0, -1.0), (True, 0.0))   # latches to zero against an incoming target
        self.assertEqual(self._latch(cfg, 0.58, 0.05, 0.0)[0], True)       # hovering target: as before (positive)

    @staticmethod
    def _model(cfg, n=400, seed=7):
        """1D FINAL on the fitted Isaac response (test_vnext_pipeline PlannerFinalStopSettleTest) with a MOVING target:
        v_t ~ +-U[1.0, 1.5] m/s (away / toward), the vehicle starts matched at d 1.5-2.6 m. Estimates: d_est = s d
        (detector range factor s ~ U[0.84, 1.16]), track velocity = d/dt of the estimated track position (v_e + s
        (v_t - v_e)). Command = planner FINAL law (act) then ModeMachine.stop_hold (the code under test). Returns (true d
        at the end, true min d, latched, relative speed at the end)."""
        g = torch.Generator().manual_seed(seed)
        d = 1.5 + torch.rand(n, generator=g) * 1.1
        scale = 0.84 + 0.32 * torch.rand(n, generator=g)
        sign = torch.where(torch.rand(n, generator=g) < 0.5, -1.0, 1.0)
        v_t = sign * (1.0 + 0.5 * torch.rand(n, generator=g))
        dead = torch.randint(1, 3, (n,), generator=g) + 1
        a1 = 0.35 * (0.7 + 0.6 * torch.rand(n, generator=g))
        a2 = 0.5 * (0.7 + 0.6 * torch.rand(n, generator=g))
        hist = v_t[:, None].repeat(1, 6)
        x = v_t.clone()
        v_e = v_t.clone()
        m = PA.ModeMachine(n, cfg)
        m.mode[:] = PA.FINAL
        lm = PA.LocalMotionA(n, cfg)
        sg = PA.SubGoal(xy=torch.zeros(n, 2), heading=torch.zeros(n), v_search=torch.zeros(n, 3))
        z = torch.zeros(n)
        dmin = d.clone()
        for _ in range(400):
            de = d * scale
            tv = v_e + scale * (v_t - v_e)
            p = torch.zeros(n, 3)
            tp = torch.stack([de, z, z], -1)
            vel = torch.stack([v_e, z, z], -1)
            tvel = torch.stack([tv, z, z], -1)
            v_des, yr = lm.act(torch.full((n,), PA.FINAL), p, z, tp, tvel, sg, v=vel)
            v_cmd, _ = m.stop_hold(v_des, yr, p_est=p, v_est=vel, yaw=z, track_p=tp,
                                   det_now=torch.ones(n, dtype=torch.bool), clipped=torch.zeros(n, dtype=torch.bool),
                                   r_now=de, track_v=tvel)
            c = v_cmd[:, 0].clamp(-2.0, 2.0)                # our 2.0 m/s cap
            hist = torch.roll(hist, 1, 1)
            hist[:, 0] = c
            x = x + a1 * (hist[torch.arange(n), dead] - x)
            v_e = v_e + a2 * (x - v_e)
            d = d + (v_t - v_e) * 0.1
            dmin = torch.minimum(dmin, d)
        return d, dmin, m.latched.clone(), (v_e - v_t).abs()

    def test_moving_final_holds_the_band_in_the_relative_frame(self):
        d, dmin, lat, rel = self._model(PA.PlannerConfig())
        self.assertTrue(bool(lat.all()))                       # every episode latches (arrival confirmed)
        self.assertGreater(float(dmin.min()), 0.40)            # never contact
        self.assertTrue(bool(((d > 0.40) & (d <= 0.70)).all()))  # ends inside SUCCESS's band
        self.assertLess(float(rel.max()), 0.15)                # settled relative to the target (outcome stop speed)
        d0, dmin0, lat0, rel0 = self._model(replace(PA.PlannerConfig(), latch_frame="ego", latch_hold="zero"))
        bad = (~lat0) | (dmin0 <= 0.40) | (d0 > 0.70)          # negative control: the old latch fails here
        self.assertGreater(int(bad.sum()), 0)
        self.assertGreater(int((lat0 & (d0 > 0.70)).sum()) + int((dmin0 <= 0.40).sum()), 0)


class TargetKeepoutTest(unittest.TestCase):
    @staticmethod
    def _x(target_x, target_vx, v_e=0.0):
        return SF.FilterInputs(t=0.0, p=torch.tensor([[0.0, 0.0, 1.5]]), v=torch.tensor([[v_e, 0.0, 0.0]]),
                               yaw=torch.zeros(1), v_des=torch.zeros(1, 3), half_fov=0.8,
                               target_p=torch.tensor([[target_x, 0.0, 1.5]]),
                               target_v=torch.tensor([[target_vx, 0.0, 0.0]]), target_sigma=torch.zeros(1),
                               target_active=torch.tensor([True]), final_approach=torch.tensor([False]))

    def _blocked(self, mode, x, cand):
        cfg = replace(SF.FilterConfig(), target_keepout_rollout=mode)
        pts = SF.rollout_points(x.p, x.v, cand, cfg)
        b = SF.target_keepout_blocked(cfg, x, cand, pts)
        h = SF.target_keepout_blocked(cfg, x, cand, SF.continuation_points(cfg, x, cand, cfg.horizon_s))
        return (b if mode == "brake" else h if mode == "hold" else b & h)[0].tolist()

    def test_moving_frame_keepout(self):
        cand = torch.tensor([[[-1.8, 0.0], [0.0, 0.0], [1.0, 0.0]]])      # escape, stop, approach
        head_on = self._x(3.0, -1.2)                                       # target flying at us at 1.2 m/s
        self.assertEqual(self._blocked("brake", head_on, cand), [True, True, True])   # old rule: nothing feasible
        self.assertEqual(self._blocked("either", head_on, cand), [False, True, True])  # escape kept (positive)
        follow = self._x(2.3, 1.2, v_e=1.2)                                # following at 2.3 m, both at 1.2 m/s
        c2 = torch.tensor([[[1.4, 0.0], [0.0, 0.0]]])
        self.assertEqual(self._blocked("hold", follow, c2), [True, False])  # hold alone extrapolates the closing
        self.assertEqual(self._blocked("either", follow, c2), [False, False])   # following kept (positive)
        self.assertEqual(self._blocked("brake", follow, c2), [False, False])
        static = self._x(2.6, 0.0)                                         # hovering target: brake rule unchanged
        self.assertEqual(self._blocked("either", static, cand)[1], self._blocked("brake", static, cand)[1])
        with self.assertRaises(ValueError):
            self._blocked("nope", static, cand)


class ObsSchemaV2Test(unittest.TestCase):
    def test_track_velocity_in_actor_and_scales(self):
        self.assertEqual(OB.SCHEMA_VERSION, "vnext-obs-v2")
        self.assertEqual(OB.VEL_SCALE_MPS, 2.0)
        self.assertEqual(OB.ACTOR_VEC_FIELDS[-1], ("track_vel_H", 3))
        N = 2
        yaw = torch.tensor([0.0, math.pi / 2])
        tx = torch.tensor([[3.0, 0.0, 1.5, 1.0, 0.0, 0.0], [0.0, 3.0, 1.5, 1.0, 0.0, 0.0]])
        vec = OB.actor_vector(t=1.0, p_est=torch.tensor([[0.0, 0.0, 1.5]] * N), q_est=torch.tensor([[0, 0, 0, 1.0]] * N),
                              v_est=torch.zeros(N, 3), yaw_rate_est=torch.zeros(N), yaw=yaw, track_x=tx,
                              track_P=torch.eye(6).repeat(N, 1, 1), track_active=torch.tensor([True, False]),
                              track_confirmed=torch.tensor([True, False]), r_hat=torch.tensor([3.0, 0.0]),
                              t_last_det=torch.zeros(N), clipped=torch.zeros(N, dtype=torch.bool),
                              prev_cmd_H=torch.zeros(N, 4), mode=torch.tensor([PA.FINAL, PA.SEARCH]),
                              subgoal_xy=torch.zeros(N, 2), subgoal_heading=torch.zeros(N),
                              latched=torch.zeros(N, dtype=torch.bool))
        self.assertEqual(vec.shape[1], OB.ACTOR_VEC_DIM)
        self.assertTrue(torch.allclose(vec[0, -3:], torch.tensor([0.5, 0.0, 0.0])))   # 1 m/s ahead / 2.0
        self.assertTrue(torch.equal(vec[1, -3:], torch.zeros(3)))                      # inactive track: zeros
        self.assertEqual(PL.PipelineConfig().v_xy_cap_mps, 2.0)


class BenchMovingTargetTest(unittest.TestCase):
    def test_route_target_in_the_bench(self):
        cfg = Bn.BenchConfig(num_envs=3, seed=4, compute_critic=True)
        self.assertEqual(cfg.target_motion, "route")
        tr = {}
        res = Bn.run_batch(cfg, max_steps=40, trace=tr)
        tp = torch.stack(tr["target_p"])
        moved = (tp[-1] - tp[0])[:, :2].norm(dim=-1)
        self.assertGreater(float(moved.min()), 1.0)                    # 3.9 s at >= 1 m/s with a ramp from rest
        self.assertEqual(int(res["target_bar_collision_steps"].sum()), 0)
        self.assertGreater(float(res["target_min_clear"].min()), 0.0)
        gt_v = res["critic_last"][:, OB.ACTOR_VEC_DIM + 3:OB.ACTOR_VEC_DIM + 6]
        self.assertGreater(float(gt_v[:, :2].norm(dim=-1).min()), 0.05)  # critic sees the true (non-zero) velocity
        st = Bn.run_batch(replace(cfg, target_motion="static"), max_steps=40, trace={})
        self.assertIsNone(st["target_records"])
        tr2 = {}
        Bn.run_batch(replace(cfg, target_motion="static"), max_steps=20, trace=tr2)
        tp2 = torch.stack(tr2["target_p"])
        self.assertEqual(float((tp2[-1] - tp2[0]).abs().max()), 0.0)   # replay mode: a hovering target
        with self.assertRaises(ValueError):
            Bn.run_batch(replace(cfg, target_motion="nope"), max_steps=1)


if __name__ == "__main__":
    unittest.main()
