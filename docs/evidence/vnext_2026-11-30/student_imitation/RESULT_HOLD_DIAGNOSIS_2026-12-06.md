# T0 FINAL/hold diagnosis — 2026-12-06

**DIAGNOSIS_COMPLETE; independent audit PASS_WITH_LIMITS.** The main observed loss occurs before admissible close-follow entry. Once holding starts, excess actual relative speed is the most frequent accompanying reset predicate. This logging-only unit changes no controller, F, reward, outcome rule, target, actor or checkpoint, and performs no training.

The committed original plan and A1 precede measurement. R2 source `a9bdfb4a`, seeds7301/7302,128 environments per density,600 steps at0.1s, teacher F fixes ON; no route exclusions. T0 has no GT target modes but retains GT map. All three serial stages completed; T0 diagnostic OFF/ON have identical recorded native semantic fields, observations and labels. Only the two explicitly named wall-time leaves are excluded; full raw hashes/times are retained.

## Where episodes are lost

| Arm | Bars | FINAL episodes | Executed latch | Admissible hold entry | SUCCESS | CRASH | TARGET_COLLISION |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T0_ON | 20 | 87/128 | 44 | 20 | 5/128 (3.91%) | 0 | 0 |
| T0_ON | 205 | 88/128 | 19 | 8 | 1/128 (0.78%) | 1 | 1 |
| T_ON | 20 | 90/128 | 79 | 79 | 79/128 (61.72%) | 0 | 0 |
| T_ON | 205 | 89/128 | 59 | 59 | 56/128 (43.75%) | 0 | 2 |

FINAL is a mode, not proof of actual close-follow entry. Entry uses the actual success predicates, including distance≤0.60m, relative speed≤0.30m/s, executed latch, visibility/current detection and no contact. Continued follow permits distance≤0.70m; success requires the fixed one-second hold and detection-fraction rule. Command frame and post-dynamics judgement frame remain distinct.

| T0 episode class | 20 bars | 205 bars |
| --- | ---: | ---: |
| no_final | 41 | 40 |
| final_no_entry | 67 | 80 |
| entered_no_success | 15 | 7 |
| success | 5 | 1 |

Thus most FINAL failures never begin an admissible hold (67/80 episodes), rather than entering correctly and merely missing the final second. Search/no-FINAL also loses41/40 episodes. Extending student training alone is not supported by this nonlearned teacher failure.

## Holding interruptions and tracking

| T0 measurement | 20 bars | 205 bars |
| --- | ---: | ---: |
| Ordinary interruptions | 23 | 18 |
| speed_high accompanying interruptions | 20 | 14 |
| not_visible accompanying interruptions | 3 | 2 |
| Detection-fraction completion resets | 0 | 0 |
| F changed XY at interruption | 12 | 7 |

Predicate counts overlap and do not assign unique causes. Speed above the holding limit during distant approach is not itself a bug. Detection loss alone does not immediately reset holding. The F/reset overlap does not establish F causality or justify disabling F. T0 records contact in one episode at each density; the dense contact coincides with its terminal TARGET_COLLISION. Dense T0 also has one obstacle CRASH.

At 20 bars, confirmed FINAL true pre-step range≤1m: measured position-error median/p90 0.0206/0.0847m; velocity-error median/p90 0.1058/0.2675m/s.
At 205 bars, confirmed FINAL true pre-step range≤1m: measured position-error median/p90 0.0253/0.0928m; velocity-error median/p90 0.1216/0.2743m/s.

These are conditioned step distributions, not independent episode samples or an estimator-only causal explanation.

## Recommended next unit, efficacy NOT_TESTED

Source inspection identifies an actionable asymmetry: T receives simulator target acceleration; T0 receives zero acceleration through GTView.target_acc_est. The private trailing request adds acceleration×follow_acc_ff_s (0.45s). The deployable pipeline has measured-acceleration lead through its native latch, but teacher execution disables that latch and uses the private teacher latch, bypassing this measured lead. Position, velocity, covariance and closed-loop history also differ, so the acceleration contribution is not identified.

Recommend one opt-in measured-acceleration response-lead T0 OFF/ON A/B (`motar-5la.45`), after the user decides. Keep canonical T, F, outcomes and target unchanged; require native-OFF equality, measured-input/GT-isolation positive controls, a new bounded plan and independent source/results reviews. Judge actual admissible entry, conditional hold completion, success and safety before choosing further imitation learning. No implementation or next GPU run is started here.

**POSTHOC_EXPLORATORY:** independently reconstructed approach branches and orbit summaries agree with EXPLORATORY_APPROACH.json. Only0/23 and2/18 interruptions coincide with orbit magnitude above0.30m/s; these observations do not support orbit as the main interruption explanation. This is not a preregistered gate or complete command replay.

## Validation, preserved failures and provenance

- All R2 internal/enclosing full kernel journals0→0, host_validtrue. Frozen source manifest8,032 paths matched, including symlink texts; three broken historical target bytes remain unavailable. Sampled GPU peak2,926MiB, RSS<1.34GiB, available RAM>18.15GiB, disk>5.92GB. Stage times are resource telemetry, not latency comparison evidence.
- Independent raw audit reconstructs actual predicates/counters/outcome priority from all four ON traces, without calling producer analysis. It matches funnels, resets, errors, F overlap and preservation of52 historical student/checkpoint,24 T0-repair and21 R1 artifacts. Reviewer model UNKNOWN, no literal Opus attestation.
- R1 remains ABORTED_NATIVE_DIGEST_MISMATCH. It stopped before T_ON because the root hash incorrectly included nested planning wall time. That defect is definite, but unrecorded R1 per-field/timing values prevent proving it was the sole difference. A1 excludes exactly two timing leaves, retains full/field hashes and reruns all arms in fresh run_r2 using disclosed already-seen DEV seeds. No held-out or qualification claim.
- CPU:102 relevant tests(1skip),12 GPU-port tests, frozen/current native controls, final19 source tests; A1 final50 tests and nine independently prepared OFF/ON CPU controls PASS. Independent source10+7 controls PASS. Root analysis15 checks PASS; fresh independent results audit PASS_WITH_LIMITS. Final document checks are recorded in WORKLOG. Global PUBLIC_CPU remains historical FAIL5274/33failures/13errors/48skips, not rerun here.
- Harness failures remain outside Git: initial six test import errors; first A1 NaN comparison mismatch; prelaunch metadata binding check failure repaired/reviewed before GPU; independent audit first float32 grouping mismatch corrected only in its own script. No negative attempt is relabelled.
- All owned GPU/evaluation/analysis processes ended before results writing. TensorBoard PID362987 port6006 retained; desktop RustDesk currently PID2635615 (190MiB), prior PID1571560 ended. Inherited caps NOT_RECORDED; neither service was changed by this unit. No training, qualification, push or main merge.

Machine record: [RESULT_HOLD_DIAGNOSIS_2026-12-06.json](RESULT_HOLD_DIAGNOSIS_2026-12-06.json). Independent report: [REVIEW_HOLD_DIAGNOSIS_RESULTS_2026-12-06.md](REVIEW_HOLD_DIAGNOSIS_RESULTS_2026-12-06.md). External root `/home/fair/motar_tmp/vnext_hold_diagnosis_20261206/`: raw `run_r2/`, immutable abort `run_r1/`, `ANALYSIS_R2.json`, `EXPLORATORY_APPROACH.json`, and `results_review/r2_retry1/`. Paths and SHA-256 bind full raw, analysis and reviews in the companion JSON. Historical student FAIL/T0 results remain unchanged.

Git Traceability: branch vnext/dev; base8ddc64b8a2fd0697129731a160fa671148de86f8; source commits ff377a87/a9bdfb4a, result commit identified by Git history; changed paths and final tests in WORKLOG; local commit only; remote push NO; main merge NO; raw/checkpoint integrity matched.
