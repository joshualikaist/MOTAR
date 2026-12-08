"""tools/vnext_n1_analyse.py on synthetic lab records."""

import contextlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import vnext_n1_analyse as NA

S, C, T, TC, RF = NA.SUCCESS, NA.CRASH, NA.TIMEOUT, NA.TARGET_COLLISION, NA.ROUTE_FAIL
NAMES = ["pillar", "floor", "ceiling", "moving_obstacle"]


def ep(outcome, t_end, det=None, path=10.0, cc=-1, fail=None, steps=1200):
    return (outcome, t_end, det, path, cc, steps + 1 if fail is None else fail)


def write_arm(run, arm, cells, steps, other_route=()):
    """cells: {index: (seed, bars, [episode tuples])}; other_route: (index, gid) whose tape digests differ; returns
    LAB_SUMMARY cell entries."""
    entries = []
    for index, (seed, bars, rows) in cells.items():
        tag = "%s_%d" % (arm, index)
        d = run / ("cells_" + arm) / tag
        d.mkdir(parents=True)
        cell_excluded = [(r[5] if r[5] < steps else steps + 1) <= steps for r in rows]
        per = dict(gid=list(range(len(rows))), native_outcome=[r[0] for r in rows], t_end=[r[1] for r in rows],
                   t_first_det=[r[2] for r in rows], outcome=[RF if x else r[0] for r, x in zip(rows, cell_excluded)])
        prefix = ["p%d_%d%s" % (seed, g, "x" if (index, g) in other_route else "") for g in range(len(rows))]
        extra = dict(path_m=[r[3] for r in rows], crash_class=[r[4] for r in rows],
                     route_fail_step=[r[5] for r in rows], t_success=[r[1] if r[0] == S else None for r in rows],
                     tape_prefix_sha256=prefix, tape_sha256=prefix if steps == 600 else [x + "_%d" % steps
                                                                                      for x in prefix])
        (d / "RESULT.json").write_text(json.dumps(dict(seed=seed, bars=bars, steps=steps, per_env=per,
                                                       per_env_extra=extra, crash_class_names=NAMES)))
        entries.append(dict(arm=arm, tag=tag, index=index))
    return entries


def cells_of(rows_170, rows_205):
    return {0: (142001, 170, rows_170), 1: (142002, 205, rows_205)}


class StatisticsTest(unittest.TestCase):
    def test_exact_ci_and_mcnemar(self):
        lo, hi = NA.exact_ci(0, 10)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.30850, places=4)
        lo, hi = NA.exact_ci(5, 10)
        self.assertAlmostEqual(lo, 0.18709, places=4)
        self.assertAlmostEqual(hi, 0.81291, places=4)
        self.assertEqual(NA.exact_ci(0, 0), [None, None])
        self.assertAlmostEqual(NA.mcnemar_exact(0, 6), 0.03125)
        self.assertEqual(NA.mcnemar_exact(3, 3), 1.0)
        self.assertEqual(NA.mcnemar_exact(0, 0), 1.0)
        from tools import vnext_student_imitation as SI
        for b, c in ((1, 9), (4, 11), (20, 7)):
            self.assertEqual(NA.mcnemar_exact(b, c), SI.mcnemar_exact(b, c))

    def test_one_sided_mcnemar(self):
        self.assertAlmostEqual(NA.mcnemar_one_sided(6, 6), 1 / 64)
        self.assertAlmostEqual(NA.mcnemar_one_sided(0, 6), 1.0)
        self.assertEqual(NA.mcnemar_one_sided(0, 0), 1.0)
        self.assertAlmostEqual(NA.mcnemar_one_sided(5, 6), 7 / 64)
        self.assertAlmostEqual(2 * NA.mcnemar_one_sided(7, 9), NA.mcnemar_exact(7, 2))

    def test_newcombe_properties(self):
        self.assertEqual(NA.newcombe_paired_ci(0, 0, 0, 0), [None, None])
        tables = [(36, 12, 2, 0), (5, 5, 0, 0), (1, 0, 0, 49), (0, 6, 0, 250), (90, 20, 20, 126), (0, 0, 0, 10),
                  (0, 30, 0, 0)]
        for t in tables:
            lo, hi = NA.newcombe_paired_ci(*t)
            theta = (t[1] - t[2]) / sum(t)
            self.assertTrue(-1.0 <= lo <= theta <= hi <= 1.0, (t, lo, hi))
            mlo, mhi = NA.newcombe_paired_ci(t[0], t[2], t[1], t[3])
            self.assertAlmostEqual(mlo, -hi, places=12)
            self.assertAlmostEqual(mhi, -lo, places=12)
            big = NA.newcombe_paired_ci(*(4 * x for x in t))
            self.assertLess(big[1] - big[0], hi - lo, t)
        lo, hi = NA.newcombe_paired_ci(5, 0, 0, 5)
        self.assertLess(hi - lo, 0.2)
        lo, hi = NA.newcombe_paired_ci(0, 0, 0, 10)
        self.assertAlmostEqual(hi, NA.wilson(0, 10)[1])

    def test_newcombe_coverage(self):
        rng = np.random.default_rng(1)
        for probs in ((0.5, 0.1, 0.1, 0.3), (0.0, 0.05, 0.0, 0.95), (0.4, 0.12, 0.06, 0.42)):
            truth, hits = probs[1] - probs[2], 0
            for _ in range(600):
                lo, hi = NA.newcombe_paired_ci(*(int(x) for x in rng.multinomial(256, probs)))
                hits += lo <= truth <= hi
            self.assertGreater(hits / 600, 0.92, probs)

    def test_kaplan_meier(self):
        km = NA.kaplan_meier([10, 20, 30, 40], [True, True, False, True])
        self.assertAlmostEqual(km["sighted_by"]["10"], 0.25)
        self.assertAlmostEqual(km["sighted_by"]["20"], 0.5)
        self.assertAlmostEqual(km["sighted_by"]["30"], 0.5)
        self.assertAlmostEqual(km["sighted_by"]["45"], 1.0)
        self.assertEqual(km["median_s"], 20.0)
        self.assertEqual(km["events"], 3)
        none = NA.kaplan_meier([60.0, 60.0], [False, False])
        self.assertEqual((none["median_s"], none["sighted_by"]["120"]), (None, 0.0))
        short = NA.kaplan_meier([10, 20, 30, 40], [True, True, False, True], horizon_s=60.0)
        self.assertEqual((short["sighted_by"]["60"], short["sighted_by"]["75"], short["sighted_by"]["120"]),
                         (1.0, None, None))


class EpisodeRulesTest(unittest.TestCase):
    def test_success_by_T_and_route_exclusion(self):
        rows = [ep(S, 50.0, 20.0), ep(S, 70.0, 30.0), ep(S, 85.0, 40.0), ep(S, 110.0, 50.0), ep(T, 120.0),
                ep(RF, 80.0, fail=800), ep(C, 65.0, cc=0)]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            cells = write_arm(run, "CTRL_120", {0: (142001, 170, rows)}, 1200)
            (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=cells)))
            eps = NA.load_run(run)["CTRL_120"]
        curve = NA.success_curve(eps)
        got = {T: (v["pooled"]["k"], v["pooled"]["n"]) for T, v in curve.items()}
        self.assertEqual(got, {"60": (1, 7), "75": (2, 7), "90": (3, 6), "120": (4, 6)})
        self.assertEqual(NA.outcome_by(eps[5], 75), "running")
        self.assertIsNone(NA.outcome_by(eps[5], 90))
        self.assertEqual(NA.outcome_by(eps[6], 60), "running")
        self.assertEqual(NA.outcome_by(eps[6], 75), C)
        self.assertEqual(NA.outcome_by(eps[4], 120), T)
        with self.assertRaises(ValueError):
            short = dict(eps[0], horizon_s=60.0)
            NA.outcome_by(short, 75)

    def test_route_exclusion_boundary(self):
        """The cell excludes fail step <= steps; a 600-step tape never records a fail step of 600, so a 120 s
        episode failing at step 600 counts at T = 60 (as its 60 s cell would) and is excluded from T = 75."""
        rows = [ep(S, 50.0, 20.0, fail=599), ep(S, 50.0, 20.0, fail=600), ep(S, 50.0, 20.0, fail=601),
                ep(S, 50.0, 20.0, fail=0)]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            cells = write_arm(run, "CTRL_120", {0: (142001, 170, rows)}, 1200)
            (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=cells)))
            eps = NA.load_run(run)["CTRL_120"]
            self.assertEqual([NA.outcome_by(e, 60) for e in eps], [None, S, S, None])
            self.assertEqual([NA.outcome_by(e, 75) for e in eps], [None, None, None, None])
            self.assertEqual([NA.route_excluded(e, 1200) for e in eps], [True, True, True, True])
            short = [ep(S, 50.0, 20.0, fail=599, steps=600), ep(S, 50.0, 20.0, steps=600)]
            cells = write_arm(run, "CTRL_60", {0: (142001, 170, short)}, 600)
            (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=cells)))
            self.assertEqual([NA.outcome_by(e, 60) for e in NA.load_run(run)["CTRL_60"]], [None, S])
            record = json.loads((run / "cells_CTRL_60" / "CTRL_60_0" / "RESULT.json").read_text())
            record["per_env"]["outcome"][0] = S
            (run / "cells_CTRL_60" / "CTRL_60_0" / "RESULT.json").write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "route exclusion"):
                NA.load_run(run)

    def test_collisions_per_density(self):
        rows_170 = [ep(C, 30.0, cc=0), ep(C, 40.0, cc=3), ep(TC, 50.0)] + [ep(S, 40.0, 10.0)] * 7
        rows_205 = [ep(C, 30.0, cc=1)] + [ep(T, 120.0)] * 19
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            cells = write_arm(run, "CTRL_120", cells_of(rows_170, rows_205), 1200)
            (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=cells)))
            eps = NA.load_run(run)["CTRL_120"]
        col = NA.collisions(eps, 120)
        self.assertEqual(col["170"]["combined"]["k"], 3)
        self.assertTrue(col["170"]["above_bar"])
        self.assertEqual(col["170"]["crash_classes"], {"moving_obstacle": 1, "pillar": 1})
        self.assertEqual(col["205"]["combined"]["k"], 1)
        self.assertFalse(col["205"]["above_bar"])
        self.assertEqual(col["205"]["crash_classes"], {"floor": 1})
        self.assertEqual(col["pooled"]["combined"]["n"], 30)
        self.assertEqual(NA.collisions(eps, 35)["170"]["combined"]["k"], 1)
        km = NA.first_sighting(eps)
        self.assertEqual(km["170"]["events"], 7)
        path = NA.path_lengths(eps)
        self.assertEqual(path["pooled"]["n"], 30)


class RunAnalysisTest(unittest.TestCase):
    def build(self, run, perturb=False, moving_crashes=2):
        n = 20
        base = [ep(S, 50.0, 10.0) if i < 8 else ep(T, 60.0, steps=600) for i in range(n)]
        long_rows = [ep(S, 50.0, 10.0) if i < 8 else ep(S, 80.0, 30.0) if i < 12 else ep(T, 120.0)
                     for i in range(n)]
        floor_rows = [ep(S, 50.0, 10.0, path=30.0) if i < 8 else ep(S, 70.0, 20.0, path=40.0) if i < 17
                      else ep(C, 70.0, cc=0) for i in range(n)]
        search_rows = [ep(S, 45.0, 8.0) if i < 10 else ep(T, 120.0) for i in range(n)]
        moving_rows = [ep(C, 20.0, cc=3, steps=600) if i < moving_crashes else row for i, row in enumerate(base)]
        entries = []
        entries += write_arm(run, "CTRL_60", cells_of(base, base), 600)
        entries += write_arm(run, "CTRL_60_M2", cells_of(moving_rows, moving_rows), 600)
        entries += write_arm(run, "CTRL_120", cells_of(long_rows, long_rows), 1200)
        entries += write_arm(run, "CTRL_120_F12", cells_of(floor_rows, floor_rows), 1200)
        entries += write_arm(run, "SEARCH_120", cells_of(search_rows, search_rows), 1200)
        (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=entries)))
        rng = np.random.default_rng(0)
        for arm, steps in (("CTRL_60", 600), ("CTRL_120", 1200)):
            for index in (0, 1):
                tel = dict(alive=np.ones((steps, n), bool), mode=np.zeros((steps, n), np.int64),
                           obs_sha256=rng.integers(0, 255, (steps, n, 32), dtype=np.uint8) * 0,
                           command_requested=np.full((steps, n, 4), 0.6, np.float32),
                           command_applied=np.full((steps, n, 4), 0.5, np.float32),
                           outcome=np.full((steps, n), -1, np.int64))
                if arm == "CTRL_60":
                    tel["outcome"][599] = T
                if perturb and arm == "CTRL_120" and index == 1:
                    tel["command_applied"][300, 0, 0] += 1e-3
                np.savez(run / ("cells_" + arm) / ("%s_%d" % (arm, index)) / "telemetry.npz", **tel)

    def test_full_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            run.mkdir()
            self.build(run)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(NA.main([str(run), "--out", str(Path(tmp) / "out")]), 0)
            result = json.loads((Path(tmp) / "out" / "N1_ANALYSIS.json").read_text())
            md = (Path(tmp) / "out" / "N1_ANALYSIS.md").read_text()
        self.assertIn("## Success by T", md)
        curve = {T: v["pooled"]["rate"] for T, v in result["arms"]["CTRL_120"]["success_by_T"].items()}
        self.assertEqual(curve, {"60": 0.4, "75": 0.4, "90": 0.6, "120": 0.6})
        self.assertEqual(set(result["arms"]["CTRL_60"]["success_by_T"]), {"60"})
        comp = result["comparisons"]
        self.assertEqual(sorted(comp), ["CTRL_120_F12_vs_CTRL_120", "CTRL_60_vs_CTRL_60_M2", "SEARCH_120_vs_CTRL_120"])
        moving = comp["CTRL_60_vs_CTRL_60_M2"]
        self.assertEqual((moving["kind"], sorted(moving["by_T"]), moving["routes"]["equal"]),
                         ("moving_off_vs_on", ["60"], True))
        for d in ("170", "205"):
            row = moving["by_T"]["60"][d]
            s, k, ks = row["success"], row["collision"], row["collision_without_moving_obstacle"]
            self.assertEqual((s["only_a"], s["only_b"], k["only_a"], k["only_b"], s["n"]), (2, 0, 0, 2, 20))
            self.assertEqual((ks["a"], ks["b"]), (0, 0))
            self.assertAlmostEqual(s["diff"], 0.1)
            self.assertEqual(k["diff_ci95"], NA.newcombe_paired_ci(0, 0, 2, 18))
        wide = result["reading"]["moving_obstacles"]["CTRL_60_vs_CTRL_60_M2"]
        self.assertEqual(wide["label"], "INCONCLUSIVE")
        self.assertTrue(any("collision_without_moving_obstacle upper bound" in r for r in wide["reasons"]))
        self.assertTrue(result["route_pairing"]["equal"])
        self.assertEqual(result["arms"]["CTRL_60_M2"]["collision_by_T"]["60"]["170"]
                         ["combined_without_moving_obstacle"]["k"], 0)
        self.assertIsNone(result["arms"]["CTRL_60"]["first_sighting_km"]["pooled"]["sighted_by"]["75"])
        self.assertIn("## Moving obstacles off (a) vs on (b)", md)
        self.assertIn("Newcombe", md)
        s = comp["CTRL_120_F12_vs_CTRL_120"]["by_T"]["120"]["pooled"]["success"]
        self.assertEqual((s["a"], s["b"], s["only_a"], s["only_b"]), (34, 24, 10, 0))
        self.assertAlmostEqual(s["mcnemar_exact_p"], NA.mcnemar_exact(10, 0))
        k = comp["CTRL_120_F12_vs_CTRL_120"]["by_T"]["120"]["pooled"]["collision"]
        self.assertEqual((k["only_a"], k["only_b"]), (6, 0))
        prefix = result["prefix"]["CTRL_60_vs_CTRL_120"]
        self.assertTrue(prefix["equal"], prefix)
        self.assertEqual(prefix["outcome_by_60_differ"], 0)
        self.assertAlmostEqual(result["search_speed"]["CTRL_120"]["requested_mean_mps"], 0.6 * math.sqrt(2), 5)
        reading = result["reading"]["per_policy"]
        self.assertEqual(reading["CTRL"]["length"], "TRAIN_EPISODE_90S")
        self.assertAlmostEqual(reading["CTRL"]["gain_60_to_120"], 0.2)
        self.assertEqual(reading["CTRL"]["speed"], "SPEED_FLOOR_UNSAFE")
        self.assertEqual(reading["SEARCH"]["length"], "LENGTH_NO_GAIN_KEEP_60S")
        self.assertIsNone(reading["SEARCH"]["speed"])
        floor_col = result["arms"]["CTRL_120_F12"]["collision_by_T"]["120"]["170"]
        self.assertTrue(floor_col["above_bar"])
        self.assertEqual(floor_col["crash_classes"], {"pillar": 3})

    def moving_run(self, run, off_rows, on_rows, other_route=()):
        entries = write_arm(run, "CTRL_60", cells_of(off_rows, off_rows), 600, other_route)
        entries += write_arm(run, "CTRL_60_M2", cells_of(on_rows, on_rows), 600)
        (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=entries)))
        result = NA.analyse(run)
        return result["reading"]["moving_obstacles"]["CTRL_60_vs_CTRL_60_M2"], result

    def test_retrain_indicated_when_off_is_worse(self):
        on = [ep(S, 30.0, 5.0) if i < 12 else ep(T, 60.0, steps=600) for i in range(20)]
        off = [ep(T, 60.0, steps=600) if i < 7 else row for i, row in enumerate(on)]
        with tempfile.TemporaryDirectory() as tmp:
            label, _ = self.moving_run(Path(tmp), off, on)
        self.assertEqual(label["label"], "RETRAIN_INDICATED")
        self.assertTrue(any("success lower without moving obstacles" in r for r in label["reasons"]))
        crash_off = [ep(C, 20.0, cc=0, steps=600) if i < 6 else row for i, row in enumerate(on)]
        with tempfile.TemporaryDirectory() as tmp:
            label, _ = self.moving_run(Path(tmp), crash_off, on)
        self.assertEqual(label["label"], "RETRAIN_INDICATED")
        self.assertTrue(any("above the 10 % bar" in r for r in label["reasons"]))
        self.assertTrue(any("collision higher" in r for r in label["reasons"]))

    def test_bar_alone_indicates_retrain(self):
        rows = [ep(C, 20.0, cc=0, steps=600) if i < 3 else ep(S, 30.0, 5.0) for i in range(20)]
        with tempfile.TemporaryDirectory() as tmp:
            label, _ = self.moving_run(Path(tmp), rows, rows)
        self.assertEqual(label["label"], "RETRAIN_INDICATED")
        self.assertEqual(len(label["reasons"]), 2)

    def test_no_degradation_when_off_is_better(self):
        """Crashes into moving obstacles only in the on arm, many episodes: off is better, every bound within its
        margin."""
        n = 300
        on = [ep(C, 20.0, cc=3, steps=600) if i < 30 else ep(C, 25.0, cc=0, steps=600) if i < 39
              else ep(S, 30.0, 5.0) if i < 220 else ep(T, 60.0, steps=600) for i in range(n)]
        off = [ep(S, 30.0, 5.0) if i < 30 else row for i, row in enumerate(on)]
        with tempfile.TemporaryDirectory() as tmp:
            label, result = self.moving_run(Path(tmp), off, on)
        self.assertEqual(label["label"], "NO_DEGRADATION_DETECTED", label)
        row = result["comparisons"]["CTRL_60_vs_CTRL_60_M2"]["by_T"]["60"]["170"]
        self.assertAlmostEqual(row["success"]["diff"], 0.1)
        self.assertAlmostEqual(row["collision"]["diff"], -0.1)
        self.assertEqual(row["collision_without_moving_obstacle"]["diff"], 0.0)
        self.assertLess(row["collision_without_moving_obstacle"]["diff_ci95"][1], NA.RETRAIN["collision_margin"])

    def test_route_mismatch_invalidates(self):
        on = [ep(S, 30.0, 5.0) if i < 12 else ep(T, 60.0, steps=600) for i in range(20)]
        with tempfile.TemporaryDirectory() as tmp:
            label, result = self.moving_run(Path(tmp), on, on, other_route={(1, 4)})
        self.assertEqual(label["label"], "INVALID_PAIRING")
        self.assertFalse(result["route_pairing"]["equal"])
        self.assertEqual(result["comparisons"]["CTRL_60_vs_CTRL_60_M2"]["routes"]["differ"], 1)

    def test_moving_arms_stay_out_of_the_length_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.build(run, moving_crashes=8)
            result = NA.analyse(run)
        self.assertNotIn("CTRL_60_M2", result["reading"]["per_policy"])
        self.assertEqual(sorted(result["prefix"]), ["CTRL_60_vs_CTRL_120"])

    def test_short_smoke_run_skips_the_length_rules(self):
        n = 20
        rows = [ep(S, 50.0, 10.0, steps=700) if i < 8 else ep(T, 70.0, steps=700) for i in range(n)]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            entries = write_arm(run, "CTRL_120", cells_of(rows, rows), 700)
            entries += write_arm(run, "CTRL_120_F12", cells_of(rows, rows), 700)
            (run / "LAB_SUMMARY.json").write_text(json.dumps(dict(cells=entries)))
            result = NA.analyse(run)
        self.assertEqual(set(result["arms"]["CTRL_120"]["success_by_T"]), {"60"})
        self.assertEqual(result["reading"]["per_policy"]["CTRL"],
                         dict(gain_60_to_120=None, length="NOT_EVALUATED_SHORT_EPISODES", speed=None))

    def test_prefix_route_mismatch_invalidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.build(run)
            arms = NA.load_run(run)
            arms["CTRL_120"][3] = dict(arms["CTRL_120"][3], tape_prefix_sha256="other")
            prefix = NA.prefix_checks(run, arms)["CTRL_60_vs_CTRL_120"]
        self.assertEqual((prefix["valid"], prefix["equal"], prefix["routes"]["differ"]), (False, False, 1))

    def test_prefix_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.build(run, perturb=True)
            arms = NA.load_run(run)
            prefix = NA.prefix_checks(run, arms)["CTRL_60_vs_CTRL_120"]
        self.assertFalse(prefix["equal"])
        self.assertEqual(prefix["telemetry"]["0"]["command_applied"], True)
        self.assertEqual(prefix["telemetry"]["1"]["command_applied"], False)

    def test_outcome_prefix_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.build(run)
            arms = NA.load_run(run)
            arms["CTRL_120"][0] = dict(arms["CTRL_120"][0], outcome=C, t_end=55.0)
            prefix = NA.prefix_checks(run, arms)["CTRL_60_vs_CTRL_120"]
        self.assertEqual(prefix["outcome_by_60_differ"], 1)
        self.assertFalse(prefix["equal"])

    def test_unpaired_episodes_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            self.build(run)
            arms = NA.load_run(run)
        with self.assertRaises(ValueError):
            NA.paired(arms["CTRL_120"], arms["SEARCH_120"][:-1], 60)


if __name__ == "__main__":
    unittest.main()
