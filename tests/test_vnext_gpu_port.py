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
        return all(_eq(a[k], b[k]) for k in a if k not in ("wall_s", "plan_wall_s", "rng", "env_offset", "device", "route_fail", "route_failed"))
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


if __name__ == "__main__":
    unittest.main()
