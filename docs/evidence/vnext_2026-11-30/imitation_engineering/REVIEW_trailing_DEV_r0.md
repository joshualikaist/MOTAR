# Independent CPU DEV teacher diagnosis audit

Reviewer: delegated Codex `/root/teacher_diagnostic_audit`, fresh context. Model: **UNKNOWN** (exact runtime identifier not exposed). Source HEAD: `868237085ede8f38aa2197303509e92260e542f5`, branch `vnext/dev`.

**PASS for bounded raw-array integrity, outcome/hold bookkeeping, repeat-prefix identity and current source/runner/plan bindings. Terminal-time metadata accuracy FAIL; open P2 below.** This review does not qualify the teacher, authorize training, establish GO, or replace any historical qualification. The candidate remains exploratory DEV.

Inherited usage observation: explicit user report 44% remaining at 2026-12-02T06:06:15.474642+00:00, read from root and session helper. This is a snapshot, not live telemetry. The old latest-handoff 1% observation is historical, not a new measurement.

## Evidence and independent checks

I read AGENTS, current WORKLOG/state and actual bench/pipeline/planner/filter/teacher/privilege/outcome source. I wrote only inside this audit directory. No source evaluation, source changes, tests, torch imports, pickle/model/checkpoint loads, or GPU use occurred. The `.pt` files were hashed as bytes only.

Array computation began only after root explicitly reported R2 ENDED, with the host reserved for this review. Both numpy-only scripts ran on CPU10, nice10, threads1, CUDA hidden, VM4GiB, timeout60s/kill5s, and ended normally. All 1,899 checks in `SUMMARY.json` pass. They include all retained arrays' dimensions/finite values; alive transitions and terminal priority; full hold and detection-hold sequences; final/detection/clipping/latch/privilege masks; result counts/alive/latch/filter counters; first detection and FINAL times; current hashes against plans, START/RESULT bindings and kernel-log counts. There were no raw failures omitted from the comparison. Seven additional non-vacuous outcome-sequence controls accept the valid ten-step .55-entry/.65-follow sequence and reject missing entry, high total speed, clipping, absent latch, unsafe input and only nine valid steps.

For every row except the last, I independently recomputed post-step target distance, relative-speed norm and swept target contact using the next row's target pre-state. All checks pass. Final-row target post-state is absent, so final-row distance/speed/contact geometry is not independently reconstructable. Crash and visibility inputs cannot be independently geometrically reconstructed because the trace does not retain complete scene/map/sensor geometry. Their downstream bookkeeping is recomputed.

All common fields of R0 and R1 are exactly identical over the first 511 rows. R1 is a 512-step replay, so its terminal timeout row is intentionally different from R0's 600-step horizon. The five snapshot byte hashes match `REPLAY.json`. Replay/EXPLANATION per-candidate mechanism counts are hash-bound text claims, **not independently reproduced by this numpy-only review**.

## All retained cohorts

| Cohort | Horizon | Success | Target contact | Timeout | Crash/OOB/safe miss | Ever detected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R0 canonical | 600 | 1 | 1 | 6 | 0 | 5/8 |
| R1 canonical snapshot replay | 512 | 1 | 1 | 6 | 0 | 5/8 |
| R2 trailing candidate | 600 | 4 | 0 | 4 | 0 | 5/8 |

R0 success is env5 at post-step 19.6s. Env6 contacts at post-step 51.2s (zero-based step511): pre-control distance .4592008m, post distance .3613361m, post total relative speed 1.0683335m/s, filter reason NO_FEASIBLE, and no latch. The trace supports this event sequence; it does not by itself prove why every filter candidate failed, or that any controller change would avoid contact in general.

R2 successes are env1/3/5/7 at 18.9/34.2/15.4/40.8s respectively. Each independently reaches the required ten-step hold with the detection fraction and safety/follow masks intact. Env0/2/4 never detect in either full-horizon run. Env6 is acquired in both and still times out in R2. R2 first detection there is 43.0s versus R0 43.1s, so even acquisition traces are not globally identical after behavior changes. A matched exploratory comparison does not isolate a single causal component or establish held-out generalization.

The trailing candidate is bound by its external runner and explicit `candidate_behavior` plan field, despite the inherited generic plan label `behaviour: canonical_teacher`. It modifies confirmed known OBSERVE/FINAL requests, keeps a 2.5m arrangement radius until trailing alignment, adds tangential control, and preserves the original private latch update, R6/filter and outcome thresholds. It is not an unchanged canonical teacher.

## Timing and rule interpretation

A trace row's teacher request, mode, confirmation, detection, clipping and latch are pre-control at t. Vehicle and target then integrate over dt=.1s. Judged distance, speed norm and GT camera visibility are post-integration at t+.1s. Detection/clipping/mode/latch supplied to that same outcome step come from the pre-control row. These timestamps must not be collapsed into one simultaneous scene.

The private teacher latch is an arrival flag: known FINAL, current detection, unclipped, distance <=.60m and **absolute radial relative closing speed <=.10m/s**. It is sticky while known FINAL. Outcome success instead requires **total relative speed norm <=.15m/s**, a detected <=.60m entry, then ten follow steps in (.40,.70], FINAL/visible/safe/latched/unclipped, with >=80% detections. A latch is not evidence that the total relative-speed criterion holds; independently observed low-radial/high-total-norm latched alive samples are 4 in R0 and 94 in R2.

Requested candidate invariant: among R2's 330 alive, private-latched, known samples with target speed>.2m/s, **zero** have trailing alignment<.5; minimum alignment .78846085. Thus the rear-arrangement branch never coincides with an active private latch in this trace. R0 has 28 such samples, zero below .5, minimum .86320996. This is a measured trace property, not a general implementation guarantee. Full rows and success hold sequences are in `FOLLOWUP.json`.

## Open finding and limits

**P2 — Integer episode_s silently truncates `t_end`.** Plans pass JSON integer60 into `BenchConfig`. `bench.py` initializes `t_end=torch.full((N,), cfg.episode_s)` without a floating dtype; the later `torch.full_like(t_end,t+dt)` truncates the terminal timestamp. Measured R0 19.6/51.2s become19/51; R1 all 51.2s horizon timeouts become51; R2 18.9/34.2/15.4/40.8s become18/34/15/40. Counts and independently recomputed holds are correct, and event-step-derived times above are authoritative for this diagnosis. Do not edit these existing outputs. Any repair requires new source/runner lineage and new outputs; this review makes no source edit.

Per-candidate map/rollout information is missing from numpy traces, and snapshots were deliberately not deserialized. Consequently the claim that unknown space rather than occupied geometry or target keepout explains a particular NO_FEASIBLE event remains **NOT_INDEPENDENTLY_VERIFIED** here. No threshold, historical FAIL, old qualification folder or raw evidence was changed. No latency, Isaac, real-flight, training-readiness, ETH-match or statistical improvement claim follows from these eight episodes.

`SUMMARY.json` binds all source/run files with SHA-256. `FOLLOWUP.json` binds the extra measured invariant and seven outcome controls. `audit.py`, `followup.py`, and logs preserve the exact independent computation. `AUDIT_MANIFEST.json` binds this review's own artifacts.

## Git Traceability

Branch: `vnext/dev`. Base/current source SHA: `868237085ede8f38aa2197303509e92260e542f5`. New Commit SHA: none (reviewer authorized only external audit writes). Changed Files: only new external `teacher_diagnostic_audit/` artifacts. Tests: source tests/evaluation NOT_RUN; independent numpy checks 1,899/1,899 PASS plus seven valid/invalid sequence controls PASS. Working Tree: clean at review. Remote Push NO. Main Merge NO. Raw/Checkpoint Integrity: source/raw hashes match plans/results, snapshots hashed only, no model/checkpoint loads or mutations.
