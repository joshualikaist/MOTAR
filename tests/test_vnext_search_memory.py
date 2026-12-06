"""Execution chunking must preserve frozen search scores, choices and state."""
import copy
import math
import subprocess
import unittest
from unittest.mock import patch

import torch
from motar_vnext import planner_a as PA


class Map:
    def window_lookup(self, blocked, points):
        return (points[..., 0] > 2.0) & (points[..., 1] < -0.5)


class Occluder:
    def los_blocked(self, positions, cells):
        return (positions[:, :, None, 0] < -0.25) & (cells[None, None, :, 1] > 2.0)


def frozen_search():
    source = subprocess.check_output(['git', 'show', 'b682a9ce:motar_vnext/planner_a.py'], text=True)
    namespace = dict(PA.__dict__)
    exec(compile(source, '<frozen-b682-search>', 'exec'), namespace)
    return namespace['LocalMotionA']._search


def compare_search(n=7, cells=64, chunk=1, device='cpu', zero=False, reference=None, measure=False):
    # Inputs are generated on CPU, then moved, leaving GPU random state alone.
    g = torch.Generator().manual_seed(1217)
    p = torch.randn(n, 3, generator=g).to(device)
    p[:, 2] = 1.5
    yaw = torch.linspace(-math.pi, math.pi, n, device=device)
    cxy = (torch.randn(cells, 2, generator=g) * 5).to(device)
    prob = torch.rand(n, cells, generator=g).to(device)
    prob /= prob.sum(-1, keepdim=True)
    if zero:
        prob.zero_()
    seen = (torch.rand(n, cells, generator=g) > .7).to(device)
    a = PA.LocalMotionA(n, device=device)
    a.futile = torch.randint(0, 20, (n, cells), generator=g, dtype=torch.uint8).to(device)
    a.prev_choice = (torch.arange(n, device=device) * 3) % (13 * 12)
    a.commit_until.fill_(1.5)
    b = copy.deepcopy(a)
    b.search_heading_chunk_size = chunk
    original_argmax = torch.Tensor.argmax
    scores = []
    def capture(tensor, *args, **kwargs):
        scores.append(tensor.detach().cpu().clone())
        return original_argmax(tensor, *args, **kwargs)
    rng = torch.get_rng_state().clone()
    cuda_rng = torch.cuda.get_rng_state(device).clone() if str(device).startswith('cuda') else None
    peaks = {}
    with patch.object(torch.Tensor, 'argmax', capture):
        if measure:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats(device)
        x = (reference or frozen_search())(a, .1, p, yaw, prob, cxy, seen, Map(), math.radians(86),
                                          occluder=Occluder(), blk=torch.zeros(1, device=device))
        if measure:
            torch.cuda.synchronize(device)
            peaks['native_peak_allocated'] = torch.cuda.max_memory_allocated(device)
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats(device)
        y = b._search(.1, p, yaw, prob, cxy, seen, Map(), math.radians(86),
                      occluder=Occluder(), blk=torch.zeros(1, device=device))
        if measure:
            torch.cuda.synchronize(device)
            peaks['chunked_peak_allocated'] = torch.cuda.max_memory_allocated(device)
    assert len(scores) == 2
    assert torch.equal(scores[0], scores[1]), 'full candidate scores differ'
    for one, two in zip(x, y):
        assert torch.equal(one, two), 'command or heading differs'
    for key in ['futile', 'prev_choice', 'commit_until', 'move_started']:
        assert torch.equal(getattr(a, key), getattr(b, key)), key
    assert torch.equal(rng, torch.get_rng_state())
    if cuda_rng is not None:
        assert torch.equal(cuda_rng, torch.cuda.get_rng_state(device))
    return {'n': n, 'cells': cells, 'chunk': chunk, 'scores': scores[0].numel(), 'exact': True, **peaks}


class SearchMemoryTest(unittest.TestCase):
    def test_native_default_matches_frozen(self):
        compare_search(chunk=0)

    def test_chunked_scores_commands_state_and_rng(self):
        for n in [1, 7]:
            for chunk in [1, 2, 5, 12, 20]:
                with self.subTest(n=n, chunk=chunk):
                    compare_search(n=n, chunk=chunk)

    def test_zero_mass_fallback_and_commitment(self):
        for chunk in [1, 5]:
            compare_search(chunk=chunk, zero=True)

    def test_invalid_execution_parameter(self):
        from motar_vnext.bench_batched import _run_batch_batched
        from motar_vnext.bench import BenchConfig
        for value in [-1, True, 1.5, '1']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                _run_batch_batched(BenchConfig(), search_heading_chunk_size=value)

    def test_driver_normalizes_bare_cuda_index(self):
        from tools.vnext_success_replay import configure_cuda_allocator
        with patch('torch.cuda.is_available', return_value=True), \
             patch('torch.cuda.current_device', return_value=0), \
             patch('torch.cuda.memory_allocated', return_value=0), \
             patch('torch.cuda.memory_reserved', return_value=0), \
             patch('torch.cuda.empty_cache'), \
             patch('torch.cuda.get_device_properties') as props, \
             patch('torch.cuda.set_per_process_memory_fraction') as setter:
            props.return_value.total_memory = 8 * 2**30
            record = configure_cuda_allocator({'cuda_allocator_fraction': .82}, 'cuda')
            self.assertEqual(record['device'], 'cuda:0')
            self.assertEqual(setter.call_args.kwargs['device'], torch.device('cuda:0'))

class LOSMemoryTest(unittest.TestCase):
    def test_small_budget_preserves_occlusion(self):
        from motar_vnext import gpu_port as GP
        oc = GP.SyncFreeOccluderMap2D(3, half_extent_m=20)
        middle = oc.n // 2
        oc.occ.reshape(3, oc.n, oc.n)[:, middle-2:middle+2, middle-1:middle+1] = True
        points = torch.tensor([[[-3., 0.], [0., -3.]], [[1., 1.], [4., 4.]], [[0., 0.], [-4., 4.]]])
        target = torch.stack([torch.linspace(-5, 5, 51), torch.linspace(5, -5, 51)], -1)
        original = oc.los_blocked(points, target)
        oc.execution_max_elems = 192
        chunked = oc.los_blocked(points, target)
        self.assertTrue(torch.equal(original, chunked))
        self.assertTrue(bool(original.any()))
        self.assertTrue(bool((~original).any()))

    def test_budget_rejects_invalid_and_accepts_positive(self):
        from motar_vnext import gpu_port as GP
        oc = GP.SyncFreeOccluderMap2D(1, half_extent_m=20)
        points = torch.zeros(1, 1, 2)
        target = torch.ones(3, 2)
        for value in [0, -1, True, 1.5]:
            oc.execution_max_elems = value
            with self.assertRaises(ValueError):
                oc.los_blocked(points, target)
        oc.execution_max_elems = 32
        self.assertEqual(tuple(oc.los_blocked(points, target).shape), (1, 1, 3))


if __name__ == '__main__':
    unittest.main()
