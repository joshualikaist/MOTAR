# R3 canonical raw-data review (r3b successor analyzer), 2026-12-02

- **Reviewer:** Claude Code (claude-opus-5-5). Did not author the R3 run or the r3 analyzer.
- **Verdict: raw integrity PASS.** 2,587 of 2,587 checks passed, 0 failed. Kernel fault count 0 → 0. CPU only; no
  torch/model loads.
- **Binding:**
  - The run was measured at `d5e8aa73`. HEAD `f5b9521b` descends from it.
  - The only changes since are `WORKLOG.md`, `docs/EXPERIMENTS.md` and `docs/evidence/.../TRAILING_CLOSEOUT_2026-12-02.json`
    (docs only), checked by `git diff --name-only`.
  - The original r3 analyzer is unchanged; r3b differs only in this binding, its output directory and the reviewer and
    usage fields (diff in AUDIT_MANIFEST.json).
- **R3 outcome, independently recomputed from the trace:** success 4, contact 0, crash 0, timeout 4 over 8 envs
  (20 bars, seed 106).
  - Terminal times match the recorded t_end: 0 mismatches, max |Δ| 2.8e-6 m (distance) and 1.8e-7 m/s (speed) at the
    judge step.
  - Successful hold sequences reach hold = 10 (1 s at 0.1 s), as the follow rule requires.
- **Failures:**
  - env0, env2, env4: never detected; at the terminal step they are in SEARCH (mode 0) with a zero velocity request.
  - env6: detected at 43.0 s; minimum distance 0.995 m; timeout.
  - Detected envs: 4 of 5 succeeded.
- **Limits (from the analyzer):**
  - Obstacle geometry and post-state visibility are not in the trace, so crash and visibility inputs are bookkeeping
    checks only.
  - This is one 8-env exploratory cohort, not a qualification.
