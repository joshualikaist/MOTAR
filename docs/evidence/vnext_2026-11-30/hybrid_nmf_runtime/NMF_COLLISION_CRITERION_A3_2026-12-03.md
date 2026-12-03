# Hybrid NMF — amendment A3: the collision criterion (2026-12-03)

**Criterion (fixed before any phase-2 training or evaluation output exists):** the `hyb` arm's total closed-loop
collisions over all test_ho scenes (seeds 400000–400299), M1 on every scene plus M2 on every LOST scene, must be **0**.
If it is above 0, the claim is **NOT_SUPPORTED**, whatever the NLL and RMST results. The final verdict is
`SUPPORTED` only when the frozen analyzer's `claim.verdict` is `SUPPORTED` **and** this gate is `PASS`.

Machine-readable form and SHA-256 bindings: `NMF_COLLISION_CRITERION_A3_2026-12-03.json`. Bead: motar-5la.30.

## 1. What this gate is, and what it is not

**In this 2-D closed-loop evaluation the NMF never steers the vehicle.** Each arm only supplies the belief (and the
line-of-sight occupancy used to score views) that the shared viewpoint rule uses to pick a view goal. Motion comes from the same non-learned searcher for every arm:

- `episodes.choose_view` accepts only straight 1.5 m moves for which `segment_reachable` finds every sampled point
  (0.1 m spacing) on a cell the arm's motion map marks free.
- That motion map is the vehicle's **own** map, `own_map == FREE` (`ArmState.motion_free` in WM-0 `episodes.py`;
  `LearnedArm.motion_free` and `Wm0Arm.motion_free` in the NMF `evaluate.py`). Unknown cells are never entered.
  These are the cells the vehicle has observed free, **plus its own current cell**: `sensing.observe` marks it FREE
  every frame, even when that cell is occupied in the ground truth (`m[a_ij] = FREE`). If the vehicle ever enters an
  occupied cell, that cell becomes "free" in its own map, and later moves may pass through it. One entry can
  therefore produce further collision frames. Only WM-0's oracle arm `known` uses ground-truth free cells; that arm
  is not in the NMF evaluation.
- `Agent.act` adds 1 for every 0.25 s frame in which the vehicle's cell is occupied in the ground-truth grid.

So **zero collisions is expected by construction for every arm**, apart from a rare edge case of the reachability
check (§3), which the own-cell rule above can extend. The gate is a regression and safety sanity check: the hybrid's belief must not lead the shared
navigation into obstacles. **It is not a research result and not a claim about learned obstacle avoidance.** A PASS
adds no evidence for the method. A FAIL means the hybrid's view goals drove the shared searcher into an obstacle.
Under the user's rule that any obstacle collision is a CRASH (D-2026-11-30-4), that outcome is treated as disqualifying.

## 2. Why an amendment is needed

- The frozen analyzer `vnext_nmf_analyse.py` (sha `3107dc08…`) reports collisions per arm, as the mean and count of
  `M1_coll` and `M2_coll`. Its `claim.verdict` reads only the four endpoint conditions: the upper ends of the paired
  95 % CIs of hyb−A and hyb−C, for M2 NLL over 0–10 s and for M2 RMST capped at 30 s.
- The README PLAN lists collisions as a secondary endpoint. D-2026-12-02-7 asks that collisions stay at the level of
  the other arms. Neither sets a number, a comparator or a test. `PREPARATION_2026-12-03.md` §5 therefore recorded
  the criterion as NOT_FIXED.
- **User decision (direct, 2026-12-03, given through the root session):** fix the criterion now, before training.
  The root session chose the criterion above under the user's standing rule (D-2026-11-30-4: "Any obstacle collision is
  CRASH").
- **User agreement to the criterion (direct, 2026-12-03, relayed by the root session):** asked "충돌 기준을 안전
  점검으로 두는 것(hyb 충돌 0건이 아니면 기각)에 동의하시는지" ("Do you agree to treat the collision criterion as a
  safety check, rejecting the claim unless hyb has 0 collisions?"), the user replied "1. 동의" ("1. Agree"). This
  agreement covers the criterion only. It does not approve any training or evaluation run.

## 3. Base rate in earlier records (descriptive)

The checker's `baserate` mode was run on all ten WM-0 / WM-0A record files in
`~/motar_tmp/vnext_20261202_claude/wm0/out/*.jsonl`. Output:
`~/motar_tmp/vnext_nmf_collision_a3_20261203/WM0_COLLISION_BASERATE.json`. M2 is counted on LOST scenes only, as the
analyzer counts it.

| Quantity | Value |
| --- | ---: |
| Record files / scene records | 10 / 1,836 |
| Closed-loop arm-episodes, M1 / M2 | 9,561 / 9,005 |
| Collision frames, all arms | 3 |
| Collision frames, arms other than the oracle arms `known` and `orc_gen` | 0 |

The three collision frames:

| File | Seed | Arm | Phase | Frames | Motion map of the arm |
| --- | ---: | --- | --- | ---: | --- |
| `wm0_main.jsonl` | 55 | `known` (oracle) | M1 | 1 | ground-truth free cells |
| `wm0_main.jsonl` | 55 | `orc_gen` (oracle) | M2 | 1 | own map, FREE cells |
| `wm0a_eth.jsonl` | 55 | `orc_gen` (oracle) | M1 | 1 | own map, FREE cells |

- These records come from the WM-0 arm sets (`opt`, `A`, `vi`, `iso`, oracles and others). None of them is `hyb`.
  This base rate is context for the criterion, not a prediction for the hybrid.
- The brief that requested this amendment described the base rate as "1 collision in the oracle `known` arm over 400
  scenes". The measured count above is 3 frames over 1,836 records, all on seed 55 and all in oracle arms. The two
  `orc_gen` frames show that motion restricted to own-map FREE cells is **not** a strict guarantee.
- **Cause: UNEXPLAINED (not tested).** A candidate mechanism, found by reading the code only: `segment_reachable`
  checks points 0.1 m apart on 0.5 m cells, while `Agent.act` checks the frame positions, 0.375 m apart along the
  segment. A segment that clips a cell corner over less than about 0.1 m can pass the first check and still place a
  frame position inside the occupied cell. No episode was replayed to confirm this, because a replay would be a
  simulator run outside this unit's scope.
- Consequence for this criterion: the edge case can in principle hit any arm that uses own-map motion, `hyb` included.
  The gate does not excuse it; a single frame makes the verdict NOT_SUPPORTED.

## 4. Scope and how the final verdict is formed

| Item | Rule |
| --- | --- |
| Records | phase-2 evaluation `eval_test_ho.jsonl`, exactly the 300 seeds 400000–400299, split `test_ho`, no duplicates, no record with evaluation errors |
| Gated arm | `hyb` only |
| Counted | `m1[hyb].collisions` on every scene, plus `m2[hyb].collisions` on every scene with `m2_status == "LOST"` |
| Gate | PASS if the sum is 0, otherwise FAIL |
| Reported, not gated | every other arm present: A, C, the ablations `hyb_unif`, `hyb_conv`, `hyb_nores` and `hyb_mod`, and `opt`, `vi`, `orc_gen`. Their collisions do not rescue or fail the claim |
| test_id | not part of the gate; descriptive only |
| Open-loop streams | no motion, so no collisions; not part of the gate |
| Final verdict | `SUPPORTED` iff analyzer `claim.verdict == "SUPPORTED"` and gate PASS; otherwise `NOT_SUPPORTED` |
| Refusal | missing or malformed input: no verdict is issued (`REFUSED`, exit 2) |

The final verdict keeps the label the run carries. Under amendment A1 the recovery run is labelled DEV. This addendum
fixes only the collision criterion of `PREPARATION_2026-12-03.md` §5. It does not turn the run into judgment
evidence, and it changes none of §5's other requirements for that.

## 5. The checker

- **Tool:** `tools/vnext_nmf_collision_gate.py`. It uses the standard library only.
- **The frozen analyzer is not edited.** The checker recomputes only the analyzer's per-arm endpoint means and the
  paired contrast means, to bind the summary to the records. The checker refuses unless the analyzer file given to it
  hashes to `3107dc08…`.
- **Inputs:** the evaluation records (the source of the exact integer counts) and the analyzer's summary JSON.
- **Cross-checks against the summary:**
  - `n_scenes` equals the number of records;
  - `claim.parts` is exactly the four pre-registered booleans, and `claim.verdict` agrees with them;
  - summary `errors` is empty;
  - for every complete arm, the summary's `M1_coll` and `M2_coll` counts equal the record counts, and mean × n equals
    the record totals. A summary cannot hide a collision that is present in the records.
- **Refuses (exit 2) on:**
  - a missing `collisions` field, or a missing `hyb`, A or C entry;
  - a LOST scene without M2, or an M2 entry on a NO_LOSS scene;
  - a count that is not an integer, is a bool or is negative;
  - a wrong split, or missing, extra or duplicate seeds;
  - evaluation errors;
  - an inconsistent summary;
  - an existing output file (exit 3).
- **Ties the summary to the records** (review r1 P1-1). For `hyb`, A and C, the per-arm means and counts of
  `M1_rmst`, `M2_rmst`, `OL_m1_nll` and `OL_m2_nll` are recomputed from the records the way the analyzer computes
  them, and must match the summary to a relative 1e-9. A summary from another run on the same seeds is refused.
- An arm that is only reported and is incomplete would be written as `NOT_RECORDED` rather than refused. With real
  evaluator records this cannot happen: the evaluator drops an arm only after an exception, which also fills
  `errors`, and records with errors are refused.
- **Checks the claim against its contrasts** (review r2 P3-A, fixed after r2). Each `claim.parts[k]` must equal
  "upper CI end < 0" of `contrasts[k]`. That contrast's paired mean and n must match the records. The bootstrap CI
  bounds themselves are not recomputed. Limit: a summary whose CI bounds were edited by hand, or that came from a
  non-frozen analyzer, would not be detected. The analyzer hash pin shows only that the frozen file is present, not
  that it wrote the summary.
- The output JSON carries the run label: DEV under A1, not judgment evidence. `RUN_LABEL` is a fixed constant. Reusing
  the tool for a judgment run needs a new amendment and a new label.
- **Usage after an approved phase-2 run and the analyzer run:**

  ```bash
  python -B tools/vnext_nmf_collision_gate.py gate --records <root>/…/eval_test_ho.jsonl \
      --summary <NMF_SUMMARY.json> --analyzer ~/motar_tmp/vnext_20261202_claude/hybrid_nmf/tools/vnext_nmf_analyse.py \
      --out <new COLLISION_GATE.json>
  ```

- **Tests:** `tests/test_vnext_nmf_collision_gate.py`, synthetic data only. The counts and the run are in the JSON
  record and the WORKLOG.
  - 0 collisions gives PASS and SUPPORTED, with non-zero episode counts asserted.
  - One `hyb` collision in M1, or one in M2, gives NOT_SUPPORTED.
  - Collisions in A, C or `hyb_mod` are reported and do not fail the gate.
  - An analyzer NOT_SUPPORTED stays NOT_SUPPORTED.
  - The refusal cases above, each next to an accepted positive control.
  - A summary that hides a `hyb` collision is refused.
  - A forged claim is refused: rewritten to SUPPORTED against its contrasts, a shifted contrast mean, a wrong
    contrast n, or no contrasts. This is also tested on a real analyzer summary.
  - A summary from another run (shifted `hyb` M1 times, or a changed A open-loop log-probability) is refused.
  - Malformed types are refused: a record that is not an object, a float seed, a summary that is a list.
  - CLI refusals, as exit 2 without a crash: an analyzer with the wrong hash, a missing summary, a malformed line, an
    output directory that does not exist. An existing output gives exit 3.
  - One integration test runs the **real frozen analyzer** on synthetic records, in a temporary directory. The clean
    set gives SUPPORTED/PASS. With one `hyb` M2 collision, the analyzer still says SUPPORTED and the gate turns the
    verdict into NOT_SUPPORTED. A third case passes the records of a NOT_SUPPORTED run with the summary of a SUPPORTED
    run; the checker refuses it.

## 6. Timing: fixed before any phase-2 output exists

- Phase-2 execute has not run. The r4 prepared root `~/motar_tmp/vnext_nmf_recovery_20261203_r4_phase2/` holds only
  the prepare outputs: BUDGET.json, STATUS, data, checks, logs and kernel, 12 files. It has no checkpoints, training
  logs or evaluation records.
- The original attempt's `eval_test_ho.jsonl` and `eval_test_id.jsonl` are 0 bytes (sha `e3b0c442…`, the empty
  file).
- The only test_ho evaluation output that exists is the 2026-12-02 smoke run, `hybrid_nmf/out/smoke/eval_smoke.jsonl`:
  2 scenes, untrained models, not results. It was not read for this amendment.

## 7. Independent review

A fresh-context Claude subagent on **Opus 5.5** reviewed read-only. Committed copies are in this folder.

- `COLLISION_A3_REVIEW_r1.md`: **FAIL** on one P1.
  - P1-1: the summary was not tied to the records. A summary from another run, a SUPPORTED one, was accepted for
    NOT_SUPPORTED records.
  - P2-1: the binding JSON was missing.
  - P2-2: the own-cell FREE rule was undocumented.
  - P3s: crashes on malformed input, NOT_RECORDED wording, run label, float seed, numpy skip.
  - All were fixed.
- `COLLISION_A3_REVIEW_r2.md`: **PASS_WITH_LIMITS**, no P1 or P2. The same reviewer wrote both rounds, so r2 is not
  independent of r1.
  - P3-A: the claim was not checked against its contrasts. Fixed after r2, as described in §5, and tested; not
    re-reviewed.
  - P3-B: wording, fixed.
- Remaining limits:
  - the CI bounds are not recomputed (§5);
  - the cause of the seed-55 collisions is unexplained (§3);
  - the criterion counts as fixed in Git only once this commit lands before phase-2 execute.

## 8. What does not change

- **Training is not affected.** The criterion only reads evaluation records after the run. Runner r4
  (`RUNNER_FROZEN_r4.json` `d9637c9a…`), `BUDGET.json` (`139d5ea1…`), the phase-2 execute command and its approval
  status are untouched.
- Also unchanged:
  - the frozen analyzer;
  - the README PLAN;
  - `RUN_PLAN_r1.json` and amendments A1 and A2;
  - the evaluation code;
  - every committed preregistration and record.
- A3 sits on top of README PLAN, A1 and A2, and the JSON binds them by hash.
