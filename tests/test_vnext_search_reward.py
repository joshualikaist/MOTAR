"""simple_search_v1 = simple_v1 + a capped pre-detection search term (D-2026-12-08-2, DEV); CPU only.

The term pays simple_k_search x max(mass_ruled_out, 0) on steps with no pipeline detection on this or any earlier step
and no start-up SCAN override, at most simple_search_cap per episode. Expected values below are computed by hand with
binary-exact numbers (each test's comment), not with the code under test. Every negative case has a positive control.
Bench wiring: with the search term the dynamics, outcomes and the five simple_v1 terms are bitwise those of simple_v1;
the CPU bench and the batched bench agree; the term is zero on SCAN rows and from the first detection on.
"""
from dataclasses import replace
import unittest
from unittest.mock import patch

import torch

from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import outcome_reward as OR

W_CFG = OR.OutcomeConfig(success_rule="watch_v1")
SIMPLE = OR.RewardConfig(reward_version="simple_v1")
SEARCH = OR.RewardConfig(reward_version="simple_search_v1")


def _eq(a, b, skip=()):
    """Result-dict equality as tests/test_vnext_watch_v1._eq (copied: the tests directory is not a package), with
    extra keys to skip at the top level."""
    if isinstance(a, dict):
        return set(a) == set(b) and all(
            _eq(a[k], b[k]) for k in a if k not in skip + ("wall_s", "plan_wall_s", "rng", "env_offset", "device",
                                                           "route_fail", "route_failed", "scene_digest", "support_m"))
    if isinstance(a, torch.Tensor):
        return a.dtype == b.dtype and torch.equal(torch.nan_to_num(a.float(), nan=-7.0),
                                                  torch.nan_to_num(b.float(), nan=-7.0))
    return a == b or (a != a and b != b)


def _b(rows):
    return torch.tensor(rows, dtype=torch.bool)


def _f(rows):
    return torch.tensor(rows, dtype=torch.float32)


def step_kw(n, mass, detected, scan, dist=5.0, dist_prev=5.0, outcome=OR.NONE, watching=None, sighted=None):
    """Every RewardComputer.step input; the legacy-only ones are zeros (simple versions do not read them)."""
    z = torch.zeros(n)
    return dict(outcome=torch.full((n,), outcome) if isinstance(outcome, int) else outcome,
                mass_ruled_out=mass, confirmed_track=torch.zeros(n, dtype=torch.bool), track_gt_err_m=z,
                observe_mode=torch.zeros(n, dtype=torch.bool), detected=detected,
                target_dist=torch.full((n,), dist) if isinstance(dist, float) else dist,
                final_mode=torch.zeros(n, dtype=torch.bool),
                target_dist_prev=torch.full((n,), dist_prev) if isinstance(dist_prev, float) else dist_prev,
                obstacle_clear_m=z + 1.0, speed_xy=z, move_angle_from_cam_rad=z, unknown_frac=z,
                u_policy=torch.zeros(n, 4), u_filtered=torch.zeros(n, 4), du=torch.zeros(n, 4),
                watching=torch.zeros(n, dtype=torch.bool) if watching is None else watching,
                sighted=torch.zeros(n, dtype=torch.bool) if sighted is None else sighted, scan_override=scan)


class SearchTermTest(unittest.TestCase):
    def test_hand_computed_sequence(self):
        # k 5, cap 5. Columns: env0 SCAN at t0-1, pays at t2, detected at t3, nothing after; env1 never detected:
        # raw 5 x 0.375 = 1.875 per step, cap 5 -> 1.875, 1.875, 1.25, 0, 0; env2 detected at t0 (mass > 0 on that
        # step and later) -> 0 throughout; env3 negative mass clamps to 0, then 5 x 0.25 = 1.25 each step up to the cap.
        mass = [[0.125, 0.375, 0.25, -0.25], [0.125, 0.375, 0.25, 0.25], [0.0625, 0.375, 0.25, 0.25],
                [0.0, 0.375, 0.25, 0.25], [0.25, 0.375, 0.25, 0.25]]
        det = [[0, 0, 1, 0], [0, 0, 0, 0], [0, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0]]
        scan = [[1, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        expect = [[0.0, 1.875, 0.0, 0.0], [0.0, 1.875, 0.0, 1.25], [0.3125, 1.25, 0.0, 1.25],
                  [0.0, 0.0, 0.0, 1.25], [0.0, 0.0, 0.0, 1.25]]
        rw = OR.RewardComputer(4, SEARCH)
        paid = torch.zeros(4)
        for t in range(5):
            r, terms = rw.step(**step_kw(4, _f(mass[t]), _b(det[t]), _b(scan[t])))
            self.assertEqual(set(terms), set(OR.SIMPLE_SEARCH_TERMS))
            self.assertTrue(torch.equal(terms["search"], _f(expect[t])), (t, terms["search"]))
            self.assertTrue(torch.allclose(r, _f(expect[t]) - 0.005, atol=1e-7))            # time -0.005, rest 0
            self.assertTrue(torch.equal(r, sum(terms[k] for k in OR.SIMPLE_TERMS) + terms["search"]))
            paid += terms["search"]
        self.assertTrue(torch.equal(paid, _f([0.3125, 5.0, 0.0, 5.0])))                         # cap reached twice
        self.assertTrue(torch.equal(rw.search_sum, paid))
        self.assertTrue(torch.equal(rw.search_found, _b([1, 0, 1, 0])))
        rw.reset(torch.tensor([1, 2]))
        self.assertTrue(torch.equal(rw.search_sum, _f([0.3125, 0.0, 0.0, 5.0])))
        self.assertTrue(torch.equal(rw.search_found, _b([1, 0, 0, 0])))
        _, terms = rw.step(**step_kw(4, _f([0.25] * 4), _b([0] * 4), _b([0] * 4)))            # after the reset
        self.assertTrue(torch.equal(terms["search"], _f([0.0, 1.25, 1.25, 0.0])))

    def test_zero_coefficient_is_simple_v1_bitwise(self):
        # Same scripted episode (sighting, approach, watching, success) under simple_v1 and simple_search_v1 with
        # k = 0: the five simple terms and the total are bitwise equal and the search term is exactly zero.
        g = torch.Generator().manual_seed(4401)
        n, steps = 6, 25
        a = OR.RewardComputer(n, SIMPLE)
        b = OR.RewardComputer(n, replace(SEARCH, simple_k_search=0.0))
        c = OR.RewardComputer(n, SEARCH)                                                         # positive control
        dist_prev = torch.full((n,), 6.0)
        any_pay = False
        for t in range(steps):
            dist = (dist_prev - torch.rand(n, generator=g) * 0.4).clamp(min=0.45)
            kw = step_kw(n, torch.rand(n, generator=g) * 0.01, torch.rand(n, generator=g) < 0.1,
                         torch.full((n,), t < 4), dist=dist, dist_prev=dist_prev,
                         outcome=torch.where(torch.full((n,), t == steps - 1), torch.full((n,), OR.TIMEOUT),
                                             torch.full((n,), OR.NONE)),
                         watching=dist < 0.8, sighted=torch.rand(n, generator=g) < 0.5)
            ra, ta = a.step(**kw)
            rb, tb = b.step(**kw)
            rc, tc = c.step(**kw)
            self.assertEqual(set(ta), set(OR.SIMPLE_TERMS))
            for k in OR.SIMPLE_TERMS:
                self.assertTrue(torch.equal(ta[k], tb[k]) and torch.equal(ta[k], tc[k]), k)
            self.assertTrue(torch.equal(tb["search"], torch.zeros(n)))
            self.assertTrue(torch.equal(ra, rb))
            self.assertTrue(torch.equal(rc, ra + tc["search"]))
            any_pay |= bool((tc["search"] > 0).any())
            dist_prev = dist
        self.assertTrue(any_pay)                                                                 # non-vacuous

    def test_simple_v1_ignores_the_search_inputs(self):
        kw = step_kw(2, _f([0.25, 0.25]), _b([0, 0]), _b([0, 0]))
        r1, t1 = OR.RewardComputer(2, SIMPLE).step(**kw)
        r2, t2 = OR.RewardComputer(2, SIMPLE).step(**dict(kw, scan_override=None, mass_ruled_out=None))
        self.assertTrue(torch.equal(r1, r2))
        self.assertEqual(set(t1), set(OR.SIMPLE_TERMS))
        self.assertTrue(all(torch.equal(t1[k], t2[k]) for k in t1))

    def test_fail_closed_without_mutating_state(self):
        rw = OR.RewardComputer(2, SEARCH)
        good = step_kw(2, _f([0.25, 0.25]), _b([0, 0]), _b([0, 0]), sighted=_b([1, 0]))
        bad = [dict(good, scan_override=None), dict(good, scan_override=_f([0, 0])),
               dict(good, detected=_f([0, 0])), dict(good, mass_ruled_out=_f([float("nan"), 0.0])),
               dict(good, mass_ruled_out=torch.tensor([1, 0])), dict(good, mass_ruled_out=_f([0.25])),
               dict(good, mass_ruled_out=None)]
        for kw in bad:
            with self.assertRaises(ValueError):
                rw.step(**kw)
            self.assertTrue(torch.equal(rw.search_sum, torch.zeros(2)))
            self.assertFalse(bool(rw.search_found.any()) or bool(rw.sight_seen.any()))
        _, terms = rw.step(**good)                                                               # valid control
        self.assertTrue(torch.equal(terms["search"], _f([1.25, 1.25])))
        self.assertTrue(bool(rw.sight_seen[0]))

    def test_config_validation(self):
        for bad in (dict(simple_k_search=-1.0), dict(simple_search_cap=float("inf")), dict(simple_k_search=True),
                    dict(simple_search_cap=float("nan")), dict(reward_version="simple_search_v2")):
            with self.assertRaises(ValueError):
                OR.RewardConfig(**dict(dict(reward_version="simple_search_v1"), **bad))
        self.assertEqual((SEARCH.simple_k_search, SEARCH.simple_search_cap), (5.0, 5.0))
        self.assertEqual(OR.RewardConfig().reward_version, "legacy")                             # default unchanged
        with self.assertRaises(ValueError):
            SEARCH.positive_step_upper_bound()
        bench_cfg = BB.BenchConfig(num_envs=1, reward_cfg=SEARCH)
        with self.assertRaises(ValueError):
            BB.check_watch_config(bench_cfg)                                                     # needs watch_v1
        with self.assertRaises(ValueError):
            BB.check_watch_config(replace(bench_cfg, outcome_cfg=W_CFG, end_at_final=True))
        self.assertTrue(BB.check_watch_config(replace(bench_cfg, outcome_cfg=W_CFG)))


def _spin_requester(rate=0.8):
    """Scripted test requester: hover and turn at a constant rate (the start-up SCAN overrides it at first)."""
    def req(step, out, pipe, sim):
        n = sim["p_true"].shape[0]
        return torch.zeros(n, 3), torch.full((n,), rate)
    return req


class BenchSearchTest(unittest.TestCase):
    """The search term changes the reward only; both bench paths carry it identically."""

    STEPS = 120

    def cfg(self, reward_cfg):
        return BB.BenchConfig(num_envs=6, seed=11, target_motion="static", moving_obstacles=0,
                              filter_cfg=replace(BB.BenchConfig().filter_cfg, level="R6"),
                              outcome_cfg=W_CFG, reward_cfg=reward_cfg)

    def run_batched(self, reward_cfg):
        rows = []

        def hook(step, snap):
            rows.append({k: snap[k] for k in ("alive_pre", "d_scan", "detected", "reward")
                         + tuple(k for k in snap if k.startswith("reward_term_"))})
        res = BBB.run_batch_batched(self.cfg(reward_cfg), rng="legacy", max_steps=self.STEPS,
                                    requester_hook=_spin_requester(), transition_hook=hook)
        return res, {k: torch.stack([r[k] for r in rows]) for k in rows[0]}

    def test_dynamics_and_simple_terms_unchanged_and_term_semantics(self):
        ref, ref_rows = self.run_batched(SIMPLE)
        new, rows = self.run_batched(SEARCH)
        self.assertTrue(_eq(ref, new, skip=("return", "terms", "config")))               # every non-reward field
        self.assertFalse(_eq(ref, new, skip=("config",)))                                # positive control: reward differs
        self.assertEqual(set(new["terms"]), set(OR.SIMPLE_SEARCH_TERMS))
        for k in OR.SIMPLE_TERMS:
            self.assertTrue(torch.equal(ref["terms"][k], new["terms"][k]), k)
            self.assertTrue(torch.equal(ref_rows["reward_term_" + k], rows["reward_term_" + k]), k)
        s = rows["reward_term_search"]
        alive = rows["alive_pre"]
        found = torch.cumsum(rows["detected"].long(), 0) > 0                   # detected at or before this step
        self.assertTrue(bool((s >= 0).all()))
        self.assertTrue(bool((s[rows["d_scan"]] == 0).all()))
        self.assertTrue(bool((s[found] == 0).all()))
        self.assertTrue(bool(((s * alive).sum(0) <= SEARCH.simple_search_cap + 1e-6).all()))
        self.assertTrue(torch.allclose(rows["reward"], ref_rows["reward"] + s, atol=1e-6))
        self.assertTrue(torch.allclose(new["return"], ref["return"] + new["terms"]["search"], atol=1e-5))
        # non-vacuous: SCAN rows, paying rows and detections all occur in this run
        self.assertGreater(int((rows["d_scan"] & alive).sum()), 0)
        self.assertGreater(int((s > 0).sum()), 0)
        self.assertGreater(int(rows["detected"].any(0).sum()), 0)
        self.assertGreater(int((~rows["detected"].any(0)).sum()), 0)

    def test_term_magnitude_on_bench_rows(self):
        """Every row: pay = min(k * max(mass, 0) if eligible else 0, cap - paid before), with the mass the bench
        passed to the reward; the zero rows (SCAN, after a detection) do have mass, so the zero checks bite."""
        masses, original = [], OR.RewardComputer.step

        def step(computer, *args, **kwargs):
            masses.append(kwargs["mass_ruled_out"].detach().clone())
            return original(computer, *args, **kwargs)
        with patch.object(OR.RewardComputer, "step", step):
            _, rows = self.run_batched(SEARCH)
        mass, s = torch.stack(masses), rows["reward_term_search"]
        self.assertEqual(mass.shape, s.shape)
        found = torch.cumsum(rows["detected"].long(), 0) > 0
        eligible = ~found & ~rows["d_scan"]
        paid_before = torch.cumsum(s, 0) - s
        raw = torch.where(eligible, SEARCH.simple_k_search * mass.clamp(min=0.0), torch.zeros_like(s))
        expected = torch.minimum(raw, (SEARCH.simple_search_cap - paid_before).clamp(min=0.0))
        self.assertTrue(torch.allclose(s, expected, atol=1e-5))
        self.assertGreater(int(((mass > 0) & rows["d_scan"]).sum()), 0)        # SCAN rows with mass, paid 0
        self.assertGreater(int(((mass > 0) & found).sum()), 0)                 # rows after a detection with mass, paid 0
        self.assertGreater(int(((mass > 0) & eligible).sum()), 0)              # paying rows
        # Negative control: a wrong scale does not match.
        self.assertFalse(torch.allclose(s, torch.minimum(2.0 * raw, (SEARCH.simple_search_cap - paid_before)
                                                         .clamp(min=0.0)), atol=1e-5))

    def test_cpu_bench_equals_batched_with_search(self):
        cfg = self.cfg(SEARCH)
        ref = BB.run_batch(cfg, max_steps=self.STEPS, requester_hook=_spin_requester())
        new = BBB.run_batch_batched(cfg, rng="legacy", max_steps=self.STEPS, requester_hook=_spin_requester())
        self.assertEqual(set(ref["terms"]), set(OR.SIMPLE_SEARCH_TERMS))
        for k in OR.SIMPLE_SEARCH_TERMS:
            self.assertTrue(torch.equal(ref["terms"][k], new["terms"][k]), k)
        self.assertTrue(torch.equal(ref["return"], new["return"]))
        self.assertTrue(torch.equal(ref["outcome"], new["outcome"]))
        self.assertGreater(float(ref["terms"]["search"].sum()), 0.0)                            # non-vacuous


if __name__ == "__main__":
    unittest.main()
