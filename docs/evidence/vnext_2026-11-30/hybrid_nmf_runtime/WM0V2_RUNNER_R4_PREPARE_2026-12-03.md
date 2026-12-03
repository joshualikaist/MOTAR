# Hybrid NMF recovery — phase 1 done, ceiling amendment A2, runner r4, phase-2 prepare (2026-12-03)

**Phase-2 prepare with runner r4 ended AWAITING_APPROVAL (exit 10). Phase-2 execute (training and evaluation) is
NOT_RUN and needs a separate user approval.** All work ran on the CPU, with no GPU, no push and no main merge. Label
DEV. Machine-readable bindings: `WM0V2_RUNNER_R4_BINDINGS_2026-12-03.json`. Bead: motar-5la.30. Follows
`WM0V2_RUNNER_R3_2026-12-03.md`.

## 1. What happened before this record (runner r3, not previously committed)

- **Phase 1 on WM-0 v2: CALIBRATION_COMPLETED**, exit 0.
  - Data receipt sha `378eb084…`.
  - Timing receipt `~/motar_tmp/vnext_nmf_recovery_20261203_r3/calib/TIMING_RECEIPT.json`, sha `b20c550a…`.
  - Six arms on CPU14, 102 s. Kernel faults 0 → 0.
- **Phase-2 prepare with r3: BUDGET_EXCEEDS_CEILING**, exit 9.
  - Record: `~/motar_tmp/vnext_nmf_recovery_20261203_r3_phase2/BUDGET.json`, sha `f6ddb0e1…`. It is kept unchanged as
    the record of the exceeded ceiling.
  - hyb_mod B = 15,152 s, above the per-arm ceiling of 14,400 s.

## 2. Plan amendment A2 (user decision, option A)

- **User decision (2026-12-03, given to the root session):** "A로 진행해". Raise the per-arm ceiling to 4.5 h and
  change nothing else.
- **The amendment:** `~/motar_tmp/vnext_nmf_repair_20261202/RUN_PLAN_r1_AMENDMENT_A2_2026-12-03.json`, sha `2292aedb…`.
  - It amends `RUN_PLAN_r1.json` (`6acd1911…`) and sits on top of A1 (`dd389f8b…`).
  - Neither the plan nor A1 was edited.
- **The only change** is `budget_ceiling_s_per_arm`, 14,400 → 16,200 s.
- **Unchanged:**
  - the formula B = ceil(1.5·(N_train·max t_train + N_val·max t_val) + 600) and the outer cap B+300;
  - the 44,100 s training and 86,400 s unit ceilings;
  - the data and seeds, epochs, sizes, arms and pairs, evaluation cohorts, gates, stop rules and every A1 change.
- **Wording note (review P3-4):** A2's key `reason.measured` holds budgets computed by the formula from the measured
  calibration maxima. The budgets themselves are not measured durations. A2 stays byte-unchanged.

## 3. Runner r4

`~/motar_tmp/vnext_nmf_repair_20261202/runner_r4/` is a copy of r3. Its manifest is `RUNNER_FROZEN_r4.json`, sha
`d9637c9a…`. runner_r3 is unchanged and still matches `19f1e176…`. The diff from r3 is in
`r3_to_r4.diff`.

- **`phase2_full_dev.py`:**
  - `ARM_CEILING_S = 16200`.
  - A2 is pinned by sha. A2 must amend the pinned plan, sit on the pinned A1, set exactly 14,400 → 16,200, and keep
    44,100 s and 86,400 s.
  - Budget and result schemas are r4. BUDGET.json records A1, A2 and the r3 runner manifest.
  - Execute refuses an r3 budget, a budget not bound to the pinned receipt and r3 runner, and any per-arm B that is
    above 16,200 s or does not cover exactly the six arms.
- **`phase1_calibration.py`:** `--execute` is refused (`PHASE1_EXECUTE_DISABLED = True`), because phase 1 does not run
  again under r4.
- **`runner_common.py`:** only the manifest and test file names change.
- **Unchanged from r3:** `ENV_BINDING_r3.json`, `bind_env.py`, `nmf_timed_train.py` and `shard_check.py` are
  byte-identical. Cores, caps, data generation, training flags and evaluation do not change.

**Why the r3 phase-1 receipt stays valid.**
- The receipt binds the same frozen source manifest (`8bc783e1…`) and the same environment binding (`0f518a94…`,
  WM-0 v2).
- It binds the same calibration data and the same timing wrapper (`nmf_timed_train.py` `5daf020d…`).
- The per-arm ceiling is not an input of calibration; only phase-2 prepare and execute read it.
- r4 accepts exactly that receipt, pinned by sha (`b20c550a…`), and only while it is bound to the pinned, unchanged
  r3 manifest.

**Tests.**
- The r4 suite passes 72/72 on cores 2,3 with fake children: the 64 carried from r3 plus 8 new.
  - The ceiling boundary: B of 14,400, 14,401, 15,152, 16,199 and 16,200 passes, and 16,201 and 17,000 are refused.
    Under the r3 ceiling, every B above 14,400 is refused.
  - The real r3 receipt reproduces every number of the r3 BUDGET.json, and under 14,400 s it reproduces the r3
    refusal.
  - Receipt negatives: the receipt is forged, its runner, manifest, source or amendment binding is changed, or a
    calibration-relevant file has changed.
  - Tampering with the r3 runner directory or its manifest is refused.
  - The A2 binding, execute refusals, the r4 BUDGET schema, the phase-1 execute guard, and the r3→r4 file set.
  - Every negative check has a positive control.
- The unchanged r3 suite, rerun on r3, passes 63/64. The one failure, `test_phase1_dry_run_names_new_root`, asserts
  that the phase-1 root does not exist yet; it now exists because phase 1 has run. r4 carries that test adapted.

**Independent review.** A fresh-context Claude subagent on **Opus 5.5** reviewed read-only.
- `RUNNER_R4_REVIEW_r1.md`: PASS_WITH_LIMITS, conditional on P2-1. r4 did not pin the receipt: a forged receipt with
  halved hyb_mod timings was accepted, and B fell to 7,876 s. Fixed by the sha pin in prepare and execute.
  P3-1, P3-3, P3-5 and P3-6 were also fixed.
- `RUNNER_R4_REVIEW_r2.md`: **PASS_WITH_LIMITS, no P1 or P2.** The same reviewer ran round 2, so it is not
  independent of round 1.
- Open P3s:
  - no test runs the real `prepare` end to end (its pieces are tested on real values);
  - `isinstance(v, int)` also accepts bool, which a runner-written budget cannot contain;
  - the 44,100 s training ceiling now binds before 3 × (16,200 + 300) = 49,500 s; current headroom is 2,112 s.

## 4. Phase-2 prepare with r4

- **Run:** CPU12 and CPU14 (siblings 13 and 15 idle), 12 GiB, nice 10, `env -i`, timeout 7200 s. Started 13:08:46 and
  ended 13:18:11 KST. Data generation: train 511 s, val 50 s. Kernel faults 0 → 0.
- **Output:** new root `~/motar_tmp/vnext_nmf_recovery_20261203_r4_phase2`. The r3 prepare folder was not touched.
- **Data:** N_train 2,878 and N_val 286 episodes. The shards decompress to the same bytes as the r3 prepare; the
  `.gz` files differ only in the gzip header timestamp.
- **BUDGET.json:** sha `139d5ea1c7672874ae3d3ae30bf0adaa33532ea5dfe2fa57c3c5f2ce3c2dcaa1`, state
  **AWAITING_APPROVAL**, no problems.

| arm | B (s) | outer cap B+300 (s) |
| --- | ---: | ---: |
| hyb | 13,226 | 13,526 |
| hyb_mod | 15,152 | 15,452 |
| C | 1,332 | 1,632 |
| hyb_unif | 13,051 | 13,351 |
| hyb_conv | 1,341 | 1,641 |
| hyb_nores | 12,885 | 13,185 |

- **Pair schedule** (CPU12 / CPU14, run in this order):

  | pair | pair cap (s) |
  | --- | ---: |
  | hyb + hyb_mod | 15,452 |
  | C + hyb_unif | 13,351 |
  | hyb_conv + hyb_nores | 13,185 |

- **Upper bounds:**
  - training caps sum to 41,988 s against a ceiling of 44,100 s;
  - the whole unit sums to 74,388 s (about 20.7 h) against a ceiling of 86,400 s. That figure includes data
    generation 4,800 s, checks 1,800 s, preflight 600 s and evaluation 25,200 s.
- **Caps are upper bounds**, not predicted durations.

## 5. Phase-2 execute command (NOT run; needs the user's approval)

```bash
R4=/home/fair/motar_tmp/vnext_nmf_repair_20261202/runner_r4
ENVI="env -i PATH=/usr/bin:/bin HOME=/home/fair LC_ALL=C CUDA_VISIBLE_DEVICES= PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1"
PY=/home/fair/miniconda3/envs/aerialgym/bin/python
( ulimit -v 12582912; $ENVI /usr/bin/timeout -k 10 86400 /usr/bin/nice -n 10 /usr/bin/taskset -c 12,14 $PY -B $R4/phase2_full_dev.py \
  execute --prepared-root /home/fair/motar_tmp/vnext_nmf_recovery_20261203_r4_phase2 \
  --budget-sha256 139d5ea1c7672874ae3d3ae30bf0adaa33532ea5dfe2fa57c3c5f2ce3c2dcaa1 --execute )
```

**Still open:**
- The collision criterion is NOT_FIXED (`PREPARATION_2026-12-03.md` §5). Execute runs no endpoint analysis.
- The target "slow-to-zero versus D-2026-12-01-5" question is open (`WM0V2_RUNNER_R3_2026-12-03.md` §2).

## Git traceability

- Branch `vnext/dev`, base `432c9f0b`.
- This commit adds this record, the bindings JSON, `RUNNER_R4_REVIEW_r1.md`, `RUNNER_R4_REVIEW_r2.md`, a family-index
  entry and a WORKLOG entry.
- External plan, runner and outputs are bound by path and SHA-256.

## Status note appended 2026-12-03 (amendment A3)

The collision criterion that this record calls NOT_FIXED is now fixed by
`NMF_COLLISION_CRITERION_A3_2026-12-03.md` (JSON `NMF_COLLISION_CRITERION_A3_2026-12-03.json`), before any phase-2
training or evaluation output exists: the `hyb` total closed-loop collisions over all test_ho scenes (M1, plus M2 on
LOST scenes) must be 0; final verdict = analyzer `claim.verdict` AND that gate, applied by
`tools/vnext_nmf_collision_gate.py`. It is a sanity check of the shared non-learned searcher, not a research result.
The text above is unchanged. Runner r4, BUDGET.json and the phase-2 execute command are unaffected; execute is still
NOT_RUN and needs the user's approval.
