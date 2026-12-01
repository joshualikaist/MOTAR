"""CPU development contracts for measured-obstacle-bounded presence motion; no simulator or GT inputs."""
import pathlib
import sys
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext.belief import BeliefConfig, OccluderMap2D, PresenceBelief


def belief(nenv=1, half=3.0, cell=1.0, speed=1.5):
    b = PresenceBelief(nenv, BeliefConfig(half_extent_m=half, cell_m=cell, drone_speed_bound_mps=speed))
    b.reset(torch.arange(nenv))
    return b


def delta(b, xy):
    idx = ((b.centres[:, :2] - torch.tensor(xy)) ** 2).sum(-1).argmin()
    b.logp[:] = -float("inf")
    b.logp[:, idx] = 0
    return idx


def measure(occl, points, valid=True):
    """Insert surfaces through the production measured-depth interface, never a GT occupancy loader."""
    points = torch.tensor(points, dtype=torch.float32)
    origin = torch.zeros(occl.N, 3)
    xyz = torch.cat([points, torch.full((len(points), 1), 1.5)], -1)[None].expand(occl.N, -1, -1)
    ranges = xyz.norm(dim=-1)
    occl.update(origin, xyz / ranges[..., None], ranges, torch.full_like(ranges, valid, dtype=torch.bool))


def advance(b, occl=None, steps=1, dt=0.2):
    seen = torch.zeros_like(b.region)
    detected = torch.zeros(b.N, dtype=torch.bool)
    for _ in range(steps):
        b.update(seen, detected, dt, occluder=occl)


class MeasuredMotion(unittest.TestCase):
    def test_thin_measured_wall_and_open_corridor_control(self):
        closed, opened = belief(), belief()
        delta(closed, (-1.5, 0.5))
        delta(opened, (-1.5, 0.5))
        wall = OccluderMap2D(1, half_extent_m=3, cell_m=0.2)
        corridor = OccluderMap2D(1, half_extent_m=3, cell_m=0.2)
        ys = torch.arange(30) * 0.2 - 2.9
        measure(wall, [[0.1, float(y)] for y in ys])
        measure(corridor, [[0.1, float(y)] for y in ys if abs(float(y)) > 0.8])
        # No belief centre is occupied: centre-only downsampling would miss this wall completely.
        ci, _ = wall._idx(closed.centres[:, :2])
        self.assertEqual(int(wall.occ[:, ci].sum()), 0)
        advance(closed, wall, steps=60)
        advance(opened, corridor, steps=60)
        right = closed.centres[:, 0] > 0
        self.assertEqual(float(closed.prob()[:, right].sum()), 0.0)
        self.assertGreater(float(opened.prob()[:, right].sum()), 0.05)
        self.assertTrue(torch.allclose(closed.prob().sum(-1), torch.ones(1), atol=1e-6))

    def test_diagonal_corner_and_open_control(self):
        closed, opened = belief(half=1), belief(half=1)
        source = delta(closed, (-0.5, -0.5))
        delta(opened, (-0.5, -0.5))
        wall = OccluderMap2D(1, half_extent_m=1, cell_m=0.1)
        measure(wall, [[0.05, -0.5], [-0.5, 0.05]])
        advance(closed, wall, steps=10)
        advance(opened, steps=10)
        self.assertEqual(float(closed.prob()[0, source]), 1.0)
        self.assertEqual(float(closed.prob()[0, -1]), 0.0)
        self.assertGreater(float(opened.prob()[0, -1]), 0.1)

    def test_boundary_mass_and_nominal_jump_rate_before_normalisation(self):
        b = belief(half=1.5)
        source = delta(b, (-1, -1))
        # Check raw transported mass, so renormalisation cannot hide loss at the arena boundary.
        b._normalise = lambda *args: None
        advance(b, dt=1.0 / 1.5)
        p = b.prob()[0]
        self.assertEqual(float(p[source]), 0.5)
        self.assertEqual(int((p > 0).sum()), 3)
        self.assertEqual(float(p.sum()), 1.0)
        b2 = belief(half=2.5)
        delta(b2, (0, 0))
        advance(b2, dt=0.1)
        radius = b2.centres[:, :2].norm(dim=-1)
        self.assertAlmostEqual(float((b2.prob()[0] * radius).sum()), 1.5 * 0.1, places=6)

    def test_substeps_conserve_and_excluded_region_retains_mass(self):
        b = belief(2, half=2)
        delta(b, (-0.5, -0.5))
        # Exclude every destination in env0, leaving a valid singleton source.
        b.region[0] = False
        source = int(b.prob()[0].argmax())
        b.region[0, source] = True
        b._normalise = lambda *args: None
        advance(b, dt=4.0)
        self.assertEqual(float(b.prob()[0, source]), 1.0)
        self.assertEqual(int((b.prob()[0] > 0).sum()), 1)
        self.assertGreater(int((b.prob()[1] > 0).sum()), 1)
        self.assertTrue(torch.allclose(b.prob().sum(-1), torch.ones(2), atol=1e-6))

    def test_per_env_measured_map_and_selective_reset(self):
        b = belief(2, half=1)
        delta(b, (-0.5, -0.5))
        occl = OccluderMap2D(2, half_extent_m=1, cell_m=0.1)
        measure(occl, [[0.05, -0.5], [-0.5, 0.05]])
        occl.reset(torch.tensor([1]))
        advance(b, occl, steps=4)
        self.assertEqual(float(b.prob()[0, 0]), 1.0)
        self.assertGreater(float(b.prob()[1, -1]), 0)
        before = b.logp[1].clone()
        b.last_seen[:] = True
        b.reset(torch.tensor([0]))
        occl.reset(torch.tensor([0]))
        self.assertTrue(torch.equal(b.logp[1], before))
        self.assertFalse(bool(b.last_seen[0].any()))
        self.assertTrue(bool(b.last_seen[1].all()))
        delta(b, (-0.5, -0.5))
        advance(b, occl, steps=4)
        self.assertTrue(torch.equal(b.logp[0], b.logp[1]))
        self.assertGreater(float(b.prob()[0, -1]), 0)

    def test_unknown_and_invalid_measurements_do_not_add_barriers(self):
        empty, invalid, measured = belief(half=1), belief(half=1), belief(half=1)
        for b in (empty, invalid, measured):
            delta(b, (-0.5, -0.5))
        ignored = OccluderMap2D(1, half_extent_m=1, cell_m=0.1)
        observed = OccluderMap2D(1, half_extent_m=1, cell_m=0.1)
        points = [[0.05, -0.5], [-0.5, 0.05]]
        measure(ignored, points, valid=False)
        measure(observed, points)
        advance(empty, steps=4)
        advance(invalid, ignored, steps=4)
        advance(measured, observed, steps=4)
        self.assertTrue(torch.equal(empty.logp, invalid.logp))
        self.assertFalse(torch.equal(empty.logp, measured.logp))
        self.assertGreater(float(empty.prob()[0, -1]), 0)

    def test_fine_boundary_supercover_and_mismatched_extent(self):
        # Segment lies exactly on y=0, with a measured hit in the fine cell immediately below it.
        occl = OccluderMap2D(2, half_extent_m=0.6, cell_m=0.1)
        measure(occl, [[0.05, -0.05]])
        occl.reset(torch.tensor([1]))
        result = occl.cardinal_segments_blocked(torch.tensor([[-1., 0.], [-1., 0.5]]),
                                               torch.tensor([[1., 0.], [1., 0.5]]))
        self.assertEqual(result.tolist(), [[True, False], [False, False]])
        b = belief(2, half=1)
        delta(b, (-0.5, -0.5))
        advance(b, occl)
        self.assertTrue(torch.allclose(b.prob().sum(-1), torch.ones(2)))

    def test_zero_motion_negative_evidence_and_invalid_dt(self):
        b = belief(half=1, speed=0)
        seen = torch.zeros_like(b.region)
        seen[:, 0] = True
        b.update(seen, torch.tensor([False]), 0.1)
        self.assertLess(float(b.prob()[0, 0]), float(b.prob()[0, 1]))
        prior = b.logp.clone()
        b.update(seen, torch.tensor([True]), 0.1)
        self.assertTrue(torch.allclose(b.logp, prior))
        for dt in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                b.update(seen, torch.tensor([True]), dt)

    def test_start_exclusion_is_initial_only_for_moving_target(self):
        moving, stationary = belief(half=1), belief(half=1, speed=0)
        for b in (moving, stationary):
            b.reset(torch.tensor([0]), exclude_xy=torch.tensor([[-0.5, -0.5]]), exclude_r_m=0.2)
            self.assertEqual(float(b.prob()[0, 0]), 0.0)
        self.assertTrue(bool(moving.region[0, 0]))
        self.assertFalse(bool(stationary.region[0, 0]))
        advance(moving)
        advance(stationary)
        self.assertGreater(float(moving.prob()[0, 0]), 0.0)
        self.assertEqual(float(stationary.prob()[0, 0]), 0.0)


if __name__ == "__main__":
    unittest.main()
