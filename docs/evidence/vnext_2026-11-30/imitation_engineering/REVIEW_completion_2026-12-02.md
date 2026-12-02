# Independent review of completed teacher64 DEV record

Reviewer: Codex delegated `publish_audit` worker; exact model identifier is not exposed to this worker. Read-only audit of actual fixed plan, source snapshot, eight completed raw JSON cohort records, external aggregate and committed `abd2f2a` completion JSON/Markdown. No source, raw result, checkpoint or repository file was changed. No rerun, GPU use, push or merge.

**Audit verdict: PASS**, scoped to arithmetic, cohort completeness, preserved source/plan bindings and the published negative interpretation. No P1/P2 finding in the completion record. **Teacher verdict remains NOT_QUALIFIED**; this audit gives no GO or C1′ readiness.

## Independent recomputation

The auditor checked the 27 entries of `candidate_snapshot_r2/SOURCE_MANIFEST.json` against actual snapshot bytes: zero mismatches. Its SHA256 (`79a7253628ec18ba105ab114bd159f5bffef8217a2dd1a635397579bb5b97f25`) matches the prospective `candidate_r4/DEV_PLAN.json`, each raw record, the external completion and committed completion. Plan SHA256 (`ff98e355de74d7b6c5dd783dfe24701e8447ed8bb79748943f8bd233f0e880d7`) and all eight raw-file SHA256 values also match.

For each seed102–109, eight terminal `outcome_per_env` codes were mapped independently using the frozen source's enumerated codes (-1 running,0 crash,1 target contact,2 out of bounds,3 success,4 safe miss,5 timeout,6 FINAL_REACHED). These recomputed vectors match the raw summary and completion per-cohort counts. All records have `done=true`, no running or FINAL_REACHED outcomes, 20 bars,60-second budget, SCAN confirmation handoff ON, measured R6 with target keepout ON, and the same source/plan binding. No old N32, aborted, scan-off or oracle cohort was pooled.

| Criterion | Independently recomputed | Fixed threshold | Result |
| --- | ---: | ---: | --- |
| Cohort size |64|≥64|PASS|
| Success |13/64 =20.3125%|≥80%|FAIL|
| Two-sided Wilson95% lower |12.273417819183653%|≥70%|FAIL|
| Target contact |3/64 =4.6875%|≤2%|FAIL|
| Obstacle crash |1|0|FAIL|

The remaining47/64 outcomes are timeout; out-of-bounds and safe-miss are zero. Wilson recomputation used z=1.959963984540054 and matches the stored floating result exactly to <1e-15. The four performance/safety criteria fail; the minimum sample-size requirement passes. The Markdown phrase “Every criterion fails” follows a sentence listing those four metric requirements, so it is read within that local scope rather than as a claim that64<64.

The committed `abd2f2a:.../COMPLETION_2026-12-02.json` is semantically identical to `/home/fair/motar_tmp/vnext_takeover_20261202/teacher64_completion.json`. Supporting independent machine record: `teacher64_recompute.json` in this audit directory.

## Contract and lineage limits

- The fixed external plan declares this DEV exploratory, no gate GO/GPU readiness. Its criteria match the completion exactly. The absent scan-off control and205-bar qualification are explicitly NOT_RUN/canceled; their absence prevents matched improvement or full expert-qualification claims.
- The snapshot is old route source, not inherited Claude route WIP or TM-v2. It matches final engineering commit770fa01 on26/27 manifest entries; the only difference is `imitation/dataset.py`'s later exclusive-create shard-write guard. This is not a rerun on770fa01's exact full source, and should continue to be attributed to the manifest, not silently to a final HEAD. The current completion does use the manifest and labels old source correctly.
- Actual frozen success logic requires ≤0.60m entry, detected/unclipped/latched FINAL, followed by1sec safe visible relative tracking within(0.40,0.70] and detection fraction≥0.8. Config retains entry0.60, hold1sec, and `end_at_final=false`; no weakened success threshold was introduced by this aggregation.
- The root record distinguishes original plan kernel count0 and observed takeover count0 from the earlier failed recorder's NOT_RECORDED pre-count. This supports “no rise observed” across the available snapshots, not a claim of a per-cohort independent host telemetry logger. No such unavailable telemetry was manufactured.
- CPU load and affinity amendment are recorded; no latency/real-time, Isaac, vehicle, GPU, WM or new-motion claim is supported here. Contact and obstacle crash counts are prioritized terminal outcomes, not counts of every physical contact event that might coincide with a higher-priority crash.

## Git Traceability

Branch `vnext/dev`; audited completion commit `abd2f2a`; new commit NONE; repository changed files NONE; tests not rerun (independent recomputation above); inherited route WIP untouched; remote push NO; main merge NO; raw/checkpoint integrity preserved.
