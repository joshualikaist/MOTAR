# X1 memory benchmark — amendment 2 (2026-11-30): reporting rules and launch plan, text only

- **Status:** NOT_RUN at commit. Written before the sealed seeds 61001–61032 are opened.
- **Amends:** `prereg_vnext_x1_v1_2026-11-30.md` (v1) and `prereg_vnext_x1_v1_amendment1_2026-11-30.md`
  (amendment 1). Neither file is edited.
- **Why:** the independent pre-run review r2 (Claude Opus 5.5, read-only;
  `~/motar_tmp/vnext_20261130/x1/review_prerun_r2/REVIEW.md`) returned **GO_WITH_FIXES** with no P1 and six P2 items
  to fix or accept in writing before opening. This file accepts them in writing and fixes the reporting rules.
- **No code change.** The pin table in amendment 1 §12 stays valid and is still the one the runner reads. If code ever
  changes, a new amendment carries new pins and the runner is pointed at it; amendment 1 is never edited (review r2
  P2-6).
- **Dev evidence the reviewer produced on the pinned bytes** (dev seeds 69401–69432, 32 episodes, all 26 cells):
  validity VALID; Stage A and E0 no event; both known-bad controls FAIL; Stage B NONE FAIL, STALE and REPOSE no event;
  coverage 33/32/25 bars per trajectory type and 26 jump episodes. These are development numbers, not results.

## 1. Stage B effective sample (r2 P2-1)
- n_B = the number of episodes with at least one GT-occupied point inside a post-jump window. This is the code's
  definition (amendment 1 §5, §7.3). Where amendment 1 §6 words it differently, this definition wins.
- The report gives n_B and the zero-event episode bound 1 − 0.05^(1/n_B) for every Stage B arm.
- If n_B < 20, every Stage B label is reported with the suffix **LOW_POWER**, and no handling arm is recommended for
  adoption from X1 alone.

## 2. What Stage B can show (r2 P2-2)
- The simulated jump detector finds every jump at the step it happens (amendment 1 §8). Under that idealisation
  neither STALE nor REPOSE can produce a false-free point, by construction, not only REPOSE.
- Stage B therefore tests the handling pipeline under ideal detection, not the detector.
- If B_NONE does not FAIL, Stage B is reported as **NOT_INFORMATIVE**, never as HANDLING_NOT_NEEDED.
- If no episode has data in a post-jump window, Stage B is reported as **NO_DATA**, not NO_ARM_PASSES.
- The paired STALE − REPOSE_EST post-jump conservatism difference is reported with its CI as a design input. It
  decides nothing by itself.

## 3. Stage A ranking (r2 P2-3)
- The runner's printed CANDIDATES are raw output. The report re-ranks the τ = 10 s (map, resolution) pairs by these
  rules, applied to the per-cell numbers the runner writes:
  - conservatism differences below **1.0 pp** are ties;
  - among tied pairs the cheaper ranks first: fewer depth pixels (78×58 before 156×117), then coarser voxels;
  - the two recommendations come from **different maps** (M-a / M-b / M-c) where both pass.
- Stage A discriminates conservatism and cost, not risk (amendment 1 §4). The report says so next to the result.

## 4. Void or invalid run (r2 P2-4)
- **VOID_HOST_FAULT** (the kernel crash count rose): the attempt is recorded as ABORTED with its kernel log. Exactly
  one rerun is allowed, after the host count is stable, on the replacement seed range **62001–62032**, into a new
  output folder.
  - The runner's sealed guard covers 61001–61032 only. The rerun command is written into the WORKLOG before launch,
    with the same settings, and is reported as the sealed rerun.
- **INVALID** (validity rules): reported as INVALID with the failing rule. No rerun under this preregistration.

## 5. Suite before opening (r2 P2-5)
- Before the seeds are opened, the full PUBLIC_CPU suite (`tools/run_tests.py`) runs in a clean clone of the commit
  that holds this file.
- Condition to open: no failing test that does not also fail on `ab79944` (the last published commit) in the same
  clean-clone environment. The two lists are compared with `comm`, as `tools/daily_publish.sh` does.
- If the condition fails, the seeds stay closed and the failure is reported.

## 6. Launch (r2 P3 items)
- **Where:** from a clean clone of the commit holding this file, so the uncommitted work of other sessions in the
  shared worktree cannot reach the run. The clone path is the module path the runner records.
- **Output:** a new, empty folder, created and checked empty before launch, so a bad `--out` cannot lock the seeds
  (the marker is created before the output checks; r2 P3).
- **Caps:** `ulimit -v` 16 GB, `timeout -k 60 3h`, cores 18–21, `nice -n 10`, `CUDA_VISIBLE_DEVICES=""`. The host crash
  count is recorded before and after.
- **Command:**
  `--stage all --envs 32 --seed-base 61001 --episode-s 30 --out <empty folder>`, no `--cell`, no `--allow-cuda`.

## 7. Report wording (r2 P3)
- Secondary metrics are descriptive. Their PASS/FAIL fields decide nothing.
- The drift ×10 information arm was almost invisible at 1.0 m in the dev run (3 points in 1 of 30 episodes). The report
  says that X1 cannot detect drift-caused false-free space even at ten times the DECLARED drift.
- "The filter grid" means the R4/R5 inflated grid at commit `5a0aa4b`, not filter v2, which was in development at the
  time of this file.
- The conservative mean bound is a heuristic, not a confidence limit; the report calls it a bound.
- `motar_vnext/__init__.py` is not pinned. It is unchanged since `3df7ca4`, and its SHA-256 goes into the report.
