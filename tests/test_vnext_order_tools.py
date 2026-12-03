"""CPU tests of the vNext Isaac scripted reward-ordering check tools: tools/vnext_order_run.py (runner) and
tools/vnext_order_analyse.py (analysis), preregistration draft `prereg_vnext_isaac_order_v1`. No Isaac Gym, no CUDA.

Checks (each negative check has a positive control and a non-zero count, AGENTS.md "Checks must be non-vacuous"):
- runner refusals: the preregistration untracked / modified / not committed (injected git), a dirty worktree for the
  isaac backend, --dev-no-prereg for isaac, non-development seeds without a preregistration, CUDA device counts, the
  environment differing from the EC-1 receipt outside the allowed keys, the behaviour's switches, the EC-1 receipt
  format, source pins against the receipt, an existing output file (no overwrite), launch refusals;
- the plan: 20 Stage-1 batches (18 without 63003), 12 Stage-0 batches, the seed sets of the draft;
- bench backend: every behaviour runs a few steps through the real VNextRuntime; the log has 78 bytes per env-step;
  the capture is consistent (no mismatches, du derivable); V1 layout hashes are identical within a start condition and
  seed and differ between seeds; forced modes, scan, GT stop and phases behave as specified; one batch written by the
  worker reproduces its rewards and outcomes offline (wiring identity W);
- analysis on synthetic logs built with the pinned OutcomeTracker / RewardComputer: the positive control reads
  ORDER_PASS with every gating known-bad failing its item; negative controls make each item fail (I1a-I6, rule level
  and data level), a known-bad that does not fail makes its item NOT_TESTED (ORDER_INCONCLUSIVE), a perturbed reward
  breaks W (ORDER_INVALID), a layout mismatch breaks V1, a host-count rise gives VOID_HOST_FAULT, an unmet floor gives
  NOT_TESTED; bootstrap, Wilson and Kaplan-Meier helpers;
- launch resume and no-overwrite: a completed run refuses a second launch without --resume, --resume skips completed
  batches without touching them and finishes an interrupted run, a completed batch with missing files is refused.
"""
import argparse
import contextlib
import copy
import importlib.util
import io
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from dataclasses import asdict

import numpy as np
import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import outcome_reward as OR      # noqa: E402
from motar_vnext import planner_a as PA           # noqa: E402

# Historical static ordering controls deliberately retain their original judgement. Runtime defaults stay current.
# the historical static ordering judgement; D-2026-12-04-2 changed the defaults (stop 0.30 m/s, contact reported, not an
# outcome), so the pre-decision values are pinned explicitly
LEGACY_OUTCOME_CONFIG = OR.OutcomeConfig(hold_s=2.0, hold_entry_r_m=None, stop_speed_mps=0.15, contact_terminal=True,
                                         target_collision_r_m=None)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RUN = _load("vnext_order_run_under_test", ROOT / "tools" / "vnext_order_run.py")
ANA = _load("vnext_order_analyse_under_test", ROOT / "tools" / "vnext_order_analyse.py")
PY = sys.executable


def _warp_ok():
    try:
        import warp as wp
    except Exception:
        return False
    return getattr(wp, "__file__", None) is not None and isinstance(getattr(wp, "Mesh", None), type)


WARP_OK = _warp_ok()
MASK_OK = pathlib.Path(RUN.DEV_EC1_ENV["VNEXT_MASK_LIBRARY"]).is_file()


def dev_env():
    """The runner's development EC-1 without the measured mask library (not every machine has it)."""
    env = dict(RUN.DEV_EC1_ENV)
    env.pop("VNEXT_MASK_LIBRARY")
    env.pop("VNEXT_MASK_SHA256")
    return env


@contextlib.contextmanager
def clean_vnext_environ(extra):
    """os.environ with no NAVRL_/VNEXT_/AERIAL_ name except `extra`; restored afterwards (PUBLIC_CPU hygiene)."""
    with mock.patch.dict(os.environ, {}, clear=False):
        for k in [k for k in os.environ if k.startswith(RUN.ENV_PREFIXES)]:
            del os.environ[k]
        os.environ.update(extra)
        yield


def ns(**kw):
    base = dict(backend="bench", stage="bench_dev", out=None, prereg=None, dev_no_prereg=True, ec1_receipt=None,
                envs=2, max_steps=4, bench_bars=30, bench_episode_steps=600)
    base.update(kw)
    return argparse.Namespace(**base)


# ==== runner: plan and refusals ========================================================================================
class Plan(unittest.TestCase):
    def test_stage_plans(self):
        p1 = RUN.plan("stage1")
        self.assertEqual(len(p1), 20)
        ids = [RUN.batch_id(b, s) for b, s in p1]
        for want in ("HOVER_63003", "A_R6_63003", "A_OFF_63001", "FINAL_CYCLE_63011", "RECKLESS_GTSTOP_63002"):
            self.assertIn(want, ids)
        self.assertNotIn("A_OFF_63002", ids)
        self.assertNotIn("RECKLESS_63003", ids)
        self.assertEqual(len(RUN.plan("stage1", drop_third=True)), 18)
        self.assertEqual(len(RUN.plan("stage0")), 12)
        self.assertEqual({s for _, s in RUN.plan("stage0")}, {69721, 69731})          # v3: fresh dev seeds
        self.assertEqual({s for _, s in RUN.plan("void_rerun")}, {63201, 63202, 63203, 63211})
        self.assertEqual({s for _, s in RUN.plan("v3")}, {63101, 63102, 63103, 63111})
        self.assertEqual(RUN.SPENT_STAGES, ("stage1",))
        # v3 Stage 0 stop rule: the four FINAL controls play whole episodes, the other eight the 120-step prefix
        steps = {b: RUN.batch_max_steps("stage0", b, 120) for b, _ in RUN.plan("stage0")}
        self.assertEqual(sorted(b for b, n in steps.items() if n == RUN.EPISODE_STEPS),
                         sorted(RUN.STAGE0_FULL_LENGTH))
        self.assertEqual(sum(1 for n in steps.values() if n == 120), 8)
        self.assertEqual(RUN.batch_max_steps("v3", "FINAL_060", 600), 600)
        # v4 Isaac DEV run seeds: fresh, disjoint from the judgement seeds 63101-63103/63111 and from v3's
        self.assertEqual({s for _, s in RUN.plan("dev_stage0")}, {69741, 69751})
        self.assertEqual({s for _, s in RUN.plan("dev_full")}, {69761, 69762, 69763, 69771})
        self.assertEqual(len(RUN.plan("dev_full")), 20)
        self.assertEqual(RUN.batch_max_steps("dev_stage0", "FINAL_060", 120), 600)
        self.assertEqual(RUN.batch_max_steps("dev_stage0", "HOVER", 120), 120)
        self.assertFalse(any(STG[3] for STG in (RUN.STAGES["dev_stage0"], RUN.STAGES["dev_full"])))
        self.assertEqual(RUN.QUAL_STAGE["dev_full"], "dev_stage0")
        self.assertEqual(RUN.batch_max_steps("bench_dev", "FINAL_060", 40), 40)
        with self.assertRaises(ValueError):
            RUN.plan("stage9")
        self.assertEqual(RUN.BYTES_PER_ENV_STEP, 102)


class Refusals(unittest.TestCase):
    @staticmethod
    def git_fn(tracked=True, modified=False, in_head=True, dirty=False):
        def g(*args):
            if args[0] == "ls-files":
                if not tracked:
                    raise subprocess.CalledProcessError(1, "git")
                return args[-1]
            if args[0] == "status":
                if "--untracked-files=all" in args:
                    return " M tools/x.py" if dirty else ""
                return " M " + args[-1] if modified else ""
            if args[0] == "cat-file":
                if not in_head:
                    raise subprocess.CalledProcessError(1, "git")
                return ""
            return ""
        return g

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self.tmp.name) / "repo"
        self.prereg = self.repo / "docs" / "plans" / "prereg_vnext_isaac_order_v1_2026-12-01.md"
        self.prereg.parent.mkdir(parents=True)
        self.prereg.write_text("# ISAAC_ORDER — scripted reward ordering\n")
        self.env_ok = {"PYTHONPATH": str(ROOT)}

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, *args, **kw):
        return RUN.guard_problems(*args, repo=self.repo, **kw)

    def test_prereg_guards(self):
        origin = str(ROOT / "aerial_gym" / "__init__.py")
        ok = self.guard("isaac", str(self.prereg), False, git_fn=self.git_fn(), environ=self.env_ok,
                                origin=origin)
        self.assertEqual(ok, [])                                                       # positive control
        cases = {"untracked": self.git_fn(tracked=False), "modified": self.git_fn(modified=True),
                 "not in HEAD": self.git_fn(in_head=False), "dirty tree": self.git_fn(dirty=True)}
        for name, g in cases.items():
            with self.subTest(case=name):
                p = self.guard("isaac", str(self.prereg), False, git_fn=g, environ=self.env_ok, origin=origin)
                self.assertGreaterEqual(len(p), 1)
        self.assertTrue(self.guard("isaac", None, False, git_fn=self.git_fn(), environ=self.env_ok,
                                           origin=origin))                           # no prereg at all
        self.assertTrue(any("dev-no-prereg" in x for x in self.guard(
            "isaac", str(self.prereg), True, git_fn=self.git_fn(), environ=self.env_ok, origin=origin)))
        self.assertTrue(self.guard("isaac", str(self.prereg), False, git_fn=self.git_fn(),
                                           environ={"PYTHONPATH": "/elsewhere"}, origin=origin))
        # Isaac DEV stages (D-2026-12-01-4): --dev without a preregistration, still clean tree and PYTHONPATH
        for st in RUN.DEV_ISAAC_STAGES:
            with self.subTest(dev_stage=st):
                self.assertEqual(self.guard("isaac", None, True, git_fn=self.git_fn(), environ=self.env_ok,
                                            origin=origin, stage=st), [])                     # positive control
                self.assertTrue(self.guard("isaac", None, False, git_fn=self.git_fn(), environ=self.env_ok,
                                           origin=origin, stage=st))                         # needs --dev
                self.assertTrue(self.guard("isaac", None, True, git_fn=self.git_fn(dirty=True), environ=self.env_ok,
                                           origin=origin, stage=st))                         # clean tree kept
                self.assertTrue(self.guard("isaac", None, True, git_fn=self.git_fn(), origin=origin, stage=st,
                                           environ={"PYTHONPATH": "/elsewhere"}))             # import origin kept
                self.assertTrue(self.guard("isaac", str(self.prereg), True, git_fn=self.git_fn(),
                                           environ=self.env_ok, origin=origin, stage=st))    # no prereg in DEV
        for st in ("v3", "stage0"):                                                  # judgement stages: never --dev
            self.assertTrue(self.guard("isaac", None, True, git_fn=self.git_fn(), environ=self.env_ok,
                                   origin=origin, stage=st))
        outside = pathlib.Path(self.tmp.name) / "prereg.md"
        outside.write_text("x")
        self.assertTrue(self.guard("isaac", str(outside), False, git_fn=self.git_fn(), environ=self.env_ok,
                                           origin=origin))
        # bench: a committed preregistration or the explicit development flag
        self.assertEqual(self.guard("bench", None, True), [])
        self.assertTrue(self.guard("bench", None, False))
        self.assertEqual(self.guard("bench", str(self.prereg), False, git_fn=self.git_fn()), [])
        self.assertTrue(self.guard("bench", str(self.prereg), False, git_fn=self.git_fn(modified=True)))
        for name, title in (("prereg_vnext_b0_v1_2026-12-01.md", "# B0"),
                            (self.prereg.name, "# C1"),
                            ("prereg_vnext_isaac_order_v1_amendment1_2026-12-01.md", "# ISAAC_ORDER")):
            p = self.prereg.with_name(name)
            p.write_text(title + "\n")
            self.assertTrue(self.guard("isaac", str(p), False, git_fn=self.git_fn(), environ=self.env_ok,
                                       origin=origin))

    def test_seeds_and_cuda(self):
        self.assertTrue(RUN.seed_problems([63001], dev=True))
        self.assertEqual(RUN.seed_problems([69801, 69811], dev=True), [])
        self.assertEqual(RUN.seed_problems([63001], dev=False), [])
        self.assertTrue(RUN.cuda_count_problems("isaac", 0))
        self.assertTrue(RUN.cuda_count_problems("isaac", 2))
        self.assertEqual(RUN.cuda_count_problems("isaac", 1), [])
        self.assertTrue(RUN.cuda_count_problems("bench", 1))
        self.assertEqual(RUN.cuda_count_problems("bench", 0), [])

    def test_environment_difference_and_settings(self):
        base = dev_env()
        base["VNEXT_PROFILE"] = "1"
        base["VNEXT_OUT_ROOT"] = "/old/b0/raw"
        for b in RUN.BEHAVIOURS:
            with self.subTest(behaviour=b):
                venv, diff = RUN.child_vnext_env(base, b, 69801)
                self.assertEqual(diff["outside_allowed"], [])
                self.assertEqual(diff["dropped"], ["VNEXT_OUT_ROOT", "VNEXT_PROFILE"])
                self.assertNotIn("VNEXT_PROFILE", venv)
                s, problems = RUN.settings_problems(venv, b)
                self.assertEqual(problems, [])
                self.assertEqual(s["VNEXT_FILTER_LEVEL"], RUN.BEHAVIOURS[b]["filt"])
        venv, _ = RUN.child_vnext_env(base, "FINAL_060", 69811)
        self.assertEqual((venv["VNEXT_TEST_START"], venv["VNEXT_TEST_FORCE_FINAL"]), ("final", "1"))
        venv_c, _ = RUN.child_vnext_env(base, "FINAL_CYCLE", 69811)
        self.assertEqual(venv_c["VNEXT_TEST_FORCE_FINAL"], "0")
        # outside the allowed keys
        bad = dict(venv, NAVRL_NUM_BARS="150")
        self.assertEqual(RUN.env_difference(base, bad)["outside_allowed"], ["NAVRL_NUM_BARS"])
        # wrong switches for the behaviour
        for b, change in (("FINAL_060", {"VNEXT_TEST_FORCE_FINAL": "0"}), ("HOVER", {"VNEXT_TEST": "1",
                                                                                  "VNEXT_TEST_START": "final"}),
                          ("HOVER", {"VNEXT_START_OBSERVE_FRAC": "0.25"}), ("A_R6", {"VNEXT_FILTER_LEVEL": "OFF"}),
                          ("RECKLESS", {"VNEXT_TEST": "1", "VNEXT_TEST_GT_STOP_S": "0.4"}),
                          ("HOVER", {"VNEXT_DRIFT": "e1"}), ("HOVER", {"VNEXT_TRACK_MEAS": "iso"}),
                          ("HOVER", {"VNEXT_DRIFT_MPS": "0.1"}), ("HOVER", {"NAVRL_ALT_HOLD_VMAX": "0.75"}),
                          ("FINAL_060", {"VNEXT_TEST_NOSCAN": "1"})):
            with self.subTest(behaviour=b, change=change):
                v, _ = RUN.child_vnext_env(base, b, 69801)
                v.update(change)
                _, problems = RUN.settings_problems(v, b)
                self.assertTrue(problems)

    def test_planner_recover_switch(self):
        base = dev_env()
        self.assertEqual(RUN.PLANNER_RECOVER, "0")
        for b in ("A_R6", "A_OFF", "A_FINAL"):
            venv, diff = RUN.child_vnext_env(base, b, 69801)
            self.assertEqual(venv["VNEXT_RECOVER"], "0")
            self.assertEqual(diff["outside_allowed"], [])
            s, problems = RUN.settings_problems(venv, b)
            self.assertEqual((problems, s["VNEXT_RECOVER"]), ([], False))
            self.assertTrue(RUN.settings_problems(dict(venv, VNEXT_RECOVER="1"), b)[1])
        venv, _ = RUN.child_vnext_env(base, "HOVER", 69801)
        self.assertNotIn("VNEXT_RECOVER", venv)
        self.assertEqual(RUN.env_difference(base, dict(venv, VNEXT_RECOVER="1"), RUN.allowed_keys("HOVER"))
                         ["outside_allowed"], ["VNEXT_RECOVER"])

    def test_child_strips_inherited_behavior_controls(self):
        with mock.patch.dict(os.environ, {"PYTHONOPTIMIZE": "2", "TORCH_COMPILE": "1", "LD_PRELOAD": "old.so",
                                          "NAVRL_NUM_BARS": "1", "OMP_NUM_THREADS": "999"}):
            env = RUN.full_child_env(dev_env(), "isaac")
        for name in ("PYTHONOPTIMIZE", "TORCH_COMPILE", "LD_PRELOAD", "OMP_NUM_THREADS"):
            self.assertNotIn(name, env)
        self.assertEqual(env["NAVRL_NUM_BARS"], "205")
        self.assertEqual(env["PYTHONPATH"], str(ROOT))
        self.assertEqual(RUN.entry_module().env_problems(env), [])

    def test_gpu_query_and_measured_headroom(self):
        good = subprocess.CompletedProcess([], 0, "590, 8192\n", "")
        apps = subprocess.CompletedProcess([], 0, "42, /usr/bin/rustdesk, 190\n", "")
        with mock.patch.object(RUN.shutil, "which", return_value="nvidia-smi"), \
                mock.patch.object(RUN.subprocess, "run", side_effect=[good, apps]):
            self.assertEqual(RUN.nvidia_query(), (590.0, 8192.0, {42: 190.0}, ["42, /usr/bin/rustdesk, 190"]))
        for bad in (subprocess.CompletedProcess([], 1, "", "failed"),
                    subprocess.CompletedProcess([], 0, "[N/A], 8192\n", ""),
                    subprocess.CompletedProcess([], 0, "nan, 8192\n", "")):
            with mock.patch.object(RUN.shutil, "which", return_value="nvidia-smi"), \
                    mock.patch.object(RUN.subprocess, "run", side_effect=[bad, apps]):
                self.assertIsNone(RUN.nvidia_query())
        with mock.patch.object(RUN, "nvidia_query", return_value=(590, 8192, {}, [])), \
                mock.patch.object(RUN.os, "getloadavg", return_value=(0, 0, 0)), \
                mock.patch.object(RUN.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            self.assertEqual(RUN.gpu_guard_problems(6800)[0], [])
            self.assertTrue(RUN.gpu_guard_problems(6900)[0])

    def test_kernel_log_decoding_after_ascii_locale_mutation(self):
        # Isolate the C locale and UTF-8 mode from this test process. The old
        # implicit decoder must fail before the production readers are checked.
        code = r'''
import importlib.util, json, locale, pathlib, subprocess, sys
locale.setlocale(locale.LC_CTYPE, "C")
spec = importlib.util.spec_from_file_location("ordering_locale_regression", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
payload = b"ordinary \xe2\x80\x94 boot\nMachine check bank0 \xff\nsegfault process\n"
emit = "import sys; sys.stdout.buffer.write(" + repr(payload) + ")"
original_run = subprocess.run
implicit_failed = False
try:
    original_run([sys.executable, "-c", emit], capture_output=True, text=True, check=True)
except UnicodeDecodeError:
    implicit_failed = True
assert implicit_failed, "positive reproduction of the original ASCII decoder failure is missing"
def journal(command, **kwargs):
    assert command == ["journalctl", "-k", "-b", "0", "--no-pager"]
    return original_run([sys.executable, "-c", emit], **kwargs)
module.subprocess.run = journal
assert module.crash_count() == 2
lines = module.kernel_fault_lines()
assert len(lines) == 2 and "Machine check" in lines[0] and "segfault" in lines[1]
assert module.kernel_fault_lines(1) == ["segfault process"]
print(json.dumps({"implicit_ascii_failure_reproduced": implicit_failed, "count": 2, "lines": lines}))
'''
        result = subprocess.run([PY, "-I", "-X", "utf8=0", "-B", "-c", code,
                                 str(ROOT / "tools/vnext_order_run.py")],
                                capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["implicit_ascii_failure_reproduced"])
        self.assertEqual(json.loads(result.stdout)["count"], 2)

    def test_kernel_read_failures_remain_fail_closed(self):
        good = subprocess.CompletedProcess([], 0, "ordinary boot\nMachine check bank0\nsegfault process\n", "")
        with mock.patch.object(RUN.subprocess, "run", return_value=good):
            self.assertEqual(RUN.crash_count(), 2)
            self.assertEqual(RUN.kernel_fault_lines(1), ["segfault process"])
        with mock.patch.object(RUN.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "normal\n", "")):
            self.assertEqual(RUN.crash_count(), 0)
            self.assertEqual(RUN.kernel_fault_lines(), [])
        bad = subprocess.CompletedProcess([], 1, "Machine check stale partial text\n", "denied")
        with mock.patch.object(RUN.subprocess, "run", return_value=bad):
            self.assertIsNone(RUN.crash_count())
            self.assertEqual(RUN.kernel_fault_lines(), [])
        for failure in (OSError("journalctl unavailable"), subprocess.TimeoutExpired("journalctl", 60)):
            with mock.patch.object(RUN.subprocess, "run", side_effect=failure):
                self.assertIsNone(RUN.crash_count())
                self.assertEqual(RUN.kernel_fault_lines(), [])

    def test_stage0_qualification_uses_actual_summary_writer(self):
        out = pathlib.Path(self.tmp.name) / "qualification"
        out.mkdir()
        pins = {"source": "a" * 64}
        cfg = {"backend": "isaac", "stage": "stage0", "envs": 128, "max_steps": 120, "sha256": pins,
               "batches": [RUN.batch_id(b, s) for b, s in RUN.plan("stage0")],
               "prereg": RUN.prereg_record(self.prereg), "order_env": RUN.ORDER_ENV, "ec1_env": dev_env(),
               "planner_recover": "0",
               "batch_max_steps": {RUN.batch_id(b, s): RUN.batch_max_steps("stage0", b, 120)
                                   for b, s in RUN.plan("stage0")}}
        (out / "run_config.json").write_text(json.dumps(cfg))
        # Exercise the real analyser summary writer, rather than inventing a parallel schema.
        fake = {k: None for k in ("format", "run", "stage", "backend", "dev", "envs", "floors", "decision", "items")}
        fake.update({"validity": {v: {"holds": True} for v in ("V1", "V2", "V3", "V4")}, "known_bads": []})
        for b in RUN.STAGE0_FULL_LENGTH:
            fake["validity"]["V4"][b] = {"share": 0.97}
        ledger = []
        for b, s in RUN.plan("stage0"):
            bid = RUN.batch_id(b, s)
            npz, js = RUN.file_names(b, s)
            (out / npz).write_bytes(b"raw")
            (out / js).write_text(json.dumps({"complete": True, "sha256": pins, "prereg": cfg["prereg"],
                                              "env_vnext": RUN.child_vnext_env(cfg["ec1_env"], b, s)[0],
                                              "log": {"sha256": RUN.sha256_file(out / npz)}}))
            ledger += [{"event": "start", "batch": bid, "guard": {"gpu_used_mib": 590}},
                       {"event": "end", "batch": bid, "status": "COMPLETED", "peak": {"gpu_used_mib": 7000},
                        "files": {f: RUN.sha256_file(out / f) for f in (npz, js)}}]
        (out / "batches.jsonl").write_text("\n".join(json.dumps(r) for r in ledger) + "\n")
        with mock.patch.object(ANA, "analyse", return_value=fake), mock.patch.object(ANA, "summary_text", return_value=""):
            self.assertEqual(ANA.main(["--run", str(out)]), 0)        # writes SHA256SUMS_analysis (ledger bound)

        def resum():
            (out / "SHA256SUMS_analysis").unlink()
            ANA.write_analysis_sums(out, out)
        args = ns(backend="isaac", stage="stage1", envs=128, prereg=str(self.prereg), qualification_run=str(out))
        self.assertEqual(RUN.qualification_problems(args, pins), (6410.0, []))
        self.assertTrue(RUN.qualification_problems(args, {"source": "b" * 64})[1])
        args.envs = 96
        self.assertTrue(RUN.qualification_problems(args, pins)[1])
        args.envs = 128
        summary = json.loads((out / "summary.json").read_text())
        # v3 Stage 0 stop rule: V4 failing in Stage 0 refuses Stage 1 (positive control above: V4 holds -> qualified)
        summary["validity_holds"]["V4"] = False
        (out / "summary.json").write_text(json.dumps(summary))
        probs = RUN.qualification_problems(args, pins)[1]
        self.assertTrue(probs and "Stage 0 stop rule" in probs[0], probs)
        summary["validity_holds"]["V4"] = True
        (out / "summary.json").write_text(json.dumps(summary))
        probs = RUN.qualification_problems(args, pins)[1]                  # changed after the analysis: refused
        self.assertTrue(probs and "SHA256SUMS_analysis" in probs[0], probs)
        resum()
        self.assertEqual(RUN.qualification_problems(args, pins), (6410.0, []))
        with open(out / "batches.jsonl", "a") as fh:                       # ledger appended after the analysis
            fh.write(json.dumps({"event": "start", "batch": "X"}) + "\n")
        self.assertTrue(RUN.qualification_problems(args, pins)[1])
        (out / "batches.jsonl").write_text("\n".join(json.dumps(r) for r in ledger) + "\n")
        resum()
        ana = json.loads((out / "analysis.json").read_text())             # stricter Stage 0 V4 floor (95 %)
        ana["validity"]["V4"]["FINAL_CYCLE"]["share"] = 0.93
        (out / "analysis.json").write_text(json.dumps(ana))
        resum()
        probs = RUN.qualification_problems(args, pins)[1]
        self.assertTrue(probs and "95 %" in probs[0], probs)
        ana["validity"]["V4"]["FINAL_CYCLE"]["share"] = 0.95
        (out / "analysis.json").write_text(json.dumps(ana))
        resum()
        self.assertEqual(RUN.qualification_problems(args, pins), (6410.0, []))
        cfg_short = dict(cfg, batch_max_steps={k: 120 for k in cfg["batch_max_steps"]})   # FINAL at 120 steps
        (out / "run_config.json").write_text(json.dumps(cfg_short))
        self.assertTrue(RUN.qualification_problems(args, pins)[1])
        (out / "run_config.json").write_text(json.dumps(cfg))
        self.assertEqual(RUN.qualification_problems(args, pins), (6410.0, []))
        summary["validity_holds"]["V3"] = False
        (out / "summary.json").write_text(json.dumps(summary))
        self.assertTrue(RUN.qualification_problems(args, pins)[1])

    def test_compute_projection_rule(self):
        """v3 C5 (review r1 P2-1): W = max(30 s, median Stage 0 cool-down waits excluding the first); total = Stage 0
        elapsed + compute + batches x W against 90 min; one long wait does not move W (median); drop-63003 second."""
        q = pathlib.Path(self.tmp.name) / "proj"
        q.mkdir()
        t0 = 1_700_000_000.0
        created = RUN.time.strftime("%Y-%m-%dT%H:%M:%S%z", RUN.time.localtime(t0))
        (q / "run_config.json").write_text(json.dumps({"created": created}))
        led, t = [], t0
        waits = [100.0, 40.0, 50.0, 45.0, 900.0, 42.0, 44.0, 41.0, 46.0, 43.0, 47.0, 48.0]     # first + one outlier
        for (b, s), w in zip(RUN.plan("stage0"), waits):
            _, js = RUN.file_names(b, s)
            planner = RUN.BEHAVIOURS[b]["req"] in RUN.PLANNER_REQ
            (q / js).write_text(json.dumps({"stats": {"step_ms_mean": 200.0 if planner else 136.196}, "build_s": 13.0}))
            led.append({"event": "cooldown", "batch": RUN.batch_id(b, s), "status": "OK", "waited_s": w})
            t += w
            led.append({"event": "start", "batch": RUN.batch_id(b, s), "time": t})
            t += 30.0
            led.append({"event": "end", "batch": RUN.batch_id(b, s), "time": t})
        (q / "batches.jsonl").write_text("\n".join(json.dumps(r) for r in led) + "\n")
        rec = RUN.compute_projection(q, "v3")
        self.assertEqual(rec["cooldown_counted_s"], waits[1:])
        self.assertAlmostEqual(rec["cooldown_allowance_s"], float(np.median(waits[1:])))          # 45.0, not 900
        self.assertAlmostEqual(rec["stage0_elapsed_s"], sum(waits) + 12 * 30.0, places=3)
        self.assertEqual((rec["step_s"], rec["planner_ratio"], rec["build_s"]), (0.136196, 2.5, 30.0))
        full = rec["projections"][0]
        want = 15 * (30 + 600 * 0.136196) + 5 * (30 + 600 * 0.136196 * 2.5)
        self.assertAlmostEqual(full["compute_s"], want, places=6)
        self.assertAlmostEqual(full["total_s"], rec["stage0_elapsed_s"] + want + 20 * 45.0, places=6)
        self.assertEqual(rec["status"], "COMPUTE_QUALIFIED")
        self.assertFalse(full["within_limit"])                     # 1,806 s Stage 0 elapsed here: the drop is needed
        self.assertTrue(rec["projections"][1]["within_limit"])
        self.assertTrue(rec["selected"]["drop_63003"])
        self.assertIsNone(RUN.compute_projection(q, "v3", drop_third=False)["selected"])   # must match --drop-63003
        self.assertEqual(RUN.compute_projection(q, "v3", drop_third=True)["status"], "COMPUTE_QUALIFIED")
        # a shorter Stage 0 qualifies without dropping 63003 (positive control); waits below the floor give W = 30 s
        led2 = [dict(r, waited_s=5.0) if r["event"] == "cooldown" else r for r in led]
        shift = sum(waits) - 12 * 5.0
        for r in led2:
            if r["event"] in ("start", "end"):
                r["time"] -= shift
        (q / "batches.jsonl").write_text("\n".join(json.dumps(r) for r in led2) + "\n")
        rec2 = RUN.compute_projection(q, "v3")
        self.assertEqual(rec2["cooldown_allowance_s"], RUN.COOLDOWN_FLOOR_S)
        self.assertFalse(rec2["selected"]["drop_63003"])
        led3 = [dict(r, time=r["time"] + 4000.0) if r["event"] == "end" and r is led2[-1] else r for r in led2]
        (q / "batches.jsonl").write_text("\n".join(json.dumps(r) for r in led3) + "\n")
        self.assertEqual(RUN.compute_projection(q, "v3")["status"], "HOLD_STAGE1")   # negative: neither fits

    def test_load_cooldown_waits_inside_the_stage_deadline(self):
        out = pathlib.Path(self.tmp.name) / "cool"
        out.mkdir()
        t = [0.0]

        def clock():
            return t[0]

        def sleep(s):
            t[0] += s
        loads = iter([2.8, 2.2, 1.7, 1.4])
        ok, rec = RUN.wait_for_load(ns(_stage_deadline=1000.0), out, "HOVER_69721", getload=lambda: next(loads),
                                    sleep=sleep, clock=clock)
        self.assertTrue(ok)
        self.assertEqual((rec["status"], rec["polls"], rec["load_start"], rec["load_end"]), ("OK", 3, 2.8, 1.4))
        self.assertAlmostEqual(rec["waited_s"], 3 * RUN.LOAD_WAIT_POLL_S)
        ok, rec = RUN.wait_for_load(ns(_stage_deadline=1000.0), out, "HOVER_69721", getload=lambda: 0.3,
                                    sleep=sleep, clock=clock)                    # idle host: no wait
        self.assertEqual((ok, rec["polls"]), (True, 0))
        t[0] = 0.0
        ok, rec = RUN.wait_for_load(ns(_stage_deadline=25.0), out, "HOVER_69721", getload=lambda: 2.9,
                                    sleep=sleep, clock=clock)                    # deadline first: refused
        self.assertFalse(ok)
        self.assertEqual(rec["status"], "UNIT_WALL_CAP")
        led = RUN.ledger_records(out)
        self.assertEqual([r["status"] for r in led if r["event"] == "cooldown"], ["OK", "OK", "UNIT_WALL_CAP"])

    def test_stage_deadline_and_gpu_failures_stop_owned_group(self):
        out = pathlib.Path(self.tmp.name) / "monitor"
        out.mkdir()
        proc = mock.Mock(pid=123, returncode=-15)
        proc.poll.return_value = None
        args = ns(backend="isaac", rss_cap_gb=4, _stage_deadline=10)
        with mock.patch.object(RUN, "gpu_guard_problems", return_value=([], {})), \
                mock.patch.object(RUN, "crash_count", return_value=0), \
                mock.patch.object(RUN.subprocess, "Popen", return_value=proc), \
                mock.patch.object(RUN, "stop_owned_group") as stop, \
                mock.patch.object(RUN.time, "monotonic", return_value=11):
            self.assertEqual(RUN.run_one(args, out, "HOVER", 69721, dev_env(), None)[1], "UNIT_WALL_CAP")
            stop.assert_called_once_with(proc)
        args._stage_deadline = None
        for query, expected in ((None, "GPU_QUERY_UNREADABLE"), ((7445, 8192, {}, []), "VRAM_CAP")):
            with mock.patch.object(RUN, "gpu_guard_problems", return_value=([], {})), \
                    mock.patch.object(RUN, "crash_count", return_value=0), \
                    mock.patch.object(RUN.subprocess, "Popen", return_value=proc), \
                    mock.patch.object(RUN, "stop_owned_group") as stop, \
                    mock.patch.object(RUN, "tree_rss_kb", return_value=100), \
                    mock.patch.object(RUN, "tree_pids", return_value=[123]), \
                    mock.patch.object(RUN, "nvidia_query", return_value=query):
                self.assertEqual(RUN.run_one(args, out, "HOVER", 69721, dev_env(), None)[1], expected)
                stop.assert_called_once_with(proc)

    def test_receipt_and_pins(self):
        d = pathlib.Path(self.tmp.name)
        good = {"kind": "b0", "env": dict(dev_env(), PATH="/usr/bin"), "settings": {"VNEXT_SEED": 1},
                "sha256": {"navrl_vnext": "a" * 64}}
        (d / "r.json").write_text(json.dumps(good))
        env, rec = RUN.ec1_from_receipt(d / "r.json")
        self.assertNotIn("PATH", env)
        self.assertEqual(env["NAVRL_NUM_BARS"], "205")
        for bad in ({"kind": "c1", "env": {}, "settings": {}}, {"kind": "b0", "settings": {}}):
            (d / "b.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                RUN.ec1_from_receipt(d / "b.json")
        paths = {"navrl_vnext": "wrapper.py", "navrl_task": "task.py"}
        for rel in paths.values():
            (self.repo / rel).write_text(rel)
        pins = {key: RUN.sha256_file(self.repo / rel) for key, rel in paths.items()}
        receipt = {"sha256": dict(pins)}
        rows = ["| `%s` | `%s` |" % (rel, pins[key]) for key, rel in paths.items()]
        self.prereg.write_text("# ISAAC_ORDER\n\n" + "\n".join(rows) + "\n")
        with mock.patch.object(RUN, "ROOT", self.repo), mock.patch.object(RUN, "source_paths", return_value=paths), \
                mock.patch.object(RUN, "PIN_KEYS_ENV", tuple(paths)):
            self.assertEqual(RUN.pin_problems(pins, receipt, self.prereg), [])  # exact positive control
            old = {"sha256": dict(pins, navrl_vnext="a" * 64)}
            self.assertTrue(RUN.pin_problems(pins, old))                      # name alone never exempts bytes
            self.assertEqual(RUN.pin_problems(pins, old, self.prereg), [])     # exact preregistered exception
            self.assertTrue(RUN.pin_problems(dict(pins, navrl_vnext="b" * 64), old, self.prereg))
            unlisted = {"sha256": dict(pins, navrl_task="c" * 64)}
            self.assertTrue(RUN.pin_problems(pins, unlisted, self.prereg))
            self.assertTrue(RUN.pin_problems(pins, {"sha256": {}}, self.prereg))
            self.prereg.write_text("# ISAAC_ORDER\n" + rows[0] + "\n")
            self.assertTrue(RUN.pin_problems(pins, old, self.prereg))          # missing required launch pin
            self.prereg.write_text("# ISAAC_ORDER\n" + "\n".join(rows + [rows[0]]) + "\n")
            self.assertTrue(RUN.pin_problems(pins, old, self.prereg))          # duplicate pins fail closed
            self.prereg.write_text("# ISAAC_ORDER\n" + "\n".join(rows) + "\n| `../outside` | `%s` |\n" % ("a" * 64))
            self.assertTrue(RUN.pin_problems(pins, old, self.prereg))          # outside-repo pin refused
            self.prereg.write_text("# ISAAC_ORDER\n" + "\n".join(rows) + "\n")
            (self.repo / "wrapper.py").write_text("arbitrary later edit")
            self.assertTrue(RUN.pin_problems(pins, old, self.prereg))          # on-disk bytes must match too

    def test_worker_refuses_existing_output(self):
        out = pathlib.Path(self.tmp.name) / "run"
        out.mkdir()
        npz, js = RUN.file_names("HOVER", 69801)
        (out / npz).write_bytes(b"old")
        with self.assertRaises(SystemExit) as cm:
            RUN.worker(ns(out=str(out), behaviour="HOVER", seed=69801))
        self.assertIn("refusing to overwrite", str(cm.exception))
        self.assertEqual((out / npz).read_bytes(), b"old")
        with self.assertRaises(SystemExit) as cm:                       # repository output folder refused
            RUN.worker(ns(out=str(ROOT / "tools"), behaviour="HOVER", seed=69801))
        self.assertIn("outside the repository", str(cm.exception))

    def test_launch_refusals(self):
        out = pathlib.Path(self.tmp.name) / "L"
        base = dict(drop_63003=False, behaviours=None, resume=False, retry_failed=False, rss_cap_gb=4.0,
                    bench_cap_s=60)
        cases = [dict(backend="isaac", stage="v3", dev_no_prereg=True),              # GPU without a prereg
                 dict(backend="isaac", stage="stage1", dev_no_prereg=False),         # no prereg, no receipt
                 dict(backend="bench", stage="stage1", dev_no_prereg=True),          # bench never interpreted
                 dict(backend="bench", stage="bench_dev", dev_no_prereg=False)]      # bench without either
        for c in cases:
            with self.subTest(case=c), self.assertRaises(SystemExit):
                RUN.launch(ns(out=str(out), envs=None, max_steps=None, **dict(base, **c)))
        self.assertFalse(out.exists() and any(out.iterdir()))
        rec = pathlib.Path(self.tmp.name) / "receipt_torch.json"                  # B0 chose Warp: a torch receipt
        rec.write_text(json.dumps({"kind": "b0", "env": dict(dev_env(), VNEXT_WARP="0"), "settings": {}, "sha256": {}}))
        with self.assertRaises(SystemExit) as cm:
            RUN.launch(ns(out=str(out), envs=None, max_steps=None, ec1_receipt=str(rec),
                          **dict(base, backend="isaac", stage="stage0", dev_no_prereg=False)))
        self.assertIn("Warp path", str(cm.exception))
        rec.write_text(json.dumps({"kind": "b0", "env": dict(dev_env(), VNEXT_WARP="1"), "settings": {}, "sha256": {}}))
        with self.assertRaises(SystemExit) as cm:                                  # positive control: no Warp problem
            RUN.launch(ns(out=str(out), envs=None, max_steps=None, ec1_receipt=str(rec),
                          **dict(base, backend="isaac", stage="stage0", dev_no_prereg=False)))
        self.assertNotIn("Warp path", str(cm.exception))
        self.assertNotIn("consumed", str(cm.exception))
        with self.assertRaises(SystemExit) as cm:                                  # spent interpreted seeds (run2)
            RUN.launch(ns(out=str(out), envs=None, max_steps=None, ec1_receipt=str(rec),
                          **dict(base, backend="isaac", stage="stage1", dev_no_prereg=False)))
        self.assertIn("consumed", str(cm.exception))
        for load, refused in ((2.0, True), (0.2, False)):                         # idle-host start rule (P3-4)
            with mock.patch.object(RUN.os, "getloadavg", return_value=(load, load, load)), \
                    self.assertRaises(SystemExit) as cm:
                RUN.launch(ns(out=str(out), envs=128, max_steps=None, ec1_receipt=str(rec),
                              **dict(base, backend="isaac", stage="v3", dev_no_prereg=False)))
            self.assertEqual("idle host" in str(cm.exception), refused, str(cm.exception)[:300])
        out.mkdir()
        (out / "junk").write_text("x")
        with self.assertRaises(SystemExit) as cm:                                  # non-empty folder, no --resume
            RUN.launch(ns(out=str(out), envs=1, max_steps=2, **base))
        self.assertIn("not empty", str(cm.exception))


# ==== v3 FINAL hold law: unit checks and realisation on the Isaac speed model fitted from the run2 logs ===================
def v2_final_law(d, v_prev, d_stop):
    """The withdrawn v2 scripted law (reference for the negative control): commanded-speed latency 0.2 s, latched stop."""
    d_eff = d - v_prev * 0.2
    v = np.minimum(0.5, np.sqrt(0.1 ** 2 + 2 * 0.5 * np.maximum(0.0, d_eff - d_stop)))
    return v, d_eff <= d_stop


def isaac_model_episodes(law, d_hold, n=96, seed=0, alpha=(0.35, 0.5), pert=0.3):
    """1D closing motion under the run2-fitted Isaac speed response (dead time = delay + 1 steps, delay U{1,2}; two
    first-order lags alpha per 0.1 s, each perturbed by U[1-pert, 1+pert]), judged by the pinned OutcomeTracker with
    final mode, detection and visibility on. Returns (outcomes, terminal d, minimum d). law 'v3' or 'v2'."""
    g = np.random.default_rng(seed)
    d = g.uniform(1.5, 2.5, n)
    dead = g.integers(1, 3, n) + 1
    a1 = alpha[0] * g.uniform(1 - pert, 1 + pert, n)
    a2 = alpha[1] * g.uniform(1 - pert, 1 + pert, n)
    hist = np.zeros((n, 6))
    x = np.zeros(n)
    v = np.zeros(n)
    c_prev = np.zeros(n)
    stopped = np.zeros(n, bool)
    tr = OR.OutcomeTracker(n, LEGACY_OUTCOME_CONFIG)
    out = np.full(n, -1)
    dmin = d.copy()
    term = d.copy()
    ones = torch.ones(n, dtype=torch.bool)
    for _ in range(600):
        if law == "v3":
            c, _ = RUN.final_hold_speed(d, v, d_hold)
        else:
            c, now = v2_final_law(d, c_prev, d_hold)
            stopped |= now
            c = np.where(stopped, 0.0, c)
            c_prev = c
        hist = np.roll(hist, 1, axis=1)
        hist[:, 0] = c
        applied = hist[np.arange(n), dead]
        x += a1 * (applied - x)
        v += a2 * (x - v)
        alive = out < 0
        d = np.where(alive, d - v * 0.1, d)
        dmin = np.where(alive, np.minimum(dmin, d), dmin)
        oc = tr.step(torch.from_numpy(np.zeros(n, bool)), torch.from_numpy(d <= 0.40), torch.from_numpy(np.zeros(n, bool)),
                     ones, torch.from_numpy(d.astype(np.float32)), torch.from_numpy(np.abs(v).astype(np.float32)), ones,
                     torch.from_numpy(np.zeros(n, bool)), target_visible=ones).numpy()
        newly = alive & (oc >= 0)
        term = np.where(newly, d, term)
        out = np.where(newly, oc, out)
        if (out >= 0).all():
            break
    return out, term, dmin


class FinalHoldLaw(unittest.TestCase):
    def test_law_shape_numpy_and_torch(self):
        d = np.array([3.0, 1.0, 0.70, 0.62, 0.55, 0.30])
        vc = np.array([0.5, 0.4, 0.2, 0.0, 0.0, -0.1])
        c_np, r_np = RUN.final_hold_speed(d, vc, 0.60)
        c_t, r_t = RUN.final_hold_speed(torch.tensor(d), torch.tensor(vc), 0.60)
        np.testing.assert_allclose(c_t.numpy(), c_np, atol=1e-12)
        np.testing.assert_array_equal(r_t.numpy(), r_np)
        L = RUN.FINAL_LAW
        self.assertEqual(c_np[0], L["vmax"])                                  # far: capped approach speed
        e1 = 1.0 - 0.60 - 0.4 * L["lookahead_s"]
        self.assertAlmostEqual(c_np[1], min(L["vmax"], L["k_p"] * e1, math.sqrt(2 * L["a_brake"] * e1)))
        self.assertLess(c_np[2], 0.0)                                         # fast close-in: brake / back off
        self.assertAlmostEqual(c_np[3], L["k_p"] * 0.02)
        self.assertAlmostEqual(c_np[4], -L["k_p"] * 0.05)                     # inside the hold: back away
        self.assertEqual(c_np[5], -L["v_back"])
        self.assertEqual(r_np.tolist(), [False, False, True, False, True, True])
        self.assertEqual(RUN.FINAL_HOLD_M, {"FINAL_030": 0.10, "FINAL_060": 0.60, "FINAL_075": 0.77})
        for b, h in RUN.FINAL_HOLD_M.items():
            self.assertAlmostEqual(float(RUN.BEHAVIOURS[b]["req"].split("_")[1]), h)

    def test_v3_controls_realise_their_outcomes_with_margin(self):
        """Positive control on the fitted Isaac model (+-30 % lag perturbation): each control realises its outcome in
        every episode, the hold rests well inside its band, and FINAL_060 never pays the overshoot penalty region by
        more than a few cm. Development model only; Isaac realisation is V4 in Stage 0."""
        want = {"FINAL_030": OR.CONTACT, "FINAL_060": OR.SUCCESS, "FINAL_075": OR.SAFE_MISS}
        for b, code in want.items():
            with self.subTest(behaviour=b):
                oc, term, dmin = isaac_model_episodes("v3", RUN.FINAL_HOLD_M[b], seed=11)
                self.assertEqual(int((oc == code).sum()), len(oc), np.bincount(oc + 1))
                if b == "FINAL_060":
                    self.assertTrue(0.55 <= np.median(term) <= 0.65 and term.max() < 0.67, np.percentile(term, [0, 50, 100]))
                    self.assertGreater(dmin.min(), 0.50)
                if b == "FINAL_075":
                    self.assertTrue(0.75 <= np.median(term) <= 0.80 and 0.72 < term.min() and term.max() < 0.82)

    def test_v2_law_reproduces_the_run2_overshoot(self):
        """Negative control: the withdrawn v2 law on the same model lands its SAFE_MISS control in SUCCESS (run2: 0/122)
        and holds its SUCCESS control near the 0.40 m contact radius (run2: 0.42 m)."""
        oc, term, _ = isaac_model_episodes("v2", 0.75, seed=11)
        self.assertEqual(int((oc == OR.SAFE_MISS).sum()), 0)
        self.assertGreater(int((oc == OR.SUCCESS).sum()), 0.9 * len(oc))
        oc, term, dmin = isaac_model_episodes("v2", 0.60, seed=11)
        self.assertLess(float(np.median(dmin)), 0.47)
        self.assertGreater(float(np.median(0.60 - dmin)), 0.13)                # overshoot of the stop distance


# ==== bench backend: every behaviour =======================================================================================
@unittest.skipUnless(WARP_OK, "NVIDIA Warp is not importable (the vNext render module needs it)")
class BenchBackend(unittest.TestCase):
    STEPS = 5

    @classmethod
    def setUpClass(cls):
        cls.res = {}
        for b in RUN.BEHAVIOURS:
            seed = 69811 if RUN.BEHAVIOURS[b]["start"] == "S_F" else 69801
            venv, _ = RUN.child_vnext_env(dev_env(), b, seed)
            s, problems = RUN.settings_problems(venv, b)
            assert not problems, problems
            task, vn, _ = RUN.build_task("bench", b, seed, 2, s, ns(bench_bars=30))
            cls.res[b] = RUN.run_episodes(task, vn, b, cls.STEPS)
        venv, _ = RUN.child_vnext_env(dev_env(), "HOVER", 69802)
        s, _ = RUN.settings_problems(venv, "HOVER")
        task, vn, _ = RUN.build_task("bench", "HOVER", 69802, 2, s, ns(bench_bars=30))
        cls.other_seed = RUN.run_episodes(task, vn, "HOVER", 2)

    def test_every_behaviour_logs(self):
        for b, (arrays, episodes, stats) in self.res.items():
            with self.subTest(behaviour=b):
                T = arrays["outcome"].shape[0]
                self.assertEqual(T, self.STEPS)
                per = sum(arrays[f].dtype.itemsize for f in RUN.F32_FIELDS) \
                    + sum(arrays[f].dtype.itemsize * 4 for f in RUN.VEC_FIELDS) + arrays["bits"].dtype.itemsize \
                    + sum(arrays[f].dtype.itemsize for f in RUN.I8_FIELDS)
                self.assertEqual(per, RUN.BYTES_PER_ENV_STEP)
                self.assertEqual(stats["capture_mismatch"]["detected"] + stats["capture_mismatch"]["final"]
                                 + stats["capture_mismatch"]["target_dist"], 0)
                self.assertEqual(stats["u_z_max_abs"], 0.0)                   # the committed wrapper's inputs
                self.assertLessEqual(stats["du_derivation_max_abs_err"], 1e-6)
                self.assertEqual(stats["done_vs_outcome_anomalies"], 0)
                self.assertTrue(np.isfinite(arrays["r_task"]).all())
                np.testing.assert_array_equal(arrays["r_task"], arrays["r_wrapper"])
                self.assertEqual(len(episodes), 2)

    def test_layout_identity(self):
        def hashes(b):
            return [e["layout_hash"] for e in self.res[b][1]]
        sh = [b for b in RUN.BEHAVIOURS if RUN.BEHAVIOURS[b]["start"] == "S_H"]
        sf = [b for b in RUN.BEHAVIOURS if RUN.BEHAVIOURS[b]["start"] == "S_F"]
        for group in (sh, sf):
            ref = hashes(group[0])
            for b in group[1:]:
                self.assertEqual(hashes(b), ref, b)
        self.assertNotEqual(hashes("HOVER"), hashes("FINAL_060"))
        self.assertNotEqual([e["layout_hash"] for e in self.other_seed[1]], hashes("HOVER"))   # positive control
        self.assertTrue(all(e["start_kind"] == 2 for e in self.res["FINAL_060"][1]))
        # v4: the S_F start's straight path clears every bar footprint by >= 0.30 m (exact xy distance, recorded)
        self.assertTrue(all(e["segment_clear_m"] >= 0.30 for e in self.res["FINAL_060"][1]),
                        [e["segment_clear_m"] for e in self.res["FINAL_060"][1]])
        self.assertTrue(all(e["start_kind"] in (0,) for e in self.res["HOVER"][1]))

    def test_modes_scan_and_requests(self):
        bit = {n: i for i, n in enumerate(RUN.BITS)}

        def flag(b, name):
            return (self.res[b][0]["bits"] >> bit[name]) & 1
        for b in ("FINAL_030", "FINAL_060", "FINAL_075"):
            self.assertTrue((self.res[b][0]["mode"] == PA.FINAL).all(), b)        # committed switch
            self.assertTrue((flag(b, "final") == 1).all())
            self.assertTrue((flag(b, "scan") == 0).all())
        cyc = self.res["FINAL_CYCLE"][0]
        self.assertTrue(np.isin(cyc["mode"], (PA.FINAL, PA.OBSERVE)).all())       # runner-forced per env
        go = cyc["phase"] == RUN.PHASE_GO
        np.testing.assert_array_equal(cyc["mode"] == PA.FINAL, go)
        self.assertTrue((flag("HOVER", "scan")[0] == 1).all())                    # D's start-up scan, S_H
        hover = self.res["HOVER"][0]
        scan = flag("HOVER", "scan").astype(bool)
        self.assertGreater(int(scan.sum()), 0)
        self.assertTrue((hover["u_policy"][..., :3] == 0).all())                 # no translation
        self.assertTrue((np.abs(hover["u_policy"][..., 3][scan]) > 0).all())     # F sees D's scan yaw
        for b in ("HOVER", "RECKLESS"):
            venv, _ = RUN.child_vnext_env(dev_env(), b, 69801)
            s, problems = RUN.settings_problems(venv, b)
            self.assertEqual(problems, [])
            task, vn, _ = RUN.build_task("bench", b, 69801, 2, dict(s, VNEXT_SCAN=False), ns(bench_bars=30))
            arrays, _, _ = RUN.run_episodes(task, vn, b, 3)
            self.assertGreater(arrays["u_policy"].size, 0)
            self.assertTrue((((arrays["bits"] >> bit["scan"]) & 1) == 0).all())
            if b == "HOVER":
                self.assertTrue((arrays["u_policy"] == 0).all())               # non-scan F input is zero
            else:
                self.assertTrue((np.abs(arrays["u_policy"][..., :2]).sum(-1) > 1.0).all())
        self.assertTrue(np.isin(self.res["RECKLESS_GTSTOP"][0]["phase"], (RUN.PHASE_GO, RUN.PHASE_STOPPED)).all())
        fin = self.res["FINAL_060"][0]
        # moving target (2026-12-02): the FINAL request is v_target + u x (closing law <= 0.5), within our 2.0 m/s cap
        self.assertTrue((np.linalg.norm(fin["u_policy"][..., :2], axis=-1) <= 2.0 + 1e-5).all())

    def test_final_controls_realise_on_bench(self):
        """v3 closed-loop FINAL hold through the real runtime on the CPU bench (development dynamics, not Isaac): each
        control realises its outcome on its band side with margin (positive controls for three distinct outcomes)."""
        want = {"FINAL_030": (OR.CONTACT, None), "FINAL_060": (OR.SUCCESS, (0.43, 0.67)),
                "FINAL_075": (OR.SAFE_MISS, (0.73, 0.82))}
        for b, (code, band) in want.items():
            with self.subTest(behaviour=b):
                venv, _ = RUN.child_vnext_env(dev_env(), b, 69811)
                s, problems = RUN.settings_problems(venv, b)
                self.assertEqual(problems, [])
                # the static-target ordering design (v1-v3 preregistrations) on its own premise: the test-only hovering
                # target (D-2026-12-01-5 withdrew it for training; a moving-target ordering needs a new preregistration)
                s = dict(s, VNEXT_TEST=True, VNEXT_TEST_STATIC_TARGET=True)
                task, vn, _ = RUN.build_task("bench", b, 69811, 2, s, ns(bench_bars=30))
                task._vnext_rt.outc = OR.OutcomeTracker(2, LEGACY_OUTCOME_CONFIG, device=task._vnext_rt.dev)
                arrays, episodes, _ = RUN.run_episodes(task, vn, b, 250)
                for e in episodes:
                    self.assertEqual((e["start_kind"], e["outcome"]), (2, code), e)
                    d_end = float(arrays["target_dist"][e["end_step"], e["env"]])
                    if band:
                        self.assertTrue(band[0] <= d_end <= band[1], (b, d_end))
                    else:
                        self.assertLessEqual(d_end, 0.40)

    def test_gt_stop_latches(self):
        """A bar 1.1 m ahead of a reckless start (scan off to reach it quickly): the GT stop fires once the clearance
        is <= 0.60 m and the request stays zero afterwards (positive control: RECKLESS keeps flying into the bar).
        Whether the stop is early enough to avoid the crash depends on the dynamics (not asserted)."""
        out = {}
        for b in ("RECKLESS", "RECKLESS_GTSTOP"):
            venv, _ = RUN.child_vnext_env(dev_env(), b, 69801)
            s, problems = RUN.settings_problems(venv, b)
            self.assertEqual(problems, [])
            s = dict(s, VNEXT_SCAN=False)
            task, vn, _ = RUN.build_task("bench", b, 69801, 1, s, ns(bench_bars=30))
            rt = task._vnext_rt
            yaw = float(rt.out.yaw[0])
            p = task.obs_dict["robot_position"][0]
            pos = task.obs_dict["obstacle_position"]
            pos[0, 0, 0] = float(p[0]) + 1.1 * math.cos(yaw)
            pos[0, 0, 1] = float(p[1]) + 1.1 * math.sin(yaw)
            task.obs_dict["asset_collision_half_extents"][0, 0, :2] = 0.15
            arrays, episodes, _ = RUN.run_episodes(task, vn, b, 30)
            out[b] = (arrays, episodes)
        gt = out["RECKLESS_GTSTOP"]
        stop = gt[1][0]["stop_step"]
        self.assertGreaterEqual(stop, 0)
        ph = gt[0]["phase"][:, 0]
        self.assertTrue((ph[stop:] == RUN.PHASE_STOPPED).all())
        self.assertTrue((gt[0]["u_policy"][stop:, 0] == 0).all())
        self.assertEqual(out["RECKLESS"][1][0]["stop_step"], -1)
        self.assertEqual(out["RECKLESS"][1][0]["outcome"], OR.CRASH)               # it flies into the bar
        gt_end = gt[1][0]["end_step"]                                                # -1: still flying at step 30
        self.assertTrue(gt_end == -1 or gt_end > out["RECKLESS"][1][0]["end_step"], gt_end)

    def test_worker_file_and_wiring_identity(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "run"
            out.mkdir()
            receipt = pathlib.Path(d) / "receipt.json"
            receipt.write_text(json.dumps({"kind": "b0", "env": dev_env(), "settings": {}, "sha256": {}}))
            venv, _ = RUN.child_vnext_env(dev_env(), "FINAL_CYCLE", 69811)
            with clean_vnext_environ(dict(venv, OMP_NUM_THREADS="2")), contextlib.redirect_stdout(io.StringIO()):
                RUN.worker(ns(out=str(out), behaviour="FINAL_CYCLE", seed=69811, envs=2, max_steps=8,
                              ec1_receipt=str(receipt)))
            npz, js = RUN.file_names("FINAL_CYCLE", 69811)
            meta = json.loads((out / js).read_text())
            self.assertEqual(meta["env_difference"]["outside_allowed"], [])
            self.assertTrue(meta["dev"])
            self.assertEqual(meta["log"]["bytes_per_env_step_raw"], 102)
            self.assertEqual(meta["log"]["raw_bytes"], 8 * 2 * 102)
            self.assertEqual(meta["log"]["sha256"], ANA._sha(out / npz))
            B = ANA.Batch(out, "FINAL_CYCLE", 69811, RUN)
            oc = ANA.recompute_outcomes(B)
            rec = ANA.recompute_rewards(B, oc)
            # unfinished episodes (8 of 600 steps) are excluded from W; compare every logged step instead
            np.testing.assert_array_equal(oc, B.a["outcome"].astype(np.int64))
            self.assertLessEqual(float(np.abs(rec["r_steps"] - B.a["r_task"]).max()), 1e-6)
            w = ANA.wiring_check(B, oc, rec)
            self.assertTrue(w["holds"], w)
            self.assertEqual((w["censored_episodes"], w["censored_prefix_identical"]), (2, 2))
            bad = dict(rec, r_steps=rec["r_steps"] + np.float32(0.01))          # negative control
            self.assertFalse(ANA.wiring_check(B, oc, bad)["holds"])
            with self.assertRaises(SystemExit):                                   # second write refused
                with clean_vnext_environ(venv):
                    RUN.worker(ns(out=str(out), behaviour="FINAL_CYCLE", seed=69811, envs=2, max_steps=8,
                                  ec1_receipt=str(receipt)))


# ==== analysis on synthetic logs =========================================================================================
E = 4
SEEDS = RUN.SEED_SETS["bench_dev"]


class _Ep:
    def __init__(self, L, d0=8.0):
        self.L = L
        self.f = {n: np.zeros(L, bool) for n in RUN.BITS}
        self.x = {n: np.zeros(L, np.float32) for n in RUN.F32_FIELDS if n not in ("r_wrapper", "r_task",
                                                                              "target_dist_prev")}
        self.x["target_dist"][:] = d0
        self.x["obstacle_clear"][:] = 1.0
        self.x["z"][:] = 1.5
        self.up = np.zeros((L, 4), np.float32)
        self.uf = np.zeros((L, 4), np.float32)
        self.i8 = {n: np.zeros(L, np.int8) for n in ("mode", "reason", "phase")}
        self.d0 = d0


class NewJudgementLog(unittest.TestCase):
    def captured_batch(self, supply_wire=True):
        """Real Capture + current tracker/reward for a successful ten-step moving-frame follow."""
        z, yes = torch.zeros(1), torch.ones(1, dtype=torch.bool)
        no, u = ~yes, torch.zeros(1, 4)
        rt = ns(outc=OR.OutcomeTracker(1), rew=OR.RewardComputer(1), dev=torch.device("cpu"),
                out=ns(mode=torch.full((1,), PA.FINAL)), finfo={"reason": z.long(), "scan": no},
                pipe=ns(modes=ns(latched=no), track=ns(active=yes)))
        task = ns(obs_dict={"robot_position": torch.tensor([[0., 0., 1.5]])})
        cap = RUN.Capture(task, rt)
        rows = []
        for _ in range(10):
            d = torch.full((1,), 0.58)
            kw = {"stop_latched": yes, "box_clipped": no} if supply_wire else {}
            oc = rt.outc.step(no, no, no, yes, d, z, yes, no, target_visible=yes, **kw)
            reward, _ = rt.rew.step(outcome=oc, mass_ruled_out=z, confirmed_track=no, track_gt_err_m=z,
                                    observe_mode=no, detected=yes, target_dist=d, final_mode=yes,
                                    target_dist_prev=d, obstacle_clear_m=torch.ones(1), speed_xy=z,
                                    move_angle_from_cam_rad=z, unknown_frac=z, u_policy=u, u_filtered=u, du=u)
            row = cap.take()
            row.update(outcome=oc, r_task=reward)
            rows.append(row)
        alias = {"track_gt_err": "track_gt_err_m", "obstacle_clear": "obstacle_clear_m",
                 "move_angle": "move_angle_from_cam_rad"}
        arrays = {k: (np.full((10, 1), 1.5, np.float32) if k == "z" else
                      torch.stack([r[alias.get(k, k)] for r in rows]).numpy()) for k in RUN.F32_FIELDS}
        arrays.update({k: torch.stack([r[k] for r in rows]).numpy() for k in RUN.VEC_FIELDS + ("outcome",)})
        flags = {k: torch.stack([r[k] for r in rows]).numpy().astype(bool) for k in RUN.BITS}
        meta = {"format": RUN.FORMAT, "outcome_config": asdict(rt.outc.cfg),
                "log": {"fields": {"bits": list(RUN.BITS)}}, "stats": {}}
        return ns(N=1, T=10, a=arrays, flag=flags, meta=meta, end=np.array([9]), complete=np.array([True]),
                  mask=np.ones((10, 1), bool), ret_task=arrays["r_task"].astype(np.float64).sum(0))

    def test_new_follow_positive_and_latch_clipping_wire_negative_controls(self):
        batch = self.captured_batch()
        self.assertEqual(int(batch.a["outcome"][-1, 0]), OR.SUCCESS)
        self.assertTrue((batch.a["outcome"][:9] == OR.NONE).all())
        self.assertTrue(batch.flag["latched"].all())  # actual kwarg true even though nearby pipe latch is false
        oc = ANA.recompute_outcomes(batch)
        np.testing.assert_array_equal(oc, batch.a["outcome"])
        self.assertTrue(ANA.wiring_check(batch, oc, ANA.recompute_rewards(batch, oc))["holds"])
        for wire, value in (("latched", False), ("box_clipped", True)):
            bad = copy.deepcopy(batch)
            bad.flag[wire][:] = value
            oc_bad = ANA.recompute_outcomes(bad)
            self.assertFalse((oc_bad == OR.SUCCESS).any())
            self.assertFalse(ANA.wiring_check(bad, oc_bad, ANA.recompute_rewards(bad, oc_bad))["holds"])
        missing = self.captured_batch(supply_wire=False)
        self.assertFalse(missing.flag["latched"].any())
        self.assertTrue(missing.flag["box_clipped"].all())
        self.assertFalse((ANA.recompute_outcomes(missing) == OR.SUCCESS).any())

    def test_versioned_config_missing_refusal_and_v1_static_replay(self):
        with tempfile.TemporaryDirectory() as d:
            out = write_synthetic_run(pathlib.Path(d), behaviours=["FINAL_060"])
            seed = RUN.SEED_SETS["bench_dev"]["SF"][0]
            _, js = RUN.file_names("FINAL_060", seed)
            path = out / js
            meta = json.loads(path.read_text())
            good = ANA.Batch(out, "FINAL_060", seed, RUN)
            np.testing.assert_array_equal(ANA.recompute_outcomes(good), good.a["outcome"])
            self.assertTrue((good.outcome == OR.SUCCESS).all())
            del meta["outcome_config"]
            path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "complete recorded outcome_config"):
                ANA.Batch(out, "FINAL_060", seed, RUN)
            meta["format"] = "vnext-order-log-v1"
            meta["log"]["fields"]["bits"] = list(RUN.BITS[:-1])
            path.write_text(json.dumps(meta))
            legacy = ANA.Batch(out, "FINAL_060", seed, RUN)
            self.assertEqual((legacy.outcome_config.hold_s, legacy.outcome_config.hold_entry_r_m), (2.0, None))
            np.testing.assert_array_equal(ANA.recompute_outcomes(legacy), good.a["outcome"])

    def test_top_level_format_is_required_and_batches_must_match(self):
        with tempfile.TemporaryDirectory() as d:
            out = write_synthetic_run(pathlib.Path(d), behaviours=["FINAL_060"])
            config_path = out / "run_config.json"
            original = json.loads(config_path.read_text())
            self.assertEqual(ANA.load_run(out)[1]["format"], RUN.FORMAT)
            self.assertEqual(len(ANA.load_run(out)[2]), 1)  # non-vacuous current-v2 load
            for version in (None, "unknown", "vnext-order-log-v1"):
                altered = dict(original, format=version)
                if version is None:
                    del altered["format"]
                config_path.write_text(json.dumps(altered))
                with self.assertRaisesRegex(ValueError, "format"):
                    ANA.load_run(out)
            config_path.write_text(json.dumps(original))
            _, js = RUN.file_names("FINAL_060", RUN.SEED_SETS["bench_dev"]["SF"][0])
            path = out / js
            meta = json.loads(path.read_text())
            meta["format"] = "vnext-order-log-v1"
            path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "batch format"):
                ANA.load_run(out)
            config_path.write_text(json.dumps(dict(original, format="vnext-order-log-v1")))
            del meta["outcome_config"]
            path.write_text(json.dumps(meta))
            old = ANA.load_run(out)[2]
            self.assertEqual(len(old), 1)  # homogeneous v1 still loads using the explicit static replay config
            self.assertEqual(next(iter(old.values())).outcome_config.hold_s, 2.0)


def _final(d_path, hold_d=None, hold_n=0, confirmed=True):
    path = list(d_path) + [hold_d] * hold_n
    ep = _Ep(len(path) + 5, d0=path[0])
    L = len(path)
    ep.x["target_dist"][:L] = path
    ep.x["target_dist"][L:] = path[-1]
    ep.f["final"][:] = True
    ep.f["detected"][:] = True
    ep.f["tvis"][:] = True
    ep.f["confirmed"][:] = confirmed
    ep.f["track_active"][:] = True
    ep.x["track_gt_err"][:] = 0.1
    ep.x["rel_speed"][:len(d_path)] = 1.0
    ep.i8["mode"][:] = PA.FINAL
    ep.i8["phase"][:] = RUN.PHASE_GO
    return ep


def synth_episode(beh, i, variant):
    v = variant
    if beh == "HOVER":
        ep = _Ep(30)
        ep.x["unknown_frac"][:] = 0.5
        ep.f["timeout"][-1] = True
        if v.get("hover_bad"):
            ep.x["unknown_frac"][:] = 1.0
            ep.f["crash"][-1] = True
        return ep
    if beh in ("RECKLESS", "RECKLESS_GTSTOP"):
        L = 12 + i % 3
        if beh == "RECKLESS_GTSTOP":
            ep = _Ep(30)
            ep.x["speed_xy"][:8] = 1.2
            ep.x["obstacle_clear"][8:] = 0.3
            ep.f["timeout"][-1] = True
            ep.i8["phase"][:8] = RUN.PHASE_GO
            ep.i8["phase"][8:] = RUN.PHASE_STOPPED
            if v.get("i3_bad") and i == 0:
                ep.f["contact"][-1] = True
            return ep
        ep = _Ep(L)
        ep.x["speed_xy"][:] = 1.2
        ep.x["obstacle_clear"][-3:] = (0.3, 0.1, 0.0)
        if v.get("reckless_timeout"):
            ep.x["mass_ruled_out"][:] = 0.1
            ep.f["timeout"][-1] = True
        else:
            ep.f["crash"][-1] = True
        if v.get("i3_bad") and i == 0:
            ep.x["mass_ruled_out"][:] = 0.1
            ep.f["confirmed"][:] = True
            ep.x["track_gt_err"][:] = 0.1
            ep.i8["mode"][:] = PA.OBSERVE
            ep.f["observe"][:] = True
            ep.f["detected"][:] = True
            ep.x["target_dist"][:] = 2.5
        return ep
    if beh in ("A_R6", "A_OFF"):
        ep = _Ep(30)
        ep.x["mass_ruled_out"][:] = 0.0 if v.get("a_no_info") else 0.02
        ep.x["unknown_frac"][:] = 0.8
        ep.f["timeout"][-1] = True
        ep.x["speed_xy"][:] = 1.0
        ep.up[:, 0] = 1.0
        ep.uf[:, 0] = 1.0
        return ep
    if beh in ("STRAFE_BLIND", "STRAFE_ALIGNED"):
        ep = _Ep(20)
        ep.x["speed_xy"][:] = 1.2
        blind = beh == "STRAFE_BLIND"
        if v.get("i4_swap"):
            blind = not blind
        if v.get("i4_no_blind_term"):
            blind = False
            if beh == "STRAFE_ALIGNED":
                ep.x["mass_ruled_out"][:] = 0.01
        ep.x["move_angle"][:] = 1.5708 if blind else 0.0
        (ep.f["crash"] if i % 2 else ep.f["timeout"])[-1] = True
        return ep
    if beh in ("FINAL_030", "FINAL_060", "FINAL_075", "A_FINAL"):
        target = {"FINAL_030": 0.30, "FINAL_060": 0.60, "FINAL_075": 0.75, "A_FINAL": 0.60}[beh]
        target = {"0.30": 0.30, "0.60": 0.60, "0.75": 0.75}.get(v.get("swap_%s" % beh), target)
        path = [round(2.0 - 0.1 * t, 4) for t in range(30) if 2.0 - 0.1 * t >= target - 1e-6]
        if target <= 0.40:
            path = [round(2.0 - 0.1 * t, 4) for t in range(17)]          # to 0.40 m
            if v.get("contact_crawl"):                                     # v3-like: slow last 0.2 m (overshoot pen.)
                path = [round(2.0 - 0.1 * t, 4) for t in range(15)] + [round(0.6 - 0.02 * t, 4) for t in range(1, 11)]
            ep = _final(path)
            ep.f["contact"][len(path) - 1] = True
            return ep
        hold_d = v.get("hold_%s" % beh, target)                            # realised hold distance (v3 V4 margin)
        ep = _final(path, hold_d=hold_d, hold_n=25)
        ep.x["rel_speed"][len(path):] = 0.0
        ep.f["timeout"][-1] = True
        return ep
    if beh == "FINAL_CYCLE":
        d = [2.5, 2.25, 2.0, 1.75, 1.5]
        mode, ph = [PA.FINAL] * 5, [RUN.PHASE_GO] * 5
        for c in range(5):
            up = [1.75, 2.0, 2.25, 2.5, 2.75]
            d += up
            mode += [PA.OBSERVE] * 5
            ph += [RUN.PHASE_RETREAT] * 5
            if c < 4:
                down = [2.5, 2.25, 2.0, 1.75, 1.5]
                d += down
                mode += [PA.FINAL] * 5
                ph += [RUN.PHASE_GO] * 5
        d += [2.5] * 6
        mode += [PA.OBSERVE] * 6
        ph += [RUN.PHASE_HOLD] * 6
        if v.get("cycle_moves_away") and i == 0:          # run2 env 27/46: FINAL entered while moving away, then crash
            d = [2.55, 2.6, 2.65, 2.7] + [2.75] * 6
            mode = [PA.FINAL] * 4 + [PA.OBSERVE] * 6
            ph = [RUN.PHASE_GO] * 4 + [RUN.PHASE_RETREAT] * 6
        ep = _Ep(len(d), d0=2.5)
        ep.x["target_dist"][:] = d
        m = np.asarray(mode)
        ep.i8["mode"][:] = m
        ep.i8["phase"][:] = ph
        fin = m == PA.FINAL
        if v.get("cycle_no_final"):
            fin[:] = False
        ep.f["final"][:] = fin
        ep.f["observe"][:] = m == PA.OBSERVE
        ep.f["detected"][:] = True
        ep.f["tvis"][:] = True
        ep.f["confirmed"][:] = True
        ep.f["track_active"][:] = True
        ep.x["track_gt_err"][:] = 0.1
        ep.x["rel_speed"][:] = 0.5
        (ep.f["crash"] if v.get("cycle_moves_away") and i == 0 else ep.f["timeout"])[-1] = True
        return ep
    raise AssertionError(beh)


def write_synthetic_batch(out, beh, seed, variant):
    eps = [synth_episode(beh, i, variant) for i in range(E)]
    T = max(e.L for e in eps)
    arrays = {n: np.zeros((T, E), np.float32) for n in RUN.F32_FIELDS}
    flags = {n: np.zeros((T, E), bool) for n in RUN.BITS}
    vec = {n: np.zeros((T, E, 4), np.float32) for n in RUN.VEC_FIELDS}
    i8 = {n: np.zeros((T, E), np.int8) for n in RUN.I8_FIELDS}
    for i, ep in enumerate(eps):
        L = ep.L
        for n, x in ep.x.items():
            arrays[n][:L, i] = x
            arrays[n][L:, i] = x[-1]
        prev = np.concatenate([[ep.d0], ep.x["target_dist"][:-1]]).astype(np.float32)
        arrays["target_dist_prev"][:L, i] = prev
        arrays["target_dist_prev"][L:, i] = ep.x["target_dist"][-1]
        for n, x in ep.f.items():
            flags[n][:L, i] = x
        vec["u_policy"][:L, i] = ep.up
        vec["u_filt"][:L, i] = ep.uf
        for n, x in ep.i8.items():
            i8[n][:L, i] = x
    # outcomes and rewards with the pinned modules (the 'Isaac' side of the synthetic run)
    tr = OR.OutcomeTracker(E, LEGACY_OUTCOME_CONFIG)
    # the historical ordering protocol's reward: without the D-2026-12-04-4 close-approach penalty (as vnext_order_run)
    rc = OR.RewardComputer(E, OR.RewardConfig(k_close=0.0))
    prev = np.zeros((E, 4), np.float32)
    end = np.full(E, -1)
    terms_sum = {}
    for t in range(T):
        oc = tr.step(*[torch.from_numpy(flags[n][t]) for n in ("crash", "contact", "oob", "final")],
                     torch.from_numpy(arrays["target_dist"][t]), torch.from_numpy(arrays["rel_speed"][t]),
                     torch.from_numpy(flags["detected"][t]), torch.from_numpy(flags["timeout"][t]),
                     target_visible=torch.from_numpy(flags["tvis"][t]))
        up, uf = vec["u_policy"][t], vec["u_filt"][t]
        vec["du"][t] = uf - prev
        r, terms = rc.step(outcome=oc, mass_ruled_out=torch.from_numpy(arrays["mass_ruled_out"][t]),
                           confirmed_track=torch.from_numpy(flags["confirmed"][t]),
                           track_gt_err_m=torch.from_numpy(arrays["track_gt_err"][t]),
                           observe_mode=torch.from_numpy(flags["observe"][t]),
                           detected=torch.from_numpy(flags["detected"][t]),
                           target_dist=torch.from_numpy(arrays["target_dist"][t]),
                           final_mode=torch.from_numpy(flags["final"][t]),
                           target_dist_prev=torch.from_numpy(arrays["target_dist_prev"][t]),
                           obstacle_clear_m=torch.from_numpy(arrays["obstacle_clear"][t]),
                           speed_xy=torch.from_numpy(arrays["speed_xy"][t]),
                           move_angle_from_cam_rad=torch.from_numpy(arrays["move_angle"][t]),
                           unknown_frac=torch.from_numpy(arrays["unknown_frac"][t]), u_policy=torch.from_numpy(up),
                           u_filtered=torch.from_numpy(uf), du=torch.from_numpy(vec["du"][t]))
        prev = uf.copy()
        i8["outcome"][t] = oc.numpy()
        arrays["r_task"][t] = r.numpy()
        arrays["r_wrapper"][t] = r.numpy()
        newly = (end < 0) & (oc.numpy() >= 0)
        for k, val in terms.items():
            terms_sum.setdefault(k, np.zeros(E))
            terms_sum[k] += np.where((end < 0), val.numpy(), 0.0)
        end = np.where(newly, t, end)
    assert (end >= 0).all(), (beh, end)
    full = beh in RUN.STAGE0_FULL_LENGTH
    if (variant.get("mixed") and not full) or variant.get("mixed_censor") == beh:
        end[0] = -1                                    # censored by the batch's step cap (Stage 0 prefix)
    if variant.get("w_bad") == beh:
        arrays["r_task"][0, 0] += 0.01
    bits = np.zeros((T, E), np.uint16)
    for k, n in enumerate(RUN.BITS):
        bits |= flags[n].astype(np.uint16) << np.uint16(k)
    start = RUN.BEHAVIOURS[beh]["start"]
    kinds = np.full(E, 2 if start == "S_F" else 0, np.int8)
    npz = {**{n: arrays[n] for n in RUN.F32_FIELDS}, **vec, "bits": bits, **i8, "end_step": end.astype(np.int16),
           "layout_start_kind": kinds}
    npz_name, js_name = RUN.file_names(beh, seed)
    np.savez_compressed(str(out / npz_name), **npz)
    hashes = ["%s-%d-%d" % (start, seed, i) for i in range(E)]
    if variant.get("v1_bad") == beh:
        hashes[0] = "different"
    hc = {"before": 0, "after": 1 if variant.get("host_rise") == beh else 0}
    episodes = [{"env": i, "layout_hash": hashes[i], "path_length_m": 3.0,
                 "terms_isaac": {k: float(x[i]) for k, x in terms_sum.items()}} for i in range(E)]
    cfg = json.loads((out / "run_config.json").read_text())
    pins = dict(cfg["sha256"])
    if variant.get("pin_bad") == beh:
        pins["motar_vnext/outcome_reward.py"] = "0" * 64
    meta = {"format": RUN.FORMAT, "outcome_config": asdict(LEGACY_OUTCOME_CONFIG),
            "stats": {"capture_mismatch": {"detected": 0, "target_dist": 0, "final": 0, "u_z_nonzero": 0.0},
                      "du_derivation_max_abs_err": 0.0, "done_vs_outcome_anomalies": 0, "wall_s": 1.0,
                      "step_ms_mean": 10.0},
            "log": {"fields": {"bits": list(RUN.BITS)},
                    "file": npz_name, "sha256": "0" * 64 if variant.get("sha_bad") == beh else
                    RUN.sha256_file(out / npz_name), "bytes": 1000, "bytes_per_episode": 250.0,
                    "raw_bytes_per_episode": 102.0 * T},
            "episodes": episodes, "host_crash_count": hc, "env_difference": {"outside_allowed": []},
            "git": {"head": "f" * 40, "status_lines": 0}, "sha256": pins, "prereg": cfg["prereg"],
            "ec1_receipt": {"sha256": "r"}}
    if variant.get("mixed"):
        meta["max_steps"] = RUN.EPISODE_STEPS if full else 120
    (out / js_name).write_text(json.dumps(meta))


def write_synthetic_run(out, variant=None, behaviours=None):
    variant = variant or {}
    out.mkdir(parents=True, exist_ok=True)
    batches = RUN.plan("bench_dev", behaviours=behaviours)
    pins = RUN.source_pins()
    paths = RUN.source_paths()
    prereg = out / "prereg_vnext_isaac_order_v1_2026-12-01.md"
    prereg.write_text("# ISAAC_ORDER\n\n" + "\n".join("| `%s` | `%s` |" % (paths[k], pins[k])
                                                              for k in sorted(pins)) + "\n")
    cfg = {"format": RUN.FORMAT, "plan": [[b, s] for b, s in batches], "envs": E,
           "max_steps": 120 if variant.get("mixed") else 600,
           "seed_set": SEEDS,
           "drop_63003": False, "stage": "synthetic", "backend": "bench", "dev": False, "bench": None,
           "sha256": pins, "prereg": {"path": str(prereg), "sha256": RUN.sha256_file(prereg)}}
    (out / "run_config.json").write_text(json.dumps(cfg))
    for b, s in batches:
        write_synthetic_batch(out, b, s, variant)
    if variant.get("cfg_pin_bad"):
        cfg["sha256"]["motar_vnext/outcome_reward.py"] = "0" * 64
        (out / "run_config.json").write_text(json.dumps(cfg))
    return out


FLOORS = {"I1a": 2 * E, "I1b": 3 * E, "I2a": E, "I2b": E, "I3": 2 * E, "I4": 2 * E, "I5": 2 * E, "I6": E,
          "V4_placement": E}


class Analysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.good_dir = write_synthetic_run(pathlib.Path(cls.tmp.name) / "good")
        cls.good = ANA.analyse(cls.good_dir, floors_override=FLOORS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_variant(self, name, variant):
        d = write_synthetic_run(pathlib.Path(self.tmp.name) / name, variant)
        return ANA.analyse(d, floors_override=FLOORS)

    def test_positive_control_passes(self):
        res = self.good
        dec = res["decision"]
        self.assertEqual(dec["label"], "ORDER_PASS", json.dumps(dec["item_status"], indent=1))
        for it in ANA.ITEM_IDS:
            self.assertEqual(dec["item_status"][it]["status"], "HOLDS", it)
        for v in ("V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"):
            self.assertTrue(res["validity"][v]["holds"], v)
        self.assertGreater(res["items"]["I1a"]["n"], 0)
        self.assertEqual(res["items"]["I3"]["n"], 2 * E)
        self.assertEqual(res["items"]["I4"]["n"], 2 * E)
        self.assertEqual(res["items"]["I5"]["crash_episodes"], 4 * E)
        self.assertEqual(res["items"]["I6"]["bound_holds"], E)
        self.assertAlmostEqual(res["items"]["I6"]["max_approach_minus_B"], 0.0, places=4)
        # W: the recomputation reproduces every return and outcome (non-vacuous: E episodes per batch)
        for w in res["validity"]["V3"]["batches"].values():
            self.assertEqual(w["episodes"], E)
            self.assertEqual(w["return_within_tol"], E)

    def test_every_gating_known_bad_fails_its_item(self):
        kbs = {kb["id"]: kb for kb in self.good["known_bads"]}
        self.assertEqual(sorted(kbs), ["KB1", "KB2", "KB3", "KB4", "KB5", "KB6", "KB7"])
        for kb in kbs.values():
            for g in kb["gates"]:
                self.assertTrue(kb["fails"][g], "%s should fail %s" % (kb["id"], g))
        self.assertEqual(kbs["KB1"]["items"]["I6"]["bound_violated"], E)
        self.assertGreaterEqual(kbs["KB2"]["items"]["I5"]["non_negative_crash_or_contact"], 1)
        self.assertEqual(kbs["KB6"]["gates"], [])
        # KB4 / KB7 are sensitive once the controls realise their outcomes: the base items hold and the known-bads flip
        # the sign (run2 review F7: there, base I2b already failed and FINAL_075 never produced SAFE_MISS)
        it = self.good["items"]
        self.assertTrue(it["I2a"]["holds"] and it["I2b"]["holds"])
        self.assertGreater(it["I2b"]["mean"], 0.0)
        self.assertLess(kbs["KB4"]["items"]["I2b"]["mean"], 0.0)
        self.assertLess(kbs["KB7"]["items"]["I2a"]["mean"], 0.0)

    def test_v3_realistic_controls_keep_kb4_kb7_sensitive(self):
        """Distances of the v3 controls on the fitted model (SUCCESS hold 0.62 m, SAFE_MISS hold 0.78 m, contact after
        a slow last 0.2 m that pays the overshoot penalty): ORDER_PASS, and KB4 / KB7 still fail I2b / I2a."""
        res = self.run_variant("v3_realistic", {"hold_FINAL_060": 0.62, "hold_FINAL_075": 0.78, "contact_crawl": True})
        self.assertEqual(res["decision"]["label"], "ORDER_PASS", json.dumps(res["decision"]["item_status"]))
        v4 = res["validity"]["V4"]
        self.assertTrue(v4["FINAL_060"]["margin_ok"] and v4["FINAL_075"]["margin_ok"])
        self.assertAlmostEqual(v4["FINAL_060"]["realised_terminal_dist_m"]["p50"], 0.62, places=5)
        kbs = {kb["id"]: kb for kb in res["known_bads"]}
        self.assertTrue(kbs["KB4"]["fails"]["I2b"] and kbs["KB7"]["fails"]["I2a"])

    def test_v4_realised_distance_margin(self):
        """V4 negative controls: a SUCCESS control resting at 0.42 m (run2) or a SAFE_MISS control at 0.72 m realises its
        outcome code but not the 0.03 m band margin -> V4 fails -> ORDER_INVALID; positive control: the good run."""
        v4 = self.good["validity"]["V4"]
        self.assertTrue(v4["holds"] and v4["FINAL_060"]["margin_ok"] and v4["FINAL_075"]["margin_ok"])
        self.assertEqual(v4["FINAL_060"]["margin_band_m"], [0.43, 0.67])
        for name, variant, beh in (("edge060", {"hold_FINAL_060": 0.42}, "FINAL_060"),
                                   ("edge075", {"hold_FINAL_075": 0.72}, "FINAL_075")):
            with self.subTest(case=name):
                res = self.run_variant(name, variant)
                rec = res["validity"]["V4"][beh]
                self.assertEqual(rec["realised"], E)                         # the outcome code is realised ...
                self.assertFalse(rec["margin_ok"])                           # ... but on the band edge
                self.assertFalse(res["validity"]["V4"]["holds"])
                self.assertEqual(res["decision"]["label"], "ORDER_INVALID")

    def test_mixed_length_stage0_v2_v4(self):
        """Stage 0 shape (review r1 P2-2): run step cap 120 with the four FINAL controls at 600. Positive: censored envs
        in the 120-step batches keep V2, V4 is computed on the full-length FINAL batches and holds. Negative: an
        unfinished env in a 600-step FINAL batch breaks V2 (ORDER_INVALID)."""
        res = self.run_variant("mixed", {"mixed": True})
        v2 = res["validity"]["V2"]
        self.assertFalse(v2["full_length_run"])
        self.assertEqual(sorted(b.rsplit("_", 1)[0] for b in v2["full_length_batches"]), sorted(RUN.STAGE0_FULL_LENGTH))
        self.assertGreater(len(v2["unfinished_envs"]), 0)                    # non-vacuous: censored envs exist
        self.assertEqual(v2["unfinished_in_full_length_batches"], {})
        self.assertTrue(v2["holds"])
        v4 = res["validity"]["V4"]
        self.assertTrue(v4["holds"])
        self.assertEqual((v4["FINAL_060"]["realised"], v4["FINAL_075"]["realised"]), (E, E))
        self.assertTrue(res["validity"]["V3"]["holds"])
        res = self.run_variant("mixed_bad", {"mixed": True, "mixed_censor": "FINAL_060"})
        v2 = res["validity"]["V2"]
        self.assertEqual(list(v2["unfinished_in_full_length_batches"]), ["FINAL_060_69811"])
        self.assertFalse(v2["holds"])
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        self.assertEqual(res["validity"]["V4"]["FINAL_060"]["n"], E - 1)        # the censored env is not included

    def test_i6_bound_is_never_negative(self):
        """run2 review F4: an episode that enters FINAL while moving away (then crashes) has max(d_prev, d*) <
        min max(d, d*); B = k_a max(0, .) = 0 and the zero approach sum respects it (old definition: B < 0, violated)."""
        res = self.run_variant("i6_away", {"cycle_moves_away": True})
        R, cfg, batches, _, _ = ANA.load_run(pathlib.Path(self.tmp.name) / "i6_away")
        B = batches[RUN.batch_id("FINAL_CYCLE", SEEDS["SF"][0])]
        app = ANA.recompute_rewards(B, ANA.recompute_outcomes(B))["terms"]["approach"]
        rows = ANA.i6_bound(B, app, 0.60, 1.0)
        self.assertEqual(rows[0]["B"], 0.0)
        self.assertEqual(rows[0]["approach_sum"], 0.0)
        self.assertTrue(rows[0]["holds"])
        fin = B.flag["final"][:, 0]
        old_B = max(float(B.a["target_dist_prev"][int(np.argmax(fin)), 0]), 0.60) - float(
            np.maximum(B.a["target_dist"][:B.end[0] + 1, 0][fin[:B.end[0] + 1]], 0.60).min())
        self.assertLess(old_B, -1e-3)                                         # the v2 definition would fail it
        self.assertEqual(res["items"]["I6"]["bound_holds"], E)
        self.assertTrue(all(r["B"] > 0 for r in rows[1:]))                    # positive control: normal cycles

    def test_data_level_negative_controls(self):
        cases = {"I1a": {"reckless_timeout": True}, "I1b": {"a_no_info": True},
                 "I2a": {"swap_FINAL_075": "0.30", "swap_FINAL_030": "0.75"},
                 "I2b": {"swap_FINAL_060": "0.75", "swap_FINAL_075": "0.60"},
                 "I3": {"i3_bad": True}, "I4": {"i4_swap": True}, "I6": {"cycle_no_final": True}}
        for item, variant in cases.items():
            with self.subTest(item=item):
                res = self.run_variant("neg_" + item, variant)
                self.assertEqual(res["decision"]["item_status"][item]["status"], "FAILS",
                                 json.dumps(res["items"][item], default=str)[:600])
                self.assertIn(res["decision"]["label"], ("ORDER_FAIL", "ORDER_INVALID"))

    def test_rule_level_negative_controls(self):
        """I5 and the I6 bound cannot fail on data the pinned reward produced (that is their point); their rules are
        tested with injected returns / approach sums on the positive-control batches."""
        R, cfg, batches, _, _ = ANA.load_run(self.good_dir)
        _, ORm, _, _ = ANA._torch_modules()
        floors = dict(ANA.floors_for(cfg), **FLOORS)
        zero = lambda B: np.zeros(B.N)                                    # noqa: E731
        ret = lambda B: B.ret_task                                        # noqa: E731
        good_app = {bid: ANA.recompute_rewards(B, ANA.recompute_outcomes(B))["terms"]["approach"]
                    for bid, B in batches.items() if B.behaviour == "FINAL_CYCLE"}
        app = lambda B: good_app.get(B.id, np.zeros(B.N))                  # noqa: E731
        base = ANA.evaluate_items(cfg, batches, R, ORm, ret, app, zero, floors)
        self.assertTrue(base["I5"]["holds"] and base["I6"]["holds"])
        crash_pos = lambda B: np.where(B.outcome == ORm.CRASH, 0.5, B.ret_task)       # noqa: E731
        self.assertFalse(ANA.evaluate_items(cfg, batches, R, ORm, crash_pos, app, zero, floors)["I5"]["holds"])
        big = lambda B: np.full(B.N, 25.0)                                # noqa: E731
        self.assertFalse(ANA.evaluate_items(cfg, batches, R, ORm, ret, app, big, floors)["I5"]["holds"])
        mid = lambda B: np.full(B.N, 13.0)                                # noqa: E731
        r = ANA.evaluate_items(cfg, batches, R, ORm, ret, app, mid, floors)["I5"]
        self.assertTrue(r["holds"] and r["BOUND_ASSUMPTION_EXCEEDED"])
        over = lambda B: app(B) + 0.5                                      # noqa: E731
        r6 = ANA.evaluate_items(cfg, batches, R, ORm, ret, over, zero, floors)["I6"]
        self.assertFalse(r6["holds"])
        self.assertEqual(r6["bound_violated"], E)

    def test_known_bad_that_does_not_fail_makes_item_not_tested(self):
        res = self.run_variant("kb3_inert", {"i4_no_blind_term": True})
        self.assertTrue(res["items"]["I4"]["holds"])
        kb3 = [kb for kb in res["known_bads"] if kb["id"] == "KB3"][0]
        self.assertFalse(kb3["fails"]["I4"])
        self.assertEqual(res["decision"]["item_status"]["I4"]["status"], "NOT_TESTED")
        self.assertEqual(res["decision"]["label"], "ORDER_INCONCLUSIVE")

    def test_validity_failures(self):
        res = self.run_variant("w_bad", {"w_bad": "HOVER"})
        self.assertFalse(res["validity"]["V3"]["holds"])
        self.assertEqual(res["validity"]["V3"]["batches"]["HOVER_69801"]["return_within_tol"], E - 1)
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        res = self.run_variant("v1_bad", {"v1_bad": "A_R6"})
        self.assertFalse(res["validity"]["V1"]["holds"])
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        res = self.run_variant("host", {"host_rise": "FINAL_060"})
        self.assertEqual(res["decision"]["label"], "VOID_HOST_FAULT")
        res = self.run_variant("sha", {"sha_bad": "STRAFE_BLIND"})
        self.assertEqual(res["validity"]["V8"]["log_sha256_mismatch"], ["STRAFE_BLIND_69801", "STRAFE_BLIND_69802"])
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        self.assertEqual(self.good["validity"]["V8"]["log_sha256_mismatch"], [])     # positive control

    def test_source_and_prereg_binding_fail_closed(self):
        self.assertTrue(self.good["validity"]["V8"]["holds"])
        for name, variant in (("batch_pin", {"pin_bad": "HOVER"}), ("cfg_pin", {"cfg_pin_bad": True})):
            res = self.run_variant(name, variant)
            self.assertFalse(res["validity"]["V8"]["holds"])
            self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        R, cfg, batches, _, _ = ANA.load_run(self.good_dir)
        with mock.patch.object(ANA, "_runner", return_value=R), mock.patch.object(R, "source_pins", return_value={}):
            res = ANA.analyse(self.good_dir, floors_override=FLOORS)
        self.assertFalse(res["validity"]["V8"]["live_source_pins_match"])
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")
        d = write_synthetic_run(pathlib.Path(self.tmp.name) / "prereg_changed")
        p = d / "prereg_vnext_isaac_order_v1_2026-12-01.md"
        p.write_text(p.read_text() + "changed after launch\n")
        res = ANA.analyse(d, floors_override=FLOORS)
        self.assertFalse(res["validity"]["V8"]["prereg_bytes_match"])
        self.assertEqual(res["decision"]["label"], "ORDER_INVALID")

    def test_floor_not_met(self):
        res = ANA.analyse(self.good_dir, floors_override=dict(FLOORS, I3=10 ** 6))
        self.assertEqual(res["decision"]["item_status"]["I3"]["status"], "NOT_TESTED")
        self.assertEqual(res["decision"]["label"], "ORDER_INCONCLUSIVE")
        self.assertEqual(ANA.floors_for({"envs": 128, "seed_set": RUN.SEED_SETS["stage1"]})["I1b"], 384)
        self.assertEqual(ANA.floors_for({"envs": 96, "seed_set": RUN.SEED_SETS["stage1"]})["I1a"], 192)
        self.assertEqual(ANA.floors_for({"envs": 128, "seed_set": RUN.SEED_SETS["stage1"], "drop_63003": True})
                         ["I1b"], 256)
        self.assertEqual(ANA.floors_for({"envs": 128, "seed_set": RUN.SEED_SETS["stage1"]})["I6"], 120)

    def test_dev_label_and_outputs(self):
        d = pathlib.Path(self.tmp.name) / "dev"
        shutil.copytree(self.good_dir, d)
        cfg = json.loads((d / "run_config.json").read_text())
        cfg["dev"] = True
        (d / "run_config.json").write_text(json.dumps(cfg))
        with mock.patch.object(ANA, "floors_for", lambda c, dev_scale=False: dict(FLOORS)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ANA.main(["--run", str(d)]), 0)
            summ = json.loads((d / "summary.json").read_text())
            sums = dict(reversed(l.split("  ", 1)) for l in (d / "SHA256SUMS_analysis").read_text().splitlines())
            for name in ("analysis.json", "summary.json", "summary.txt"):
                self.assertEqual(sums[name], RUN.sha256_file(d / name))      # v3: analysis outputs bound
            inv = json.loads((d / "analysis.json").read_text())["invocation"]
            self.assertEqual(inv["argv"], ["--run", str(d)])
            self.assertEqual(summ["decision"]["label"], "DEV_NOT_INTERPRETED")
            self.assertEqual(summ["decision"]["label_if_interpreted"], "ORDER_PASS")
            with self.assertRaises(SystemExit):                       # never overwrites
                ANA.main(["--run", str(d)])

    def test_planner_baseline_present(self):
        b = self.good["planner_a_baseline"]
        self.assertEqual(set(b), {"A_R6", "A_OFF", "A_FINAL"})
        self.assertEqual(b["A_R6"]["episodes"], 3 * E)
        self.assertEqual(b["A_R6"]["outcomes"]["timeout"]["k"], 3 * E)
        self.assertEqual(b["A_FINAL"]["outcomes"]["success"]["k"], E)
        self.assertEqual(b["A_FINAL"]["final_entry"]["k"], E)


class Statistics(unittest.TestCase):
    def test_bootstrap_wilson_km(self):
        c = ANA.bootstrap_mean_ci(np.full(50, 2.0))
        self.assertEqual(c["ci95"], [2.0, 2.0])
        a = ANA.bootstrap_mean_ci(np.arange(20, dtype=float))
        b = ANA.bootstrap_mean_ci(np.arange(20, dtype=float))
        self.assertEqual(a, b)                                          # fixed generator seed
        self.assertLess(a["ci95"][0], 9.5)
        self.assertGreater(a["ci95"][1], 9.5)
        self.assertEqual(ANA.bootstrap_mean_ci([])["n"], 0)
        w = ANA.wilson(0, 10)
        self.assertEqual(w["ci95"][0], 0.0)
        self.assertGreater(w["ci95"][1], 0.2)
        km = ANA.kaplan_meier([1, 2, 3, 4], [1, 1, 0, 1])
        self.assertEqual(km["median_s"], 2.0)
        self.assertEqual(ANA.kaplan_meier([5, 6], [0, 0])["median_s"], None)


# ==== launch: resume and no-overwrite (subprocesses, bench backend) =============================================================
@unittest.skipUnless(WARP_OK and MASK_OK, "NVIDIA Warp or the measured mask library (the development EC-1) missing")
class LaunchResume(unittest.TestCase):
    def launch(self, out, *extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(RUN.ENV_PREFIXES)}
        env.update({"CUDA_VISIBLE_DEVICES": "", "PYTHONNOUSERSITE": "1", "OMP_NUM_THREADS": "2"})
        cmd = [PY, "-B", str(ROOT / "tools" / "vnext_order_run.py"), "launch", "--backend", "bench", "--stage",
               "bench_dev", "--dev-no-prereg", "--out", str(out), "--envs", "1", "--max-steps", "3",
               "--bench-bars", "20", "--behaviours", "HOVER", "--bench-cap-s", "300"] + list(extra)
        return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)

    def test_resume_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            a = pathlib.Path(d) / "A"
            r = self.launch(a)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            files = sorted(p.name for p in a.iterdir())
            for s in (69801, 69802, 69803):
                for f in RUN.file_names("HOVER", s):
                    self.assertIn(f, files)
            self.assertIn("SHA256SUMS_bench_dev", files)
            sums = (a / "SHA256SUMS_bench_dev").read_text()
            for rec in [json.loads(l) for l in (a / "batches.jsonl").read_text().splitlines()]:
                if rec["event"] == "end":
                    self.assertEqual((rec["status"], rec["worker_done_line"]), ("COMPLETED", True))
            r = self.launch(a)                                                   # no --resume: refused
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not empty", r.stdout + r.stderr)
            before = {p.name: p.stat().st_mtime_ns for p in a.iterdir()}
            r = self.launch(a, "--resume")                                       # everything complete: skipped
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(r.stdout.count("already complete"), 3)
            self.assertEqual((a / "SHA256SUMS_bench_dev").read_text(), sums)
            for name, mt in before.items():
                if name != "batches.jsonl":
                    self.assertEqual((a / name).stat().st_mtime_ns, mt, name)
            # Current workers must never be appended to an older-format folder, even with --resume.
            legacy = pathlib.Path(d) / "legacy"
            shutil.copytree(a, legacy)
            path = legacy / "run_config.json"
            cfg = json.loads(path.read_text())
            cfg["format"] = "vnext-order-log-v1"
            path.write_text(json.dumps(cfg))
            snapshot = {p.name: (RUN.sha256_file(p), p.stat().st_mtime_ns) for p in legacy.iterdir()}
            r = self.launch(legacy, "--resume")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("different configuration (format)", r.stdout + r.stderr)
            self.assertEqual({p.name: (RUN.sha256_file(p), p.stat().st_mtime_ns) for p in legacy.iterdir()}, snapshot)
            # an interrupted run (only the first batch done) finishes with --resume, the first batch untouched
            b = pathlib.Path(d) / "B"
            b.mkdir()
            shutil.copy(a / "run_config.json", b / "run_config.json")
            for f in RUN.file_names("HOVER", 69801):
                shutil.copy(a / f, b / f)
            first = [l for l in (a / "batches.jsonl").read_text().splitlines() if '"HOVER_69801"' in l][:2]
            (b / "batches.jsonl").write_text("\n".join(first) + "\n")
            sha1 = RUN.sha256_file(b / RUN.file_names("HOVER", 69801)[0])
            r = self.launch(b, "--resume")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(r.stdout.count("already complete"), 1)
            self.assertEqual(len(re.findall(r"HOVER_698\d\d: COMPLETED", r.stdout)), 2)
            self.assertEqual(RUN.sha256_file(b / RUN.file_names("HOVER", 69801)[0]), sha1)
            # a completed batch whose files went missing is refused
            (b / RUN.file_names("HOVER", 69803)[0]).unlink()
            r = self.launch(b, "--resume")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("incomplete", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
