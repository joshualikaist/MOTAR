# Pre-run review r2: Isaac reward-ordering v3, fix round after r1

- **Reviewer:** Claude Opus 5.5 (`claude-opus-5-5`), the same reviewer as r1, re-reviewing.
  - Read-only on every input, CPU only, capped; wrote only to this folder.
  - No GPU, no repository edit, no commit.
- **Date:** 2026-12-01
- **Under review:**
  - local commit `5f83a55` on top of `e95ec73`; it changes only `tools/vnext_order_run.py`,
    `tools/vnext_order_analyse.py`, `tests/test_vnext_order_tools.py` and `WORKLOG.md`;
  - the draft `~/motar_tmp/vnext_20261201_codex/v3_prep/prereg_vnext_isaac_order_v3_DRAFT.md`, SHA-256
    `60d3b2fe027328717edf65d63f709eff4d10facfefaff66d1f4275f3feaa5d32`;
  - the new evidence: `v3_prep/tests/order_tools_tests_r3.log` and `v3_prep/bench_stage0_2x40/`.

## Verdict: **GO**

- Every r1 P1 and P2 is closed, in both the code and the draft. The fixes for the r1 P3s are correct.
- No new P1 or P2 was found. The four new P3 notes below are wording or provenance tidy-ups; none blocks committing the
  preregistration.
- Launch still needs three things, as the draft says:
  - the pin table filled at commit;
  - a clean clone and a `df -B1` re-check per §7a;
  - the user's renewed explicit approval.

## Checks I ran myself

| Check | Result |
|---|---|
| Ordering-tool tests at `5f83a55` (clean tree), CPU, `CUDA_VISIBLE_DEVICES=""`, `ulimit -v 17825792`, cores 6–15, `timeout 1200` | **41 tests OK in 47.7 s** (`tests_run_r2.log` in this folder) |
| Pins | `git show 5f83a55:tools/vnext_order_run.py` = `46700ad41aba4577e597c21071138376c0ab846c5d1a32272fa2e1dd624561c4`. `…/vnext_order_analyse.py` = `dbab9bebc99f192f25bf252fd29dda1922c192e5eae00b88d56f2e6b8d66d06f`. Both equal the draft (C9, §6). `e95ec73..5f83a55` touches no other pinned file, so the other 33 source pins and the 3 B0 evidence hashes remain identical to v2 §15 (as verified in r1). |
| `compute_projection` replayed on run2's real Stage 0 (`isaac_order_run2/stage0`, seed set patched in memory only to read its 69701/69711 files) | compute_s **2,847.238 s**, identical to run2's `stage1_projection.json`. E0 = 540.6 s (the same). No cool-down events, so W = 30 s and total 3,988 s, `COMPUTE_QUALIFIED`, no drop. With `--drop-63003` requested: `HOLD_STAGE1`, a correct refusal because the drop is not needed. |
| Bench `stage0` smoke `bench_stage0_2x40/analysis.json` | V2 `full_length_batches` = the four FINAL_*_69731 batches. `unfinished_in_full_length_batches` = {}. 8 censored-batch entries are allowed. V4 shares are 1.0 with `margin_ok` true for FINAL_060/075. The `batches.jsonl` hash `80e7b5cc…` equals its `SHA256SUMS_analysis` line. |
| Disk | Free **2,638,897,152 B**, above the §7a minimum of 1,548,149,941 B and the recommended 1.75 GB. |

## Closure of the r1 findings

| r1 | Status | Evidence |
|---|---|---|
| P1-1 disk | **CLOSED** | §7a adds the full arithmetic: clone + Stage 0 outputs + Stage 1 preflight + analyses = 1.548 GB minimum, 1.75 GB recommended, re-checked before the clone and before each stage. §8 makes it a release condition. Free space is now 2.64 GB. The runner preflight stays fail-closed. |
| P2-1 compute rule | **CLOSED** | Implemented as `compute_projection` (`tools/vnext_order_run.py:1473-1524`). The `v3` launch calls it and refuses unless it returns `COMPUTE_QUALIFIED` with the requested `--drop-63003` (`:1584-1595`). It writes `stage_projection.json` exclusively. `project` is a separate CLI with no side effects. W = max(30 s, median of the OK waits excluding the first), fixed before measurement and robust to one long wait. The draft C5 gives the worked total (≈ 78.5 min) and the break-even W values (79.6 s without the drop, 107.7 s with it). Tests cover the median, the excluded first wait, E0, compute, drop order, requested-drop match, the floor and a HOLD case. |
| P2-2 mixed-length Stage 0 | **CLOSED** | `test_mixed_length_stage0_v2_v4` has the positive case (censored envs in 120-step batches) and the negative case (an unfinished env in a 600-step batch gives V2 false and ORDER_INVALID). The bench `--stage stage0` smoke exercised `run_one`'s per-batch `--max-steps` and the recorded `batch_max_steps` (40 ×8, 600 ×4). Its bench use of 69721/69731 is disclosed in C4. |
| P3-1 B0 wording | **CLOSED** | C9 now states that it *is* the step-5 B0 amendment decision: no rerun, receipt unchanged, v2 §17.3 precedent. |
| P3-2 provenance | **CLOSED** | `write_analysis_sums` binds `batches.jsonl` (`tools/vnext_order_analyse.py:987-989`). Qualification verifies `summary.json`, `analysis.json` and `batches.jsonl` against `SHA256SUMS_analysis` (`tools/vnext_order_run.py:1423-1429`). A missing hash file raises `OSError` and is refused as unreadable. Tested both ways: changed after the analysis → refused; re-bound → qualified. |
| P3-3 Stage 0 floor | **CLOSED** | C3a: each FINAL control must reach ≥ 95 % in Stage 0 (`STAGE0_V4_MIN_SHARE`, `:1430-1434`). It reads the hash-verified `analysis.json`. `not x >= 0.95` also rejects None and NaN. Tests: 0.93 refused, 0.95 qualified. It is stricter than before, fixed before measurement, and the residual risk is stated. |
| P3-4 stall / idle | **CLOSED** | The idle start rule (1-min load ≤ 1.0, `IDLE_LOAD_START_MAX`) applies to a non-resume launch of the interpreted stage. It is checked among the launch problems, i.e. before the output folder is created. A refusal therefore leaves nothing behind, uses no seed, and a plain relaunch works. It does not conflict with the cool-down: start ≤ 1.0 is stricter than the per-batch ≤ 1.5, so the first wait is normally 0 s. Skipping the rule on `--resume` is correct, because the original deadline still applies. Tested: 2.0 refused, 0.2 accepted. |
| P3-6 cosmetic | **Mostly closed** | The docstring now says `plan --stage v3`. The test fixture name `HOVER_69701` remains (harmless). |

## Interplay checks on the new paths

- **`--drop-63003`:**
  - The selection takes the no-drop projection first. A requested choice that differs from the selection is refused.
    So `--drop-63003` can be used only when the no-drop total exceeds 90 min. This matches v2's "drop 63003 first,
    only if needed".
  - The opposite case is also handled: if the projection needs the drop and the flag is missing, launch is refused, and
    the totals printed in the message tell the operator what to do.
- **Resume:**
  - The projection is recomputed from the unchanged, hash-bound Stage 0 files, so it is deterministic.
    `stage_projection.json` is not rewritten.
  - A change of `--drop-63003` on resume is still refused through `plan` in the resume keep list.
  - The idle-start rule is skipped and the original deadline is restored.
- **Hash checks vs a later write:** nothing in the `v3` launch writes into the Stage 0 folder, so the binding of Stage 0's
  `batches.jsonl` cannot break legitimately.
- **Order of checks:** the projection is computed only when qualification has no problems (`if interpreted and not qp`).
  A failed qualification therefore cannot fall through to a projection on unverified files.

## Findings (P3 only)

**P3-a. `stage_projection.json` is not bound by any hash file.**

- It is created with exclusive create, but neither `SHA256SUMS_v3` (npz, episodes JSON, `run_config.json`) nor the
  `v3` `SHA256SUMS_analysis` binds it.
- Fix: bind it in the record commit, as run2 did with its projection file, or add it to the runner's
  `SHA256SUMS_<stage>`. Any such change would alter the bytes and need new pins, so the record commit is the simpler
  place.

**P3-b. The refusal message is misleading when only the drop choice mismatches.**

- Location: `tools/vnext_order_run.py:1591-1595`.
- When the totals fit but the requested `--drop-63003` differs from the selection, the message still says "projection
  not within 5400 s". The printed totals make the real cause recoverable.
- Cosmetic; no fix needed before launch.

**P3-c. The `project` CLI accepts the spent stage `stage1`** (`:1874-1876`). It is print-only and harmless.

**P3-d. Draft wording.**

- The header's "Source base" still names only `e95ec73`. Add `5f83a55`, the fix round.
- §7 step 3's "qualifies only with V1-V4 true (C3)" should also name C3a's 95 % floor and C7's hash check, both of
  which the runner enforces.
- Operator note for §7: the idle-start check runs right after the CPU-heavy Stage 0 analysis, so expect to wait for the
  load to fall to ≤ 1.0 before the `v3` launch is accepted.

## Summary

- **GO.** Every r1 finding is closed in both the code and the draft, and the 41 tests pass on a rerun.
- The pins in the draft equal the bytes at `5f83a55`. The projection reproduces run2's numbers exactly.
- The checks of `--drop-63003`, resume, the idle-start rule and the hash checks found no bug.
- Remaining before launch, as the draft states:
  - pin table filled at commit;
  - clean clone, with `df` re-checked against §7a;
  - the user's renewed explicit approval.
- Four P3 tidy-ups remain, none blocking.
