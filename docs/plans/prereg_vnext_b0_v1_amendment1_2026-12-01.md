# B0 GPU smoke — amendment 1 (2026-12-01): reading rules and launch, text only

- **Status:** NOT_RUN at commit. Written before B0 is launched. Amends `prereg_vnext_b0_v1_2026-12-01.md` (not edited).
- **Why:** independent pre-run review r1 (Claude Opus 5.5, read-only; copy
  `docs/evidence/vnext_2026-11-30/REVIEW_b0_prerun_r1.md`): **GO_WITH_FIXES**, no P1. The blocking items were operational
  (OPS-1 shared worktree not clean; OPS-2 host load). The P2 items are answered here as reading rules, without code
  changes, so the pin table of v1 §12 stays valid.

## 1. Launch (OPS-1, OPS-2)
- **Deviation from v1 §9:** B0 is launched from a clean clone of `1cf065d`
  (`~/motar_tmp/vnext_20261130/b0_clone/clone_1cf065d`), not from the shared worktree, which holds another session's
  untracked files. The clone passes the clean-tree, pin, PYTHONPATH/`aerial_gym` origin and entry checks (dry run
  `~/motar_tmp/vnext_20261130/b0_clone/dry_run_clone/`).
- Other sessions' CPU jobs are paused before launch; the launch waits until the 1-minute load is <= 3.0. The load is
  read and recorded before every GPU process by the operator (`uptime` lines in the launch log), because the driver checks
  it only at preflight (review P2-4). A load above 3.0 at any GPU process makes that process's step time
  LIMITED_VALIDITY in the report.

## 2. Reading rules (review P2-1..P2-3, P2-5)
- **T-GT3 scope (P2-1):** the GPU comparison covers observations 1..33 (3.3 s), all inside the start-up SCAN (~4 s).
  Every T-GT3 claim reads "start-up scan phase only". SEARCH, CONFIRM, OBSERVE and FINAL are covered by the CPU test
  T-GT2 (`tests/test_vnext_isaac_wrapper.py`, `VNEXT_SCAN=0`). A GPU T-GT3 over those modes goes into the next
  preregistration that runs Isaac (the ordering check or C1).
- **Missing obs-stats (P2-2):** if any smoke's `stats.json` is missing, rule O is **not met**, whatever the driver label
  says; the results review applies this.
- **CUDA out-of-memory (P2-3):** an OOM in any `train.log` counts as a V failure (B0_FAIL_VRAM and the fallback ladder
  as v1 states), whatever the driver label says; the results review applies this.
- **B0 numbers vs C1 (P2-5):** B0's VRAM peak is a floor for C1, not a guarantee (20 epochs, random policy, no in-view
  starts); C1 needs its own in-run VRAM guard. B0's step time includes profiling synchronisations and digest I/O and is
  biased upward; the C1 projection says so.
- P3 items are recorded in the review copy and are fixed before C1 (RSS watchdog double count, kind-to-prereg binding,
  environment stripping), not before B0.
