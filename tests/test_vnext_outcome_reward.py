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


def episode_return(stop_d, approach_speed=0.3, start_d=2.0, crash_at_end=False, steps_after=25, oc=OR.OutcomeConfig()):
    """1-D FINAL approach from start_d at approach_speed down to stop_d, then hold; returns (return, outcome)."""
    rc = OR.RewardConfig()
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
        crash, contact, oob, timeout = B(True, False, False, False), B(True, True, False, False), \
            B(True, True, True, False), B(True, True, True, False)
        # D-2026-12-04-2: contact is reported, not an outcome; contact + out of bounds is OUT_OF_BOUNDS (0.35 m: a
        # contact, not the D-2026-12-04-3 target collision at <= 0.30 m)
        tr = OR.OutcomeTracker(4)
        out = tr.step(crash, contact, oob, B(True, True, True, True), F(0.35, 0.35, 0.6, 0.6), F(0, 0, 0, 0),
                      B(True, True, True, True), timeout)
        self.assertEqual(out.tolist(), [OR.CRASH, OR.OUT_OF_BOUNDS, OR.OUT_OF_BOUNDS, OR.NONE])
        # pre-decision replay (contact_terminal=True): CRASH > CONTACT > OUT_OF_BOUNDS; last = positive control
        tr = OR.OutcomeTracker(4, replace(OR.OutcomeConfig(), contact_terminal=True))
        out = tr.step(crash, contact, oob, B(True, True, True, True), F(0.35, 0.35, 0.6, 0.6), F(0, 0, 0, 0),
                      B(True, True, True, True), timeout)
        self.assertEqual(out.tolist(), [OR.CRASH, OR.CONTACT, OR.OUT_OF_BOUNDS, OR.NONE])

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
        # D-2026-12-04-2: relative-speed limit 0.30 m/s (was 0.15 m/s, where 0.3 was the "not stopped" case)
        self.assertEqual(run_hold([0.6] * n, [0.31] * n, [True] * n)[1], OR.NONE)           # not stopped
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

    def test_straddling_legacy_rule_needs_the_pre_decision_contact_rule(self):
        """The band/majority rule is a pre-D-2026-12-04-2 replay; it refuses the new contact rule (no silent mix)."""
        with self.assertRaises(ValueError):
            OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), hold_s=2.0, hold_entry_r_m=None))
        OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), hold_s=2.0, hold_entry_r_m=None, contact_terminal=True))

    def test_obstacle_crash_during_hold_is_crash_never_success(self):
        n = 10
        k, out = run_hold([0.60] * n, [0.0] * n, [True] * n, crash_at=5)
        self.assertEqual((k, out), (5, OR.CRASH))
        k, out = run_hold([0.78] * n, [0.0] * n, [True] * n, crash_at=9)               # same step as the miss
        self.assertEqual((k, out), (9, OR.CRASH))

    def test_straddling_hold_uses_last_second_majority(self):
        cfg = replace(OR.OutcomeConfig(), hold_s=2.0, hold_entry_r_m=None,   # historical static-design replay only
                      stop_speed_mps=0.15, contact_terminal=True)            # its pre-D-2026-12-04-2 values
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
                    dict(v=0.31), dict(d=0.71), dict(box_clipped=None), dict(box_clipped=B(True)),
                    dict(d=0.39)):                    # v: 0.2 before D-2026-12-04-2 (limit 0.15 -> 0.30 m/s)
            tr = OR.OutcomeTracker(1)
            self.assertEqual([self.step(tr) for _ in range(8)], [OR.NONE] * 8)
            self.assertEqual(self.step(tr, **bad), OR.NONE)
            self.assertEqual([self.step(tr, d=0.65) for _ in range(4)], [OR.NONE] * 4)
            self.assertEqual([self.step(tr) for _ in range(10)][-1], OR.SUCCESS)

    def test_terminal_priority_on_success_step_and_selective_reset(self):
        # D-2026-12-04-2: contact on the final hold step is no outcome; it breaks the hold (no SUCCESS on that step)
        for bad, want, cfg in ((dict(crash=B(True), contact=B(True)), OR.CRASH, OR.OutcomeConfig()),
                               (dict(d=0.4), OR.NONE, OR.OutcomeConfig()),
                               (dict(d=0.4), OR.CONTACT, replace(OR.OutcomeConfig(), contact_terminal=True)),
                               (dict(out_of_bounds=B(True)), OR.OUT_OF_BOUNDS, OR.OutcomeConfig()),
                               (dict(timeout=B(True)), OR.SUCCESS, OR.OutcomeConfig())):
            tr = OR.OutcomeTracker(1, cfg)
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
        self.assertLess(U + rc.r_target_collision, 0.0)                     # D-2026-12-04-3
        self.assertGreater(rc.r_target_collision, rc.r_crash)

    def test_final_ordering_contact_lt_safe_miss_lt_success(self):
        # D-2026-12-04-2: a stop inside the contact radius is no outcome (the episode runs on) and earns no terminal
        # reward; its return stays below a safe miss through the overshoot term (nothing rewards contact)
        r_contact, o_contact = episode_return(stop_d=0.35)          # contact band (0.30, 0.40]: no outcome
        r_miss, o_miss = episode_return(stop_d=0.75)
        r_succ, o_succ = episode_return(stop_d=0.60)
        self.assertEqual((o_contact, o_miss, o_succ), (OR.NONE, OR.SAFE_MISS, OR.SUCCESS))
        self.assertLess(r_contact, 0.0)
        self.assertLess(r_contact, r_miss)
        self.assertLess(r_miss, r_succ)
        r_old, o_old = episode_return(stop_d=0.30, oc=replace(OR.OutcomeConfig(), contact_terminal=True))   # replay
        self.assertEqual(o_old, OR.CONTACT)
        self.assertLess(r_old, r_miss)
        r_col, o_col = episode_return(stop_d=0.25)                  # D-2026-12-04-3: <= 0.30 m is TARGET_COLLISION
        self.assertEqual(o_col, OR.TARGET_COLLISION)
        self.assertLess(r_col, 0.0)
        self.assertLess(r_col, r_miss)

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


class TestDecision20261204_2(unittest.TestCase):
    """D-2026-12-04-2 (user 2026-12-04): SUCCESS hold at relative speed <= 0.30 m/s; contact (centre distance <= 0.40 m)
    is reported with its attribution, not a failure outcome; obstacle CRASH stays first. New runs only."""

    def step(self, tr, d=0.59, v=0.0, **overrides):
        kw = dict(crash=B(False), contact=B(d <= 0.40), out_of_bounds=B(False), final_mode=B(True),
                  target_dist=F(d), rel_speed=F(v), detected=B(True), timeout=B(False), target_visible=B(True),
                  stop_latched=B(True), box_clipped=B(False))
        kw.update(overrides)
        return int(tr.step(**kw)[0])

    def test_defaults(self):
        cfg = OR.OutcomeConfig()
        self.assertEqual((cfg.stop_speed_mps, cfg.contact_terminal), (0.30, False))
        self.assertEqual((cfg.contact_r_m, cfg.success_r_m, cfg.hold_entry_r_m, cfg.hold_s), (0.40, 0.70, 0.60, 1.0))

    def test_relative_speed_boundary_029_031(self):
        n = 10
        for d, ok in ((0.60, OR.SUCCESS), (0.78, OR.SAFE_MISS)):
            self.assertEqual(run_hold([d] * n, [0.29] * n, [True] * n), (n - 1, ok))
            self.assertEqual(run_hold([d] * n, [0.30] * n, [True] * n), (n - 1, ok))       # inclusive limit
            self.assertEqual(run_hold([d] * 25, [0.31] * 25, [True] * 25)[1], OR.NONE)
        # one 0.31 m/s step in the middle restarts the hold: SUCCESS 10 steps after it
        tr = OR.OutcomeTracker(1)
        got = [self.step(tr, v=0.31 if k == 5 else 0.29) for k in range(16)]
        self.assertEqual(got.index(OR.SUCCESS), 15)
        # the pre-decision limit still rejects 0.29 m/s (replay positive control for the change)
        old = replace(OR.OutcomeConfig(), stop_speed_mps=0.15)
        self.assertEqual(run_hold([0.60] * 25, [0.29] * 25, [True] * 25, cfg=old)[1], OR.NONE)
        self.assertEqual(run_hold([0.60] * 25, [0.14] * 25, [True] * 25, cfg=old)[1], OR.SUCCESS)

    def test_contact_is_not_a_failure_and_never_ends_the_episode(self):
        tr = OR.OutcomeTracker(1)
        self.assertEqual([self.step(tr, d=0.35) for _ in range(30)], [OR.NONE] * 30)       # 3 s in contact
        # backing out to a qualifying stop afterwards can still succeed (contact does not void the episode)
        got = [self.step(tr, d=0.59) for _ in range(10)]
        self.assertEqual(got, [OR.NONE] * 9 + [OR.SUCCESS])
        legacy = OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), contact_terminal=True))      # positive control
        self.assertEqual(self.step(legacy, d=0.30), OR.CONTACT)

    def test_contact_during_hold_restarts_the_hold(self):
        """Design choice (flagged for the user): a contact step, by distance or by the swept test, breaks the 1 s
        hold; SUCCESS needs a full contact-free second after a new <= 0.60 m entry."""
        for contact_step in (dict(d=0.38), dict(d=0.55, contact=B(True))):      # point and swept contact
            tr = OR.OutcomeTracker(1)
            self.assertEqual([self.step(tr) for _ in range(8)], [OR.NONE] * 8)
            self.assertEqual(self.step(tr, **contact_step), OR.NONE)
            self.assertEqual([self.step(tr) for _ in range(9)], [OR.NONE] * 9)
            self.assertEqual(self.step(tr), OR.SUCCESS)
        tr = OR.OutcomeTracker(1)                                  # the same 19 steps without contact: earlier success
        self.assertEqual([self.step(tr) for _ in range(10)][-1], OR.SUCCESS)

    def test_obstacle_crash_is_still_judged_first(self):
        for cfg in (OR.OutcomeConfig(), replace(OR.OutcomeConfig(), contact_terminal=True)):
            tr = OR.OutcomeTracker(1, cfg)
            self.assertEqual(self.step(tr, d=0.35, crash=B(True)), OR.CRASH)                # contact + crash
            tr = OR.OutcomeTracker(1, cfg)
            self.assertEqual(self.step(tr, d=0.25, crash=B(True)), OR.CRASH)                # collision + crash
            tr = OR.OutcomeTracker(1, cfg)
            for _ in range(9):
                self.step(tr)
            self.assertEqual(self.step(tr, crash=B(True)), OR.CRASH)                         # on the success step
        tr = OR.OutcomeTracker(1)
        self.assertEqual(self.step(tr, d=0.35, out_of_bounds=B(True)), OR.OUT_OF_BOUNDS)    # contact + OOB
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.35), OR.NONE)                  # contact alone: none

    def test_contact_pays_no_terminal_reward(self):
        tr, rw = OR.OutcomeTracker(1), OR.RewardComputer(1)
        oc = tr.step(B(False), B(True), B(False), B(True), F(0.35), F(0.0), B(True), B(False),
                     target_visible=B(True), stop_latched=B(True), box_clipped=B(False))
        r, t = rw.step(outcome=oc, mass_ruled_out=F(0.0), confirmed_track=B(False), track_gt_err_m=F(0.1),
                       observe_mode=B(False), detected=B(True), target_dist=F(0.35), final_mode=B(True),
                       target_dist_prev=F(0.35), obstacle_clear_m=F(1.0), speed_xy=F(0.0),
                       move_angle_from_cam_rad=F(0.0), unknown_frac=F(0.0), u_policy=torch.zeros(1, 4),
                       u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4))
        self.assertEqual(float(t["terminal"][0]), 0.0)
        self.assertLess(float(r[0]), 0.0)                       # the overshoot term still penalises being this close
        self.assertTrue(all(float(v[0]) <= 0.0 for k, v in t.items()))   # no term pays for contact


class TestContactRecorder(unittest.TestCase):
    V0 = torch.zeros(1, 3)

    def test_closing_components(self):
        los = torch.tensor([[2.0, 0.0, 0.0]])                    # target 2 m ahead on +x
        own, tgt = OR.contact_closing_speeds(los, torch.tensor([[1.0, 0.5, 0.0]]), torch.tensor([[-0.3, 0.2, 0.0]]))
        self.assertAlmostEqual(float(own[0]), 1.0, places=6)
        self.assertAlmostEqual(float(tgt[0]), 0.3, places=6)
        # own + target = the closing rate of the centre distance (finite difference)
        p_o, p_t, v_o, v_t, h = torch.tensor([0.1, 0.2, 1.5]), torch.tensor([1.3, -0.4, 1.6]), \
            torch.tensor([0.7, -0.2, 0.1]), torch.tensor([-0.4, 0.9, 0.0]), 1e-3
        own, tgt = OR.contact_closing_speeds((p_t - p_o)[None], v_o[None], v_t[None])
        rate = -(((p_t + v_t * h) - (p_o + v_o * h)).norm() - (p_t - p_o).norm()) / h
        self.assertAlmostEqual(float(own[0] + tgt[0]), float(rate), places=2)

    def test_attribution_own_target_and_tie(self):
        rec = OR.ContactRecorder(4)
        los = torch.tensor([[1.0, 0.0, 0.0]] * 4)
        v_own = torch.tensor([[1.0, 0, 0], [0, 0, 0], [0.4, 0, 0], [0.5, 0, 0]])
        v_tgt = torch.tensor([[0, 0, 0], [-1.0, 0, 0], [-1.2, 0, 0], [-0.5, 0, 0]])     # target toward us = -x
        onset = rec.step(B(True, True, True, True), los, v_own, v_tgt, t=3.0)
        self.assertEqual(onset.tolist(), [True] * 4)
        self.assertEqual(rec.first_by.tolist(), [OR.CONTACT_BY_OWN, OR.CONTACT_BY_TARGET, OR.CONTACT_BY_TARGET,
                                                 OR.CONTACT_BY_OWN])                    # tie -> our vehicle
        self.assertEqual(rec.own_onsets.tolist(), [1, 0, 0, 1])
        self.assertEqual(rec.target_onsets.tolist(), [0, 1, 1, 0])
        self.assertAlmostEqual(float(rec.first_target_close[2]), 1.2, places=6)
        self.assertAlmostEqual(float(rec.first_own_close[2]), 0.4, places=6)
        self.assertEqual(rec.first_t.tolist(), [3.0] * 4)

    def test_onsets_steps_alive_and_reset(self):
        rec = OR.ContactRecorder(2)
        los = torch.tensor([[1.0, 0.0, 0.0]] * 2)
        own_v, tgt_v = torch.tensor([[1.0, 0, 0]] * 2), torch.zeros(2, 3)
        pattern = [(False, False), (True, False), (True, True), (False, True), (True, True)]
        for k, (a, b) in enumerate(pattern):
            # env 1 is dead from step 3 on: its later contact flags are ignored
            rec.step(B(a, b), los, own_v if k < 4 else -own_v, tgt_v if k < 4 else torch.tensor([[-2.0, 0, 0]] * 2),
                     alive=B(True, k < 3))
        self.assertEqual(rec.steps.tolist(), [3, 1])
        self.assertEqual(rec.onsets.tolist(), [2, 1])
        self.assertEqual(rec.own_onsets.tolist(), [1, 1])
        self.assertEqual(rec.target_onsets.tolist(), [1, 0])          # env 0's second onset: the target closed
        self.assertEqual(rec.first_by.tolist(), [OR.CONTACT_BY_OWN, OR.CONTACT_BY_OWN])   # first onset kept
        r = rec.records()
        self.assertEqual(r["contact"].tolist(), [True, True])
        summ = OR.summarise_contacts(r)
        self.assertEqual((summ["contact_episodes"], summ["first_by_own"], summ["first_by_target"], summ["onsets"]),
                         (2, 2, 0, 3))
        rec.reset(torch.tensor([0]))
        self.assertEqual((rec.steps.tolist(), rec.onsets.tolist(), rec.first_by.tolist()), ([0, 1], [0, 1], [0, 1]))
        self.assertTrue(math.isnan(float(rec.first_own_close[0])))
        none = OR.ContactRecorder(3)                                    # negative control: no contact, no record
        none.step(B(False, False, False), torch.ones(3, 3), torch.ones(3, 3), torch.zeros(3, 3))
        self.assertEqual(OR.summarise_contacts(none.records())["contact_episodes"], 0)


class TestBenchContactWiring(unittest.TestCase):
    """bench.run_batch (motar_vnext only): contact keeps the episode running and is recorded per episode."""

    def test_contact_recorded_not_terminal(self):
        from motar_vnext import bench as BB
        prev = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            got = {}
            for ct in (False, True):
                cfg = BB.BenchConfig(num_envs=2, num_bars=1, seed=503, episode_s=1.0, behaviour="hover", hidden="any",
                                     target_motion="static", moving_obstacles=0, target_dist_range=(0.30, 0.35),
                                     target_quad=False, sky_false_p=0.0,
                                     outcome_cfg=replace(OR.OutcomeConfig(), contact_terminal=ct))
                got[ct] = BB.run_batch(cfg, filter_level="OFF", max_steps=3)
        finally:
            torch.set_num_threads(prev)
        new, old = got[False], got[True]
        self.assertTrue(bool((new["min_tdist"] <= 0.40).all()))                  # the episodes are in contact
        self.assertEqual(new["outcome"].tolist(), [OR.TIMEOUT] * 2)              # not ended by the contact
        self.assertEqual(new["alive_steps"].tolist(), [3, 3])
        self.assertEqual((new["contact_steps"].tolist(), new["contact_onsets"].tolist()), ([3, 3], [1, 1]))
        self.assertEqual(new["contact_first_by"].tolist(), [OR.CONTACT_BY_OWN] * 2)    # hovering, static: tie -> own
        self.assertFalse(new["contact_terminal"])
        self.assertEqual(BB.summarise(new)["contacts"]["contact_episodes"], 2)
        self.assertEqual(old["outcome"].tolist(), [OR.CONTACT] * 2)              # replay positive control
        self.assertEqual(old["alive_steps"].tolist(), [1, 1])


class TestDecision20261204_3(unittest.TestCase):
    """D-2026-12-04-3 (user 2026-12-04, amends -2): centre distance <= 0.30 m (provisional, R5-3 measurement pending)
    is the TARGET_COLLISION failure, right after obstacle CRASH; (0.30, 0.40] m stays the reported contact flag."""

    def step(self, tr, d=0.59, v=0.0, **overrides):
        kw = dict(crash=B(False), contact=B(d <= 0.40), out_of_bounds=B(False), final_mode=B(True),
                  target_dist=F(d), rel_speed=F(v), detected=B(True), timeout=B(False), target_visible=B(True),
                  stop_latched=B(True), box_clipped=B(False))
        kw.update(overrides)
        return int(tr.step(**kw)[0])

    def test_named_provisional_constant(self):
        self.assertEqual(OR.TARGET_COLLISION_R_M, 0.30)
        self.assertEqual(OR.OutcomeConfig().target_collision_r_m, OR.TARGET_COLLISION_R_M)   # literal default == constant
        self.assertEqual(OR.OUTCOME_NAMES[OR.TARGET_COLLISION], "target_collision")
        self.assertEqual(OR.TERMINAL_FIELDS[OR.TARGET_COLLISION], "r_target_collision")

    def test_boundary_029_030_031(self):
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.29), OR.TARGET_COLLISION)
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.30), OR.TARGET_COLLISION)     # inclusive
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.31), OR.NONE)                 # contact flag only
        # the caller's swept test (a fast pass through the target between samples) counts too
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.50, contact=B(True), target_collision=B(True)),
                         OR.TARGET_COLLISION)
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.50, target_collision=B(False)), OR.NONE)
        # off switches: no target-collision rule, and the pre-decision replay (one CONTACT failure at 0.40 m)
        self.assertEqual(self.step(OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), target_collision_r_m=None)),
                                   d=0.29), OR.NONE)
        self.assertEqual(self.step(OR.OutcomeTracker(1, replace(OR.OutcomeConfig(), contact_terminal=True)), d=0.29),
                         OR.CONTACT)

    def test_priority_crash_first_then_target_collision(self):
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.25, crash=B(True)), OR.CRASH)
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.25, out_of_bounds=B(True)), OR.TARGET_COLLISION)
        self.assertEqual(self.step(OR.OutcomeTracker(1), d=0.25, timeout=B(True)), OR.TARGET_COLLISION)
        for bad, want in ((dict(d=0.29), OR.TARGET_COLLISION), (dict(d=0.29, crash=B(True)), OR.CRASH),
                          (dict(d=0.31), OR.NONE), (dict(), OR.SUCCESS)):              # last = positive control
            tr = OR.OutcomeTracker(1)
            self.assertEqual([self.step(tr) for _ in range(9)], [OR.NONE] * 9)
            self.assertEqual(self.step(tr, **bad), want)                              # on the success step

    def test_terminal_reward(self):
        rc = OR.RewardConfig()
        rw = OR.RewardComputer(1, rc)
        _, t = rw.step(outcome=torch.full((1,), OR.TARGET_COLLISION), mass_ruled_out=F(0), confirmed_track=B(False),
                       track_gt_err_m=F(0.1), observe_mode=B(False), detected=B(True), target_dist=F(0.25),
                       final_mode=B(True), target_dist_prev=F(0.3), obstacle_clear_m=F(1.0), speed_xy=F(0.0),
                       move_angle_from_cam_rad=F(0.0), unknown_frac=F(0.0), u_policy=torch.zeros(1, 4),
                       u_filtered=torch.zeros(1, 4), du=torch.zeros(1, 4))
        self.assertEqual(float(t["terminal"][0]), rc.r_target_collision)
        self.assertEqual(rc.r_target_collision, -15.0)

    def test_collision_attribution(self):
        rec = OR.ContactRecorder(3)
        los = torch.tensor([[1.0, 0.0, 0.0]] * 3)
        v_own = torch.tensor([[1.0, 0, 0], [0, 0, 0], [1.0, 0, 0]])
        v_tgt = torch.tensor([[0, 0, 0], [-1.0, 0, 0], [0, 0, 0]])
        rec.step(B(True, True, True), los, v_own, v_tgt, collision=B(True, True, False))
        self.assertEqual(rec.collision_by.tolist(), [OR.CONTACT_BY_OWN, OR.CONTACT_BY_TARGET, OR.CONTACT_BY_NONE])
        self.assertAlmostEqual(float(rec.collision_target_close[1]), 1.0, places=6)
        self.assertTrue(math.isnan(float(rec.collision_own_close[2])))                 # no collision: no record
        rec.step(B(True, True, True), los, -v_own, -v_tgt, collision=B(True, True, True))
        self.assertEqual(rec.collision_by.tolist(), [OR.CONTACT_BY_OWN, OR.CONTACT_BY_TARGET, OR.CONTACT_BY_TARGET])
        summ = OR.summarise_contacts(rec.records())
        self.assertEqual((summ["target_collision_by_own"], summ["target_collision_by_target"]), (1, 2))
        rec.reset(torch.tensor([1]))
        self.assertEqual(rec.collision_by.tolist(), [OR.CONTACT_BY_OWN, OR.CONTACT_BY_NONE, OR.CONTACT_BY_TARGET])

    def test_bench_target_collision_ends_the_episode(self):
        from motar_vnext import bench as BB
        prev = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            cfg = BB.BenchConfig(num_envs=2, num_bars=1, seed=503, episode_s=1.0, behaviour="hover", hidden="any",
                                 target_motion="static", moving_obstacles=0, target_dist_range=(0.20, 0.25),
                                 target_quad=False, sky_false_p=0.0)
            res = BB.run_batch(cfg, filter_level="OFF", max_steps=3)
        finally:
            torch.set_num_threads(prev)
        self.assertEqual(res["outcome"].tolist(), [OR.TARGET_COLLISION] * 2)
        self.assertEqual(res["alive_steps"].tolist(), [1, 1])
        self.assertEqual(res["target_collision_by"].tolist(), [OR.CONTACT_BY_OWN] * 2)   # hovering, static: tie
        self.assertEqual(BB.summarise(res)["counts"]["target_collision"], 2)


class TestDecision20261204_4(unittest.TestCase):
    """D-2026-12-04-4 item 4: small capped per-step penalty while the centre distance is in (0.30, 0.40] m."""

    @staticmethod
    def close_term(rw, d):
        n = len(d)
        z = torch.zeros(n)
        _, t = rw.step(outcome=torch.full((n,), OR.NONE), mass_ruled_out=z, confirmed_track=torch.zeros(n, dtype=torch.bool),
                       track_gt_err_m=z, observe_mode=torch.zeros(n, dtype=torch.bool),
                       detected=torch.ones(n, dtype=torch.bool), target_dist=F(*d),
                       final_mode=torch.zeros(n, dtype=torch.bool), target_dist_prev=F(*d), obstacle_clear_m=z + 1.0,
                       speed_xy=z, move_angle_from_cam_rad=z, unknown_frac=z, u_policy=torch.zeros(n, 4),
                       u_filtered=torch.zeros(n, 4), du=torch.zeros(n, 4))
        return t["close"].tolist()

    def test_named_constants_and_scale(self):
        rc = OR.RewardConfig()
        self.assertEqual((rc.k_close, rc.cap_close), (0.05, 2.0))
        self.assertEqual(rc.close_band_m, (OR.TARGET_COLLISION_R_M, OR.OutcomeConfig().contact_r_m))
        self.assertLess(rc.cap_close, rc.r_success / 2)                    # a success after contact stays positive
        self.assertLess(rc.cap_close, -rc.r_target_collision)              # colliding is never cheaper than lingering
        self.assertLessEqual(rc.k_close, rc.r_observe)                     # smallest step magnitude in the table

    def test_band_boundaries(self):
        got = self.close_term(OR.RewardComputer(5), [0.30, 0.31, 0.40, 0.41, 0.29])
        self.assertEqual([round(x, 6) for x in got], [0.0, -0.05, -0.05, 0.0, 0.0])
        # 0.30 itself is TARGET_COLLISION (terminal -15), not the shaping band
        self.assertEqual(int(OR.OutcomeTracker(1).step(B(False), B(True), B(False), B(True), F(0.30), F(0.0), B(True),
                                                        B(False), target_visible=B(True), stop_latched=B(True),
                                                        box_clipped=B(False))[0]), OR.TARGET_COLLISION)

    def test_cap_reset_and_off_switch(self):
        rw = OR.RewardComputer(2)
        total = [0.0, 0.0]
        for _ in range(60):                                                 # 6 s in the band
            total = [a + b for a, b in zip(total, self.close_term(rw, [0.35, 0.60]))]
        self.assertAlmostEqual(total[0], -2.0, places=4)                    # capped
        self.assertEqual(total[1], 0.0)                                     # outside the band: never paid
        rw.reset(torch.tensor([0]))
        self.assertAlmostEqual(self.close_term(rw, [0.35, 0.35])[0], -0.05, places=6)
        off = OR.RewardComputer(1, replace(OR.RewardConfig(), k_close=0.0))
        self.assertEqual(self.close_term(off, [0.35]), [0.0])

    def test_bench_new_run_pays_it_and_legacy_replay_does_not(self):
        from motar_vnext import bench as BB
        prev = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            got = {}
            for ct in (False, True):
                cfg = BB.BenchConfig(num_envs=2, num_bars=1, seed=503, episode_s=1.0, behaviour="hover", hidden="any",
                                     target_motion="static", moving_obstacles=0, target_dist_range=(0.32, 0.38),
                                     target_quad=False, sky_false_p=0.0,
                                     outcome_cfg=replace(OR.OutcomeConfig(), contact_terminal=ct))
                got[ct] = BB.run_batch(cfg, filter_level="OFF", max_steps=3)
        finally:
            torch.set_num_threads(prev)
        self.assertTrue(bool(((got[False]["min_tdist"] > 0.30) & (got[False]["min_tdist"] <= 0.40)).all()))
        self.assertEqual([round(x, 5) for x in got[False]["terms"]["close"].tolist()], [-0.15, -0.15])
        self.assertEqual(got[True]["terms"]["close"].tolist(), [0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
