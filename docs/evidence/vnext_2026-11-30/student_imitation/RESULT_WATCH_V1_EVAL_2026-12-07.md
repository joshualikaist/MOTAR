# RESULT: watch_v1 success rule and latch switch, DEV evaluation, 2026-12-07

Verdict **COMPLETE_DEV** (label DEV, descriptive; no gate, no training). Plan: [`PLAN_WATCH_V1_EVAL_2026-12-07.md`](PLAN_WATCH_V1_EVAL_2026-12-07.md). Machine record: [`RESULT_WATCH_V1_EVAL_2026-12-07.json`](RESULT_WATCH_V1_EVAL_2026-12-07.json) (every number below is copied from it by code). Source `92c71712`, run `/home/fair/motar_tmp/vnext_watch_v1_20261207/run_r1`, kernel fault count 0 -> 0, R0 REPRODUCED.

## Outcomes per condition and density (512 episodes per density before route exclusions)

| condition | bars | n | success (%) | crash (%) | TC (%) | OOB | timeout | SAFE_MISS | contact ep. (%) | interv. share % | latch step % | SCAN step % | median t to success s | min dist <= 1 m % | ep. with a watch step |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (i) S_follow_latch | 170 | 512 | 13 (2.5) | 0 (0.0) | 4 (0.8) | 0 | 469 | 26 | 5 (1.0) | 17.1 | 3.3 | 6.6 | 46.3 | 51.0 | NOT_RECORDED |
| (i) S_follow_latch | 205 | 511 | 14 (2.7) | 2 (0.4) | 10 (2.0) | 0 | 461 | 24 | 14 (2.7) | 19.5 | 3.9 | 6.7 | 37.9 | 51.5 | NOT_RECORDED |
| (i) S_follow_latch | pooled | 1023 | 27 (2.6) | 2 (0.2) | 14 (1.4) | 0 | 930 | 50 | 19 (1.9) | 18.3 | 3.6 | 6.7 | 42.4 | 51.2 | NOT_RECORDED |
| (ii) S_watch_latch | 170 | 512 | 207 (40.4) | 0 (0.0) | 3 (0.6) | 0 | 302 | 0 | 4 (0.8) | 15.8 | 1.0 | 7.6 | 35.7 | 51.0 | 236 |
| (ii) S_watch_latch | 205 | 511 | 197 (38.6) | 2 (0.4) | 9 (1.8) | 0 | 303 | 0 | 12 (2.3) | 17.4 | 0.7 | 7.8 | 35.6 | 51.5 | 236 |
| (ii) S_watch_latch | pooled | 1023 | 404 (39.5) | 2 (0.2) | 12 (1.2) | 0 | 605 | 0 | 16 (1.6) | 16.6 | 0.8 | 7.7 | 35.7 | 51.2 | 472 |
| (iii) S_watch_nolatch | 170 | 512 | 208 (40.6) | 0 (0.0) | 3 (0.6) | 0 | 301 | 0 | 4 (0.8) | 15.6 | 0.0 | 7.6 | 35.9 | 51.0 | 238 |
| (iii) S_watch_nolatch | 205 | 511 | 202 (39.5) | 2 (0.4) | 9 (1.8) | 0 | 298 | 0 | 12 (2.3) | 17.1 | 0.0 | 7.8 | 34.4 | 51.7 | 237 |
| (iii) S_watch_nolatch | pooled | 1023 | 410 (40.1) | 2 (0.2) | 12 (1.2) | 0 | 599 | 0 | 16 (1.6) | 16.4 | 0.0 | 7.7 | 35.5 | 51.3 | 475 |
| T old T_follow | 170 | 512 | 254 (49.6) | 0 (0.0) | 0 (0.0) | 0 | 258 | 0 | 2 (0.4) | 11.3 | 1.9 | 8.1 | 33.2 | 62.3 | NOT_RECORDED |
| T old T_follow | 205 | 511 | 240 (47.0) | 1 (0.2) | 1 (0.2) | 0 | 269 | 0 | 1 (0.2) | 12.6 | 1.8 | 8.0 | 33.7 | 58.5 | NOT_RECORDED |
| T old T_follow | pooled | 1023 | 494 (48.3) | 1 (0.1) | 1 (0.1) | 0 | 527 | 0 | 3 (0.3) | 12.0 | 1.8 | 8.0 | 33.5 | 60.4 | NOT_RECORDED |
| T watch T_watch | 170 | 512 | 295 (57.6) | 0 (0.0) | 0 (0.0) | 0 | 217 | 0 | 2 (0.4) | 11.0 | 0.0 | 8.9 | 27.2 | 62.3 | 305 |
| T watch T_watch | 205 | 511 | 286 (56.0) | 1 (0.2) | 1 (0.2) | 0 | 223 | 0 | 1 (0.2) | 12.5 | 0.0 | 8.8 | 29.2 | 58.5 | 291 |
| T watch T_watch | pooled | 1023 | 581 (56.8) | 1 (0.1) | 1 (0.1) | 0 | 440 | 0 | 3 (0.3) | 11.8 | 0.0 | 8.8 | 28.1 | 60.4 | 596 |

## Watch steps (watch_v1 conditions; pooled over both densities)

| condition | hist 0 / 1-3 / 4-6 / 7-9 / 10 | median | ever sighted % | lost frame (corner only) | lost occlusion (corner ray only) | lost distance (<= 1 m) | lost unsafe | band & safe steps |
|---|---|---|---|---|---|---|---|---|
| S_watch_latch | 551 / 23 / 32 / 13 / 404 | 0 | 100.0 | 425 (189) | 0 (0) | 211736 (8283) | 0 | 4771 |
| S_watch_nolatch | 548 / 21 / 25 / 19 / 410 | 0 | 100.0 | 431 (192) | 0 (0) | 210511 (8660) | 0 | 4849 |
| T_watch | 427 / 5 / 6 / 4 / 581 | 10 | 99.9 | 154 (45) | 0 (0) | 154556 (5430) | 0 | 6039 |

## Paired success (same episodes; descriptive exact McNemar p)

| pair (a vs b) | bars | both | a only | b only | neither | b - a pp | p |
|---|---|---|---|---|---|---|---|
| S_follow_latch_vs_S_watch_latch | 170 | 13 | 0 | 194 | 305 | +37.9 | 7.97e-59 |
| S_follow_latch_vs_S_watch_latch | 205 | 14 | 0 | 183 | 314 | +35.8 | 1.63e-55 |
| S_follow_latch_vs_S_watch_latch | pooled | 27 | 0 | 377 | 619 | +36.9 | 6.5e-114 |
| S_follow_latch_vs_S_watch_nolatch | 170 | 13 | 0 | 195 | 304 | +38.1 | 3.98e-59 |
| S_follow_latch_vs_S_watch_nolatch | 205 | 14 | 0 | 188 | 309 | +36.8 | 5.1e-57 |
| S_follow_latch_vs_S_watch_nolatch | pooled | 27 | 0 | 383 | 613 | +37.4 | 1.02e-115 |
| S_watch_latch_vs_S_watch_nolatch | 170 | 205 | 2 | 3 | 302 | +0.2 | 1 |
| S_watch_latch_vs_S_watch_nolatch | 205 | 194 | 3 | 8 | 306 | +1.0 | 0.227 |
| S_watch_latch_vs_S_watch_nolatch | pooled | 399 | 5 | 11 | 608 | +0.6 | 0.21 |
| S_watch_latch_vs_T_watch | 170 | 164 | 43 | 131 | 174 | +17.2 | 1.54e-11 |
| S_watch_latch_vs_T_watch | 205 | 156 | 41 | 130 | 184 | +17.4 | 5.54e-12 |
| S_watch_latch_vs_T_watch | pooled | 320 | 84 | 261 | 358 | +17.3 | 2.99e-22 |
| T_follow_vs_T_watch | 170 | 254 | 0 | 41 | 217 | +8.0 | 9.09e-13 |
| T_follow_vs_T_watch | 205 | 240 | 0 | 46 | 225 | +9.0 | 2.84e-14 |
| T_follow_vs_T_watch | pooled | 494 | 0 | 87 | 442 | +8.5 | 1.29e-26 |

Student success patterns over (i) S_follow_latch / (ii) S_watch_latch / (iii) S_watch_nolatch (S = success):

| bars | --- | --S | -S- | -SS | S-- | S-S | SS- | SSS |
|---|---|---|---|---|---|---|---|---|
| 170 | 302 | 3 | 2 | 192 | 0 | 0 | 0 | 13 |
| 205 | 306 | 8 | 3 | 180 | 0 | 0 | 0 | 14 |
| pooled | 608 | 11 | 5 | 372 | 0 | 0 | 0 | 27 |

## Findings (DEV, descriptive)

- R0: the follow / latch-ON / legacy path of this source replayed the recorded reward-contrast cell exactly on CUDA (outcomes, end times, returns, observation digest): REPRODUCED.
- Student, follow rule (i): 27 / 1023 success (2.6 %), SAFE_MISS 50, TC 14, crash 2. Under watch_v1 with the latch ON (ii): 404 (39.5 %); latch OFF (iii): 410 (40.1 %). Paired (i) -> (ii): 377 episodes gain, 0 lose.
- Latch OFF vs ON under watch_v1: 11 vs 5 only-in-one-condition successes (exact McNemar p 0.21); the latch engaged in 156 of 1023 episodes (latch step share 0.8 %) because watch_v1 usually succeeds before it latches; 47 episodes differ in outcome or end time; crash and TC counts are equal (2 / 12).
- Teacher T: follow 494 (48.3 %), watch_v1 581 (56.8 %); the student under watch_v1 reaches 320 / 581 of T's watch_v1 successes (both), T-only 261, student-only 84.
- Where student watch steps are lost (ii, in-band safe steps 4771 = watching 4346 + lost to frame 425, of which corner-only 189); occlusion-lost steps 0 (corner-ray-only 0) in every condition, so the corner-ray LOS choice did not change any outcome here; 68 episodes had 1-9 watch steps (near misses); distance-lost steps at 0.8-1.0 m: 8283 in 517 episodes.
- simple_v1 on real episodes (ii): terms sum to the total in every cell (reward_diagnostics check); the target is 'sighted' (fully in frame, clear line of sight, any range) in all but 0 episodes, median first sight at step 34, so first_sight is almost a constant and approach starts at long range: the per-episode approach sum spans -21.8 .. 26.0 (median 6.8), larger than the +-10 terminals and partly driven by the moving target; 33 non-success episodes return more than the lowest success (different starts; from the same start success always ranks higher by construction).
- FOV strictness (geometry only): at 0.40 m a 0.191 m target facing the camera may be off-axis by 7.0 deg (0.048 m) and 0.116 m above / 0.060 m below; the widest 0.222 m target only 3.5 deg (0.024 m); at 0.80 m 20.0 deg (0.274 m).

Limits: DEV, one checkpoint, one seed pair; the teacher has no latch-OFF condition; the judged body box is the target's bounding box; no training was started.
