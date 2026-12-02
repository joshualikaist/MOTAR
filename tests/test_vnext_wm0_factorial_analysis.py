"""Prospective factorial arithmetic and inclusion controls, without simulator runs."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
                self.assertEqual(cell["effects"][name]["delta"], expected)
                self.assertEqual(cell["effects"][name]["ci95"], [expected, expected])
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

    def test_ratio_bootstrap_pairs_the_baseline_denominator_with_its_effect(self):
        v = np.array([10., 30., 60., 90.])
        matrix = v[:, None]*np.array([1., .9, .8, .7])[None, :]
        report = M.paired_effects(matrix, "ratio", 200)
        relative = report["effects"]["motion"]["relative_delta_vs_A0"]
        self.assertAlmostEqual(relative["value"], -.2)
        np.testing.assert_allclose(relative["ci95"], [-.2, -.2], atol=1e-14)
        zeros = M.paired_effects(np.zeros((4, 4)), "zeros", 200)
        self.assertIsNone(zeros["effects"]["motion"]["relative_delta_vs_A0"])

    def test_cli_binds_inputs_and_refuses_to_overwrite_a_prior_result(self):
        rows, plan = fixture(3)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw, pp, out = root/"raw.jsonl", root/"plan.json", root/"result.json"
            raw.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            pp.write_text(json.dumps(plan))
            command = [sys.executable, "-B", str(PATH), "--input", str(raw),
                       "--plan", str(pp), "--output", str(out)]
            success = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
            self.assertEqual(success.returncode, 0, success.stderr.decode())
            original = out.read_bytes()
            report = json.loads(original)
            self.assertEqual(report["status"], "COMPLETE_DESCRIPTIVE")
            self.assertEqual(report["inputs"]["raw_sha256"], M.digest(raw))
            self.assertEqual(report["inputs"]["plan_sha256"], M.digest(pp))
            self.assertEqual(report["inputs"]["analysis_sha256"], M.digest(PATH))
            refused = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn(b"FileExistsError", refused.stderr)
            self.assertEqual(out.read_bytes(), original)

    def test_cli_rejects_raw_or_plan_mutation_during_analysis(self):
        for changed in ("raw", "plan"):
            rows, plan = fixture(3)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                raw, pp, out = root/"raw.jsonl", root/"plan.json", root/"result.json"
                raw.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
                pp.write_text(json.dumps(plan))
                original_analyse = M.analyse

                def mutating_analyse(records, fixed_plan):
                    report = original_analyse(records, fixed_plan)
                    path = raw if changed == "raw" else pp
                    path.write_bytes(path.read_bytes()+b"\n")
                    return report

                command = [str(PATH), "--input", str(raw), "--plan", str(pp), "--output", str(out)]
                with mock.patch.object(sys, "argv", command), mock.patch.object(M, "analyse", mutating_analyse):
                    with self.assertRaisesRegex(ValueError, "input changed during analysis"):
                        M.main()
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
