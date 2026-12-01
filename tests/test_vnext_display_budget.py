"""CPU-only display budget controls; no CUDA, nvidia-smi or training is run."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("vnext_display_budget", ROOT / "tools/vnext_display_budget.py")
DB = importlib.util.module_from_spec(spec)
spec.loader.exec_module(DB)


class DisplayBudget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.source = self.folder / "new_b0_cpu_fixture.json"
        self.plan = self.folder / "plan.json"
        self.data = {"scope": {"target_motion": "route", "observation_schema": "vnext-obs-v2",
                               "actor_vec_dim": 40, "num_envs": 128, "use_warp": True, "minibatch_size": 2048,
                               "vnext_warp": 0},
                     "planned_increment_mib": 6800, "basis": "CPU fixture for peak including first PPO update",
                     "evidence": {"path": self.source.name}}
        self.measurement = {"fixture": "CPU synthetic; no GPU measurement", "scope": dict(self.data["scope"]),
                            "first_ppo_update_included": True, "measured_display_baseline_mib": 590,
                            "measured_whole_gpu_peak_mib": 7390}
        self.write_measurement()
        self.write_plan()

    def write_measurement(self):
        self.source.write_text(json.dumps(self.measurement))
        self.data["evidence"]["sha256"] = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def write_plan(self):
        self.plan.write_text(json.dumps(self.data))

    def test_590_baseline_accepts_only_fitting_increment(self):
        rec = DB.project(self.plan, 590)
        self.assertEqual(rec["projected_whole_gpu_mib"], 7390)
        self.assertEqual(rec["evidence_sha256"], self.data["evidence"]["sha256"])
        self.data["planned_increment_mib"] = 6920  # historical B0 peak 7244 - baseline 324
        self.write_plan()
        with self.assertRaisesRegex(ValueError, "7510 MiB exceeds"):
            DB.project(self.plan, 590)

    def test_whole_gpu_boundary_and_stricter_limit(self):
        self.data["planned_increment_mib"] = 6854
        self.write_plan()
        self.assertEqual(DB.project(self.plan, 590)["projected_whole_gpu_mib"], 7444)
        with self.assertRaises(ValueError):
            DB.project(self.plan, 591)
        with self.assertRaises(ValueError):
            DB.project(self.plan, 590, 7443)
        for limit in (0, 7445):
            with self.assertRaises(ValueError):
                DB.project(self.plan, 590, limit)

    def test_missing_or_unreadable_plan_fails_closed(self):
        for path in ("", self.folder / "absent", self.folder):
            with self.assertRaises((ValueError, OSError)):
                DB.project(path, 590)
        self.plan.write_text("not JSON")
        with self.assertRaises(ValueError):
            DB.project(self.plan, 590)

    def test_malformed_or_nonpositive_increment_fails_closed(self):
        for value in (None, True, "6800", -1, 0, float("nan"), float("inf")):
            self.data["planned_increment_mib"] = value
            self.write_plan()
            with self.assertRaises(ValueError):
                DB.project(self.plan, 590)
        self.data["planned_increment_mib"] = 6800
        self.write_plan()
        self.assertEqual(DB.project(self.plan, 590)["planned_increment_mib"], 6800)

    def test_scope_refuses_static_old_schema_and_wrong_configuration(self):
        for key, value in (("target_motion", "static"), ("observation_schema", "vnext-obs-v1"),
                           ("actor_vec_dim", 37), ("num_envs", 96), ("use_warp", False),
                           ("minibatch_size", 1024), ("vnext_warp", 1)):
            old = self.data["scope"][key]
            self.data["scope"][key] = value
            self.write_plan()
            with self.assertRaisesRegex(ValueError, "scope"):
                DB.project(self.plan, 590)
            self.data["scope"][key] = old
        self.data["scope"]["minibatch_size"] = 1024
        self.measurement["scope"]["minibatch_size"] = 1024
        self.write_measurement()
        self.write_plan()
        self.assertEqual(DB.project(self.plan, 590, minibatch_size=1024)["scope"]["minibatch_size"], 1024)

    def test_renderer_scope_matches_requested_renderer(self):
        self.data["scope"]["vnext_warp"] = 1
        self.measurement["scope"]["vnext_warp"] = 1
        self.write_measurement()
        self.write_plan()
        with self.assertRaisesRegex(ValueError, "scope"):
            DB.project(self.plan, 590, vnext_warp=0)
        self.assertEqual(DB.project(self.plan, 590, vnext_warp=1)["scope"]["vnext_warp"], 1)
        self.assertEqual(self._launcher_budget(vnext_warp=1).returncode, 0)
        self.assertEqual(self._launcher_budget(vnext_warp=0).returncode, 3)

    def test_evidence_binding_and_origin_required(self):
        self.source.write_text("changed bytes")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            DB.project(self.plan, 590)
        self.source.unlink()
        with self.assertRaises(OSError):
            DB.project(self.plan, 590)
        self.data["basis"] = ""
        self.write_plan()
        with self.assertRaisesRegex(ValueError, "basis"):
            DB.project(self.plan, 590)

    def test_measurement_must_cover_current_scope_and_first_update(self):
        for key, value in (("scope", {"target_motion": "static"}), ("first_ppo_update_included", False),
                           ("measured_whole_gpu_peak_mib", 7500), ("measured_display_baseline_mib", None)):
            old = self.measurement[key]
            self.measurement[key] = value
            self.write_measurement()
            self.write_plan()
            with self.assertRaises(ValueError):
                DB.project(self.plan, 590)
            self.measurement[key] = old
        self.write_measurement()
        self.write_plan()
        self.assertEqual(DB.project(self.plan, 590)["measured_increment_mib"], 6800)

    def test_actual_static_b0_cannot_qualify_moving_allocation(self):
        old = ROOT / "docs/evidence/vnext_2026-11-30/b0_run1/summary.json"
        self.data["evidence"] = {"path": str(old), "sha256": hashlib.sha256(old.read_bytes()).hexdigest()}
        self.write_plan()
        with self.assertRaisesRegex(ValueError, "measurement scope"):
            DB.project(self.plan, 590)

    def _launcher_budget(self, display="590", plan=True, compute="", fallback=0, compute_status=0, vnext_warp=0):
        # Execute the launcher's actual budget block, with a CPU fake in place of nvidia-smi.
        # Do not execute disk checks, source guards, runner, watcher or any GPU command.
        launcher = (ROOT / "tools/train_vnext_c.sh").read_text()
        start = launcher.index('DISPLAY_MIB="" DISPLAY_BUDGET=""')
        block = launcher[start:launcher.index("crash_count()", start)]
        fake = self.folder / "nvidia-smi"
        fake.write_text('#!/bin/sh\ncase "$1" in\n--query-compute-apps=*) printf "%s" "$FAKE_COMPUTE"; '
                        'exit "$FAKE_COMPUTE_STATUS";;\n'
                        '--query-gpu=*) printf "%s" "$FAKE_DISPLAY";;\nesac\n')
        fake.chmod(0o755)
        env = dict(os.environ, PATH=str(self.folder) + os.pathsep + os.environ["PATH"],
                   ROOT=str(ROOT), REAL_PYTHON=sys.executable, KIND="c1", MB_FALLBACK=str(fallback),
                   VRAM_LIMIT_MIB="7444", FAKE_COMPUTE=compute, FAKE_DISPLAY=display,
                   FAKE_COMPUTE_STATUS=str(compute_status), VRAM_PLAN_PATH=str(self.plan) if plan else "",
                   CUDA_VISIBLE_DEVICES="", VNEXT_WARP=str(vnext_warp))
        return subprocess.run(["bash", "-c", 'set -euo pipefail\n' + block + '\nprintf "%s" "$DISPLAY_BUDGET"'],
                              env=env, text=True, capture_output=True, timeout=10)

    def test_launcher_acceptance_projection_and_rejection(self):
        accepted = self._launcher_budget()
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout)["projected_whole_gpu_mib"], 7390)
        over = self._launcher_budget(display="645")
        self.assertEqual(over.returncode, 3)
        self.assertIn("exceeds", over.stderr)
        missing = self._launcher_budget(plan=False)
        self.assertEqual(missing.returncode, 3)
        self.assertIn("VNEXT_VRAM_PLAN is required", missing.stderr)

    def test_launcher_refuses_unreadable_multi_gpu_and_competing_compute(self):
        for value in ("", "N/A", "590\n600"):
            result = self._launcher_budget(display=value)
            self.assertEqual(result.returncode, 3, result.stdout)
            self.assertIn("unreadable", result.stderr)
        competing = self._launcher_budget(compute="123, training.py")
        self.assertEqual(competing.returncode, 3)
        self.assertIn("other CUDA compute", competing.stderr)
        self.assertEqual(self._launcher_budget(compute="123, RustDesk").returncode, 0)
        failed = self._launcher_budget(compute_status=1)
        self.assertEqual(failed.returncode, 3)
        self.assertIn("compute process query failed", failed.stderr)

    def test_plan_path_survives_actual_launcher_environment_sanitisation(self):
        # --preflight-only executes the real argument/import/environment code and exits before GPU/disk checks.
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="", PYTHONNOUSERSITE="1", VNEXT_PYTHON=sys.executable,
                   VNEXT_VRAM_PLAN=str(self.plan), VNEXT_OUT_ROOT=str(self.folder / "runs"), VNEXT_MASK_LIBRARY="")
        result = subprocess.run(["bash", str(ROOT / "tools/train_vnext_c.sh"), "--kind", "b0", "--prereg",
                                 str(ROOT / "docs/plans/prereg_vnext_b0_v1_2026-12-01.md"), "--preflight-only"],
                                env=env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("vram_plan=" + str(self.plan), result.stdout)
        self.assertNotIn("env VNEXT_VRAM_PLAN=", result.stdout)
        self.assertIn("PREFLIGHT_ONLY: nothing launched", result.stdout)
        self.assertFalse((self.folder / "runs").exists())


if __name__ == "__main__":
    unittest.main()
