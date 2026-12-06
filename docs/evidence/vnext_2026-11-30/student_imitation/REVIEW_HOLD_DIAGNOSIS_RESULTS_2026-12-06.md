# Independent raw-results review — hold diagnosis R2

**PASS_WITH_LIMITS**, confined to the approved logging-only DEV diagnosis. Reviewer `/root/hold_diag_results`; model **UNKNOWN**, no literal Opus attestation. Source `a9bdfb4a0ea61cb7e43c8560865ab616116c382b`, branch `vnext/dev`; raw `/home/fair/motar_tmp/vnext_hold_diagnosis_20261206/run_r2/`. All three stages completed. No unresolved production-source or raw-summary finding within this audit's scope.

The review read the actual worktree rules, latest WORKLOG/Beads, original committed plan and A1, actual tracker, recorder, driver, requester/bench schema and launchers. GPU-active work was limited to reading and own external script preparation. Only after root explicitly confirmed all GPU root/children ended did independent CPU13/nice10/hiddenCUDA/oneBLAS/VM4GiB/timeout-k5≤300s work execute. All six own full before/after journals count zero faults. No producer summarize/analyze function was imported or called.

## Raw admission and native equivalence

Independently matched the complete 8,032-path tracked manifest to the frozen source, available bytes and every symlink's link text. Three historical broken links have unavailable target bytes; those bytes remain NOT_RECORDED, with exact paths in `r2_retry1/RECEIPT.json`. HEAD/status were clean at the source boundary before explicitly releasing the freeze for result writing. Every stage's source-before/after identity, import/affinity/cap command records, readable full internal and enclosing journals, receipt counters and sampled resource peaks agree. All kernel counts are 0→0; sampled GPU peak ≤2,926MiB, RSS <1.34GiB, available RAM >18.15GiB and disk >5.92GB, inside the fixed caps. Samples do not establish continuous peak bounds.

OFF/ON independently match semantic result hash, every native top-level field hash, full observation and label hashes, complete persisted per-env/table/requester records, configuration, scene, seed, gids and exclusion masks. Both densities have 128 valid episodes and no route exclusions. All-arm cohort/config/scene/gid/exclusion equality holds. Full field hashes differ exactly at root `wall_s` and `target_records`; semantic target_records hashes agree under the source's exact nested `plan_wall_s` exclusion. Both recorded timing values differ, and root wall-time leaf hashes were independently reconstructed. This supports equality of all recorded native semantic fields, with the documented SHA-256 collision assumption. Full result hashes retain the expected timing difference.

The 52 historical student/checkpoint bindings, 24 old T0-repair bindings and 21 R1-preservation bindings all match. Trace file hashes agree with each receipt. R1 remains ABORTED_NATIVE_DIGEST_MISMATCH and its sole differing field remains UNPROVEN; R2 does not retrospectively prove or relabel R1. R2 is a disclosed DEV repair replay of already-seen 7301/7302 seeds, not held-out evidence.

## Independent derivation

Loaded the four ON traces with pickle disabled and checked all 600×128 rows per cell, including dead rows for state continuity. Derived base/follow from necessary-condition atom masks; entry requires follow, current detection and distance≤0.60m. Rebuilt hold and detection counters iteratively from zero rather than trusting logged counters. Verified pre/post state, holding, completion, detection-fraction resets, separate SAFE_MISS recurrence, full outcome priority, alive recurrence, terminal outcome/time, per-episode alive/latch totals, judgement geometry, command/judgement alignment and success attribution. Geometry and error calculations preserve the actual floating-point operation order.

Re-derived every reported funnel, exclusive episode class, maximum hold, reset count, failure-bit/joint-mask summary, aligned confirmed-track position/velocity/range quantile (including true pre-step range≤1m), close FINAL failures, filter change counts/quantiles and reset overlaps. Added independent pairwise failed-condition overlap tables and filter-reason counts. All match the frozen summaries.

| Arm | Bars | FINAL | Executed latch episodes | Distance≤0.60 in FINAL | Admissible entry/hold started | SUCCESS |
|---|---:|---:|---:|---:|---:|---:|
| T0 | 20 | 87 | 44 | 38 | 20 | 5 |
| T0 | 205 | 88 | 19 | 17 | 8 | 1 |
| T | 20 | 90 | 79 | 79 | 79 | 79 |
| T | 205 | 89 | 59 | 59 | 59 | 56 |

T0 exclusive noFINAL / FINALnoentry / enterednosuccess / SUCCESS counts are 41/67/15/5 and 40/80/7/1. Thus failure to acquire admissible entry is more prevalent than failure after entry, while both are observed. The T0 205-bars cell includes one obstacle CRASH and one TARGET_COLLISION; do not carry forward a blanket zero-obstacle-crash claim from older cohorts.

T0 hold interruptions are 23/18, with speed_high present in 20/14, not_final in 4/3, not_visible in 3/2, not_latched in 4/3, clipped in 4/3, and distance_high in 0/1. These overlap. No T0 detection-fraction reset occurred. Joint masks preserve the simultaneous conditions rather than assigning unique causes. F changed XY output on 12/23 and 7/18 interruption steps; this overlap does not identify a causal contribution. T reference detection-fraction resets are 4/3 and are separate from its ordinary interruptions.

At true pre-step range≤1m in confirmed FINAL tracks, T0 position-error median/p90 is 0.0206/0.0847m and 0.0253/0.0928m; velocity-error median/p90 is 0.1058/0.2675m/s and 0.1216/0.2743m/s. These are selected step distributions, not independent episode samples or proof that estimation alone explains outcomes.

The first independent audit used algebraically equivalent `target+(p_est-p_true)` instead of actual float32 left-associative `target+p_est-p_true`, producing a near-range position-median comparison failure. Only the reviewer's arithmetic was corrected; the failed attempt and script remain in `r2/`, and the successful independent retry is in `r2_retry1/`. No producer source or raw was changed to pass the audit.

## Posthoc context and next hypothesis

Separately and explicitly **POSTHOC_EXPLORATORY**, independently reconstructed all reported arrange/approach/private-latch branch counts and orbit summaries from actual selected target state, confirmation and private latch, and matched every field of `EXPLORATORY_APPROACH.json`. This is not a complete teacher command replay. Only 0/23 and 2/18 T0 interruptions coincide with orbit magnitude above the speed limit; these data do not support orbit as the main interruption explanation. Arrange transitions include crossings to latch/fallback, not solely geometric oscillation.

Source inspection confirms an additional control/privilege difference: `teacher.py:232` supplies `GTView.target_acc_est(used_gt)`; `privilege.py:93-96` returns zero when T0 has empty permitted GT modes. T can receive simulator target acceleration. `planner_a.py:1011-1012` adds this acceleration times `follow_acc_ff_s` (0.45s) to the trailing request. The native pipeline/GPU command path adds measured track acceleration only through `self.modes.latched` before selecting the private teacher latch, whereas teacher execution disables that native latch. Consequently the T0 private request lacks that measured-acceleration response lead. This source fact does not establish its contribution to the performance gap; position, velocity, acceleration, filter target/covariance and closed-loop histories remain confounded.

One defensible next unit, requiring the user's separate decision, is a bounded opt-in measured-acceleration response-lead T0 OFF/ON A/B, with native-OFF equality, measured-input/GT-isolation controls and fixed outcomes/F/cohort rules. Its efficacy is NOT_TESTED. No controller change, training, qualification, GT-essential, camera-only-sufficiency, impossibility or student-ceiling conclusion follows from this review.

Machine evidence: `r2_retry1/AUDIT.json`, `PHASE_AUDIT.json`, `RECEIPT.json`, `FINAL_BINDINGS.json`; failed `r2/FAILURE.json` retained. Usage inherits the explicit user90% snapshot with source/time from USAGE_OBSERVATION.json, not a live quota claim; the stale helper20% rejection is preserved and no reset inferred.

Git Traceability: branch vnext/dev; base/source a9bdfb4a0ea61cb7e43c8560865ab616116c382b; new commit NONE (reviewer owns external reports only); changed tracked files NONE; tests independent bounded raw/metadata and posthoc phase audits PASS_WITH_LIMITS, first reviewer arithmetic failure preserved; working tree clean at initial frozen boundary, later root-authorized result writing outside reviewer scope; remote push NO; main merge NO; raw/checkpoint integrity matched above, original evidence read only.
