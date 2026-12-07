# L-vs-P reward contrast stopped after update k20 of 48 — 2026-12-07

**Label: INCOMPLETE_DEV.** The user stopped the run on 2026-12-07 when deciding to change the task definition. The
driver received SIGTERM after update k20 of 48 in each arm, at 13:07:42 KST, 8.7 h after launch (04:24:47 KST).
Kernel fault count 0 → 0, `host_fault` false. The plan's decision rule was **not reached**: the final test (after
k = 48) never ran, so there is no contrast label (`P_PROMISING_DEV` / `NO_CLEAR_GAIN_DEV`) and no learning label
(`L_PPO_LEARNS_DEV` / `NO_LEARNING_DEV`). Everything below is descriptive DEV data from the run's own files.

Machine record: [`RESULT_REWARD_CONTRAST_STOP_2026-12-07.json`](RESULT_REWARD_CONTRAST_STOP_2026-12-07.json). It binds
122 files by SHA-256: `STATE.json`, `LAUNCH_00*.json`, every validation and update receipt, the per-cell `RESULT.json`
and validation telemetry, the smoke r3 receipt, and the analysis scripts and outputs under
`~/motar_tmp/vnext_postmortem_20261207/analysis/`. Plan: [`PLAN_REWARD_CONTRAST_2026-12-07.md`](PLAN_REWARD_CONTRAST_2026-12-07.md)
with amendment [A1](PLAN_REWARD_CONTRAST_A1_2026-12-07.md). Source `e65fb4f1`. Raw:
`~/motar_tmp/vnext_reward_contrast_20261207/run_r1/`. Why the line was stopped is explained in
[`POSTMORTEM_STOP_HOLD_TASK_2026-12-07.md`](POSTMORTEM_STOP_HOLD_TASK_2026-12-07.md).

## What ran

Two arms started from the same student actor (`run_T1/dagger_best.pth`, sha256 `921e7fef…6710a`) and the same fresh
critic. Arm L used the `legacy` reward and arm P used `potential_v1` (band_v1 overshoot boundary at 0.40 m plus a
bounded potential-based shaping term). Both used the actor mask for rows overridden by the mode layer (latch, start-up
scan, enforced stop). For each k, L and P were trained on the identical scene and action seed. The pairing check
passed at all 20 k: the scene digest and the step-0 observation digest were identical. Each update collected 656
episodes × 600 steps and ran 4 PPO epochs. No update was rolled back and no arm hit the 10 % CRASH/TC batch stop.

| Item | Planned | Done at stop |
|---|---:|---:|
| Updates per arm | 48 | 20 |
| Validations per arm (256 episodes per density) | 8 (k = 6, 12, …, 48) | 3 (k = 6, 12, 18) |
| Shared k = 0 validation and entry funnel | 1 | 1 |
| Final test (512 per density, fresh seeds) | 1 | NOT_RUN |
| Environment samples per arm | — | L 7,753,913; P 7,742,741 |

Event wall times were about 665 s per update and about 570 s per validation (838 s for k = 0). From launch to the
stop, the run lasted 31,375 s. The interrupted 48th event (`update_k21_L`) had written only its `PREPARED.json`.

## Validation (fixed seeds 122001/122002, deterministic actions)

Every validation uses the same 508 valid episodes (255 at 170 bars and 253 at 205 bars; one and three route
exclusions). "Entry" is the admissible hold entry. "Closest" is each episode's minimum centre distance to the
target (`min_tdist`, whole episode).

| k | Arm | Bars | n | Success | Entry | Success / entry | CRASH | TARGET_COLLISION | SAFE_MISS | Contact episodes | Closest ≤ 0.60 m | Closest ≤ 1.0 m |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | L = P (initial) | 170 | 255 | 7 | 23 | 7/23 | 3 | 4 | 10 | 5 | 50 | 130 |
| 0 | L = P (initial) | 205 | 253 | 3 | 20 | 3/20 | 1 | 0 | 14 | 7 | 55 | 119 |
| 6 | L | 170 | 255 | 6 | 25 | 6/25 | 4 | 7 | 22 | 8 | 47 | 150 |
| 6 | L | 205 | 253 | 10 | 32 | 10/32 | 0 | 2 | 19 | 9 | 57 | 137 |
| 6 | P | 170 | 255 | 3 | 21 | 3/21 | 1 | 2 | 12 | 4 | 43 | 125 |
| 6 | P | 205 | 253 | 6 | 24 | 6/24 | 0 | 4 | 14 | 8 | 49 | 133 |
| 12 | L | 170 | 255 | 2 | 15 | 2/15 | 2 | 6 | 13 | 8 | 36 | 133 |
| 12 | L | 205 | 253 | 7 | 29 | 7/29 | 0 | 3 | 6 | 7 | 47 | 140 |
| 12 | P | 170 | 255 | 3 | 14 | 3/14 | 1 | 6 | 14 | 9 | 46 | 142 |
| 12 | P | 205 | 253 | 4 | 18 | 4/18 | 1 | 8 | 11 | 9 | 42 | 135 |
| 18 | L | 170 | 255 | 0 | 6 | 0/6 | 1 | 7 | 1 | 7 | 18 | 126 |
| 18 | L | 205 | 253 | 0 | 3 | 0/3 | 1 | 5 | 1 | 6 | 12 | 121 |
| 18 | P | 170 | 255 | 1 | 13 | 1/13 | 1 | 5 | 14 | 8 | 30 | 136 |
| 18 | P | 205 | 253 | 4 | 12 | 4/12 | 0 | 4 | 15 | 5 | 29 | 140 |

The episodes are the same at every k, so successes can be matched episode by episode:

| k | Arm | Success, both densities | Macro success | Successes shared with k = 0 / new / lost |
|---:|---|---:|---:|---:|
| 0 | initial | 10/508 | 1.97 % | — |
| 6 | L | 16/508 | 3.15 % | 4 / 12 / 6 |
| 6 | P | 9/508 | 1.77 % | 1 / 8 / 9 |
| 12 | L | 9/508 | 1.78 % | 2 / 7 / 8 |
| 12 | P | 7/508 | 1.38 % | 3 / 4 / 7 |
| 18 | L | 0/508 | 0.00 % | 0 / 0 / 10 |
| 18 | P | 5/508 | 0.99 % | 0 / 5 / 10 |

- **L collapsed at k = 18:** 0/508 successes and 9 entries (43 at k = 0). Episodes that came within 0.60 m fell from
  105 to 30. TARGET_COLLISION rose to 12 (4 at k = 0).
- **Success never rose clearly above the initial policy.** L at k = 6 (16/508) is the only higher value. Its 170-bar
  TARGET_COLLISION of 7/255 (2.75 %) exceeds A1's admissibility bound of max(2 %, 1.57 % + 1 pp) = 2.57 %. So at
  the stop, the best-by-validation of both arms is still k = 0 (`initial_fallback` true in `STATE.json`; A1 calls this
  `INITIAL_SELECTED`).
- **Successes were not stable:** the episodes that succeeded changed almost completely from one k to the next. With
  successes at 0–16 per 508 episodes, none of these differences is evidence of improvement or harm. The A1 power note
  already said the +3 pp contrast and the McNemar label are coarse at this base rate.

## Training batches

Every batch uses a fresh scene (bars drawn from 165–205). Counts per five-update block:

| Arm | Updates | Episodes | Success | Entry | CRASH | TARGET_COLLISION | Ever FINAL | Closest ≤ 0.60 m | Mean episode return | Mean discounted return |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L | k1–5 | 3,278 | 41 | 242 | 15 | 38 | 2,220 | 694 | 2.58 | 1.53 |
| L | k6–10 | 3,278 | 49 | 252 | 13 | 55 | 2,214 | 762 | 2.73 | 1.58 |
| L | k11–15 | 3,277 | 48 | 207 | 14 | 43 | 2,214 | 602 | 2.99 | 1.56 |
| L | k16–20 | 3,278 | 26 | 170 | 13 | 43 | 2,227 | 507 | 3.13 | 1.60 |
| P | k1–5 | 3,278 | 49 | 238 | 10 | 47 | 2,202 | 693 | 2.37 | 1.55 |
| P | k6–10 | 3,278 | 52 | 206 | 20 | 53 | 2,170 | 635 | 2.48 | 1.58 |
| P | k11–15 | 3,277 | 49 | 234 | 13 | 64 | 2,184 | 691 | 2.57 | 1.57 |
| P | k16–20 | 3,278 | 51 | 240 | 10 | 40 | 2,205 | 692 | 2.66 | 1.60 |

- **Training return rose while success did not.** Per update, the least-squares slope of L's mean episode return is
  +0.039, and its success rate slope is −0.00029. For P they are +0.020 and −0.00003.
- In L, the largest single change was in the `observe_near` term: −1.10 (k1–5 mean) to −0.80 (k16–20), +0.30 of the
  +0.55 rise in mean episode return. At the
  same time, L's batches came within 0.60 m less often (694 → 507) and entered less often (242 → 170). L's reward is
  the `legacy` reward: inside FINAL it charges −5·(0.60 − d) per step below 0.60 m, which is the entry band itself
  ([design record](DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md)). The data are consistent with L learning to stay out of
  that band. This is not shown to be the cause.
- P's returns are not comparable with L's: P adds the potential term (mean −0.47 to −0.55 per episode) and moves the
  overshoot boundary. P's entry count and closest-approach count stayed flat.
- About 9 % of samples (L 698,869; P 704,504) were masked from the actor loss as mode-overridden rows. They remain in
  the critic loss and in GAE.

## k = 0 entry funnel (initial policy, 508 valid episodes)

From `shared/validation_k00_shared_ENTRY_FUNNEL.json` (reasons overlap; closest approach is taken over FINAL steps):

- Success 10. Entered and then broken without success 33. **Never entered 465** (156 never in FINAL; 309 in FINAL but
  never entered).
- Of the 309 that were in FINAL but never entered, **258 never came within 0.60 m** in FINAL. At their closest FINAL
  approach, **161 had relative speed above 0.30 m/s**, 274 were not latched (210 never engaged the latch), 57 were not
  detected and 40 had the target not visible.
- Of the 33 entered-then-broken episodes, the **first break included relative speed > 0.30 m/s in 31**. Other listed
  reasons: latch released 5, left FINAL 5, clipped by the filter 5, target not visible 2. A recheck from the k = 0
  telemetry, in the same funnel definition, gives: of the 31, **28 were latched at the break step**, and in 26
  relative speed was the only listed reason. All 33 ended in TIMEOUT.

Gate attrition, recomputed from the same telemetry: each row counts the episodes with at least one step where all
conditions so far hold at once. The order of the rows is a presentation choice; only the last condition row does
not depend on it, and it reproduces the native entry count exactly.

| Condition (cumulative) | 170 bars | 205 bars | Both |
|---|---:|---:|---:|
| Valid episodes | 255 | 253 | 508 |
| Ever in FINAL | 177 | 175 | 352 |
| FINAL and centre distance in (0.40, 0.60] m | 46 | 48 | 94 |
| + target visible (in the FOV, clear line of sight) | 46 | 47 | 93 |
| + detected this frame | 43 | 46 | 89 |
| + box not clipped | 43 | 46 | 89 |
| + relative speed ≤ 0.30 m/s | 34 | 34 | 68 |
| + STOP-HOLD latch engaged | 23 | 20 | 43 |
| + safe (no contact) = native hold started | 23 | 20 | 43 |
| Native SUCCESS (1 s hold, detector ≥ 80 %) | 7 | 3 | 10 |

**Closest approach (whole episode, k = 0, 508 episodes):** ≤ 0.30 m 4; ≤ 0.40 m 12; **≤ 0.60 m 105**; ≤ 0.70 m 175;
≤ 0.85 m 228; **≤ 1.0 m 249**; ≤ 2.0 m 313; ≤ 2.6 m 338.

## Smoke r3 (not previously recorded in the WORKLOG)

CUDA smoke r3 of the launch HEAD `e65fb4f1` (`~/motar_tmp/vnext_reward_contrast_20261207/smoke_r3.RECEIPT.json`) ran
before the full launch. Phase 1 paused after 3 events (`PAUSED_DEV`, next event `update_k02_L`). Phase 2 resumed
through to the final test (`COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW`). rc 0/0, kernel 0 → 0, wall 63 s +
196 s, free disk 3.7 GB afterwards. With 8 episodes per density, every policy scored 0 successes, and the driver
produced `NO_CLEAR_GAIN_DEV` and `NO_LEARNING_DEV`. These are engineering checks of the label path, not results.

## Limits

DEV, one training scene sequence, one seed pair, stopped at 42 % of the planned updates. Validation success is
0–16 per 508, so differences between k or arms are not statistically interpretable. The final test, which alone could
carry the plan's labels, never ran. Reward-term attributions are descriptive. The checkpoint SHA-256 values in the
JSON were re-verified against the files before writing. Raw data are outside Git. A deletion plan for the
old-definition data exists (`~/motar_tmp/vnext_cleanup_20261207/DELETION_PLAN.md`) and is **not executed** at this
commit. If it runs, the hashes in the JSON remain as the record of the deleted bytes.
