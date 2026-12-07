# Post-mortem: the vNext STOP-HOLD student task, 2026-11-30 to 2026-12-07

**Status:** written 2026-12-07, after the user stopped the L-vs-P reward contrast and decided to change the task
definition. This is a reading of the existing records, not a new experiment. Its only new numbers are the
descriptive recomputations in [`RESULT_REWARD_CONTRAST_STOP_2026-12-07.md`](RESULT_REWARD_CONTRAST_STOP_2026-12-07.md)
and its JSON. Every other number links to the record it comes from. Sections 3.1 and 3.2 keep established facts
separate from hypotheses.

**The user's decision (2026-12-07, relayed by the coordinating session):**

- Drop the relative-speed criterion.
- Judge success on simulator ground truth, with the target inside the camera field of view.
- Simplify the reward.
- Probably stop handing control to the STOP-HOLD latch controller.

The task changes, so results measured under the old definition will not be comparable with new ones. At the time of
writing, the decision is not yet an entry in [`docs/DECISIONS.md`](../../../DECISIONS.md).

## 0. Summary

From 2026-11-30 to 2026-12-07, the vNext line tried to train a camera-only student drone for a long chain of steps.
It had to find a moving target drone, confirm and observe it, approach it, and let a rule-based latch stop it within
0.60 m. Then it had to hold a 0.40–0.70 m standoff for one continuous second. During that second the relative speed
had to stay at or below 0.30 m/s, the target had to stay visible and detected, and the latch had to stay engaged.

- The privileged teacher, which uses ground-truth target state, reached this success in 45–65 % of episodes.
- The imitation student reached 2–3 %. PPO and reward changes never raised it.
- At the end, the initial student succeeded in 10 of 508 validation episodes. After 18 PPO updates, one arm
  succeeded in 0 of 508.

**Established:**

- **The chain of gates removes episodes.** For the initial student:

  | Stage | Episodes |
  |---|---:|
  | Valid episodes | 508 |
  | Ever in FINAL | 352 |
  | Within the 0.40–0.60 m entry band in FINAL | 94 |
  | Also at relative speed ≤ 0.30 m/s | 68 |
  | Also latched (hold started) | 43 |
  | Held one second (SUCCESS) | 10 |

- **The hold failures happen while the learned policy has no control.** The latch replaces the actor's horizontal
  velocity and yaw. In 31 of the 33 broken holds, the first break included a relative-speed violation. In 28 of
  those 31, the latch was engaged at that step.
- **The teacher's success depended on ground truth.** For two days a provenance bug made the non-GT teacher
  structurally unable to succeed. After the repair it succeeded in 3/128 and 1/127 episodes; the GT teacher in 83/128
  and 58/127.
- **The student retained 3–5 % of the teacher's success.**
- **The PPO stage did very little learning.**
  - A8 accepted 8 updates in two four-update rounds. A rejected round reset the policy to the incumbent.
  - The contrast ran 20 continuous updates per arm.
  - Both evaluated 128–256 episodes per density at a 2–4 % base rate, too few to show a change.
- **Training return rose while success fell or stayed flat.**

**Not established:** which single factor dominates. For example, no run ever tried the same student with the latch
switched off, or the same criteria without the relative-speed condition. Section 3.2 lists the hypotheses.

## 1. The task and how success was judged

### 1.1 Mission

The mission was set by D-2026-11-30-1 and D-2026-12-01-5 in [`DECISIONS.md`](../../../DECISIONS.md), and by spec
§23.1 of [`vnext_design_spec_2026-11-30.md`](../../../plans/vnext_design_spec_2026-11-30.md).

- **Sensing.** A camera-only vehicle (OAK-D RGB-D, VIO) searches an obstacle field.
- **Target.** A hidden target drone, the same quadrotor type, flies a ground-truth-planned, collision-free route at
  1.0–1.5 m/s.
- **Speed.** The vehicle's horizontal speed cap is 2.0 m/s.
- **Input contract.** The actor never receives ground truth about the target.
- **Training bench.** Training and evaluation ran on the separate kinematic GPU bench (D-2026-12-06-1), not on the
  Isaac C1′ setup, which stayed NOT_READY / NOT_RUN.

### 1.2 Modes before the approach

The mode layer, spec §21.5, is not learned. It moves the vehicle through the following modes.

| Mode | Condition |
|---|---|
| Start-up SCAN | One in-place turn, about 4 s, D-2026-12-01-2 |
| SEARCH → CONFIRM | One detection |
| CONFIRM → OBSERVE | Track confirmed by 3 of 5 detections |
| OBSERVE → FINAL_APPROACH | Confirmed track held for 3 s, horizontal track distance ≤ 2.6 m, detected within 0.3 s, box not clipped |
| FINAL → OBSERVE | Abort after 0.3 s without detection, on a clipped box, or optionally on the filter's NO_FEASIBLE |

The FINAL rules are in `motar_vnext/planner_a.py`, lines 10–13.

### 1.3 Rule stop: the STOP-HOLD latch

The latch was decided in D-2026-11-30-7 and works as described in `planner_a.py`, lines 14–23.

- **Engagement.** In FINAL, a non-learned latch engages when four conditions hold:
  - the detector sees the target in the current frame;
  - the box is not clipped;
  - the estimated centre distance is ≤ 0.60 m (d\* = 0.60 m, D-2026-11-30-4);
  - the estimated relative closing speed is ≤ 0.10 m/s (`latch_v_settle`, spec §24).
- **Hold.** From then until FINAL is left, the latch holds the standoff in the target's frame. Its command is velocity
  matching: track velocity plus a standoff correction. It also yaws to the track bearing.
- **Effect on the learned actor.** The actor's horizontal velocity and yaw are replaced
  ([design record](DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md)).

### 1.4 SUCCESS

The outcome judge is `motar_vnext/outcome_reward.py`. SUCCESS needed all of the following.

1. **Admissible entry,** on one step:
   - centre distance ≤ 0.60 m and > 0.40 m (no contact);
   - relative speed ≤ 0.30 m/s;
   - latch engaged;
   - mode FINAL;
   - target detected in the current frame, box not clipped;
   - target visible: its centre inside the camera field of view with a clear line of sight (simulator ground
     truth, judgement only).

   Spec §23.1, §24 and D-2026-11-30-7 define these conditions. The hold diagnosis states which predicates it uses
   ([RESULT_HOLD_DIAGNOSIS](RESULT_HOLD_DIAGNOSIS_2026-12-06.md)).
2. **One continuous second of hold:**
   - centre distance in (0.40, 0.70] m;
   - FINAL and latched;
   - target visible on every step;
   - relative speed ≤ 0.30 m/s on every step;
   - detector share ≥ 80 % over the hold.

   The 1 s hold comes from D-2026-12-02-2. The relative-speed limit was 0.15 m/s until D-2026-12-04-2 raised it to
   0.30 m/s.
3. **Restarts.** Losing the band, line of sight, latch or FINAL resets the hold, and a new ≤ 0.60 m entry is needed.
   A contact step (≤ 0.40 m) also restarts the hold (D-2026-12-04-4).

### 1.5 Other outcomes, in priority order

1. **CRASH:** any obstacle overlap, judged first on every step (D-2026-11-30-4).
2. **TARGET_COLLISION:** centre distance ≤ 0.30 m, terminal reward −15 (D-2026-12-04-3).
3. **OUT_OF_BOUNDS.**
4. **SUCCESS or SAFE_MISS.** SAFE_MISS is a 1 s hold in (0.70, 0.85] m, counted only while not closing
   (D-2026-12-04-7).
5. **TIMEOUT:** 60 s.

Contact at (0.30, 0.40] m is reported, not a failure (D-2026-12-04-2).

### 1.6 Acceptance numbers

- **Student judgement criteria** (D-2026-12-02-2, as reworded by D-2026-12-04-4; spec §23.3 and §26):
  - success ≥ 70 %;
  - obstacle collision ≤ 5 %;
  - TARGET_COLLISION ≤ 2 %;
  - collision ≤ 10 % with the filter off;
  - filter intervention share ≤ 10 %.
- **Teacher DEV gate** (spec §23.3), per scene, with at least 64 episodes:
  - success ≥ 80 %, with the lower bound of the 95 % Wilson interval ≥ 70 %;
  - TARGET_COLLISION ≤ 2 %;
  - zero obstacle crashes.

### 1.7 Comparison: the earlier camera-only capture rule

The earlier camera-only PPO line judged "capture" as a single instant: centre distance ≤ 1.0 m at a closing speed of
≤ 1.0 m/s, with no hold ([`PROJECT_STATE.md`](../../../PROJECT_STATE.md), 2026-11-23). Under that rule, S3-W at 205
bars measured capture 72.6 % with crash 25.4 % ([`EVIDENCE.md`](../../../EVIDENCE.md), camera-only table). The vNext
rule asks for much more: entry within 0.60 m, a near-stop latch, one second of relative-speed matching, continuous
visibility and detection.

The two rules ran on different simulators and scenes, so their numbers are not comparable. One descriptive figure:
the initial vNext student came within 1.0 m of the target, at any speed, in 249 of 508 validation episodes. It
succeeded in 10 ([result](RESULT_REWARD_CONTRAST_STOP_2026-12-07.md)).

## 2. The pipeline and what each stage measured

### 2.1 Privileged teacher (planner A with ground truth), 2026-12-02 to 2026-12-06

**Teacher privileges** (spec §23.2):

- SEARCH and RE_SEARCH use the student's own belief, never the current GT target.
- Confirmed OBSERVE and FINAL may use the current GT target position and velocity. The canonical T also receives GT
  target acceleration for a 0.45 s lead ([hold diagnosis](RESULT_HOLD_DIAGNOSIS_2026-12-06.md)).
- GT obstacle corrections are limited to cells the student map has observed.

**Teacher success under the new judgement rules** ([`NEWRULE_COHORT_2026-12-04.md`](../imitation_engineering/NEWRULE_COHORT_2026-12-04.md),
CUDA, N = 64, seed 102). With a GT search belief the same teacher did much better, so search was a large part of
the gap:

| Scene | Normal teacher | GT-search teacher |
|---|---:|---:|
| 205 bars | 28/64 | 42/64 |
| 20 bars | 39/64 | 59/64 |

**Teacher success in later cohorts:**

| Record | 20 bars | 205 bars |
|---|---:|---:|
| [Student run's teacher arm T](RESULT_STUDENT_IMITATION_2026-12-05.md) | 333/512 (65.0 %) | 245/510 (48.0 %) |
| [T0 repair](RESULT_T0_REPAIR_2026-12-06.md) | 83/128 | 58/127 |
| [Hold diagnosis](RESULT_HOLD_DIAGNOSIS_2026-12-06.md) | 79/128 | 56/128 |

The teacher never met its own DEV gate (≥ 80 %). The family status in [`EXPERIMENTS.md`](../../../EXPERIMENTS.md)
records it as NOT_QUALIFIED.

**Safety-filter fixes.** Two fixes were tested on the teacher: (a) a first-order brake model and (b) a target escape
over soft unknown space. A preregistered confirmatory A/B found:

| | OFF | (a)+(b) |
|---|---:|---:|
| Success | 701/1024 | 724/1024 |
| CRASH | 2 | 0 |
| TARGET_COLLISION | 6 | 4 |

The verdict was CONFIRMED ([`SAFETY_CONFIRM_2026-12-05.md`](../imitation_engineering/SAFETY_CONFIRM_2026-12-05.md)),
and the fixes became the teacher default (D-2026-12-05-2).

### 2.2 BC and DAgger student, 2026-12-05

[`RESULT_STUDENT_IMITATION_2026-12-05.md`](RESULT_STUDENT_IMITATION_2026-12-05.md): seeds 7001/7002, 512 episodes per
density.

**Offline fit.** Behaviour cloning fit the teacher well: held-out action MSE 0.0092 against 0.1001 for a constant
predictor.

**Closed loop:**

| Arm | 20 bars | 205 bars | Note |
|---|---:|---:|---|
| BC only | 4/512 | 5/510 | |
| DAgger, filter on | 11/512 (2.15 %) | 13/510 (2.55 %) | Intervention 10.31 % and 18.70 %, both above the 10 % limit |
| DAgger, filter off | 138/512 | 44/510 | CRASH 25 and 229 |

Teacher retention was 3.30 % and 5.31 %. Both densities were labelled STUDENT_DEV_FAIL. The selected checkpoint is
`run_T1/dagger_best.pth`, SHA-256 `921e7fef…6710a`.

**The T0 arm was confounded.** T0 was meant to show the teacher without GT target information. It scored 0/512 and
0/510 because of a wiring bug: the "used ground truth" provenance bit was passed as "track confirmed", so T0's private
latch could never engage.

### 2.3 T0 repair and hold diagnosis, 2026-12-06

**T0 repair** ([`RESULT_T0_REPAIR_2026-12-06.md`](RESULT_T0_REPAIR_2026-12-06.md)). The repair separated tracking
confirmation from ground-truth provenance. T0 then succeeded in 3/128 and 1/127 episodes, against T's 83/128 and
58/127. T0 reached FINAL in 91/128 and 85/127.

**Hold diagnosis** ([`RESULT_HOLD_DIAGNOSIS_2026-12-06.md`](RESULT_HOLD_DIAGNOSIS_2026-12-06.md)), a logging-only
replay:

| Arm | Bars | FINAL | Admissible entry | SUCCESS |
|---|---:|---:|---:|---:|
| T0 | 20 | 87 | 20 | 5 |
| T0 | 205 | 88 | 8 | 1 |
| T | 20 | 90 | 79 | 79 |
| T | 205 | 89 | 59 | 56 |

Out of 128 episodes per density.

- **Where T0 lost episodes.** Most T0 FINAL episodes never began an admissible hold: 67 at 20 bars and 80 at 205.
- **What broke T0's holds.** High relative speed accompanied 20 of 23 interruptions at 20 bars and 14 of 18 at 205.
  Detection-fraction resets were 0 and 0.
- **Asymmetry.** T gets GT target acceleration for its 0.45 s lead; T0 gets zero acceleration. The proposed A/B on
  this (motar-5la.45) never ran.

### 2.4 PPO with success replay, 2026-12-06 to 2026-12-07

The DEV plan (D-2026-12-06-1, [`PLAN_SUCCESS_REPLAY_2026-12-06.md`](PLAN_SUCCESS_REPLAY_2026-12-06.md)) compared PPO
(arm A) with PPO plus own-success replay (arm B). It started from `dagger_best` with 656 episodes × 600 steps per
update.

**Engineering attempts before any learning signal.** Most of the time went into making the batch fit the hardware:

| Attempt | Outcome | Record |
|---|---|---|
| A3 | First batch's route preparation passed its 1,800 s limit; 0 updates | [A3](RESULT_SUCCESS_REPLAY_DENSE_A3_2026-12-06.md) |
| A4 | 1 update, then the GPU watchdog fired at 7,813 MiB | [A4](RESULT_SUCCESS_REPLAY_DENSE_A4_2026-12-06.md) |
| A5 | 0 new updates (GPU 7,804 MiB) | [A5](RESULT_SUCCESS_REPLAY_DENSE_A5_2026-12-06.md) |
| A6 | Two failed attempts: allocator API, then a 626 MiB out-of-memory error | [A6](RESULT_SUCCESS_REPLAY_DENSE_A6_2026-12-07.md) |
| A7 | Second update accepted; third collection stopped at RSS 15.198 GiB | [A7](RESULT_SUCCESS_REPLAY_DENSE_A7_2026-12-07.json) |

**A8** ([stop record](RESULT_SUCCESS_REPLAY_DENSE_A8_STOP_2026-12-07.md)) finally ran six more updates, for eight
accepted in total. They were two four-update rounds. The first round's candidate was rejected as unsafe, which
restored the original incumbent. The candidates, at 128 episodes per density:

| Policy | 170 bars | 205 bars | TARGET_COLLISION 170 / 205 | Decision |
|---|---:|---:|---|---|
| Initial | 4 | 5 | 2 / 0 | Incumbent |
| First-round candidate | 3 | 2 | 0 / 4 | Rejected: unsafe |
| Second-round candidate | 3 | 4 | 1 / 0 | Rejected: no improvement |

Arm B and the final test never ran. The user stopped the run under D-2026-12-07-1.

### 2.5 Reward redesign and the L-vs-P contrast, 2026-12-07

**Funnel behind the redesign** ([`DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md`](DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md)).
A read-only diagnosis of A8 gave:

| Data | Ever FINAL | Entry | Success |
|---|---:|---:|---:|
| Eighth training batch | 437 | 55 | 11 |
| Validation, 170 bars | 90 | 14 | 3 |
| Validation, 205 bars | 76 | 17 | 4 |

**The legacy penalty.** Inside FINAL, the legacy reward charged −5·(0.60 − d) per step below 0.60 m. That is the
entry band itself: a valid hold at 0.50 m costs −5 over its one second.

**The two candidates:**

- `band_v1` moves that boundary to 0.40 m.
- `potential_v1` adds bounded potential-based shaping over distance, speed matching and hold progress.

**The contrast** ([result](RESULT_REWARD_CONTRAST_STOP_2026-12-07.md)) trained L (legacy) and P (`potential_v1`)
continuously on identical scenes. It was stopped after 20 of 48 updates per arm. Validation success, out of 508:

| k | Initial | L | P |
|---:|---:|---:|---:|
| 0 | 10 | — | — |
| 6 | — | 16 | 9 |
| 12 | — | 9 | 7 |
| 18 | — | 0 | 5 |

- Mean training return rose in both arms: L 2.58 → 3.13 per episode, P 2.37 → 2.66.
- Training success did not rise: L 41 → 26 per 3,278 episodes between the first and last five updates; P 49 → 51.
- No checkpoint beat the initial policy under the plan's admissibility rule. The decision rule was never reached.

## 3. Why it failed

### 3.1 Established facts (measured in the records above)

**F1. The success criterion multiplies many conditions, and each one removed episodes.**

For the initial student at k = 0 (508 episodes; [result](RESULT_REWARD_CONTRAST_STOP_2026-12-07.md), gate-attrition
table):

| Stage | Episodes |
|---|---:|
| Valid episodes | 508 |
| Ever in FINAL | 352 |
| FINAL and within (0.40, 0.60] m | 94 |
| + visible, detected, unclipped | 89 |
| + relative speed ≤ 0.30 m/s | 68 |
| + latch engaged (hold starts) | 43 |
| One continuous second (SUCCESS) | 10 |

- The largest single loss is from FINAL to the 0.60 m band (352 → 94).
- Speed matching, the latch and the hold continuity each remove a large share after that.
- The privileged teacher also lost about a third to a half of its episodes on this chain (T 45–65 %, section 2.1).

An illustrative re-judgement of the same 508 recorded episodes shows how strict the conditions are. These relaxed
rules were written for this post-mortem only. They are not the new task definition, and the policy was never trained
or evaluated under them.

| Illustrative rule (same 508 episodes) | Episodes |
|---|---:|
| One continuous second in (0.40, 0.70] m with the target visible, nothing else | 85 |
| Same, and in FINAL | 74 |
| Same, and relative speed ≤ 0.30 m/s | 44 |
| Same, and latched | 21 |
| Native SUCCESS (adds the ≤ 0.60 m entry and the detector share) | 10 |

**F2. During the hold, control belongs to a non-learned controller, and that is where the holds broke.**

- Once latched, the latch replaces the actor's horizontal velocity and yaw until FINAL is left (`planner_a.py`,
  [design record](DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md)). The contrast run therefore masked these rows out of the
  actor loss: about 9 % of samples, about 700,000 per arm.
- Of 33 entered-then-broken holds at k = 0:
  - the first break included relative speed > 0.30 m/s in 31;
  - 28 of these 31 were latched at that step;
  - in 26, speed was the only listed reason.
- In the teacher-side T0 diagnosis, high relative speed accompanied 20/23 and 14/18 hold interruptions.
- The latch itself engages only when the estimated closing speed is ≤ 0.10 m/s at ≤ 0.60 m, so the approach must
  nearly stop before the controller takes over.

A learned reward can shape the state in which the latch takes over. It cannot teach the latch to match speed better.

**F3. The teacher's success relied on ground-truth target state, and a bug hid this for two days.**

- Until 2026-12-06 the non-GT teacher T0 could not succeed by construction: the provenance bit was used as
  confirmation ([student record](RESULT_STUDENT_IMITATION_2026-12-05.md)).
- After the repair:

  | Teacher | 20 bars | 205 bars |
  |---|---:|---:|
  | T0 (measured target state) | 3/128 | 1/127 |
  | T (GT target state) | 83/128 | 58/127 |

- T0 still had the GT map, and T also had GT acceleration, so the size of each contribution is not separated
  ([T0 repair](RESULT_T0_REPAIR_2026-12-06.md), [hold diagnosis](RESULT_HOLD_DIAGNOSIS_2026-12-06.md)).
- The student imitated labels that, in OBSERVE and FINAL, came from GT target position and velocity (spec §23.2).

**F4. Imitation transferred little of the teacher's closed-loop success.**

- Offline action error was low: MSE 0.0092 against 0.1001 for a constant predictor.
- In closed loop the student kept 3.30 % and 5.31 % of the teacher's success, and it exceeded the 10 % intervention
  limit ([student record](RESULT_STUDENT_IMITATION_2026-12-05.md)).
- With the filter off, success rose to 138/512 but CRASH rose to 25 and 229.

**F5. The PPO stage did little accumulated learning.**

- A8 accepted 8 updates, but in two four-update rounds. The rejected first round reset the policy, so no single
  policy received eight updates ([A8](RESULT_SUCCESS_REPLAY_DENSE_A8_STOP_2026-12-07.md)).
- The contrast gave 20 continuous updates per arm (about 7.75 million samples each). Validation success did not rise
  above the initial policy, and L fell to 0/508.
- For scale only: Policy F, the reference PPO policy of the earlier line, is the epoch-25,000 checkpoint, and the
  CAM-S2a preregistration placed its first stop check at epoch 3,000. Update sizes differ, so these counts are not
  a like-for-like comparison.

**F6. The evaluation samples were too small for the base rate.**

- A8 evaluated 128 episodes per density at a 2–4 % success rate. The contrast evaluated 256.
- The successful episodes changed almost completely from one checkpoint to the next. For example, L at k = 6 kept
  4 of the 10 initial successes and gained 12 new ones.
- A1's power note: the McNemar learning label needed about 15 against 5 discordant pairs.

**F7. Return and success came apart.**

- In both PPO arms, mean training return rose while success fell or stayed flat.
- In L, the largest change was a smaller OBSERVE-near penalty. At the same time, approaches within 0.60 m fell from
  694 to 507 per 3,278 episodes, and entries fell from 242 to 170.
- The legacy reward has twelve terms (`approach`, `blind`, `clear`, `close`, `filter`, `first_detect`, `info`,
  `observe`, `observe_near`, `smooth`, `terminal`, `unknown`), and most are gated by mode.
- The search-information term `info` was the largest positive term per episode, about +3.6. The +10 success reward,
  at a 1–2 % success rate, contributes about 0.1–0.2.

  These means come from the update receipts bound in the result JSON.

**F8. Engineering failures consumed most of the PPO period.**

A3–A7 ended on route-preparation time, GPU memory watchdogs, allocator and out-of-memory errors, and a CPU RSS cap
(section 2.4). Each was diagnosed and repaired, but the first PPO update that counted toward any comparison came only
after five attempts.

### 3.2 Hypotheses (consistent with the records, not tested)

- **H1. The latch handover is the main reason learning could not improve hold completion.**
  - Supported by F2: the hold breaks happen while latched, and the actor has no authority then.
  - Not tested: no run evaluated or trained the same student with `stop_hold_latch` off.
- **H2. The relative-speed condition is too tight for a 1.0–1.5 m/s target with the command delay, the tracker and
  measured state.**
  - D-2026-12-04-2 already raised it from 0.15 to 0.30 m/s for this reason.
  - Even at 0.30 m/s, speed accounts for 31 of 33 first breaks.
  - Whether the tracker, the measured track velocity or the missing acceleration lead (T0) is responsible was not
    separated. The motar-5la.45 A/B never ran.
- **H3. The teacher's ground-truth target state made the imitation target partly unreachable from camera input.**
  - Supported by T against T0 (F3).
  - Confounded by T0's GT map and by the acceleration lead.
- **H4. The PPO budget was too small to show learning.** It cannot be judged from runs that showed no upward trend
  and were stopped early.
- **H5. The reward pushed the policy away from the entry band.**
  - The legacy overshoot term penalises the 0.40–0.60 m band.
  - L's approaches within 0.60 m fell while its return rose (F7).
  - Consistent, not shown to be causal. The P arm, without that penalty, did not improve either within 20 updates.
- **H6. Too many interacting mode gates made the learning signal sparse and discontinuous.**
  - FINAL entry needs a 3 s confirmed track within 2.6 m. Aborts happen at 0.3 s without detection. The latch needs a
    near-stop.
  - The design record notes that, even within the candidate reward, the eligibility gates are discrete.

**Hypotheses rejected by the records:**

- "The detector-share rule (≥ 80 %) is the main hold breaker": rejected. Detection-fraction resets were 0/0 in the T0
  diagnosis and 0 in the k = 0 funnel.
- "Orbiting around the target explains the interruptions": rejected. Orbit speed above 0.30 m/s coincided with 0/23
  and 2/18 interruptions ([hold diagnosis](RESULT_HOLD_DIAGNOSIS_2026-12-06.md), exploratory).
- "Filter clipping is the main hold breaker": not supported. It was listed in 5 of 33 first breaks at k = 0.

## 4. What was learned and what carries over

**Carries over unchanged.** None of the following depends on the success definition.

- **Safety-filter fixes** (a) and (b), first-order brake model and target escape. CONFIRMED as the teacher default.
  The student's (deployed) filter keeps the old defaults, and (b) on the measured track is NOT_TESTED. The obstacle
  CRASH rule (judged first) and TARGET_COLLISION at ≤ 0.30 m are independent of how success is judged.
- **GPU path.** The GPU-batched bench, teacher and DAgger path is adopted for training (D-2026-12-05-1). The
  A4–A8 memory repairs let a 656 × 600 batch run within a 7,900 MiB GPU cap and a 15 GiB RSS cap: chunked search,
  critic and line-of-sight computation, an allocator cap and CPU row compaction.
- **Telemetry and tools.**
  - Per-step reward terms and judgement fields: distance, relative speed, visibility, clipping, latch.
  - The entry-funnel analysis.
  - TensorBoard reward, loss and validation series.
  - The continuous two-arm driver, with pairing checks, event-level resume and SIGTERM receipts.
  - The opt-in actor mask for overridden rows.
- **The T0 provenance repair.** It separates track confirmation from GT use.
- **The student checkpoint** `vnext_student_20261205/run_T1/dagger_best.pth` (SHA-256 `921e7fef…6710a`).
  - It contains the actor and its observation normaliser (`running_mean_std`, 3,112-D) and loads with
    `strict=True`.
  - Under the old rules it already searches, detects and enters FINAL in 352 of 508 validation episodes, and comes
    within 1.0 m in 249 of them.
  - It is a reasonable starting point for the new task, but a new task needs its own baseline evaluation of it.

**Lessons for the new definition.**

- **Judge what the vehicle must do, and measure each added condition's cost before adopting it.** The illustrative
  re-judgement in F1 shows this cost (85 → 74 → 44 → 21 → 10 on the same episodes).
- **If a non-learned controller acts during the judged interval, the learned policy cannot be credited or blamed for
  that interval.** Either give the policy control or evaluate the controller on its own.
- **Size evaluations for the expected base rate before training.** Fix the comparison in a plan with enough episodes
  to detect the intended effect.
- **Track success and the stage funnel alongside return.** A rising return is not progress.

## 5. Why the new definition is not comparable, and what still is

**Not comparable.** The changes are: success judged on ground truth with the target in the field of view, no
relative-speed condition, a simpler reward, and probably no latch handover. They change the outcome itself. These
measurements belong to the old definition and stay as recorded:

- success and SAFE_MISS rates;
- entry and hold statistics;
- success given entry;
- teacher success;
- training return;
- every label derived from them, including STUDENT_DEV_FAIL, the A8 promotions and the contrast's INCOMPLETE_DEV.

A new success rate is not an improvement or a regression with respect to an old one. Removing the latch also changes
the behaviour being measured, not only the judgement.

**Still comparable, with care:**

- **Obstacle CRASH and TARGET_COLLISION rates,** if their definitions stay unchanged (obstacle overlap; ≤ 0.30 m).
  The rates compare policies under their own controllers. If the latch is removed, a difference can come from the
  controller change rather than from learning.
- **Definition-free measurements from simulator ground truth:**
  - closest-approach distribution;
  - time to first detection;
  - fraction ever detected;
  - time within a distance band with the target visible;
  - filter intervention share.

  These stay comparable while the bench, scenes and modes are unchanged.
- **The same recorded episodes judged under both definitions.** This works only where per-step telemetry with the
  needed fields exists: distance, visibility, mode, latch and relative speed. The contrast's validation telemetry has
  them, and the illustrative rows in F1 use it. Such a re-judgement shows how the definitions differ on fixed
  behaviour. It does not predict a policy trained for the new task.

  If the raw telemetry is deleted under the cleanup plan, this re-judgement becomes impossible. Only the hashes and
  the numbers committed here remain. Any re-judgement the user wants must be run before deletion.
- **A fresh baseline under the new definition.** Evaluating `dagger_best` (and, if wanted, the teacher) under the new
  rules on new seeds gives the starting point for the new line. That is a new measurement, not a conversion of old
  numbers.

## 6. Records and raw data

- **Records:**
  - Every record this post-mortem cites, in `docs/evidence/vnext_2026-11-30/` (`student_imitation/` and
    `imitation_engineering/`).
  - [`docs/DECISIONS.md`](../../../DECISIONS.md), [`docs/plans/vnext_design_spec_2026-11-30.md`](../../../plans/vnext_design_spec_2026-11-30.md)
    and [`WORKLOG.md`](../../../../WORKLOG.md).
- **Raw data.** Raw data for the old definition stay outside Git under `~/motar_tmp/`.
- **Deletion plan.** The user asked for them to be deleted. A tiered plan with exact commands, the keep list and the
  checkpoint copy is in `~/motar_tmp/vnext_cleanup_20261207/DELETION_PLAN.md`.
  - At this commit, nothing has been deleted.
  - The plan needs independent review and the user's approval.
  - Once it runs, the SHA-256 bindings in the committed records remain as the only trace of the deleted bytes.
