"""GPU port (D-2026-12-04-6): CPU-side equivalence tests of the batched bench path.

- rng.CounterRNG: values depend only on (seed, stream, global env id, step, slot), not on N; uniforms in [0, 1).
- bench_batched with rng='legacy' equals bench.run_batch byte for byte (Level A, small).
- counter mode: an env's decisions do not depend on N / env_offset (positive control: an identical rerun is identical;
  negative control: a different seed differs).
- gpu_port.gt_window_occupancy_cert equals imitation.teacher.gt_window_occupancy (negative control: a removed bar
  changes the grid).
- SyncFreeLocalMap / SyncFreeOccluderMap2D equal the originals on random frames.
"""
import unittest
from dataclasses import replace

import torch

from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import belief as B
from motar_vnext import gpu_port as GP
from motar_vnext import local_map as LM
from motar_vnext import rng as RNG
from motar_vnext import scene as S
from motar_vnext.imitation import teacher as TE


def _eq(a, b):
    if isinstance(a, dict):
        return all(_eq(a[k], b[k]) for k in a if k not in ("wall_s", "plan_wall_s", "rng", "env_offset", "device", "route_fail", "route_failed", "scene_digest", "support_m"))
    if isinstance(a, torch.Tensor):
        return a.dtype == b.dtype and torch.equal(torch.nan_to_num(a.float(), nan=-7.0), torch.nan_to_num(b.float(), nan=-7.0))
    return a == b or (a != a and b != b)


class CounterRNGTest(unittest.TestCase):
    def test_independent_of_n(self):
        a = RNG.CounterRNG(5, torch.arange(0, 8)).uniform("blob", 3, (4, 5))
        b = RNG.CounterRNG(5, torch.arange(6, 8)).uniform("blob", 3, (4, 5))
        self.assertTrue(torch.equal(a[6:8], b))
        self.assertFalse(torch.equal(a[0], a[1]))                              # negative control: envs differ
        self.assertTrue(bool(((a >= 0) & (a < 1)).all()))
        c = RNG.CounterRNG(6, torch.arange(0, 8)).uniform("blob", 3, (4, 5))
        self.assertFalse(torch.equal(a, c))                                    # seed matters

    def test_uniform_moments(self):
        u = RNG.CounterRNG(1, torch.arange(64)).uniform("sky_u", 0, (4096,))
        self.assertAlmostEqual(float(u.mean()), 0.5, delta=0.005)
        n = RNG.CounterRNG(1, torch.arange(64)).normal("det_n_box", 0, (512,))
        self.assertAlmostEqual(float(n.mean()), 0.0, delta=0.02)
        self.assertAlmostEqual(float(n.std()), 1.0, delta=0.02)
        r = RNG.CounterRNG(1, torch.arange(4096)).randint("delay", 0, 1, 2)
        self.assertEqual(set(r.tolist()), {1, 2})


class SyncFreeMapsTest(unittest.TestCase):
    def test_map_and_occluder_equal(self):
        g = torch.Generator().manual_seed(3)
        N, P = 3, 300
        ref, new = LM.LocalMap(N), GP.SyncFreeLocalMap(N)
        oref, onew = B.OccluderMap2D(N), GP.SyncFreeOccluderMap2D(N)
        p0 = torch.zeros(N, 3)
        p0[:, 2] = 1.5
        ref.reset(torch.arange(N), p0)
        new.reset(torch.arange(N), p0)
        for k in range(4):
            p = p0 + torch.randn(N, 3, generator=g) * 0.3
            ref.recentre(p)
            new.recentre(p)
            d = torch.randn(N, P, 3, generator=g)
            d = d / d.norm(dim=-1, keepdim=True)
            r = torch.rand(N, P, generator=g) * 8
            v = torch.rand(N, P, generator=g) > 0.2
            dyn = torch.rand(N, P, generator=g) > 0.9
            ref.integrate(0.1 * k, p, d, r, v, dynamic=dyn, max_range_m=5.0)
            new.integrate(0.1 * k, p, d, r, v, dynamic=dyn, max_range_m=5.0)
            oref.update(p, d, r, v)
            onew.update(p, d, r, v)
        for name in ("log_odds", "last_obs_t", "n_obs", "evidence", "origin"):
            self.assertTrue(torch.equal(getattr(ref, name), getattr(new, name)), name)
        self.assertGreater(int((ref.n_obs > 0).sum()), 0)
        self.assertTrue(torch.equal(oref.occ, onew.occ))
        self.assertGreater(int(oref.occ.sum()), 0)


class SlabDistanceTest(unittest.TestCase):
    def test_nosync_equals_filter_slab_distance(self):
        from motar_vnext import safety_filter as SF
        g = torch.Generator().manual_seed(5)
        N, X, Y = 4, 64, 64
        occ = torch.rand(N, X, Y, generator=g) > 0.97
        unk = torch.rand(N, X, Y, generator=g) > 0.9
        origin = torch.randint(-40, 40, (N, 2), generator=g)
        pts = (origin[:, None, :].float() + torch.rand(N, 3000, 2, generator=g) * 70 - 3) * 0.1
        ref = SF.slab_distance([occ, unk], origin, 0.1, pts, 0.3, outside=(False, True))
        new = GP.slab_distance_nosync([occ, unk], origin, 0.1, pts, 0.3, outside=(False, True))
        for a, b in zip(ref, new):
            self.assertTrue(torch.equal(a, b))
        self.assertGreater(int((ref[0] < 0.3).sum()), 0)                       # non-vacuous
        bad = GP.slab_distance_nosync([occ, unk], origin + 1, 0.1, pts, 0.3, outside=(False, True))
        self.assertFalse(torch.equal(ref[0], bad[0]))                           # negative control


class OccupancyCertTest(unittest.TestCase):
    def test_equal_to_all_bar_reference(self):
        g = torch.Generator().manual_seed(1)
        N = 6
        sc = S.random_bar_scene(N, 260, 20.0, (0.10, 0.15), generator=g)
        lm = LM.LocalMap(N)
        p = (torch.rand(N, 3, generator=g) * 2 - 1) * 15
        p[:, 2] = 1.5
        p[:3, 0] = sc.bar_xy[:3, 0, 0] + 3.25                                 # a bar on the window border
        p[:3, 1] = sc.bar_xy[:3, 0, 1]
        lm.reset(torch.arange(N), p)
        prims = {"kind": "cylinder", "xy": sc.bar_xy, "r": sc.bar_r, "z_lo": torch.zeros_like(sc.bar_h), "z_hi": sc.bar_h}
        ref, _ = TE.gt_window_occupancy(lm, prims)
        new, ovf = GP.gt_window_occupancy_cert(lm, prims)
        self.assertTrue(torch.equal(ref, new))
        self.assertFalse(bool(ovf.any()))
        self.assertGreater(int(ref.sum()), 0)
        r2 = sc.bar_r.clone()
        r2[torch.arange(N), (sc.bar_xy - p[:, None, :2]).norm(dim=-1).argmin(-1)] = 0
        bad, _ = GP.gt_window_occupancy_cert(lm, dict(prims, r=r2))
        self.assertFalse(torch.equal(ref, bad))


class BatchedBenchTest(unittest.TestCase):
    def test_level_a_legacy_equals_run_batch(self):
        cfg = BB.BenchConfig(num_envs=2, seed=3, behaviour="teacher",
                             filter_cfg=replace(BB.BenchConfig().filter_cfg, level="R6"))
        ref = BB.run_batch(cfg, max_steps=12)
        new = BBB.run_batch_batched(cfg, rng="legacy", max_steps=12)
        self.assertTrue(_eq(ref, new))
        # negative control: another seed differs
        other = BBB.run_batch_batched(replace(cfg, seed=4), rng="legacy", max_steps=12)
        self.assertFalse(_eq(ref, other))

    def test_counter_env_independent_of_batch(self):
        cfg = BB.BenchConfig(num_envs=3, seed=11, filter_cfg=replace(BB.BenchConfig().filter_cfg, level="R6"))
        a = BBB.run_batch_batched(cfg, rng="counter", max_steps=12, record=True, sync_every=5)
        b = BBB.run_batch_batched(replace(cfg, num_envs=1), rng="counter", env_offset=2, max_steps=12, record=True,
                                  sync_every=5)
        for k in ("mode", "reason", "cmd", "det_valid"):
            self.assertTrue(torch.equal(a["decisions"][k][:, 2:3], b["decisions"][k]), k)
        self.assertGreater(a["decisions"]["mode"].numel(), 0)
        for k in ("tau_v", "min_clear", "range_scale"):                       # scene-dependent per-env values
            self.assertTrue(torch.equal(a[k][2:3], b[k]), k)
        self.assertNotEqual(float(a["tau_v"][0]), float(a["tau_v"][1]))          # negative control: envs differ



class CounterOnlyPartsTest(unittest.TestCase):
    """Review r1 P2-3: direct tests of the counter-path replacements against their originals."""

    def _scene(self, N=3, seed=2):
        g = torch.Generator().manual_seed(seed)
        sc = S.random_bar_scene(N, 205, 20.0, (0.10, 0.15), generator=g)
        sc.target_p = torch.tensor([[3.0, 1.0, 1.5]]).repeat(N, 1) + torch.rand(N, 3, generator=g)
        return sc, g

    def test_raycast_ew_equals_raycast(self):
        sc, g = self._scene()
        o = torch.tensor([[0.0, 0.0, 1.5]]).repeat(3, 1)
        d = torch.randn(3, 2000, 3, generator=g)
        d = d / d.norm(dim=-1, keepdim=True)
        r0, k0, b0 = S.raycast(sc, o, d, max_range=20.0)
        r1, k1, b1 = GP.raycast_ew(sc, o, d, max_range=20.0, elem_budget=50_000)
        self.assertTrue(torch.equal(k0, k1) and torch.equal(b0, b1))
        fin = torch.isfinite(r0)
        self.assertTrue(torch.equal(fin, torch.isfinite(r1)))
        # NOT bit-identical. The float32 quadratic disc = b^2 - 4ac cancels |oc|^2 (~100 m^2) against r^2 (~0.01 m^2),
        # so an ulp change in b (CPU einsum/bmm vs element-wise products) moves far-bar ranges by ~1e-4 m. Measured
        # 2026-12-04: 98.3 % of finite rays within 1e-5 m, max 2.05e-4 m; hit kinds and bar ids identical.
        dif = (r0[fin] - r1[fin]).abs()
        self.assertGreaterEqual(float((dif <= 1e-5).float().mean()), 0.95)
        self.assertLess(float(dif.max()), 1e-3)
        self.assertGreater(int((k0 == S.HIT_BAR).sum()), 0)
        sc2, _ = self._scene(seed=3)
        r2, _, _ = GP.raycast_ew(sc2, o, d, max_range=20.0)
        self.assertFalse(torch.equal(torch.nan_to_num(r1, posinf=-1), torch.nan_to_num(r2, posinf=-1)))  # negative control

    def test_emulate_noise_equals_emulate(self):
        from motar_vnext import detector_emulator as DE, geometry as G
        sc, _ = self._scene(N=64)
        cam = G.PinholeCamera()
        cfg = DE.DetectorConfig()
        o = torch.zeros(64, 3)
        o[:, 2] = 1.5
        yaw = torch.atan2(sc.target_p[:, 1], sc.target_p[:, 0])
        q = G.quat_from_euler(torch.zeros(64), torch.zeros(64), yaw)
        origin, R = G.camera_pose_O(cam, o, q)
        los = DE.bar_scene_los(sc)
        rs = torch.ones(64)
        g1 = torch.Generator().manual_seed(9)
        ref = DE.emulate(cfg, cam, sc.target_p, sc.target_half, origin, R, los, rs, generator=g1)
        g2 = torch.Generator().manual_seed(9)
        noise = {"n_det": torch.rand(64, generator=g2), "n_box": torch.randn(64, 3, generator=g2),
                 "n_conf": torch.randn(64, generator=g2), "n_fp": torch.rand(64, generator=g2),
                 "n_fpbox": torch.rand(64, 4, generator=g2)}
        new = GP.emulate_noise(cfg, cam, sc.target_p, sc.target_half, origin, R, los, rs, noise)
        for f in ("detected", "u", "v", "w", "h", "conf", "clipped"):
            self.assertTrue(torch.equal(getattr(ref, f), getattr(new, f)), f)
        self.assertGreater(int(ref.detected.sum()), 0)
        noise["n_det"] = 1.0 - noise["n_det"]
        bad = GP.emulate_noise(cfg, cam, sc.target_p, sc.target_half, origin, R, los, rs, noise)
        self.assertFalse(torch.equal(ref.detected, bad.detected))                 # negative control

    def test_mixed_teacher_mask_path_equals_run_batch(self):
        """BatchedPipeline._command with a per-env mixed teacher mask (mask_hint None) == VNextPipeline._command."""
        class Req:
            def __call__(self, step, out, pipe, sim):
                v, yr = pipe.motion_a(out)
                n = v.shape[0]
                mask = (torch.arange(n) + step) % 2 == 0
                return BB.BenchRequest(v, yr, mask, torch.zeros(n, dtype=torch.bool), torch.ones(n, dtype=torch.bool))
        cfg = BB.BenchConfig(num_envs=2, seed=5, filter_cfg=replace(BB.BenchConfig().filter_cfg, level="R6"))
        ref = BB.run_batch(cfg, max_steps=10, requester_hook=Req())
        new = BBB.run_batch_batched(cfg, rng="legacy", max_steps=10, requester_hook=Req())
        self.assertTrue(_eq(ref, new))
        self.assertGreater(int(ref["alive_steps"].sum()), 0)

    def test_tape_equals_online_target_and_is_isolated(self):
        cfg = BB.BenchConfig(num_envs=2, seed=7)
        prep = BBB.prepare_counter_scene(cfg, 0, 120)
        sc = prep["scene"]
        mt = GP.BatchedRouteTarget(1, cfg.moving_target_cfg, seed=cfg.seed + BB.STREAM_TARGET, env_gids=[1])
        ah = torch.full((1, 2), cfg.arena_half_m)
        u = RNG.CounterRNG(cfg.seed, torch.arange(2)).uniform("target_speed", 0)[1:2]
        mt.reset_with_speed_u(torch.arange(1), sc.target_p[1:2], sc.bar_xy[1:2], sc.bar_r[1:2, :, None].expand(-1, -1, 2),
                              -ah, ah, prep["t_sup"], u)
        online = [mt.p.clone()] + [mt.step(cfg.dt, torch.ones(1, dtype=torch.bool))[0].clone() for _ in range(120)]
        self.assertTrue(torch.equal(torch.stack(online)[:, 0], prep["tape"][0][:, 1]))
        self.assertGreater(float((prep["tape"][0][-1, 1] - prep["tape"][0][0, 1]).norm()), 1.0)   # it moves
        before = BBB.scene_digest(prep)
        r = BBB.run_batch_batched(cfg, rng="counter", max_steps=20, prepared=prep, route_fail="exclude")
        self.assertEqual(BBB.scene_digest(prep), before)                    # the run never mutates the prepared scene
        self.assertEqual(list(r["scene_digest"]), before)                   # and reports the start-of-run digest
        alone = BBB.prepare_counter_scene(replace(cfg, num_envs=1), 1, 120)                    # env 1 alone
        self.assertEqual(BBB.scene_digest(alone)[0], BBB.scene_digest(prep)[1])
        self.assertNotEqual(BBB.scene_digest(prep)[0], BBB.scene_digest(prep)[1])



class DeterministicBeliefTest(unittest.TestCase):
    """gpu_port.DeterministicPresenceBelief (S0 of the student run plan, 2026-12-05): equals PresenceBelief.update bit
    for bit on the CPU (same addition order as scatter_add_), on random beliefs, regions, detections and occluders,
    with 1 and several transport substeps; a perturbed input changes the result (non-vacuous)."""

    def test_equals_original_on_cpu(self):
        g = torch.Generator().manual_seed(11)
        N = 3
        for dt in (0.1, 1.3):
            ref, new = B.PresenceBelief(N), B.PresenceBelief(N)
            new.__class__ = GP.DeterministicPresenceBelief
            logp = torch.randn(N, ref.n * ref.n, generator=g) * 3.0
            region = torch.rand(N, ref.n * ref.n, generator=g) > 0.1
            for b_ in (ref, new):
                b_.logp, b_.region = logp.clone(), region.clone()
            occ = B.OccluderMap2D(N)
            occ.occ = torch.rand(occ.occ.shape, generator=g) > 0.97
            seen = torch.rand(N, ref.n * ref.n, generator=g) > 0.5
            det = torch.tensor([True, False, False])
            for _ in range(3):
                ref.update(seen, det, dt, occluder=occ)
                new.update(seen, det, dt, occluder=occ)
                self.assertTrue(torch.equal(ref.logp, new.logp))
            other = B.PresenceBelief(N)
            other.__class__ = GP.DeterministicPresenceBelief
            other.logp, other.region = logp.clone(), region.clone()
            other.update(~seen, det, dt, occluder=occ)
            self.assertFalse(torch.equal(other.logp, new.logp))


if __name__ == "__main__":
    unittest.main()
