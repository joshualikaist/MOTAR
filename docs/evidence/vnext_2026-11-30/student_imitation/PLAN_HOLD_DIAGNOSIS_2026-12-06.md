# T0 FINAL and continuous-hold diagnosis — DEV plan, 2026-12-06

User approved diagnostic step1, motar-5la.44. Base8ddc64b8, branchvnext/dev. This unit records failure predicates;
it does not tune control, F, success/termination, target motion, reward, observations or checkpoints and does not train.
Prior result RESULT_T0_REPAIR_2026-12-06.md remains immutable. The current user report is90% remaining; the helper
rejected increasing its old20% snapshot. External USAGE_OBSERVATION.json preserves the actual report, without an
inferred quota reset. Session-handoff skill applies.

## Before measurement

The fixed CPU/GPU unit specification is external UNIT_PLAN.json at
/home/fair/motar_tmp/vnext_hold_diagnosis_20261206/. Plans, actual source, CPU controls, launcher and analysis receive
independent review and a local commit before GPU launch. No push/main merge. One bounded job, idle host, tracked
source/docs/tests frozen from launch through completion. Existing source pin and raw/checkpoints stay unchanged.

CPU: hiddenCUDA, oneBLAS, nice10, cores12-13 (never4/5), VM4GiB, timeout-k5 600s; full kernel journals before/after.
Actual ten-step OutcomeTracker positive, each necessary-condition reset and detection-fraction controls, destructive
hook-mutation control, coordinate/time negative controls, frozen-base/current OFF/ON native replay and existing
T0/GPU-port/outcome/driver/canonical/index/branch tests. No new test file or module stubs; known global PUBLIC_CPU FAIL
remains an open separate issue, not reclassified as PASS. CPU replay compares all native result fields except wall_s.

## Logging and timing

Optional OutcomeTracker diagnostic_hook=None and bench hold_diagnostic=None, defaultOFF. The actual predicate locals,
pre/post hold and detection counters are detached-cloned to an evaluation-only recorder. A hook cannot mutate native
state. No GT diagnostic field becomes a control/actor input. The global diag.SINK staysOFF (avoids unrelated R6 logging).

command_* is frame t: true/estimated ego position, velocity/yaw, true target p/v, measured track x/active/confirmation,
r_box, current requested/private latch and GT provenance, raw request, F input/output/reason/intervention, current
filtered command and delayed applied command. judge_* geometry is frame t+dt after native dynamics and target update.
rule_* is the exact OutcomeTracker decision, mixing frame-t flags with post-step geometry as native code does.
Same-time track-position error uses target_true + (p_est-p_true); velocity error uses target velocity at command t.
Teacher latch XY/radial constraints are not the rule's3D-distance/full-relative-speed constraints.

## GPU cohort and bounds

Fresh fixed seeds7301:20,7302:205; N128 per density,600x0.1s. Same scene/gids/config and route exclusions across arms:
1. T0 diagnosticOFF: native baseline with identical requester fingerprint collection.
2. T0 diagnosticON: exact observation, label and all native result fingerprints must equalOFF before interpretation.
3. T diagnosticON: privileged reference, teacher F fixesON in all arms; T0 target GTmodes empty and GT map retained.

Dedicated tools/vnext_hold_diagnosis.py; old student driver supplies frozen config/requester/watchdog/receipts only.
No D2 choice, model selection, training or qualification. Source identity is the committed SHA. Outputs exclusively
create /home/fair/motar_tmp/vnext_hold_diagnosis_20261206/run_r1/; aborted attempts retained, new folder for any rerun.
VM60,000,000,000bytes, timeout-k30 3600s/stage, cores0-3,6-11, nice10, oneTorch/BLAS. Watchdog wholeGPU<=7000MiB,
RSS<=15GiB, availableRAM>=3GiB, disk>=2GB. Preserve TensorBoard362987/6006 and RustDesk1571560. Refuse other GPU jobs.
Full enclosing and internal kernel counts must be readable with no rise; any rise voids results. Fail-closed imports
must resolve motar_vnext and aerial_gym within the current repo under actual Python3.8. Source hashes include symlink
link text (including broken historical links), existing regular file bytes, HEAD and status before/after every stage.
Route failures are reported and excluded per episode in all metrics; >2% exclusions, unmatched scenes/cohort, incomplete
runs, source drift or native OFF/ON mismatch stop diagnostic interpretation. No success-rate performance gate is set.

## Fixed analysis

The recorder saves all600steps per active batch (including masks for dead/excluded rows), bounded tensor arrays,
no map/candidate/actor dumps. Full actor-observation and teacher-label fingerprints are computed at existing50-frame
flush boundaries in temporal order. Per-step command/mode/reason/detection decisions enter the native-result hash.

Analysis in imitation/hold_diagnostic.py is frozen before launch. Reconstruct actual base/follow/entry/holding,
completion/detection-fraction predicates and counter continuity from raw values and compare every row. Check geometry
against post-step positions and velocities. Per density/teacher: FINAL, executed latch, distance<=0.60 inFINAL,
admissible entry, hold started/max contiguous count/SUCCESS; exclusive noFINAL / FINALnoentry / enterednosuccess /
SUCCESS episodes. Reset counts preserve all simultaneous failed bits and joint bitmasks; detection-fraction reset is
separate. Counts are not summed as unique causal contributions. Report same-time position/velocity/range error
quantiles in valid confirmed FINAL tracks (also true pre-step range<=1.0m); failed-condition counts while actual
FINAL distance is (0.40,0.60]m, F request/output changes and overlaps with resets. Keep alive/valid episode
mask for all summaries; privilege counters in requester remain full-batch with that scope explicit.

Independent results review re-derives key funnels/predicate counters from NPZ, checks OFF/ON identity and original raw
integrity. Report audit PASS/FAIL with limits, not qualification. Compare old7201/7202 success only as historical,
different-seed context. Recommend one next repair based on observed blocking conditions; do not claim impossibility,
GT necessity, camera-only sufficiency, filter-only cause or a student-memory defect. A subsequent repair/training gate
is a separate user decision. Record results in this family, WORKLOG and Beads, then locally commit.
