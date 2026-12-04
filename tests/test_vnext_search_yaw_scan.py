"""Opt-in teacher yaw scan while translating in SEARCH / RE_SEARCH (TeacherConfig.search_yaw_scan, DEV 2026-12-04).

CPU only. Every negative check has a positive control with a non-zero count: the scan heading follows belief mass,
respects the travel-offset limit and the measured-occluder line of sight; a started move continues while the camera looks
away (OFF stops), but never through an unreachable corridor; OFF is the unchanged teacher; ON changes the labels; the
teacher with the scan ON ignores a GT target perturbation until it legitimately uses GT; the scan code reads no GT.
"""
import ast
import inspect
import math
import unittest
from dataclasses import replace

import torch

from motar_vnext import bench as BB, planner_a as PA, safety_filter as SF, belief as B
from motar_vnext.imitation import privilege as PV, teacher as TE


def motion(N=1, scan=True, max_off_deg=90.0):
    m = PA.LocalMotionA(N, PA.PlannerConfig())
    m.yaw_scan = scan
    m.yaw_scan_max_off = math.radians(max_off_deg)
    return m


def grid(n=20, half=10.0):
    c = (torch.arange(n).float() + 0.5) * (2 * half / n) - half
    gx, gy = torch.meshgrid(c, c, indexing="ij")
    return torch.stack([gx, gy], -1).reshape(-1, 2)


class TestScanHeading(unittest.TestCase):
    def setUp(self):
        self.cxy = grid()
        self.p = torch.zeros(1, 3)
        self.hfov = math.radians(64.0)

    def mass_at(self, x, y):
        prob = torch.full((1, self.cxy.shape[0]), 1e-6)
        d = (self.cxy - torch.tensor([x, y])).norm(dim=-1)
        prob[0, d.argmin()] = 1.0
        return prob / prob.sum()

    def test_points_at_the_belief_mass(self):
        m = motion()
        heads = m.heads
        hits = 0
        for k in (0, 2, 3, 9):                                    # mass along heading k, 5 m away; travel along k
            ang = float(heads[k])
            prob = self.mass_at(5 * math.cos(ang), 5 * math.sin(ang))
            ang = math.atan2(*(self.cxy[prob.argmax()].flip(0).tolist()))
            k = int(torch.atan2(torch.sin(heads - ang), torch.cos(heads - ang)).abs().argmin())   # heading nearest the cell
            h = m._scan_heading(self.p, heads[k:k + 1], prob, self.cxy, self.hfov, None, heads[k:k + 1])
            hits += int(torch.isclose(h, heads[k]).item())
        self.assertEqual(hits, 4)

    def test_travel_offset_limit(self):
        m = motion(max_off_deg=60.0)
        prob = self.mass_at(-5.0, 0.0)                            # mass behind (heading pi)
        free = motion(max_off_deg=180.0)._scan_heading(self.p, torch.zeros(1), prob, self.cxy, self.hfov, None,
                                                       torch.zeros(1))
        back = abs(math.atan2(math.sin(float(free) - math.pi), math.cos(float(free) - math.pi)))
        self.assertLessEqual(back, self.hfov / 2)                  # positive control: unrestricted looks back
        lim = m._scan_heading(self.p, torch.zeros(1), prob, self.cxy, self.hfov, None, torch.zeros(1))
        off = abs(math.atan2(math.sin(float(lim)), math.cos(float(lim))))
        self.assertLessEqual(off, math.radians(60.0) + 1e-6)

    def test_occluded_mass_is_not_targeted(self):
        m = motion(max_off_deg=180.0)
        prob = self.mass_at(0.0, 5.0)                             # mass at heading +90 deg
        occl = B.OccluderMap2D(1, half_extent_m=10.0, cell_m=0.25)
        free = m._scan_heading(self.p, torch.zeros(1), prob, self.cxy, self.hfov, occl, torch.zeros(1))
        self.assertAlmostEqual(float(free), math.pi / 2, places=5)  # positive control: clear line of sight
        occl.occ.view(1, 80, 80)[0, 38:42, 48:52] = True            # wall at y ~ +2 m between the drone and the mass
        blk = m._scan_heading(self.p, torch.zeros(1), prob, self.cxy, self.hfov, occl, torch.zeros(1))
        self.assertNotAlmostEqual(float(blk), math.pi / 2, places=3)


class TestMoveDecoupling(unittest.TestCase):
    def test_started_move_continues_while_looking_away_only_when_on(self):
        on, off = motion(scan=True), motion(scan=False)
        choice = torch.tensor([1 * on.heads.shape[0] + 0])       # position 1 (move) along heading 0
        p = torch.zeros(1, 3)
        for m in (on, off):
            v, _ = m._search_command(p, torch.zeros(1), choice)    # aligned: both start
            self.assertGreater(float(v[0, :2].norm()), 0.0)
        away = torch.full((1,), math.radians(80.0))
        v_on, _ = on._search_command(p, away, choice)
        v_off, _ = off._search_command(p, away, choice)
        self.assertGreater(float(v_on[0, :2].norm()), 0.0)        # ON keeps translating along heading 0
        self.assertAlmostEqual(float(torch.atan2(v_on[0, 1], v_on[0, 0])), 0.0, places=5)
        self.assertEqual(float(v_off[0, :2].norm()), 0.0)          # OFF stops (unchanged rule)
        v_blk, _ = on._search_command(p, away, choice, reach_ok=torch.tensor([False]))
        self.assertEqual(float(v_blk[0, :2].norm()), 0.0)          # an unreachable corridor still stops it
        fresh = motion(scan=True)
        v_new, _ = fresh._search_command(p, away, choice)          # not started: must align first
        self.assertEqual(float(v_new[0, :2].norm()), 0.0)

    def test_config_validation(self):
        pipe = NS_pipe()
        with self.assertRaises(ValueError):
            TE.PrivilegedTeacher(1, pipe, TE.TeacherConfig(search_yaw_scan=True, search_yaw_scan_max_off_deg=0.0))
        t = TE.PrivilegedTeacher(1, pipe, TE.TeacherConfig(search_yaw_scan=True))
        self.assertTrue(t.motion.yaw_scan)
        self.assertFalse(pipe.motion.yaw_scan)                     # the student's own E_A instance is untouched
        self.assertFalse(TE.PrivilegedTeacher(1, pipe).motion.yaw_scan)


def NS_pipe():
    from motar_vnext import pipeline as PL
    return PL.VNextPipeline(1, PL.PipelineConfig())


def bench_cfg(**kw):
    base = dict(num_envs=2, num_bars=20, seed=106, episode_s=60.0, behaviour="teacher",
                filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True, d_min_target_m=2.0),
                planner_cfg=replace(PA.PlannerConfig(), scan_confirm_handoff=True, fallback_tiebreak=False,
                                    scan_enable=False))
    base.update(kw)
    return BB.BenchConfig(**base)


def run(steps, tcfg=None, perturb_gt=False):
    rec = {}
    orig = TE.PrivilegedTeacher.act

    def act(self, out, pipe, gt, alive=None):
        if perturb_gt:
            s = dict(gt._sim)
            s["target_p"] = s["target_p"] + torch.tensor([3.0, -2.0, 0.5])
            s["target_v"] = s["target_v"] + 1.0
            gt = PV.GTView(s, gt.N)
        rec.setdefault("ctrl", []).append(gt._sim["target_p"].clone())
        r = orig(self, out, pipe, gt, alive=alive)
        for k, v in (("v", r.v_des), ("yaw", r.yaw_rate), ("priv", r.priv), ("mode", pipe.modes.mode)):
            rec.setdefault(k, []).append(v.clone())
        return r
    TE.PrivilegedTeacher.act = act
    try:
        BB.run_batch(bench_cfg(), max_steps=steps, teacher_cfg=tcfg)
    finally:
        TE.PrivilegedTeacher.act = orig
    return rec


class TestBench(unittest.TestCase):
    def test_off_unchanged_and_on_changes_labels(self):
        off = run(50)                                               # seed 106: first difference at step 44
        off2 = run(50, TE.TeacherConfig())
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(off["v"], off2["v"])))
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(off["yaw"], off2["yaw"])))
        on = run(50, TE.TeacherConfig(search_yaw_scan=True))
        diff = sum(int(not torch.equal(a, b)) for a, b in zip(off["yaw"], on["yaw"]))
        self.assertGreater(diff, 0)

    def test_perturbed_gt_target_leaves_scan_teacher_unchanged(self):
        cfg = TE.TeacherConfig(search_yaw_scan=True)
        r0, r1 = run(30, cfg), run(30, cfg, perturb_gt=True)
        used = [bool((a & PV.PRIV_GT_TARGET).any() or (b & PV.PRIV_GT_TARGET).any())
                for a, b in zip(r0["priv"], r1["priv"])]
        last = used.index(True) if True in used else len(used)
        self.assertGreater(last, 10)
        self.assertGreater(sum(int(PA.mode_in(m, PA.SEARCHING_MODES).sum()) for m in r0["mode"][:last]), 10)
        for k in ("v", "yaw"):                                      # the GT-using step itself may differ
            self.assertTrue(all(torch.equal(a, b) for a, b in zip(r0[k][:last], r1[k][:last])), k)
        self.assertGreater(sum(int(not torch.equal(a, b)) for a, b in zip(r0["ctrl"], r1["ctrl"])), 0)

    def test_scan_code_reads_no_gt(self):
        src = inspect.getsource(PA.LocalMotionA._scan_heading)
        names = {n.id for n in ast.walk(ast.parse("if 1:\n" + src)) if isinstance(n, ast.Name)} | \
            {n.attr for n in ast.walk(ast.parse("if 1:\n" + src)) if isinstance(n, ast.Attribute)}
        for word in ("gt", "target_p", "_sim", "GTView", "scene"):
            self.assertNotIn(word, names)
        self.assertIn("los_blocked", names)                         # positive control: the scan sees code


if __name__ == "__main__":
    unittest.main()
