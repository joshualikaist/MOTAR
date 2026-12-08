# Amendment A1 to the search-reward DEV plan (pre-data, 2026-12-08)

- **Amends:** [`PLAN_SEARCH_REWARD_2026-12-08.json`](PLAN_SEARCH_REWARD_2026-12-08.json) (SHA-256 `3ae2fd58…6f`), whose bytes
  are unchanged. The machine-readable amendment is [`PLAN_SEARCH_REWARD_A1_2026-12-08.json`](PLAN_SEARCH_REWARD_A1_2026-12-08.json).
  `tools/vnext_search_train.py` binds both SHA-256 values, merges the amended fields at load and records the
  amendment in `STATE.json`, `LAUNCH_xx.json` and `final_test_RESULT.json`.
- **Data before the amendment:** only CUDA smoke r1, at engineering scale (8 environments, 120 steps, smoke seeds
  149201–149499). No production event has run.
- **Why:** pre-launch review r1 ([`REVIEW_r1.md`](REVIEW_r1.md); Claude Opus 5.5, two independent reviewers, both
  GO_WITH_FIXES).
  - Reviewer A, finding 2 (P1): the plan's `SEARCH_BETTER_DEV` required SEARCH CRASH ≤ 2 % and TC ≤ 2 % at each
    density. The starting policy already fails that bar (k24 validation TC 9/256 = 3.5 % at 170 bars, 10/256 = 3.9 %
    at 205 bars), so a SEARCH success gain would almost surely be labelled `SEARCH_UNSAFE_DEV` whatever SEARCH's
    safety relative to CTRL.

## Changed: the safety condition of `SEARCH_BETTER_DEV`

The rest of the decision is unchanged: the primary comparison (1,024 pooled paired final-test episodes, exact
two-sided McNemar on success, p < 0.05), `SEARCH_WORSE_DEV` and `NO_DETECTED_DIFFERENCE_DEV`.

- **New condition (`relative_paired_mcnemar_v1`):** SEARCH is not less safe than CTRL.
  - At each density, and for CRASH and TARGET_COLLISION separately, SEARCH is less safe when SEARCH-only events >
    CTRL-only events with an exact two-sided McNemar p < 0.05 on the paired test episodes (prior-route exclusions
    removed).
  - The test is directional: fewer events than CTRL never count against SEARCH.
- **`SEARCH_UNSAFE_DEV`:** the success condition holds, but SEARCH is less safe at some density for some event.
- **Reported, never decisive:**
  - the absolute 2 % status per policy (INITIAL, CTRL, SEARCH): `SAFETY_OK` or `SAFETY_ABOVE_2PCT`;
  - per density and event, both arms' counts and rates, and the paired test.

## Bound by A1

- **P1 reference records.** The four k24 validation records that P1 compares with are bound by SHA-256
  (`d1f7f42e…`, `35181306…`, `1f43efdf…`, `31782fc1…`). They are checked before the comparison; a mismatch stops the
  run as `INVALID_PARITY`.

## Code changes made with this amendment (review r1)

| Finding | Change |
| --- | --- |
| A-1, B-1 (P1) | `episodes()` counts NaN (in memory) and `None` (on disk) as never detected. `detection_times()` ignores non-finite values. |
| A-2 (P1) | `decide()` implements the condition above and reports absolute and relative safety. |
| A-3 | The internal time limit is checked before an event starts. An event that ends after the limit is admitted. |
| A-4 | The k24 full state is copied into the run folder and SHA-checked at start, and both arms load the copy. |
| A-5 | An abort's verdict is the error's own `INVALID_*` token. Resume is refused after any `INVALID_*` abort. P3 failures raise `INVALID_PARITY`. An unreadable fault count gives `INVALID_HOST`, and an unreadable source state gives `INVALID_SOURCE`. |
| A-6 | Each launch records the kernel boot id. A launch in a different boot from the previous one is refused (`INVALID_HOST`). |
| A-7 | P1 reference hashes are bound, as above. |
| A-8 | The launch helper (outside the repository) takes the reviewed commit and refuses any other HEAD. |
| B-6 | New bench test: on every row, the search term equals min(k·max(mass, 0) if eligible else 0, cap − paid so far). Mass is positive on SCAN rows and on rows after a detection, where the term is 0. |

## Limits added (reviews A and B)

- **Searching versus spinning.** The term separates searching from spinning in place only weakly. In G0 the median
  never-detected eligible mass was SPIN 0.266, POLICY 0.311 and PLANNER 0.337 (`DESIGN_ANALYSIS.json`), so spinning
  earns about 85 % of the policy's median term. A null result, or a SEARCH policy that rotates more without finding
  more, is a property of this term, not evidence against search shaping in general.
- **Not recorded.** Yaw rate and path length per episode are not in this run's per-episode records. Adding them would
  change the `per_env` record that P1 compares. They are `NOT_RECORDED`; `min_tdist` (closest approach to the
  target) is recorded.
- **End of the start-up SCAN.** The next 1 + command-delay steps still view poses set by the SCAN rotation, and they
  are paid: 0.010–0.016 per episode.
- **Wall time.** SEARCH adds a per-step device-to-host sync (the finiteness check), so the two arms' wall times are
  not comparable.
- **Config records.** `simple_k_search` and `simple_search_cap` (5.0, 5.0) appear in every reward-config record,
  CTRL's included, where they are inert under `simple_v1`.
  - Records written before `567e2728` have 43 reward-config keys; newer ones have 45.
  - An exact config comparison against an older record therefore fails closed (for example `_check_continuation_cell`
    in `tools/vnext_success_replay.py` when continuing an old run).
  - This run's parity keys exclude config.
- **Coverage of P1 and P2.**
  - P1 covers the deterministic evaluation path at k24.
  - Scene identity across arms after k25 is checked after the run, by comparing `scene_digest` per (kind, k, cell).
- **Scope.** One training seed and one starting state: a DEV signal, not evidence.
