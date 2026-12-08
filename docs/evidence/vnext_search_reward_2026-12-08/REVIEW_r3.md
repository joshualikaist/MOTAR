# Results review: search-reward DEV run (CTRL `simple_v1` vs SEARCH `simple_search_v1`, from k24)

- Reviewer: Claude Opus 5.5, fresh context, read-only. Brief: `../RESULTS_REVIEW_BRIEF.md`. Reviewed 2026-12-09.
- Inputs: the run folder (`STATE.json`, `LAUNCH_00*.json`, `final/final_test_RESULT.json`, all 68 per-cell
  `RESULT.json` and update receipts, 31 event kernel records, launch kernel logs). The plan, A1 and A2 were read at
  `3906587a`; the driver `tools/vnext_search_train.py` at `f3d9279e` (unchanged at `3906587a`: that diff touches only
  `WORKLOG.md`, `docs/EXPERIMENTS.md` and `REVIEW_r2.md`).
- Recompute scripts and outputs (written independently of `analyze_run.py` and `decide()`):
  `../review_results/recompute.py` → `recompute.log`, `recompute_final.json`, `recompute_train.json`;
  `parity_check.py` → `parity_check.log`; `det_check.py` → `det_check.log`. McNemar is an exact binomial on the
  discordant pairs; intervals are Clopper–Pearson.

## Verdict: PASS_WITH_LIMITS

The run is complete and its integrity checks hold. Every decisive number recomputed from the per-episode records
equals the driver's. The driver's label **`NO_DETECTED_DIFFERENCE_DEV`** is correct under A2, and it would be the
same under the combined-collision reading D-2026-12-09-1. The limits are listed at the end. They bound what the
result means; none of them changes the label.

## Headline (final test, prior-route exclusions removed)

Seeds 147001 (170 bars) and 147002 (205 bars), 4 cells × 128 episodes each. 3 of the 1,024 episodes are excluded,
all at 205 bars. Outcome codes 1 CONTACT, 2 OOB, 4 SAFE_MISS and 6 FINAL_REACHED occur **0** times for every policy.

| Policy | Bars | n | SUCCESS | CRASH (obstacle) | TARGET_COLLISION | OOB | TIMEOUT | Obstacle + target |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| INITIAL k24 | 170 | 512 | 303 (59.18 %) | 2 (0.39 %) | 9 (1.76 %) | 0 | 198 (38.67 %) | 11 (2.15 %) |
| INITIAL k24 | 205 | 509 | 327 (64.24 %) | 1 (0.20 %) | 14 (2.75 %) | 0 | 167 (32.81 %) | 15 (2.95 %) |
| CTRL k36 | 170 | 512 | 324 (63.28 %) | 1 (0.20 %) | 15 (2.93 %) | 0 | 172 (33.59 %) | 16 (3.13 %) |
| CTRL k36 | 205 | 509 | 335 (65.82 %) | 1 (0.20 %) | 12 (2.36 %) | 0 | 161 (31.63 %) | 13 (2.55 %) |
| SEARCH k36 | 170 | 512 | 320 (62.50 %) | 1 (0.20 %) | 12 (2.34 %) | 0 | 179 (34.96 %) | 13 (2.54 %) |
| SEARCH k36 | 205 | 509 | 335 (65.82 %) | 1 (0.20 %) | 9 (1.77 %) | 0 | 164 (32.22 %) | 10 (1.96 %) |

- **Primary (SEARCH vs CTRL, pooled paired, n 1,021):** successes 655 vs 659. SEARCH-only 109, CTRL-only 113,
  exact McNemar p = 0.8405. Not significant in either direction.
  - Per density: 170 bars, 320 vs 324 (55 vs 59, p 0.7789); 205 bars, 335 vs 335 (54 vs 54, p 1.0).
  - Sensitivity: with the 3 excluded episodes kept (all code −2, not SUCCESS, for all three policies), the result is
    the same: 655 vs 659, p 0.8405.
- **Label:** `NO_DETECTED_DIFFERENCE_DEV`, which equals the driver's (`final_test_RESULT.json`, `STATE.json`,
  `LAUNCH_00_DONE.json`). No arm stopped, so the label has no suffix.
- **A2 caps (`absolute_caps_v2`, decisive only for `SEARCH_BETTER_DEV`):** SEARCH is within both caps at both
  densities.
  - 170 bars: CRASH 1/512 = 0.20 % ≤ 2 %; TC 12/512 = 2.34 % ≤ 10 %.
  - 205 bars: CRASH 1/509 = 0.20 % ≤ 2 %; TC 9/509 = 1.77 % ≤ 10 %.
  - Status is `SAFETY_OK` for INITIAL, CTRL and SEARCH.
  - The caps did not enter the label, because the success condition failed.
- **Wording (A2 P2-1).** SEARCH did **not** have more successes than CTRL (655 vs 659, p 0.84). SEARCH is within the
  user's caps (CRASH ≤ 2 %, TC ≤ 10 % at each density). The counts are in the table. A1's relative test is reported
  below. This review makes no claim that either arm is safer or as safe.
- **A1 relative test (reported, `decisive: false`).** SEARCH is not less safe at any density for either event.
  - 170 bars, CRASH: 1 vs 1 (only 1 vs 1), p 1.0.
  - 170 bars, TC: 12 vs 15 (only 8 vs 11), p 0.6476.
  - 205 bars, CRASH: 1 vs 1 (only 1 vs 1), p 1.0.
  - 205 bars, TC: 9 vs 12 (only 8 vs 11), p 0.6476.
  - Combined obstacle + target, not in the plan: 170 bars 13 vs 16, p 0.6636; 205 bars 10 vs 13, p 0.6636.
  - No significant relative increase was detected. Review r2 P2-3 notes that a +3 pp increase at one density is
    detected only with probability 0.51–0.70.
- **A2 P3-2 intervals.** The trigger (SEARCH TC ≥ 7 % or CRASH ≥ 1.5 % at a density) is not met. The 95 % intervals
  are given anyway:

  | SEARCH | 170 bars | 205 bars |
  | --- | --- | --- |
  | TC | [1.22 %, 4.06 %] | [0.81 %, 3.33 %] |
  | CRASH | [0.00 %, 1.08 %] | [0.00 %, 1.09 %] |

- **Combined collision reading (D-2026-12-09-1, reported beside the A2 label, never replacing it).** Obstacle +
  target collisions are ≤ 10 % at each density for every policy.

  | Policy | 170 bars | 205 bars |
  | --- | --- | --- |
  | INITIAL | 2.15 % [1.08, 3.81] | 2.95 % [1.66, 4.81] |
  | CTRL | 3.13 % [1.80, 5.03] | 2.55 % [1.37, 4.33] |
  | SEARCH | 2.54 % [1.36, 4.30] | 1.96 % [0.95, 3.58] |

  - The split by what was hit is in the main table: obstacle = CRASH, target = TARGET_COLLISION, and OOB separately
    (0 everywhere).
  - This bench version does not record the obstacle class (pillar, wall, floor and so on) for a CRASH, so the
    obstacle column cannot be split further.
  - Under this reading the label would be the same, `NO_DETECTED_DIFFERENCE_DEV`: the success condition fails first.
  - Sanity check of the codes (`parity_check.log`): all 71 TC episodes end with `min_tdist` ≤ 0.298 m (bar 0.30 m).
    All 7 CRASH episodes have `min_clear` 0.164–0.179 m and `min_tdist` ≥ 1.97 m, so none of them is a target contact
    mislabelled as an obstacle hit.

## Findings

### F1. Integrity: PASS

Evidence: `STATE.json`, `LAUNCH_00.json`, `LAUNCH_00_DONE.json`, `*.kernel.json`, `launch_00.{before,after}.kernel.log`.

- **Events.** `completed` lists all 30 plan events in order: CTRL validation k24, CTRL k25–k36 with validations k30
  and k36, the same for SEARCH, then the final test.
  - `skipped` is empty. `stops` is CTRL null and SEARCH null.
  - Every update has `rollback: false` and `safety_stop: false`.
  - Cosmetic: the k36 update entries carry no `rotated` key, because the final state is not rotated.
- **Resume history.** There was one launch only: `LAUNCH_00.json`, `resume: false`, one boot id `4cef7f90…`. There is
  no `LAUNCH_00_ABORT.json` and no `LAUNCH_01*`.
  - The run took 23:51:28 → 06:23:34 KST, 6.54 h, against a plan estimate of 6.3 h and a hard bound of 9 h.
- **Source.** `LAUNCH_00.json` and `LAUNCH_00_DONE.json` record a clean source at `3906587ae9c2…`.
  - The driver's `checked()` raises `INVALID_SOURCE` at any event where `source_manifest()` or `source_state()`
    differs. It also runs at `closed`. The run ended normally, so the source manifest equalled the launch manifest at
    all 31 checks.
  - The plan, A1 and A2 at `3906587a` hash to the bound `3ae2fd58…662f`, `ecc50103…a341` and `570a258c…4f42`.
  - The copied initial state `initial_k24_state.pth` matches its recorded SHA-256. The final-test weights of INITIAL,
    CTRL and SEARCH match theirs. The SHA-256 of `final_test_RESULT.json` equals the one in `LAUNCH_00_DONE.json`
    (`02481809…`).
- **Kernel.**
  - All 31 `*.kernel.json` (30 events and `closed`) have count 0.
  - All 68 production cell records have `kernel_before` = `kernel_after` = 0.
  - `LAUNCH_00_DONE.json` has kernel_before 0 and kernel_after 0.
  - A grep of both launch kernel logs for `mce|machine check|hardware error` finds 0 lines. The journal covers the
    current boot from 12-07 16:38.
  - The only non-firewall kernel line during the run is a user-space `chrome` int3 trap at 02:39. It is not a
    hardware fault.
- **Watchdog peaks.** GPU 5,368 MB, RSS 12.4 GiB, minimum available RAM 9.06 GiB, minimum free disk 6.28 GB.
- **Run log** (`../run_20261208_235128.log`). The only warnings are `torch.load weights_only` FutureWarnings. There is
  no traceback and no INVALID token.

### F2. Parity P1 and P2: PASS (recomputed)

Evidence: `CTRL/validation_k24_CTRL_PARITY_P1.json`, `SEARCH/update_k25_SEARCH_PARITY_P2.json`,
`../review_results/parity_check.log`.

- **P1.** The four reference records under `vnext_watch_train_20261208/run_r2/W/validation_k24_W_{0..3}` hash to
  A1's bound values.
  - My own comparison of `per_env`, the scene, observation and critic digests, `native_episode_return`,
    `native_reward_terms` and `reward_diagnostics.per_env_{terms,return}` is equal in 4/4 cells.
  - The k24 validation reproduced the parent: 170 bars, 157 SUCCESS, 1 CRASH, 9 TC; 205 bars, 163 SUCCESS,
    1 CRASH, 10 TC.
- **P2.** The SEARCH and CTRL k25 collections are equal in `per_env` and in the scene, observation and critic
  digests.
  - The outcome counts are identical: 369 SUCCESS, 1 CRASH, 8 TC and 277 TIMEOUT of 655.

### F3. Scene identity across arms and policies: PASS (r2 P3-5)

Evidence: `recompute_train.json` (`train_scene_equal`, `validation.scene_equal_across_arms`), `recompute_final.json`
(`pairing`).

- **Training batches k25–k36.** The seed, the cell `scene_digest` and the per-episode `scene_digest` are equal
  between CTRL and SEARCH in 12/12.
- **Validations k30 and k36.** These are equal across arms in 4/4 cells each.
- **Final test.** The 8 cells and all 1,024 per-episode scene digests, gids and `prior_route_excluded` flags are equal
  across INITIAL, CTRL and SEARCH.
  - The 3 exclusions are (205 bars, seed 147002) offset 0 #37, offset 384 #56 and offset 384 #91. All three have
    outcome code −2 for every policy, so the exclusion does not depend on the policy.
  - Two of them have `route_failed` true; #91 has `route_failed` false but is still excluded. This is a
    bench-defined exclusion and is the same for all policies. It has no effect on the comparison.
- **Coordinator check.** `analyze_run.py` (`scene_identity`: 20 compared, 20 equal) agrees.

### F4. Decision recompute: PASS, label equals the driver's

Evidence: `recompute.log`, `recompute_final.json` (`driver_compare`).

- **Agreement with the driver.** My primary counts (n, a, b, only_a, only_b), its p, the per-density tests, the
  vs-INITIAL tests, the A1 relative tests and the per-policy, per-density outcome counts all equal `decision` in
  `final_test_RESULT.json` exactly.
- **Agreement with the coordinator.** `analyze_run.py` (`absolute_caps_recount`, `combined_collision_reading`) and
  `check_detect.py` (never-detected 176/195/195, disk nulls equal) agree with my numbers. They were checked, not
  relied on.
- **vs INITIAL (reported).**
  - CTRL 659 vs 630: only 121 vs 92, p 0.0548.
  - SEARCH 655 vs 630: only 123 vs 98, p 0.1062.
  - Neither final policy is significantly above k24 on the test, though both point upward.

### F5. Mechanism: the search term did not reduce never-detected episodes (reported, not decisive)

Evidence: `final_test_RESULT.json` `decision.mechanism`, recomputed in `recompute.log` and `det_check.log`.

- **Never-detected episodes.** SEARCH 195, CTRL 176 and INITIAL 195 of 1,021.
  - Paired SEARCH vs CTRL: SEARCH-only 88, CTRL-only 69, p 0.1506.
  - The point estimate goes against the hypothesis ("SEARCH has fewer never-detected timeouts"). SEARCH ends level
    with INITIAL.
- **Never-detected timeouts.** SEARCH 195, CTRL 175 and INITIAL 193.
- **Censored median time to first detection.** SEARCH 12.8 s, CTRL 13.7 s and INITIAL 13.3 s. The censored means
  are 24.4, 23.8 and 24.1 s.
- **First detections during the start-up SCAN.** About half of the first-detection times are identical across
  policies: 505–510 of 1,021 per pair. About 420 detections per policy happen at ≤ 8 s. That fits the start-up SCAN, which does not depend on the policy;
  the SCAN length was not checked here.
  - The search term can act only on the other half, which dilutes any effect.
  - The equality of SEARCH's and INITIAL's detected count (826) and median (7.6 s) is a coincidence on top of this
    shared SCAN mass. The per-episode times differ in 511 episodes, and the weights and outcomes differ.
- **Size of the term in training.** The per-episode search sum averaged 0.65–0.79, with a maximum of 3.34 and
  `at_cap` 0 in every update (cap 5).
  - That is about half the plan's estimate of ≈ 1.6, and small next to the ±10 terminal reward.

### F6. Validation vs test: the SEARCH validation lead did not carry over

Evidence: `STATE.json` `arms.*.history`, recomputed from the cell records in `recompute_train.json`.

| Validation (4 cells, 256 per density) | 170 bars SUCC / CRASH / TC / TIMEOUT | 205 bars SUCC / CRASH / TC / TIMEOUT |
| --- | --- | --- |
| CTRL k24 | 157 / 1 / 9 / 89 | 163 / 1 / 10 / 82 |
| CTRL k30 | 158 / 0 / 9 / 89 | 154 / 0 / 6 / 96 |
| CTRL k36 | 160 / 0 / 10 / 86 | 162 / 0 / 12 / 82 |
| SEARCH k30 | 167 / 0 / 6 / 83 | 165 / 0 / 10 / 81 |
| SEARCH k36 | 169 / 0 / 8 / 79 | 163 / 0 / 5 / 88 |

- At k36, SEARCH led CTRL on validation, 332 vs 322 of 512. On the fresh test seeds it is 655 vs 659.
- The validation cells are the same 4 cells at every k and were used for no selection, so this is noise at n = 512,
  not a selection bias.
- Validation outcomes other than SUCCESS, CRASH, TC and TIMEOUT are 0.

### F7. Training traces k25–k36

Evidence: `{CTRL,SEARCH}/update_kNN_*_UPDATE.json`, `recompute_train.json`.

| k | CTRL SUCCESS | CRASH | TC | KL | rollback | SEARCH SUCCESS | CRASH | TC | KL | rollback | search sum mean / max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k25 | 369/655 (56.3 %) | 1 | 8 | 0.0089 | no | 369/655 (56.3 %) | 1 | 8 | 0.0088 | no | 0.687 / 2.734 |
| k26 | 352/656 (53.7 %) | 0 | 11 | 0.0084 | no | 364/656 (55.5 %) | 3 | 11 | 0.0073 | no | 0.757 / 3.343 |
| k27 | 394/656 (60.1 %) | 1 | 12 | 0.0085 | no | 388/656 (59.1 %) | 3 | 13 | 0.0089 | no | 0.711 / 2.835 |
| k28 | 382/656 (58.2 %) | 1 | 9 | 0.0086 | no | 359/656 (54.7 %) | 1 | 14 | 0.0095 | no | 0.789 / 3.043 |
| k29 | 395/655 (60.3 %) | 1 | 16 | 0.0082 | no | 372/655 (56.8 %) | 0 | 19 | 0.0082 | no | 0.769 / 2.726 |
| k30 | 404/655 (61.7 %) | 4 | 11 | 0.0084 | no | 406/655 (62.0 %) | 2 | 16 | 0.0085 | no | 0.695 / 2.765 |
| k31 | 402/656 (61.3 %) | 0 | 11 | 0.0083 | no | 368/656 (56.1 %) | 3 | 15 | 0.0079 | no | 0.761 / 3.118 |
| k32 | 381/656 (58.1 %) | 0 | 21 | 0.0093 | no | 409/656 (62.3 %) | 1 | 13 | 0.0088 | no | 0.651 / 2.709 |
| k33 | 400/656 (61.0 %) | 0 | 14 | 0.0083 | no | 391/656 (59.6 %) | 1 | 13 | 0.0088 | no | 0.767 / 2.817 |
| k34 | 379/656 (57.8 %) | 2 | 9 | 0.0103 | no | 355/656 (54.1 %) | 1 | 19 | 0.0095 | no | 0.781 / 3.098 |
| k35 | 376/656 (57.3 %) | 1 | 15 | 0.0083 | no | 381/656 (58.1 %) | 0 | 19 | 0.0082 | no | 0.777 / 3.106 |
| k36 | 395/655 (60.3 %) | 0 | 15 | 0.0091 | no | 397/655 (60.6 %) | 1 | 17 | 0.0105 | no | 0.702 / 2.873 |

- KL is the final mean actor-row KL, against a rollback threshold of 0.04. Preupdate KL is 0 and the cutoff is null
  in every update.
- No batch came near the safety stop at ⌈0.10 n⌉ = 66. The maxima were CRASH 4 and TC 21.
- Every `reward_audit` verdict is PASS, and the SEARCH search sums lie in [0, 3.343], within [0, cap].
- Pooled over k25–k36:
  - CTRL: 4,629/7,868 SUCCESS (58.8 %), CRASH 11 (0.14 %), TC 152 (1.93 %).
  - SEARCH: 4,559/7,868 SUCCESS (57.9 %), CRASH 17 (0.22 %), TC 177 (2.25 %).
  - After k25 the batches come from each arm's own policy, so these are not paired comparisons.

## Limits

1. **DEV scope.** One training seed, one starting state, 12 updates per arm. A null result here is a DEV signal, not
   evidence that search shaping cannot help.
2. **Acceptances from review r2 P3-5** (`WORKLOG.md:3949` at `3906587a`):
   - B-6c: no hand-computed detection check during SCAN;
   - B-6d: no per-step reward audit on CUDA;
   - B-6e: the 6-term float32 replay runs on CUDA only.
3. **Obstacle class not recorded.** This bench version does not record which obstacle a CRASH hit, so the combined
   reading's obstacle column cannot be split further.
4. **Power.** The primary test has 222 discordant pairs. The relative safety test detects +3 pp at one density only
   with probability 0.51–0.70 (r2 P2-3). The caps bind only near 10 % TC or 2 % CRASH (A2 P2-1).
5. **Weak term and diluted effect.** The search sum is small (mean ≈ 0.7), and about half of the first detections are the
   same for every policy, which fits the start-up SCAN. A1 already noted that the term separates searching from spinning only weakly (SPIN
   earns about 85 % of POLICY's median).
6. **Not recorded** (A1): yaw rate and path length per episode, so "SEARCH rotates more without finding more" cannot be
   tested from these records.
7. **Open test gaps** (r2 P3-1 and A2 P3-1: surviving mutants M2/M3/M4/M15 and A13/A14/A17/A18). They are test-only
   and did not affect this run's decision path, which this review recomputed independently.
8. **Not reviewed line by line.** The coordinator's `analyze_run.py` and `check_detect.py` were not reviewed line by
   line. Their outputs were compared with this independent recompute and agree.
