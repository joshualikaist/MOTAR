"""N1 bench additions: search speed floor, crash class, path length, and prefix equivalence of long episodes (the
first 600 steps of a 120 s episode equal the 60 s episode: target tape, RNG streams, observations, actions)."""

import dataclasses
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext import scene as S
from tools import vnext_search_train as STV
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD

CELL = (142001, 170, 0)


def plan():
    return STV.check_plan(STV.plan_for_mode(STV.canonical_plan(), False), False)


def cell_cfg(n, seed=CELL[0], bars=CELL[1], **kw):
    p = plan()
    return dataclasses.replace(SI.bench_cfg(seed, bars, n), reward_cfg=STV.reward_config(p, 'CTRL'),
                               outcome_cfg=STV.outcome_config(p), planner_cfg=STV.planner_config(p), **kw)


class SpeedFloorTest(unittest.TestCase):
    def test_floor_rule(self):
        modes = torch.tensor([PA.SEARCH, PA.RE_SEARCH, PA.SEARCH, PA.SEARCH, PA.SCAN, PA.CONFIRM, PA.OBSERVE,
                              PA.FINAL, PA.HOLD, PA.RECOVER])
        n = len(modes)
        v = torch.zeros(n, 3)
        v[:, 0], v[:, 2] = 0.3, 0.2
        v[2, :2] = torch.tensor([0.0, 0.0])
        v[3, :2] = torch.tensor([1.5, 1.0])
        yaw = torch.full((n,), 0.5)
        out = BB.search_speed_floor(v, modes, yaw, 1.2)
        sp = out[:, :2].norm(dim=-1)
        self.assertTrue(torch.allclose(sp[:2], torch.full((2,), 1.2)))
        self.assertTrue(torch.allclose(out[0, :2] / 1.2, torch.tensor([1.0, 0.0])))
        self.assertTrue(torch.allclose(out[2, :2], 1.2 * torch.tensor([math.cos(0.5), math.sin(0.5)])))
        self.assertTrue(torch.equal(out[3], v[3]))                    # already faster
        self.assertTrue(torch.equal(out[4:], v[4:]))                  # SCAN and every tracking / D mode untouched
        self.assertTrue(torch.equal(out[:, 2], v[:, 2]))
        self.assertIs(BB.search_speed_floor(v, modes, yaw, None), v)
        for bad in (0.0, -1.0, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                BB.check_speed_floor(bad)


class SurfaceClassTest(unittest.TestCase):
    def test_classes(self):
        sc = S.BarScene(torch.tensor([[[0.0, 0.0], [5.0, 0.0], [0.0, 5.0]]]), torch.tensor([[0.15, 0.15, 0.3]]),
                        torch.full((1, 3), 3.0), torch.tensor([[20.0, 20.0, 1.5]]), torch.tensor([[0.1, 0.1, 0.04]]),
                        True, 2.9)
        cases = [((0.25, 0.0, 1.5), 0), ((5.2, 0.0, 1.5), 0), ((0.0, 5.35, 1.5), 3), ((2.5, 2.5, 0.05), 1),
                 ((2.5, 2.5, 2.85), 2)]
        for p, want in cases:
            got = int(BB.surface_class(sc, torch.tensor([p]), 1)[0])
            self.assertEqual(BB.CRASH_CLASS_NAMES[got], BB.CRASH_CLASS_NAMES[want], p)
        dyn = torch.tensor([0.01])
        self.assertEqual(int(BB.surface_class(sc, torch.tensor([(2.5, 2.5, 1.5)]), 1, dyn)[0]), 3)
        self.assertEqual(int(BB.surface_class(sc, torch.tensor([(2.5, 2.5, 0.05)]), 0)[0]), 1)


def same(a, b):
    if a.shape != b.shape or a.dtype != b.dtype:
        return False
    if a.is_floating_point():
        return torch.equal(a.isnan(), b.isnan()) and torch.equal(torch.nan_to_num(a), torch.nan_to_num(b))
    return torch.equal(a, b)


def moving_cfg(n):
    """Planner A without the start-up scan and slower than the floor, so the floor acts within a few seconds."""
    cfg = cell_cfg(n)
    return dataclasses.replace(cfg, planner_cfg=dataclasses.replace(cfg.planner_cfg, scan_enable=False,
                                                                    v_search_mps=0.5))


def ring_hook(scene):
    """24 pillars on a 1.6 m ring around the start: any straight flight hits one."""
    ang = torch.arange(24) * (2 * math.pi / 24)
    scene.bar_xy[:, :24] = torch.stack([1.6 * torch.cos(ang), 1.6 * torch.sin(ang)], -1)
    scene.bar_r[:, :24] = 0.15


class OneThread(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)


class BenchRecordsTest(OneThread):
    def test_crash_class_and_path(self):
        cfg = dataclasses.replace(SI.bench_cfg(7, 60, 2, level='OFF'), behaviour='reckless', episode_s=4.0,
                                  moving_obstacles=0)
        res = BB.run_batch(cfg, filter_level='OFF', scene_hook=ring_hook)
        self.assertTrue(bool((res['outcome'] == OR.CRASH).all()), res['outcome'])
        self.assertEqual(res['crash_class'].tolist(), [0, 0])
        self.assertEqual(BB.crash_class_counts(res), dict(pillar=2, floor=0, ceiling=0, moving_obstacle=0))
        self.assertTrue(bool((res['path_m'] > 1.0).all()) and bool((res['path_m'] < 3.0).all()), res['path_m'])
        hover = BB.run_batch(dataclasses.replace(cfg, behaviour='hover', episode_s=1.0), filter_level='OFF')
        self.assertEqual(hover['crash_class'].tolist(), [-1, -1])

    def test_floor_reference_and_batched_legacy_equal(self):
        """The CPU reference bench and the batched bench (legacy RNG) stay byte-equal with the floor on; the floor
        changes the flight; floor None equals no floor."""
        cfg = dataclasses.replace(moving_cfg(2), episode_s=3.0)
        on = BB.run_batch(cfg, search_speed_floor_mps=1.2)
        on_b = BBB.run_batch_batched(cfg, rng='legacy', search_speed_floor_mps=1.2)
        compared = 0
        for key, value in on.items():
            if isinstance(value, torch.Tensor):
                self.assertTrue(same(value, on_b[key]), key)
                compared += 1
        self.assertGreater(compared, 30)
        off = BB.run_batch(cfg)
        off_none = BB.run_batch(cfg, search_speed_floor_mps=None)
        for key, value in off.items():
            if isinstance(value, torch.Tensor):
                self.assertTrue(same(value, off_none[key]), key)
        self.assertTrue(bool((on['path_m'] > off['path_m']).all()) and float(on['path_m'].max()) > 1.0,
                        (on['path_m'], off['path_m']))

    def test_reference_bench_prefix(self):
        """bench.run_batch: per-step trace of a 3 s episode equals the first 30 steps of a 6 s one."""
        cfg = moving_cfg(2)
        short, long = {}, {}
        BB.run_batch(dataclasses.replace(cfg, episode_s=3.0), trace=short, search_speed_floor_mps=1.2)
        BB.run_batch(dataclasses.replace(cfg, episode_s=6.0), trace=long, search_speed_floor_mps=1.2)
        self.assertEqual(len(short['p']), 30)
        for key, rows in short.items():
            for t, row in enumerate(rows):
                self.assertTrue(torch.equal(row, long[key][t]), (key, t))


class MovingObstacleDrawsTest(OneThread):
    """moving_obstacles 0 with moving_obstacle_draws 2 keeps every scene element of the obstacles-on scene except the
    obstacles: static bars, target start and route, start pose and every later random draw."""

    def assert_records(self, a, b):
        self.assertEqual(sorted(a), sorted(b))
        for key in a:
            if isinstance(a[key], dict):
                self.assert_records(a[key], b[key])
            elif 'wall' not in key:
                self.assertTrue(same(torch.as_tensor(a[key]), torch.as_tensor(b[key])), key)

    def test_counts(self):
        self.assertEqual(BB.dynobs_count(BB.BenchConfig()), 2)
        self.assertEqual(BB.dynobs_count(BB.BenchConfig(moving_obstacles=0, moving_obstacle_draws=2)), 2)
        self.assertEqual(BB.dynobs_count(BB.BenchConfig(moving_obstacles=0)), 0)
        for bad in (dict(moving_obstacle_draws=2), dict(moving_obstacles=-1), dict(moving_obstacles=0,
                                                                                    moving_obstacle_draws=-1)):
            with self.assertRaises(ValueError):
                BB.dynobs_count(BB.BenchConfig(**bad))

    def test_counter_scene(self):
        steps, n = 80, 6
        on = BBB.prepare_counter_scene(cell_cfg(n), CELL[2], steps)
        off = BBB.prepare_counter_scene(cell_cfg(n, moving_obstacles=0, moving_obstacle_draws=2), CELL[2], steps)
        self.assertIsNotNone(on['dynobs'])
        self.assertIsNone(off['dynobs'])
        self.assertEqual(off['scene'].bar_xy.shape[1], CELL[1])
        self.assertEqual(on['scene'].bar_xy.shape[1], CELL[1] + 2)
        for key in ('bar_xy', 'bar_r', 'bar_h'):
            self.assertTrue(torch.equal(getattr(on['scene'], key)[:, :CELL[1]], getattr(off['scene'], key)), key)
        for key in ('target_p', 'target_half'):
            self.assertTrue(torch.equal(getattr(on['scene'], key), getattr(off['scene'], key)), key)
        for key in ('phase', 'yaw0', 'start_occluded', 'start_outfov', 't_sup'):
            self.assertTrue(torch.equal(torch.as_tensor(on[key]), torch.as_tensor(off[key])), key)
        for a, b in zip(on['tape'], off['tape']):
            self.assertTrue(torch.equal(a, b))
        self.assert_records(on['target_records'], off['target_records'])

    def test_reference_bench_and_legacy(self):
        """bench.run_batch: same static scene, realism-generator state after setup and target route (12 envs x 300
        steps) with the obstacles drawn only; the batched bench (legacy RNG) stays byte-equal to it."""
        envs, route_steps = 12, 300
        seen = {}
        orig_sky = BB.REAL.sky_false_ranges

        def hook(name):
            def capture(scene, mtgt, dynobs):
                alive = torch.ones(envs, dtype=torch.bool)
                route = torch.stack([mtgt.step(0.1, alive)[0].clone() for _ in range(route_steps)])
                seen[name] = dict(bar_xy=scene.bar_xy.clone(), bar_r=scene.bar_r.clone(), target_p=scene.target_p.clone(),
                                  dynobs=dynobs, route=route)
            return capture

        def run(cfg, name):
            def sky(rng, mask, generator, p):
                seen.setdefault(name + "_g_real", generator.get_state().clone())
                return orig_sky(rng, mask, generator, p)
            BB.REAL.sky_false_ranges = sky
            try:
                return BB.run_batch(cfg, simulation_hook=hook(name))
            finally:
                BB.REAL.sky_false_ranges = orig_sky

        cfg = dataclasses.replace(cell_cfg(envs), episode_s=0.3)
        off_cfg = dataclasses.replace(cfg, moving_obstacles=0, moving_obstacle_draws=2)
        on, off = run(cfg, 'on'), run(off_cfg, 'off')
        self.assertIsNone(seen['off']['dynobs'])
        self.assertTrue(torch.equal(seen['on']['bar_xy'][:, :CELL[1]], seen['off']['bar_xy']))
        self.assertTrue(torch.equal(seen['on']['bar_r'][:, :CELL[1]], seen['off']['bar_r']))
        self.assertTrue(torch.equal(seen['on']['target_p'], seen['off']['target_p']))
        self.assertTrue(torch.equal(seen['on_g_real'], seen['off_g_real']), 'realism generator state after setup')
        moved = (seen['on']['route'][-1] - seen['on']['route'][0]).norm(dim=-1)
        self.assertTrue(bool((moved > 1.0).all()), moved)
        self.assertTrue(torch.equal(seen['on']['route'], seen['off']['route']), 'target route')
        self.assert_records(on['target_records'], off['target_records'])
        short = dataclasses.replace(off_cfg, num_envs=2, episode_s=1.0)
        reference, legacy = BB.run_batch(short), BBB.run_batch_batched(short, rng='legacy')
        compared = 0
        for key, value in reference.items():
            if isinstance(value, torch.Tensor):
                self.assertTrue(same(value, legacy[key]), key)
                compared += 1
        self.assertGreater(compared, 30)

    def test_tape_digests(self):
        g = torch.Generator().manual_seed(3)
        P, V = torch.rand(1201, 3, 3, generator=g), torch.rand(1201, 3, 3, generator=g)
        long = (P, V, torch.tensor([599, 600, 1201]))
        short = (P[:601].clone(), V[:601].clone(), torch.tensor([599, 601, 601]))
        self.assertEqual(SRD.tape_digests(long, 600), SRD.tape_digests(short))
        self.assertEqual(SRD.tape_digests(short, 600), SRD.tape_digests(short))
        self.assertNotEqual(SRD.tape_digests(long), SRD.tape_digests(short))
        changed = (P.clone(), V, long[2])
        changed[0][300, 1, 0] += 1e-6
        a, b = SRD.tape_digests(long, 600), SRD.tape_digests(changed, 600)
        self.assertEqual([x == y for x, y in zip(a, b)], [True, False, True])
        moved_fail = (P, V, torch.tensor([598, 600, 1201]))
        self.assertNotEqual(SRD.tape_digests(moved_fail, 600)[0], a[0])


class PrefixEquivalenceTest(OneThread):
    """The production cell path (vnext_success_replay.cell, counter RNG, prepared tape, deterministic actor):
    a 120 s cell's first 600 steps equal the 60 s cell, step by step."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        p = plan()
        cls.updater = STV.new_updater(p, 'cpu')
        n = 2
        spec = dict(seed=CELL[0], bars=CELL[1], n=n, offset=CELL[2])
        cls.records, cls.prepared = {}, {}
        for steps in (600, 1200):
            cfg = dataclasses.replace(SI.bench_cfg(spec['seed'], spec['bars'], n), compute_critic=True,
                                      reward_cfg=STV.reward_config(p, 'CTRL'), outcome_cfg=STV.outcome_config(p),
                                      planner_cfg=STV.planner_config(p), episode_s=steps * 0.1)
            prepared = BBB.prepare_counter_scene(cfg, spec['offset'], steps)
            cls.prepared[steps] = prepared
            record, _, small, _ = SRD.cell(cls.updater, spec, 'cpu', out, 'T%d' % steps, stochastic=False,
                                           steps=steps, prepared=prepared, reward_cfg=STV.reward_config(p, 'CTRL'),
                                           outcome_cfg=STV.outcome_config(p), planner_cfg=STV.planner_config(p),
                                           kernel_log=lambda path: 0, episode_extras=True)
            cls.records[steps] = (record, small)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_tape_prefix(self):
        a, b = self.prepared[600]['tape'], self.prepared[1200]['tape']
        self.assertTrue(torch.equal(a[0], b[0][:601]) and torch.equal(a[1], b[1][:601]))
        self.assertTrue(torch.equal(a[2] <= 599, b[2] <= 599))
        for key in ('bar_xy', 'bar_r', 'bar_h', 'target_p', 'target_half'):
            self.assertTrue(torch.equal(getattr(self.prepared[600]['scene'], key),
                                        getattr(self.prepared[1200]['scene'], key)), key)

    def test_per_step_telemetry_prefix(self):
        short, long = self.records[600][1], self.records[1200][1]
        self.assertEqual(short['alive'].shape[0], 600)
        self.assertGreaterEqual(long['alive'].shape[0], 600)
        self.assertTrue(bool(short['alive'][599].any()), 'no episode reaches 60 s: the prefix test is vacuous')
        timeout_now = short['outcome'][599] == OR.TIMEOUT
        compared = 0
        for key, value in short.items():
            if key in ('prior_route_excluded', 'valid_alive', 'valid_done', 'native_done', 'outcome', 'rewards',
                       'reward_term_simple_timeout'):
                continue
            np.testing.assert_array_equal(value, long[key][:600], err_msg=key)
            compared += 1
        self.assertGreater(compared, 20)
        np.testing.assert_array_equal(short['outcome'][:599], long['outcome'][:599])
        np.testing.assert_array_equal(np.where(timeout_now, OR.NONE, short['outcome'][599]), long['outcome'][599])
        np.testing.assert_array_equal(short['rewards'][:599], long['rewards'][:599])

    def test_episode_records_by_60s(self):
        rs, rl = self.records[600][0], self.records[1200][0]
        ps, pl = rs['per_env'], rl['per_env']
        for e, outcome in enumerate(ps['native_outcome']):
            if outcome == OR.TIMEOUT:
                self.assertGreater(pl['t_end'][e], 60.0 - 1e-6)
            else:
                self.assertEqual((pl['native_outcome'][e], pl['t_end'][e]), (outcome, ps['t_end'][e]))
            self.assertEqual(pl['t_first_det'][e] if ps['t_first_det'][e] == ps['t_first_det'][e] else None,
                             ps['t_first_det'][e] if ps['t_first_det'][e] == ps['t_first_det'][e] else None)
        self.assertEqual(rs['scene_digest'] == rl['scene_digest'], False)
        extra = rl['per_env_extra']
        self.assertEqual(sorted(extra), ['crash_class', 'path_m', 'route_fail_step', 't_success', 'tape_prefix_sha256',
                                        'tape_sha256'])
        self.assertTrue(all(p > 0 for p in extra['path_m']))
        self.assertTrue(all(x >= rs['per_env_extra']['path_m'][e] - 1e-6 for e, x in enumerate(extra['path_m'])))
        self.assertEqual(rl['table']['crash_class_counts'], rl['crash_class_counts'])
        self.assertEqual(rs['per_env_extra']['tape_prefix_sha256'], rl['per_env_extra']['tape_prefix_sha256'])
        self.assertEqual(rs['per_env_extra']['tape_prefix_sha256'], rs['per_env_extra']['tape_sha256'])
        self.assertNotEqual(rs['per_env_extra']['tape_sha256'], rl['per_env_extra']['tape_sha256'])


if __name__ == '__main__':
    unittest.main()
