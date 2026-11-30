"""Runs the ROS-free command-gateway checks (ros1/motar_vnext_ros/test/test_gateway_core.py) in a subprocess, so the
gateway module never enters the shared PUBLIC_CPU process. Spec 21.8; yaw cap 90 deg/s (D-2026-11-30-6)."""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "ros1" / "motar_vnext_ros" / "test" / "test_gateway_core.py"


class GatewayCoreChecks(unittest.TestCase):
    def test_all_checks_pass(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        self.assertIn("RESULT PASS 0 failures", r.stdout)
        self.assertGreaterEqual(r.stdout.count("PASS "), 20)      # non-vacuous: the checks actually ran


if __name__ == "__main__":
    unittest.main()
