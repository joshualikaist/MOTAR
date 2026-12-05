# Student imitation DEV result and T0 latch diagnosis — 2026-12-05

**Result: STUDENT_DEV_FAIL at both densities under plan §8.4.** This is completed BC + eight DAgger iterations + S6 ON/OFF, not expert qualification or C1′ PPO. Evidence audit: **LIMITED_VALIDITY**, because two internal host receipts have missing after-counts; their enclosing launchers and post-run journal corroborate no recorded host fault. Independent Codex results review: **LIMITED_VALIDITY**, numerical recomputation and source/checkpoint bindings agree. Reviewer `/root/student_final_audit_review`, model UNKNOWN (not exposed); the literal Opus-review condition is not satisfied.

Source `033f5aa6`; plan `PLAN_STUDENT_IMITATION_2026-12-05.md` (§12 overrides earlier sections), A1 `PLAN_STUDENT_IMITATION_A1_2026-12-05.md`. The camera/VIO `vnext-obs-v2` 3112-D student is a separate lineage from historical 898-D Policy F. During closeout, no execution source, teacher, filter, reward, rule, checkpoint or original result was changed.

## Actual outcomes

| Arm | Bars | Valid n | Success | Obstacle CRASH | TARGET_COLLISION | Filter intervention | Ever FINAL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T | 20 | 512 | 333 (65.04%) | 0 | 0 | 5.20% | 378 |
| T | 205 | 510 | 245 (48.04%) | 2 | 1 | 12.88% | 365 |
| T0 | 20 | 512 | 0 (0.00%) | 0 | 1 | 24.20% | 358 |
| T0 | 205 | 510 | 0 (0.00%) | 1 | 8 | 27.16% | 349 |
| BC | 20 | 512 | 4 (0.78%) | 1 | 5 | 10.13% | 307 |
| BC | 205 | 510 | 5 (0.98%) | 0 | 21 | 19.76% | 324 |
| DAgger ON | 20 | 512 | 11 (2.15%) | 1 | 2 | 10.31% | 363 |
| DAgger ON | 205 | 510 | 13 (2.55%) | 0 | 7 | 18.70% | 351 |
| DAgger OFF | 20 | 512 | 138 (26.95%) | 25 | 12 | 0.00% | 352 |
| DAgger OFF | 205 | 510 | 44 (8.63%) | 229 | 20 | 0.00% | 275 |

All arms use CUDA seeds7001/7002, requested512 per density,600 steps/60s. At205 bars the same two route-failure gids are excluded in every arm; ordered gids and scene digests match. Counts, Wilson95 intervals, pooled non-SCAN intervention numerators/denominators, paired exact McNemar and paired-bootstrap retention (10,000, seed20261205) were recomputed from stored per-env JSON. The machine record retains the full numbers. Contact attribution, pre-FINAL intervention and MSE/mode summaries are copied as declared aggregates from the bound eval JSON; they cannot be independently reconstructed from saved episode vectors. These are episode-level summaries from one scene seed per density, not a generalization result.

## Fixed verdict and checkpoint

| Bars | S/T retention | Paired bootstrap95 CI | TC≤2% | CRASH≤5% | Intervention≤10% | §8.4 label |
| --- | ---: | --- | --- | --- | --- | --- |
| 20 | 3.30% | [1.52%, 5.33%] | PASS | PASS | FAIL | STUDENT_DEV_FAIL |
| 205 | 5.31% | [2.68%, 8.33%] | PASS | PASS | FAIL | STUDENT_DEV_FAIL |

The rule requires retention≥75% and all three safety conditions for GO; any safety violation yields FAIL. Both ON arms exceed the intervention limit, so PARTIAL would be incorrect. No automatic DAgger stop was required: its unsafe thresholds (TC>5%, CRASH>10%) are different from the final gate. Gate eligibility retains the literal Opus-review qualification; this Codex audit cannot attest that reviewer condition and authorizes no next gate.

G-BC passed every density/mode and shuffled/untrained control. Held-out action MSE=0.00920877, constant=0.10009103; this offline fidelity does not establish closed-loop success. DAgger ended `max_iters` at8; best is the **pre-collection iteration6** checkpoint, selected by the prescribed beta0 two-density rollout score, not by S6. Best file SHA256 `921e7fefc49b629093c8aa99f88bee79fabb3bdb18e97f3938a4349e1986710a`; final ON and OFF bind identical bytes. BC and selected DAgger weights pass actual CPU strict actor loading and missing-key rejection controls. Both are `kind=weights`; full PPO launch admission FAILS with `launch requires kind full`. No conversion or PPO launch was performed.

## What the OFF comparison changes

OFF increases success but also collisions. In the dense environment obstacle CRASH rises from0 to229/510. The exact paired success discordances ON-only/OFF-only are2/129 (20 bars) and13/44 (205 bars); the JSON gives exact tests. Disabling the filter is not an admitted remedy. This comparison warrants diagnosis of the student filter path. The teacher uses first-order braking and target-escape priority; the student retains constant braking and no escape. This ON/OFF experiment does not isolate which filter mechanism causes the tradeoff, nor validate applying teacher fixes to measured tracks.

## T0 is a confounded information ablation

`GTView.target_state_est` returns `used_gt=false` for T0. `PrivilegedTeacher.act` passes that provenance bit as `confirmed` to `PrivilegedTeacherA.act`; its `known` is false and its private latch cannot engage. Teacher-executed steps disable the deployable latch and pass the private latch to `OutcomeTracker`, which requires a latch for success. Therefore the existing T0 teacher path cannot succeed even with perfect measured state. T0 still enters FINAL frequently (table); `final_reached=0` is a different optional terminal code and must not be read as zero FINAL entries. T0 also retains GT map privilege.

The bounded CPU unit uses actual pinned GTView/teacher/core/OutcomeTracker, a fixed FINAL subgoal and inert reach-grid fixture: T and the measured-latch positive control reach SUCCESS after10 counted steps; T0 and no-detection controls never accumulate a hold. This is one synthetic state with a held latch, not a requester/filter integration replay or a one-second closed-loop flight. Fresh independent static and post-unit reviews are recorded separately. Historical T0, D2=T and all training artifacts stay unchanged. **GT essential / irreducible privilege gap is NOT_ESTABLISHED** by this T0 result.

Per-step actual latch/hold-reset causes, true range/velocity error, FOV and track loss were not stored: **NOT_RECORDED**. The stride20 probe samples every2s and cannot reconstruct a1s continuous hold. Student success after FINAL remains low, but its exact failure causes need a planned instrumented study after the T0 wiring is addressed.

## Execution, limitations and continuation

Train started 2026-12-05T13:43:47+0900, finished 2026-12-05T18:35:44+0900, measured wall_s=17517.1; launcher `TRAIN_EXIT0`, processes ended and GPU compute idle before audits. Peak whole-GPU memory=6162MiB, RSS=9.234GiB. TensorBoard port6006 remains running.
Both `calib_mix.json` and `train.json` remain `host_valid=false`, faults_before0/faults_after−1. This is missing internal journal evidence, not a recorded fault increase. Each stage launcher brackets faults0→0; post-run full kernel journals and all bounded-check windows also read0→0. The original receipts are not repaired or silently promoted. The first strict audit stopped on the missing train host receipt; R1 and the explicit-limitation R2 are both preserved.

Raw: `/home/fair/motar_tmp/vnext_student_20261205/run_T1/`; pinned source: `.../pin_033f5aa6/`; takeover analysis: `/home/fair/motar_tmp/vnext_student_takeover_20261205/`. Machine JSON binds original JSON/logs/probes/checkpoints/launchers by SHA256, plus source and analysis scripts. It includes actual launch argv, environment, intervals and post-run execution receipts. No new GPU cohort was run.

Reanalysis, after confirming idle compute and the preserved pin: use the bounded environment in `POSTRUN_ANALYSIS_PLAN.json` and `audit_completed_run_r2.py --root-postrun-go --out <NEW_JSON>`. The original result directory is read-only. Unmeasured or incomplete fields stay explicitly missing.

Next decisions: repair T0 by separating tracking confirmation from GT-use provenance, with unchanged-T/GT-isolation/positive-negative controls and a fresh planned cohort; separately diagnose measured-state student filter behaviour before any remedy. Teacher/filter/rule changes, C1′ PPO or another gate require the user decision in the handoff. No push or main merge.

Follow-up issues: `motar-5la.41` (T0 confirmation repair, user decision), `motar-5la.42` (student filter diagnosis), `motar-5la.43` (missing internal kernel observation). Task `motar-5la.40` records this completed takeover audit/diagnosis, not any repair.
