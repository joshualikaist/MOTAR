"""CPU checks of C1 imitation admission and genuine critic-only PPO warm-up."""
import ast
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import torch

from motar_vnext.imitation import student as ST

ROOT = Path(__file__).resolve().parents[1]
RL = ROOT / "aerial_gym/rl_training/rl_games"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


E = load("vnext_warmstart_entry", ROOT / "tools/vnext_entry.py")
C = load("vnext_warmstart_checker", ROOT / "tools/vnext_bc_check_ckpt.py")
S = load("vnext_warmstart_safety", RL / "ppo_update_safety.py")


def nested_equal(a, b):
    if isinstance(a, torch.Tensor):
        return isinstance(b, torch.Tensor) and torch.equal(a, b)
    if isinstance(a, dict):
        return set(a) == set(b) and all(nested_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(nested_equal(x, y) for x, y in zip(a, b))
    return a == b


class CheckpointAdmission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "init.pth"
        cls.model = ST.build_actor_model(seed=71)
        ST.save_checkpoint(cls.model, str(cls.path), {"source": "unit-test"}, kind="full")
        cls.ck = torch.load(cls.path, map_location="cpu", weights_only=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_full_checkpoint_and_actual_stock_full_restore(self):
        self.assertEqual(C.problems(self.ck), [])
        from rl_games.common.a2c_common import A2CBase
        agent = SimpleNamespace(model=ST.build_actor_model(seed=72), central_value_net=ST.build_central_value(),
                                has_central_value=True, normalize_rms_advantage=False, normalize_input=True,
                                normalize_value=True, mixed_precision=False, vec_env=None)
        agent.optimizer = torch.optim.Adam(agent.model.parameters(), lr=3e-5, eps=1e-8)
        agent.set_stats_weights = lambda ck: A2CBase.set_stats_weights(agent, ck)
        agent.set_weights = lambda ck: A2CBase.set_weights(agent, ck)
        A2CBase.set_full_state_weights(agent, self.ck)
        self.assertEqual((agent.epoch_num, agent.frame), (0, 0))
        self.assertTrue(nested_equal(agent.model.state_dict(), self.ck["model"]))
        self.assertTrue(nested_equal(agent.central_value_net.state_dict(), self.ck["assymetric_vf_nets"]))
        x = torch.rand(2, ST.OB.ACTOR_FLAT_DIM)
        self.assertTrue(torch.equal(ST.deterministic_action(self.model.eval(), x),
                                    ST.deterministic_action(agent.model.eval(), x)))

    def test_negative_controls_and_conversion_admission(self):
        mutations = [
            lambda c: c["vnext_imitation"].update(kind="weights"),
            lambda c: c["vnext_imitation"].update(kind="unknown"),
            lambda c: c.update(epoch=1),
            lambda c: c["env_state"].update(cfg_action_std="0.30,0.30,0.05,0.15"),
            lambda c: c["env_state"].update(cfg_action_mu_scale="2,1,1,1"),
            lambda c: c["model"]["a2c_network.mu.bias"].fill_(float("nan")),
            lambda c: c["model"]["running_mean_std.running_var"].zero_(),
            lambda c: c.pop("assymetric_vf_optimizer"),
            lambda c: c["optimizer"]["state"].update({0: {"step": torch.tensor(float("inf"))}}),
            lambda c: c["optimizer"]["param_groups"][0].update(eps=-1.),
        ]
        for mutate in mutations:
            ck = copy.deepcopy(self.ck)
            mutate(ck)
            self.assertTrue(C.problems(ck))
        weights = copy.deepcopy(self.ck)
        weights["vnext_imitation"]["kind"] = "weights"
        self.assertEqual(C.problems(weights, require_full=False), [])
        with self.assertRaises(FileExistsError):
            ST.save_checkpoint(self.model, str(self.path), {}, kind="full")

    def test_checkpoint_flag_kind_and_prereg_binding(self):
        model_sha = self.ck["vnext_imitation"]["model_sha256"]
        info = {"path": str(self.path), "file_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
                "kind": "full", "model_sha256": model_sha}
        prereg = Path(self.tmp.name) / "draft.md"
        prereg.write_text(model_sha)
        for flag in (["--checkpoint", str(self.path)], ["--checkpoint=" + str(self.path)]):
            got, bad = E.checkpoint_info("c1", ["--train"] + flag, prereg, checker=lambda p: info)
            self.assertEqual(bad, [])
            self.assertEqual(got, info)
        actual, bad = E.checkpoint_info("c1", ["--train", "--checkpoint", str(self.path)], prereg)
        self.assertEqual(bad, [])
        self.assertEqual(actual["file_sha256"], info["file_sha256"])
        for kind, rest in (("b0", ["--train", "--checkpoint", str(self.path)]),
                           ("c1", ["--checkpoint", str(self.path)]),
                           ("c1", ["--train", "--checkpoint"]),
                           ("c1", ["--train", "--checkpoint=x", "--checkpoint=y"])):
            self.assertTrue(E.checkpoint_info(kind, rest, prereg, checker=lambda p: info)[1])
        prereg.write_text("no hash")
        self.assertTrue(E.checkpoint_info("c1", ["--train", "--checkpoint=x"], prereg,
                                          checker=lambda p: info)[1])

    def test_conditional_ppo_contract_and_nested_source_binding(self):
        env = {k: v[0] for k, v in E.PPO_ENV_EXACT.items()}
        env.update(NAVRL_ACTION_STD="0.30,0.30,0.05,0.15", NAVRL_LEARNING_RATE="3e-5")
        self.assertEqual(E.ppo_env_problems(env, {}), [])
        warm = dict(env, NAVRL_ACTION_STD=ST.ACTION_STD_C1P, NAVRL_ACTION_MU_SCALE=ST.MU_SCALE,
                    NAVRL_PPO_KL_STOP="0.02", NAVRL_RESET_ACTOR_OPTIMIZER="1", NAVRL_ACTOR_FREEZE_EPOCHS="20")
        self.assertEqual(E.ppo_env_problems(warm, {}, warmstart=True), [])
        self.assertTrue(E.ppo_env_problems(warm, {}))
        for value in ("-1", "nan", "1001", "1.0", ""):
            self.assertTrue(E.actor_freeze_problems({"NAVRL_ACTOR_FREEZE_EPOCHS": value}, True))
        hashes = E.source_hashes()
        self.assertEqual(hashes["motar_vnext/imitation/student.py"], E.sha256(ROOT / "motar_vnext/imitation/student.py"))
        shell = (ROOT / "tools/train_vnext_c.sh").read_text()
        self.assertLess(shell.index("export NAVRL_PPO_LOG_RATIO_CLAMP"), shell.index("export NAVRL_PPO_KL_STOP=0.02"))
        self.assertIn('"${INIT_ARGS[@]}"', shell)

    def test_launcher_warmstart_preflight_exports_effective_guards(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "repo"
            root.mkdir()
            outputs = Path(folder) / "outputs"
            (root / "tools").mkdir()
            (root / "docs/plans").mkdir(parents=True)
            (root / "aerial_gym").mkdir()
            (root / "aerial_gym/__init__.py").write_text("")
            (root / "motar_vnext").symlink_to(ROOT / "motar_vnext", target_is_directory=True)
            for name in ("vnext_entry.py", "vnext_bc_check_ckpt.py"):
                (root / "tools" / name).symlink_to(ROOT / "tools" / name)
            launcher = root / "tools/train_vnext_c.sh"
            shutil.copy2(ROOT / "tools/train_vnext_c.sh", launcher)
            prereg = root / "docs/plans/prereg_vnext_c1_v1_2026-12-02.md"
            prereg.write_text("# C1 — unit-test fixture\n" + self.ck["vnext_imitation"]["model_sha256"])
            args = ["bash", str(launcher), "--kind", "c1", "--prereg", str(prereg), "--preflight-only",
                    "--init-checkpoint", str(self.path)]
            env = {k: v for k, v in os.environ.items() if not k.startswith(("NAVRL_", "VNEXT_"))}
            env.update(VNEXT_PYTHON=sys.executable, VNEXT_OUT_ROOT=str(outputs), CUDA_VISIBLE_DEVICES="")
            done = subprocess.run(args, cwd=root, env=env, text=True, capture_output=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            for setting in ("NAVRL_PPO_KL_STOP=0.02", "NAVRL_RESET_ACTOR_OPTIMIZER=1", "NAVRL_ACTOR_FREEZE_EPOCHS=20",
                            "NAVRL_ACTION_STD=0.225,0.225,0.05,0.15"):
                self.assertIn("[vnext-train] env " + setting + "\n", done.stdout)
            self.assertFalse(outputs.exists())
            bad = subprocess.run(args + ["--actor-freeze-epochs", "1001"], cwd=root, env=env,
                                 text=True, capture_output=True, timeout=120)
            self.assertEqual(bad.returncode, 2)


def epoch_functions():
    """Execute production methods with a CPU fake agent; avoid importing the Isaac-dependent package."""
    tree = ast.parse((RL / "early_stop_a2c_agent.py").read_text())
    freeze = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "actor_freeze_epochs")
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EarlyStopA2CAgent")
    epoch = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "train_epoch")
    from rl_games.algos_torch import torch_ext
    ns = dict(os=os, re=re, time=time, torch=torch, torch_ext=torch_ext,
              capture_epoch_transaction=S.capture_epoch_transaction, restore_epoch_transaction=S.restore_epoch_transaction,
              all_finite_ppo_state=S.all_finite_ppo_state, should_reject_ppo_update=S.should_reject_ppo_update)
    exec(compile(ast.Module(body=[freeze, epoch], type_ignores=[]), "production-warmup", "exec"), ns)
    return ns


class CriticWarmup(unittest.TestCase):
    def agent(self):
        ns = epoch_functions()
        class Policy(torch.nn.Linear):
            def __init__(self):
                super().__init__(2, 1)
                self.register_buffer("input_rms", torch.tensor(1.0))
        a = SimpleNamespace(model=Policy(), frame=0, epoch_num=1, has_central_value=True,
                            multi_gpu=False, is_rnn=False, last_lr=3e-5, entropy_coef=0.0,
                            scaler=torch.amp.GradScaler("cpu", enabled=False),
                            mini_epochs_num=1, normalize_input=False, bounds_loss_coef=0.0, schedule_type="standard")
        a.optimizer = torch.optim.Adam(a.model.parameters(), lr=a.last_lr)
        a.model(torch.ones(2, 2)).square().mean().backward()
        a.optimizer.step()
        a.optimizer.zero_grad(set_to_none=True)
        c = SimpleNamespace(model=Policy(), lr=3e-5, frame=0, epoch_num=0, training=True,
                            scaler=torch.amp.GradScaler("cpu", enabled=False))
        c.optimizer = torch.optim.Adam(c.model.parameters(), lr=c.lr)
        c.update_lr = lambda lr: None
        a.central_value_net = c
        a.vec_env = SimpleNamespace(set_train_info=lambda *args: None)
        a._ppo_kl_gate = lambda: .02
        a._ppo_epoch_rollback_enabled = lambda gate: True
        a.set_eval = lambda: a.model.eval()
        a.set_train = lambda: a.model.train()
        a.play_steps = lambda: dict(obses=torch.ones(2, 2), actions=torch.zeros(2, 1), mus=torch.zeros(2, 1),
                                   sigmas=torch.ones(2, 1), played_frames=2, step_time=.1)
        a.prepare_dataset = lambda batch: a.model.input_rms.add_(1)
        a.algo_observer = SimpleNamespace(after_steps=lambda: None)
        a.diagnostics = SimpleNamespace(mini_epoch=lambda *args: None)
        a.scheduler = SimpleNamespace(update=lambda *args: (a.last_lr, a.entropy_coef))
        class Dataset:
            def __len__(self): return 1
            def __getitem__(self, i): return None
            def update_mu_sigma(self, *args): pass
        a.dataset = Dataset()
        def train_central():
            c.optimizer.zero_grad()
            loss = c.model(torch.ones(2, 2)).square().mean()
            loss.backward(); c.optimizer.step()
            return float(loss.detach())
        a.train_central_value = train_central
        def train_actor(batch):
            a.optimizer.zero_grad()
            loss = a.model(torch.ones(2, 2)).square().mean()
            loss.backward(); a.optimizer.step()
            z = torch.tensor(0.)
            return (loss.detach(), z, z, z, a.last_lr, 1., torch.zeros(2, 1), torch.ones(2, 1), z)
        a.train_actor_critic = train_actor
        a.update_lr = lambda lr: None
        a._audit_behavior_policy = lambda *args: (0., 0., True)
        a._rollback_learning_rate = lambda lr: lr * .5
        a.run = lambda: ns["train_epoch"](a)
        return a, ns

    def test_actor_unchanged_critic_updates_and_boundary_unfreezes(self):
        a, ns = self.agent()
        before = copy.deepcopy(a.model.state_dict())
        opt = copy.deepcopy(a.optimizer.state_dict())
        scaler = copy.deepcopy(a.scaler.state_dict())
        central = copy.deepcopy(a.central_value_net.model.state_dict())
        with mock.patch.dict(os.environ, NAVRL_ACTOR_FREEZE_EPOCHS="1"):
            result = a.run()
            self.assertTrue(a._aerial_epoch_actor_frozen)
            self.assertTrue(nested_equal(a.model.state_dict(), before))
            self.assertTrue(nested_equal(a.optimizer.state_dict(), opt))
            self.assertTrue(nested_equal(a.scaler.state_dict(), scaler))
            self.assertFalse(nested_equal(a.central_value_net.model.state_dict(), central))
            self.assertEqual(len(result[4]), 1)
            a.epoch_num = 2
            a.run()
            self.assertFalse(a._aerial_epoch_actor_frozen)
            self.assertFalse(nested_equal(a.model.state_dict(), before))

    def test_exception_and_rollback_preserve_transactions(self):
        a, ns = self.agent()
        before = copy.deepcopy(a.model.state_dict())
        central = copy.deepcopy(a.central_value_net.model.state_dict())
        def failed():
            a.central_value_net.model.weight.data.add_(99)
            raise RuntimeError("central failed")
        a.train_central_value = failed
        with mock.patch.dict(os.environ, NAVRL_ACTOR_FREEZE_EPOCHS="1"):
            with self.assertRaisesRegex(RuntimeError, "central failed"):
                a.run()
        self.assertTrue(nested_equal(a.model.state_dict(), before))
        self.assertTrue(nested_equal(a.central_value_net.model.state_dict(), central))
        a, ns = self.agent()
        central = copy.deepcopy(a.central_value_net.model.state_dict())
        a._audit_behavior_policy = lambda *args: (.03, .03, True)
        with mock.patch.dict(os.environ, NAVRL_ACTOR_FREEZE_EPOCHS="1", NAVRL_PPO_ROLLBACK_PATIENCE="5"):
            a.run()
        self.assertTrue(a._aerial_epoch_rolled_back)
        self.assertTrue(nested_equal(a.central_value_net.model.state_dict(), central))
        for invalid in ("-1", "1001", "1.5"):
            with self.assertRaises(ValueError):
                ns["actor_freeze_epochs"]({"NAVRL_ACTOR_FREEZE_EPOCHS": invalid})


if __name__ == "__main__":
    unittest.main()
