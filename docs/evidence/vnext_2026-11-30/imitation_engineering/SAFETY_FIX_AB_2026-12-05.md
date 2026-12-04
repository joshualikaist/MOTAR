# Safety-filter fixes (a) brake model, (b) target escape — DEV GPU A/B, 2026-12-05

**DEV, descriptive. Not qualification, no GO, not a judgement run.** User approval 2026-12-05 ("권장대로", via the
coordinator) for two opt-in fixes of `SAFETY_DIAG_2026-12-04.md` and a GPU A/B. Plan committed before the runs:
`PLAN_SAFETY_FIX_AB_2026-12-05.md` (its better/worse rule gives the verdicts below). Machine record:
`SAFETY_FIX_AB_2026-12-05.json`. Reviews: `REVIEW_SAFETY_FIX_r1_2026-12-05.md`, `REVIEW_SAFETY_FIX_r2_2026-12-05.md`.
Usage: USAGE_UNKNOWN. Branch `vnext/safety-filter` from vnext/dev d9c593b3 (local only, not merged, not pushed).
Raw runs, captures, scripts and `SHA256SUMS` in `~/motar_tmp/vnext_safety_filter_20261205/` (bound in the JSON).

## Verdicts (plan rule, pooled 512 episodes per arm)

| fix | verdict | why |
|---|---|---|
| (a) `brake_model="first_order"` alone | **MIXED** | obstacle CRASH 3 → 0, O1 no longer crashes (both teacher arms), SUCCESS 346 → 368; but TARGET_COLLISION 3 → 6 breaks the "≤ +2" cost limit |
| (b) `target_escape_priority` alone | **SUPPORTED** | TARGET_COLLISION 3 → 1, T1 and T2 no longer collide; CRASH 3 → 3; SUCCESS 346 → 340 (−1.2 pp, inside −3 pp) |
| (a)+(b) | **SUPPORTED** | CRASH 3 → 0, TARGET_COLLISION 3 → 1, SUCCESS 346 → 368 (+4.3 pp) |

Known-bad control: the OFF arm reproduced O1 as CRASH and T1 as TARGET_COLLISION in both teacher arms, and T2 as
TARGET_COLLISION in the CPU N = 8 run, so the A/B can see the diagnosed failures. Counts are small (a few events per
512 episodes); success CIs overlap (Wilson 95 %: OFF 0.634–0.715, A and AB 0.678–0.756, B 0.622–0.704).

### Pooled (8 cells per arm)

| arm | n | success | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS | contact flag | NO_FEASIBLE s | NF s / ep | target-escape steps | FINAL exits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OFF | 512 | 346 (67.6 %) | 3 (0.6 %) | 3 (0.6 %) | 0 (0.0 %) | 160 (31.2 %) | 0 (0.0 %) | 3 | 1201.4 | 2.35 | 0 | 262 |
| A | 512 | 368 (71.9 %) | 0 (0.0 %) | 6 (1.2 %) | 0 (0.0 %) | 138 (27.0 %) | 0 (0.0 %) | 6 | 888.7 | 1.74 | 0 | 222 |
| B | 512 | 340 (66.4 %) | 3 (0.6 %) | 1 (0.2 %) | 0 (0.0 %) | 168 (32.8 %) | 0 (0.0 %) | 2 | 1221.4 | 2.39 | 165 | 266 |
| AB | 512 | 368 (71.9 %) | 0 (0.0 %) | 1 (0.2 %) | 0 (0.0 %) | 143 (27.9 %) | 0 (0.0 %) | 3 | 886.3 | 1.73 | 216 | 227 |

SUCCESS Wilson 95 %: OFF [0.6341, 0.7149]; A [0.6783, 0.756]; B [0.6221, 0.7036]; AB [0.6783, 0.756]

### 20 bars (4 cells per arm)

| arm | n | success | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS | contact flag | NO_FEASIBLE s | NF s / ep | target-escape steps | FINAL exits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OFF | 256 | 205 (80.1 %) | 1 (0.4 %) | 1 (0.4 %) | 0 (0.0 %) | 49 (19.1 %) | 0 (0.0 %) | 1 | 265.5 | 1.04 | 0 | 70 |
| A | 256 | 207 (80.9 %) | 0 (0.0 %) | 1 (0.4 %) | 0 (0.0 %) | 48 (18.8 %) | 0 (0.0 %) | 1 | 219.9 | 0.86 | 0 | 62 |
| B | 256 | 205 (80.1 %) | 1 (0.4 %) | 1 (0.4 %) | 0 (0.0 %) | 49 (19.1 %) | 0 (0.0 %) | 1 | 262.3 | 1.02 | 13 | 73 |
| AB | 256 | 206 (80.5 %) | 0 (0.0 %) | 1 (0.4 %) | 0 (0.0 %) | 49 (19.1 %) | 0 (0.0 %) | 1 | 215.8 | 0.84 | 19 | 63 |

### 205 bars (4 cells per arm)

| arm | n | success | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS | contact flag | NO_FEASIBLE s | NF s / ep | target-escape steps | FINAL exits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OFF | 256 | 141 (55.1 %) | 2 (0.8 %) | 2 (0.8 %) | 0 (0.0 %) | 111 (43.4 %) | 0 (0.0 %) | 2 | 935.9 | 3.66 | 0 | 192 |
| A | 256 | 161 (62.9 %) | 0 (0.0 %) | 5 (2.0 %) | 0 (0.0 %) | 90 (35.2 %) | 0 (0.0 %) | 5 | 668.8 | 2.61 | 0 | 160 |
| B | 256 | 135 (52.7 %) | 2 (0.8 %) | 0 (0.0 %) | 0 (0.0 %) | 119 (46.5 %) | 0 (0.0 %) | 1 | 959.1 | 3.75 | 152 | 193 |
| AB | 256 | 162 (63.3 %) | 0 (0.0 %) | 0 (0.0 %) | 0 (0.0 %) | 94 (36.7 %) | 0 (0.0 %) | 2 | 670.5 | 2.62 | 197 | 164 |

FINAL exits = transitions out of FINAL (the teacher's FINAL abort and hand-offs). RECOVER steps are not counted for the
teacher (it is not a planner-like requester in bench); NOT_RECORDED.

### Per cell

| cell | OFF | A | B | AB |
|---|---|---|---|---|
| 205/s102/gt_search | S 43 / C 1 / TC 0 / SM 0 / TO 20 · NF 4.68 s | S 45 / C 0 / TC 2 / SM 0 / TO 17 · NF 3.40 s | S 42 / C 1 / TC 0 / SM 0 / TO 21 · NF 4.55 s | S 48 / C 0 / TC 0 / SM 0 / TO 16 · NF 3.29 s |
| 205/s102/normal | S 31 / C 1 / TC 0 / SM 0 / TO 32 · NF 2.68 s | S 35 / C 0 / TC 1 / SM 0 / TO 28 · NF 1.86 s | S 30 / C 1 / TC 0 / SM 0 / TO 33 · NF 2.54 s | S 36 / C 0 / TC 0 / SM 0 / TO 28 · NF 1.89 s |
| 205/s103/gt_search | S 39 / C 0 / TC 1 / SM 0 / TO 24 · NF 4.46 s | S 50 / C 0 / TC 2 / SM 0 / TO 12 · NF 3.17 s | S 38 / C 0 / TC 0 / SM 0 / TO 26 · NF 4.83 s | S 49 / C 0 / TC 0 / SM 0 / TO 15 · NF 3.26 s |
| 205/s103/normal | S 28 / C 0 / TC 1 / SM 0 / TO 35 · NF 2.81 s | S 31 / C 0 / TC 0 / SM 0 / TO 33 · NF 2.02 s | S 25 / C 0 / TC 0 / SM 0 / TO 39 · NF 3.07 s | S 29 / C 0 / TC 0 / SM 0 / TO 35 · NF 2.03 s |
| 20/s102/gt_search | S 60 / C 0 / TC 0 / SM 0 / TO 4 · NF 1.20 s | S 60 / C 0 / TC 0 / SM 0 / TO 4 · NF 1.00 s | S 60 / C 0 / TC 0 / SM 0 / TO 4 · NF 1.18 s | S 60 / C 0 / TC 0 / SM 0 / TO 4 · NF 0.99 s |
| 20/s102/normal | S 40 / C 0 / TC 0 / SM 0 / TO 24 · NF 1.20 s | S 42 / C 0 / TC 0 / SM 0 / TO 22 · NF 0.73 s | S 40 / C 0 / TC 0 / SM 0 / TO 24 · NF 1.17 s | S 42 / C 0 / TC 0 / SM 0 / TO 22 · NF 0.73 s |
| 20/s103/gt_search | S 62 / C 1 / TC 0 / SM 0 / TO 1 · NF 1.05 s | S 62 / C 0 / TC 0 / SM 0 / TO 2 · NF 0.98 s | S 62 / C 1 / TC 0 / SM 0 / TO 1 · NF 1.06 s | S 62 / C 0 / TC 0 / SM 0 / TO 2 · NF 0.95 s |
| 20/s103/normal | S 43 / C 0 / TC 1 / SM 0 / TO 20 · NF 0.70 s | S 43 / C 0 / TC 1 / SM 0 / TO 20 · NF 0.72 s | S 43 / C 0 / TC 1 / SM 0 / TO 20 · NF 0.69 s | S 42 / C 0 / TC 1 / SM 0 / TO 21 · NF 0.70 s |

### Outcome changes vs OFF in the same cell (per env; scene-paired, not route-paired)

| cell / arm | static scene identical | routes identical to earlier end | transitions |
|---|---|---|---|
| 20/s102/gt_search/A | True | 51 / 64 | success->timeout 2, timeout->success 2 |
| 20/s102/gt_search/AB | True | 51 / 64 | success->timeout 2, timeout->success 2 |
| 20/s102/gt_search/B | True | 64 / 64 | none |
| 20/s102/normal/A | True | 39 / 64 | success->timeout 1, timeout->success 3 |
| 20/s102/normal/AB | True | 39 / 64 | success->timeout 1, timeout->success 3 |
| 20/s102/normal/B | True | 64 / 64 | none |
| 20/s103/gt_search/A | True | 59 / 64 | crash->success 1, success->timeout 1 |
| 20/s103/gt_search/AB | True | 60 / 64 | crash->success 1, success->timeout 1 |
| 20/s103/gt_search/B | True | 64 / 64 | none |
| 20/s103/normal/A | True | 44 / 64 | none |
| 20/s103/normal/AB | True | 43 / 64 | success->timeout 1 |
| 20/s103/normal/B | True | 64 / 64 | none |
| 205/s102/gt_search/A | True | 59 / 64 | crash->success 1, success->target_collision 1, success->timeout 9, timeout->success 11, timeout->target_collision 1 |
| 205/s102/gt_search/AB | True | 58 / 64 | crash->success 1, success->timeout 9, timeout->success 13 |
| 205/s102/gt_search/B | True | 58 / 64 | success->timeout 1 |
| 205/s102/normal/A | True | 49 / 64 | crash->success 1, success->timeout 6, timeout->success 9, timeout->target_collision 1 |
| 205/s102/normal/AB | True | 49 / 64 | crash->success 1, success->timeout 6, timeout->success 10 |
| 205/s102/normal/B | True | 64 / 64 | success->timeout 2, timeout->success 1 |
| 205/s103/gt_search/A | True | 51 / 64 | success->timeout 4, target_collision->success 1, timeout->success 14, timeout->target_collision 2 |
| 205/s103/gt_search/AB | True | 51 / 64 | success->timeout 3, target_collision->success 1, timeout->success 12 |
| 205/s103/gt_search/B | True | 50 / 64 | success->timeout 2, target_collision->timeout 1, timeout->success 1 |
| 205/s103/normal/A | True | 40 / 64 | success->timeout 3, target_collision->success 1, timeout->success 5 |
| 205/s103/normal/AB | True | 41 / 64 | success->timeout 5, target_collision->success 1, timeout->success 5 |
| 205/s103/normal/B | True | 46 / 64 | success->timeout 3, target_collision->timeout 1 |

### Named scenes

| scene / teacher arm / filter arm | outcome | t_end s | NO_FEASIBLE steps | target-escape steps | min clearance m |
|---|---|---|---|---|---|
| O1/gt_search/A | success | 47.3 | 38 | 0 | 0.3394 |
| O1/gt_search/AB | success | 47.2 | 84 | 1 | 0.3394 |
| O1/gt_search/B | crash | 22.3 | 57 | 0 | 0.1771 |
| O1/gt_search/OFF | crash | 22.3 | 57 | 0 | 0.1771 |
| O1/normal/A | success | 57.5 | 89 | 0 | 0.3451 |
| O1/normal/AB | success | 47.7 | 84 | 1 | 0.3451 |
| O1/normal/B | crash | 22.3 | 57 | 0 | 0.1771 |
| O1/normal/OFF | crash | 22.3 | 57 | 0 | 0.1771 |
| O2/gt_search/A | success | 50.8 | 16 | 0 | 0.4099 |
| O2/gt_search/AB | success | 50.8 | 16 | 0 | 0.4099 |
| O2/gt_search/B | timeout | 60.0 | 60 | 0 | 0.1839 |
| O2/gt_search/OFF | timeout | 60.0 | 60 | 0 | 0.1839 |
| O2/normal/A | timeout | 60.0 | 26 | 0 | 0.4079 |
| O2/normal/AB | timeout | 60.0 | 26 | 0 | 0.4079 |
| O2/normal/B | timeout | 60.0 | 92 | 0 | 0.3076 |
| O2/normal/OFF | timeout | 60.0 | 92 | 0 | 0.3076 |
| T1/gt_search/A | success | 24.8 | 49 | 0 | 0.5661 |
| T1/gt_search/AB | success | 21.4 | 83 | 2 | 0.5867 |
| T1/gt_search/B | timeout | 60.0 | 212 | 5 | 0.3056 |
| T1/gt_search/OFF | target_collision | 11.0 | 64 | 0 | 1.4147 |
| T1/normal/A | success | 24.8 | 49 | 0 | 0.5661 |
| T1/normal/AB | success | 21.4 | 83 | 2 | 0.5867 |
| T1/normal/B | timeout | 60.0 | 212 | 5 | 0.3056 |
| T1/normal/OFF | target_collision | 11.0 | 64 | 0 | 1.4147 |
| T2/cpu8_300steps/A | timeout | 30.0 | 92 | 0 | 0.4319 |
| T2/cpu8_300steps/AB | timeout | 30.0 | 60 | 7 | 0.866 |
| T2/cpu8_300steps/B | timeout | 30.0 | 81 | 10 | 0.4476 |
| T2/cpu8_300steps/OFF | target_collision | 15.9 | 36 | 0 | 1.0275 |

`min clearance` is the episode's smallest exact distance from the vehicle centre to an obstacle surface (crash below
0.18 m).

## What happened at the named scenes

- **O1** (205 bars, s102, env 10): OFF and B crash at 22.3 s, unchanged (B has no threat there). A and AB: SUCCESS in
  both teacher arms (47–58 s), minimum clearance 0.34–0.35 m instead of 0.177 m.
- **O2** (205 bars, s103, env 5): in this config it does not crash in any arm (it crashed only under the lost-final
  1.0 s variant of the diagnosis). In `gt_search` OFF/B reach 0.184 m of a bar and time out; A/AB keep 0.41 m and succeed.
- **T1** (205 bars, s103, env 10): OFF collides at 11.0 s (both arms). B: 5 target-escape steps, no collision, then a
  60 s TIMEOUT (it spent 21 s in NO_FEASIBLE; min obstacle clearance 0.306 m). A: SUCCESS at 24.8 s (its trajectory
  changes before the freeze). AB: SUCCESS at 21.4 s with 2 escape steps.
- **T2** (CPU N = 8, 205 bars, s102, env 5; 300-step runs): OFF collides at 15.9 s; A, B and AB all reach the 30 s
  run end without contact (B 10, AB 7 escape steps).
- **New target collisions under A alone** (5 at 205 bars: s102 gt_search env 39 and 43, s102 normal env 0, s103 gt_search
  env 30 and 60): all by the target, the drone hovering in OBSERVE/FINAL with NO_FEASIBLE for the last steps — the T1
  mechanism in scenes A's changed trajectories reach. In AB none of the five collides (3 SUCCESS, 2 TIMEOUT; 4–20
  escape steps each), which is why (a) alone is MIXED and (a)+(b) SUPPORTED.
- **Remaining failures in AB**: one TARGET_COLLISION (20 bars, s103 normal, env 25), present in every arm: the T4
  crossing case of the diagnosis (target unseen outside the field of view, collision by own motion); no deployable
  information exists, so neither fix applies.
- The other OFF obstacle CRASH (20 bars, s103 gt_search, env 5, 25.6 s, 0.178 m) is also removed by A/AB.

## Code (motar_vnext/safety_filter.py; both default OFF)

- (a) `FilterConfig.brake_model` "const" | "first_order", `tau_v_max_s` 0.35, `plant_a_max_mps2` 6.0; `_fo_step`
  (exact first-order step, constant-acceleration branch when saturated) used in `rollout_points` and
  `_rollout_inflight` for every response segment (in-flight commands, candidate, brake). Latency budget unchanged.
- (b) `FilterConfig.target_escape_priority` and four parameters; `target_escape_admission` (threat: keep-out active,
  target's own approach speed > 0.2 m/s, brake rollout within 0.52 m + 2σ of the constant-velocity prediction inside
  2.5 s; admission: ≤ 1.0 m/s, standard and 0.5 s escape-hold rollouts clear of SOFT around OCCUPIED, minimum
  separation on the escape-hold rollout ≥ braking's + 0.05 m); `_apply_r6` adds a 32-candidate ring (16 × 0.5 / 1.0
  m/s) admissible only through this rule; `r6_select` lets an admitted escape replace a brake selection only (review r1
  P1-1), largest separation first; reason ESCAPE; detail keys only when the flag is on.
- **Target-state source (rule kept).** F reads only `FilterInputs`. In deployment (`pipeline.command` without a teacher
  mask) the target state is the measured track. The privileged teacher's own F receives the GT target shifted into the
  estimate frame (OBSERVE/FINAL, confirmed) — unchanged by this unit. This A/B ran the teacher, so (b) was measured on
  the teacher's GT-derived target state; under track noise it is NOT_TESTED.

## Verification before the A/B

- `tests/test_vnext_safety_fixes.py` (11 tests): OFF equals the base commit's filter (loaded from git) on 72 cases
  incl. in-flight/arc rollouts, R4/R5 and the keep-out, with a positive control that each fix changes the digest;
  (a) model reach ≥ `bench.dynamics_step` along the current velocity and non-reversing candidates over τ 0.15–0.35,
  delay 1–2 (the const model falls ≥ 5 cm short at τ 0.35); O1-like decision change (> 50 candidates, plant enters
  SOFT/HARD); (b) frozen-vs-escape in OBSERVE and FINAL, receding/inactive target unchanged, a threat never displaces a
  feasible candidate, observed bar still vetoes (the 1.0 m/s candidate into it reaches HARD and is not admitted), no
  ground-truth field (poisoned oracle fields change nothing; positive control R6_ORACLE trips the poison).
- Snapshot replays of real states captured at d9c593b3 (JSON `verification.snapshot_replay`): OFF identical on all 8;
  at O1 21.3 s const accepted the brake (51 feasible), first_order rejects it (49 candidates change); at T1 9.0/10.5 s
  and T2 13–15.5 s OFF is NO_FEASIBLE and B selects a 1.0 m/s escape (8–55 admitted).
- Run-level OFF identity: applied command, position, velocity, filtered command and reason byte-identical to the
  base-commit captures (CUDA N = 64 s103 100 steps; CPU N = 8 s102 170 steps). Smoke of every arm on CUDA and of AB on CPU.
- Review (Claude Opus 5.5 subagent): r1 FAIL (P1-1 fixed in cdbf1812), r2 PASS_WITH_FINDINGS, no P1/P2 open.

## Limits

- DEV, one N = 64 layout per seed and density, two seeds; a few events per arm; no test statistic.
- Scene-paired but not route-paired: `GTRouteTarget` shares one numpy RNG across envs, so a route can change when
  another env ends at a different step. B kept all routes identical in 5 of 8 cells; A/AB changed 4–25 routes per cell
  (table above), so per-env transitions are descriptive only.
- (a): a per-direction bound, not a 2-D path bound (≈ 9 cm on turning candidates); along a reversing candidate a fast
  plant gets up to ≈ 7 cm further; with a 1-step delay the model can fall short 3–9 cm (≈ 0.2 m for a 2 m/s reversal) —
  all shared with the const model (review r1 P2-1/P2-2). Real-vehicle response remains UNKNOWN.
- (b): nothing is checked inside the unknown space it enters (≈ 0.55 m of travel at 1.0 m/s, τ 0.35); escapes were
  measured on the teacher's GT target state; P3-A (an escape may replace a brake chosen while a normal candidate
  existed) kept and documented.
- The 4 CPU T2 runs overlapped the last GPU runs on disjoint cores (simulated-time outcomes; no wall-clock metric).
- Mechanism of A's lower NO_FEASIBLE time and higher success: NOT_TESTED (observed only).

## Next

User decision: adopt (a)+(b) as teacher defaults (a behaviour change of the teacher, so new cohorts would not compare
with earlier ones), or run a confirmatory preregistered A/B on more seeds first; (b) on the student/track path is
untested. No push, no merge.
