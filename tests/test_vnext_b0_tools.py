"""CPU tests of the B0 tools (docs/plans/prereg_vnext_b0_v1_2026-12-01.md): tools/vnext_tgt3_compare.py (T-GT3 verdicts
with coverage floors), tools/vnext_b0_run.py (pin table, [vnext] line and step-time parsing, VRAM window, constant-field
rule, path choice, labels on synthetic B0 folders, B0-M pooling rule). No GPU, no Isaac Gym, no aerial_gym import, no
environment variable changes. Every negative check has a positive control (AGENTS.md "Checks must be non-vacuous").
"""
import hashlib
import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("test_b0_compare_mod", "tools/vnext_tgt3_compare.py")
D = _load("test_b0_driver_mod", "tools/vnext_b0_run.py")


def digest(n=128, k_max=33, seed=1, flip=None, sensed_from=None, farbar_from=None):
    out = {}
    for k in range(1, k_max + 1):
        env = [hashlib.sha256(("%d/%d/%d" % (seed, e, k)).encode()).hexdigest()[:16] for e in range(n)]
        if flip is not None:
            for e in flip[0]:
                if k >= flip[1]:
                    env[e] = "f" * 16
        out[k] = {"k": k, "env": env,
                  "sensed": [int(sensed_from is not None and e < n // 2 and k >= sensed_from) for e in range(n)],
                  "farbar": [int(farbar_from is not None and e % 4 == 0 and k >= farbar_from) for e in range(n)]}
    return out


class CompareTest(unittest.TestCase):
    def test_twin_and_gt_pass_on_identical_and_fail_on_one_env(self):
        a = digest()
        for mode in ("twin", "gt"):
            self.assertEqual(C.compare(a, digest(), mode)["verdict"], "PASS")
            r = C.compare(a, digest(flip=([5], 33)), mode)
            self.assertEqual((r["verdict"], r["envs_differing"], r["first_differences"]), ("FAIL", 1, [[5, 33]]))

    def test_missing_observation_is_not_testable(self):
        b = digest()
        del b[17]
        self.assertEqual(C.compare(digest(), b, "twin")["verdict"], "NOT_TESTABLE")

    def test_move_stops_at_sensed_and_needs_coverage(self):
        a = digest(sensed_from=20)
        self.assertEqual(C.compare(a, digest(sensed_from=20), "move")["verdict"], "PASS")
        # a difference after the stop is not read; one before it is a FAIL
        self.assertEqual(C.compare(a, digest(flip=([0], 25), sensed_from=20), "move")["verdict"], "PASS")
        self.assertEqual(C.compare(a, digest(flip=([0], 10), sensed_from=20), "move")["verdict"], "FAIL")
        # everything sensed from k = 2: almost nothing compared -> LOW_COVERAGE (not a pass)
        early = digest(sensed_from=2)
        early = {k: dict(v, sensed=[1] * 128) for k, v in early.items()}
        self.assertEqual(C.compare(early, early, "move")["verdict"], "LOW_COVERAGE")

    def test_det_and_differ_controls(self):
        a = digest(sensed_from=2)
        self.assertEqual(C.compare(a, digest(sensed_from=2, flip=(range(40), 3)), "det")["verdict"], "PASS")
        self.assertEqual(C.compare(a, digest(sensed_from=2, flip=(range(10), 3)), "det")["verdict"], "FAIL")
        self.assertEqual(C.compare(digest(), digest(flip=(range(40), 3)), "det")["verdict"], "NOT_TESTABLE")
        self.assertEqual(C.compare(digest(), digest(flip=(range(40), 2)), "differ")["verdict"], "PASS")
        self.assertEqual(C.compare(digest(), digest(), "differ")["verdict"], "FAIL")


class DriverParsingTest(unittest.TestCase):
    def test_pin_table_parse_and_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            f = td / "a.txt"
            f.write_text("x")
            good = hashlib.sha256(b"x").hexdigest()
            text = "## 12. Pinned SHA-256 (x)\n\n| File | SHA |\n| --- | --- |\n| `a.txt` | `%s` |\n\n## 13. next\n" \
                   "| `b.txt` | `%s` |\n" % (good, "0" * 64)
            (td / "p.md").write_text(text)
            self.assertEqual(D.parse_pin_table(text), [("a.txt", good)])         # the row after the next heading is out
            self.assertEqual(D.pin_problems(td / "p.md", root=td, min_pins=1), [])
            f.write_text("y")
            self.assertEqual(len(D.pin_problems(td / "p.md", root=td, min_pins=1)), 1)
            self.assertEqual(len(D.pin_problems(td / "p.md", root=td, min_pins=2)), 1)      # too few rows

    def test_vnext_line_and_step_projection(self):
        line = ("[vnext] steps=640 t=64.0 outcomes crash=3(0.300) contact=0(0.000) | per-env-step interv=0.0100 "
                "scan=0.0600 latched=0.0000 | placement occluded=90 outfov=2 other=1 observe_band=0 test_final=0 "
                "fallback=0 | terms/env-step clear=-0.0010 | vram_max_alloc_mb=900 vram_max_reserved_mb=1000 | ms/obs "
                "critic=1.00 pipeline=20.50 render=10.00")
        r = D.parse_vnext_line(line)
        self.assertEqual((r["steps"], r["outcomes"]["crash"], r["placement"]["occluded"], r["vram_max_reserved_mb"]),
                         (640, 3, 90, 1000.0))
        self.assertEqual(r["ms_per_obs"]["pipeline"], 20.5)
        self.assertIsNone(D.step_projection([4.0] * 12))                   # 7 usable epochs < 10
        p = D.step_projection([9.0] * 5 + [4.0] * 15)
        self.assertAlmostEqual(p["median_step_s"], 4.0)
        self.assertAlmostEqual(p["c1_projected_h"], 4.0 * 3000 * 1.108 / 3600, places=3)
        self.assertFalse(D.step_projection([9.0] * 5 + [5.0] * 15)["c1_within_launch_rule"])

    def test_window_peak(self):
        s = [(1.0, 100), (2.0, 7000), (3.0, 7600), (4.0, 50)]
        self.assertEqual(D.window_peak(s, 1.5, 3.5), (7600, 2))
        self.assertEqual(D.window_peak(s, 10, 20), (None, 0))

    def test_constant_field_rule(self):
        base = ["mode_onehot[5]", "mode_onehot[6]", "box_clipped"]
        st = {"actor": {"constant_vector_fields": base + ["track_active", "gravity_B[2]"]}}
        un, _ = D.constant_field_findings(st, modes_seen=[0, 7])
        self.assertEqual(un, ["gravity_B[2]"])                              # track fields allowed without CONFIRM
        un, _ = D.constant_field_findings(st, modes_seen=[0, 1, 2, 7])
        self.assertEqual(un, ["track_active", "gravity_B[2]"])              # not allowed once a track was confirmed
        un, _ = D.constant_field_findings({"actor": {"constant_vector_fields": base}}, modes_seen=list(range(8)))
        self.assertEqual(un, [])

    def test_path_choice(self):
        P = lambda e, s: {"eligible": e, "projection": {"median_step_s": s}}     # noqa: E731
        self.assertEqual(D.choose_path({"torch": P(True, 4.0), "warp": P(True, 4.1)}), "warp")     # within 5 %
        self.assertEqual(D.choose_path({"torch": P(True, 3.0), "warp": P(True, 4.0)}), "torch")
        self.assertEqual(D.choose_path({"torch": P(True, 3.0), "warp": P(False, 1.0)}), "torch")
        self.assertIsNone(D.choose_path({"torch": P(False, 3.0), "warp": P(False, 1.0)}))


class SyntheticLabelTest(unittest.TestCase):
    def test_each_variant_gives_its_label(self):
        expect = {"pass": "B0_PASS", "gt_leak": "B0_FAIL_GT", "twin_fail": "B0_LIMITED_NONDETERMINISTIC",
                  "vram_over": "B0_FAIL_VRAM", "host_fault": "VOID_HOST_FAULT", "det_silent": "B0_LIMITED_GT_CONTROL"}
        with tempfile.TemporaryDirectory() as td:
            for variant, label in expect.items():
                s = D.synthetic_b0(pathlib.Path(td) / variant, D.SEEDS, variant)
                self.assertEqual(s["label"], label, (variant, s["reasons"]))
                if variant == "pass":
                    self.assertEqual(s["chosen_path"], "warp")
                    self.assertTrue(all(v["verdict"] == "PASS" for v in s["tgt3"].values()), s["tgt3"])
                    self.assertEqual(len(s["tgt3"]), 10)


class MaskPoolingRuleTest(unittest.TestCase):
    def test_b0m_selects_centre(self):
        if not D.MASK_LIB.is_file():
            self.skipTest("mask library not on this host: %s" % D.MASK_LIB)
        r = D.b0m()
        self.assertEqual((r["verdict"], r["chosen"]), ("PASS", "centre"), r)
        self.assertLess(abs(r["shares_78x58"]["centre"] - r["native_share"]), 0.001)
        self.assertGreater(abs(r["shares_78x58"]["all"] - r["native_share"]), 0.05)     # the rule discriminates


if __name__ == "__main__":
    unittest.main()
