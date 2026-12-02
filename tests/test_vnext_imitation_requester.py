"""CPU requester routing, execution parity and post-command recording controls."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
from motar_vnext import bench as BB
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF
from motar_vnext import moving_target as MT
from motar_vnext.imitation import dagger as DG
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import privilege as PV


def config(**kwargs):
    base = dict(num_envs=2, num_bars=8, hidden="any", target_motion="static", moving_obstacles=0,
                cam_downsample=16, episode_s=2., target_quad=False, sky_false_p=0., seed=41)
    base.update(kwargs)
    return BB.BenchConfig(**base)


class TestRequester(unittest.TestCase):
    def test_moving_obstacle_placement_preserves_count_and_route_start(self):
        seen = []
        original = MT.GTRouteTarget.reset
        def record(target, ids, p0, xy, half, lo, hi, support, generator=None):
            # This fixture formerly failed reset in env4 at an inflated square's corner.
            self.assertEqual(xy.shape[1],22)
            self.assertTrue(bool((xy[:,-2:].abs()<20).all()))
            delta = (xy[:,-2:] - p0[:,None,:2]).abs()
            ext = half[:,-2:] + support + target.cfg.tracking_margin_m
            self.assertFalse(bool((delta<=ext).all(-1).any()))
            seen.append(int(ids.numel()))
            return original(target,ids,p0,xy,half,lo,hi,support,generator)
        with patch.object(MT.GTRouteTarget,"reset",new=record):
            BB.run_batch(BB.BenchConfig(num_envs=8,num_bars=20,seed=11),max_steps=1)
        self.assertEqual(seen,[8])

    def test_legacy_tuple_hook_reproduces_native_planner(self):
        a, b = {}, {}
        ra = BB.run_batch(config(), max_steps=4, trace=a)
        rb = BB.run_batch(config(), max_steps=4, trace=b,
                          requester_hook=lambda k, out, pipe, sim: pipe.motion_a(out))
        self.assertEqual(len(a["actor"]), 4)
        for key in ("actor", "p", "mode", "det_valid"):
            self.assertTrue(torch.equal(torch.stack(a[key]), torch.stack(b[key])), key)
        self.assertTrue(torch.equal(ra["outcome"], rb["outcome"]))

    def test_mixed_filter_selects_per_env_once_and_keeps_private_latch_private(self):
        captured = []
        checked = []
        # Both filters share measured geometry. The private target is distinguishable only by its active mask.
        def fake_apply(cfg, fx):
            is_teacher = bool(fx.target_active[0])
            captured.append((cfg.level, fx.oracle_scene, fx.oracle_latency_s, is_teacher))
            v = torch.zeros_like(fx.v_des)
            v[:, 0] = 1. if is_teacher else .25
            n = v.shape[0]
            return v, {"reason": torch.zeros(n, dtype=torch.long), "intervention_mps": torch.zeros(n),
                       "feasible_share": torch.ones(n), "nonbrake_feasible": torch.ones(n, dtype=torch.bool)}
        def hook(k, out, pipe, sim):
            pipe.modes.mode[:] = PA.OBSERVE
            pipe.modes.confirmed[:] = True
            # Student branch must not activate a private target or latch.
            pipe.track.active[:] = False
            if k:
                checked.append(pipe.prev_cmd_H.clone())
                self.assertFalse(bool(pipe.modes.latched.any()))
            return BB.BenchRequest(torch.zeros(2, 3), torch.zeros(2), torch.tensor([True, False]),
                                   torch.tensor([True, False]), torch.ones(2, dtype=torch.bool))
        with patch.object(SF, "apply", side_effect=fake_apply):
            BB.run_batch(config(planner_cfg=replace(PA.PlannerConfig(), scan_enable=False)),
                         max_steps=2, requester_hook=hook)
        self.assertEqual(len(captured), 4)  # measured and private per step; one final history update
        self.assertEqual([x[3] for x in captured], [False, True, False, True])
        self.assertTrue(all(level in ("R4", "R6") and sc is None and lat is None
                            for level, sc, lat, _ in captured))
        self.assertEqual(len(checked), 1)
        self.assertAlmostEqual(float(checked[0][0, :2].norm()), 1., places=5)
        self.assertAlmostEqual(float(checked[0][1, :2].norm()), .25, places=5)

    def test_beta_one_matches_canonical_teacher_execution(self):
        cfg = config(filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True))
        direct, collected = {}, {}
        BB.run_batch(replace(cfg, behaviour="teacher"), max_steps=5, trace=direct)
        DG.collect(cfg, None, beta=1., max_steps=5, trace=collected)
        self.assertEqual(len(direct["actor"]), 5)
        for key in ("actor", "p", "mode", "det_valid"):
            self.assertTrue(torch.equal(torch.stack(direct[key]), torch.stack(collected[key])), key)

    def test_oracle_filters_are_rejected_before_canonical_execution(self):
        for level in tuple(SF.GT_LEVELS) + ("R6_ORACLE_L",):
            cfg = config(filter_cfg=replace(SF.FilterConfig(),level=level))
            with self.assertRaises(ValueError):
                BB.run_batch(replace(cfg,behaviour="teacher"),max_steps=1)
            with self.assertRaises(ValueError):
                DG.collect(cfg,None,max_steps=1)

    def test_beta_zero_rollout_independent_of_teacher_target_with_positive_labels(self):
        class TrackingRequester(DG.ImitationRequester):
            def __call__(self, step, out, pipe, sim):
                # Controlled confirmed-track fixture; actor comes from the unchanged pipeline.
                pipe.modes.mode[:] = PA.OBSERVE
                pipe.modes.confirmed[:] = True
                return super().__call__(step, out, pipe, sim)
        def changed(sim):
            sim = dict(sim)
            sim["target_p"] = sim["target_p"] + torch.tensor([4., -3., 0.])
            sim["target_v"] = sim["target_v"] + torch.tensor([.6, .3, 0.])
            return sim
        student = lambda obs: torch.zeros(obs.shape[0], 4)
        req_a = TrackingRequester(None, beta=0., student=student)
        req_b = TrackingRequester(None, beta=0., student=student, teacher_view_hook=changed)
        req_a.keep_trace = req_b.keep_trace = True
        a, b = {}, {}
        cfg = config(episode_s=1.2, filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True))
        ra = BB.run_batch(cfg, trace=a, requester_hook=req_a)
        rb = BB.run_batch(cfg, trace=b, requester_hook=req_b)
        self.assertTrue(bool((ra["outcome"] >= 0).all()))
        self.assertTrue(torch.equal(ra["outcome"], rb["outcome"]))
        self.assertEqual(len(a["actor"]), 12)
        self.assertTrue(torch.equal(torch.stack(a["actor"]), torch.stack(b["actor"])))
        self.assertTrue(torch.equal(torch.stack(a["p"]), torch.stack(b["p"])))
        labels_a = torch.stack([row["label"] for row in req_a.trace])
        labels_b = torch.stack([row["label"] for row in req_b.trace])
        self.assertGreater(float((labels_a-labels_b).abs().max()), .01)
        self.assertGreater(sum(int((row["priv"] & PV.PRIV_GT_TARGET != 0).sum()) for row in req_a.trace), 0)

    def test_post_command_records_first_latch_and_valid_nonoverride_control(self):
        buf = DS.RingBuffer(8)
        req = DG.ImitationRequester(buf)
        req._pending = (torch.zeros(2, DS.FLAT_N), SimpleNamespace(
            actions=torch.zeros(2, 4), override=torch.tensor([0, PV.OVR_LATCH], dtype=torch.uint8),
            priv=torch.zeros(2, dtype=torch.uint8), window_k_short=torch.zeros(2, dtype=torch.bool)),
            None, torch.zeros(2, dtype=torch.bool))
        pipe = SimpleNamespace(N=2, device=torch.device("cpu"), modes=SimpleNamespace(mode=torch.zeros(2, dtype=torch.long)))
        req.after_command(0, None, pipe, {"alive": torch.ones(2, dtype=torch.bool)},
                          {"d_latch": torch.tensor([True, False])}, None)
        data = buf.get(buf.indices())
        self.assertEqual(int(data["override"][0]), PV.OVR_LATCH)
        self.assertEqual(int(data["override"][1]), 0)
        self.assertEqual(float(data["weight"][0]), 0.)
        self.assertEqual(float(data["weight"][1]), 1.)

    def test_running_outcomes_are_not_crashes(self):
        # A shortened diagnostic batch has no timeout yet; NONE is not CRASH.
        fake = {"outcome": torch.tensor([-1, 1]), "steps": 1, "wall_s": 0.}
        with patch.object(BB, "run_batch", return_value=fake):
            summary, _, _ = DG.collect(config(), None, max_steps=1)
        self.assertEqual(summary["running"], 1)
        self.assertEqual(sum(summary["outcomes"].values()), 1)
        self.assertEqual(summary["outcomes"][BB.OUTCOME_NAMES[0]], 0)

    def test_mode_without_enforcement_is_not_recorded_as_override(self):
        buf = DS.RingBuffer(8)
        req = DG.ImitationRequester(buf)
        req._pending = (torch.zeros(4, DS.FLAT_N), SimpleNamespace(
            actions=torch.zeros(4, 4), override=torch.tensor([PV.OVR_RECOVER]*3+[PV.OVR_SCAN], dtype=torch.uint8),
            priv=torch.zeros(4, dtype=torch.uint8), window_k_short=torch.zeros(4, dtype=torch.bool)),
            None, torch.zeros(4, dtype=torch.bool))
        pipe = SimpleNamespace(N=4, device=torch.device("cpu"), modes=SimpleNamespace(
            mode=torch.tensor([PA.RECOVER,PA.HOLD,PA.RECOVER,PA.SCAN])))
        req.after_command(0,None,pipe,{"alive":torch.ones(4,dtype=torch.bool)},
                          {"d_enforced":torch.tensor([False,False,True,False]),
                           "d_scan":torch.tensor([False,False,False,True])},None)
        data = buf.get(buf.indices())
        self.assertEqual(data["override"].tolist(),[0,0,PV.OVR_RECOVER,PV.OVR_SCAN])
        self.assertEqual(data["weight"].tolist(),[1.,1.,0.,0.])


if __name__ == "__main__":
    unittest.main()
