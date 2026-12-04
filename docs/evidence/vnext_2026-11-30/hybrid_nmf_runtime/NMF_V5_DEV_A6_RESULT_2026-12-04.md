# Hybrid-NMF on WM-0 v5: DEV result (amendment A6) — 2026-12-04

**Final verdict: NOT_SUPPORTED (DEV).** The A3 collision gate PASSES with 0 hyb collisions, but the frozen analyzer's
claim test fails on one of its four parts: hyb − A on M2_rmst. The label is DEV_NOT_INTERPRETED_AS_JUDGMENT. This is not
a judgement result and makes no real-flight claim.

Every number below comes from the committed copies listed at the end. Usage: USAGE_UNKNOWN.

## How the result was produced

- **Plan.** RUN_PLAN_r1 with amendments A1–A6. A5 (`6eb83c37…`) fixes the claim test and the A3 gate. A6
  (`a96c1f07…`) adds the oracle correction and the evaluation-only resume.
- **Generator.** WM-0 v5 (binding `589e0e57…`).
- **Training: runner_r5_v5_r1** (phase-2 execute3, 10:41–13:24 KST). It trained all six arms: hyb, hyb_mod, hyb_unif
  and hyb_nores on CUDA, C and hyb_conv on CPU. The CUDA probe passed. The test_ho evaluation then failed with
  FAILED_PHASE on an `orc_gen` StartInadmissible error at seed 400139, after 141 of 300 records. That receipt is kept as
  is (`040eebef…`).
- **Evaluation: runner_r5_v5_r2** (`phase2_eval_resume.py`, 13:57–18:14 KST).
  - It used the six checkpoints from execute3, verified against that receipt; no arm was retrained.
  - It re-evaluated all 300 test_ho scenes and all 90 test_id scenes, with all 10 arms, workers 2 on CPU12 and CPU14.
  - The A6 entry `nmf_eval_a6.py` conditions only the `orc_gen` M2 particle starts on lattice admissibility.
- **Run checks.**
  - The exact record checks passed for both splits: 300 and 90 records, 0 problems.
  - The kernel fault count was 0 before and 0 after.
  - test_ho took 11880 s and test_id 3558 s.
- **Reproducibility.** Of the 141 partial records from execute3, 140 are identical after re-evaluation (wall_s
  excluded). Seed 400139 differs only in its `orc_gen` entries, as A6 intends.
- **Reuse not taken.** The 141 partial records were not reused, because the resume entry checks the exact 300-seed
  cohort.

## Claim test (test_ho, primary)

Each row is a paired scene-bootstrap 95 % CI with 2000 resamples (seed 0) and n = 287 LOST scenes. Negative values
favour hyb.

| contrast | metric | mean diff | 95 % CI | upper < 0 |
| --- | --- | --- | --- | --- |
| hyb − A | OL_m2_nll | −1.300 | [−1.548, −1.085] | yes |
| hyb − A | M2_rmst (s) | +0.038 | [−1.060, +1.214] | **no** |
| hyb − C | OL_m2_nll | −0.488 | [−0.571, −0.403] | yes |
| hyb − C | M2_rmst (s) | −2.497 | [−3.953, −0.999] | yes |

The analyzer verdict is NOT_SUPPORTED, because the claim needs all four upper bounds below 0.

**A3 gate.** hyb collisions total 0 (M1 over 300 scenes, M2 over 287 LOST scenes), so the gate PASSES. The final verdict is
the analyzer verdict AND the gate: **NOT_SUPPORTED**.

**test_id (secondary, 90 scenes, 80 LOST).** NOT_SUPPORTED:
- hyb − A OL_m2_nll −0.923 [−1.296, −0.583]
- hyb − A M2_rmst +1.384 [−0.935, +3.741]
- hyb − C OL_m2_nll −0.409 [−0.583, −0.239]
- hyb − C M2_rmst −0.466 [−2.797, +1.934]

**test_ho means (descriptive).**

| arm | M2_rmst (s) | OL_m2_nll |
| --- | --- | --- |
| A | 11.76 | 6.574 |
| C | 14.29 | 5.762 |
| hyb | 11.79 | 5.274 |
| orc_gen (oracle, reported only) | 8.96 | 5.171 |

## Reading

hyb has a clearly better open-loop M2 likelihood than both A and C, and searches faster than C after a loss. Its
closed-loop M2 search time is not distinguishable from the hand-built A arm's: +0.04 s, CI ±1.1 s.

## Limits

- DEV only. The checkpoints come from one training seed after one epoch.
- The CI bounds depend slightly on record order, which varies between 2-worker runs (review r2 P3-6). This does not
  matter for the failed part, whose upper bound is +1.21 s.
- The v5 limits in A5 still apply:
  - corr=C goal-mass retention is 0.615;
  - the most-occluded goals are under-represented;
  - P22 does not cover hyb_unif or hyb_nores;
  - arms trained on CPU and on CUDA are mixed in some contrasts.
- `orc_gen` uses admissibility-conditioned particles (A6). It is reported only and is not part of the claim test or
  the gate.

## Files

All files are in this folder.

| File | sha256 |
| --- | --- |
| `NMF_V5_DEV_A6_SUMMARY_test_ho_2026-12-04.json` | `79026885…` |
| `NMF_V5_DEV_A6_SUMMARY_test_id_2026-12-04.json` | `939e92e4…` |
| `NMF_V5_DEV_A6_COLLISION_GATE_2026-12-04.json` | `f774712c…` |
| `NMF_V5_DEV_A6_RESULT_RECEIPT_2026-12-04.json` | `398868ca…` |
| `NMF_V5_DEV_A6_PARTIAL_CONSISTENCY_2026-12-04.json` | `a9fcd6a4…` |
| `NMF_V5_DEV_EXECUTE3_FAILED_RESULT_RECEIPT_2026-12-04.json` | `040eebef…` |

The raw records stay outside the repository:
- `~/motar_tmp/vnext_nmf_v5_dev_20261204/phase2_eval_a6/eval_test_ho.jsonl` (`f25c77d9…`)
- `~/motar_tmp/vnext_nmf_v5_dev_20261204/phase2_eval_a6/eval_test_id.jsonl` (`53dd4aa0…`)
