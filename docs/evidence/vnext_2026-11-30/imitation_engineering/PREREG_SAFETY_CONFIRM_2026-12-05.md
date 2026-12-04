# Confirmatory A/B of the safety-filter fixes (a)+(b) as teacher default — preregistration, 2026-12-05

Status: **PREREGISTERED** (committed before any run of this unit; independent review before the first run). Decision
D-2026-12-05-2 (user, "ㄱㄱ"): (a)+(b) becomes the teacher default only if a preregistered confirmatory A/B on seeds not
used before meets its rule. This file fixes that rule. Usage: USAGE_UNKNOWN. Branch `vnext/safety-confirm` from vnext/dev
4cf43f1c (worktree `~/motar_tmp/vnext_safety_confirm_20261205/wt`); outputs under `~/motar_tmp/vnext_safety_confirm_20261205/`.
The agent running this unit does not change any default; it reports the verdict (the coordinator acts on it).

## Claim under test

"(a)+(b) as the teacher default does not lower success and does not raise safety events", for the canonical vNext
teacher in the bench (R6 + target keep-out 2.0 m, scan_confirm_handoff, fallback_tiebreak off), at 20 and 205 bars,
teacher arms `normal` and `gt_search`, under the current outcome rules (SAFE_MISS closing gate D-2026-12-04-7 on).
(a) = `FilterConfig.brake_model="first_order"`; (b) = `FilterConfig.target_escape_priority=True`
(`motar_vnext/safety_filter.py`, module docstring "Opt-in fixes"). Prior evidence (DEV, seeds 102/103):
`SAFETY_FIX_AB_2026-12-05.md`. This test does not cover (b) on the deployable track path (NOT_TESTED, D-2026-12-05-2).

## Design

- **Arms:** OFF (code defaults) vs AB (`brake_model="first_order"`, `target_escape_priority=True`). Nothing else differs.
- **Seeds: 110, 111, 112, 114.** Records were searched for every vnext seed (`~/motar_tmp/vnext_*` PLAN/JSON/MD/scripts
  and `docs/evidence/vnext_2026-11-30`, `WORKLOG.md`): 102–109 were used by earlier teacher cohorts (CPU N = 8,
  seeds 102–109) and 113 appears in seed lists of the 2026-11-30 unit; 110, 111, 112 and 114 have no hit (the same
  search finds 104 in 128 files, so it is not blind).
- **Cells:** 20 and 205 bars × 4 seeds × teacher arms `normal`, `gt_search` = 16 cells per filter arm, 32 runs,
  1,024 episodes per arm. CUDA, N = 64, 60 s episodes. The two arms of a cell share seed, N and device, so they draw the
  same static scenes (checked: bar positions and radii must be identical, else INVALID).
- **Runner:** `sf_runner.py` (sha256 72f321c6…2c4e) = the DEV unit's runner (only its docstring header differs),
  `make_plan_sf.py` (023189cd…34f5), `run_job_sf.sh` (4a1d5932…62ec), `sched.sh` (2df0ec09…4177), capwatch
  (`~/motar_tmp/vnext_newrule_cohort_20261204/capwatch.py`, 12e1f370…10f4). The runner asserts the outcome defaults incl.
  `safe_miss_closing_gate=True, safe_miss_max_closing_mps=0.05`, fails closed unless every `motar_vnext` / `aerial_gym`
  module resolves inside the worktree, and prints `motar_vnext.__file__`. TF32 off.
- **Analysis:** `analyze_confirm.py` (sha256 0affa1a3…d5e5, `--selftest` passes), in the unit folder; the record binds it.

## Rule (fixed now; reported exactly as computed)

Pairs are (cell, env): 1,024 pairs.

- **S1 — success non-inferiority.** Δ = (successes_AB − successes_OFF) / 1,024. Non-inferior if **both** 95 % lower
  bounds are ≥ **−3 pp**: (i) a cluster bootstrap over the 16 cells (resample cells with replacement, 20,000 resamples,
  `numpy.random.default_rng(20261205)`, 2.5th percentile of Σ cell differences / Σ cell episodes) — robust to the
  dependence between envs of one run; (ii) Newcombe's paired score interval (method 10, Wilson limits) on the pooled
  discordant counts. Why −3 pp: the largest loss the user accepted in the DEV plan for a safety change (DEV rule
  "SUCCESS not more than 3 pp below OFF"); about the half-width of the expected interval, so a true Δ of 0 passes with
  moderate probability and a true Δ of −3 pp cannot pass.
- **S2 — safety events.** SE = CRASH + TARGET_COLLISION, pooled over the 16 cells. Required: **SE_AB ≤ SE_OFF**.
- **S3 — obstacle safety** ("obstacles must always be avoided"): **CRASH_AB ≤ CRASH_OFF**, pooled.
- **Small counts.** S2 and S3 are plain count comparisons, no test statistic: with the DEV rates about 10 events per
  arm are expected, too few for a rate claim. They can show that AB did not produce more events, not that it produces
  fewer. If SE_OFF + SE_AB < 4 the record flags `safety_events_low` next to the verdict. An exact one-sided binomial
  P(X ≥ SE_AB | SE_OFF + SE_AB, ½) is reported as description only. Every event is listed with cell, env and time.
- **Validity (else INVALID, no verdict):** all 34 runs (32 + 2 known-bad) end without error; kernel fault count equal
  before and after each run (a rise voids that run: kept, recorded, rerun only after the host is checked, and the rerun
  goes to a new folder); TF32 off; worktree code resolved; static scenes identical within each pair; the known-bad
  control reproduced (below).
- **Verdict:** **CONFIRMED** if S1, S2 and S3 hold; **NOT_CONFIRMED** otherwise (failed criteria listed); **INVALID**
  if validity fails. Until the record's review is done the verdict is reported as CONDITIONAL at most (AGENTS.md).
  Per-density results are descriptive only; the rule is the pooled one.

## Known-bad control (claim scale) and rule sensitivity

- **Known-bad runs:** OFF re-run, same runner and launch script, of the DEV cells 205 bars seed 102 `normal` and 205
  bars seed 103 `normal` (CUDA N = 64). Required: env 10 of s102 is CRASH (O1, 22.3 s in DEV) and env 10 of s103 is
  TARGET_COLLISION (T1, 11.0 s in DEV). This shows that the runner, the flags and the outcome rules still produce and
  count the safety events the fixes address. If either is not reproduced the unit is INVALID.
- **Rule sensitivity** (computed on the measured OFF outcomes, must all be as stated, else INVALID): OFF vs OFF passes
  S1–S3; OFF vs OFF with 31 successes (3 % of 1,024) turned into timeouts fails S1; OFF vs OFF with one timeout turned
  into a TARGET_COLLISION fails S2; with one turned into a CRASH fails S3.

## Pairing caveat

Episodes are **scene-paired, not route-paired.** `moving_target.GTRouteTarget` draws every env's target route from one
shared numpy RNG and steps only live envs, so when an env ends at a different step in one arm, later routes of other
envs can differ. The record reports, per cell, how many envs kept an identical target trajectory up to the earlier of
their two terminations. S1's cluster bootstrap does not rely on per-env independence; the Newcombe interval does and is
the second, not the only, bound.

## Execution

1. Commit this file; independent review (Agent, Claude Opus 5.5, neutral wording); fix any P1 and commit before the
   first run. Review copy → `REVIEW_SAFETY_CONFIRM_r1_2026-12-05.md`.
2. **Smoke** the exact launch path (`sched.sh` → `make_plan_sf.py` → `run_job_sf.sh` → capwatch → `sf_runner.py`) with
   scope `SAFETY_CONFIRM_SMOKE`: one OFF and one AB job, 205 bars seed 110 `normal`, 30 steps. Smoke runs are excluded
   from the analysis (scope check) and kept in `runs/smoke/`.
3. Full set: the 2 known-bad runs first, then the 32 cells, all with scope `SAFETY_CONFIRM_PREREG` /
   `SAFETY_CONFIRM_KNOWN_BAD`. No other runs. No rerun after seeing results; no change of the rule after any run.
4. Analysis with `analyze_confirm.py`; record `SAFETY_CONFIRM_2026-12-05.{md,json}` next to this file; WORKLOG and
   `LINEAGE_NOTES.md` appended; local commit only.

## Machine rules

≤ 4 CUDA compute processes machine-wide (a remote-desktop process holds one); a run starts only if ≤ 3 are present and
≤ 5,200 MiB is in use, re-checked before each start; at most 3 own runners. One core per run from {0–3, 6–11} (never
4/5). capwatch (process-group RSS 12 GiB, whole-GPU 7,444 MiB), `timeout -k 5 3600`. Verified launches (PID and log).
Kernel fault counts before and after every run. Compact outputs (no belief tensor); about 7 GB free disk.
