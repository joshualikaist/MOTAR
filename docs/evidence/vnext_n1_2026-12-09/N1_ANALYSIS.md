# N1 analysis (DEV, descriptive)

Run: `/home/fair/motar_tmp/vnext_n1_20261209/run`

## Success by T (pooled, % [exact 95 % CI], n)

| Arm | 60 s | 75 s | 90 s | 120 s |
|---|---|---|---|---|
| CTRL_60_M2 | 62.9 [58.5, 67.1] n=512 | - | - | - |
| SEARCH_60_M2 | 64.8 [60.5, 69.0] n=512 | - | - | - |
| CTRL_60 | 65.2 [60.9, 69.4] n=512 | - | - | - |
| CTRL_120 | 65.2 [60.9, 69.4] n=512 | 72.3 [68.2, 76.1] n=512 | 78.9 [75.1, 82.4] n=512 | 85.7 [82.4, 88.7] n=512 |
| SEARCH_120 | 64.6 [60.3, 68.8] n=512 | 70.7 [66.6, 74.6] n=512 | 76.8 [72.9, 80.4] n=512 | 85.4 [82.0, 88.3] n=512 |
| CTRL_120_F12 | 59.8 [55.4, 64.0] n=512 | 68.0 [63.7, 72.0] n=512 | 75.8 [71.8, 79.4] n=512 | 83.2 [79.7, 86.3] n=512 |
| SEARCH_120_F12 | 61.9 [57.6, 66.1] n=512 | 69.3 [65.1, 73.3] n=512 | 75.6 [71.6, 79.2] n=512 | 84.0 [80.5, 87.1] n=512 |
| K24_120 | 63.5 [59.1, 67.7] n=512 | 72.9 [68.8, 76.7] n=512 | 76.6 [72.6, 80.2] n=512 | 84.8 [81.4, 87.8] n=512 |

## Collision (CRASH + TARGET_COLLISION) at each arm's horizon, bar 10 %

| Arm | Density | Combined % [95 % CI] | Crash | TC | Crash classes | Above bar |
|---|---|---|---|---|---|---|
| CTRL_60_M2 | 170 | 3.9 [1.9, 7.1] | 0 | 10 | {} | no |
| CTRL_60_M2 | 205 | 4.7 [2.4, 8.0] | 0 | 12 | {} | no |
| CTRL_60_M2 | pooled | 4.3 [2.7, 6.4] | 0 | 22 | {} | no |
| SEARCH_60_M2 | 170 | 3.1 [1.4, 6.1] | 0 | 8 | {} | no |
| SEARCH_60_M2 | 205 | 2.0 [0.6, 4.5] | 0 | 5 | {} | no |
| SEARCH_60_M2 | pooled | 2.5 [1.4, 4.3] | 0 | 13 | {} | no |
| CTRL_60 | 170 | 3.1 [1.4, 6.1] | 0 | 8 | {} | no |
| CTRL_60 | 205 | 5.1 [2.7, 8.5] | 0 | 13 | {} | no |
| CTRL_60 | pooled | 4.1 [2.6, 6.2] | 0 | 21 | {} | no |
| CTRL_120 | 170 | 3.1 [1.4, 6.1] | 0 | 8 | {} | no |
| CTRL_120 | 205 | 5.9 [3.3, 9.5] | 0 | 15 | {} | no |
| CTRL_120 | pooled | 4.5 [2.9, 6.7] | 0 | 23 | {} | no |
| SEARCH_120 | 170 | 3.9 [1.9, 7.1] | 0 | 10 | {} | no |
| SEARCH_120 | 205 | 3.5 [1.6, 6.6] | 0 | 9 | {} | no |
| SEARCH_120 | pooled | 3.7 [2.2, 5.7] | 0 | 19 | {} | no |
| CTRL_120_F12 | 170 | 2.0 [0.6, 4.5] | 0 | 5 | {} | no |
| CTRL_120_F12 | 205 | 3.9 [1.9, 7.1] | 1 | 9 | {"pillar": 1} | no |
| CTRL_120_F12 | pooled | 2.9 [1.6, 4.8] | 1 | 14 | {"pillar": 1} | no |
| SEARCH_120_F12 | 170 | 1.6 [0.4, 4.0] | 0 | 4 | {} | no |
| SEARCH_120_F12 | 205 | 2.3 [0.9, 5.0] | 0 | 6 | {} | no |
| SEARCH_120_F12 | pooled | 2.0 [0.9, 3.6] | 0 | 10 | {} | no |
| K24_120 | 170 | 4.3 [2.2, 7.6] | 0 | 11 | {} | no |
| K24_120 | 205 | 4.3 [2.2, 7.6] | 0 | 11 | {} | no |
| K24_120 | pooled | 4.3 [2.7, 6.4] | 0 | 22 | {} | no |

## First sighting (Kaplan-Meier, pooled) and path

| Arm | Median s | Sighted by 60 s % | Sighted by 120 s % | Path mean m | Mean speed m/s |
|---|---|---|---|---|---|
| CTRL_60_M2 | 16.4 | 80.4 | - | 27.8 | 0.77 |
| SEARCH_60_M2 | 15.2 | 80.1 | - | 29.2 | 0.80 |
| CTRL_60 | 15.3 | 81.8 | - | 27.5 | 0.76 |
| CTRL_120 | 15.3 | 82.0 | 94.1 | 36.1 | 0.78 |
| SEARCH_120 | 15.9 | 79.1 | 93.9 | 39.3 | 0.82 |
| CTRL_120_F12 | 17.6 | 78.1 | 92.2 | 49.3 | 0.92 |
| SEARCH_120_F12 | 17.0 | 77.0 | 92.9 | 49.9 | 0.94 |
| K24_120 | 14.1 | 82.7 | 94.2 | 38.9 | 0.79 |

## Paired comparisons (pooled, exact McNemar)

| Comparison | T s | Success a/b (only a, only b) p | Collision a/b (only a, only b) p |
|---|---|---|---|
| CTRL_60_vs_CTRL_60_M2 | 60 | 334/322 (41, 29) 0.188 | 21/22 (3, 4) 1 |
| CTRL_120_F12_vs_CTRL_120 | 60 | 306/334 (56, 84) 0.0222 | 13/21 (5, 13) 0.0963 |
| CTRL_120_F12_vs_CTRL_120 | 75 | 348/370 (60, 82) 0.0777 | 14/21 (6, 13) 0.167 |
| CTRL_120_F12_vs_CTRL_120 | 90 | 388/404 (54, 70) 0.178 | 15/22 (7, 14) 0.189 |
| CTRL_120_F12_vs_CTRL_120 | 120 | 426/439 (35, 48) 0.187 | 15/23 (7, 15) 0.134 |
| SEARCH_120_F12_vs_SEARCH_120 | 60 | 317/331 (73, 87) 0.304 | 8/15 (3, 10) 0.0923 |
| SEARCH_120_F12_vs_SEARCH_120 | 75 | 355/362 (69, 76) 0.618 | 10/16 (5, 11) 0.21 |
| SEARCH_120_F12_vs_SEARCH_120 | 90 | 387/393 (65, 71) 0.668 | 10/18 (5, 13) 0.0963 |
| SEARCH_120_F12_vs_SEARCH_120 | 120 | 430/437 (47, 54) 0.551 | 10/19 (5, 14) 0.0636 |
| SEARCH_60_M2_vs_CTRL_60_M2 | 60 | 332/322 (64, 54) 0.407 | 13/22 (9, 18) 0.122 |
| SEARCH_120_vs_CTRL_120 | 60 | 331/334 (62, 65) 0.859 | 15/21 (9, 15) 0.307 |
| SEARCH_120_vs_CTRL_120 | 75 | 362/370 (56, 64) 0.523 | 16/21 (10, 15) 0.424 |
| SEARCH_120_vs_CTRL_120 | 90 | 393/404 (50, 61) 0.343 | 18/22 (12, 16) 0.572 |
| SEARCH_120_vs_CTRL_120 | 120 | 437/439 (41, 43) 0.913 | 19/23 (13, 17) 0.585 |
| SEARCH_120_F12_vs_CTRL_120_F12 | 60 | 317/306 (82, 71) 0.419 | 8/13 (6, 11) 0.332 |
| SEARCH_120_F12_vs_CTRL_120_F12 | 75 | 355/348 (76, 69) 0.618 | 10/14 (8, 12) 0.503 |
| SEARCH_120_F12_vs_CTRL_120_F12 | 90 | 387/388 (66, 67) 1 | 10/15 (8, 13) 0.383 |
| SEARCH_120_F12_vs_CTRL_120_F12 | 120 | 430/426 (61, 57) 0.783 | 10/15 (8, 13) 0.383 |

## Moving obstacles off (a) vs on (b), per density

Difference a - b in pp with the Newcombe hybrid score interval for a paired difference (Newcombe 1998, method 10), 95 %; exact McNemar p two-sided / one-sided for a worse.

| Comparison | Routes | T s | Density | n | Measure | a | b | Diff [CI] | only a, only b | p | p worse |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 170 | 256 | success | 168 | 160 | 3.1 [-0.8, 7.0] | 17, 9 | 0.169 | 0.962 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 170 | 256 | collision | 8 | 10 | -0.8 [-3.0, 1.1] | 1, 3 | 0.625 | 0.938 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 170 | 256 | collision_without_moving_obstacle | 8 | 10 | -0.8 [-3.0, 1.1] | 1, 3 | 0.625 | 0.938 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 205 | 256 | success | 166 | 162 | 1.6 [-3.5, 6.6] | 24, 20 | 0.652 | 0.774 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 205 | 256 | collision | 13 | 12 | 0.4 [-1.4, 2.3] | 2, 1 | 1 | 0.5 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | 205 | 256 | collision_without_moving_obstacle | 13 | 12 | 0.4 [-1.4, 2.3] | 2, 1 | 1 | 0.5 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | pooled | 512 | success | 334 | 322 | 2.3 [-0.9, 5.5] | 41, 29 | 0.188 | 0.94 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | pooled | 512 | collision | 21 | 22 | -0.2 [-1.4, 1.0] | 3, 4 | 1 | 0.773 |
| CTRL_60_vs_CTRL_60_M2 | equal | 60 | pooled | 512 | collision_without_moving_obstacle | 21 | 22 | -0.2 [-1.4, 1.0] | 3, 4 | 1 | 0.773 |

## Target route pairing (60 s prefix digests against CTRL_120)

- all arms EQUAL

## Prefix check (60 s arm vs the first 60 s of the 120 s arm)

- CTRL_60_vs_CTRL_120: EQUAL (outcome-by-60 differences 0 of 512; telemetry cells {"0": {"alive": true, "mode": true, "detected": true, "command_requested": true, "command_applied": true, "obs_sha256": true, "outcome": true}, "1": {"alive": true, "mode": true, "detected": true, "command_requested": true, "command_applied": true, "obs_sha256": true, "outcome": true}, "2": {"alive": true, "mode": true, "detected": true, "command_requested": true, "command_applied": true, "obs_sha256": true, "outcome": true}, "3": {"alive": true, "mode": true, "detected": true, "command_requested": true, "command_applied": true, "obs_sha256": true, "outcome": true}})

## Search speed (alive SEARCH / RE_SEARCH steps)

- CTRL_60_M2: requested 0.74 m/s, applied 0.72 m/s (119978 steps)
- SEARCH_60_M2: requested 0.78 m/s, applied 0.75 m/s (120922 steps)
- CTRL_60: requested 0.73 m/s, applied 0.71 m/s (117594 steps)
- CTRL_120: requested 0.73 m/s, applied 0.70 m/s (155623 steps)
- SEARCH_120: requested 0.78 m/s, applied 0.75 m/s (166063 steps)
- CTRL_120_F12: requested 1.22 m/s, applied 1.12 m/s (179382 steps)
- SEARCH_120_F12: requested 1.24 m/s, applied 1.12 m/s (178282 steps)
- K24_120: requested 0.73 m/s, applied 0.71 m/s (156375 steps)

## Reading (plan rules, descriptive)

- CTRL: gain 60->120 s 20.5 pp; TRAIN_EPISODE_120S; SPEED_NO_DETECTED_EFFECT
- SEARCH: gain 60->120 s 20.7 pp; TRAIN_EPISODE_120S; SPEED_NO_DETECTED_EFFECT
- K24: gain 60->120 s 21.3 pp; TRAIN_EPISODE_120S; None
- CTRL_60_vs_CTRL_60_M2 at 60 s: NO_DEGRADATION_DETECTED

DEV, descriptive; one run, 512 validation episodes; a label suggests the next training setting, it decides nothing
