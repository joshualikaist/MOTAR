# Search reward, one DEV experiment: CTRL `simple_v1` vs SEARCH `simple_search_v1` from the k24 state (2026-12-08)

- **Status:** PLANNED_NOT_RUN. DEV run plan (D-2026-12-03-1), user request D-2026-12-08-2. Results will be labelled
  DEV and reviewed independently; this is not a gate and not a judgement run.
- **Machine plan:** [`PLAN_SEARCH_REWARD_2026-12-08.json`](PLAN_SEARCH_REWARD_2026-12-08.json), bound by SHA-256 in
  [`tools/vnext_search_train.py`](../../../tools/vnext_search_train.py). The JSON is the contract; this page explains
  it. Where they differ, the JSON governs.
- **Parent:** the watch_v1 PPO plan
  [`PLAN_WATCH_V1_TRAIN_2026-12-07.json`](../vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.json),
  stopped by the user at k24 ([`RESULT_WATCH_V1_K24_2026-12-08.md`](../vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_K24_2026-12-08.md)).
  The parent run is not resumed. This unit writes a new folder.

## Question

Start both arms from the same k24 watch_v1 PPO state. Arm SEARCH adds a capped pre-detection search term to
`simple_v1`; arm CTRL continues `simple_v1` alone. After 12 updates each, on the same seeds, does SEARCH have fewer
never-detected timeouts and a higher watch_v1 success rate than CTRL?

## Why a search term, and why this one

`search_v1` G0 ended `G0_HOLD`: the belief's hazard did not predict when detection happens. So this unit does not use
the belief as a predictor. It only uses it as a record of where the camera has already looked.
The descriptive analysis of the 12 G0 cells is in [`DESIGN_ANALYSIS.json`](DESIGN_ANALYSIS.json), made by
[`design_analysis.py`](design_analysis.py). Ground truth was used for that analysis only. The k24 policy (POLICY arm)
gives these numbers:

| Never-detected episodes (POLICY) | Value | Field in `DESIGN_ANALYSIS.json` |
| --- | --- | --- |
| Episodes never detected | 93 | `result.POLICY.A1_before_first_detection.never_detected.n` |
| Never-detected timeouts | 90 | `result.POLICY.A0_never_detected_timeouts.n` |
| Of those, never within 10 m of the target | 46 | `…A0_never_detected_timeouts.never_within_10m` |
| Minimum distance to the target, median | 10.08 m | `…A0_never_detected_timeouts.min_dist.median` |
| Drone's mean distance from its start, median | 2.11 m | `…A1_before_first_detection.never_detected.mean_r.median` |
| Target's mean distance from the drone's start, median | 16.29 m | `…A1_before_first_detection.never_detected.target_mean_r.median` |
| Eligible belief mass ruled out per episode, median (p90) | 0.311 (0.465) | `…A2_mass_ruled_out.never_detected.paid.median` (`.p90`) |

The failure is spatial. In never-detected episodes the drone stays near its start while the target moves on the
periphery, about 16 m away. The start-up SCAN rules out the centre of the belief. After that, the belief's
remaining mass lies in cells the camera has not seen. Paying for ruling that mass out rewards going to look there.

## The term

`search_t = min(k · max(m_t, 0) · e_t, cap − Σ_{s<t} search_s)`, floored at 0. The SEARCH total is the `simple_v1`
total plus `search_t`. Implementation: `motar_vnext/outcome_reward.py`, `reward_version='simple_search_v1'`;
tests: `tests/test_vnext_search_reward.py`.

- `m_t`: the pipeline's `mass_ruled_out` at step t. It equals p_detect (0.85) times the belief mass in the cells
  seen this step (in view, within 10 m, not occluded), and is 0 on a detection frame. It needs no ground truth.
- `e_t`: 1 while the detection flag (`det_valid`) has been false at every step up to and including t, and step t is
  not a start-up SCAN override (`finfo['d_scan']`). Otherwise 0. RECOVER is off, so start-up SCAN is the only SCAN.
- `k = 5`, `cap = 5`. Both are the legacy reward's search-information term (`k_info`, `cap_info`; spec 21.9). They
  were not tuned on any data from this unit.
- Scale: at the median eligible mass, 5 × 0.311 ≈ 1.6 per episode. That is below the cap and well below the
  +10 success reward, so the cap mainly bounds farming.
- Not used: survival weighting and any `eta` schedule. G0 found the belief's timing miscalibrated (AUC 0.55).
- Unchanged: `simple_v1` (the CTRL reward), the belief, the actor observation, the critic input, outcomes, and the
  D/F layers. With `k = 0` the SEARCH reward equals `simple_v1` bit for bit (tested).

## Design

| | CTRL | SEARCH |
| --- | --- | --- |
| Reward | `simple_v1` | `simple_search_v1` (k 5, cap 5) |
| Initial state | k24 full PPO state `update_k24_W_state.pth` (SHA-256 `79cde655…6972`, actor digest `34e306fa…6b27`): actor, critic, both Adam states, updater RNG | the same file |
| Updates | k25 … k36 (12) | k25 … k36 (12) |
| Training scenes | the parent's k25 … k36 scenes (656 episodes each) | the same |
| Action and event seeds | the parent's (`collection_seed_base + k`; `event_seed_base + event_index`) | the same |
| Validation | k30, k36 (the parent's 4 cells, 512 episodes) | k30, k36 |

- **Common environment** (the k1–k24 training environment): watch_v1 outcome (corners line of sight), STOP-HOLD latch
  OFF, safety filter R6, start-up SCAN on, RECOVER off, rule set C off. PPO hyper-parameters and resources are the
  parent's: actor lr 3e-5, critic lr 1e-4, gamma 0.99, lambda 0.95, clip 0.2, 4 epochs, minibatch 2,624, KL
  rollback 0.04, and an actor mask on SCAN/enforced rows.
- **Order** (one launch, 30 events):
  1. CTRL validation k24.
  2. CTRL updates 25–36, with validations at 30 and 36.
  3. SEARCH updates 25–36, with validations at 30 and 36.
  4. The final test.
- **Event start:** every update and validation builds a fresh updater from the arm's durable full state. The
  updater is built before `seed_globals(event seed)`, because the actor constructor reseeds torch. These are the
  parent driver's exact resume semantics, so neither an arm switch nor a resume point changes any computation.
- **Final test:** fresh seeds 147001 (170 bars) and 147002 (205 bars). Each seed has 4 cells of 128 episodes, so
  1,024 paired episodes per policy. The policies are INITIAL (k24), CTRL k36 and SEARCH k36. Before each policy's
  cells, `seed_globals(145900)` is called. Every policy uses the `simple_v1` reward here, which does not change
  outcomes.
- **Safety stop, per arm:** the parent's rule applies. A training batch with CRASH or TC ≥ ⌈0.10 n⌉ stops that arm
  before its update. Its remaining events are recorded as skipped, and its final policy is its state before that
  batch. The other arm and the final test still run, and the label carries the stop.

## Parity checks (each stops the run as INVALID_PARITY; resume is then refused)

- **P1:** CTRL validation k24 equals the recorded k24 validation in all 4 cells. The checked fields are `per_env`,
  scene, observation and critic digests, native return and terms, and reward-diagnostic terms and returns. Matching
  is exact, on records read from disk.
  - The comparison was checked on real records with [`p1_control.py`](p1_control.py) →
    [`P1_CONTROL.json`](P1_CONTROL.json).
  - Two earlier independent re-runs of cell 0 compare equal: the rule-port driver's OFF cell and the vnext_lab OFF
    cell.
  - Two rule-set-C-ON cells of the same scene compare unequal, as do six perturbed copies.
- **P2:** SEARCH's k25 collection equals CTRL's k25 collection in `per_env` and the scene, observation and critic
  digests. The two have the same state and seeds; only the reward differs.
- **P3 (every cell):**
  - The reward terms are exactly the arm's set: the five `simple_v1` terms, plus `search` for SEARCH.
  - The terms sum to the total, checked by the native float32 replay.
  - For SEARCH, every episode's search sum lies in [0, cap + 1e-4].

## Decision (fixed before the run)

- **Primary:** the final test, SEARCH k36 vs CTRL k36, pooled over 1,024 paired episodes, with prior-route
  exclusions removed. The test is an exact two-sided McNemar test.

| Label | Condition |
| --- | --- |
| `SEARCH_BETTER_DEV` | SEARCH-only successes > CTRL-only successes, p < 0.05, and SEARCH CRASH ≤ 2 % and TC ≤ 2 % at each density |
| `SEARCH_UNSAFE_DEV` | the success condition holds but the safety condition fails |
| `SEARCH_WORSE_DEV` | CTRL-only successes > SEARCH-only successes, p < 0.05 |
| `NO_DETECTED_DIFFERENCE_DEV` | otherwise |

A stopped arm adds `+<ARM>_STOPPED_K<k>` to the label.

- **Mechanism, reported but not decisive:**
  - never-detected episodes, SEARCH vs CTRL (paired McNemar);
  - time to first detection, censored at 60 s (median and mean);
  - never-detected timeouts;
  - outcome counts per density.
- **Also reported:**
  - each final policy vs INITIAL on the same test episodes;
  - validation k30/k36 per arm;
  - training curves;
  - reward terms by outcome, including the search sum per episode;
  - intervention share.

## Execution

- **Duration:** about 6.3 h, from run_r2 timings: 655 s per update, 578 s per 4-cell validation, about 145 s per test
  cell. That is 24 updates, 5 validations and 24 test cells.
- **Command:** `timeout -k 30 32400 nice -n 10 taskset -c 0-3,6-11 prlimit --as=60000000000 env PYTHONPATH=<worktree>
  PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
  …/python -B tools/vnext_search_train.py --out ~/motar_tmp/vnext_search_reward_20261208/run --tb-root
  ~/motar_tmp/vnext_search_reward_20261208/tb --expected-sha <committed HEAD>`
- **Time limits:** the hard bound is 32,400 s. The driver itself stops at the first event boundary after 31,800 s,
  as INCOMPLETE_DEV, resumable with `--resume`.
- **Guards:** the parent's.
  - A clean committed source at the expected SHA.
  - The source is frozen for the whole run.
  - Kernel fault counts are checked at every event.
  - The GPU/RSS/disk/RAM watchdog runs throughout.
  - One GPU job at a time.
  - The tree is frozen until the run ends.
- **Before launch:**
  1. CPU tests: `tests/test_vnext_search_reward.py` (the term) and `tests/test_vnext_search_train.py` (the driver,
     with real PPO updates on CPU).
  2. A CUDA smoke on fresh seeds 149201–149499 (120 steps; train/validation/test n 8/4/4; all 8 smoke events), with
     a pause and resume. P1 is skipped at smoke scale; the control above covers it.
  3. One Opus 5.5 pre-launch review of the plan, code and smoke.

## Limits

- DEV: one seed, one starting state, 12 updates per arm.
- The critic does not see the belief. The search term is therefore partly unpredictable for it: more advantage
  variance, but no bias.
- The term pays for ruling out belief mass, not for finding the target. G0 found the belief's random-walk motion
  model miscalibrated.
- Rule set C is off. A later main training run with rule set C on is a different environment.
- Every policy's final test uses the `simple_v1` reward. Rewards do not change outcomes.
