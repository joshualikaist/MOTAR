# N1 pre-launch review r2 (diff-only): fixes `1e4cde3..2421d8a`

Reviewer: Claude Opus 5.5, 2026-12-09.

- **Scope:**
  - `git diff 1e4cde3 2421d8a`: b7ca283, 7c4be07, 67158ae, 2421d8a;
  - `PLAN_N1_DRAFT.md/.json` and README "Review fixes";
  - `final_tests/`, `review/mut*_after_fix.log` and `probe/dynobs_drawonly_all.*`.
- **Constraints followed:**
  - I wrote only under `review/`.
  - No CUDA. Cores 16-23, one BLAS thread, at most 2 jobs at a time.
  - No tree copies. The scratch tree is still clean at 2421d8a.

## Verdict: GO_WITH_FIXES (plan text only; no code change and no further review needed)

Every code finding of r1 is resolved correctly. The Newcombe interval is verified independently. The new retrain
rule is sound. The author's route-exclusion deviation is correct, and my r1 P3-2 was partly wrong (see 4).

One process item remains: the post-port checks (P2-5) are not written into the plan. A few P3 notes follow.

## Evidence I produced in r2

- **`newcombe_check.py` / `.log`:** my own Newcombe method 10, written from the formula (Fagerland, Lydersen & Laake
  2014, "Newcombe hybrid score"), not from the author's code.
  - On 20,000 random 2 × 2 tables (n 1-400) it agrees with `vnext_n1_analyse.newcombe_paired_ci` to
    max |Δ| = 1.1e-15.
  - The table (36, 12, 2, 0) gives **[0.0569, 0.3404]** in both. That matches my recollection of Newcombe's (1998)
    published method-10 value for this example. I could not check it against the paper offline.
  - Coverage at n = 256 (4,000 reps): 96.6 % for the one-sided pattern (0, .05, 0, .95) that broke the r1 interval
    at 48 %; 96.7 % for (0, .03, .01, .96); 95.0 % for (.5, .1, .1, .3).
- **`r2_n1_analyse.log`:** 18 tests OK. **`r2_lab.log`:** 38 tests OK. Both rerun at 2421d8a.
- **Not rerun:** `test_vnext_n1_eval` (505 s). I relied on `final_tests/n1_eval.log`, 12 OK, and on the mutation logs.

## 1. r1 findings

| r1 | Status | Notes |
|---|---|---|
| P1-1 retrain rule | **Resolved** | One-sided on degradation of off. Margins are fixed before data. The 10 % bar is applied to the off arm, and moving-obstacle crashes are separated. Tests cover off worse, the bar alone, off better (on-arm moving crashes give NO_DEGRADATION_DETECTED), a wide CI giving INCONCLUSIVE, and a route mismatch. See 3. |
| P2-1 CI | **Resolved** | Newcombe method 10, verified above. The exact McNemar p is kept: two-sided, plus one-sided in each direction. |
| P2-2 environment card | **Resolved** | Card checked against code: `hidden` occluded preference and its fallback order (`bench.py:422-423`); moving-obstacle placement, motion, 0.15 m/s and the 0.95 m swept box; top rows 19/468 = 2/58; watch_v1 parameters; the 2.0 m/s cap; D-2026-12-09-1. The card describes `depth_target_range` correctly as a perception option; my r1 wording ("target appears in depth") was imprecise. |
| P2-3 pairing | **Resolved** | Per-env full and 600-step prefix tape digests are now in `per_env_extra`. The analysis requires equality: full digests for same-length pairs, prefix digests across lengths, all arms against one reference. Otherwise it gives INVALID_PAIRING or INVALID. The all-cell probe: 0 of 384 routes differ on the 3 remaining cells (0 of 512 with r1's cell). Fail steps, bars, target and start are equal. |
| P2-4 reference test | **Resolved** | `mut1` now fails both tests. `mut2` fails the reference test at "realism generator state after setup"; the counter test correctly passes, because counter mode never reads that generator. The test steps `mtgt` 300 times inside the simulation hook. That mutates the run's target state, but symmetrically for on and off, and the bench comparison is now a separate 2-env run. Acceptable. |
| P2-5 port / CODE_MAP | **Partly** | CODE_MAP is updated. The plan still does not require the post-port checks (see Remaining P2). |
| P3-1 smoke | Resolved | The text says the smoke shows plumbing only. |
| P3-2 route exclusion | **Resolved; r1 finding partly wrong** | See 4. |
| P3-3 KM | Resolved | `sighted_by` is None beyond the arm's horizon. Tested. |
| P3-4 plan text | Resolved | `limits[2]` and `also_reported` are corrected. |
| P3-5 digests | Resolved in the commit message | A small text error is now in the plan (new P3-a). |
| P3-6 path guard | Resolved | `BB`, `SRD.BBB` added. |
| P3-7 preparation timeout | Resolved | 2,400 s through a new `Experiment.resources`. It is validated against the existing plan keys, is part of `describe()` (so a resume refuses a change), and is tested. |
| P3-8 stopped arm / K24 load | Unchanged | Still in the plan's limits. Fine. |

## 2. Newcombe interval

- **Cell convention**, as `newcombe_paired_ci(both, only_a, only_b, neither)` = (n11, n12, n21, n22). Row = arm a,
  column = arm b, θ = p_a − p_b = (n12 − n21)/n.
- **Correlation term:** φ = (n11·n22 − n12·n21)/√(r1·r2·c1·c2), set to 0 when a margin is 0. This is method 10, with
  no continuity correction.
- **Bounds:**
  - L = θ − √((p_a−l_a)² − 2φ(p_a−l_a)(u_b−p_b) + (u_b−p_b)²);
  - U = θ + √((u_a−p_a)² − 2φ(u_a−p_a)(p_b−l_b) + (p_b−l_b)²).
- The marginal products and the δ/ε pairing match the formula, and my independent version agrees numerically
  (above).
- **In the analysis:** for Q3, a = off = CTRL_60 and b = on = CTRL_60_M2. For floor and SEARCH comparisons, a is the
  first-named arm.

## 3. The retrain rule and its tests

- **Combined collision without moving-obstacle crashes:**
  - `collisions()` counts CRASH with `crash_class != "moving_obstacle"` plus TARGET_COLLISION, over episodes valid
    at T.
  - `MEASURES[2]` applies the same event per arm, using each arm's own crash class.
  - Every CRASH has a class (≥ 0), so the comparison with the string is safe.
  - Correct.
- **INVALID_PAIRING:**
  - `routes_equal` uses full digests for same-length pairs (the Q3 pair is 600/600) and prefix digests otherwise.
  - Missing digests count as unequal, and `equal` also requires every b episode to be checked.
  - `retrain()` tests pairing first. The speed reading also returns INVALID_PAIRING; the prefix section reads INVALID.
  - Tested for both Q3 and prefix mismatches. Correct.
- **10 % bar:** `off_arm.collision_by_T["60"][d].above_bar` is the combined rate `> 0.10`, so equal passes, as
  D-2026-12-09-1 requires. It is checked per density, and either density triggers RETRAIN_INDICATED. Correct.
- **Decision logic:**
  - INVALID_PAIRING comes first, then any indicated reason (RETRAIN_INDICATED), then any bound outside its margin
    (INCONCLUSIVE), else NO_DEGRADATION_DETECTED.
  - Success is tested one-sided with `p_a_below_b = P(X ≥ only_b)`, and the collisions with `p_a_above_b`.
  - The margins are −5 pp on the success lower bound and +3 pp on the collision upper bound.
  - This matches the plan JSON.
- P3-b and P3-c below record two properties of the rule that should be stated, not changed.

## 4. Route exclusion: the author's deviation is sound

- **Tape semantics** (`bench_batched._tape_one`):
  - `fail = k` when the target transition k→k+1 fails (k = 0 also covers a failed reset);
  - no failure is `steps + 1`.
  - So a steps-long tape can record fail ∈ {0 … steps−1} ∪ {steps+1}, and never `steps`.
- **What the cell rule means:** the cell's literal `fail <= steps` is therefore the same as `fail < steps`.
- **The 60 s cell:** it executes transitions 0…599. A 1,200-step tape's fail = 600 lies outside it, so the 60 s cell
  keeps that episode.
- **The analysis:** `route_excluded(ep, T/dt)` maps fail ≥ T/dt to T/dt+1 and then applies `<= T/dt`. That is
  `fail < T/dt`, which matches both the cell and the native flag (`tape[2] <= step`, step ≤ T/dt−1).
- **The cross-check:** at the arm's own horizon, `episodes()` checks the rule against the recorded `ROUTE_FAIL`
  per env, and raises on disagreement. The test covers fail 599/600/601/0 and a tampered record.
- **Correction to r1:** my r1 claim, "fail_step == 600 is ROUTE_FAIL in the 60 s cell", was wrong: a 600-step tape
  cannot hold 600. Only the missing cross-check was a valid point, and it is now added.

## Remaining findings

### P2 (plan text; blocks nothing in the code): write the post-port checks into the plan

The plan's `code.commit` says only "port of the scratch diff". Add these as launch preconditions:

- the ported diff equals `25b95ff..2421d8a`;
- rerun `test_vnext_n1_eval`, `test_vnext_n1_analyse` and `test_vnext_lab` on the ported head;
- rerun the four modules the scratch could not run: `test_canonical_docs`, `test_experiment_index`,
  `test_vnext_design_page` and `test_vnext_search_memory`. Their failures must equal the pre-port head's.

### P3

- **a. Wrong key names in `PLAN_N1_DRAFT.json` `code.cell_records`.** It says the hold_diagnosis digests and the
  NativeCapture npz "gain the two tape keys". They gain the native keys `crash_class` and `path_m`. The tape digests
  live only in `per_env_extra` of RESULT.json.
- **b. Competing risk in `collision_without_moving_obstacle`.** When the on arm ends by a moving-obstacle crash, that
  pair counts as "no event" for on. The off arm keeps flying in the same episode and may later hit a pillar. This
  biases the measure slightly toward "off worse". The expected size is about (moving crashes) × (later collision
  probability), well under one pair here.
  - Optional fix: drop pairs where the on arm ended by a moving-obstacle crash before T from that measure only.
  - Otherwise, state the bias in the plan.
- **c. Multiplicity.** Up to 6 one-sided tests (2 densities × 3 correlated measures) plus the bar test. The
  false-alarm rate of RETRAIN_INDICATED under no effect is therefore above 5 % (bounded by about 26 %; lower,
  because the collision measures are correlated). The error is in the conservative direction. State it in the plan.
- **d. Short smokes report a route mismatch.** `tape_prefix_sha256` is None when a tape has ≤ 600 steps, so
  `route_pairing` reports MISMATCH for smokes shorter than 600 steps (the default `--smoke-steps 60`). The N1 smoke
  uses 700, so N1 is unaffected; the same-length comparisons use full digests and are fine. Optionally, fall back to
  the full digest when all arms have equal steps.
- **e. Preparation time vs the estimate.** The all-cell probe took 1,431 s to prepare 142002/205/128 at 600 steps
  with 1 tape worker. Production uses 4 workers and the geometry cache, and the 2,400 s timeout covers it, but
  `estimate_s` 8,700 may be low by a few hundred seconds.
