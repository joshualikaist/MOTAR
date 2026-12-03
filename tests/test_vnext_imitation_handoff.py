"""PPO hand-off checks of C1' imitation checkpoints (tools/vnext_bc_check_ckpt.py, used by patch 0002).

Positive: a kind 'full' checkpoint passes and the tool prints only the model SHA-256 on stdout (the launcher captures
it); a kind 'weights' checkpoint converts to 'full' and passes. Negative controls: wrong obs schema in the meta, a
tampered weight (SHA mismatch) and a renamed key each fail with exit 2. CPU subprocesses run outside the repository
without PYTHONPATH, as the checkpoint CLI must also work when invoked by an external launcher.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext.imitation import student as ST    # noqa: E402

TOOL = ROOT / "tools" / "vnext_bc_check_ckpt.py"


def run(*args):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="")
    env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, "-B", str(TOOL)] + list(args), capture_output=True, text=True, env=env,
                          cwd=tempfile.gettempdir(), timeout=300)


class TestHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.TemporaryDirectory()
        m = ST.build_actor_model(seed=4)
        cls.full = os.path.join(cls.d.name, "full.pth")
        cls.weights = os.path.join(cls.d.name, "w.pth")
        cls.meta = ST.save_checkpoint(m, cls.full, {"t": 1}, kind="full")
        ST.save_checkpoint(m, cls.weights, {"t": 1}, kind="weights")

    @classmethod
    def tearDownClass(cls):
        cls.d.cleanup()

    def test_full_passes_and_prints_sha_only(self):
        r = run(self.full, "--print-model-sha")
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(r.stdout.strip(), self.meta["model_sha256"])

    def test_weights_convert_to_full(self):
        out = os.path.join(self.d.name, "conv.pth")
        r = run(self.weights, "--to-full", out)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(run(out).returncode, 0)
        self.assertIn("assymetric_vf_nets", torch.load(out, map_location="cpu", weights_only=False))

    def _tampered(self, fn):
        ck = torch.load(self.full, map_location="cpu", weights_only=False)
        fn(ck)
        p = os.path.join(self.d.name, "bad.pth")
        torch.save(ck, p)
        return run(p)

    def test_negative_controls(self):
        r = self._tampered(lambda ck: ck["vnext_imitation"].update(obs_schema="vnext-obs-v1"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("obs_schema", r.stderr)

        def tamper_w(ck):
            ck["model"]["a2c_network.mu.bias"] = ck["model"]["a2c_network.mu.bias"] + 1.0
        r = self._tampered(tamper_w)
        self.assertEqual(r.returncode, 2)
        self.assertIn("SHA-256", r.stderr)

        def rename(ck):
            ck["model"]["a2c_network.mu_renamed.bias"] = ck["model"].pop("a2c_network.mu.bias")
        r = self._tampered(rename)
        self.assertEqual(r.returncode, 2)
        self.assertIn("mismatch", r.stderr)


if __name__ == "__main__":
    unittest.main()
