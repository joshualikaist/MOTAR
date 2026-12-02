"""Prospective factorial arithmetic and inclusion controls, without simulator runs."""
import copy
import importlib.util
from pathlib import Path
import unittest

import numpy as np


PATH = Path(__file__).resolve().parents[1] / "tools/vnext_wm0_factorial_analyse.py"
SPEC = importlib.util.spec_from_file_location("wm0_factorial_analysis_tested", str(PATH))
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def fixture(n=5):
    plan = {"seeds": list(range(n)), "families": ["goal"], "lineage": "TM-v1",
            "bootstrap_resamples": 200}
    rows = []
    for seed in range(n):
        # Arbitrary large between-scene offset; paired effects must remain exact.
        t = 40 + 2*seed
        arms = {}
        for base in M.BASELINES:
            for a, shift in enumerate((0, -4, -8, -14)):
                arms[base+"_A"+str(a)] = {"t": t+shift, "detected": True,
                    "pre_detect_mass": .2, "pre_detect_logp": -3., "pre_detect_n": 3}
        rows.append({"seed": seed, "family": "goal", "lineage": "TM-v1",
                     "meta": {"density": .1, "kind": "clustered", "structure": "I", "corr": "C"},
                     "m1": arms})
    return rows, plan


class FactorialAnalysisTest(unittest.TestCase):
    def test_paired_effects_cancel_scene_offsets_and_recover_interaction(self):
        rows, plan = fixture()
        report = M.analyse(rows, plan)
        self.assertEqual(report["status"], "COMPLETE_DESCRIPTIVE")
        for base in M.BASELINES:
            cell = report["families"]["goal"]["strata"]["all"][base]["rmst90_s"]
            self.assertEqual(cell["n"], 5)
            for name, expected in (("start", -5.), ("motion", -9.), ("interaction", -2.)):
                self.assertEqual(cell["effects"][name], {"delta": expected, "ci95": [expected, expected]})
        self.assertEqual(report, M.analyse(list(reversed(rows)), plan))

    def test_no_effect_positive_control_and_censoring(self):
        rows, plan = fixture()
        for row in rows:
            for arm in row["m1"].values():
                arm.update(t=90., detected=False)
        table = M.analyse(rows, plan)["families"]["goal"]["strata"]["all"]["A"]
        self.assertEqual(table["rmst90_s"]["arms"]["A0"], 90.)
        self.assertEqual(table["detect90"]["arms"]["A0"], 0.)
        self.assertEqual(table["detect60"]["effects"]["motion"]["ci95"], [0., 0.])

    def test_error_and_missing_seeds_are_retained_in_incomplete_verdict(self):
        rows, plan = fixture()
        rows[1] = {"family": "goal", "seed": 1, "lineage": "TM-v1", "error": "route failure"}
        rows.pop()
        r = M.analyse(rows, plan)
        self.assertEqual(r["status"], "INCOMPLETE")
        self.assertEqual(r["expected"], 5)
        self.assertEqual(r["complete_scenes"], 3)
        self.assertEqual(r["missing"], [{"family": "goal", "seed": 4}])
        self.assertEqual(r["errors"][0]["seed"], 1)
        self.assertEqual(r["families"]["goal"]["strata"]["all"]["opt"]["rmst90_s"]["n"], 3)

    def test_zero_pre_detection_frames_are_null_and_never_zero_filled(self):
        rows, plan = fixture()
        rows[0]["m1"]["opt_A2"].update(t=0., pre_detect_mass=None, pre_detect_logp=None, pre_detect_n=0)
        r = M.analyse(rows, plan)["families"]["goal"]["strata"]["all"]
        self.assertEqual(r["opt"]["rmst90_s"]["n"], 5)
        self.assertEqual(r["opt"]["pre_detect_mass"]["n"], 4)
        self.assertEqual(r["opt"]["pre_detect_mass"]["excluded"], 1)
        self.assertEqual(r["A"]["pre_detect_mass"]["n"], 5)
        rows[0]["m1"]["opt_A2"]["pre_detect_mass"] = 0.
        with self.assertRaisesRegex(ValueError, "must be recorded as null"):
            M.analyse(rows, plan)

    def test_refuse_duplicate_unexpected_lineage_and_invalid_metrics(self):
        rows, plan = fixture()
        variants = []
        variants.append(rows+[copy.deepcopy(rows[0])])
        unexpected = copy.deepcopy(rows); unexpected[0]["seed"] = 99; variants.append(unexpected)
        mixed = copy.deepcopy(rows); mixed[0]["lineage"] = "TM-v2"; variants.append(mixed)
        uncensored = copy.deepcopy(rows); uncensored[0]["m1"]["A_A3"].update(t=89., detected=False)
        variants.append(uncensored)
        bad = copy.deepcopy(rows); bad[0]["m1"]["A_A3"]["pre_detect_mass"] = float("nan")
        variants.append(bad)
        for invalid in variants:
            with self.assertRaises(ValueError):
                M.analyse(invalid, plan)

    def test_small_sample_has_no_fabricated_ci(self):
        effect = M.paired_effects(np.array([[10, 9, 8, 7]]), "small", 200)
        self.assertEqual(effect["n"], 1)
        self.assertIsNone(effect["effects"]["start"]["ci95"])


if __name__ == "__main__":
    unittest.main()
