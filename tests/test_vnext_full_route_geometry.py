"""Full initialization geometry controls; pure CPU, no simulator imports."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

import torch

from motar_vnext import bench, moving_target as MT, realism


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("vnext_full_geometry_cpu", str(
    ROOT / "aerial_gym/task/navrl_task/navrl_vnext.py"))
VN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VN)


class FullRouteGeometryTest(unittest.TestCase):
    def runtime(self, centre):
        rt = object.__new__(VN.VNextRuntime)
        rt.dev = torch.device("cpu")
        rt.mt_cfg, rt.mt_support = MT.MovingTargetConfig(), .15
        rt.mt = mock.Mock()
        rt.mt.start_fallback = torch.zeros(1, dtype=torch.long)
        rt.mt_init = torch.zeros(1, dtype=torch.bool)
        rt.stats = {"target_static_fallback": 0}
        rt.g = {"tmotion": torch.Generator().manual_seed(3)}
        rt.b_min, rt.b_max = torch.tensor([[-20., -20., 0.]]), torch.tensor([[20., 20., 3.]])
        rt.dynobs = realism.MovingObstacles(1, 1, rt.b_min[:, :2], rt.b_max[:, :2],
                                           torch.Generator().manual_seed(9), "cpu")
        rt.dynobs.centre[:] = torch.tensor(centre)
        rt.dynobs.phase[:] = torch.pi / 2
        rt.t = 0.
        task = SimpleNamespace(target_position=torch.tensor([[0., 0., 1.5]]), obs_dict={
            "robot_position": torch.tensor([[-10., -10., 1.5]]),
            "obstacle_position": torch.zeros(1, 0, 3),
            "asset_collision_half_extents": torch.zeros(1, 0, 3)})
        task._bar_offset = task.n_bars_active = 0
        return rt, task

    def test_swept_placement_rejects_instantaneous_false_positive(self):
        rt, task = self.runtime([1.75, 1.1])
        candidates = torch.tensor([[[0., 0., 1.5], [-5., -5., 1.5]]])
        with mock.patch.object(VN, "_modules", return_value=SimpleNamespace(torch=torch, MT=MT)):
            instant = rt._clear(candidates, *rt.boxes(task), rt.b_min, rt.b_max)
            swept = rt._clear(candidates, *rt.route_boxes(task), rt.b_min, rt.b_max)
        self.assertEqual(instant.tolist(), [[True, True]])
        self.assertEqual(swept.tolist(), [[False, True]])

    def test_initialization_never_teleports_near_or_far_obstacles(self):
        for centre in ([1.5, 0.], [5., 5.]):
            rt, task = self.runtime(centre)
            before = rt.dynobs.centre.clone()
            with mock.patch.object(VN, "_modules", return_value=SimpleNamespace(torch=torch, MT=MT)):
                rt._init_routes(task, torch.tensor([0]))
            self.assertTrue(torch.equal(rt.dynobs.centre, before))
            args = rt.mt.reset.call_args[0]
            self.assertTrue(torch.equal(args[2], before))
            torch.testing.assert_close(args[3], torch.tensor([[[.9, .3]]]))
            self.assertTrue(rt.mt_init[0])

    def test_route_boxes_copy_and_leave_render_geometry_instantaneous(self):
        rt, task = self.runtime([5., 5.])
        before = rt.dynobs.centre.clone()
        with mock.patch.object(VN, "_modules", return_value=SimpleNamespace(torch=torch, MT=MT)):
            instant = rt.boxes(task)
            swept = rt.route_boxes(task)
            self.assertFalse(torch.equal(instant[0], swept[0]))
            swept[0].fill_(1000.)
            after = rt.boxes(task)
        self.assertTrue(torch.equal(instant[0], after[0]))
        self.assertTrue(torch.equal(before, rt.dynobs.centre))

    def test_bench_hook_captures_actual_post_route_full_geometry(self):
        captured = {}

        class Captured(Exception):
            pass

        def hook(scene, target, obstacles):
            captured.update(scene=scene, target=target, obstacles=obstacles)
            raise Captured()

        cfg = bench.BenchConfig(num_envs=2, num_bars=20, seed=103, target_motion="route",
                                moving_obstacles=2)
        with self.assertRaises(Captured):
            bench.run_batch(cfg, simulation_hook=hook)
        self.assertEqual(captured["scene"].bar_xy.shape[1], 22)
        self.assertEqual(captured["obstacles"].count, 2)
        self.assertTrue(bool(captured["target"].active.all()))
        self.assertTrue(torch.equal(captured["scene"].bar_xy[:, -2:], captured["obstacles"].centre))
        for e in range(2):
            self.assertEqual(len(captured["target"]._geo[e][0]),
                             int((captured["scene"].bar_r[e] > 0).sum()))
            torch.testing.assert_close(torch.as_tensor(captured["target"]._geo[e][0][-2:]),
                                       captured["obstacles"].centre[e].double())
        _, velocity = captured["target"].step(.1)
        self.assertTrue(bool((velocity.norm(dim=-1) > 0).all()))


if __name__ == "__main__":
    unittest.main()
