# Independent review: fractional benchmark terminal timestamps

**PASS for the narrow P2 repair. No open finding in this scope.** Reviewer: fresh-context delegated Codex `/root/teacher_diagnostic_audit`; exact runtime model **UNKNOWN**. Reviewed working diff over HEAD `eedae5274497d1b158c3f1ad99673cb901560290`, branch `vnext/dev`. This is a source/CPU regression review, not teacher qualification or a GO/training decision.

The actual tracked source diff changes exactly one initialization:

```python
t_end = torch.full((N,), float(cfg.episode_s), dtype=p.dtype, device=dev)
```

The old initialization inferred integer dtype from JSON integer episode duration. The new initialization explicitly uses the existing floating position dtype; subsequent `torch.full_like(t_end, t + cfg.dt)` therefore preserves fractional terminal times for integer and floating episode durations. All occurrences of `t_end` in the actual benchmark are initialization, terminal timestamp assignment and returned output. It never feeds dynamics, target motion, outcome judgement, rewards, alive state or control. Thus this change cannot alter outcome or motion through a timestamp feedback path.

The new test runs the actual CPU benchmark twice with the same scene/seed and integer1 versus float1.0 duration, an early two-step horizon, and verifies TIMEOUT, two alive steps, floating `.2` terminal time, and matching outcome/distance/clearance/detection-time outputs. I independently ran this test under CPU10, nice10, one thread, CUDA hidden, VM4GiB and timeout30s/kill5s: **1 test PASS, 0.407s**, exit0 (`test.log`). These are synthetic static hover conditions chosen to isolate timestamp representation, not evidence of moving-teacher performance.

The supplied external negative-control source `time_fix/old_bench.py` has SHA-256 `3c08a6d57bdcfe8c33db2ebf4c38b1340a040203e817d8791bffdb0855097046`, exactly equal to `git show HEAD:motar_vnext/bench.py`. The supplied `old_regression.log` records the expected failure at the floating-dtype assertion and a float-duration positive-control annotation. I verified its source identity and read its log; I did not independently rerun that old-source harness. The old code's dtype inference and its earlier measured integer timestamps directly establish the original failure mode.

P2 is resolved for future runs using this reviewed source. Previously recorded integer `t_end` metadata and original measured HEAD `86823708` outputs remain unchanged; use the prior independent event-step-derived times when describing those runs. This does not retroactively correct old raw outputs or validate the integrated teacher closed loop.

Inherited usage state remains the root's explicit user44% snapshot at 2026-12-02T06:06:15.474642+00:00, not live telemetry. Only external review files were written. CPU work ended before root was notified that the host was released.

## Git Traceability

Branch `vnext/dev`; Base SHA `eedae5274497d1b158c3f1ad99673cb901560290`; New Commit SHA none (root owns integration). Reviewed Changed Files: `motar_vnext/bench.py`, `tests/test_vnext_bench_time.py`. Reviewer writes: this external report, test log and manifest only. Tests: targeted actual CPU regression1PASS. Working Tree: the two expected root-owned modified/untracked paths at test completion. Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity: no old outputs, models or checkpoints modified or loaded.
