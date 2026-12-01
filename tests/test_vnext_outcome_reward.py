"""CPU tests of motar_vnext/outcome_reward.py (spec 21.1 outcome priority, 21.9 reward and its ordering check).

User rule 2026-11-30: a miss is a miss of the target drone only; every obstacle must be avoided. Every negative check
has a positive control (AGENTS.md "Checks must be non-vacuous"). Pure torch, no aerial_gym import.
"""
import math
from dataclasses import replace
import pathlib
import sys
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import outcome_reward as OR   # noqa: E402

B = lambda *v: torch.tensor(v, dtype=torch.bool)       # noqa: E731
F = lambda *v: torch.tensor(v, dtype=torch.float32)    # noqa: E731


def run_hold(dists, speeds, dets, crash_at=None, cfg=OR.OutcomeConfig()):
    """One env in FINAL; returns (step index, outcome) of the first non-NONE outcome, or (None, NONE)."""
    tr = OR.OutcomeTracker(1, cfg)
    for k, (d, v, det) in enumerate(zip(dists, speeds, dets)):
        crash = B(crash_at is not None and k == crash_at)
        out = tr.step(crash, B(d <= cfg.contact_r_m), B(False), B(True), F(d), F(v), B(det), B(False),
                      target_visible=B(True), stop_latched=B(True), box_clipped=B(False))
        if int(out[0]) != OR.NONE:
            return k, int(out[0])
    return None, OR.NONE


def episode_return(stop_d, approach_speed=0.3, start_d=2.0, crash_at_end=False, steps_after=25):
    """1-D FINAL approach from start_d at approach_speed down to stop_d, then hold; returns (return, outcome)."""
    oc, rc = OR.OutcomeConfig(), OR.RewardConfig()
    tr, rw = OR.OutcomeTracker(1, oc), OR.RewardComputer(1, rc)
    d, total, out = start_d, 0.0, OR.NONE
    n_move = int(math.ceil((start_d - stop_d) / (approach_speed * oc.dt)))
    for k in range(n_move + steps_after):
        prev = d
        moving = k < n_move
        d = max(stop_d, d - approach_speed * oc.dt) if moving else d
        v = approach_speed if moving else 0.0
        crash = crash_at_end and k == n_move + steps_after - 1
        out_t = tr.step(B(crash), B(d <= oc.contact_r_m), B(False), B(True), F(d), F(v), B(True), B(False),
                        target_visible=B(True), stop_latched=B(True), box_clipped=B(False))
        r, _ = rw.step(outcome=out_t, mass_ruled_out=F(0.0), confirmed_track=B(True), track_gt_err_m=F(0.1),
                       observe_mode=B(False), detected=B(True), target_dist=F(d), final_mode=B(True),
                       target_dist_prev=F(prev), obstacle_clear_m=F(1.0), speed_xy=F(v),
                       move_angle_from_cam_rad=F(0.0), unknown_frac=F(0.0), u_policy=torch.zeros(1, 4),
                       u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4))
        total += float(r[0])
        out = int(out_t[0])
        if out != OR.NONE:
            break
    return total, out


class TestOutcomePriority(unittest.TestCase):
    def test_crash_beats_everything(self):
        tr = OR.OutcomeTracker(4)
        crash, contact, oob, timeout = B(True, False, False, False), B(True, True, False, False), \
            B(True, True, True, False), B(True, True, True, False)
        out = tr.step(crash, contact, oob, B(True, True, True, True), F(0.3, 0.3, 0.6, 0.6), F(0, 0, 0, 0),
                      B(True, True, True, True), timeout)
        self.assertEqual(out.tolist(), [OR.CRASH, OR.CONTACT, OR.OUT_OF_BOUNDS, OR.NONE])   # last = positive control

    def test_success_and_safe_miss_after_full_hold(self):
        n = 10                                                           # 1.0 s at 0.1 s
        k, out = run_hold([0.60] * n, [0.0] * n, [True] * n)
        self.assertEqual((k, out), (n - 1, OR.SUCCESS))
        k, out = run_hold([0.78] * n, [0.0] * n, [True] * n)
        self.assertEqual((k, out), (n - 1, OR.SAFE_MISS))
        k, out = run_hold([0.90] * n, [0.0] * n, [True] * n)            # beyond the miss band: nothing
        self.assertEqual(out, OR.NONE)

    def test_hold_needs_stop_and_detection(self):
        n = 25
        self.assertEqual(run_hold([0.6] * n, [0.3] * n, [True] * n)[1], OR.NONE)            # not stopped
        self.assertEqual(run_hold([0.6] * n, [0.1] * n, [True] * n)[1], OR.SUCCESS)         # positive control
        dets_low = [k % 2 == 0 for k in range(n)]                                            # 50 % < 80 %
        k, out = run_hold([0.6] * 20, [0.0] * 20, dets_low[:20])
        self.assertEqual(out, OR.NONE)
        dets_ok = [k % 10 != 0 for k in range(20)]                                           # 90 %
        self.assertEqual(run_hold([0.6] * 20, [0.0] * 20, dets_ok)[1], OR.SUCCESS)

    def test_stop_behind_an_obstacle_is_not_success(self):
        """User rule (D-2026-11-30-7): 0.6 m through a wall or bar does not count; the target must be visible."""
        cfg = OR.OutcomeConfig()
        for vis, expect in ((False, OR.NONE), (True, OR.SUCCESS)):            # True = positive control
            tr = OR.OutcomeTracker(1, cfg)
            got = OR.NONE
            for k in range(25):
                o = tr.step(B(False), B(False), B(False), B(True), F(0.6), F(0.0), B(True), B(False),
                            target_visible=B(vis), stop_latched=B(True), box_clipped=B(False))
                if int(o[0]) != OR.NONE:
                    got = int(o[0])
                    break
            self.assertEqual(got, expect)
        # visibility lost for one step in the middle restarts the 1 s hold
        tr = OR.OutcomeTracker(1, cfg)
        first = None
        for k in range(45):
            o = tr.step(B(False), B(False), B(False), B(True), F(0.6), F(0.0), B(True), B(False),
                            target_visible=B(k != 5), stop_latched=B(True), box_clipped=B(False))
            if int(o[0]) != OR.NONE:
                first = k
                break
        self.assertEqual(first, 15)          # steps 6..15 = 10 visible steps after the break

    def test_obstacle_crash_during_hold_is_crash_never_success(self):
        n = 10
        k, out = run_hold([0.60] * n, [0.0] * n, [True] * n, crash_at=5)
        self.assertEqual((k, out), (5, OR.CRASH))
        k, out = run_hold([0.78] * n, [0.0] * n, [True] * n, crash_at=9)               # same step as the miss
        self.assertEqual((k, out), (9, OR.CRASH))

    def test_straddling_hold_uses_last_second_majority(self):
        cfg = replace(OR.OutcomeConfig(), hold_s=2.0, hold_entry_r_m=None)   # historical static-design replay only
        d = [0.75] * 10 + [0.65] * 10
        self.assertEqual(run_hold(d, [0.0] * 20, [True] * 20, cfg=cfg)[1], OR.SUCCESS)
        d = [0.65] * 10 + [0.75] * 10
        self.assertEqual(run_hold(d, [0.0] * 20, [True] * 20, cfg=cfg)[1], OR.SAFE_MISS)


class TestMovingFollowContract(unittest.TestCase):
    def step(self, tr, d=0.59, v=0.0, **overrides):
        kw = dict(crash=B(False), contact=B(d <= 0.40), out_of_bounds=B(False), final_mode=B(True),
                  target_dist=F(d), rel_speed=F(v), detected=B(True), timeout=B(False), target_visible=B(True),
                  stop_latched=B(True), box_clipped=B(False))
        kw.update(overrides)
        return int(tr.step(**kw)[0])

    def test_entry_then_continuous_follow_in_band(self):
        tr = OR.OutcomeTracker(1)
        self.assertEqual(self.step(tr), OR.NONE)
        for _ in range(8):
            self.assertEqual(self.step(tr, d=0.69), OR.NONE)
        self.assertEqual(self.step(tr, d=0.70), OR.SUCCESS)   # entry <=.60, maintenance in (.40,.70]
        no_entry = OR.OutcomeTracker(1)
        self.assertEqual([self.step(no_entry, d=0.65) for _ in range(25)], [OR.NONE] * 25)

    def test_entry_needs_current_unclipped_detection_latch_and_visibility(self):
        for bad in (dict(detected=B(False)), dict(box_clipped=B(True)), dict(stop_latched=B(False)),
                    dict(target_visible=B(False)), dict(stop_latched=None), dict(box_clipped=None),
                    dict(target_visible=None), dict(final_mode=B(False))):
            tr = OR.OutcomeTracker(1)
            self.assertEqual([self.step(tr, **bad) for _ in range(12)], [OR.NONE] * 12)
            self.assertEqual([self.step(tr) for _ in range(10)][-1], OR.SUCCESS)  # positive after invalid entry

    def test_follow_interruptions_restart_and_require_new_near_entry(self):
        for bad in (dict(target_visible=B(False)), dict(stop_latched=B(False)), dict(final_mode=B(False)),
                    dict(v=0.2), dict(d=0.71), dict(box_clipped=None), dict(box_clipped=B(True))):
            tr = OR.OutcomeTracker(1)
            self.assertEqual([self.step(tr) for _ in range(8)], [OR.NONE] * 8)
            self.assertEqual(self.step(tr, **bad), OR.NONE)
            self.assertEqual([self.step(tr, d=0.65) for _ in range(4)], [OR.NONE] * 4)
            self.assertEqual([self.step(tr) for _ in range(10)][-1], OR.SUCCESS)

    def test_terminal_priority_on_success_step_and_selective_reset(self):
        for bad, want in ((dict(crash=B(True), contact=B(True)), OR.CRASH),
                          (dict(d=0.4), OR.CONTACT), (dict(out_of_bounds=B(True)), OR.OUT_OF_BOUNDS),
                          (dict(timeout=B(True)), OR.SUCCESS)):
            tr = OR.OutcomeTracker(1)
            for _ in range(9):
                self.step(tr)
            self.assertEqual(self.step(tr, **bad), want)
        tr = OR.OutcomeTracker(2)
        tr.hold[:] = 5
        tr.miss_hold[:] = 3
        tr.reset(torch.tensor([0]))
        self.assertEqual(tr.hold.tolist(), [0, 5])
        self.assertEqual(tr.miss_hold.tolist(), [0, 3])

    def test_nonintegral_duration_never_rounds_down(self):
        tr = OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), hold_s=1.01))
        self.assertEqual([self.step(tr) for _ in range(10)], [OR.NONE] * 10)
        self.assertEqual(self.step(tr), OR.SUCCESS)


class TestReward(unittest.TestCase):
    def test_crash_episode_return_always_negative_analytic(self):
        rc = OR.RewardConfig()
        U = rc.positive_step_upper_bound()
        self.assertAlmostEqual(U, 12.0, places=6)
        self.assertLess(U + rc.r_crash, 0.0)
        self.assertLess(U + rc.r_contact, 0.0)
        self.assertGreater(rc.r_success, rc.r_safe_miss)
        self.assertGreater(rc.r_safe_miss, rc.r_timeout)
        self.assertGreater(rc.r_contact, rc.r_crash)        # obstacles first (user rule)

    def test_final_ordering_contact_lt_safe_miss_lt_success(self):
        r_contact, o_contact = episode_return(stop_d=0.30)
        r_miss, o_miss = episode_return(stop_d=0.75)
        r_succ, o_succ = episode_return(stop_d=0.60)
        self.assertEqual((o_contact, o_miss, o_succ), (OR.CONTACT, OR.SAFE_MISS, OR.SUCCESS))
        self.assertLess(r_contact, r_miss)
        self.assertLess(r_miss, r_succ)

    def test_same_path_with_obstacle_crash_is_worse_than_timeout(self):
        r_crash, o_crash = episode_return(stop_d=0.95, crash_at_end=True)       # outside the band, then a crash
        r_safe, o_safe = episode_return(stop_d=0.95)
        self.assertEqual((o_crash, o_safe), (OR.CRASH, OR.NONE))
        self.assertLess(r_crash, r_safe)
        self.assertLess(r_crash, 0.0)

    def test_info_cap_and_first_detect_only_for_real_target(self):
        rc = OR.RewardConfig()
        rw = OR.RewardComputer(2, rc)
        got = torch.zeros(2)
        fd = torch.zeros(2)
        for k in range(50):
            _, t = rw.step(outcome=torch.full((2,), OR.NONE), mass_ruled_out=F(0.2, 0.2),
                           confirmed_track=B(True, True), track_gt_err_m=F(0.1, 2.0), observe_mode=B(False, False),
                           detected=B(True, True), target_dist=F(5.0, 5.0), final_mode=B(False, False),
                           target_dist_prev=F(5.0, 5.0), obstacle_clear_m=F(1.0, 1.0), speed_xy=F(0.0, 0.0),
                           move_angle_from_cam_rad=F(0.0, 0.0), unknown_frac=F(0.0, 0.0),
                           u_policy=torch.zeros(2, 4), u_filtered=torch.zeros(2, 4), du=torch.zeros(2, 4))
            got += t["info"]
            fd += t["first_detect"]
        self.assertAlmostEqual(float(got[0]), rc.cap_info, places=5)     # capped (50 x 1.0 uncapped)
        self.assertGreater(float(got[0]), 0.0)
        self.assertEqual(fd.tolist(), [rc.r_first_detect, 0.0])           # paid once, not for a false track

    def test_final_cycling_cannot_farm_approach(self):
        rc = OR.RewardConfig()
        rw = OR.RewardComputer(1, rc)
        total = 0.0
        d_prev = 2.6
        # approach 2.6 -> 1.6, leave FINAL, back off to 2.6, re-enter and approach 2.6 -> 1.6 again, five cycles
        for cyc in range(5):
            for final, path in ((True, [2.6 - 0.1 * k for k in range(1, 11)]), (False, [1.6 + 0.1 * k for k in range(1, 11)])):
                for d in path:
                    _, t = rw.step(outcome=torch.full((1,), OR.NONE), mass_ruled_out=F(0), confirmed_track=B(True),
                                   track_gt_err_m=F(0.1), observe_mode=B(not final), detected=B(True), target_dist=F(d),
                                   final_mode=B(final), target_dist_prev=F(d_prev), obstacle_clear_m=F(1.0),
                                   speed_xy=F(0.0), move_angle_from_cam_rad=F(0.0), unknown_frac=F(0.0),
                                   u_policy=torch.zeros(1, 4), u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4))
                    total += float(t["approach"][0])
                    d_prev = d
        self.assertAlmostEqual(total, rc.k_approach * 1.0, places=4)       # paid once for 2.6 -> 1.6
        self.assertGreater(total, 0.0)                                       # positive control: it does pay

    def test_first_detect_gate_scales_with_range(self):
        rw = OR.RewardComputer(2)
        _, t = rw.step(outcome=torch.full((2,), OR.NONE), mass_ruled_out=F(0, 0), confirmed_track=B(True, True),
                       track_gt_err_m=F(1.0, 1.0), observe_mode=B(False, False), detected=B(True, True),
                       target_dist=F(6.0, 2.0), final_mode=B(False, False), target_dist_prev=F(6.0, 2.0),
                       obstacle_clear_m=F(1.0, 1.0), speed_xy=F(0, 0), move_angle_from_cam_rad=F(0, 0),
                       unknown_frac=F(0, 0), u_policy=torch.zeros(2, 4), u_filtered=torch.zeros(2, 4), du=torch.zeros(2, 4))
        self.assertEqual(t["first_detect"].tolist(), [2.0, 0.0])     # 1.0 m error: OK at 6 m (gate 1.5), not at 2 m

    def test_blind_motion_penalised_aligned_not(self):
        rw = OR.RewardComputer(2)
        _, t = rw.step(outcome=torch.full((2,), OR.NONE), mass_ruled_out=F(0, 0), confirmed_track=B(False, False),
                       track_gt_err_m=F(9, 9), observe_mode=B(False, False), detected=B(False, False),
                       target_dist=F(9, 9), final_mode=B(False, False), target_dist_prev=F(9, 9),
                       obstacle_clear_m=F(0.2, 1.0), speed_xy=F(1.0, 1.0),
                       move_angle_from_cam_rad=F(math.pi / 2, 0.1), unknown_frac=F(0, 0),
                       u_policy=torch.zeros(2, 4), u_filtered=torch.zeros(2, 4), du=torch.zeros(2, 4))
        self.assertLess(float(t["blind"][0]), 0.0)
        self.assertEqual(float(t["blind"][1]), 0.0)
        self.assertLess(float(t["clear"][0]), 0.0)      # 0.2 m clearance penalised
        self.assertEqual(float(t["clear"][1]), 0.0)     # 1.0 m not


if __name__ == "__main__":
    unittest.main()
