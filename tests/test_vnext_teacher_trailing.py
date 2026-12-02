"""Teacher-only trailing approach: privilege boundaries and meaningful controls."""
import unittest
import torch
from motar_vnext import planner_a as P


def request(mode=P.OBSERVE, *, confirmed=True, rear=False, stationary=False, latched=False):
    p = torch.tensor([[-2.5 if rear else (0.57 if latched else 3.), 0., 1.5]])
    tv = torch.tensor([[0. if stationary else 1., 0., 0.]])
    return dict(mode=torch.tensor([mode]), confirmed=torch.tensor([confirmed]),
                p=p, v=tv.clone(), yaw=torch.zeros(1), track_p=torch.tensor([[1., 1., 1.5]]),
                track_v=torch.tensor([[.3, .2, 0.]]),
                subgoal=P.SubGoal(xy=p[:, :2]+1, heading=torch.zeros(1), v_search=torch.tensor([[.2, 0., 0.]])),
                target_p=torch.tensor([[0., 0., 1.5]]), target_v=tv, target_acc=torch.zeros(1, 3),
                det_now=torch.tensor([latched]), clipped=torch.tensor([False]))


class TrailingTeacherTest(unittest.TestCase):
    def pair(self, kw):
        old=P.PrivilegedTeacherA(1, trailing_approach=False)
        new=P.PrivilegedTeacherA(1, trailing_approach=True)
        return old, new, old.act(**kw), new.act(**kw)

    def test_front_side_requests_orbit_but_rear_keeps_radial_law(self):
        _,_,old,new=self.pair(request())
        self.assertEqual(float(old[0][0,1]), 0.)
        self.assertGreater(abs(float(new[0][0,1])), .9)
        self.assertTrue(torch.equal(old[1],new[1]))   # yaw law unchanged
        _,_,old,new=self.pair(request(P.FINAL,rear=True))
        for a,b in zip(old,new):self.assertTrue(torch.equal(a,b))

    def test_forbidden_gt_modes_and_unconfirmed_fallback_are_exact(self):
        for mode in (P.SEARCH,P.RE_SEARCH,P.CONFIRM,P.SCAN,P.RECOVER,P.HOLD):
            kw=request(mode)
            _,_,old,new=self.pair(kw)
            for a,b in zip(old,new):self.assertTrue(torch.equal(a,b))
            kw['target_p']+=100;kw['target_v']*=10;kw['target_acc']+=20
            other=P.PrivilegedTeacherA(1,trailing_approach=True).act(**kw)
            for a,b in zip(new,other):self.assertTrue(torch.equal(a,b))
        for mode in (P.OBSERVE,P.FINAL):
            _,_,old,new=self.pair(request(mode,confirmed=False))
            for a,b in zip(old,new):self.assertTrue(torch.equal(a,b))
        # Positive privilege control: confirmed OBSERVE actually changes the request.
        _,_,old,new=self.pair(request(P.OBSERVE,confirmed=True))
        self.assertFalse(torch.equal(old[0],new[0]))

    def test_stationary_fallback_and_latched_radial_hold(self):
        for mode in (P.OBSERVE,P.FINAL):
            _,_,old,new=self.pair(request(mode,stationary=True))
            for a,b in zip(old,new):self.assertTrue(torch.equal(a,b))
        old_core,new_core,old,new=self.pair(request(P.FINAL,latched=True))
        self.assertTrue(bool(old_core.latched[0]));self.assertTrue(bool(new_core.latched[0]))
        self.assertEqual(float(old[0][0,0]),float(new[0][0,0]))  # hold radius, not 2.5 m retreat
        self.assertGreater(abs(float(new[0][0,1])), .9)          # rear orientation remains controlled
        self.assertTrue(torch.equal(old[1],new[1]))
        _,_,old,new=self.pair(request(P.FINAL,latched=False))
        self.assertFalse(torch.equal(old[0],new[0]))


if __name__ == '__main__':unittest.main()
