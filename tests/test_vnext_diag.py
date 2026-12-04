"""Opt-in diagnostic sink (motar_vnext/diag.py, DEV 2026-12-04): default OFF; ON changes no output and its records
reproduce the R6 rule. Every negative check has a positive control (AGENTS.md "checks must be non-vacuous")."""
from __future__ import annotations

import pathlib
import sys
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS = pathlib.Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from motar_vnext import diag as DG              # noqa: E402
from motar_vnext import planner_a as PA         # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402
import test_vnext_filter_v2 as FV               # noqa: E402
import test_vnext_teacher_trailing as TT        # noqa: E402


class Sink:
    def __init__(self):
        self.records = []

    def __call__(self, name, values):
        self.records.append((name, values))


def run_filter(m, p, v, v_des, sink, **kw):
    cls = m.classes(0.0)
    fc = replace(SF.FilterConfig(level="R6", free_sphere_r_m=0.60), **{k: x for k, x in kw.items() if k in
                                                                         ("r6_target_keepout",)})
    x = SF.FilterInputs(t=0.0, p=p, v=v, yaw=torch.zeros(1), v_des=v_des, half_fov=FV.CAM.hfov_rad / 2, grid_map=m,
                        map_classes=cls)
    if "target_p" in kw:
        x.target_p, x.target_v = kw["target_p"], kw["target_v"]
        x.target_sigma = torch.zeros(1)
        x.target_active = torch.ones(1, dtype=torch.bool)
        x.final_approach = torch.tensor([kw.get("final", True)])
    DG.SINK = sink
    try:
        return SF.apply(fc, x)
    finally:
        DG.SINK = None


def same(a, b):
    if torch.is_tensor(a):
        return torch.equal(a, b)
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


class DiagTest(unittest.TestCase):
    def setUp(self):
        self.scene = FV.bars_scene([FV.BAR_DEADLOCK])
        self.m = FV.approach_map(self.scene, FV.APPROACH)
        self.p = torch.tensor([[1.56, 0.0, 1.5]])
        self.v0 = torch.zeros(1, 3)

    def test_default_off(self):
        self.assertIsNone(DG.SINK)
        DG.emit("x", a=torch.ones(1))          # no sink: nothing happens, no error

    def test_on_changes_nothing_and_reproduces_the_rule(self):
        clear_m = FV.approach_map(self.scene, (0.0, 0.3))
        cases = ((self.m, self.p, torch.tensor([[0.5, 0.0, 0.0]]), True),                # toward the bar, inside SOFT
                 (clear_m, torch.tensor([[0.3, 0.0, 1.5]]), torch.tensor([[0.5, 0.0, 0.0]]), False))  # clear (control)
        for m, p, v_des, blocked in cases:
            off = run_filter(m, p, self.v0, v_des, None)
            sink = Sink()
            on = run_filter(m, p, self.v0, v_des, sink)
            self.assertTrue(same(off[0], on[0]) and same(off[1], on[1]))
            self.assertEqual([n for n, _ in sink.records], ["r6"])
            r = sink.records[0][1]
            std_bad = r["hard"] | r["soft_occ"] | r["soft_unk"] | r["tgt"]
            self.assertFalse(r["use_hold"])
            self.assertTrue(torch.equal(r["normal_ok"], ~std_bad))       # the rule, reconstructed from components
            self.assertEqual(bool(std_bad[0, 0]), blocked)                # request toward the bar: blocked (positive)
            if blocked:
                self.assertTrue(bool(r["hard"][0, 0] | r["soft_occ"][0, 0]))
                self.assertGreater(int(r["escape_ok"][0].sum()), 0)
            else:
                self.assertTrue(bool(r["normal_ok"][0, 0]))

    def test_target_keepout_component(self):
        m = FV.approach_map(self.scene, (0.0, 0.3))
        p = torch.tensor([[0.3, 0.0, 1.5]])
        v_des = torch.tensor([[0.5, 0.0, 0.0]])
        for tx, tvx, hit in ((1.2, -1.0, True), (6.0, 0.0, False)):    # oncoming target 0.9 m ahead vs far (control)
            kw = dict(r6_target_keepout=True, target_p=torch.tensor([[tx, 0.0, 1.5]]),
                      target_v=torch.tensor([[tvx, 0.0, 0.0]]))
            off = run_filter(m, p, torch.zeros(1, 3), v_des, None, **kw)
            sink = Sink()
            on = run_filter(m, p, torch.zeros(1, 3), v_des, sink, **kw)
            self.assertTrue(same(off[0], on[0]) and same(off[1], on[1]))
            r = sink.records[0][1]
            self.assertTrue(r["use_hold"])
            std_ok = ~(r["hard"] | r["soft_occ"] | r["soft_unk"] | r["tgt"])
            hold_ok = ~(r["hold_occ"] | r["hold_unk"] | r["hold_tgt"])
            self.assertTrue(torch.equal(r["normal_ok"], std_ok | hold_ok))
            self.assertEqual(bool(r["tgt"][0, 0] & r["hold_tgt"][0, 0]), hit)
            self.assertEqual(bool(r["normal_ok"][0, 0]), not hit)

    def test_nearest_occupied_cell(self):
        # request toward the bar from inside SOFT: the nearest blocking cell is a cell of the bar (positive);
        # a clear request far from the bar finds no cell within the cap (control)
        clear_m = FV.approach_map(self.scene, (0.0, 0.3))
        bx, by, br = FV.BAR_DEADLOCK
        for m, p, blocked in ((self.m, self.p, True), (clear_m, torch.tensor([[0.3, 0.0, 1.5]]), False)):
            sink = Sink()
            run_filter(m, p, self.v0, torch.tensor([[0.5, 0.0, 0.0]]), sink)
            r = sink.records[0][1]
            self.assertIn("blk_cell_xy", r)
            d, c = float(r["blk_dist"][0]), r["blk_cell_xy"][0]
            # equals the rule's own minimum occupied distance of candidate 0 (same arithmetic, capped at soft_r_m)
            self.assertAlmostEqual(d, float(r["min_occ_n"][0, 0]), places=5)
            if blocked:
                self.assertLess(d, 0.30)
                gap = float(torch.sqrt((c[0] - bx) ** 2 + (c[1] - by) ** 2)) - br
                self.assertLessEqual(gap, 0.0708)                   # cell centre within half a voxel diagonal of the bar
            else:
                self.assertTrue(bool(torch.isnan(c).all()))

    def test_nearest_unknown_cell(self):
        # one frame facing +x, lateral request at 1 m/s into never-seen space (filter_v2 fixture): an unknown cell of
        # kind 'never' is found; control: after a 360 deg scan of an empty scene no unknown cell is found
        from motar_vnext import local_map as LM
        import math
        p = torch.tensor([[0.0, 0.0, 1.5]])
        v = torch.tensor([[0.0, 1.0, 0.0]])
        for scan, found in ((False, True), (True, False)):
            m = LM.LocalMap(1, LM.MapConfig())
            m.reset(torch.tensor([0]), p)
            scene = FV.bars_scene([(30.0, 30.0, 0.15)])
            for k in range(12 if scan else 1):
                FV.integrate(m, scene, p, k * math.pi / 6)
            sink = Sink()
            DG.SINK = sink
            try:
                FV.filt("R6", m, p, v, v.clone(), fs=0.20)
            finally:
                DG.SINK = None
            r = sink.records[0][1]
            du = float(r["ublk_dist"][0])
            self.assertEqual(du < 0.30, found)
            self.assertEqual(bool(torch.isnan(r["ublk_cell_xy"][0]).any()), not found)
            if found:
                self.assertAlmostEqual(float(r["ublk_never_dist"][0]), du, places=5)

    def test_teacher_trailing_emit(self):
        for kw, arrange in ((TT.request(PA.FINAL), True), (TT.request(PA.FINAL, rear=True), False)):
            off = PA.PrivilegedTeacherA(1, trailing_approach=True).act(**kw)
            sink = Sink()
            DG.SINK = sink
            try:
                on = PA.PrivilegedTeacherA(1, trailing_approach=True).act(**kw)
            finally:
                DG.SINK = None
            for a, b in zip(off, on):
                self.assertTrue(torch.equal(a, b))
            self.assertEqual([n for n, _ in sink.records], ["teacher_trailing"])
            self.assertEqual(bool(sink.records[0][1]["arrange"][0]), arrange)
            self.assertTrue(bool(sink.records[0][1]["use"][0]))


if __name__ == "__main__":
    unittest.main()
