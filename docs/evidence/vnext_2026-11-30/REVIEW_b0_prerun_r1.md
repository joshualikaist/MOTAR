# B0 preregistration review r1 (independent, fresh context, read-only)

- **Reviewer:** Claude Code subagent, model **Opus 5.5** (`claude-opus-5-5`), 2026-12-01.
- **Target:** `docs/plans/prereg_vnext_b0_v1_2026-12-01.md` and its tools at `1cf065d` (`vnext/dev`, worktree
  `src/MOTAR-vnext`). Read: prereg, `tools/vnext_b0_run.py`, `vnext_b0_warp_gpu.py`, `vnext_tgt3_compare.py`,
  `train_vnext_c.sh`, `vnext_entry.py`, `navrl_vnext.py` (runtime, hooks, placement, digest, install),
  relevant parts of `vnext_warp_render.py`, `planner_a.py`, `pipeline.py`, `belief.py`, `detector_emulator.py`,
  `local_map.py`, `early_stop_a2c_agent.py`, `pretty_train_stats.py`, `runner.py`, `ppo_vnext_c.yaml`, `.gitignore`,
  `docs/DECISIONS.md` D-2026-12-01-2/-3, `AGENTS.md`.
- **Nothing run on the GPU.** Writes only in `~/motar_tmp/vnext_20261130/b0_review_r1/`.

## Verdict: **GO_WITH_FIXES**

No P1 defect in the preregistration or the pinned code: B0 cannot train beyond the smoke, write tracked files, put GT
into the actor, run uncapped, or start C1. Launch is blocked today only by **operational preconditions** (OPS-1/2:
another session's untracked files in this worktree and its CPU jobs; the driver fails closed on both). Decide P2-1
(T-GT3 covers only the start-up scan) before launch: amend, or accept the narrower T-GT3 claim explicitly. P2-2..P2-5
can be applied at the results review / in the C1 preregistration without changing pinned bytes.

## Checks performed (evidence)

| Check | Result |
| --- | --- |
| CPU tests `test_vnext_b0_tools test_vnext_isaac_wrapper` (aerialgym python, `CUDA_VISIBLE_DEVICES=""`) | **37 tests OK** (10.6 s) |
| Pin table (36 rows) vs `git show HEAD:<path>` bytes + mask npz on disk | **36/36 match** |
| Driver process stays off the GPU: `b0m()` in a fresh process, then `warp.context.runtime`, `torch.cuda.is_initialized()` | both **not initialised** (B0-M PASS, `centre`, native 14.479 %) |
| Clean clone (author's `~/motar_tmp/vnext_20261130/b0_clone/dry_run_clone`, read) | prereg / tree / pins / PYTHONPATH guard / entry `settings()` all pass; only refusal = load 8.23; entry reached the Isaac import (failed there on hidden CUDA, as expected) |
| Reviewer dry run in this worktree | see "Dry run" at the end |
| Run folders git-ignored | `runs/` (.gitignore:22), `nn/` (:18) -> rl_games output cannot dirty the tree for the next process |
| Checkpoints | `save_best_after: 50` > 20 epochs -> no best file; one `last_*` per process at `max_epochs` (`early_stop_a2c_agent.py:1661-1681`); never loaded by B0 |
| Epoch caps | driver 20 / 2; launcher refuses b0 > 50 (`train_vnext_c.sh:74-76`); entry refuses b0 > 50 (`vnext_entry.py:226-232`) |
| GT path | `_tgt3_hook` (`navrl_vnext.py:792`) mutates only `sim` copies read after the actor is built (critic); judge reads `task.target_position`, not `sim`; test switches refused in c1; driver builds `--kind b0` only |
| RNG coupling | detector draws fixed in number (`detector_emulator.py:129-133`); `gt` uses its own generator; local map counts are int32 `scatter_add_` (deterministic) |
| `differ` control can fire | FAR returns are VALID (`vnext_warp_render.py:37-38`) and the occluder map / belief use measured ranges beyond 5 m (`pipeline.py:349-351`, `belief.py:82`), so bars shifted at 6-15 m reach the actor's belief crop |

## Findings

### Launch preconditions (not code defects; the driver refuses until met)

- **OPS-1 (blocks launch as written).** `git status` in `src/MOTAR-vnext` shows untracked `tools/vnext_order_run.py`,
  `tools/vnext_order_analyse.py` and (since mid-review) `tests/test_vnext_order_tools.py`: another session's
  ordering-check work, still growing. `vnext_entry.worktree_problems` and the
  driver preflight refuse any untracked path. **Fix:** commit or move those files before launch, or launch from a clean
  clone at `1cf065d` and record that as a deviation from prereg section 9 (the launch directory is part of the
  command). Either way, that session must not edit this worktree during B0 (tree freeze).
- **OPS-2.** That session is running CPU jobs now (`vnext_order_run.py ... --backend bench`, load average ~8). Preflight
  requires load1 <= 3.0, and B0 measures wall-clock step time on an idle host (prereg section 8). **Fix:** stop/finish
  those jobs and do not start CPU work until B0 ends (see P2-4: the driver checks load only once).

### P2

- **P2-1 T-GT3 window is entirely inside the start-up SCAN.** k <= 33 observations = 3.3 s; the scan lasts about 4 s
  at 90 deg/s (+ delay), and during SCAN the policy is overridden and no mode changes
  (`planner_a.py:25-35`, `scan_yaw_rate` :133; launcher keeps `VNEXT_SCAN=1`). So GPU T-GT3 exercises no
  SEARCH / CONFIRM / OBSERVE / FINAL path and no policy-driven motion; `gtobs` / `det` run with in-view starts but D
  stays in SCAN. The prereg (sections 2, 4.5, 13) scopes T-GT3 to "33 observations of a random policy" but never says
  "scan phase only"; CPU T-GT2 runs with `VNEXT_SCAN=0` (`test_vnext_isaac_wrapper.py:498`), so the non-scan paths are
  covered only on the CPU. A reader planning C1 would over-read "T-GT3 PASS". **Fix (choose before launch):** (a) a
  dated amendment adding `VNEXT_SCAN=0` arms on 69601 (A, A2, gt, move; Aobs, Aobs2, det, gtobs: 8 x ~2 min, fits the
  75-min budget) with the same comparisons; or (b) keep v1 and add to every T-GT3 statement "start-up scan phase only
  (modes seen at k <= 33 from the digest)"; non-scan GPU isolation then becomes an item of the ordering-check prereg.
- **P2-2 Rule O passes vacuously when the stats file is missing.** `constant_field_findings` returns
  `(None, ["no stats.json"])` (`vnext_b0_run.py:323-324`); `analyse` stores `unexplained=None`, `map_constant_cells=None`
  -> `map_all_constant=False` (:505-508); `evaluate` then gives `B0_PASS` (:460-465). AGENTS.md: checks must be
  non-vacuous. **Fix:** missing stats -> O not met (`B0_PASS_O_REVIEW` at least). Without a code change: the results
  review must confirm `obs.allowed_constant != ["no stats.json"]` and `map_constant_cells` is an integer.
- **P2-3 CUDA OOM does not map to V.** Prereg section 6: "A CUDA OOM is a failure of V" -> `B0_FAIL_VRAM` (with the
  preregistered minibatch fallback). Code: an OOM run is not COMPLETED, so it is ignored by the V test
  (`vnext_b0_run.py:399-402`, :447-452) and the label becomes `B0_FAIL_RUN` / `B0_FAIL_EQUIV`. **Fix:** detect
  `out of memory` in `train.log` and count it as a V failure; or the results review applies the prereg text (prereg
  wins over the implementation).
- **P2-4 Idle-host condition is checked once.** Load average is read only in preflight (`vnext_b0_run.py:554-556`);
  `guarded` (:610-628) re-checks CUDA processes but not CPU load. The torch-vs-Warp choice rests on a 5 % tie band
  (`choose_path`, :408-417) and a single run each, so concurrent CPU work after preflight can flip the path and bias
  the C1 projection silently. **Fix:** re-check (and record) load1 before each GPU process; mark timing invalid / abort
  above 3.0. Operationally: OPS-2 for the whole run.
- **P2-5 B0 numbers are not C1 numbers.** VRAM peak comes from 20 epochs, a random policy, no in-view starts
  (C1: `VNEXT_START_OBSERVE_FRAC=0.25`), so FINAL/OBSERVE paths and long-run allocator growth are not covered: a V pass
  is a floor, not a C1 guarantee. Step time includes `VNEXT_PROFILE=1` (a `cuda.synchronize` at each of the six stage boundaries
  per observation, `navrl_vnext.py` `_tick` in `observe`) and the digest / stats I/O (GPU->CPU copy + 128 SHA-256 + JSON per step), which C1 refuses,
  so it is biased upward; the 1.108 wall/step factor is borrowed from S3-W (different network / update). **Fix:**
  report V as "fits at 20 epochs in this configuration"; give C1 its own in-run VRAM guard / early abort; label the
  projection as upward-biased; compute wall per epoch directly from process timestamps as a second figure.

### P3

- **P3-1 RSS watchdog double-counts.** `pgrep -P $RUN_PID` (the python child of `timeout`) and
  `pgrep -f .../vnext_entry.py` (matches `timeout` and the same python) are summed (`train_vnext_c.sh:168`):
  effective cap ~12 GB, not 24 GB. Low risk for B0; fix (dedupe PIDs) before C1.
- **P3-2 Bounds outside the launcher.** B0-E has a timeout but no memory cap (`run_process`, `vnext_b0_run.py:567-572`).
  The 2 h whole-driver cap exists only in the launch command; on an outer kill no `summary.json` is written and the
  launcher's inner `timeout` process group (own pgid) keeps the current Isaac process alive up to its 0.25/0.5 h cap.
- **P3-3 Dry-run refusal checks are state-dependent.** `b0e_refusal` / `launcher_refusal` expect a refusal caused by an
  uncommitted prereg or dirty tree (`vnext_b0_run.py:785-808`). On a clean committed tree (the real launch state) both
  are False and `dry_run_ok` is False (author's clean-clone run confirms); prereg section 9 "the entry must refuse
  before Isaac Gym" does not hold there (it fails at the Isaac import on hidden CUDA instead). Harmless; reword.
- **P3-4 Unrecorded inherited environment.** `child_env` strips only `VNEXT_*` / `NAVRL_*` (:386-393). An operator's
  `AERIAL_RL_PLAIN_STATS=1` would switch the dashboard format and break `STEP_TIME` (-> `epochs_seen=0` ->
  `B0_FAIL_RUN`); `PYTORCH_CUDA_ALLOC_CONF` would change VRAM. `run_config.json` does not record the environment.
  Launch from a clean shell; record `env` in `run_config.json`.
- **P3-5 A crashed or wall-capped T-GT3 process has no label of its own.** `evaluate` ignores `tgt3_runs[*].verdict`; a
  crash before k = 33 reads as `B0_LIMITED_NONDETERMINISTIC` (twin) or `B0_LIMITED_GT_CONTROL`. Results review should
  name the cause.
- **P3-6 `move` perturbation size is not recorded.** The target moves only when the two best candidates are both
  occluded and clear (`navrl_vnext.py:1032`, almost always true), and far bars (> 21 m) exist only for starts near the
  arena edge in a 40 m arena (:971). Coverage counts include envs where nothing changed. Record per-env "target moved /
  bars shifted" counts (non-vacuity), e.g. in the digest or `[vnext]` line, in a later version.
- **P3-7 `farbar` stops more than needed.** `far_bars` includes unshifted bars at 20-21 m and is measured from the
  robot position while `farbar` uses the camera origin 7.5 cm ahead (:961 vs :784), so the scan's rotation alone can
  trigger a stop. Costs `move` coverage only (LOW_COVERAGE risk, not a false PASS).
- **P3-8 VRAM poll has no coverage floor.** `poll_samples` is recorded but not gated (`window_peak`, :208-210); add a
  floor (e.g. >= 80 % of duration / 0.25 s) or check it at review.
- **P3-9 C1 guard is weak in the launcher/entry.** `--kind c1` is accepted with any committed preregistration,
  including this B0 file (`train_vnext_c.sh:49-50`, `vnext_entry.prereg_problems`). Not reachable from the B0 driver,
  but C1 is not approved (D-2026-12-01-3): bind the kind to its preregistration before C1.
- **P3-10 Minor.** `nonfinite` is a substring test for "non-finite" anywhere in `train.log` (:290; conservative);
  the pin table does not list every executed file (aerial_gym core, `pretty_train_stats.py`, `navrl_import_origin.py`),
  the clean-tree + HEAD check binds them, so section 15 item 2 overstates; torch smoke always precedes Warp (order /
  thermal bias within the 5 % tie); `checkpoints_written` globs `*<tag>*` and would include leftovers of an earlier
  attempt with the same seeds; budget 75 min (up to ~2 h wall) vs the user's "minutes" wording: tell the user the
  expected 35-40 min before launch.

## Answers to the four questions

1. **Harm / unapproved run:** none found. Max 20 + 2 epochs, launcher and entry cap b0 at 50; one `last_*` checkpoint
   per process in git-ignored `runs/`, never used; outputs outside the repository; GT perturbations only after the
   emulator on critic copies or in the simulator; timeouts, crash counts and the GPU budget per process; no C1 path.
2. **Clean clone:** works (author's clone run: all repository checks pass, entry reaches Isaac Gym). Paths are relative
   to the file location except the default interpreter and `~/motar_tmp/.../mask_library_v1.npz` (hash pinned in the
   table, checked by B0-M and the wrapper). Blocked today only by OPS-1/OPS-2.
3. **Non-vacuity:** E1 (+1 deg pitch), E2 (half-voxel, classifier control), twin gating, `det`, `differ`, move coverage
   are sound. Gaps: P2-1 (scan-only window), P2-2 (missing stats), P3-6 (perturbation size), P3-8 (poll floor).
   VRAM limit 7,444 MiB is derived in consistent units (whole-GPU used vs capacity - 400 MiB); note S3-W's polled
   7,500 MiB would fail it, so `B0_FAIL_VRAM` is a realistic outcome. Path rule is sound given P2-4.
4. **Misleading for C1:** P2-1, P2-4, P2-5 (and P3-1 for the C1 launcher).

## Dry run (reviewer, this worktree, `CUDA_VISIBLE_DEVICES=""`, nice 10)

`tools/vnext_b0_run.py --dry-run --out ~/motar_tmp/vnext_20261130/b0_review_r1/dry_run_reviewer` -> exit 0,
`dry_run_ok: true`: poller 5/5 samples; B0-M PASS `centre`; B0-E on Warp's CPU device E_PASS (490 s under load 8.6);
B0-E `--device cuda:0` refused (dirty tree); launcher -> entry refused before Isaac Gym (dirty tree); synthetic
labels pass / gt_leak / twin_fail / vram_over / host_fault / det_silent -> B0_PASS / B0_FAIL_GT /
B0_LIMITED_NONDETERMINISTIC / B0_FAIL_VRAM / VOID_HOST_FAULT / B0_LIMITED_GT_CONTROL (all as expected). Preflight
problems recorded: worktree not clean (3 untracked order-check paths), load 8.63 > 3.0 (OPS-1, OPS-2). Note P3-3: these
refusal checks pass only because the tree is dirty; on a clean tree they read False. Log: `dry_run_reviewer.log`.
