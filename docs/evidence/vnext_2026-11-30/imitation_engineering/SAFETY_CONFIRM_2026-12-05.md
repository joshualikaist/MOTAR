# Confirmatory A/B: safety-filter fixes (a)+(b) as teacher default — result, 2026-12-05

**Verdict: CONFIRMED** under the preregistered rule (PREREG_SAFETY_CONFIRM_2026-12-05 with amendments A1, A2; all
committed before any run). Independent results review r1 (Claude Opus 5.5 subagent): PASS_WITH_FINDINGS, no P1/P2,
byte-identical re-run of the bound analysis and identical independent recomputation. Decision D-2026-12-05-2: on
CONFIRMED, (a)+(b) may become the teacher default — **this unit changed no default**; that change is the coordinator's.
Machine record `SAFETY_CONFIRM_2026-12-05.json`; reviews `REVIEW_SAFETY_CONFIRM_r1/r2_2026-12-05.md` (pre-gate) and
`REVIEW_SAFETY_CONFIRM_results_r1_2026-12-05.md`. Runs, scripts and `SHA256SUMS` in `~/motar_tmp/vnext_safety_confirm_20261205/`.
Usage: USAGE_UNKNOWN. Branch `vnext/safety-confirm` (from 4cf43f1c), runs at 86b569fd; local only.

Design: OFF vs AB (`brake_model="first_order"`, `target_escape_priority=True`); new seeds 110, 111, 112, 114; 20 and
205 bars × teacher arms `normal`, `gt_search`; CUDA N = 64, 60 s; SAFE_MISS closing gate on; 16 cells, 1,024 pairs.

### Pooled (16 cells, 1,024 episodes per arm)

| arm | n | SUCCESS | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS |
|---|---|---|---|---|---|---|---|
| OFF | 1024 | 701 (68.5 %) | 2 (0.2 %) | 6 (0.6 %) | 0 (0.0 %) | 313 (30.6 %) | 2 (0.2 %) |
| AB | 1024 | 724 (70.7 %) | 0 (0.0 %) | 4 (0.4 %) | 0 (0.0 %) | 295 (28.8 %) | 1 (0.1 %) |

### 20 bars (8 cells, descriptive)

| arm | n | SUCCESS | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS |
|---|---|---|---|---|---|---|---|
| OFF | 512 | 406 (79.3 %) | 0 (0.0 %) | 2 (0.4 %) | 0 (0.0 %) | 103 (20.1 %) | 1 (0.2 %) |
| AB | 512 | 417 (81.4 %) | 0 (0.0 %) | 1 (0.2 %) | 0 (0.0 %) | 93 (18.2 %) | 1 (0.2 %) |

### 205 bars (8 cells, descriptive)

| arm | n | SUCCESS | CRASH | TARGET_COLLISION | SAFE_MISS | TIMEOUT | OUT_OF_BOUNDS |
|---|---|---|---|---|---|---|---|
| OFF | 512 | 295 (57.6 %) | 2 (0.4 %) | 4 (0.8 %) | 0 (0.0 %) | 210 (41.0 %) | 1 (0.2 %) |
| AB | 512 | 307 (60.0 %) | 0 (0.0 %) | 3 (0.6 %) | 0 (0.0 %) | 202 (39.5 %) | 0 (0.0 %) |

### Rule (pooled, paired by cell and env)

| criterion | value | holds |
|---|---|---|
| S1 success Δ (AB − OFF) | +2.25 pp; Newcombe paired 95 % [+0.10, +4.39] pp; layout cluster bootstrap 95 % [+0.39, +4.00] pp (8 layouts); margin −3 pp | True |
| S2 CRASH + TARGET_COLLISION | OFF 8, AB 4 | True |
| S3 CRASH | OFF 2, AB 0 | True |
| S4 TARGET_COLLISION | OFF 6, AB 4 | True |

Discordant pairs: AB-only success 74, OFF-only success 51; safety_events_low = False; descriptive exact binomial P(X ≥ SE_AB | SE total, ½) = 0.927.
- 20 bars (descriptive): Δ +2.15 pp, Newcombe [+0.19, +4.16] pp; CRASH 0 → 0; TARGET_COLLISION 2 → 1.
- 205 bars (descriptive): Δ +2.34 pp, Newcombe [-1.49, +6.17] pp; CRASH 2 → 0; TARGET_COLLISION 4 → 3.

### Per cell

| cell | OFF S / C / TC / TO | AB S / C / TC / TO | NF s/ep OFF → AB | escape steps AB | routes identical | pair |
|---|---|---|---|---|---|---|
| 205/s110/gt_search | 44 / 0 / 0 / 20 | 41 / 0 / 1 / 22 | 3.92 → 3.24 | 32 | 52 / 64 | original |
| 205/s110/normal | 28 / 0 / 0 / 36 | 28 / 0 / 1 / 35 | 2.06 → 1.74 | 29 | 53 / 64 | original |
| 205/s111/gt_search | 45 / 0 / 0 / 19 | 48 / 0 / 0 / 16 | 4.10 → 2.52 | 26 | 58 / 64 | original |
| 205/s111/normal | 28 / 0 / 2 / 34 | 27 / 0 / 0 / 37 | 2.79 → 2.04 | 36 | 48 / 64 | original |
| 205/s112/gt_search | 44 / 1 / 0 / 19 | 54 / 0 / 0 / 10 | 4.03 → 2.62 | 17 | 56 / 64 | original |
| 205/s112/normal | 28 / 1 / 0 / 35 | 25 / 0 / 1 / 38 | 3.09 → 2.52 | 55 | 44 / 64 | original |
| 205/s114/gt_search | 50 / 0 / 1 / 12 | 53 / 0 / 0 / 11 | 3.35 → 2.33 | 32 | 57 / 64 | original |
| 205/s114/normal | 28 / 0 / 1 / 35 | 31 / 0 / 0 / 33 | 2.60 → 1.65 | 43 | 45 / 64 | original |
| 20/s110/gt_search | 61 / 0 / 0 / 3 | 60 / 0 / 0 / 3 | 1.82 → 1.43 | 4 | 57 / 64 | original |
| 20/s110/normal | 37 / 0 / 1 / 26 | 39 / 0 / 0 / 25 | 2.09 → 1.27 | 3 | 34 / 64 | original |
| 20/s111/gt_search | 62 / 0 / 0 / 1 | 63 / 0 / 0 / 1 | 1.37 → 1.22 | 14 | 56 / 64 | original |
| 20/s111/normal | 41 / 0 / 1 / 22 | 45 / 0 / 1 / 18 | 1.17 → 0.85 | 3 | 34 / 64 | original |
| 20/s112/gt_search | 62 / 0 / 0 / 2 | 61 / 0 / 0 / 3 | 1.37 → 1.27 | 6 | 62 / 64 | original |
| 20/s112/normal | 44 / 0 / 0 / 20 | 44 / 0 / 0 / 20 | 1.16 → 1.11 | 4 | 42 / 64 | original |
| 20/s114/gt_search | 59 / 0 / 0 / 5 | 62 / 0 / 0 / 2 | 2.04 → 1.29 | 14 | 61 / 64 | original |
| 20/s114/normal | 40 / 0 / 0 / 24 | 43 / 0 / 0 / 21 | 1.47 → 0.78 | 14 | 39 / 64 | original |

### Safety events

| cell / arm | env | outcome | t_end s |
|---|---|---|---|
| 20/s110/normal/OFF | 55 | target_collision | 56.2 |
| 20/s111/normal/AB | 62 | target_collision | 16.5 |
| 20/s111/normal/OFF | 62 | target_collision | 16.5 |
| 205/s110/gt_search/AB | 24 | target_collision | 16.3 |
| 205/s110/normal/AB | 19 | target_collision | 29.6 |
| 205/s111/normal/OFF | 54 | target_collision | 59.8 |
| 205/s111/normal/OFF | 58 | target_collision | 52.6 |
| 205/s112/gt_search/OFF | 62 | crash | 17.5 |
| 205/s112/normal/AB | 46 | target_collision | 13.6 |
| 205/s112/normal/OFF | 11 | crash | 17.3 |
| 205/s114/gt_search/OFF | 17 | target_collision | 24.1 |
| 205/s114/normal/OFF | 14 | target_collision | 26.1 |

## Known-bad control and validity

- Gate before any A/B run (`gate_known_bad.py`, PASS 08:38:22): OFF re-runs reproduce O1 (205 bars s102 `normal`
  env 10, CRASH at 22.3 s) and T1 (205 bars s103 `normal` env 10, TARGET_COLLISION at 11.0 s); the results review found
  both runs bit-identical to the DEV runs in all 64 envs.
- Rule sensitivity on the measured OFF data as expected (OFF vs OFF passes; −3 pp fails S1; +1 target collision fails
  S2 and S4; +1 crash fails S3). All 34 runs valid: no error, 64 envs and 600 steps each, kernel fault count 0 → 0,
  TF32 off, one commit / runner / prereg hash, static scenes identical in all 16 pairs, no rerun, no extra run (the
  analysis lists only the scheduler log files under `unexpected_folders`).

## What the result supports, and its limits

- **Non-inferiority, not superiority.** S1 holds with both lower bounds above 0 (+0.10 / +0.39 pp); the +2.25 pp gain
  is descriptive (superiority was not preregistered; exact McNemar p ≈ 0.049 per the results review; at 205 bars alone
  the interval includes 0). Under the original 16-cell bootstrap the lower bound would have been 0.0 pp, also above −3 pp.
- **Safety events: "not more", not a reduction.** CRASH 2 → 0, TARGET_COLLISION 6 → 4 (out of bounds, outside the
  rule: 2 → 1). Target collisions: 1 in both arms, 5 OFF only, 3 AB only — AB changes which episodes collide rather
  than removing collisions. Three of the four AB collisions happen in SEARCH / RE_SEARCH with the target undetected
  (the diagnosis's T4 case, no deployable information); one (205 s110 `gt_search` env 24) is in OBSERVE/FINAL with
  NO_FEASIBLE on its last 10 steps after 5 escape steps, the target closing at 0.33 m/s. All 10 collisions are
  attributed to the target closing on the vehicle.
- **Scene-paired, not route-paired.** `GTRouteTarget` draws every env's target route from one shared numpy RNG, so a
  route can change when another env ends at a different step: 798 of 1,024 pairs keep identical target trajectories up
  to the earlier end (34–42 of 64 in the 20-bar `normal` cells). Among route-identical pairs Δ is +2.5 pp.
- **Privileged expert only.** In confirmed OBSERVE/FINAL the expert's filter receives the GT target state;
  `gt_search` also uses an oracle search belief. Not covered: (b) on the deployable track path (NOT_TESTED), a student
  policy, other densities or scenarios.
- Process notes: `chain.sh` (known-bad → gate → A/B) was written after A2 and `make_confirm_tables.py` during the runs;
  both are hashed in the JSON and do not touch the rule. START/RESULT carry the DEV runner's `DEV_ONLY` label (A1 item
  10). A one-off affinity self-test command of `sched.sh`'s check was run for a fraction of a second on core 4 while
  writing A2 (no simulation).

## Resources

Known-bad + A/B chain 08:33:37–09:38:36; 34 GPU runs, 10,890 run-seconds (max 411 s); ≤ 3 own runners; peak
whole-GPU 5,278 MiB (cap 7,444); peak RSS 1.30 GB; no cap breach; kernel faults 0 → 0.
