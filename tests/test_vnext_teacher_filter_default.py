"""D-2026-12-05-2: the privileged teacher's expert F uses the confirmed safety-filter fixes by default.

CPU only. The teacher F = SF.teacher_filter_config(pipeline F); default ON adds brake_model 'first_order' and
target_escape_priority; teacher_safety_fixes=False is exactly the pre-2026-12-05 expert; the deployed (student) F
defaults are unchanged; the confirmatory A/B's AB arm config equals the new default teacher F.
"""
from __future__ import annotations

import inspect
import pathlib
import sys
import unittest
from dataclasses import replace

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import gpu_port as GP          # noqa: E402
from motar_vnext import pipeline as PL          # noqa: E402
from motar_vnext import safety_filter as SF     # noqa: E402


class TeacherFilterDefaultTest(unittest.TestCase):
    def test_default_teacher_has_both_fixes(self):
        t = SF.teacher_filter_config(SF.FilterConfig())
        self.assertEqual((t.level, t.r6_target_keepout, t.brake_model, t.target_escape_priority),
                         ("R6", True, "first_order", True))

    def test_off_replays_previous_expert(self):
        f = replace(SF.FilterConfig(), teacher_safety_fixes=False)
        self.assertEqual(SF.teacher_filter_config(f), replace(f, level="R6", r6_target_keepout=True))
        self.assertEqual(SF.teacher_filter_config(f).brake_model, "const")
        self.assertFalse(SF.teacher_filter_config(f).target_escape_priority)

    def test_deployed_filter_defaults_unchanged(self):
        f = SF.FilterConfig()
        self.assertEqual((f.brake_model, f.target_escape_priority), ("const", False))

    def test_confirm_ab_arm_equals_default_teacher(self):
        # sf_runner (SAFETY_CONFIRM_2026-12-05): pipeline F = R6 + keep-out + d_min_target 2.0 (+ flags for AB)
        base = replace(SF.FilterConfig(), level="R6", r6_target_keepout=True, d_min_target_m=2.0)
        ab = replace(base, brake_model="first_order", target_escape_priority=True)
        ab_teacher_then = replace(ab, level="R6", r6_target_keepout=True)
        self.assertEqual(SF.teacher_filter_config(base), replace(ab_teacher_then, teacher_safety_fixes=True))
        off_then = replace(base, level="R6", r6_target_keepout=True)
        self.assertEqual(SF.teacher_filter_config(replace(base, teacher_safety_fixes=False)),
                         replace(off_then, teacher_safety_fixes=False))

    def test_both_expert_paths_use_the_helper(self):
        for mod in (PL, GP):
            src = inspect.getsource(mod)
            self.assertIn("SF.teacher_filter_config(fcfg)", src)
            self.assertNotIn('replace(fcfg, level="R6", r6_target_keepout=True)', src)


if __name__ == "__main__":
    unittest.main()
