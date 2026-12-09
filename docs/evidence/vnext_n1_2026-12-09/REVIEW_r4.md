# N1 results review: run validity, analysis recomputation, rule application

## Verdict: PASS_WITH_LIMITS

- **Reviewer:** Claude Opus 5.5, fresh context, 2026-12-09.
- **Scope:** plan `PLAN_N1_2026-12-09.md/.json` (launch commit `d9e6a9f9`), run `/home/fair/motar_tmp/vnext_n1_20261209/run`,
  analysis `analysis/N1_ANALYSIS.json/.md`, code at `a7ac3e34`, reference cells
  `vnext_search_reward_20261208/run/{CTRL,SEARCH}/validation_k36_*`.
- **How:**
  - Read-only on the repository and the run; git read-only. Files written only in this folder.
  - CPU only (cores 0-3 and 6-11, nice 10, CUDA hidden), after the run had ended (no GPU process).
  - My scripts read the raw `RESULT.json`, `telemetry.npz` and prepared scenes directly. None of them imports
    `vnext_n1_analyse.py`.
  - Scripts: `recompute.py`, `parity.py`, `scene_pairing.py`, `newcombe_table3.py` and `method10_effect.py`, each
    with a `.json` output beside it.

The run is valid. Every number of the analysis that I recomputed agrees exactly: 0 differences in 2,541 compared
values. Each of the four labels follows from its rule as written. Three P2 items must go into the record. One concerns
the name of the interval method; two concern the scope of the length and speed labels. None of them changes a label.

## 1. Validity (all PASS)

| Check | Result |
|---|---|
| Complete, not a smoke | `COMPLETE`, `smoke: false`, 32 cells × 128 episodes, steps 600 or 1,200. No resume and no aborted cells; exit 0 |
| Source | `a7ac3e34`, `clean: true`. Status COMPLETE implies the same source at the end |
| `d9e6a9f9..a7ac3e34` | As claimed. `tools/vnext_n1_analyse.py` gains 3 lines (`NOT_EVALUATED_SHORT_EPISODES` when an arm has no 120 s horizon) and `tests/test_vnext_n1_analyse.py` gains 13. The run executes neither file |
| Kernel faults | 0 → 0 in the launcher's journal counts, in LAB_SUMMARY, and before/after each of the 32 cells |
| Actors | Every cell carries its arm's digest. CTRL `a40c3fee…` and SEARCH `5e173e73…` match `launch.parameters`; K24 `34e306fa…` matches `K24_ACTOR`. The weight files hash to the plan's SHA-256 (`9d0197cb…`, `be35c7c7…`, `79cde655…`; hashed, not loaded). Each load's digest was checked (`arm_actors`) |
| Settings per arm | Config of each cell: parity arms moving obstacles 2 / draws 0 / 60 s; CTRL_60 0 / 2 / 60 s; 120 s arms 0 / 2 / 120 s. The 1.2 m/s floor is set only in the F12 arms. Every other BenchConfig field equals `N1_BENCH_CONFIG.json`. TF32 off; preparation on cores 12-15 |
| Floor acts | F12 arms: 0 alive SEARCH/RE_SEARCH steps request less than 1.2 m/s. Other arms: 56-68 % of those steps do |
| Parity | All 8 cells equal `validation_k36_*`: all 30 `per_env` keys, the scene, observation and critic digests, and 41 table fields. Only `reward_version` differs for SEARCH (CTRL reward by design), so returns differ |
| Route pairing | 512 of 512 episodes have one `tape_prefix_sha256` across all 8 arms. Full digests are equal within the 60 s arms and within the 120 s arms. The Q3 pair's full digests are equal 512/512 |
| Scene pairing (extra) | The prepared scenes of CTRL_60_M2, CTRL_60 and CTRL_120 are bit-identical in all 4 cells: bars, target start and size, yaw0, phase, start-visibility flags and tape P/V (601 points). The on arm adds the 2 simulated obstacles. No route fails (`fail = steps + 1`) |
| Prefix | CTRL_60 vs the first 600 steps of CTRL_120: outcome or end-step differences 0 of 512. Equal: `path_m` of episodes that ended by 60 s, and first-detection times before 60 s. Telemetry rows equal in all 4 cells: alive, mode, detected, both commands, observation hashes, outcome |
| Outcomes | Only SUCCESS, TIMEOUT, TARGET_COLLISION and CRASH occur. 1 CRASH in 4,096 episodes (CTRL_120_F12, pillar). 0 moving-obstacle crashes, 0 out of bounds, 0 route exclusions |

## 2. Recomputed numbers vs the analysis (identical in every cell)

**A. Success by T** (counts; 256 per density, 512 pooled). Exact CIs equal to ≤ 1e-9.

| Arm | T s | 170 | 205 | Pooled (%) | Analysis |
|---|---|---|---|---|---|
| CTRL_60_M2 | 60 | 160 | 162 | 322 (62.9) | equal |
| SEARCH_60_M2 | 60 | 169 | 163 | 332 (64.8) | equal |
| CTRL_60 | 60 | 168 | 166 | 334 (65.2) | equal |
| CTRL_120 | 60/75/90/120 | 168/190/204/227 | 166/180/200/212 | 334/370/404/439 (65.2/72.3/78.9/85.7) | equal |
| SEARCH_120 | 60/75/90/120 | 169/187/203/220 | 162/175/190/217 | 331/362/393/437 (64.6/70.7/76.8/85.4) | equal |
| CTRL_120_F12 | 60/75/90/120 | 156/176/194/214 | 150/172/194/212 | 306/348/388/426 (59.8/68.0/75.8/83.2) | equal |
| SEARCH_120_F12 | 60/75/90/120 | 159/180/191/217 | 158/175/196/213 | 317/355/387/430 (61.9/69.3/75.6/84.0) | equal |
| K24_120 | 60/75/90/120 | 160/188/197/218 | 165/185/195/216 | 325/373/392/434 (63.5/72.9/76.6/84.8) | equal |

**B. Combined collision (CRASH + TC) at each arm's horizon**, per density (k of 256, %, exact 95 % CI). Collision by
T is also equal for every T.

| Arm | 170 | 205 | Above 10 % | Analysis |
|---|---|---|---|---|
| CTRL_60_M2 | 0+10, 3.9 [1.9, 7.1] | 0+12, 4.7 [2.4, 8.0] | no | equal |
| SEARCH_60_M2 | 0+8, 3.1 [1.4, 6.1] | 0+5, 2.0 [0.6, 4.5] | no | equal |
| CTRL_60 | 0+8, 3.1 [1.4, 6.1] | 0+13, 5.1 [2.7, 8.5] | no | equal |
| CTRL_120 | 0+8, 3.1 [1.4, 6.1] | 0+15, 5.9 [3.3, 9.5] | no | equal |
| SEARCH_120 | 0+10, 3.9 [1.9, 7.1] | 0+9, 3.5 [1.6, 6.6] | no | equal |
| CTRL_120_F12 | 0+5, 2.0 [0.6, 4.5] | 1+9, 3.9 [1.9, 7.1] | no | equal |
| SEARCH_120_F12 | 0+4, 1.6 [0.4, 4.0] | 0+6, 2.3 [0.9, 5.0] | no | equal |
| K24_120 | 0+11, 4.3 [2.2, 7.6] | 0+11, 4.3 [2.2, 7.6] | no | equal |

**C. Q3**: a = CTRL_60 (obstacles off), b = CTRL_60_M2 (on), T = 60 s.

- **P values:** the exact McNemar p values are exact fractions and agree with `scipy.stats.binomtest`.
- **The Newcombe column** is my implementation, which equals the analysis to 1.4e-16. It is Newcombe's method 8 (see P2-1).
- **The method 10 column** is the paper's method 10.
- **The without-moving-obstacle collision measure** equals the collision measure here, because the on arm had 0 CRASH.

| Density | Measure | a | b | only a | only b | a − b pp | Newcombe 95 % | p two-sided | p one-sided (off worse) | Method 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 170 | success | 168 | 160 | 17 | 9 | +3.13 | [−0.76, +7.00] | 0.1686 | 0.9622 | [−0.83, +7.07] |
| 170 | collision | 8 | 10 | 1 | 3 | −0.78 | [−2.96, +1.13] | 0.625 | 0.9375 | [−3.08, +1.28] |
| 205 | success | 166 | 162 | 24 | 20 | +1.56 | [−3.50, +6.61] | 0.6516 | 0.7743 | [−3.56, +6.67] |
| 205 | collision | 13 | 12 | 2 | 1 | +0.39 | [−1.42, +2.33] | 1.0 | 0.5 | [−1.57, +2.47] |

**D. Floor vs none, success, pooled** (a = floor). The analysis has the same values.

| Policy | T s | floor | none | floor only | none only | p two-sided | p one-sided (floor worse) |
|---|---|---|---|---|---|---|---|
| CTRL | 120 | 426 | 439 | 35 | 48 | 0.1875 | 0.0937 |
| SEARCH | 120 | 430 | 437 | 47 | 54 | 0.5507 | 0.2754 |
| CTRL | 60 (no label) | 306 | 334 | 56 | 84 | 0.0222 | 0.0111 |
| SEARCH | 60 (no label) | 317 | 331 | 73 | 87 | 0.3041 | 0.1520 |

**E. Episode-length gain**: share of the 60→120 s gain kept at 75 / 90 s.

| Policy | gain_60_to_120 | Kept at 75 / 90 s | My label | Analysis |
|---|---|---|---|---|
| CTRL | 105/512 = 20.51 pp | 34 % / 67 % | TRAIN_EPISODE_120S | same, gain 0.205078125 |
| SEARCH | 106/512 = 20.70 pp | 29 % / 58 % | TRAIN_EPISODE_120S | same, gain 0.20703125 |
| K24 | 109/512 = 21.29 pp | 44 % / 61 % | TRAIN_EPISODE_120S | same, gain 0.212890625 |

**Also equal:**

- all 162 paired rows of the 6 comparisons: counts, differences, intervals, and two- and one-sided p;
- the search-speed means (≤ 1e-6);
- the mean path per arm.

Not recomputed: Kaplan-Meier first sighting and the path quantiles.

## 3. Rule application (labels follow the rules as written)

- **Episode length.**
  - gain ≥ 3 pp for every policy.
  - The rule takes the smallest T with success_T ≥ success_120 − 0.25·gain; ties count. The counts are k/512, so
    the comparison is exact.
  - 75 s and 90 s keep less than 75 % of the gain for every policy, so the rule gives TRAIN_EPISODE_120S.
  - Suffix: the combined collision at T = 120 s is at most 5.9 % per density (rule: > 10 %, pooled not used), so no
    `_COLLISION_ABOVE_BAR`.
- **Speed incentive.** The rule is pooled at T = 120 s.
  - floor-only < none-only for both policies, so SUPPORTED/UNSAFE cannot apply.
  - HARMS needs p < 0.05. CTRL has two-sided p = 0.187; the one-sided reading gives 0.094, so the label is the same
    under either reading. SEARCH has p = 0.551.
  - The floor arms' collisions (2.0/3.9 % and 1.6/2.3 %) are not tested for UNSAFE, because SUPPORTED is not reached.
  - Result: SPEED_NO_DETECTED_EFFECT for both policies.
- **Retrain (Q3).**
  - Routes: the full digests are equal 512/512.
  - No one-sided p < 0.05 at either density (success 0.962 and 0.774; collision 0.9375 and 0.5).
  - The CTRL_60 bar: 3.1 % and 5.1 %, not above 10 %.
  - Bounds: the success lower bounds −0.76 and −3.50 pp are ≥ −5 pp. The collision upper bounds +1.13 and +2.33 pp are
    ≤ +3 pp, for both collision measures.
  - The pooled row is not used.
  - Result: NO_DEGRADATION_DETECTED. The label also holds with method 10 bounds.

## 4. Findings

- **P2-1. The interval is Newcombe (1998) method 8, but the plan and the analysis call it "method 10".**
  - **Where:** the plan's Measures (.md and .json), and `CI_METHOD` and `newcombe_paired_ci` in
    `tools/vnext_n1_analyse.py`.
  - **The paper's definitions** (Newcombe 1998, Stat Med 17:2635-2650, §5):
    - Method 8 combines Wilson limits with φ̂ = (eh − fg)/√((e+f)(g+h)(e+g)(f+h)), and φ̂ = 0 if the denominator is 0.
      That is what the code computes.
    - Method 10 replaces the numerator by max(eh − fg − n/2, 0) when eh > fg.
  - **Evidence:**
    - My implementations of both methods reproduce all 18 rows of the paper's Table III (`newcombe_table3.json`).
    - The r2 check used the table (36, 12, 2, 0). There eh < fg, so methods 8 and 10 coincide, and that check could not
      tell them apart.
  - **Effect:**
    - Method 10 moves the Q3 bounds by at most 0.15 pp (table C). All of them stay inside the −5/+3 pp margins.
    - Over all 162 rows, the largest change of a bound is 0.16 pp. No label changes.
  - **Record:** name the method that was computed (method 8: Wilson score limits with uncorrected φ̂). Alternatively,
    state the deviation from the pre-registered "method 10" and give the method 10 Q3 bounds.
- **P2-2. TRAIN_EPISODE_120S is the top of the tested range.**
  - **Why 120 s:** 75 s and 90 s keep 34/67 % (CTRL), 29/58 % (SEARCH) and 44/61 % (K24) of the gain. 120 s is the
    only remaining candidate.
  - **The curve is still rising:** success grows by 6.8-8.6 pp between 90 and 120 s.
  - **What the design cannot show:**
    - that 120 s is enough (no T > 120);
    - that a policy trained on 120 s episodes keeps this gain. The policies were trained on 60 s, and their behaviour
      after 60 s lies outside the training horizon (a plan Limit);
    - that the result holds on fresh scenes. These are the run's validation cells (DEV).
  - **Record:** state the label with these limits. The scope line in `N1_ANALYSIS.md` names only DEV and the
    validation episodes.
- **P2-3. SPEED_NO_DETECTED_EFFECT is only the pooled reading at 120 s.**
  - **CTRL at 60 s (the training horizon):** the floor arm had fewer successes, 306 vs 334 (discordant 56 vs 84,
    two-sided p = 0.022, Newcombe [−9.9, −1.0] pp).
  - **CTRL at 120 s, 170 bars:** 13 vs 26 (p = 0.053).
  - **SEARCH shows no such signal** (p = 0.30 at 60 s, 0.55 at 120 s).
  - **Status of these results:** the plan gives no label below 120 s, and they are not corrected for multiplicity
    (162 paired rows). The label therefore stands.
  - **Record:** report these results beside the label, so that "no detected effect" is not read as "no effect at any
    horizon".
  - **Collisions:** the floor arms had fewer collisions (120 s: CTRL 15 vs 23, p = 0.13; SEARCH 10 vs 19,
    p = 0.064). This is exploratory and not a safety benefit.
  - **What the floor is:** an evaluation-only change to the request (applied mean 1.12 m/s), not a speed-trained
    policy (a plan Limit).
- **P3-1. The run source is `a7ac3e34`, not the launch commit `d9e6a9f9`.**
  - **The plan's wording:** the plan .md's command names the launch commit; the JSON says "committed HEAD". The diff is
    as claimed (analysis and its test only). The smokes ran at `d9e6a9f9`.
  - **The order:** the r3 diff review (GO) is dated 07:10:43. The launch was at 07:09:23. So the diff was reviewed after
    launch, but before the analysis ran (09:22). Record both SHAs and this order.
- **P3-2. Two CUDA smokes ran instead of one cut-and-resumed smoke.**
  - `smoke_r1` finished inside its 600 s cut without a resume.
  - `smoke_r2` was cut at 240 s and then resumed; the partial cell was renamed `.aborted_`.
  - Both analyses read routes and prefix EQUAL. Record the second smoke (DEV rule (c)).
- **P3-3. The per-cell `actor_digest` is a declaration, not a measurement.**
  - Digests are measured only at load: 7 loads in `arm_actors`.
  - CTRL_120 reused the CTRL actor loaded for CTRL_60, so it has no `arm_actors` entry.
  - The bit-identical 600-step prefix (commands and observation hashes, 512 episodes) supports that CTRL_120 ran the
    same actor state. The record should say this.
- **P3-4. The Newcombe interval and the exact McNemar test can disagree at the margin.**
  - **Examples:**
    - CTRL floor, 120 s, 170 bars: interval [−9.96, −0.31] pp, but p = 0.053.
    - SEARCH floor, collisions at 120 s, pooled: interval [−3.66, −0.07] pp, but p = 0.064.
  - **Why the labels are unaffected:** as planned, the rules use the test for direction and the interval only for the
    Q3 margins.
  - **Record:** do not call an exclusion seen only in the interval significant.
- **P3-5. The scope of Q3.**
  - **Coverage:** NO_DEGRADATION_DETECTED covers the trained CTRL policy, at 60 s, on the 4 validation cells.
  - **The on arm had no CRASH of any class.** So the without-moving-obstacle measure equals the combined measure, and
    the competing-risk Limit did not act.
  - **Not measured:** no arm tests obstacles on at 120 s, or SEARCH without obstacles. The label does not say what a
    policy trained without moving obstacles would do (a plan Limit).
  - **Closest to its margin:** the collision upper bound at 205 bars, +2.33 pp (+2.47 pp with method 10) against
    +3 pp.
- **P3-6. Readings involving the K24 reference.**
  - K24 receives a length label, and the .md prints "None" as its speed label. The plan's rules name the k36 policies;
    K24 is a reference.
  - No K24 vs k36 paired test is planned, so the 120 s rows support only a descriptive reading: 84.8 % vs 85.7 % and
    85.4 %.
  - Rows that span moving-obstacle conditions are not one-factor comparisons, for example SEARCH_60_M2 against CTRL_60
    or against CTRL_120 by 60 s.

## 5. What the design supports

- **Success by T:** supported for these two final policies on the 512 validation episodes, read from fixed policies
  over longer episodes. Not supported: the effect of training with longer episodes; horizons beyond 120 s.
- **The collision bar:** every arm and density is ≤ 10 %, and the exact upper bound is ≤ 9.5 %. Almost all collisions
  are target collisions (1 CRASH in 4,096 episodes). Supported for these scenes, not for fresh test scenes.
- **Floor:** no detected pooled effect at 120 s. A CTRL success loss by 60 s is observed but unlabelled. It says nothing
  about a policy trained for speed.
- **SEARCH vs CTRL:** no paired difference at any T or condition (all two-sided p ≥ 0.09). This agrees with the
  search-reward run.
- **Q3:** no detected degradation of the trained CTRL policy without moving obstacles at 60 s, within the 5/3 pp
  margins. It is not a test of retraining.
