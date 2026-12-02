"""Seen-only teacher privilege controls; CPU, no simulator or GPU."""
import math
import types
import unittest
import torch
from motar_vnext import local_map as LM, pipeline as PL, planner_a as PA
from motar_vnext.imitation import teacher as TE, privilege as PV

class TestMovingScan(unittest.TestCase):
    def test_confirmed_current_track_hands_over_but_single_hit_does_not(self):
        cfg = PA.PlannerConfig(scan_enable=True)
        modes = PA.ModeMachine(2,cfg)
        modes.reset(torch.arange(2))
        for k in range(3):
            modes.update(k*.1,det_now=torch.tensor([True,k==0]),clipped=torch.zeros(2,dtype=torch.bool),
                         track_active=torch.ones(2,dtype=torch.bool),track_p=torch.tensor([[2.,0.,1.5]]*2),
                         track_v=torch.tensor([[1.,0.,0.]]*2),p_est=torch.tensor([[0.,0.,1.5]]*2),yaw=torch.zeros(2))
        self.assertEqual(modes.mode.tolist(),[PA.OBSERVE,PA.SCAN])
        self.assertEqual(modes.scan_handoffs.tolist(),[1,0])
        self.assertEqual(modes.scan_done.tolist(),[0,0])
        self.assertAlmostEqual(float(modes.mode_since[0]),.2)

    def test_replay_flag_keeps_full_scan_even_with_confirmed_hits(self):
        cfg = PA.PlannerConfig(scan_enable=True,scan_confirm_handoff=False)
        modes = PA.ModeMachine(1,cfg)
        modes.reset(torch.tensor([0]))
        for k in range(6):
            modes.update(k*.1,det_now=torch.tensor([True]),clipped=torch.tensor([False]),
                         track_active=torch.tensor([True]),track_p=torch.tensor([[2.,0.,1.5]]),
                         track_v=torch.zeros(1,3),p_est=torch.zeros(1,3),yaw=torch.zeros(1))
        self.assertEqual(int(modes.mode[0]),PA.SCAN)
        self.assertEqual(int(modes.scan_handoffs[0]),0)

class TestSeenOnlyMap(unittest.TestCase):
    def fixture(self):
        pipe = PL.VNextPipeline(1)
        pipe.lmap.reset(torch.tensor([0]), torch.tensor([[0., 0., 1.5]]))
        out = types.SimpleNamespace(cls=torch.full_like(pipe.lmap.n_obs, LM.FREE),
                                    p_est=torch.tensor([[0., 0., 1.5]]))
        sim = dict(p_est=out.p_est, p_true=out.p_est, target_p=out.p_est, target_v=torch.zeros(1,3),
                   boxes=(torch.tensor([[[.9,-.1,0.]]]), torch.tensor([[[1.1,.1,3.]]])))
        return pipe, out, sim

    def test_unobserved_gt_is_masked_before_inflation(self):
        pipe, out, sim = self.fixture()
        teacher = TE.PrivilegedTeacher(1, pipe)
        on = torch.tensor([True])
        empty = dict(sim, boxes=(torch.empty(1,0,3), torch.empty(1,0,3)))
        baseline, _ = teacher.reach_grid(out, pipe, PV.GTView(empty,1), on)
        unseen, _ = teacher.reach_grid(out, pipe, PV.GTView(sim,1), on)
        self.assertTrue(torch.equal(baseline, unseen))
        pipe.lmap.n_obs.fill_(1)
        seen, _ = teacher.reach_grid(out, pipe, PV.GTView(sim,1), on)
        self.assertGreater(int((seen & ~baseline).sum()), 0)
        self.assertFalse(bool(seen.all()))

    def test_unknown_open_and_forbidden_target_modes_refused(self):
        pipe, _, sim = self.fixture()
        with self.assertRaises(ValueError):
            TE.PrivilegedTeacher(1,pipe,TE.TeacherConfig(map_unknown_blocks=False))
        for mode in (PA.SEARCH, PA.RE_SEARCH, PA.CONFIRM, PA.SCAN, PA.HOLD, PA.RECOVER):
            with self.assertRaises(ValueError):
                PV.GTView(sim,1,gt_target_modes=(mode,))
        TE.PrivilegedTeacher(1,pipe)

    def test_confirmed_only_and_rotated_frame(self):
        _,_,sim = self.fixture()
        sim['target_p'] = torch.tensor([[1.,0.,2.]])
        sim['target_v'] = torch.tensor([[1.,0.,0.]])
        def rotate(x):
            return torch.stack([-x[...,1],x[...,0],x[...,2]],-1)
        sim['to_est'] = rotate
        sim['vec_to_est'] = rotate
        gt = PV.GTView(sim,1)
        fallback = torch.zeros(1,3)
        p,v,use = gt.target_state_est(torch.tensor([PA.OBSERVE]),fallback,fallback,confirmed=torch.tensor([False]))
        self.assertTrue(torch.equal(p,fallback))
        self.assertEqual(int(gt.flags[0]),0)
        p,v,use = gt.target_state_est(torch.tensor([PA.OBSERVE]),fallback,fallback,confirmed=torch.tensor([True]))
        self.assertTrue(torch.equal(p,torch.tensor([[0.,1.,2.]])))
        self.assertTrue(torch.equal(v,torch.tensor([[0.,1.,0.]])))
        boxes = gt.obstacles(torch.tensor([True]))
        self.assertTrue(torch.allclose(boxes['lo'],torch.tensor([[[-.1,.9,0.]]])))
        self.assertTrue(torch.allclose(boxes['hi'],torch.tensor([[[.1,1.1,3.]]])))

if __name__ == '__main__':
    unittest.main()
