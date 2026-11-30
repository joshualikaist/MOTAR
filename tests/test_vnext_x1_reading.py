"""The amendment-2 reading of the X1 sealed run is regenerated from the committed summary.json and matches the
committed record; its rules react to changed inputs (positive controls). Results review r1 P2."""
import copy
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("x1_reading", ROOT / "tools" / "x1_reading_amendment2.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
SUMMARY = json.loads(R.SUMMARY.read_text())


class X1Reading(unittest.TestCase):
    def test_committed_reading_matches(self):
        self.assertEqual(R.OUT.read_text(), R.render(SUMMARY))

    def test_labels(self):
        r = R.reading(SUMMARY)
        self.assertEqual(r["validity"], "VALID")
        self.assertEqual(r["stage_a"]["recommended"], ["Mb_d8", "Mc_d8"])
        self.assertEqual(r["stage_a"]["recommended_with_cspace_caveat"], ["Mb_d8"])
        self.assertEqual(r["stage_b"]["label"], "NOT_INFORMATIVE (LOW_POWER)")
        self.assertEqual(r["raw_labels_superseded"]["stage_b"], "HANDLING_NOT_NEEDED")

    def test_rules_react(self):
        s = copy.deepcopy(SUMMARY)
        s["cells"]["A_Mc_tau10_d8"]["conservatism_1m_mean"] = 0.30          # Mc now clearly least conservative
        self.assertEqual(R.reading(s)["stage_a"]["recommended"][0], "Mc_d8")
        s = copy.deepcopy(SUMMARY)
        s["cells"]["B_NONE"]["post_jump_1m"]["verdict"] = "FAIL"
        self.assertEqual(R.reading(s)["stage_b"]["label"], "INFORMATIVE (LOW_POWER)")
        s["cells"]["B_NONE"]["post_jump_1m"]["n_episodes"] = 25
        self.assertEqual(R.reading(s)["stage_b"]["label"], "INFORMATIVE")
        s = copy.deepcopy(SUMMARY)
        s["cells"]["A_Mb_tau10_d4"]["conservatism_1m_mean"] = s["cells"]["A_Mb_tau10_d8"]["conservatism_1m_mean"] - 0.02
        self.assertEqual(R.reading(s)["stage_a"]["recommended"][0], "Mb_d4")   # beyond the 1 pp tie -> finer wins


if __name__ == "__main__":
    unittest.main()
