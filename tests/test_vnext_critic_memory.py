"""Exact critic occupancy point chunks; no CUDA or task-rule changes."""
import random
import unittest
from unittest import mock

import numpy as np
import torch

from motar_vnext import obs_builder as OB


def frozen_inside(bar_xy, bar_r, bar_h, z_ref, pts, centre, k_near=48):
    """Literal native formula, independent of the new closure/chunk branch."""
    d0 = (bar_xy - centre[:, None, :]).norm(dim=-1) - bar_r
    d0 = torch.where(bar_r > 0, d0, torch.full_like(d0, float('inf')))
    idx = torch.topk(d0, min(k_near, d0.shape[1]), dim=1, largest=False).indices
    bxy = torch.gather(bar_xy, 1, idx[..., None].expand(-1, -1, 2))
    br, bh = torch.gather(bar_r, 1, idx), torch.gather(bar_h, 1, idx)
    tall = (br > 0) & (bh >= (z_ref[:, None] - OB.MAP_Z_HALF_M))
    dd = (pts[:, :, None, :] - bxy[:, None, :, :]).norm(dim=-1)
    return ((dd <= br[:, None, :]) & tall[:, None, :]).any(-1)


class CriticMemoryTest(unittest.TestCase):
    def fixture(self, bars=55, points=259, dtype=torch.float32):
        g = torch.Generator().manual_seed(408)
        xy = torch.rand(3, bars, 2, generator=g, dtype=dtype)*4-2
        r = torch.full((3, bars), .2, dtype=dtype)
        h = torch.full((3, bars), 2., dtype=dtype)
        r[:, 1::7] = 0
        h[:, 2::7] = .5
        pts = torch.rand(3, points, 2, generator=g, dtype=dtype)*8-4
        if points and bars:
            pts[:, 0] = xy[:, 0]
        return xy, r, h, torch.full((3,), 1.5, dtype=dtype), pts, torch.zeros(3, 2, dtype=dtype)

    def test_exact_frozen_native_nondivisible_and_chunk_bounds(self):
        for dtype in (torch.float32, torch.float64):
            xy, r, h, z, pts, centre = self.fixture(dtype=dtype)
            expected = frozen_inside(xy, r, h, z, pts, centre)
            self.assertGreater(int(expected.sum()), 0)
            self.assertGreater(int((~expected).sum()), 0)
            for chunk in (0, 1, 7, 64, 256, 259, 512):
                actual = OB.discs_inside_fn(xy, r, h, z, point_chunk_size=chunk)(pts, centre)
                self.assertEqual(actual.dtype, torch.bool)
                self.assertTrue(torch.equal(actual, expected), (dtype, chunk))

    def test_radius_and_height_inclusive_boundaries(self):
        xy = torch.tensor([[[0., 0.], [3., 0.], [6., 0.]]])
        r = torch.tensor([[1., 1., 0.]])
        z = torch.tensor([1.5])
        h = torch.tensor([[1.5-OB.MAP_Z_HALF_M, 1.5-OB.MAP_Z_HALF_M, 2.]])
        boundary = torch.tensor(1.)
        inside = torch.nextafter(boundary, torch.tensor(0.))
        outside = torch.nextafter(boundary, torch.tensor(float('inf')))
        pts = torch.tensor([[[inside, 0.], [boundary, 0.], [outside, 0.], [3., 0.], [6., 0.]]])
        centre = torch.zeros(1, 2)
        expected = frozen_inside(xy, r, h, z, pts, centre)
        self.assertEqual(expected.tolist(), [[True, True, False, True, False]])
        for chunk in (0, 1, 2, 64):
            self.assertTrue(torch.equal(OB.discs_inside_fn(xy, r, h, z, point_chunk_size=chunk)(pts, centre), expected))
        h[:, 1] = torch.nextafter(h[:, 1], torch.full_like(h[:, 1], -float('inf')))
        self.assertFalse(bool(OB.discs_inside_fn(xy, r, h, z, point_chunk_size=2)(pts, centre)[0, 3]))

    def test_empty_points_missing_bars_and_noncontiguous_inputs(self):
        for bars, points in ((0, 11), (4, 0), (0, 0), (1, 11), (55, 25)):
            xy, r, h, z, pts, centre = self.fixture(bars, points)
            expanded = torch.zeros(3, points, 4)
            expanded[..., ::2] = pts
            pts = expanded[..., ::2]
            expected = frozen_inside(xy, r, h, z, pts, centre)
            for chunk in (0, 1, 8):
                actual = OB.discs_inside_fn(xy, r, h, z, point_chunk_size=chunk)(pts, centre)
                self.assertTrue(torch.equal(actual, expected))
                self.assertEqual(tuple(actual.shape), (3, points))

    def test_topk_once_and_input_rng_unchanged(self):
        xy, r, h, z, pts, centre = self.fixture()
        originals = [x.clone() for x in (xy, r, h, z, pts, centre)]
        trng, prng, nrng = torch.get_rng_state().clone(), random.getstate(), np.random.get_state()
        original = torch.topk
        with mock.patch.object(torch, 'topk', wraps=original) as topk:
            actual = OB.discs_inside_fn(xy, r, h, z, point_chunk_size=7)(pts, centre)
        self.assertEqual(topk.call_count, 1)
        self.assertGreater(int(actual.sum()), 0)
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(originals, (xy, r, h, z, pts, centre))))
        self.assertTrue(torch.equal(trng, torch.get_rng_state()))
        self.assertEqual(prng, random.getstate())
        now = np.random.get_state()
        self.assertEqual(nrng[0], now[0]); self.assertTrue(np.array_equal(nrng[1], now[1])); self.assertEqual(nrng[2:], now[2:])

    def test_crop_output_same_and_bar_selection_not_expanded(self):
        xy, r, h, z, _, centre = self.fixture(bars=60)
        p = torch.cat([centre, z[:, None]], -1)
        yaw = torch.tensor([0., .3, -2.1])
        expected = OB.gt_occupancy_crop(lambda pts, c: frozen_inside(xy, r, h, z, pts, c), p, yaw)
        actual = OB.gt_occupancy_crop(OB.discs_inside_fn(xy, r, h, z, point_chunk_size=256), p, yaw)
        self.assertTrue(torch.equal(actual, expected))
        self.assertGreater(int(actual.sum()), 0)
        # Explicit k_near=1 must retain that native selection, not use all bars.
        pts = xy.clone()
        self.assertTrue(torch.equal(OB.discs_inside_fn(xy, r, h, z, 1, point_chunk_size=3)(pts, centre),
                                    frozen_inside(xy, r, h, z, pts, centre, 1)))

    def test_invalid_chunk_rejected_with_positive_controls(self):
        xy, r, h, z, pts, centre = self.fixture()
        for value in (-1, 1.0, True, False, None, '256'):
            with self.assertRaises(ValueError, msg=repr(value)):
                OB.discs_inside_fn(xy, r, h, z, point_chunk_size=value)
        for value in (0, 1, 256):
            self.assertGreater(int(OB.discs_inside_fn(xy, r, h, z, point_chunk_size=value)(pts, centre).sum()), 0)


if __name__ == '__main__':
    unittest.main()
