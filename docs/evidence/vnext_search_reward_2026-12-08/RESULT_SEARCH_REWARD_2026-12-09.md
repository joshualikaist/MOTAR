# Search-reward DEV run: result (2026-12-09)

Label **NO_DETECTED_DIFFERENCE_DEV** (plan `PLAN_SEARCH_REWARD_2026-12-08` with amendments A1 and A2).
Independent results review: **PASS_WITH_LIMITS** (one Opus 5.5 reviewer, fresh context; `REVIEW_r3.md`).
DEV result: it suggests the next step and is no gate claim.

## Question and run

Does a capped search reward paid before the first detection (`simple_search_v1`) help, compared with the same
training without it (`simple_v1`)? Both arms continue from the watch_v1 k24 state for 12 updates (k25–k36) on the
same scenes and seeds. The final test is 1,024 paired episodes on fresh seeds, 512 at each density (170 and 205
bars), with moving obstacles 2 as in training (see D-2026-12-09-4).

- Source `3906587a` (clean at every event); reviewed driver `tools/vnext_search_train.py` at `f3d9279e`.
- One launch, 2026-12-08 23:51 to 2026-12-09 06:23 KST (6.54 h), no resume, no rollback, no safety stop.
- Kernel fault count 0 before, during and after.
- Run folder (outside Git): `~/motar_tmp/vnext_search_reward_20261208/run/`.

## Final test (`final_test_RESULT.json`)

The driver's prior-route exclusion removes the same three episodes at 205 bars for every policy (one of them with
`route_failed` false; the comparison is unaffected), so n is 512 and 509. CONTACT, OOB, SAFE_MISS and FINAL_REACHED are 0 for every policy.

| Policy | Bars | n | Success | CRASH (obstacle) | TARGET_COLLISION | Timeout | Obstacle + target |
|---|---|---|---|---|---|---|---|
| k24 start | 170 | 512 | 303 (59.18 %) | 2 (0.39 %) | 9 (1.76 %) | 198 | 11 (2.15 %) |
| k24 start | 205 | 509 | 327 (64.24 %) | 1 (0.20 %) | 14 (2.75 %) | 167 | 15 (2.95 %) |
| CTRL k36 | 170 | 512 | 324 (63.28 %) | 1 (0.20 %) | 15 (2.93 %) | 172 | 16 (3.13 %) |
| CTRL k36 | 205 | 509 | 335 (65.82 %) | 1 (0.20 %) | 12 (2.36 %) | 161 | 13 (2.55 %) |
| SEARCH k36 | 170 | 512 | 320 (62.50 %) | 1 (0.20 %) | 12 (2.34 %) | 179 | 13 (2.54 %) |
| SEARCH k36 | 205 | 509 | 335 (65.82 %) | 1 (0.20 %) | 9 (1.77 %) | 164 | 10 (1.96 %) |

- Primary comparison, pooled paired: SEARCH 655 vs CTRL 659 of 1,021; SEARCH-only 109, CTRL-only 113; exact
  McNemar p = 0.840. Per density: 320 vs 324 (p = 0.779) and 335 vs 335 (p = 1.0).
- SEARCH did not have more successes than CTRL. SEARCH is within the user's caps (A2: CRASH ≤ 2 % and
  TARGET_COLLISION ≤ 10 % at each density); every policy reads SAFETY_OK. A1's relative test (reported only): SEARCH
  is not less safe at either density (TARGET_COLLISION SEARCH-only 8 vs CTRL-only 11 at each density, p = 0.648).
- Combined reading (D-2026-12-09-1, obstacle + target ≤ 10 % per density): every policy passes at both densities;
  the highest is 3.13 % (CTRL, 170 bars). It gives the same label. This bench version does not record which
  obstacle a CRASH hit.
- Against the k24 start: CTRL 659 vs 630 (p = 0.055), SEARCH 655 vs 630 (p = 0.106).

## Mechanism (reported, not decisive)

- Target never detected within 60 s: SEARCH 195, CTRL 176, k24 start 195 (SEARCH-only 88 vs CTRL-only 69,
  p = 0.151). The search reward did not reduce it.
- About half of the first-detection times are identical across policies and fall within the first 8 s, which fits
  the start-up scan; the search term could act only on the rest.
- The search term averaged 0.65–0.79 per training episode (cap 5, peak 3.34), about half the plan's estimate.
- SEARCH led on the k36 validation cells (332 vs 322 of 512); the fresh-seed test did not repeat it (655 vs 659).

## Limits

- DEV: one seed, one start state, 12 updates per arm. Power: 222 discordant pairs; a +3 pp difference at one
  density is detected with probability about 0.51–0.70 (review r2 P2-3).
- Acceptances B-6c, B-6d and B-6e of the pre-launch review (`WORKLOG.md`, 2026-12-08) apply.
- The obstacle class of a CRASH, the yaw rate and the path length are not recorded per episode in this bench version.
- Training and test scenes contain two moving obstacles (code default at the time); D-2026-12-09-4 removes them
  from new plans. Whether that changes these policies is measured in unit N1.

## Files

| File | sha256 | Note |
|---|---|---|
| `final_test_RESULT.json` | `02481809a12901400eb902d646473adc85da9fc334b0c8be03e9b828a19ca3bb` | driver's final-test record, copied unchanged |
| `REVIEW_r3.md` | `3c08bac215f7e3f72ccff8bad84ae4942d722ce4003ecfc12734c9a89cb33fc0` | results review, copied unchanged from `run/REVIEW_RESULTS.md` |
| run `LAUNCH_00_DONE.json` | `80662d9f80dd4d8ef83494f9ca00a78a23f6f0a4f035f4806d571985facbc3b1` | outside Git |
| run `STATE.json` | `cc883a5a5548ee661d2b96d8d42165c9ec16f4057a81615560741202c963c1f8` | outside Git |
| `analysis_final.json` (coordinator) | `694b98b1f5f79a3c670b26fa308fb390e7256f75c90413feb4910b5c5483fd60` | outside Git, run's parent folder |

Weights (outside Git): `run/final/CTRL_final_weights.pth` (sha256 `9d0197cb…e047af`),
`run/final/SEARCH_final_weights.pth` (sha256 `be35c7c7…49272`).
