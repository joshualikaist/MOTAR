"""T0 confirmation/provenance regression controls; CPU, no Isaac Gym or CUDA.

The fixed-state requester/command tests use an inert subgoal/reach fixture and a pass-through F to inspect its
inputs. They verify wiring and hold predicates, not closed-loop tracking or filter geometry performance.
"""
from dataclasses import replace
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import torch
from motar_vnext import bench as BB, bench_batched as BBB, gpu_port as GP, local_map as LM
from motar_vnext import obs_builder as OB, outcome_reward as OR, pipeline as PL, planner_a as PA, safety_filter as SF
from motar_vnext.imitation import dagger as DG, dagger_batched as DB, privilege as PV, teacher as TE


def fixture(pipe_cls=PL.VNextPipeline, modes=(), *, confirmed=True, detected=True, clipped=False, alive=True,
            trailing=True):
    pipe = pipe_cls(1)
    p = torch.tensor([[0., 0., 1.5]])
    tp = torch.tensor([[0.57, 0., 1.5]])
    v = torch.tensor([[1., 0., 0.]])
    pipe.reset(torch.arange(1), p)
    pipe.modes.mode[:] = PA.FINAL
    pipe.modes.confirmed[:] = confirmed
    pipe.track.x[:] = torch.cat([tp, v], -1)
    pipe.track.active[:] = True
    sg = PA.SubGoal(torch.zeros(1, 2), torch.zeros(1), torch.zeros(1, 3))
    out = NS(t=0., p_est=p, v_est=v, yaw=torch.zeros(1), det_valid=torch.tensor([detected]),
             clipped_now=torch.tensor([clipped]), blocked=torch.zeros_like(pipe.lmap.n_obs, dtype=torch.bool),
             cls=torch.full_like(pipe.lmap.n_obs, LM.FREE), extras={}, subgoal=sg, r_box_now=torch.tensor([.57]),
             mode=pipe.modes.mode, actor=OB.unpack_actor(torch.zeros(1, OB.ACTOR_FLAT_DIM)))
    sim = dict(alive=torch.tensor([alive]), p_est=p, p_true=p, target_p=tp, target_v=v,
               target_acc=torch.zeros_like(v))
    cfg = replace(TE.TeacherConfig(), gt_target_modes=modes, trailing_approach=trailing)
    teacher = TE.PrivilegedTeacher(1, pipe, cfg)
    teacher.reach_grid = lambda out, pipe, gt, use: (out.blocked, torch.zeros_like(use))
    teacher.motion.subgoal = lambda *args, **kwargs: sg
    return pipe, out, sim, teacher


def act(teacher, pipe, out, sim):
    gt = PV.GTView(sim, 1, gt_target_modes=teacher.cfg.gt_target_modes)
    return teacher.act(out, pipe, gt, alive=sim['alive'])


def passthrough(cfg, fx):
    n = fx.v_des.shape[0]
    return fx.v_des.clone(), dict(reason=torch.zeros(n, dtype=torch.long),
                                 nonbrake_feasible=torch.ones(n, dtype=torch.bool),
                                 intervention_mps=torch.zeros(n), feasible_share=torch.ones(n))


class T0ConfirmationTest(unittest.TestCase):
    def test_measured_trailing_approach_is_enabled_before_latching(self):
        rows = []
        for trailing in [False, True]:
            pipe, out, sim, teacher = fixture(trailing=trailing)
            pipe.track.x[:, :3] = torch.tensor([[0., 1.6, 1.5]])
            result = act(teacher, pipe, out, sim)
            self.assertFalse(bool(result.latched[0]))
            self.assertFalse(bool(result.known[0]))
            rows.append(result.v_des)
        self.assertGreater(float((rows[0]-rows[1]).abs().max()), .01)

    def test_confirmed_measured_track_latches_without_GT_provenance(self):
        pipe, out, sim, teacher = fixture()
        result = act(teacher, pipe, out, sim)
        self.assertTrue(bool(result.latched[0]))
        self.assertFalse(bool(result.known[0]))
        self.assertEqual(int(result.priv[0] & PV.PRIV_GT_TARGET), 0)
        self.assertNotEqual(int(result.priv[0] & PV.PRIV_MEASURED_TRACK), 0)
        self.assertFalse(bool(pipe.modes.latched[0]))

    def test_fresh_unconfirmed_undetected_clipped_dead_cases_do_not_latch(self):
        for bad in [dict(confirmed=False), dict(detected=False), dict(clipped=True), dict(alive=False)]:
            with self.subTest(bad=bad):
                pipe, out, sim, teacher = fixture(**bad)
                result = act(teacher, pipe, out, sim)
                self.assertFalse(bool(result.latched[0]))
                self.assertFalse(bool(result.known[0]))
        pipe, out, sim, teacher = fixture()
        self.assertTrue(bool(act(teacher, pipe, out, sim).latched[0]))
        pipe.modes.confirmed[:] = False
        self.assertFalse(bool(act(teacher, pipe, out, sim).latched[0]))

    def test_GT_twins_leave_T0_requests_and_flags_exact_but_change_T(self):
        for modes in [(), PV.GT_TARGET_MODES_DEFAULT]:
            a = fixture(modes=modes); b = fixture(modes=modes)
            b[2]['target_p'] = torch.tensor([[1.4, .3, 1.5]])
            b[2]['target_v'] = torch.tensor([[.3, .7, 0.]])
            b[2]['target_acc'] = torch.tensor([[.2, -.4, 0.]])
            aa = act(a[3], *a[:3]); bb = act(b[3], *b[:3])
            if not modes:
                for key in ['v_des', 'yaw_rate', 'actions', 'priv', 'override', 'latched', 'known']:
                    self.assertTrue(torch.equal(getattr(aa, key), getattr(bb, key)), key)
            else:
                self.assertGreater(float((aa.actions-bb.actions).abs().max()), .01)
                self.assertTrue(bool(aa.known[0]) and bool(bb.known[0]))
                self.assertNotEqual(int(aa.priv[0] & PV.PRIV_GT_TARGET), 0)

    def test_requester_command_executed_latch_reaches_hold_success(self):
        for pipe_cls, req_cls in [(PL.VNextPipeline, DG.ImitationRequester),
                                  (GP.BatchedPipeline, DB.BatchedImitationRequester)]:
            for bad in [{}, dict(detected=False), dict(clipped=True), dict(confirmed=False)]:
                with self.subTest(pipe=pipe_cls.__name__, bad=bad):
                    pipe, out, sim, teacher = fixture(pipe_cls, **bad)
                    if req_cls is DG.ImitationRequester:
                        req = req_cls(None, teacher_cfg=teacher.cfg)
                    else:
                        req = req_cls(None, device='cpu', env_gids=torch.arange(1), teacher_cfg=teacher.cfg)
                    req.teacher = teacher
                    tracker = OR.OutcomeTracker(1)
                    latch_count = 0
                    with patch.object(SF, 'apply', side_effect=passthrough):
                        for k in range(10):
                            out.t = k*.1
                            request = req(k, out, pipe, sim)
                            pipe.mask_hint = getattr(request, 'mask_hint', None)
                            oracle = dict(teacher_mask=request.teacher_mask, teacher_latched=request.teacher_latched,
                                          teacher_known=request.teacher_known, p_true=sim['p_true'],
                                          teacher_target=dict(p=sim['target_p'], v=sim['target_v']))
                            v_cmd, _, info = pipe.command(out, request.v_des, request.yaw_rate,
                                                          allow_latch=~request.teacher_mask, oracle=oracle)
                            req.after_command(k, out, pipe, sim, info, request)
                            latch_count += int(info['d_latch'][0])
                            code = tracker.step(torch.tensor([False]), torch.tensor([False]), torch.tensor([False]),
                                                torch.tensor([True]), torch.tensor([.57]), torch.zeros(1),
                                                out.det_valid, torch.tensor([False]), target_visible=torch.tensor([True]),
                                                stop_latched=info['d_latch'], box_clipped=out.clipped_now)
                            self.assertFalse(bool(request.teacher_known[0]))
                            self.assertFalse(bool(pipe.modes.latched[0]))
                            self.assertEqual(int(tracker.hold[0]), 0 if bad else k+1)
                            if not bad:
                                self.assertTrue(torch.equal(v_cmd, sim['target_v']))
                    self.assertEqual(latch_count, 0 if bad else 10)
                    self.assertEqual(int(code[0]), OR.NONE if bad else OR.SUCCESS)

    def test_filter_GT_replacement_requires_actual_GT_use_in_both_pipelines(self):
        for pipe_cls in [PL.VNextPipeline, GP.BatchedPipeline]:
            for modes in [(), PV.GT_TARGET_MODES_DEFAULT]:
                with self.subTest(pipe=pipe_cls.__name__, modes=modes):
                    pipe, out, sim, teacher = fixture(pipe_cls, modes=modes)
                    sim['target_p'] = torch.tensor([[3., 1., 1.5]])
                    sim['target_v'] = torch.tensor([[.1, .4, 0.]])
                    result = act(teacher, pipe, out, sim)
                    captured = []
                    def capture(cfg, fx):
                        captured.append((fx.target_p.clone(), fx.target_v.clone(), fx.target_sigma.clone()))
                        return passthrough(cfg, fx)
                    oracle = dict(teacher_mask=torch.tensor([True]), teacher_latched=result.latched,
                                  teacher_known=result.known, p_true=sim['p_true'],
                                  teacher_target=dict(p=sim['target_p'], v=sim['target_v']))
                    pipe.mask_hint = 'all'
                    with patch.object(SF, 'apply', side_effect=capture):
                        pipe.command(out, result.v_des, result.yaw_rate, allow_latch=False, oracle=oracle)
                    self.assertEqual(len(captured), 1)
                    tp, tv, sigma = captured[0]
                    self.assertTrue(torch.equal(tp, sim['target_p'] if modes else pipe.track.x[:, :3]))
                    self.assertTrue(torch.equal(tv, sim['target_v'] if modes else pipe.track.x[:, 3:]))
                    self.assertTrue(torch.equal(sigma, torch.zeros_like(sigma) if modes else pipe.track.pos_sigma()))
                    if not modes:
                        self.assertGreater(float(sigma.min()), 0.)

    def test_direct_teacher_entrypoints_forward_configured_GT_modes(self):
        seen = []
        original = TE.PrivilegedTeacher.act
        def capture(teacher, out, pipe, gt, alive=None):
            seen.append(gt.gt_target_modes)
            return original(teacher, out, pipe, gt, alive=alive)
        for run in [BB.run_batch, BBB.run_batch_batched]:
            for modes in [(), PV.GT_TARGET_MODES_DEFAULT]:
                seen.clear()
                cfg = BB.BenchConfig(num_envs=2, num_bars=8, hidden='any', target_motion='static',
                                     moving_obstacles=0, cam_downsample=16, episode_s=1., target_quad=False,
                                     sky_false_p=0., seed=41, behaviour='teacher')
                tcfg = replace(TE.TeacherConfig(), gt_target_modes=modes)
                with patch.object(TE.PrivilegedTeacher, 'act', new=capture):
                    if run is BB.run_batch:
                        run(cfg, max_steps=1, teacher_cfg=tcfg)
                    else:
                        # The batched direct path exposes a teacher-class extension, not a teacher_cfg argument.
                        base = GP.batched_teacher_class()
                        class ConfiguredTeacher(base):
                            def __init__(self, n, pipe, **kwargs):
                                super().__init__(n, pipe, tcfg, **kwargs)
                        with patch.object(GP, 'batched_teacher_class', return_value=ConfiguredTeacher):
                            run(cfg, max_steps=1)
                self.assertEqual(seen, [tuple(modes)])


class HoldDiagnosticTest(unittest.TestCase):
    def test_native_digest_excludes_only_named_wall_times_and_preserves_raw_hashes(self):
        from tools.vnext_hold_diagnosis import result_digest
        a = dict(cmd=torch.tensor([[1., 2.]]), wall_s=1., target_records=dict(plan_wall_s=2., plan_calls=3))
        b = dict(cmd=a['cmd'].clone(), wall_s=8., target_records=dict(plan_wall_s=9., plan_calls=3))
        self.assertEqual(result_digest(a), result_digest(b))
        self.assertNotEqual(result_digest(a, include_wall=True), result_digest(b, include_wall=True))
        b['cmd'][0, 0] += 1.
        self.assertNotEqual(result_digest(a), result_digest(b))
        b['cmd'] = a['cmd']; b['target_records']['plan_calls'] += 1
        self.assertNotEqual(result_digest(a), result_digest(b))
        self.assertNotEqual(result_digest(dict(other=dict(wall_s=1.))),
                            result_digest(dict(other=dict(wall_s=2.))))

    def test_actual_predicates_positive_resets_and_detection_fraction(self):
        rows = []
        tracker = OR.OutcomeTracker(12, diagnostic_hook=rows.append)
        b = lambda: torch.ones(12, dtype=torch.bool)
        for step in range(10):
            final, visible, latch, unclipped, detected = b(), b(), b(), b(), b()
            distance = torch.full((12,), .57); speed = torch.zeros(12)
            crash, contact, oob = ~b(), ~b(), ~b()
            # Row0 positive, rows1..8 break one actual necessary condition at step4.
            if step == 4:
                final[1] = False; visible[2] = False; latch[3] = False; unclipped[4] = False
                speed[5] = .31; distance[6] = .71; contact[7] = True; distance[8] = .40
            detected[9] = step not in (2, 3, 4)   # completed hold fails80% detection, then restarts
            detected[10] = step != 4            # one miss still succeeds
            distance[11] = .65                   # never enters despite otherwise admissible follow
            out = tracker.step(crash, contact, oob, final, distance, speed, detected, ~b(),
                               target_visible=visible, stop_latched=latch, box_clipped=~unclipped)
        self.assertEqual(len(rows), 10)
        self.assertEqual(out[0].item(), OR.SUCCESS)
        self.assertEqual(out[10].item(), OR.SUCCESS)
        self.assertTrue((out[1:10] != OR.SUCCESS).all())
        self.assertEqual(tracker.hold[11].item(), 0)
        self.assertTrue(rows[4]['hold_before'][1:9].eq(4).all())
        self.assertTrue(rows[4]['hold_after'][1:9].eq(0).all())
        self.assertTrue(rows[-1]['bad_detection'][9])
        self.assertFalse(rows[4]['holding'][11])
        self.assertTrue(rows[4]['holding'][10])

    def test_hook_mutation_cannot_change_actual_state_or_success(self):
        def poison(values):
            for value in values.values():
                value.zero_()
        a, b = OR.OutcomeTracker(1), OR.OutcomeTracker(1, diagnostic_hook=poison)
        yes, no = torch.tensor([True]), torch.tensor([False])
        for _ in range(10):
            args = (no, no, no, yes, torch.tensor([.57]), torch.tensor([0.]), yes, no)
            kw = dict(target_visible=yes, stop_latched=yes, box_clipped=no)
            self.assertTrue(torch.equal(a.step(*args, **kw), b.step(*args, **kw)))
            self.assertTrue(torch.equal(a.hold, b.hold))
        self.assertEqual(a.hold.item(), 10)

    def test_trace_replays_actual_success_and_rejects_wrong_judgement_time(self):
        import numpy as np
        from motar_vnext.imitation.hold_diagnostic import HoldTrace, summarize
        trace = HoldTrace(10, 1)
        tracker = OR.OutcomeTracker(1, diagnostic_hook=trace.outcome)
        yes, no = torch.tensor([True]), torch.tensor([False])
        p = torch.tensor([[0., 0., 1.5]]); target = p + torch.tensor([[.57, 0., 0.]])
        v = torch.tensor([[1., 0., 0.]]); drift = torch.tensor([[.2, 0., 0.]])
        for _ in range(10):
            trace.command(alive=yes, track_active=yes, confirmed=yes, track=torch.cat([target+drift, v], -1),
                          target_p=target, target_v=v, p_est=p+drift, p_true=p,
                          f_in=torch.zeros(1, 4), f_out=torch.zeros(1, 4))
            outcome = tracker.step(no, no, no, yes, torch.tensor([.57]), torch.tensor([0.]), yes, no,
                                   target_visible=yes, stop_latched=yes, box_clipped=no)
            trace.judgement(alive=yes, p_true=p, target_p=target, v_true=v, target_v=v, outcome=outcome)
        arrays = trace.arrays()
        report = summarize(arrays, tracker.cfg, outcome.numpy(), np.array([False]))
        self.assertEqual(report['funnel']['success'], 1)
        self.assertLess(report['track_error_final']['position_m']['p50'], 1e-6)
        arrays['judge_target_p'] += 1.
        with self.assertRaisesRegex(RuntimeError, 'distance_from_post_geometry'):
            summarize(arrays, tracker.cfg, outcome.numpy(), np.array([False]))
        with self.assertRaisesRegex(RuntimeError, 'step cap'):
            trace.command(alive=yes)


if __name__ == '__main__':
    unittest.main()
