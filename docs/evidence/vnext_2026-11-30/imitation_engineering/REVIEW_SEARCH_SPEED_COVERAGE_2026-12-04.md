# Independent speed/coverage and205-result review — 2026-12-04

Reviewer: Codex `/root/search_snapshot_review`; model UNKNOWN (not provider-visible). Usage USAGE_UNKNOWN. **Verdict: LIMITED_VALIDITY for descriptive DEV comparisons, PASS for the scoped raw/provenance/nonperturbation/derived-metric checks. No qualification, GO, trained-policy or generator-adoption claim.** The original CPU cohorts ran concurrently; idle-host validity for classical decision logic is not established and elapsed times are not comparison evidence.

**Safety first:** neither deployable change increased obstacle crashes at either density (all0). The GT-search205 arm has1 obstacle crash; it is an analysis oracle, not a safe physical upper bound. Contacts at205: base2/64, speed2 1/64, coverage2/64. Density20 contacts are0 in all three deployable arms.

| Density | Arm | Success | Detected | Acquired | Obstacle crashes | Target contacts |
| --- | --- | --- | --- | --- | --- | --- |
|20|base|43/64|46/64|46/64|0|0|
|20|speed2|44/64|48/64|48/64|0|0|
|20|coverage|42/64|48/64|48/64|0|0|
|205|base|21/64|54/64|52/64|0|2|
|205|speed2|25/64|52/64|52/64|0|1|
|205|coverage|19/64|53/64|51/64|0|2|

Complete64-pair success discordance (base-only/arm-only), exact two-sided McNemar:20 speed2 6/7,p1.0;20 coverage1/0,p1.0;205 speed2 6/10,p0.454498;205 coverage2/0,p0.5. These DEV counts support neither a clear speed/coverage benefit nor readiness for the fixed>=80% success qualification target. No threshold or source was tuned to these results. Wilson intervals and other paired metrics are machine-recorded in IMPROVE_EARLY.json and independently checked.

The205 GT-search arm acquired64/64 but succeeded31/64 (31timeouts,1safe_miss,1crash). Independently derived normal205 timing: T_post11.1000015s, deadline48.8999985s; of43 failures,28 acquired by the deadline and15 did not acquire or acquired late. Thus many recorded dense-scene failures occur after acquisition. The finer205 opportunity classification is **still RUNNING/PENDING** in the unchanged original classifier; its geometric A/B/C split is not asserted by this record.

## What was actually verified

- Both old schedulers and classical workers ended naturally.49 unique planned new outputs all completed with exactly one exit0 per queued density/arm/seed;49+17 queue records contain17 duplicate paths, not66 independent runs. No missing/error prefix remains. New source worktree clean at4474f02f243761cb568c2fc38df7b51ff916fc02;27 source hashes match every PLAN and the named source commit. Historical20bar source hashes also match its df84d6d commit via Git blobs. Three locked plan hashes, runner hash, START/PLAN/RESULT and raw archive hashes match.
- All49 new plus16 historical run archives were fully decoded one at a time:65 runs of8 environments (including the8-episode reproduction check; do not pool these as independent trials). Exact74-field names/dtypes/shapes, finite numeric arrays, alive prefixes, actual terminal outcomes at the last alive step, first detection, result timings and intervention bookkeeping pass. All130 archived full kernel journals independently count0 before/after under the runner's detector. Historical process exit codes are not independently recorded here; current49 exit0 receipts are.
- The mandatory v2 reproduction check passes **all52 trace field names/dtypes/shapes/exact array bytes** against normal106 baseline. Seven independently recomputed intervention/bookkeeping arrays match RESULT. Positive equality and altered-array negative control pass; actual complete-census positive and missing-output negative control pass.
-672 independent pairing checks establish exact initial drone/target/latency/static/moving scene identity across all64-pair comparisons. No partial-seed intersections or cross-density pooling.
- On the root's explicit early-analysis supplement, unchanged analyze_search_improve.py wrote the new IMPROVE_EARLY.json on CPU12, CUDA hidden, nice+10,4GiB VM cap, timeout-k5 1800. Independent checker **537/537PASS** verifies complete64 pairs, outcome/detection/acquisition/Wilson counts, per-episode and mean intervention, search speed, success/safety discordance and collision flags. Full early-analysis kernel0→0; both analysis and checker returned0. This short completed process has no retained PID receipt (NOT_RECORDED); the long classifier's recorded PID/timeout receipt is separate.
- Original frozen plans/source/queues/raw/checkpoints remain unchanged. Original analyzers are guarded externally because the failure analyzer skips absent seeds and pairs intersections, and the improvement analyzer records false reproduction flags without aborting. The guard rejected a missing-output control and accepted the real complete cohort before any scientific conclusion.

An initial checker mistake compared outcome_step at the global last step, where inactive environments are recomputed. That checker failure, source and log remain as attempt0. It was corrected to each environment's last alive step after reading bench.py; the actual source/raw files did not change. Exact-schema extension and source-commit bindings also pass. This is a reviewer-harness correction, not rewriting a failed experiment.

## Remaining work

The original classifier remains bounded on CPU6 (timeout-k5 7200), followed by the original orchestrator's IMPROVE.json. After completion, independently cross-check class precedence/complete failures/paired acquisition and compare the later improvement output to this early result. Record a new dated completion supplement; do not rewrite this historical pending status. Opportunity geometry uses a lenient static-map reachable test (moving obstacles ignored for reachability), and strict belief rank is fragile near uniformity; no causal or physical-ceiling claim follows from those classes. No new cohort, GPU, v5 or teaching-policy change was started here.

Reproduction and exact artifact paths/hashes: SPEED_COVERAGE_RESULT_2026-12-04.json and INTERIM_BINDINGS.json. Original earlier inventory and failed checker receipts are preserved. No repository files or Git commits/push/main merge by this reviewer.
