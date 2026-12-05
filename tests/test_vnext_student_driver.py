"""Pure helpers of tools/vnext_student_imitation.py (student run plan 2026-12-05). CPU only, no simulation.

- exact McNemar (two-sided) against hand values; Wilson interval brackets the rate;
- curriculum parsing gives the plan's 8 iterations;
- pairing refuses different ROUTE_FAIL gid sets and counts discordant pairs;
- the G-BC gate passes a good fit and fails each criterion on a matching bad input (non-vacuous);
- the teacher identity changes with gt_target_modes and the teacher binding check accepts the current defaults;
- the D2 rule chooses T0 only within 5 pp and McNemar p >= 0.05 at both densities.
"""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("_vnext_student_driver", ROOT / "tools" / "vnext_student_imitation.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)


def env(outcomes):
    return {"gid": list(range(len(outcomes))), "outcome": outcomes, "scene_digest": None}


class HelpersTest(unittest.TestCase):
    def test_per_env_preserves_executed_latch_counts_and_gid_order(self):
        import torch
        res = {"outcome": torch.tensor([1, 0]), "latched_steps": torch.tensor([10, 0]),
               "scene_digest": "paired-scene"}
        record = D.per_env(res, [7, 3])
        self.assertEqual(record["latched_steps"], [10, 0])
        self.assertEqual(record["gid"], [7, 3])
        self.assertEqual(record["scene_digest"], "paired-scene")
        self.assertNotIn("latched_steps", D.per_env({"outcome": res["outcome"]}, [7, 3]))

    def test_mcnemar_wilson(self):
        self.assertAlmostEqual(D.mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(D.mcnemar_exact(0, 6), 2 / 64)
        self.assertAlmostEqual(D.mcnemar_exact(5, 5), 1.0)
        lo, hi = D.wilson(30, 100)
        self.assertTrue(lo < 0.3 < hi)
        self.assertEqual(D.wilson(0, 0), [None, None])
        self.assertLess(D.wilson(0, 512)[1], 0.0075)

    def test_curriculum(self):
        c = D.parse_curriculum("1:20,20;2:20,205;3:20,205;4:205,205;5-8:20,205")
        self.assertEqual(sorted(c), list(range(1, 9)))
        self.assertEqual(c[1], [20, 20])
        self.assertEqual(c[4], [205, 205])
        self.assertEqual(c[8], [20, 205])
        self.assertEqual(D.parse_seeds("7001:20,7002:205"), [(7001, 20), (7002, 205)])

    def test_pair(self):
        S, C, RF = D.OUTCOMES.index("success"), D.OUTCOMES.index("crash"), D.BBB.ROUTE_FAIL
        a = env([S, S, C, RF, S])
        b = env([S, C, S, RF, C])
        p = D.pair(a, b)
        self.assertEqual((p["n"], p["only_a"], p["only_b"]), (4, 2, 1))
        with self.assertRaises(RuntimeError):
            D.pair(a, env([S, C, S, S, C]))
        r = D.retention(p, reps=200)
        self.assertAlmostEqual(r["ratio"], 2 / 3)

    def test_gbc_gate(self):
        good = {"mse": 0.02, "const_mse": 0.1,
                "per_density": {"20": {"mse": 0.02, "const_mse": 0.1}, "205": {"mse": 0.03, "const_mse": 0.1}},
                "per_mode": {m: {"mse": 0.02, "const_mse": 0.08} for m in D.GATED_MODES}}
        self.assertTrue(D.gbc_gate(good, {"mse": 0.095}, {"mse": 0.3})["pass"])
        bad_d = json.loads(json.dumps(good)); bad_d["per_density"]["205"]["mse"] = 0.06
        self.assertFalse(D.gbc_gate(bad_d, {"mse": 0.095}, {"mse": 0.3})["pass"])
        bad_m = json.loads(json.dumps(good)); bad_m["per_mode"]["FINAL"]["mse"] = 0.09
        self.assertFalse(D.gbc_gate(bad_m, {"mse": 0.095}, {"mse": 0.3})["pass"])
        bad_m2 = json.loads(json.dumps(good)); del bad_m2["per_mode"]["OBSERVE"]
        self.assertFalse(D.gbc_gate(bad_m2, {"mse": 0.095}, {"mse": 0.3})["pass"])
        self.assertFalse(D.gbc_gate(good, {"mse": 0.05}, {"mse": 0.3})["pass"])      # shuffled control too good
        self.assertFalse(D.gbc_gate(good, None, {"mse": 0.3})["pass"])
        self.assertFalse(D.gbc_gate(good, {"mse": 0.095}, {"mse": 0.01})["pass"])

    def test_teacher_identity(self):
        t = D.teacher_identity("abc", D.teacher_cfg("T"))
        t0 = D.teacher_identity("abc", D.teacher_cfg("T0"))
        self.assertNotEqual(t["teacher_id"], t0["teacher_id"])
        self.assertEqual(t["label"], "teacher F fixes ON")
        self.assertEqual(t["teacher_id"], D.teacher_identity("abc", D.teacher_cfg("T"))["teacher_id"])
        self.assertNotEqual(t["teacher_id"], D.teacher_identity("abd", D.teacher_cfg("T"))["teacher_id"])
        self.assertTrue(all(D.check_teacher_binding(D.teacher_cfg("T")).values()))
        from dataclasses import replace
        with self.assertRaises(RuntimeError):
            D.check_teacher_binding(replace(D.teacher_cfg("T"), trail_follow=True))

    def test_decide_teacher_rule(self):
        S, C = D.OUTCOMES.index("success"), D.OUTCOMES.index("crash")

        def arm(rates):
            return {"eval": {"per_env": {b: env([S] * k + [C] * (100 - k)) for b, k in rates.items()}}}
        for t0, want in (({"20": 78, "205": 60}, "T0"), ({"20": 70, "205": 60}, "T"), ({"20": 80, "205": 50}, "T")):
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                for tag, r in (("eval_T", {"20": 80, "205": 60}), ("eval_T0", t0)):
                    (d / tag).mkdir()
                    (d / tag / "eval.json").write_text(json.dumps(arm(r)))
                import contextlib, io
                with contextlib.redirect_stdout(io.StringIO()):
                    D.cmd_decide_teacher(type("A", (), {"run": str(d)})())
                self.assertEqual(json.loads((d / "D2.json").read_text())["chosen"], want, t0)


if __name__ == "__main__":
    unittest.main()
