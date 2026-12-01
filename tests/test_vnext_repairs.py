"""Non-vacuous CPU regressions for Dec2 moving-task development repairs."""
import importlib.util
import math
import pathlib
import sys
import unittest
from dataclasses import replace
import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)) if str(ROOT) not in sys.path else None
from motar_vnext import realism as R, safety_filter as F, scene as S
from motar_vnext import geometry as G, pipeline as PL, local_map as LM


class CommonContinuation(unittest.TestCase):
    def inputs(self, tx=3., tv=-1.2):
        return F.FilterInputs(t=0,p=torch.tensor([[0.,0.,1.5]]),v=torch.zeros(1,3),yaw=torch.zeros(1),
            v_des=torch.tensor([[-1.8,0.,0.]]),half_fov=.8,target_p=torch.tensor([[tx,0.,1.5]]),
            target_v=torch.tensor([[tv,0.,0.]]),target_sigma=torch.zeros(1),target_active=torch.ones(1,dtype=torch.bool),
            final_approach=torch.zeros(1,dtype=torch.bool),oracle_latency_s=torch.tensor([.2]))

    def test_no_mixing_target_safe_hold_and_obstacle_safe_brake(self):
        cfg=F.FilterConfig(level='R6_ORACLE',r6_target_keepout=True)
        sc=S.random_bar_scene(1,1)
        sc.bar_xy[:]=torch.tensor([-1.7,0.]); sc.bar_r[:]=.15
        x=self.inputs(); x.oracle_scene=sc
        _,info=F.apply(cfg,x)
        self.assertFalse(bool(info['r6']['normal_ok'][0,0]))
        # The held escape is genuinely usable without that obstacle.
        sc.bar_r[:]=0
        _,good=F.apply(cfg,x)
        self.assertTrue(bool(good['r6']['normal_ok'][0,0]))

    def test_escape_target_mask_does_not_borrow_a_safe_normal_rollout(self):
        cfg=F.FilterConfig(level='R6')
        cand=torch.tensor([[[.3,0.],[0.,0.]]])
        # Already within SOFT, monotonically escaping an obstacle. Standard
        # obstacle rollout is blocked; the escape rollout is geometrically safe.
        p=torch.zeros(1,3); occ0=torch.tensor([.25])
        pts=torch.zeros(1,2,2,3)
        dn=torch.full((1,2,2),.25); un=torch.full_like(dn,.3)
        de=torch.full_like(dn,.29)
        pk=torch.zeros(1,2,2,3)
        dk=torch.tensor([[[.28,.30],[.25,.25]]]); uk=torch.full_like(dk,.3)
        args=(cfg,cand,torch.tensor([[.3,0.]]),p,occ0,pts,dn,un,de,p,occ0,torch.tensor([.3]),pk,dk,uk)
        zero=torch.zeros(1,2,dtype=torch.bool)
        _,_,good=F.r6_select(*args,extra_block=zero,escape_target_block=zero)
        self.assertTrue(bool(good['escape_ok'][0,0]))
        bad=zero.clone(); bad[0,0]=True
        _,_,blocked=F.r6_select(*args,extra_block=zero,escape_target_block=bad)
        self.assertFalse(bool(blocked['escape_ok'][0,0]))

    def test_yaw_and_inflight_are_shared_by_target_test(self):
        cfg=F.FilterConfig()
        x=self.inputs(); x.yaw_rate_cmd=torch.tensor([1.2])
        x.sent_cmds_H=torch.tensor([[[0.,1.,-.7],[1.,0.,.9],[0.,0.,0.]]])
        cand=torch.tensor([[[-1.8,0.]]])
        got=F.continuation_points(cfg,x,cand,cfg.horizon_s)
        expected=F.rollout_points(x.p,x.v,cand,replace(cfg,control_period_s=cfg.horizon_s),
            yaw_rate=x.yaw_rate_cmd,inflight=F.inflight_of(cfg,x,cfg.latency_s))
        self.assertTrue(torch.equal(got,expected))
        straight=x.p[:,None,None,:2]+cand[:,:,None,:]*torch.arange(1,51)[None,None,:,None]*.05
        self.assertGreater(float((got[...,:2]-straight).abs().max()),.5)
        # A target placed on the actual arc is rejected, while a distant one passes.
        x.target_p=got[:,0,20]; x.target_v.zero_()
        self.assertTrue(bool(F.target_keepout_blocked(cfg,x,cand,got)[0,0]))
        x.target_p=x.target_p+100
        self.assertFalse(bool(F.target_keepout_blocked(cfg,x,cand,got)[0,0]))


class OutdoorModels(unittest.TestCase):
    def test_quad_has_holes_and_rotates(self):
        y=torch.linspace(-.105,.105,101)
        dirs=torch.stack([torch.ones_like(y),y/2,torch.zeros_like(y)],-1)[None]
        dirs=dirs/dirs.norm(dim=-1,keepdim=True)
        o=torch.zeros(1,3); p=torch.tensor([[2.,0.,0.]])
        half=torch.tensor([[.1,.1,.016]])
        q=torch.tensor([[0.,0.,0.,1.]])
        a=R.quad_range(o,dirs,p,q,half)
        self.assertGreater(int(torch.isfinite(a).sum()),0)
        self.assertGreater(int(torch.isinf(a).sum()),0)
        q2=G.quat_from_euler(torch.tensor([.4]),torch.tensor([.2]),torch.tensor([.6]))
        b=R.quad_range(o,dirs,p,q2,half)
        self.assertGreater(int((torch.isfinite(a)!=torch.isfinite(b)).sum()),0)

    def test_tilt_and_wobble_units(self):
        t=torch.linspace(0,4,200)
        qs=torch.stack([R.target_attitude(torch.tensor([[1.,0.,0.]]),torch.zeros(1,3),float(ti),torch.zeros(1,2)) for ti in t])
        roll=torch.atan2(2*(qs[...,3]*qs[...,0]+qs[...,1]*qs[...,2]),1-2*(qs[...,0]**2+qs[...,1]**2))
        self.assertLessEqual(float(roll.abs().max()),math.radians(5)+1e-6)
        self.assertGreater(float(roll.abs().max()),math.radians(4.5))
        a=R.target_attitude(torch.tensor([[1.,0.,0.]]),torch.tensor([[1.,0.,0.]]),0.,torch.zeros(1,2),0)
        pitch=torch.asin(2*(a[:,3]*a[:,1]-a[:,2]*a[:,0]))
        self.assertAlmostEqual(float(pitch),math.atan(1/9.81),places=5)

    def test_sky_only_changes_no_hit_upward_rays(self):
        rng=torch.full((1,1000),float('inf')); rng[:,:200]=2
        sky=torch.ones_like(rng,dtype=torch.bool); sky[:,:200]=False; sky[:,200:400]=False
        g=torch.Generator().manual_seed(2)
        out=R.sky_false_ranges(rng,sky,g,.1)
        self.assertTrue(torch.equal(out[:,:400],rng[:,:400]))
        self.assertGreater(int(torch.isfinite(out[:,400:]).sum()),0)
        zero=R.sky_false_ranges(rng,sky,torch.Generator().manual_seed(2),0)
        self.assertTrue(torch.equal(zero,rng))

    def test_dynamic_geometry_stays_in_route_sweep(self):
        m=R.MovingObstacles(2,3,torch.full((2,2),-20.),torch.full((2,2),20.),torch.Generator().manual_seed(1),'cpu')
        c,h=m.route_geometry()
        a=m.xy(0).clone()
        for t in range(100):
            xy=m.xy(t*.2)
            self.assertTrue(bool(((xy-c).abs()+m.half <= h+1e-6).all()))
        self.assertGreater(float((m.xy(3)-a).abs().max()),.1)


class ExactOracleGeometry(unittest.TestCase):
    def test_outer_candidate_bar_is_not_omitted_by_neighbour_limit(self):
        sc=S.random_bar_scene(1,33)
        sc.bar_xy[:]=torch.tensor([1.4,0.]); sc.bar_r[:]=.01
        sc.bar_xy[0,-1]=torch.tensor([2.8,0.]); sc.bar_r[0,-1]=.1
        pts=torch.tensor([[[0.,0.,1.5],[2.8,0.,1.5]]])
        old=S.nearest_surface_distance(sc,pts)
        exact=S.exact_surface_distance(sc,pts)
        self.assertGreater(float(old[0,-1]),.3)
        self.assertLess(float(exact[0,-1]),0)
        sc.bar_r[0,-1]=0
        self.assertTrue(bool((S.exact_surface_distance(sc,pts)>=.3-1e-6).all()))

    def test_chunked_distance_matches_all_bar_reference_and_empty_scene(self):
        g=torch.Generator().manual_seed(81)
        sc=S.random_bar_scene(2,40,4,generator=g)
        pts=torch.rand(2,37,3,generator=g)*4
        exact=S.exact_surface_distance(sc,pts,chunk=5)
        reference=S.nearest_surface_distance(sc,pts,k_near=40).clamp(max=.3)
        self.assertTrue(torch.allclose(exact,reference,atol=1e-6,rtol=0))
        empty=S.random_bar_scene(2,0)
        self.assertTrue(torch.isfinite(S.exact_surface_distance(empty,pts)).all())


class BatchedCertificate(unittest.TestCase):
    def test_equivalent_to_original_scalar_slab_with_positive_and_negative_cases(self):
        from motar_vnext import moving_target as M
        import numpy as np
        n=64; g=torch.Generator().manual_seed(9)
        mt=M.GTRouteTarget(n)
        bars=(torch.rand(n,9,2,generator=g)-.5)*6
        half=torch.rand(n,9,2,generator=g)*.3+.1
        start=(torch.rand(n,2,generator=g)-.5)*8
        end=(torch.rand(n,2,generator=g)-.5)*8
        start[:8]=0; end[:8]=torch.tensor([3.,0.])
        bars[:8,0]=torch.tensor([1.5,0.])
        for e in range(n):
            mt._set_geo(e,bars[e].numpy(),half[e].numpy(),np.array([-5.,-5.]),np.array([5.,5.]),.1)
        got=mt._certify_steps(start,end).tolist()
        expected=[]
        for e in range(n):
            xy,h,_,lo,hi,_,_,sup=mt._geo[e]
            expected.append(mt._rp.segment_is_safe(start[e].double().numpy(),end[e].double().numpy(),lo,hi,xy,h+sup))
        self.assertEqual(got,expected)
        self.assertGreater(sum(got),0); self.assertGreater(sum(not x for x in got),0)


class TeacherIsolation(unittest.TestCase):
    def test_search_never_uses_hidden_gt_target(self):
        from motar_vnext import planner_a as P
        mode=torch.tensor([P.SEARCH]); z=torch.zeros(1,3)
        sg=P.SubGoal(xy=torch.tensor([[1.,0.]]),heading=torch.zeros(1),v_search=torch.tensor([[1.,0.,0.]]))
        args=dict(mode=mode,confirmed=torch.tensor([False]),p=z,v=z,yaw=torch.zeros(1),track_p=z,track_v=z,
            subgoal=sg,target_v=torch.tensor([[1.2,0.,0.]]),target_acc=z,det_now=torch.tensor([False]),clipped=torch.tensor([False]))
        a=P.PrivilegedTeacherA(1); b=P.PrivilegedTeacherA(1)
        x=a.act(target_p=torch.tensor([[5.,4.,0.]]),**args)
        y=b.act(target_p=torch.tensor([[-8.,9.,0.]]),**args)
        self.assertTrue(torch.equal(x[0],y[0])); self.assertTrue(torch.equal(x[1],y[1]))
        self.assertFalse(bool(x[2][0]))
        args.update(mode=torch.tensor([P.FINAL]),confirmed=torch.tensor([True]),det_now=torch.tensor([True]))
        x=a.act(target_p=torch.tensor([[.57,0.,0.]]),**args)
        self.assertTrue(bool(x[2][0])); self.assertGreater(float(x[0][0,0]),1)

    def test_scene_conversion_and_relative_sweep(self):
        sc=S.random_bar_scene(1,1); sc.target_quad=True
        sc.target_q=torch.tensor([[.1,0.,0.,.995]])
        cp=sc.to('cpu')
        self.assertTrue(cp.target_quad); self.assertTrue(torch.equal(cp.target_q,sc.target_q))
        p=torch.tensor([[.4875,0.,1.5]])
        c0=torch.zeros(1,1,2); c1=torch.tensor([[[.015,0.]]])
        clr=R.swept_cylinder_clearance(p,p,c0,c1,.3,.1)
        self.assertLess(float(clr),.18)
        far=R.swept_cylinder_clearance(p+1,p+1,c0,c1,.3,.1)
        self.assertGreater(float(far),.18)


class D5TargetMotion(unittest.TestCase):
    def test_invalid_dt_and_long_run_rebases_small_buffer(self):
        from motar_vnext import moving_target as M
        mt=M.GTRouteTarget(1,replace(M.MovingTargetConfig(),max_route_pts=64),seed=43)
        mt.reset([0],torch.tensor([[0.,0.,1.5]]),torch.empty(1,0,2),torch.empty(1,0,2),
                 torch.full((1,2),-20.),torch.full((1,2),20.),.15)
        for bad in (0.,-0.1,float('nan'),float('inf')):
            before=mt.p.clone()
            with self.assertRaisesRegex(ValueError,'dt'):mt.step(bad)
            self.assertTrue(torch.equal(before,mt.p))
        for _ in range(4000):mt.step(.1)
        self.assertGreater(int(mt.routes[0]),40)
        self.assertLess(int(mt.npts[0]),64)
        self.assertLess(len(mt._legs[0]),12)
        self.assertTrue(bool(torch.isfinite(mt.v).all()))

    def test_anticipatory_fillet_limits_and_continuing_goals(self):
        from motar_vnext import moving_target as M
        mt=M.GTRouteTarget(1,seed=43)
        mt.reset([0],torch.tensor([[0.,0.,1.5]]),torch.empty(1,0,2),torch.empty(1,0,2),
                 torch.full((1,2),-20.),torch.full((1,2),20.),.15)
        mt.speed[:]=1.5
        mt._load_route(0,[[0.,0.],[8.,0.],[8.,8.],[0.,8.]])
        self.assertEqual(mt.cfg.tracking_margin_m,.75)
        prev=mt.v.clone(); min_entry=10.; max_straight=0.; turns=0; transitions=0
        for i in range(650):
            before=mt.routes.clone()
            p,v=mt.step(.1)
            self.assertLessEqual(float((v-prev).norm(dim=-1).max())/.1,1.001)
            if float(prev[:,:2].norm())>1e-5:
                cross=prev[:,0]*v[:,1]-prev[:,1]*v[:,0]
                angle=torch.atan2(cross,(prev[:,:2]*v[:,:2]).sum(-1)).abs()
                self.assertLessEqual(float(angle)*180/math.pi/.1,45.01)
                turns+=int(float(angle)>.005)
            if 5.<float(p[0,0])<7.3 and i<150:
                min_entry=min(min_entry,float(v.norm()))
            if 2.<float(p[0,0])<4. and i<100:
                max_straight=max(max_straight,float(v.norm()))
            if i>30: self.assertGreater(float(v.norm()),.05)
            transitions+=int((mt.routes>before).sum())
            prev=v.clone()
        self.assertGreater(max_straight,1.3)
        self.assertLess(min_entry,1.0)  # slows BEFORE the 90deg turn
        self.assertGreater(turns,30); self.assertGreater(transitions,3)


class RewardAlignment(unittest.TestCase):
    def test_blind_bonus_cannot_cancel_penalty_and_legacy_is_replayable(self):
        from motar_vnext import outcome_reward as O
        def step(rw,angle):
            z=torch.zeros(1); yes=torch.ones(1,dtype=torch.bool); no=~yes
            return rw.step(outcome=torch.full((1,),O.NONE,dtype=torch.long),mass_ruled_out=z,confirmed_track=yes,
                track_gt_err_m=z,observe_mode=no,detected=yes,target_dist=z+3,final_mode=no,target_dist_prev=z+3,
                obstacle_clear_m=z+1,speed_xy=z+1,move_angle_from_cam_rad=z+angle,unknown_frac=z,
                u_policy=torch.zeros(1,4),u_filtered=torch.zeros(1,4),du=torch.zeros(1,4))
        blind=O.RewardComputer(1); r,t=step(blind,math.pi/2)
        self.assertLess(float(r),0); self.assertEqual(float(t['first_detect']),0)
        # Turning the camera earns the still-unpaid single bonus; no farming.
        self.assertEqual(float(step(blind,0)[1]['first_detect']),2)
        self.assertEqual(float(step(blind,0)[1]['first_detect']),0)
        aligned=O.RewardComputer(1)
        self.assertGreater(float(step(aligned,0)[0]),float(r))
        legacy=O.RewardComputer(1,O.RewardConfig(first_detect_aligned=False))
        self.assertGreater(float(step(legacy,math.pi/2)[0]),0)


class OccupancyHold(unittest.TestCase):
    def test_track_proximity_never_releases_static_hold(self):
        cfg=PL.PipelineConfig(map_cfg=LM.MapConfig(dims=(12,12,12)),filter_cfg=F.FilterConfig(level='R6'))
        pipe=PL.VNextPipeline(1,cfg)
        p=torch.tensor([[0.,0.,.5]])
        pipe.lmap.reset(torch.tensor([0]),p)
        pipe.track.active[:]=True; pipe.track.t_last[:]=0; pipe.track.x[:,:3]=p
        cls=torch.full_like(pipe.lmap.n_obs,LM.FREE)
        pipe.lmap.n_obs[:]=10; pipe.lmap.log_odds[:]=-2
        pipe.lmap.last_obs_t[:]=1; pipe.occ_last_t[:]=0
        got=pipe.filter_classes(1,cls)  # stale track is NOT enough to erase a bar
        self.assertTrue(bool((got==LM.OCCUPIED).all()))
        pipe.track.t_last[:]=1
        got=pipe.filter_classes(1,cls)
        self.assertTrue(bool((got==LM.OCCUPIED).all()))  # track proximity never erases static protection


class RandomizationValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sp=importlib.util.spec_from_file_location('_vnext_settings_repairs',ROOT/'aerial_gym/task/navrl_task/navrl_vnext.py')
        cls.v=importlib.util.module_from_spec(sp); sp.loader.exec_module(cls.v)

    def test_valid_priors_and_missing_disabled_typo_rejected(self):
        env={'NAVRL_VEH_RAND':'1','NAVRL_VEH_RAND_SEED':'2','NAVRL_VEH_RAND_TW_NOMINAL':'3.5',
            'NAVRL_VEH_RAND_TW_SCALE':'.2','NAVRL_VEH_RAND_MOTOR_IMBAL':'.05',
            'NAVRL_VEH_RAND_TAU_MIN':'.02','NAVRL_VEH_RAND_TAU_MAX':'.06','NAVRL_VEH_RAND_LIMIT_MODE':'raise',
            'NAVRL_GAIN_RAND':'1','NAVRL_GAIN_RAND_SCALE':'.2','NAVRL_GAIN_RAND_SEED':'3'}
        out=self.v.randomization_settings(env)
        self.assertEqual(out['vehicle']['NAVRL_VEH_RAND_TW_NOMINAL'],3.5)
        self.assertEqual(out['gain']['scale'],.2)
        self.assertEqual(self.v.randomization_settings({}),{'vehicle':None,'gain':None})
        for key,val in [('NAVRL_VEH_RAND','0'),('NAVRL_GAIN_RAND_SCALE','nan'),('NAVRL_VEH_RAND_TYPO','1')]:
            with self.assertRaises((ValueError,KeyError)):
                self.v.randomization_settings(dict(env,**{key:val}))
        del env['NAVRL_VEH_RAND_SEED']
        with self.assertRaises(ValueError): self.v.randomization_settings(env)

    def test_legacy_scene_switches_are_recorded(self):
        old=self.v.settings_from_env({'VNEXT_TEST':'1','VNEXT_TEST_STATIC_TARGET':'1'})
        self.assertFalse(old['VNEXT_TARGET_QUAD']); self.assertEqual(old['VNEXT_SKY_FALSE_P'],0)
        new=self.v.settings_from_env({})
        self.assertTrue(new['VNEXT_TARGET_QUAD']); self.assertEqual(new['VNEXT_TARGET_WOBBLE_DEG'],5)


if __name__=='__main__': unittest.main()
