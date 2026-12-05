# Final independent student result review — 2026-12-05

Reviewer: Codex agent `/root/student_final_audit_review`; model **UNKNOWN**; usage **USAGE_UNKNOWN**. Source: `vnext/dev` / pinned `033f5aa6b27c1bd5d20dac26923d14dbaf4b0052`.

**Evidence verdict: LIMITED_VALIDITY. Numerical recomputation: PASS. Computed §8.4 outcome: STUDENT_DEV_FAIL at both densities.** This review does not satisfy the plan's literal independent **Opus** reviewer condition. No GO or next-gate promotion is attested.

## Independent result

I read the actual plan §8.4 and §12, A1, driver and final artifacts before comparing the root conclusion. After explicit post-run GO and TRAIN_EXIT 0, I independently recomputed all five arms from the saved 512-entry episode vectors, including route exclusions, every outcome/rate/Wilson interval, FINAL/detection milestones, pooled non-SCAN intervention, scene/gid pairing, exact McNemar and paired bootstrap retention (10,000 draws; seed 20261205).

| Final ON | 20 bars | 205 bars |
| --- | ---: | ---: |
| Valid episodes | 512 | 510 |
| Success | 11 | 13 |
| Obstacle CRASH | 1 | 0 |
| TARGET_COLLISION | 2 | 7 |
| Intervention share | 10.3084996% | 18.7003534% |
| S/T retention | 3.3033033% | 5.3061224% |
| Retention bootstrap 95% CI | [1.5243902%, 5.3291536%] | [2.6817364%, 8.3333333%] |
| §8.4 label | STUDENT_DEV_FAIL | STUDENT_DEV_FAIL |

TC and obstacle-crash gates hold; intervention exceeds 10% at both densities. Rounding the 20-bar share to 10% would change the verdict incorrectly. OFF has 138/512 and 44/510 successes, but 25/512 and 229/510 obstacle crashes and 12/512 and 20/510 target collisions. ON-only/OFF-only success discordances are 2/129 and 13/44. OFF is not an admitted remedy.

G-BC controls pass. DAgger's beta/curriculum/seed/stride schedule, per-batch MSE totals, unsafe/divergence checks and StopRule timing independently match the final receipt; it ended at iteration 8 (`max_iters`). The correct best is collecting **iteration 6**, score 0.0244446397994 (9/512 and 16/511), narrowly above iteration 8's 0.0244140625. This is the pre-collection student, before iteration-6 refitting. `dagger_best.pth`, `student_iter6.pth` and both S6 bindings agree at SHA256 `921e7fefc49b629093c8aa99f88bee79fabb3bdb18e97f3938a4349e1986710a`.

Root AUDIT_R2 matches the independent outcomes, paired tests/CIs and checkpoint identity exactly. All 52 bound artifact hashes matched current files. The draft's 13 source hashes match both the preserved pin and exact committed bytes. Embedded audit/actor/unit/execution objects match their actual artifacts. The actor helper source and actual result support strict actor compatibility with an accepted valid control and missing-key rejection; both checkpoints are weights-only and full PPO launch admission FAILS. No conversion or launch was performed.

## Findings and limits

- `calib_mix.json` and `train.json` remain internally `host_valid=false`, before 0 / after −1. Their launchers bracket zero→zero; final kernel journals and bounded checks also report zero→zero. These corroborate no recorded fault increase without changing the missing observations. Original failed strict audit attempts remain preserved. This is the reason for LIMITED_VALIDITY.
- This Codex reviewer has no visible concrete model identity and cannot attest the named Opus review. The final record must retain that qualification.
- Actual hold/latch-reset/NOT_CLOSE/track-loss/FOV causes were not stored. They remain NOT_RECORDED; two-second probe samples cannot establish a one-second continuous hold. Contact-closer and pre-FINAL magnitude summaries were not independently reconstructible from the episode vectors.
- T0's confirmed/used-GT wiring blocks the private latch while teacher execution disables the deployable latch. The source chain supports the draft's confounded-ablation wording. The synthetic unit is a fixed-state predicate control, not a requester replay or repaired-cohort experiment. A GT-essential claim is NOT_ESTABLISHED.

No numerical or provenance blocker was found in DRAFT_RESULT.md / DRAFT_RECORD.json. Before freezing, fix the schema spelling `STUDENT_IMTIATION`, scope the unchanged-source sentence to closeout, and replace the pending-review placeholder. The SHA256 bindings in FINAL_REVIEW.json identify the exact draft reviewed; these requested editorial changes do not authorize changing measured numbers.

The successful independent recomputation ran on core 13, nice 10, hidden CUDA, one BLAS/OMP thread, a 2 GiB VM cap and a 120 s timeout with 10 s kill grace. Kernel counts were 0→0. The reviewer wrote only its external audit directory, did not deserialize checkpoints or probes, and made no tracked-file/run-output edits or commits. No teacher/filter/rule remedy, new cohort, PPO/next gate, push or main merge is authorized by this review.
