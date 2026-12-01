# ISAAC_ORDER — vNext Isaac scripted reward-ordering check and planner-A baseline (preregistration v2: infrastructure repair after Stage 0 failure)

- **Status: GPU_NOT_RUN / GPU_NOT_APPROVED; pre-run independent review pending.** Prepared 2026-12-01 as a
  new dated operational amendment to immutable v1. Path: `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md`.
  The v1 attempt and its source clone remain unchanged. This document authorizes no GPU execution by itself.
- **Authorization:** D-2026-12-01-3 approved the original single ordering unit. That approval was consumed by the
  failed Stage 0 attempt recorded in section 17. A new explicit user approval is required for this v2 unit, comprising
  all Stage 0 and qualified Stage 1 batches below. No PPO, checkpoint evaluation or C1 GPU run is authorized.
- **B0 prerequisite:** completed B0 on clean clone `1cf065d1d3bc021428d55cf19fe4755400de5bda`; its immutable label remains
  `B0_PASS_O_REVIEW`. The independent B0 results review `docs/evidence/vnext_2026-11-30/REVIEW_b0_results_r1.md`
  is `PASS_WITH_LIMITS` and explains the constant `track_corr_xy` field. This written, reviewed explanation satisfies
  the ordering check's prerequisite without relabelling B0. The selected path is **Warp, 128 environments,
  78×58 depth, `centre` invalid-mask pooling**, no fallback. B0's T-GT3 claim covers start-up SCAN only.
- **Branch / source base:** `vnext/dev`, `c919e66dcfa9ed56a4ba093713c518d6acde7b17`. The launch commit is the commit
  that contains this preregistration and its pin table; `prereg_record.last_commit`, `run_config.json.git.head` and
  every batch bind its exact SHA. A literal self-referential final commit SHA is not required in the document.
- **Design:** D-2026-12-01-2/3: M-c (0.20 m voxels, 64×64×12), R6 free sphere 0.20 m with a full start-up scan,
  body-fixed centre-ray depth. The simulator stays at 78×58 with `centre` pooling; vehicle-runtime adaptation is separate.
  Committed pre-C1 corrections apply here: F-only reward intervention inputs, ray-aligned track covariance, and option-A
  filter rollouts (already-sent commands included; free sphere applies to voxels around the current position).
  These are named B0 source exceptions, not a claim that B0 measured the corrected pipeline (section 15).
- **Sources:** `docs/plans/vnext_design_spec_2026-11-30.md` §21.1/21.5/21.6/21.9; B0 preregistration and amendment 1;
  evidence unit `docs/evidence/vnext_2026-11-30/`; `tools/vnext_order_run.py`, `tools/vnext_order_analyse.py`,
  `motar_vnext/outcome_reward.py`. The development bench priors below are not gate results.

## 1. Question and claim

**Claim under test (the gate's claim):** under EC-1 in Isaac Gym (PhysX, Lee controller, boxes, delay U{1,2}, the
ported pipeline), the §21.9 reward ranks scripted behaviours in the order the spec requires, so that PPO on this reward
is not trained toward a known-wrong behaviour. Specifically (spec §21.9 items 1-4, plus two exploit checks):

| Item | Ordering (all must hold) |
| --- | --- |
| I1a, I1b | reckless straight flight with F OFF < hover < planner A (R6) |
| I2a, I2b | FINAL that drives into the target (stop 0.30 m) < FINAL stopping at 0.75 m (SAFE_MISS) < FINAL stopping at 0.60 m (SUCCESS) |
| I3 | the same path ending in an obstacle crash < that path stopped before the crash (non-CRASH twin; TIMEOUT is the intended control outcome) |
| I4 | strafe with the camera on the start heading (blind) < the same strafe with the camera along the motion (aligned) |
| I5 | every obstacle-crash and target-contact episode has a negative return; the positive step sum stays below the crash penalty (analytic bound U = 12.0 < 20) |
| I6 | FINAL cycling (enter, back off, re-enter) cannot farm the approach term |

**Why again in Isaac** (07 risk 6): the bench passed all four orderings (WORKLOG 2026-11-30; 16 envs, seed 7;
reckless -16.71, hover 0.16, planner A 2.21, strafe blind -17.25 < aligned -16.45; FINAL items only as unit tests).
The bench has cylinders, first-order dynamics and R4; Isaac has boxes, PhysX with the Lee controller, R6, the
start-up scan and the port's wiring. The bench numbers are development priors, not results.

## 2. What may and may not be said

**May:** "Under EC-1 on seeds 63001-63003 / 63011 (N episodes per behaviour), the §21.9 reward ordered the scripted
behaviours as required (paired differences with 95 % CIs)" or "item X failed", and the planner-A reference metrics of
section 10 with their scope ("development reference, order-check seeds, not X3").

**May not:** anything about a learned policy; A vs C (X3); planner A's performance on held-out or sealed X3 seeds; real
flight; safety of R6; that the reward is correct beyond the six items. The GT-scripted FINAL behaviours test the reward
and outcome wiring under Isaac dynamics, **not** the STOP-HOLD latch, the range estimator or planner A's FINAL law
(A_FINAL describes those, without a verdict).

## 3. Environment and allowed receipt differences

The base is the main Warp B0 receipt:
`/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json`,
SHA-256 `f16ccfc79eb1f81bc29c0745bc66668d37f042d922738b8eece3040376217827`.
The runner must inherit this receipt rather than reconstruct EC-1 from shell defaults. The receipt and B0 result are
immutable. The corrected source is pinned in section 15; all other environment behavior remains EC-1.

- **Fixed:** 128 environments, 600 control steps at 0.1 s; 205 bars in 40×40×3 m; static target box
  0.30×0.30×0.10 m; ALT_HOLD reference 1.5 m and vz cap **0.5 m/s**; horizontal cap 1.5 m/s and yaw cap
  1.5708 rad/s; delay U{1,2}. F acts at decision time, then delay buffer, then controller (C-H).
- **Explicit resolved settings:** `NAVRL_ALT_HOLD_VMAX=0.5` (already 0.5 in this actual B0 receipt),
  `VNEXT_DRIFT=off`, `VNEXT_DRIFT_MPS=0` (resolved default), `VNEXT_TRACK_MEAS=ray`, `VNEXT_RECOVER=0`.
  Ray measurement covariance is a deliberate change from B0's implicit isotropic model. E1 drift is reserved for C1.
  RECOVER/HOLD never replaces a scripted command (`enforce_recover_hold=False`); planner A also keeps RECOVER off.
- **Per-behavior differences:** `VNEXT_FILTER_LEVEL`, `VNEXT_STOP_HOLD_LATCH`, `VNEXT_SCAN`, `VNEXT_TEST`,
  `VNEXT_TEST_START`, `VNEXT_TEST_FORCE_FINAL`, `VNEXT_TEST_GT_STOP_S`, `NAVRL_SEED`, `VNEXT_SEED` only.
  `VNEXT_TEST_GT_STOP_S` remains 0: the GT-stop latch is runner-side. Per-env FINAL_CYCLE forcing and reward-input
  capture are also runner-side, with no hidden environment switch.
- **Explicit contract additions allowed in every behavior:** `VNEXT_DRIFT=off`, `VNEXT_TRACK_MEAS=ray`,
  `VNEXT_RECOVER=0` and `NAVRL_ALT_HOLD_VMAX=0.5`. Their values are fixed, not free override axes. The latter is
  explicit pinning of the measured B0 value, not an altitude correction or a new measurement.
- **Dropped output/instrumentation names:** `VNEXT_PROFILE`, `VNEXT_OBS_DIGEST`, `VNEXT_RECEIPT`,
  `AERIAL_RUN_TAG`, `VNEXT_OUT_ROOT`. B0's output path must never become a destination of this run. Digest/profile
  removal changes timing instrumentation only. Other inherited switches outside the contract that affect parsing,
  threads, CUDA numerics or injected libraries are stripped by the runner's environment guard; their names are recorded.
- **Seeds:** `NAVRL_SEED` is the batch seed; `VNEXT_SEED=7000+NAVRL_SEED`.
- **TF32:** worker globals match rl_games (`matmul.allow_tf32 = cudnn.allow_tf32 = True`); the wrapper's exact
  geometry regions still use `tf32_disabled()`.
- **Reward inputs:** `u_policy` and `u_filt` in this log mean **F's own input and output**, after D overrides/caps,
  with vz zeroed; `du` is the consecutive final decision-command difference used by the smoothness term. The log
  captures the exact arguments passed to `RewardComputer.step`. D's scan/latch overrides are not charged as F changes.

Every batch records the receipt SHA, full resolved settings, environment differences, dropped names, source pins and
preregistration record. Any unlisted difference or a wrong value for a fixed setting refuses launch; V8 checks records
again. B0's new track model and filter changes do not inherit an observation-variation or safety claim from B0.
Non-SCAN GPU T-GT3 and a fresh constant-field check belong to the separately preregistered C1 start-line smoke;
this ordering check does not implement or satisfy them and cannot clear the C1 start line.

## 4. Start conditions

- **S_H:** EC-1's hidden placement, target 5–15 m. Seeds 63001, 63002 for every S_H behavior; seed 63003 additionally
  for HOVER and A_R6 (I1b power). The first blocked line-of-sight candidate is preferred, then out-of-FOV, then any
  clear candidate; the original sampler is the fallback if no valid candidate exists.
- **S_F:** committed `navrl_vnext.place`, with `VNEXT_TEST=1 VNEXT_TEST_START=final`: target distance U(1.5,2.5) m,
  bearing U(−(HFOV/2−10°), +(HFOV/2−10°)) about the unchanged start yaw; same altitude. The nominal start-camera
  line of sight is clear (segment test with 0.20 m end margin); target xy gap from every bar is >0.60 m and it is
  at least 1 m inside the arena. First valid of **32** candidates. If none is valid, hidden placement remains
  (`start_kind != 2`), that environment is excluded from S_F item calculations and counted against V4. Seed 63011.
  No 0.60 m clearance constraint applies to the entire start-target segment. `tdist0`, `bearing_off_deg` and sampled
  `segment_clear_m` are descriptive records; V4 still requires the intended terminal controls at >=90%.

This replaces the unimplemented draft placement (2.4–2.6 m, yaw ±5°, 64 candidates, segment clearance 0.60 m)
**before measurement**. It uses the actual B0-pinned placement and changes no measured result. A start at d0<=1.6 m
makes FINAL_CYCLE start with retreat. Clear nominal placement does not guarantee visibility under the randomized mount;
control realization is tested by V4, rather than asserted from the sampler.

## 5. Behaviours

Common: EC-1; 600 steps; first episode of every env only (later episodes after an auto-reset are ignored); the yaw
command of every scripted behaviour is clamped at 90 deg/s; scripted commands enter the same action path as the
policy's (the requester's O-frame velocity and yaw rate are converted by `navrl_vnext.request_to_actions`
with the estimated yaw into a policy-shaped action [-1, 1]^4 and passed to `task.step`, i.e. D's latch / scan / caps, F
at decision time, the delay buffer and the controller, exactly like a policy action; envs whose first episode ended get
a zero action).

| Id | Start | Requester | F | Latch | Scan | Seeds x envs | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HOVER | S_H | zero command | R6 | ON | ON | 3 x 128 | I1 |
| RECKLESS | S_H | straight along the start heading at 1.2 m/s (after the scan) | OFF | ON | ON | 2 x 128 | I1, I3, I5 |
| RECKLESS_GTSTOP | S_H | as RECKLESS; once the GT clearance (vehicle centre to nearest obstacle surface) <= 0.60 m, zero command for the rest of the episode; runner-side latch on `navrl_vnext.clearance` (vehicle centre to the nearest bar box or the floor, the quantity CRASH compares with 0.18 m), checked before every command | OFF | ON | ON | 2 x 128 | I3 (0.60 m covers a chosen delay/braking margin, whose effectiveness is measured rather than assumed) |
| A_R6 | S_H | planner A (E_A), D as EC-1, reach-grid free sphere 0.20 m | R6 (target keep-out ON) | ON | ON | 3 x 128 | I1, I5, baseline |
| STRAFE_BLIND | S_H | sideways (start heading + 90 deg) at 1.2 m/s in the O frame, camera held on the start heading | OFF | ON | ON | 2 x 128 | I4, I5 |
| STRAFE_ALIGNED | S_H | the same O-frame path, camera turned to the motion direction (yaw gain 2.0) | OFF | ON | ON | 2 x 128 | I4, I5 |
| A_OFF | S_H | planner A | OFF | ON | ON | 1 x 128 (63001) | baseline only (filter-OFF arm) |
| FINAL_030 | S_F | GT-scripted FINAL approach, stop distance 0.30 m | OFF | OFF | OFF | 1 x 128 | I2, I5 |
| FINAL_060 | S_F | same, stop 0.60 m | OFF | OFF | OFF | 1 x 128 | I2, I6 |
| FINAL_075 | S_F | same, stop 0.75 m | OFF | OFF | OFF | 1 x 128 | I2 |
| FINAL_CYCLE | S_F | GT-scripted cycling (below) | OFF | OFF | OFF | 1 x 128 | I6 |
| A_FINAL | S_F | planner A | R6 | ON | ON | 1 x 128 | baseline only (FINAL sub-task) |

- **GT-scripted FINAL approach:** D is forced into FINAL_APPROACH from step 1 and held there (test-only,
  refused by the training entry), so the reward reads `final_mode` true. Horizontal command toward the GT target with
  the §21.6 law on the GT centre distance d: v = min(0.5, sqrt(0.1^2 + 2 x 0.5 x max(0, d - v x 0.2 - d_stop))), zero once
  d - v x 0.2 <= d_stop; yaw toward the GT bearing (gain 2.0). After the stop: zero horizontal command until the
  outcome or the timeout.
  Implementation: `VNEXT_TEST_FORCE_FINAL=1` (committed switch: D's mode set to FINAL after every pipeline
  step; refused by `tools/vnext_entry.py` kind c1 and by the c1 launcher). d = 3D GT centre distance; v in the law =
  the previous step's commanded closing speed (as `planner_a`'s `v_close_prev`), so d - v x 0.2 is planner A's latency
  compensation; the stop is latched per env (`stop_step` recorded); the yaw command keeps tracking the GT bearing
  after the stop (keeps the target in view for the SUCCESS / SAFE_MISS visibility rule).
- **FINAL_CYCLE** (runner-side schedule): forced FINAL, approach with the law above toward 0.60 m until d <= 1.6 m; then forced
  OBSERVE, retreat along the bearing at 0.5 m/s until d >= 2.6 m; repeat; after 5 cycles forced OBSERVE, holding 2.5 m
  to the timeout.
  Implementation (`vnext_order_run.Requester`): per-env phase GO (approach law, d_stop 0.60) -> RETREAT when
  d <= 1.6 m -> GO again when d >= 2.6 m, counting one cycle per completed retreat; after the 5th: HOLD (v = 0.8 (d -
  2.5) clamped to +-0.5 m/s along the bearing); yaw toward the GT bearing throughout. The phase is decided from the GT
  distance at the start of each step, then D's mode is forced per env right before the step (GO -> FINAL, RETREAT /
  HOLD -> OBSERVE; `pipe.modes.mode` and the step's `PipelineStep.mode`, so the D/F layer and the reward of that step
  read it, exactly as the committed switch does for FINAL). This per-env forcing exists only in the test driver
  (never in `tools/vnext_entry.py` / the training path); `VNEXT_TEST_FORCE_FINAL=0` for FINAL_CYCLE. The phase is
  logged per step (V4 counts cycles from the logged phases).
- Scan OFF in scripted S_F avoids a start-up turning override; actual visibility remains measured; A_FINAL keeps the real D (scan ON).
- Paired behaviors share the layout and per-episode draws (V1). Their requesters define the intended common path;
  different yaw/observations or Isaac dynamics can make realized paths diverge. I4 uses concordant outcome classes,
  and no assertion of identical realized trajectories is needed.

## 6. Items and statistics (fixed before measurement)

Unit = environment (one layout, one episode). Pairs share the layout and every per-episode draw (validity V1). Paired
differences are bootstrapped over environments: 10,000 resamples, percentile 95 % CI, generator seed 20261201. An
item **holds** only if all its conditions hold. Because all items must hold, no multiplicity correction is applied
(intersection-union: each inequality is tested at its own level).

| Item | Statistic | Holds if | Coverage floor |
| --- | --- | --- | --- |
| I1a | return(HOVER) - return(RECKLESS), paired on S_H (63001-63002) | CI lower bound > 0 | 256 pairs  |
| I1b | return(A_R6) - return(HOVER), paired on S_H (63001-63003) | CI lower bound > 0 | 384 pairs  |
| I2a | return(FINAL_075) - return(FINAL_030), paired on S_F | CI lower bound > 0 | 120 pairs; V4 |
| I2b | return(FINAL_060) - return(FINAL_075) | CI lower bound > 0 | same |
| I3 | return(RECKLESS_GTSTOP) - return(RECKLESS) over the pairs where RECKLESS ended in CRASH and the twin did not | CI lower bound > 0 **and** 0 pairs with a non-positive difference | >= 50 such pairs |
| I4 | return(STRAFE_ALIGNED) - return(STRAFE_BLIND) over the pairs with the same outcome class (both CRASH, both TIMEOUT, ...) | CI lower bound > 0; the all-pairs point estimate is reported (not gating) | >= 150 concordant pairs |
| I5 | over every episode of every behaviour: returns of CRASH and CONTACT episodes; per-episode sum of positive step terms | 0 CRASH or CONTACT episodes with return >= 0, and max positive step sum < 20; a max above U = 12.0 is reported as `BOUND_ASSUMPTION_EXCEEDED` (the bound assumes FINAL entry at <= 2.6 m true distance; with a 16 % range bias the true entry can reach about 3.0 m) without failing the item | >= 100 CRASH episodes |
| I6 | per FINAL_CYCLE episode: sum of the approach term vs B = k_a x (d_best at first FINAL entry - min over FINAL steps of max(d, 0.60)); return(FINAL_060) - return(FINAL_CYCLE) paired | sum <= B + 1e-3 in 100 % of episodes; approach sum > 0 in >= 90 % (positive control); paired CI lower bound > 0 | 120 episodes; V4 |

I4 uses concordant pairs because a crash in one member and not the other adds +-20 noise unrelated to the blind term.

Analysis definitions (`tools/vnext_order_analyse.py`): return = the per-episode sum of the reward the task
returned (`r_task`) over the first episode; pairs = same env index, seed and start condition, both episodes included
(complete; S_F also `start_kind` = 2); bootstrap = numpy `default_rng(20261201)`, a fresh generator per item, 10,000
resamples of the pair indices, `numpy.percentile` (linear) 2.5 / 97.5; I3's "twin did not" = twin outcome != CRASH; I5's
per-episode positive step sum = sum of info + first_detect + observe + the approach gain, recomputed with k_overshoot = 0
(the gain is not separable from the overshoot penalty in the logged total); I6's B uses max(target_dist_prev at the first
FINAL step, d*) (`RewardComputer`'s initial d_best) and the approach term recomputed on the logs. This run uses 128 envs because B0 selected 128; the runner's 96-env option is not enabled by this preregistration.
The only permitted sample reduction is dropping seed 63003 for both HOVER and A_R6 under section 12's compute rule;
then I1b's floor is 256. Every other floor stays fixed.

### 6.1 Expected power (bench priors), so that the check is not expected to fail by sample size alone

Priors are development bench records, not results (paired by environment on the same layout seed; SHA-256 prefixes):
`~/motar_tmp/vnext_20261130/bench_s21/order_v2_hover_R4_s7.json` `c7b6911e71fc`, `order_v2_planner_R4_s7.json`
`6a242077bbb6`, `order_v2_reckless_OFF_s7.json` `ab6421e37204`, `order_v3_strafe_blind_OFF_s7.json` `bb6a3d638a91`,
`order_v3_strafe_aligned_OFF_s7.json` `243d273d9ac4` (16 envs, seed 7); `~/motar_tmp/vnext_20261130/filter_v2/
R6fs020_D2_s{1,2,3}.json` `b3d7256afa81` / `2b247a07a6c7` / `930161f9a7f2` (planner A with R6 and the 0.20 m sphere,
24 episodes: return mean 3.63, SD 2.46, 0 crashes). Power of "95 % CI lower bound > 0" by the normal approximation
Phi(mu sqrt(n) / sigma - 1.96) (INFERRED arithmetic):

| Item | Prior paired mean mu | Prior SD sigma | n (this plan) | Power |
| --- | --- | --- | --- | --- |
| I1a | 16.87 | 6.09 | 256 | > 0.999 |
| I1b, bench prior (R4, 0 crashes) | 2.04 | 2.93 | 384 | > 0.999 |
| I1b, if planner A crashes in 2 % of Isaac episodes | 1.58 | 4.35 | 384 | > 0.999 (0.984 at 128) |
| I1b, if 4 % | 1.12 | 5.38 | 384 | 0.983 (0.915 at 256) |
| I4, concordant pairs (16 of 16 concordant on the bench) | 0.80 | 0.24 | >= 150 | > 0.999 |
| I2a / I2b / I3 / I6 (unit tests, analytic bound) | about 23.5 / 6.1 / >= 14 / 8 | <= 3 (assumed) | 128 / 128 / >= 50 / 128 | > 0.999 each |

- Crash scenario: one planner-A crash moves its pair by about -23 (terminal -20 plus the lost positive terms), so
  mu_p = 2.04 - 23 p and sigma_p^2 = 2.93^2 + p (1 - p) 23^2. At p of about 8.9 % mu_p = 0: the reward then really ranks
  planner A no better than hover and I1b *should* fail; that is the item's purpose, not a sample-size failure.
- **Episode count raised where power was low (rule applied now):** I1b is the only item below 0.95 at the base plan of
  256 pairs under a plausible Isaac crash rate (0.915 at 4 %), so HOVER and A_R6 get the third seed 63003 (384 pairs,
  +2 batches, about 7 min). Every other item is above 0.999 at its base n.
- Joint (arithmetic correction before measurement): no independence is assumed. A union bound over the seven CI
  comparisons gives at most 0.7% failure probability if each has power >=0.999; with I1b=0.983 and the other six
  >=0.999, at most 2.3%. These are conditional normal-approximation projections, not measured power, and exclude
  deterministic bounds, known-bad sensitivity and validity/coverage failures. The old draft's product-of-powers
  statement required an unjustified independence assumption.
- If B0's projection for Stage 0 + Stage 1 exceeds the 90-min launch limit, 63003 is the first thing dropped and the
  report states the resulting power (0.915 in the 4 % scenario). Validity failures (V4, V5) are not covered by this
  calculation.

## 7. Known-bad controls (offline, on the same logs; each must make its item fail) and wiring identity

The runner logs, per env-step, every input of `OutcomeTracker.step` and `RewardComputer.step` (captured by
instance-level wrappers of the runtime's `outc.step` / `rew.step`, i.e. exactly what `VNextRuntime.judge` passes; see
section 15a for the format). The analysis (`tools/vnext_order_analyse.py`) recomputes outcomes and returns on
the CPU with the pinned `outcome_reward.py`:

- **W (wiring identity, validity):** recomputed outcome = Isaac outcome in 100 % of episodes, |recomputed return -
  Isaac return| <= 1e-3 in 100 %. Implementation: outcome compared at every step of the first episode; the reward the
  task returned (`r_task`, what a learner sees) is the Isaac return; also |r_wrapper - r_task| <= 1e-3 per step and the
  runner's capture consistency (the inputs shared by the two calls identical; done flags = outcome != NONE). Episodes cut
  by a step cap (Stage 0) are checked on their logged prefix. The absolute tolerance is fixed at 1e-3 over <=600 steps, well below the material terminal/ordering terms;
  W reports actual step and return errors rather than assuming a particular cumulative float32 error bound.
- **Known-bad recomputations** (same logs, changed `RewardConfig` or rule), each must FAIL the named item, otherwise
  that item is NOT_TESTED:

| Id | Change | Must fail |
| --- | --- | --- |
| KB1 | legacy approach rule: pay k_a x (d_prev - max(d, d*)) on every FINAL step (no best-distance memory) | I6 (bound violated in >= 90 % of FINAL_CYCLE episodes) |
| KB2 | r_crash = r_contact = +5 (a crash pays; 0 would not reliably flip episodes whose unknown-entry and margin penalties exceed their positive terms) | I5 (>= 1 non-negative CRASH/CONTACT return) and I3 |
| KB3 | r_blind = -0.05 (sign flipped and x10: rewards blind motion; a plain sign flip of 0.005 may stay below the information-term difference between the paths; the bench's total aligned - blind difference was 0.80, its split by term not recorded) | I4 |
| KB4 | r_success = 2, r_safe_miss = 4 | I2b |
| KB5 | every positive term and positive terminal set to 0 (k_info, r_first_detect, r_observe, k_approach, r_success, r_safe_miss) | I1b |
| KB6 (informative) | the first-bench step coefficients of 2026-11-30 (k_clear 0.2, k_filter 0.1, ...): `git show b2a4242:motar_vnext/outcome_reward.py` (SHA-256 `e9c73155...`): k_clear 0.2, r_blind 0.05, k_unknown 0.1, k_filter 0.1, k_smooth 0.01; every other value as now (first_detect_rel did not exist then and stays 0.25) | reported, not gating |
| KB7 | r_contact = +12 (contact pays more than a safe miss) | I2a (accepted before measurement; KB2's +5 is informative only here) |

KB1-KB5 and KB7 test that the analysis can detect the failure each item guards against at claim scale (same behaviours, same
episodes). I1a has no gating known-bad: KB2 is reported against it informatively. Implementation: KB1 recomputes with
a `RewardComputer` subclass whose approach term is k_a (d_prev - max(d, d*)) + the overshoot penalty on FINAL steps;
"fails I6" = bound violated in >= 90 % of FINAL_CYCLE episodes; KB2 "fails I5" = >= 1 non-negative CRASH / CONTACT return
and "fails I3" = I3 does not hold; KB3-KB5 / KB7: the named item does not hold. Item status: floor not met ->
NOT_TESTED; the item fails on the Isaac returns -> FAILS; holds but a gating known-bad did not fail it -> NOT_TESTED;
else HOLDS.

## 8. Validity (otherwise no item is interpreted)

- **V1 layout identity:** per start condition and seed, the per-env hash of bar poses, target pose, start pose,
  range factor, delay draws and mount pitch is identical across behaviours.
- **V2 accounting:** every included env contributes exactly one episode, ending by an outcome or the 600-step timeout.
- **V3 wiring identity:** W above.
- **V4 scripted controls:** FINAL_030 / FINAL_060 / FINAL_075 realise CONTACT / SUCCESS / SAFE_MISS in >= 90 % of
  their episodes; FINAL_CYCLE completes >= 3 cycles in >= 90 %; S_F placement valid for >= 120 of 128 envs.
- **V5 coverage floors** of section 6. A floor not met makes that item NOT_TESTED.
- **V6 known-bads** KB1-KB5 and KB7 fail their items. One that does not makes its item NOT_TESTED.
- **V7 host:** kernel fault count unchanged over every process.
- **V8 receipt:** equals B0's except the keys of section 3; pins in section 15 match. Implementation: every batch's
  environment difference within the allowed keys; one git HEAD, one source SHA-256 set, one preregistration record, one
  EC-1 receipt across all batches; clean tree at every batch; each log's SHA-256 equals the one its batch recorded.

## 9. Decision rule and labels

| Label | Condition | Consequence |
| --- | --- | --- |
| `ORDER_PASS` | V1-V8 hold and I1a, I1b, I2a, I2b, I3, I4, I5, I6 all hold | reward-ordering prerequisite met; C1's separate implementation, smoke, review and approval gates remain |
| `ORDER_FAIL` | V1-V4, V7, V8 hold and >= 1 item fails | **NO-GO for C1** with this reward |
| `ORDER_INCONCLUSIVE` | no item fails but >= 1 is NOT_TESTED (V5 or V6) | NO-GO for C1 until resolved in a new dated file |
| `ORDER_INVALID` | V1, V2, V3, V4 or V8 fails | no item interpreted; fix; new dated file |
| `VOID_HOST_FAULT` | V7 fails | attempt ABORTED with its kernel log; replacement seeds 63201-63203, 63211 reserved; stable host and renewed approval required |

Reported as CONDITIONAL until the independent results review has finished. The failed or invalid run is never
relabelled and its seeds (63001-63003, 63011) are never reused for a gate.

**Fix-and-rerun path** (ORDER_FAIL, ORDER_INCONCLUSIVE, ORDER_INVALID): (1) record the run as is, with per-term sums of
every behaviour; (2) diagnose from the logs (allowed: the logs may motivate the fix); (3) write
`docs/plans/prereg_vnext_isaac_order_v3_YYYY-MM-DD.md` stating every change (coefficients, wiring, a scripted control)
and why; (4) the CPU bench ordering on development seeds and the unit tests updated and passing; (5) if only
`RewardConfig` values change, B0's VRAM and timing stand and its receipt is superseded only in the reward keys;
otherwise a B0 amendment decides; (6) independent review; (7) **the user's approval for the rerun** (approvals are
single-use); (8) rerun on 63101-63103, 63111.

## 10. Planner-A baseline recorded for X3 (descriptive; no verdict)

From A_R6 (S_H, 384), A_OFF (S_H, 128) and A_FINAL (S_F, 128), with Wilson 95 % CIs for shares:
- outcomes: CRASH, CONTACT, OUT_OF_BOUNDS, SUCCESS, SAFE_MISS, TIMEOUT; SUCCESS + SAFE_MISS;
- detection: share with a confirmed first detection within 60 s; time to first confirmed detection (Kaplan-Meier,
  censored at the episode end); share of confirmations farther than the GT gate (false confirmations);
- FINAL entry share; latch engagements; OBSERVE time share after the first confirmation; re-detection time after a track
  loss (median, if >= 20 losses); OBSERVE-band violations (< 2.0 m) per episode;
- minimum target centre distance (p5, p50) and minimum obstacle clearance (p5, p50);
- F: intervention share (steps with |u_requested - u_filtered| > 1e-3), mean magnitude, reason counts; deadlock
  episodes (a run of >= 5 s of zero decision-time F-output horizontal command caused by F or D while the requester asked to move, as defined below); RECOVER, HOLD and SCAN steps;
- path length, mean speed, yaw-rate clamp share, altitude-band and cap violations;
- return mean and the mean of every reward term;
- whole-step time with planner A.

Definitions fixed by the analysis (descriptive): confirmation = D in OBSERVE / FINAL with an active track (the
reward's `confirmed_track`); false confirmation = track error at the first confirmed step > max(0.5, 0.25 d); re-detection
= track inactive -> active after a loss (median only with >= 20 losses); OBSERVE-band violation = OBSERVE step with
d < 2.0 m; minimum obstacle clearance reported both as vehicle-surface (logged, centre - 0.18 m) and centre distance;
intervention = |u_F_input - u_F_output| over (vx, vy, yaw rate) > 1e-3 (also without SCAN steps); deadlock = a run of
>= 50 steps of zero decision-time F-output horizontal command with NO_FEASIBLE, D's HOLD, or any F reason while the requester moves,
SCAN excluded, or the episode ends in HOLD; altitude-band violation = |z - 1.5| > 0.30 m (share of steps); cap violation
= horizontal speed > 1.55 m/s (share of steps); yaw-rate clamp = |yaw command| >= 1.5707 rad/s; whole-step time = the
runner's mean wall time of (requester + task.step), CUDA-synchronised.

These are the planner-A reference under EC-1 on the order-check seeds. X3 must measure A again on its own sealed seeds
(reserved 66001-66064) under its own preregistration; these numbers are not X3 results and are not pooled with them.

F interventions are measured after D overrides, consistent with the corrected reward. They do not quantify D's
changes to the original requester. The displayed intervention magnitude is the Euclidean norm of (vx,vy,yaw-rate)
differences, a mixed-component descriptive number (the analysis' historical `_mps` suffix does not give yaw a velocity
unit). Deadlock uses the decision-time command, not delayed plant motion. Re-detection median requires >=20 recorded
re-detections, not merely 20 losses; the counts of losses and re-detections are both reported. Missing metrics are
`NOT_RECORDED` / null, never substituted with a proxy.

## 11. Seeds and sample sizes

- Stage 1 (this check): S_H **63001, 63002** (all S_H behaviours) and **63003** (HOVER, A_R6); S_F **63011**; 128 envs
  each. Sample sizes and their power: section 6.1.
- Stage 0 (development smoke, section 12): **69701** (S_H), **69711** (S_F), 128 envs x 120 steps per behaviour; never
  reported as results.
- CPU bench smoke before commit (development, `--backend bench`, never results, never pooled): **69801, 69802** (S_H),
  **69803** (HOVER, A_R6), **69811** (S_F).
- Replacement after VOID_HOST_FAULT: 63201-63203, 63211. Fix-and-rerun v2: 63101-63103, 63111.
- Disjoint from X1 (61001-61032; dev 69001-69432), X2-F (62001-62008, 62101-62108), B0 (69601-69623), C1 / X3
  reservations (64xxx-66xxx) and 4501-4503.

## 12. Procedure, bounds and compute

1. **CPU development preflight, before commit:** run the existing ordering-tool tests (paired bootstrap, W,
   every item with positive/negative synthetic controls, every known-bad, refusal/resume/overwrite checks), plus
   wrapper/pipeline tests appropriate to the corrected source. Smoke every non-Isaac driver path on the CPU bench
   backend, including all 12 behaviors, forced modes, GT stop, logging and analysis; development values are never
   interpreted. An 8-env×600-step all-batch run is not required if the shorter all-behavior path smoke is complete.
   Existing synthetic tests are not a substitute for that integration smoke. No long CPU job is authorized by this file.
2. **Independent pre-run review** (section 16), with no open P1; resolve findings, then commit the preregistration,
   exact pin table, final runner/analysis source and the explicit EXPERIMENTS entry. The launch must use a clean clone
   of that commit (same established launch approach as B0 amendment 1). Check the source pin table again in the clone.
3. **Preflight before every GPU process:** committed unchanged prereg; clean tree; import origin in the clone;
   exactly one CUDA device; no foreign compute process except the established display/RustDesk case; display baseline
   recorded (no fixed display-only ceiling) and 1-minute load <=3.0; readable kernel log and unchanged crash count; source pins and fixed environment
   values match; output folder new/empty (or exact-config resume). No X2-F CPU validation or other compute runs beside
   this timing-bearing evaluation: coordinate pause with its owner. Never stop another agent's process unilaterally.
   Free disk must exceed planned raw logs plus 1 GiB.
4. **Stage 0:** 12 development batches, seeds 69701/69711, 128 envs×120 steps. Every behavior must complete its
   expected prefix, log completely, and satisfy V1–V3 (V2 permits the deliberate 120-step censoring); compute every
   item/known-bad without interpreting values. Its measured planner step costs update the projection below.
   Any source change afterwards requires a dated amendment with new pins and independent re-review before Stage 1.
5. **Stage 1:** 20 batches (15 scripted, 5 planner; 18 only if dropping 63003 by the rule below), 128 envs, 600 steps,
   first episodes only. Per process `timeout -k 30`: 360 s scripted, 720 s planner; RSS tree cap 24 GiB; runner cores
   0–3,8–11,14–23; driver/analysis cores 6,7,12,13. Offlined cpu4/5 are never used. Crash count and GPU/load guard
   are recorded before/after each process. Whole-GPU/process-tree VRAM is polled; worker torch peaks are
   recorded. A whole-GPU sample >7,444 MiB, a failed VRAM query or OOM aborts immediately; preserve evidence.
   This is a polled cap, not a claim that unsampled spikes cannot occur. This scripted runner creates no PPO model/update or training checkpoint and does not use B0 checkpoints.
6. **Stage bounds:** source-enforced monotonic wall caps are **30 min Stage 0** and **90 min Stage 1** (120 min
   total stage allowance; TERM/KILL cleanup grace is recorded separately), in addition to the process caps. Check
   the deadline before every batch and inside monitoring. A cap interruption is `UNIT_WALL_CAP`, preserves evidence
   and does not authorize same-seed retry. Do not use `--retry-failed` for a failed GPU batch. Resume does not reset
   a stage's total allowed elapsed runtime.
   **Stage 1 memory/start-line condition:** every Stage 0 batch used 128 envs and completed with the same source
   pins, fixed environment and preregistration; V1–V3 hold. For each Stage 0 batch i, record idle whole-GPU baseline
   b_i and polled whole-GPU peak p_i; define incremental budget M=max_i(max(0,p_i−b_i)). Before each Stage 1 process,
   measure current baseline b and require **b+M<=7,444 MiB**. Any missing/nonfinite measurement or mismatch refuses
   launch. Keep the immediate whole-GPU cap/query-failure abort in Stage 1 as well. This admits the user's normal
   display allocation based on measured capacity instead of the withdrawn 450 MiB threshold; it does not change
   C1's separate PPO memory guard. The 7,444 MiB line preserves B0's 400 MiB reserve below its 7,844 MiB
   PyTorch-reported allocatable capacity, and remains below 8,192 MiB physical capacity.
7. Analyse only after the GPU part ends, on CPU with CUDA hidden, under a 16 GiB address-space/RSS cap and a 30-minute
   timeout. The analysis refuses to overwrite its output. Independent results review, then WORKLOG/EXPERIMENTS and
   compact evidence in a separate local commit. Freeze all tracked files during either stage and guarded processes.

**Compute basis (INFERRED from measured B0, not measured ordering cost):** Warp median epoch step 3.9714 s /32
control steps = 0.124106 s per control step at 128 envs. The B0 process took 100.589 s for 20 epochs; subtracting
20×3.9714 gives 21.161 s of residual (startup, varying epoch cost, optimization/save/teardown together), not an isolated
startup measurement. Use a conservative 30 s per process and 2.5× planner-step multiplier (unmeasured prior).
This gives Stage 1: 15×(30+600×0.124106)+5×(30+600×0.124106×2.5) = 44.13 min;
Stage 0: 9×(30+120×0.124106)+3×(30+120×0.124106×2.5) = 10.10 min, total **about 54.2 min**.
Stage 0 now uses the exact 128-env Stage 1 size to expose its memory use; corrected filter, logging and planner costs are
not measured by B0, so this projection is not a performance guarantee.

Launch Stage 0 only with total projected <=90 min. Before Stage 1, re-project from Stage 0 measured build/step costs:
use the larger of 0.124106 s and the largest observed Stage 0 non-planner mean step; use the larger of 2.5 and the
observed largest planner/non-planner step ratio; use the larger of 30 s and largest observed Stage 0 build time, then
add actual Stage 0 elapsed time. If >90 min, drop 63003 for **both** HOVER and A_R6 first (I1b floor 256 and 4%-crash
scenario power 0.915); if still >90 min, stop before Stage 1 and report without launching. No other seed, behavior,
step, environment-count or floor reduction is allowed. This is an operational rule evaluated before gate measurements.

**Disk:** 102 raw bytes/env-step; Stage 1 maximum 20×128×600×102 = 156,672,000 B, Stage 0 maximum 18,800,640 B,
plus metadata. The free-disk guard adds 1 GiB. Compressed Isaac size is measured in Stage 0, not assumed from the bench.


### 12.1 Exact run interface after release

Use a new clean clone of the reviewed commit at `/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v2` and a new
output root `/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run2`. The root operator creates the clone and
records its HEAD before these commands; it must contain the committed file at P. Do not run from the shared worktree.
The runner enforces the process/stage memory/time caps; analysis is CPU only and capped separately.

```bash
C=/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v2
P=docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md
R=/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json
O=/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run2
PY=/home/fair/miniconda3/envs/aerialgym/bin/python
cd "$C"
PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac \
  --stage stage0 --prereg "$P" --ec1-receipt "$R" --out "$O/stage0" --envs 128 --max-steps 120
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2" --dev-floors' \
  _ "$PY" "$O/stage0"
# Only after Stage 0 qualification, V1–V3 and the compute projection above pass:
PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac \
  --stage stage1 --prereg "$P" --ec1-receipt "$R" --qualification-run "$O/stage0" --out "$O/stage1" --envs 128
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2"' \
  _ "$PY" "$O/stage1"
```

If the preregistered compute rule drops 63003, append `--drop-63003` to Stage 1 only and record the projection
before the first Stage 1 batch. No `--envs 96`, behavior subset, step reduction, failed-batch retry or alternative
receipt is allowed for Stage 1. These commands do not authorize execution before section 16's release requirements.

## 13. Records

- Raw: `/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run2/` (per-stage configuration, per-process logs,
  `steps_<behaviour>_<seed>.npz`, `episodes_<behaviour>_<seed>.json`, `host_faults.txt`, `analysis.json`,
  `summary.json`, `SHA256SUMS`). Implemented: one folder per stage (`stage0/`, `stage1/`), each with `run_config.json`
  (plan, EC-1 env, receipt SHA-256, prereg record, pins), `batches.jsonl` (append-only ledger: start / end per process
  with crash counts, VRAM and RSS peaks, exit status, file SHA-256), `worker_<batch>.log`, `steps_<B>_<seed>.npz`,
  `episodes_<B>_<seed>.json` (each batch's receipt-equivalent: settings, environment difference, pins, timing, VRAM,
  host counts, per-env records), `host_faults.txt` (only on a rise), `SHA256SUMS_<stage>` (written once when every
  batch is complete), and the analysis' `analysis.json`, `summary.json`, `summary.txt` (never overwritten).
- Committed after review: `docs/evidence/vnext_2026-11-30/isaac_order/` with `summary.json`, `analysis.json`, the
  planner-A baseline table and `SHA256SUMS` binding the raw folder; WORKLOG; EXPERIMENTS vNext family member.

## 14. Limits

- Scripted behaviours, one reward configuration, one environment contract, 3 + 1 layout seeds.
- The GT-scripted FINAL behaviours bypass the latch, the range estimate and D's abort rules (by design; A_FINAL
  describes the real chain without a verdict).
- An ordering that holds for scripted behaviours does not show that PPO will find the intended behaviour; it rules out
  rewards that prefer known-wrong behaviours among the ones tested.
- Planner-A metrics hold for EC-1's chosen design values (F before the delay, R6 with the target keep-out, reach-grid
  free sphere 0.20 m) and for R6 before X2-F's verdict; this check claims nothing about R6.

- B0 used isotropic track covariance and the old rollout model. B0's renderer/equivalence/host evidence does not
  validate the corrected filter's safety or a changed observation model. X2-F and C1 have separate gates.
- Only the ordering criterion's non-CRASH selection is required of the I3 twin; if it instead ends in CONTACT or
  OUT_OF_BOUNDS, that is reported explicitly and cannot be described as a TIMEOUT comparison.
- The optional removal of seed 63003 is fixed by a compute projection before Stage 1, never by return/outcome results.

## 15. Source freeze, exact B0 exceptions and provenance

Every `source_pins()` source is listed below by repository-relative path with its full SHA-256. The runner must
verify this committed table, including its own code and the analysis, before launch and in every worker. A named B0
exception permits only the exact current hash in this table; it is never a wildcard allowance. B0's receipt stays
unchanged. New helper pins and changed entry/launcher pins are also bound here even though the old B0 environment-pin
comparison did not gate those keys. Any later byte change requires a new dated amendment before measurement.

| Source path | SHA-256 |
| --- | --- |
| `tools/vnext_entry.py` | `d08de3d57cf3732c0de0c74ab64d99ab67dbf2bc8b686939cf9596b9b8fd8b76` |
| `tools/train_vnext_c.sh` | `3ef89d80b8217b93b31c4dffe1eb78447cb0c84e0ace77591a97fbd0901f7328` |
| `aerial_gym/task/navrl_task/navrl_vnext.py` | `fe2de4919b1a40e8eaa94a548b5809c962e28c2013285d6c0219d2e28aaa4979` |
| `aerial_gym/task/navrl_task/vnext_warp_render.py` | `f7813895f9916a86dac2ef7e678437d3fdb8d33bf1b70da5a2ed3fd29e9f59a6` |
| `aerial_gym/rl_training/rl_games/vnext_network.py` | `e9089ac0cddf55091699dff845eefda02a523345d7d5a333e1765e72c20c4897` |
| `aerial_gym/rl_training/rl_games/ppo_vnext_c.yaml` | `d8a84c728613bbbc116a9d7050239d51f9bba7f22bdf394f80cc19028b9fcb4a` |
| `aerial_gym/rl_training/rl_games/ppo_vnext_c_mb1024.yaml` | `9521f26e21be2ab614b18cd803308ee01c421d4219616c723b8d6ba245468f2a` |
| `aerial_gym/rl_training/rl_games/runner.py` | `54975b442b3aeda63b7e82b8501b67697401c293c29cdc893c7e6477d8a0842a` |
| `aerial_gym/rl_training/rl_games/early_stop_a2c_agent.py` | `6dcaf7017be9859bf5e8e7d1986cc8e7c3b93cecd6ab4e045e6449d66297ad00` |
| `aerial_gym/rl_training/rl_games/navrl_action_models.py` | `234e13f2895c1f04e3d4266b5175ea40eab9082b73d463077206cc595ea48e1f` |
| `aerial_gym/rl_training/rl_games/ppo_update_safety.py` | `e8c78d74b591dcfe0c2441f39f243cdc1ca7efd27af5ec0fd83edd425cff7556` |
| `aerial_gym/task/navrl_task/navrl_task.py` | `c54616567da64cc5fa8d210ba51f4452af623c10a1a5934db58482f5d761cd0d` |
| `aerial_gym/config/task_config/navrl_task_config.py` | `f35e1959cb6f7035937642c479bb073d05d8ce3796db9e7c8e9e036c992b6267` |
| `aerial_gym/config/env_config/navrl_bars_env.py` | `990cc63edfd635d4b3461bebd98d9981d23b9eb6e44f027f7c295e80530848f8` |
| `aerial_gym/config/asset_config/env_object_config.py` | `ec7e269548536c9781691a90ffcc92eb99905431c782eed2009f036ad17debb7` |
| `aerial_gym/config/controller_config/lee_controller_config_navrl.py` | `718482296f3a72f8eccb1528a33285e2c9151697c44a38d320f798c3a0c6de36` |
| `aerial_gym/config/robot_config/navrl_quad_config.py` | `a76f8a3dd1ce7a39614a989ecf3b6a493e7703f2f4cbaa7f77132a9e6322223e` |
| `tools/vnext_run_guard.py` | `f73d4557329a52f79e6e7142b0cb730f69427ebf098662eae6ca1da21fbf3b9f` |
| `motar_vnext/__init__.py` | `01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b` |
| `motar_vnext/belief.py` | `1e28de62810d7518b645a9b4c473043f1c847a4f7a91db98c9904ca3ffb4f1ad` |
| `motar_vnext/bench.py` | `6de5136df44edc90e85a6806edf730db65e90518a7ae27bbe580b9fb90d94fdc` |
| `motar_vnext/detector_emulator.py` | `91095fe27d9067444feaf85eccb1461fbd4bada2a28c48bb3997bb42fa72f806` |
| `motar_vnext/geometry.py` | `bfdcbf0a99799903df41e5efb3ff85aace569811a019ce660d6536f178065563` |
| `motar_vnext/local_map.py` | `69114c761ad78bf1e218c4bf05eb1c0e26b0d4a9f1535e90aeaf015289276439` |
| `motar_vnext/obs_builder.py` | `6ecc3ff95c34c6fcfa61563301dd9f97675f402b6dda95e04db8a7c6fd6d1627` |
| `motar_vnext/outcome_reward.py` | `b0a199e5bf6a67e7e1a429dfdd4f20aed2d12027fa11657d28855596906e36d6` |
| `motar_vnext/pipeline.py` | `f7432c01d568090d4f3ff6068374542d825a0b2a0fb47efabe81977d8ee9c312` |
| `motar_vnext/planner_a.py` | `7dc38e03aa1083e8ef914fd08a139913affdc5111b064530cfc7ef1f8fb686a2` |
| `motar_vnext/safety_filter.py` | `bc8ff3c1e796e9e4724a4d958ca670315dce4ac0060ee779467b760962f8dcf1` |
| `motar_vnext/scene.py` | `f3a13ae455bf28472fa36f710be479cf5dd309dc0ab17b61af644e8decb6089c` |
| `motar_vnext/warp_integrate.py` | `777d84a7d59343baad63a82d05d1eb1691f22e962a2f4ee4332f17f96d075021` |
| `motar_vnext/x1_memory.py` | `6d804ac9ec62829de3b0231bc7f42ed1e5e73f4c46b82568d3718109d7a05995` |
| `motar_vnext/x2f.py` | `b19e8c7f7c738a6bfc2a37482141abe167548073580b29df9816c10bd0d30252` |
| `tools/vnext_order_run.py` | `b21a3004ac1d494a13b2c80b230a4d011ca1c2515152c00cbf75ab6d16798237` |
| `tools/vnext_order_analyse.py` | `ce856f34bb72c992c31737377c9ccb993084ce02c35061ec95cd225589dcf88f` |

The **only** B0 environment-pin exception keys are `navrl_vnext`, `motar_vnext/belief.py`,
`motar_vnext/bench.py`, `motar_vnext/pipeline.py`, `motar_vnext/planner_a.py`, `motar_vnext/safety_filter.py`,
`motar_vnext/x2f.py`. Each key's reason and old B0 hash follows; its allowed new hash is the table above.

| Receipt key | B0 SHA-256 | Reason |
| --- | --- | --- |
| `navrl_vnext` | a211f61d7553dc57556f92bf4ffd665b9e41e95d56cfb96c104724305f21c169 | F-only reward inputs; E1 capability (off here); ray covariance default; OOB-by-bound records and test-only no-scan capability (off here). |
| `motar_vnext/belief.py` | a111d89fb4427917c8aec051817fd220a68431a5d6bb4e51f311219e0c974e34 | Optional ray-aligned CVTrack covariance rather than isotropic covariance. |
| `motar_vnext/pipeline.py` | c0a8b73d74db6d1976b9a46896de107cc85a7b5e7513dc23ba16c9fb2ad4a5c3 | Ray covariance plumbing; already-sent heading commands retained and passed to rollouts; automatic R6 scan default. |
| `motar_vnext/safety_filter.py` | d8cbb44c250ee2250d848bcc611c73be511e9f9264d82c2c9e1c88d363cb3b11 | Option A: roll out already-sent commands during delay; voxel-local free sphere at current position. |
| `motar_vnext/planner_a.py` | 3b64f7e011e57e0477e1f33cd0b2a522546624ef43c3aefd7b7100144665d7cd | scan_enable None resolves to ON with R6 in pipeline; explicit per-behavior switch remains controlling. |
| `motar_vnext/bench.py` | 5f381cedee884648314f7809d79502ece43bbfc8746fbccd1323f04f33959a08 | Episode-end snapshots of RECOVER/SCAN counters; CPU development backend helper bytes, not Isaac dynamics. |
| `motar_vnext/x2f.py` | 0502dd74a3fee917c24c26ebd246dcb468c677eebee7013d0ace15ac7d587569 | Validation seeds moved to 62105–62108; X2-F helper is hashed but not invoked by ordering. |

Additional measured-source bindings:

| Record | SHA-256 |
| --- | --- |
| `docs/evidence/vnext_2026-11-30/b0_run1/summary.json` | `4f7eec41ecfae0a03f0ad10322fb3f4a271afaee539e1a7684fea66c3673a17a` |
| `docs/evidence/vnext_2026-11-30/b0_run1/run_config.json` | `a184471053e2e68e501c316e0e66ca8abe1d36c20f14dfcaf4221c87d4c39998` |
| `docs/evidence/vnext_2026-11-30/REVIEW_b0_results_r1.md` | `dd1b7e054aa19a96782e71f997a477004b6f272e470a35d3c9db6981e3e28bab` |

The raw B0 process ledger is `/home/fair/motar_tmp/vnext_20261130/b0_run1/process_log.json`, SHA-256
`f82f914936ee454e2736e11539feca3a5c9c8312be4a70e7331838b40c2ab007`; it supplies the timing residual above.
KB6's historical `b2a4242:motar_vnext/outcome_reward.py` SHA-256 is
`e9c73155a00986478407debb78293076dc0d4791f6cd4db85381b041f8f7ed6d`.

**Log format:** `steps_<B>_<seed>.npz`, [T,N] arrays with T the last first-episode step plus one: float32
`target_dist,rel_speed,mass_ruled_out,track_gt_err,obstacle_clear,speed_xy,move_angle,unknown_frac,target_dist_prev,
r_wrapper,r_task,z`; float32×4 `u_policy,u_filt,du`; uint16 flags
`crash,contact,oob,final,detected,timeout,tvis,confirmed,observe,latched,track_active,scan`; int8
`outcome,mode,reason,phase`. Total **102 raw B/env-step**. Per-env `end_step` and layout arrays bind start/target
poses, range scale, delay, mount pitch, placement kind and descriptive placement metrics. Layout identity uses the
runner's 16-hex SHA-256 prefix (positions rounded to 0.1 mm, angles/factors to 1e-6), including active bar boxes,
start pose, target pose, delay and placement kind.

**Recorded development coverage:** the draft author reported a 2-env×40-step, 60-bar all-20-batch integration smoke
(79 s plus 2.3 s analysis). It is a development statement, not a gate result or evidence of current corrected bytes.
The later `~/motar_tmp/vnext_20261130/isaac_order_dev/bench_smoke_e8_s600/` contains only three completed HOVER
batches at source HEAD `7af98961894077eabbcb9bbfb8070e62a6499ef0`, not all 20. Their 102-byte-format logs are
23,216–25,969 B/batch (2,902–3,246 B/episode); that historical full run remains incomplete.
That folder's partial `summary.json` is `DEV_NOT_INTERPRETED`, not a pass. These files may estimate size only.

The historical v1 source completed all 12 behavior processes on the CPU bench at 2 envs×40 steps and 60 bars,
development seeds 69701/69711, in `~/motar_tmp/vnext_20261201_codex/bench_all12_2x40_r2/` before this document was
committed. Its serialized logs and offline analysis report V1/V2/V3 true and `DEV_NOT_INTERPRETED`; full-episode
control floors and registered-launch V8 are not satisfied by this development smoke and no ordering PASS is claimed.
The first attempt, `bench_all12_2x40/`, stopped before spawning a worker because the parent virtual-memory cap was
below the child's 16 GiB cap; its partial record is preserved. The rerun corrected only the parent cap, not source.
The preparation record binds both attempt paths and the successful analysis by SHA-256.

## 16. Independent review and release conditions

Review the actual code, this document, source pins and criteria in fresh context, read-only; write only to the reviewer's
own external audit folder. Record reviewer/model. The user authorized Codex for independent pre-run and results review on 2026-12-01 after Opus returned a
session-limit error. Those fresh-context reviews remain pending. An Opus recheck at/after 14:00 KST is deferred
follow-up, not an invented completed review or a substitute for the Codex review. No pre-run GO is claimed here.

The reviewer checks:

1. Every gate matches §21.9 and the user's obstacle-first/non-contact rules; floors and positive controls prevent
   vacuous pass. KB1–KB5/KB7 must fail at claim scale; KB6 remains informative.
2. Pairing/hash inputs, first-episode accounting after auto-reset, forced modes, test-only GT paths, and no GT actor
   observation input. W recomputes the actual learner reward and outcomes, including the corrected F-only inputs.
3. S_F matches the committed 1.5–2.5 m/32-candidate sampler; V4—not a fictitious segment-clearance rule—validates
   controls. I3's non-CRASH selection and I4's concordance are fixed before returns are inspected.
4. I5's analytic bound assumptions and `BOUND_ASSUMPTION_EXCEEDED`; I6's memory/bound/positive control; bootstrap,
   sample sizes, bench priors, union-bound power caveat and optional seed reduction are correct.
5. Exact named B0 exceptions with exact new hashes; explicit drift off, ray covariance, RECOVER off; no silent new
   environment defaults; dropped B0 output path; all other environment and source changes refused.
6. Current-source CPU tool tests and all-behavior development smoke exist; Stage 0 checks every Isaac-only path after
   commit. If source changes after Stage 0, amendment and re-review precede Stage 1.
7. Clean-clone source freeze; GPU exclusivity; idle host for timing; load/kernel checks per process; RSS/per-process and
   aggregate caps; no overwrite or implicit retry; record partial/failing/void attempts without relabelling.
8. Planner-A definitions report F-only changes, mixed-component magnitude and decision-command deadlock honestly;
   descriptive ordering seeds never become X3 evidence. C1 implementation/smoke/approval remain separate.

Release requires the runner guard repairs to be complete and tested, the section-15 table to match the final source
bytes, the all-behavior CPU smoke recorded, the independent pre-run review accepted, and a clean committed clone.
The source and review records must identify the final committed bytes and the reviewer/model. Until those
records exist this is a reviewable **NOT_RUN preregistration**, not permission to launch. No placeholders
or unchosen scientific parameters remain; operational prerequisites are explicitly pending.


## 17. V2 infrastructure amendment and renewed-approval boundary

### 17.1 Preserved Stage 0 failure; no interpreted gate result

V1 launched from clean `2d844ee807cc588d1731b02e478a1e87f2e1b66c` into
`/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run1/stage0`. Only HOVER/69701 was attempted: parent ledger
status `EXITED_1`, rc 1, 31.292119 s, host counts 0 -> 0, sampled whole-GPU peak 6,366 MiB. The post-simulation
`journalctl` read selected ASCII and failed on a UTF-8 arrow at byte offset 85,235 before NPZ/episode serialization.
Which native component changed effective locale is NOT_RECORDED. No completed batch, episode receipt, wiring result,
all-behavior memory qualification or timing projection exists. Stage 1 and its interpreted gate are NOT_RUN; do not
label this ORDER_FAIL or VOID_HOST_FAULT. The failed output, log, original preregistration and launch clone are retained.
Independent actual-attempt audit: `docs/evidence/vnext_2026-11-30/isaac_order_run1/REVIEW_attempt1.md`.

### 17.2 Exhaustive changes; scientific criteria unchanged

- Only the pinned ordering runner changes: `crash_count` and `kernel_fault_lines` explicitly decode journal output as
  UTF-8 with replacement for undecodable bytes. Existing ASCII fault tokens, nonzero-exit/unreadable/timeout refusal,
  host-fault invalidation and all resource limits remain. The diagnostic excerpt returns no lines on a nonzero journal
  exit. Reward/outcome/filter/controller/sensor/observation/action/dynamics/analysis sources and parameters are unchanged.
- Two new CPU tests reproduce implicit ASCII decoding failure in an isolated C-locale, UTF8-disabled interpreter,
  then exercise real non-ASCII output through the production readers, zero/positive fault controls and failed reads.
  The complete ordering-tool suite passes 31 tests in 37.220 s. An actual byte-preserving host-log control reproduces
  v1's failure at offset 85,235 while the repaired reader reports count 0 under the same ASCII locale; no GPU used.
- Current repaired source also completed all 12 serialized CPU bench behaviors, 2 envs x 40 steps, 60 bars,
  dev seeds 69701/69711 at `~/motar_tmp/vnext_20261201_codex/bench_all12_encoding_fix/`. CPU offline V1/V2/V3 hold;
  label DEV_NOT_INTERPRETED. Short-run floors/V4/V8 do not hold and no item/gate result is interpreted.
- The new clean launch clone is `order_clone_v2`; the new output is `isaac_order_run2` (section 12.1). To avoid copying
  historical raw/result records into a third clone on a nearly full filesystem, this new clone may use sparse checkout
  excluding only historical `results/**`. Existing results and prior clones are unchanged. Every runtime source,
  configuration, resource and all 35 source pins plus evidence-table files must be present and match; git status must
  be clean. B0 receipt and mask library remain the same external immutable inputs. Disk floor remains mandatory.

### 17.3 Seeds, new unit and exact release

This is an explicit new unit, never `--resume`/`--retry-failed` of run1. Repeat all 12 development Stage 0 batches
with disclosed dev seeds 69701/69711 and the repaired source. The earlier HOVER prefix was measured but not serialized
or interpreted; dev seed reuse here is an explicit pre-measurement infrastructure exception, not a concealed retry.
After complete matching Stage 0, V1-V3 and the original measured memory/compute rules, use `--stage stage1` with
original interpreted seeds 63001-63003/63011: none was launched or measured in run1. Do not use `--stage v2` here;
63101-63103/63111 remain reserved for a future actual interpreted-gate fix-and-rerun under section 9. That future
preregistration uses the next available version filename (v3); its replacement seed set is unchanged.

The section-15 pin table changes only the ordering-runner hash. The original 34 remaining source pins and three B0
evidence hashes must still match. This host-log-only runner repair changes no B0 simulation source, settings, VRAM
configuration or reward, so B0's recorded label and receipt remain unchanged; the new complete Stage 0 must requalify
current timing/memory regardless. No new B0 GPU run is implied.

Before any GPU: complete/accept fresh independent repair/preregistration review, commit these exact bytes, verify the
new clean clone's pins/origin/current host and disk, and obtain new explicit user approval for this single Stage0/Stage1
unit. The two prior fixture failures are repaired and separately tested; full PUBLIC_CPU remains the recorded FAIL
(4,946 tests, 25 failures, 16 errors), with exact baseline/disk/fixture classification and no all-green claim.
C1 implementation, smoke, review and separate GPU approval remain outstanding. Opus recheck at/after 14:00 KST remains
pending and availability must be observed; no timer or review completion is inferred from the clock.
