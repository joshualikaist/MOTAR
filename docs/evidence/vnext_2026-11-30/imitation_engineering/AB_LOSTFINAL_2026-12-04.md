# A/B `lost_final_s` 0.3 vs 1.0 at 205 bars — 2026-12-04

DEV, descriptive, unpaired. Not a gate and not reviewed. Usage: USAGE_UNKNOWN.

- **Machine record:** `AB_LOSTFINAL_2026-12-04.json`, built by `make_record_ab.py` with no hand-typed numbers.
- **Where everything else is:** run plan `RUN_PLAN_AB.md` (written before launch), scripts, the launcher log
  `ab.jsonl` and `SHA256SUMS_AB` are in `~/motar_tmp/vnext_final_diag_20261204/`.
- **Branch:** `vnext/final-diag`, local only.
- **Follows:** `FINAL_DIAG_2026-12-04.md`, which found that most NOT_CLOSE episodes were FINAL aborts after occlusions
  of more than 0.3 s.

## Setup

- **Override.** The runner `diag_runner_v2.py` reads an opt-in `lost_final_s` from PLAN.json and applies it with
  `dataclasses.replace(PlannerConfig)`. It then asserts that the ModeMachine actually uses the value.
  - When the field is absent, the code default 0.3 applies.
  - No motar_vnext source changed.
- **Default path.** On CPU (N = 8, seed 102, 300 steps) the default reproduced the native probe P1 exactly: all 75
  arrays matched (PASS).
- **Seed-102 controls reused.** They are the FINAL_DIAG R1 runs, whose config is identical:
  - every source hash is equal (30 files);
  - the PLAN.json fields differ only in commit (a64fc0b4 vs 7e6b85a8, docs only), runner, scope and `lost_final_s`.
- **Runs.** 205 bars, CUDA, N = 64, logging ON, TF32 off, kernel faults 0 → 0. New runs:
  - seed 102: `lost_final_s` 1.0;
  - seed 103: 0.3 and 1.0.
  Seed 103 is a different scene set.
- **One aborted attempt.** The first seed-103 control run (normal arm) was killed by capwatch at about step 400. The
  whole-GPU memory, which includes other agents' jobs, reached 7,479 MiB against the 7,444 MiB cap. That attempt is
  kept and not analysed. It was rerun once (`ab/lf03b`), rc 0.

## Results (64 episodes per cell; success with Wilson 95 % CI)

| Seed | Arm | lost_final_s | Success | Funnel acq → FINAL → hold → success | NOT_CLOSE (post-acq) | FINAL aborts / FINAL episode | FINAL episodes with ≥ 1 abort | SAFE_MISS | Crash | TARGET_COLLISION / contact |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 102 | normal | 0.3 | 28 [0.32, 0.56] | 46 → 43 → 30 → 28 | 13 | 1.00 | 22/43 | 3 | 1 | 0 / 0 |
| 102 | normal | 1.0 | 28 [0.32, 0.56] | 46 → 43 → 29 → 28 | 14 | 0.51 | 15/43 | 3 | 1 | 0 / 0 |
| 102 | gt_search | 0.3 | 42 [0.53, 0.76] | 64 → 60 → 45 → 42 | 15 | 1.05 | 36/60 | 1 | 1 | 0 / 0 |
| 102 | gt_search | 1.0 | 40 [0.50, 0.73] | 64 → 60 → 43 → 40 | 17 | 0.58 | 24/60 | 2 | 1 | 0 / 0 |
| 103 | normal | 0.3 | 25 [0.28, 0.51] | 44 → 40 → 27 → 25 | 12 | 0.78 | 19/40 | 3 | 0 | 1 / 1 |
| 103 | normal | 1.0 | 21 [0.23, 0.45] | 44 → 40 → 21 → 21 | 17 | 0.45 | 14/40 | 2 | 0 | 1 / 1 |
| 103 | gt_search | 0.3 | 35 [0.43, 0.66] | 64 → 61 → 38 → 35 | 21 | 0.87 | 36/61 | 4 | 0 | 1 / 1 |
| 103 | gt_search | 1.0 | 39 [0.49, 0.72] | 64 → 61 → 43 → 39 | 14 | 0.49 | 26/61 | 3 | 1 | 1 / 1 |

**Pooled over both seeds (128 episodes per cell, unpaired):**

| Arm | Success, 0.3 | Success, 1.0 | NOT_CLOSE, 0.3 → 1.0 | FINAL aborts, 0.3 → 1.0 |
| --- | --- | --- | --- | --- |
| normal | 53 [0.33, 0.50] | 49 [0.30, 0.47] | 25 → 31 | 74 → 40 |
| gt_search | 77 [0.52, 0.68] | 79 [0.53, 0.70] | 36 → 31 | 116 → 65 |

- **Aborts.** The 1.0 s window roughly halves the FINAL aborts, but neither success nor NOT_CLOSE moves.
  - The hypothesis "FINAL aborts on detection gaps cause NOT_CLOSE" is not supported at this scale. Keeping FINAL
    does not close the distance.
- **Closest distance.** The median closest centre distance in FINAL is 0.58 m in every cell.
- **TARGET_COLLISION.** The seed-103 case is the same event in all four cells: env 10 at 11.0 s, in OBSERVE just after
  FINAL. The target closed at 0.25 m/s while our drone's closing speed was 0. It does not depend on the setting.
- **Coasting at 1.0 s.** These are FINAL steps with no detection for ≥ 0.4 s; at 0.3 s there are none.

  | Cell | Coasting total | Episodes | Min obstacle clearance | Min target distance |
  | --- | --- | --- | --- | --- |
  | 102 normal | 17.1 s | 21 | 0.297 m | 2.13 m |
  | 102 gt_search | 32.8 s | 35 | 0.274 m | 0.625 m |
  | 103 normal | 18.1 s | 17 | 0.219 m | 1.40 m |
  | 103 gt_search | 21.7 s | 29 | 0.203 m | 0.61 m |

  The cells' overall minimum clearance is 0.177–0.209 m, so coasting was not the closest approach to an obstacle. No
  contact happened while coasting.

## Inside FINAL with `lost_final_s` 1.0 (post hoc, `ab_inside_final.py`)

**Episodes.** Failed episodes that stayed in FINAL for ≥ 50 % of the time after entry: 11, 13, 15 and 16 per cell.

**Teacher request.** The teacher asks for 0.39–0.48 m/s of closing relative to the target. This is the median over
episodes, near `final_vmax` 0.5.

**What F does with it.** F changes the command on the not-close FINAL steps. The median closing after F is
0.10–0.31 m/s, and in 9 episodes it is ≤ 0.

| F binding component | Share of the 5,879 changed steps |
| --- | --- |
| Occupied map cells | 71 % |
| Unknown space | 27 % |
| Target keep-out | 1.2 % |

**Remaining blocker.** It is therefore F's obstacle clearance in the measured map while the drone trails the target
through the bars, not the abort rule.

## Conclusion and next step

**Verdict:** `lost_final_s` 1.0 is NOT_SUPPORTED as a fix at DEV scale (2 seeds, unpaired). Keep the default 0.3.

**Fallback: list, do not run.** The skip-OBSERVE-dwell fallback (no 3 s dwell on FINAL re-entry) was not run. It also
only keeps FINAL, and this A/B shows that is not enough.

**Next: diagnose the obstacle binding inside FINAL.** Record the location of the nearest occupied cell for the request
candidate. This separates two cases:
- real bars inside the drone's soft radius on the trailing path;
- phantom or target-trail cells, from a missed dynamic mask held by `occ_hold_s` 10 s (the lead in FINAL_DIAG).

**Possible fix if phantoms dominate:** exclude the deployable track's recent path from the occupied-hold.

## Limits

- DEV: two seeds and one run per cell.
- Arms and settings are unpaired: the target RNG is shared (8dd1a889), and the setting changes termination steps.
- Teacher only.
- **Launcher events** (all in `ab.jsonl`):
  - The first launcher's core check did not match `diag_runner_v2.py`, so two runs shared core 16. One was re-pinned
    to core 17 with `taskset -p`, which changes affinity only.
  - At 20:49, 5 compute processes ran machine-wide: 2 mine and 3 from other agents. After that, launches waited for
    ≤ 3 processes and ≤ 5.2 GB, re-checked immediately before each start (coordinator rule).
