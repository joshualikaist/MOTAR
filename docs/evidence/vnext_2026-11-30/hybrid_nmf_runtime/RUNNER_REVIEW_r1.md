# Independent review — NMF recovery runner r2 (review r1)

- Reviewer: fresh-context Claude subagent, model **Opus 5.5** (claude-opus-5-5), read-only. Date 2026-12-03.
- Scope: `/home/fair/motar_tmp/vnext_nmf_repair_20261202/runner_r2/` (runner_common.py, nmf_timed_train.py,
  shard_check.py, bind_env.py, phase1_calibration.py, phase2_full_dev.py, test_runner_r2.py, ENV_BINDING_r2.json)
  against RUN_PLAN_r1.json (phase_1_calibration, phase_2_full_dev, stop_rules, resources), the handoff
  CLAUDE_PROMPT_20261203.md, and the frozen source (train.py, vnext_nmf_train.py, vnext_nmf_gen.py, vnext_nmf_eval.py,
  nmf_checkpoint_preflight.py, evaluate.py, data.py, _boot.py, nmf_env.sh, _paths.py).
- Not done: no `--execute`, no training/evaluation/data generation, no `.pt` deserialization, no edits outside this
  directory, no commit/push. RUNNER_FROZEN_r2.json does not exist yet, so the runner currently refuses `--execute` by
  design (expected; freeze after fixes).
- Usage state: USAGE_UNKNOWN (no provider-visible signal available to this subagent).

## Verdict: **FAIL** (no P1; three P2 to fix before launch, all small)

The runner's phase-1 command plan, success contract, timing instrumentation and process control are sound and match
the plan and the frozen code. It is not launch-ready as submitted because of three P2 issues: (P2-1) a host fault
during phase-2 `prepare` does not block `execute`; (P2-2) ENV_BINDING_r2.json is not inside the runner freeze;
(P2-3) phase-2 pairs run on SMT siblings (CPU14/15 are one physical core) and calibration was measured with one
sibling idle, so the B formula may be too small. Only P2-2 affects phase 1; P2-1 and P2-3 must be fixed before
phase 2. After the fixes, a short diff-only re-review is enough.

## Findings

### P2 (must fix before launch)

**P2-1 — A kernel fault during phase-2 `prepare` is masked and does not block `execute`.**
`runner_common.py:400-403` turns a kernel-count change into HOST_FAULT only when `code == EXIT_OK`. `prepare` ends
with `EXIT_AWAITING_APPROVAL` (10) (`phase2_full_dev.py:239`), so a fault (or missing telemetry) leaves
state=AWAITING_APPROVAL. `execute` (`phase2_full_dev.py:261-262`) checks only `state` and `problems`. It never checks
`kernel_before == kernel_after` in BUDGET.json, unlike `P1.load_data_receipt` (`phase1_calibration.py:211`).
Reproduced: own_controls.py C1 → kernel 0→1 with body exit 10 gives `code=10, state=AWAITING_APPROVAL`; positive
control with exit 0 gives `HOST_FAULT_OR_TELEMETRY_MISSING`/5.
Fix: in run_unit, apply the fault override to every non-failure outcome (`code in {EXIT_OK, EXIT_AWAITING_APPROVAL}`).
In `execute`, refuse unless `bd["kernel_before"] is not None and bd["kernel_before"] == bd["kernel_after"]`. Add a
test for each.

**P2-2 — ENV_BINDING_r2.json is not covered by the runner freeze.**
`runner_common.py:34-35` RUNNER_FILES lists only the .py files. `bind_check` compares the live environment against
whatever ENV_BINDING_r2.json currently says (`phase1_calibration.py:133-147`). If someone regenerates the binding
after an environment change (torch/numpy/snapshot drift), the check still passes. The phase-1 `train` stage also never
compares the data receipt's `env_binding.sha256` with the current file (`phase1_calibration.py:253`). Phase 2 does
compare it (`phase2_full_dev.py:103`), but only against phase 1.
Fix: add `ENV_BINDING_r2.json` to RUNNER_FILES so it is in RUNNER_FROZEN_r2.json. In `stage_train`, also refuse when
`data["env_binding"]["sha256"] != R.sha256(R.ENV_BINDING)`. Do the same check in `execute` against BUDGET.json.

**P2-3 — Phase-2 concurrency runs on SMT siblings, but calibration was measured on an idle sibling.**
`/sys/devices/system/cpu/cpu14/topology/thread_siblings_list` = `14-15` (core_id 28). CPU14 and CPU15 are one physical
core. Phase 1 times each arm alone on CPU14 with CPU15 unchecked and unloaded (`phase1_calibration.py:46,224,255`).
Phase 2 then runs two arms at once on 14+15 (`phase2_full_dev.py:39,284-288`), and evaluation runs a parent plus two
workers on the same core. SMT co-scheduling usually slows each thread by more than a factor of 1.5. The
`1.5*(...)+600` budget can therefore be too small, so `train.py` stops on time_budget → status partial. That fails
closed, but it can waste up to about 12 h of the 24 h ceiling. The plan's "idle host" calibration assumption no
longer holds.
Fix (choose one, disclose in plan/receipt): (a) calibrate phase 1 as concurrent sibling pairs on 14+15, in the phase-2
pair order, and use those maxima; or (b) keep sequential calibration, also measure the paired slowdown, and multiply
it into B; or (c) amend the plan to use two non-sibling cores (never 4/5). At minimum, phase-1 preflight must require
both siblings idle (`R.preflight({14, 15})` busy probe) while timing on CPU14.

### P3 (minor)

1. **Leftover grandchildren of a finished child are never killed** (`runner_common.py:316-327`). `_reap` runs only
   `killpg` for cancelled peers. A child that exits (0 or nonzero) and leaves members in its process group, such as
   abnormal Pool teardown, leaves them running. own_controls.py C2 showed a grandchild still alive in the same pgid
   after the child exited 0. Fix: after every `_reap`, call `killpg(c.pgid, SIGKILL)`; for nonzero exits, record it.
2. **Cleanup can crash with ECHILD and lose the final STATUS/receipt** (`runner_common.py:318,352,358`). If a signal
   lands after `os.wait4` reaped a child but before `_reap`, `cancel_all` calls `wait4` on a reaped pid and gets
   ChildProcessError. That exception is not caught in run_unit's `finally`, so STATUS stays RUNNING and stage_* writes
   no receipt. Fix: block SIGTERM/SIGINT/SIGHUP (`signal.pthread_sigmask`) around the `wait4 → _reap` and
   `Popen → children[pid]=c` windows. Treat ChildProcessError in cancel_all as already reaped.
3. **Untracked child if a signal arrives between Popen and registration** (`runner_common.py:294-299`). The child
   stays bounded by its own `timeout`, but the runner does not own it. Fix: the same sigmask as item 2.
4. **The final kernel probe runs after `restore_signals`** (`runner_common.py:395-397`). A SIGTERM during
   `journalctl` (up to 60 s) kills the runner with the default action before `status.set(final)`. Fix: restore signals
   after the final `status.set`, or set state to `CLEANUP` first.
5. **`kernel_faults` is vacuous on an unreadable journal** (`runner_common.py:155-161`). It ignores the return code
   and empty output, so a permission error counts as 0 faults on both sides. own_controls.py C3 returned 0. The live
   host is readable (user is in `adm`). Fix: require returncode 0 and at least one `kernel:` line. Otherwise return
   None so the unit becomes HOST_FAULT_OR_TELEMETRY_MISSING.
6. **The 1800 s "whole calibration" cap applies only to the train stage** (`phase1_calibration.py:51-53,168`). The data
   stage uses its own 3600 s stage cap. Static child caps are data 420 s + train 1170 s = 1590 s ≤ 1800 s. That sum
   excludes bind checks (≤130 s each), four journalctl calls (≤60 s each) and the approval gap. Fix: give the data
   stage stage cap `1800 - static_cap_sum()` (=630 s) and state in the receipt that the 1800 s bounds child caps per
   the split, not wall time across the approval gap.
7. **Phase-2 memory feasibility under 4 GiB is not calibrated.** Phase 1 loads 8 train / 8 val episodes. Phase 2's
   training process loads the full ~1500-scene shard plus torch, and the original shards are gone, so size is unknown.
   The receipt records VmHWM (resident), not VmPeak (virtual), which is what RLIMIT_AS limits
   (`nmf_timed_train.py:147`). Fix: record `VmPeak` too, and in `prepare` record shard compressed/uncompressed bytes.
   A load failure fails fast, so this is risk disclosure, not a correctness bug.
8. **Phase-2 receipt gate trusts the receipt's own timing numbers** (`phase2_full_dev.py:89-113`). It does not
   re-hash the per-arm timing files (`rc["arms"][a]["timing"]["sha256"]`) or check the receipt's `plan.sha256` / label.
   Fix: verify both. The receipt hash is bound into BUDGET.json, so this is defence-in-depth.
9. **Tests**: (a) `prepare`'s body (gen → check → budget from actual counts → AWAITING_APPROVAL) has no positive
   control. The only prepare test stops at the known blocker (`test_runner_r2.py:521-536`), so P2-1 went unnoticed.
   Add a fake-child prepare flow with `KNOWN_DATA_BLOCKERS={}`, a positive case, a fault negative, and a budget-over
   negative. (b) Several tests use `tempfile.mkdtemp` without `dir=R2_TEST_TMP` (`test_runner_r2.py:372,392,406,640,
   648`), so they write `r2test_*`/`r2data_*` into /tmp even under R2_TEST_TMP. My run left about 6 such dirs in /tmp;
   I did not delete them because my write scope is this directory only. (c) The timing wrapper is never exercised
   against the real `train.train` control flow. RealSurface (`:653-677`) checks only names and signatures. That is
   acceptable because static analysis below confirms the lookups; a fake-model integration test would make it
   non-vacuous.
10. **`timeout` is resolved through the inherited PATH** (`runner_common.py:100,284`). Fix: use `/usr/bin/timeout`
    and a fixed `PATH=/usr/bin:/bin` in child_env.
11. **Timing receipt can be lost on cancel**: after a peer is cancelled, the train child finishes its current episode
    and writes timing only if it does so within the 10 s grace, before SIGKILL. Logs and status remain. Disclose this
    or allow a longer grace for cancelled training peers.

## Per-criterion table

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1a | Phase-1 gen commands (train 8 @1500 → 101500-507; val 4 @150 → 200150-153; workers 1; 120 s) | PASS | `phase1_calibration.py:38,56-68`; gen seeds = SEED_BASE+start+i (`vnext_nmf_gen.py:44`); test `test_dry_run_...` |
| 1b | Six arms, order, flags `--epochs 1 --limit 8 --lr 0.003 --accum 4 --seed 0 --time-budget-s 120 --checkpoint-every-steps 1`, no `--max-steps`, sequential, fresh | PASS | `phase1_calibration.py:37,42-43,71-78,191-198`; fresh ckpt/log paths are also refused by `vnext_nmf_train.py:360-362` |
| 1c | Outer 180 s, grace 10 s, whole cap 1800 s | PASS_WITH_LIMITS | `timeout -k 10s 180s` (`runner_common.py:284`), watchdog at 195 s, pre-launch stage check (`phase1_calibration.py:157`); 1800 s bounds the train stage only (P3-6) |
| 1d | CPU14, nice 10, CUDA hidden, 1 thread, 4 GiB AS; MemAvailable ≥ 20 GiB, cores online, never 4/5 | PASS (limit P2-3) | `runner_common.py:98-105,164-185,277-290`; test_child_limits probe; sibling CPU15 not checked idle |
| 1e | Fresh root exclusive; data/train split cannot train on unverified/tampered data or non-fresh dir | PASS (limit P2-2) | `create_root` lexists + `os.mkdir`; train requires the approved DATA_RECEIPT sha, DATA_READY, kernel equal, shard sha and path re-check, runner unchanged, `calib` created exclusively (`phase1_calibration.py:204-218,248-261`); env-binding sha not cross-checked (P2-2); residual TOCTOU on shard between hash and child read (accepted) |
| 2 | Success contract per arm; first failure stops; INSUFFICIENT_TIMING_COVERAGE | PASS | `check_arm` fields match what `train.py:222-227,297-305` writes to `<ckpt>.status.json`; `validation_episodes` = visited count = `len(va)`; `va = load(val, max(8, 8//4)=8)` (`vnext_nmf_train.py:369`) = VAL_SLICE; CLI exit 0 iff completed and best_validated (`:392`); coverage gate `covered()`; tests CheckArm/Phase1Flow |
| 3a | Timing separates train/val, per-kind counts and maxima, RSS, save cost | PASS | `nmf_timed_train.py:52-152`; test TimingWrapper |
| 3b | No change to numerics/RNG/control flow; patch targets are call-time globals | PASS | `train.train` calls module globals `episode_loss`, `evaluate_nll`, `_atomic_save_weights`, `_atomic_json` (`train.py:239,253,275,291`); `evaluate_nll`/`episode_loss` call global `run_episode`; `VT.main` calls global `load`. Wrappers use only `time.monotonic` and pass arguments through unchanged |
| 3c | Signals vs timing receipt / exit code | PASS_WITH_LIMITS | SIGTERM in train/val → frozen handler → graceful stop → rc 143 and receipt written in `finally`; SIGTERM during load (before handler) → default death, no receipt, nonzero exit (fails closed); SIGKILL after grace → no receipt (P3-11) |
| 4 | Process groups, timeout -k, watchdog, RLIMIT_AS, affinity, env isolation, runner signals, peer kill/reap incl. grandchildren, STATUS atomic, exit codes, kernel before/after | PASS_WITH_LIMITS | Env = nmf_env.sh plus LC_ALL (`runner_common.py:98-105`; ENV_BINDING env/paths match); tests pass. Limits: P3-1..5 and P3-10 |
| 5a | Phase 2 refuses without COMPLETED phase-1 receipt bound to same runner/source/env | PASS | `phase2_full_dev.py:89-113`; tests |
| 5b | B formula, per-arm, actual episode counts, arm maxima; caps 14400 / B+300 | PASS | `phase2_full_dev.py:59-86,226-235`; N = shard_check `episodes` |
| 5c | Pairs order, max 2, CPU14/15, peer cancel | PASS (limit P2-3) | `phase2_full_dev.py:38,284-292`; test pair failure |
| 5d | All-six gate + reviewed preflight before eval | PASS | `check_arm` per arm, then `nmf_checkpoint_preflight.py --ckpt-dir` (best_validated, digest, finite, strict load) |
| 5e | Eval test_ho 300 / test_id 90, workers 2, caps 18000/7200; exact seeds, no dups, all arms, errors=0 | PASS | `phase2_full_dev.py:49-51,159-191`; record shape matches `evaluate.eval_scene` (`evaluate.py:199-222`), where m2/ol_m2 exist iff LOST |
| 5f | Whole-unit ceiling 86400 | PASS_WITH_LIMITS | Static cap sum checked in `budgets()`; no wall-clock enforcement across the approval gap |
| 5g | KNOWN_DATA_BLOCKERS fails closed, no skip/substitute | PASS | 101279 is inside train 100000-101499, so `prepare` returns BLOCKED (8) before creating the root; `execute` refuses too; there is no seed-omission path. Generator exit 1 on any error → PhaseFailure |
| 5h | Host fault blocks phase-2 continuation | **FAIL** | P2-1 |
| 6 | Tests non-vacuous with positive controls | PASS_WITH_LIMITS | 31/31 pass; most negatives have paired positives. Gaps P3-9 |
| 7 | Silent success / evidence loss / overwrite / cap excess / wrong import roots / over-claim | PASS_WITH_LIMITS | No overwrite path (exclusive mkdir, `x`-mode logs, CLI refusals); labels DEV_TIMING_ONLY_NO_CLAIM / EXECUTION_COMPLETE_NOT_CLAIM_VERDICT; no analysis run. Import roots bound but binding unfrozen (P2-2); evidence-loss races P3-2/4 |

## Commands run (all read-only except writes inside this directory)

1. `cat`/`sed`/`grep` reads of all runner and frozen-source files, the plan and the handoff. Read the
   `thread_siblings_list` of CPU 14, 15, 4 and 5 → `14-15`, `4-5`. Read the online CPU list → `0-23`. `journalctl -k
   -b 0 | grep -cE ...` → 0, rc 0, user in `adm`. `ls` of the original run directory showed no shards present. Nothing
   was deserialized.
2. Unit tests, exactly as prescribed (R2_TEST_TMP = `review_runner_r2_r1/test_tmp`): result **Ran 31 tests in 8.662s
   — OK**, rc 0. Log: `unittest_run1.log`.
3. Own fake-process controls `own_controls.py`, under the same caps (env -i, ulimit -v 4194304, timeout -k 10 120,
   nice 10, taskset 14,15), rc 0, log `own_controls.log`:
   - C1: fault with exit 10 → `AWAITING_APPROVAL`/10 (bug). Positive control with exit 0 → `HOST_FAULT...`/5.
   - C2: grandchild alive in the same pgid after its child exited 0.
   - C3: `kernel_faults()` with a fake unreadable journalctl → 0.

No process was left running by the reviewer: the C2 grandchild was SIGKILLed by the script, and test children are
reaped by the suite.
