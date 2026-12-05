# Independent actual source review — hold diagnosis, 2026-12-06

## Findings first

No open blocking finding in the reviewed diagnostic implementation. Initial findings were resolved in the actual source: the dedicated driver now saves strict internal full kernel snapshots, rejects failed/empty journal reads, compares its strict counts with the legacy receipt, rejects a fault increase and rejects incomplete NONE outcomes. The final actual launcher and cross-arm consistency checks were then reviewed; its missing all-arm cohort/cell-count guards were fixed and reread. See LAUNCHER_REVIEW.md.

Verdict: PASS_WITH_LIMITS for actual source and fixed plan, with the required clean committed source/plan/review and completed CPU controls before GPU. This is DEV logging review, not teacher qualification or an efficacy claim.

## Identity and scope

Reviewer `/root/hold_diag_review`; model UNKNOWN (no exposed model attestation). Branch vnext/dev, base8ddc64b8a2fd0697129731a160fa671148de86f8. Actual bytes are bound in SOURCE_BINDINGS.json. User-approved motar-5la.44 scope: log actual entry/hold/reset predicates; no controller/F/reward/outcome arithmetic, target, actor schema or checkpoint changes, no training/push/main merge. Read AGENTS, handoff, latest WORKLOG/Beads, plan and UNIT_PLAN. Inherited observed user usage90%; helper20 is stale, no inferred reset or hidden quota telemetry. Only reviewer-owned external files were written.

## Source inspection

- bench hold_diagnostic=None and OutcomeTracker diagnostic_hook=None are default OFF. Added tensor work is guarded. Native predicate expressions, state updates, priority and returns remain unchanged. All hook tensors are detached clones; destructive mutation control leaves outcomes and hold state equal.
- The actual follow-rule locals and pre/post hold and detection counters are captured. Effective contact already includes target-collision state before safe/follow calculation. Frame-t command/track/target values are cloned before dynamics and target advance; judgement geometry is captured at t+dt. Actual rule mode/detection/clipping/latch remain the native mixed-time inputs. The trace cannot feed GT into control or actor observation.
- Same-time tracking position uses target_p+(p_est-p_true), velocity uses command-time target_v, and estimated range is compared with command-time true relative range. This is consistent with the bench translation-only estimate drift. Teacher XY/radial latch is not conflated with judged 3-D/full-relative-speed conditions.
- Recorder is bounded by explicit max_steps and batch width and enforces event pairing. Analysis independently reconstructs base/follow/entry/holding/done/detection/reset predicates, checks raw geometry and counter continuity, then applies alive and route-valid masks to descriptive summaries. Simultaneous failed atoms are retained as overlapping counts and joint masks. Detection-completion resets remain separate. Dead/excluded rows do not contribute to funnels/errors/resets.
- Requester observation and label digests cover every staged frame in temporal order, including dead rows; record_stride only masks buffer writes. Native digest visits every returned field except wall_s, including recorded per-step decisions. No global diag.SINK is enabled. T0 uses empty GT target modes and existing teacher F binding/identity; T remains a privileged reference.
- Dedicated driver creates exclusive outputs, bounds requested n/steps, rejects occupancy overflow, >2% route failures and incomplete outcomes, and uses the existing resource watchdog. Final fixed cohort/import/source/routing/pairing checks are reviewed in LAUNCHER_REVIEW.md.

## Verification

Independent Python3.8 CPU run: all10 tests in test_vnext_t0_confirmation.py PASS. Includes actual ten-step SUCCESS positives, independent follow-condition resets, detection-fraction completion reset, non-entering0.65m control, hook-mutation attack, frame-aligned geometry and wrong-time rejection, and measured T0/GT twin wiring controls. Own EXTRA_CPU7 checks PASS: valid/alive/route masks; positive same-coordinate error; wrong-coordinate nonzero error; empty/noentries/failed internal journal rejection; and digest changes for native values while ignoring wall_s. Full before/after journals for both runs show0→0; hiddenCUDA, cores12/13, nice10, VM4GiB, timeout-k5 300s, oneBLAS. Logs and JSON receipts are alongside this report.

Inspected root native_controls.py and NATIVE_CONTROLS.json: frozen bench+outcome copies exactly match git base8ddc64b8. Actual same-scene small CPU T and T0 replay each has32 active-row steps; base/currentOFF/currentON native-result, full-observation and label digests agree exactly. These small scene replays need not reach FINAL: nonzero latch and completed hold positives are separately exercised by actual-class stateful tests. Global PUBLIC_CPU remains a known separate FAIL; no full-suite PASS claimed.

## Limits and continuation

No GPU measurement or large suite run by this reviewer. Actual launcher, source manifests/broken-link handling, Python3.8 import-root controls and all-arm/paired checks are now covered by LAUNCHER_REVIEW.md. Enclosing journal contents and final measurements remain future evidence. Preserve original evidence and scope restrictions. Later independent raw-results review must rederive funnels/predicates from NPZ and check paired OFF/ON and artifact integrity; this report does not certify future outputs.

Final premeasurement summary extension reviewed: close_final_failed_predicates selects actual judged FINAL distance in (contact_r,entry_r]; track_error_within_1m additionally selects true pre-step range<=1m in valid confirmed FINAL tracks. Both retain alive/route masks and are declared in the fixed plan before measurement. No native arithmetic changes.
