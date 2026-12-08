# Amendment A2 to the search-reward DEV plan (pre-data, 2026-12-08)

- **Amends:** the plan [`PLAN_SEARCH_REWARD_2026-12-08.json`](PLAN_SEARCH_REWARD_2026-12-08.json) (SHA-256
  `3ae2fd58…662f`) as amended by [`PLAN_SEARCH_REWARD_A1_2026-12-08.json`](PLAN_SEARCH_REWARD_A1_2026-12-08.json)
  (`ecc50103…a341`). The bytes of both are unchanged. The machine-readable amendment is
  [`PLAN_SEARCH_REWARD_A2_2026-12-08.json`](PLAN_SEARCH_REWARD_A2_2026-12-08.json).
  - A1's Markdown abbreviates the plan hash as `3ae2fd58…6f`. The full value, in both JSON files and the driver,
    ends `…662f`.
  - `tools/vnext_search_train.py` binds all three SHA-256 values and merges A1, then A2, at load.
  - It records both amendments in `STATE.json`, `LAUNCH_xx.json` and `final_test_RESULT.json`.
- **Data before the amendment:** only the CUDA smoke runs r1 (at `567e2728`) and r2 (at `641bdb06`), both at
  engineering scale (8 environments, 120 steps, smoke seeds 149201–149499). No production event has run. The caps
  are the user's value (TARGET_COLLISION) and the plan's value (CRASH); no run outcome informed them.

## Why: a user rule change (D-2026-12-08-3)

- **What prompted it.** The agent reported that the k24 policy's target-collision rate (about 3.5–3.9 %) already
  exceeds the 2 % bar, and that this experiment does not fix it.
- **The user's reply** (Korean, translated): "The collisions are fine. It can't be helped; that seems to be a limit.
  Let's raise it to 10 % and think from there. That is the real last line (this is a rule change)." The original is
  in the JSON and in [`DECISIONS.md`](../../DECISIONS.md) (D-2026-12-08-3).
- **Reading, stated to the user for correction.**
  - The TARGET_COLLISION bar (centre distance ≤ 0.30 m) rises from 2 % to 10 %. It is a hard upper limit.
  - The obstacle CRASH bar is unchanged, because the message concerned target collisions only.
- **Effect on A1.** A1 replaced the plan's absolute 2 % condition with a test relative to CTRL for one reason: the
  starting policy already failed the 2 % TC bar (review r1, finding A-2). Under the 10 % bar the starting policy is
  within both caps.
  - Source: k24 validation, the four P1 reference records that A1 binds.
  - 170 bars: CRASH 1/256, TC 9/256 = 3.5 %. 205 bars: CRASH 1/256, TC 10/256 = 3.9 %.
  - A2 therefore restores the plan's absolute form with the user's TC value, and keeps A1's relative test as a
    report.

## Changed: the safety condition of `SEARCH_BETTER_DEV`

The rest of the decision is unchanged: the primary comparison (1,024 pooled paired final-test episodes, exact
two-sided McNemar on success, p < 0.05), `SEARCH_WORSE_DEV` and `NO_DETECTED_DIFFERENCE_DEV`.

- **New condition (`absolute_caps_v2`).** At each density, SEARCH's final-test rates must be within both caps:
  - CRASH ≤ 2 % (the plan's bar, unchanged);
  - TARGET_COLLISION ≤ 10 % (D-2026-12-08-3).
  - The rates are counted over SEARCH's test episodes with prior-route exclusions removed. A rate equal to its cap
    passes.
- **`SEARCH_UNSAFE_DEV`:** the success condition holds, but at some density SEARCH's CRASH rate is above 2 % or its
  TARGET_COLLISION rate is above 10 %.
- **Reported, never decisive:**
  - per policy (INITIAL, CTRL, SEARCH): `SAFETY_OK` or `SAFETY_ABOVE_CAP`, with the rates and the within-cap flags per
    density. Only SEARCH's status enters a label.
  - A1's relative test (`relative_paired_mcnemar_v1`, alpha 0.05), with `decisive: false`. Per density, for CRASH and
    for TC, it reports both arms' counts and rates, the SEARCH − CTRL difference, the paired exact McNemar and
    `search_less_safe`.

## Unchanged

- Everything else in the plan and in A1: question, arms, rewards, initial state, seeds, scenes, schedule, PPO,
  resources, smoke block, the parity checks P1–P3, the P1 reference hashes A1 binds, the mechanism metrics, and A1's
  limits and code changes.
- The training-batch safety stop: a batch with CRASH or TC ≥ 10 % still stops that arm before its update.

## Code changes made with this amendment

| Function | Change |
| --- | --- |
| `decide()` | The decisive safety condition is `absolute_caps_v2` on SEARCH. Per policy it reports `SAFETY_OK` or `SAFETY_ABOVE_CAP`, with per-density rates and within-cap flags. A1's relative test is reported (`search_less_safe_than_ctrl`, `relative_safety`) and enters no label. Policies whose test densities differ are refused. |
| `canonical_plan()` | Binds A1 and A2 by SHA-256 and checks that each amends exactly the plan and the amendments before it. Checks that each restates every decision field an earlier amendment set, so no A1 wording survives the merge. Merges them in order, takes the P1 reference hashes from A1, and records both as `plan['amendments']`. |
| `check_plan()` | The decision rule must be `absolute_caps_v2` with caps CRASH 0.02 and TARGET_COLLISION 0.10 (`SAFETY_CAPS`). The reported relative rule must be `relative_paired_mcnemar_v1`, with `decisive: false` and 0 < alpha < 1. |

## Limits added

- **The cap is absolute.** SEARCH can be labelled `SEARCH_BETTER_DEV` with more target collisions than CTRL, as long
  as its rate stays within 10 % at each density. `relative_safety` (reported) shows such a case, and is read with the
  label.
- **Recorded bars stay.** Committed plans, preregistrations and results keep the bars they recorded.
  D-2026-12-08-3 applies to this run through A2, and to plans written after it.
- **Timing.** A2 was written after the engineering-scale smoke runs r1 and r2. Their outcomes did not inform the caps.
