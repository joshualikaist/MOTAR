# Teacher yaw scan while translating in SEARCH / RE_SEARCH — DEV, 2026-12-04

DEV, descriptive. Not qualification, not a gate, not independently reviewed. Usage: USAGE_UNKNOWN.
Machine record: `SEARCH_YAW_SCAN_2026-12-04.json`. Run plan (written before launch), scripts and compact raw:
`~/motar_tmp/vnext_search_yaw_20261204/`, bound by SHA-256.

**Verdict (the plan's reading rule): yaw scan does not help search.** It raises acquisition in all four cells (+2 to +6
of 64; never-acquired falls by 1 to 7), but success does not rise in any cell (−3 to 0). The extra acquisitions come
late, and the FINAL approach (NOT_CLOSE) absorbs them.

## Change (local branch `vnext/search-yaw`, source commit ee2b5a6f, base vnext/dev e642bfda)

- **Flag.** `TeacherConfig.search_yaw_scan`, default False. It acts only on the teacher's own LocalMotionA; the
  student's E_A is untouched.
- **What it does.** In SEARCH / RE_SEARCH, once a committed viewpoint move has started, translation continues along
  the chosen corridor. The move starts only after the camera has aligned with that known-free corridor, as before.
  While translating, the camera points at the heading within 90° of travel that reveals the most futility-discounted
  native-belief mass from the current position, per unit turn time.
  - Visibility model as in `_search`: FOV, range, measured-occluder line of sight.
- **What is unchanged.** The held corridor reach check, filter R6, turn-and-stay viewpoints and the yaw-rate cap.
  The cap is 90 deg/s in the current config (D-2026-11-30-6; PX4 MC_YAWRATE_MAX 200 deg/s). The 60 deg/s figure was
  the CAM-S2b contract, not vNext.
- **Inputs.** Native belief, futility memory, measured occluder map, estimated pose. No GT.
- **Bench.** `bench.run_batch` gains `teacher_cfg` (default `TeacherConfig()`).

## Checks

- **Unit tests.** `tests/test_vnext_search_yaw_scan.py`: 8/8 PASS, each negative check with a positive control:
  - scan heading follows the mass;
  - offset limit holds;
  - occluded mass is skipped;
  - a started move continues while looking away (OFF stops), but never through an unreachable corridor;
  - config validation; the student's instance is untouched;
  - OFF is unchanged and ON changes labels;
  - GT-perturbation invariance with ON;
  - AST scan finds no GT reads.

  Existing teacher privacy and trailing tests: 8 PASS.
- **OFF reproduction.** CPU, N = 8, 205 bars, seed 102, 300 steps, against native probe P1: PASS. 53/53 trace and
  22/22 extra arrays are byte-identical; only `wall_s` differs.
- **OFF on CUDA.** All four OFF cells reproduce the earlier normal cells in every trace array, with outcomes equal:
  the new-rule cohort at seed 102, and the opt-belief unit at seed 103.

## Cohort (CUDA, N = 64, today's layout, current outcome rule; Wilson 95 %; unpaired)

| Bars | Seed | Arm | Success | Acquired | Never acquired | Acquired by 10 s / 30 s | Mean T_acq (s) | FINAL → hold → success | SAFE_MISS | Crash | TARGET_COLLISION | Search speed / standstill | Yaw minus travel while moving |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 102 | OFF | 39 [0.49, 0.72] | 49 [0.65, 0.85] | 15 | 33 / 41 | 12.0 | 47 → 41 → 39 | 2 | 0 | 0 | 0.75 / 0.20 | 3.8° |
| 20 | 102 | ON | 36 [0.44, 0.68] | 53 [0.72, 0.90] | 11 | 33 / 39 | 15.9 | 50 → 40 → 36 | 1 | 0 | 0 | 0.72 / 0.23 | 40.7° |
| 20 | 103 | OFF | 40 [0.50, 0.73] | 46 [0.60, 0.81] | 17 | 33 / 39 | 11.6 | 46 → 40 → 40 | 3 | 0 | 1 | 0.75 / 0.21 | 3.7° |
| 20 | 103 | ON | 40 [0.50, 0.73] | 48 [0.63, 0.84] | 16 | 34 / 38 | 13.2 | 46 → 41 → 40 | 2 | 0 | 0 | 0.72 / 0.24 | 42.4° |
| 205 | 102 | OFF | 28 [0.32, 0.56] | 46 [0.60, 0.81] | 18 | 29 / 41 | 11.2 | 43 → 30 → 28 | 3 | 1 | 0 | 0.68 / 0.24 | 4.1° |
| 205 | 102 | ON | 25 [0.28, 0.51] | 49 [0.65, 0.85] | 15 | 29 / 41 | 13.7 | 43 → 29 → 25 | 4 | 1 | 0 | 0.64 / 0.28 | 41.3° |
| 205 | 103 | OFF | 25 [0.28, 0.51] | 44 [0.57, 0.79] | 20 | 30 / 37 | 12.6 | 40 → 27 → 25 | 3 | 0 | 1 | 0.66 / 0.29 | 4.1° |
| 205 | 103 | ON | 25 [0.28, 0.51] | 50 [0.67, 0.87] | 13 | 31 / 42 | 13.5 | 48 → 26 → 25 | 5 | 0 | 2 | 0.60 / 0.34 | 42.6° |

The gt_search references at seed 102 are 59 success / 64 acquired at 20 bars and 42 / 64 at 205 bars. Gap share
on seed-102 success: 20 bars −0.15, 205 bars −0.21. Contact flags occur only in the TARGET_COLLISION episodes.

- **The scan works as built.** Camera yaw differs from travel by about 41° while translating; 40–42 % of moving steps
  are more than 45° off. Native: about 4°. Search speed is almost unchanged.
- **Where the extra acquisitions go.**
  - They arrive late. Acquisitions after 30 s rise from 8 to 14 (20 bars, s102) and from 5 to 8 (205 bars, s102); mean
    acquisition time rises 1–4 s.
  - The FINAL approach then fails: FINAL_NO_HOLD / NOT_CLOSE at 205 bars s103 is 19 vs 12.
  - This is consistent with the earlier finding that post-acquisition needs about 11.6 s and that the 205-bar FINAL
    approach is a bottleneck of its own. Not tested causally.

## Limits

- DEV, two seeds, unpaired rates (shared target-route RNG, 8dd1a889). The acquisition gain (+2 to +6 of 64) is inside
  overlapping Wilson intervals.
- Teacher only, with its declared privileges.
- The judgement is the current rule. D-2026-12-04-7 (SAFE_MISS does not end an episode while the drone is still
  closing) is being implemented separately and is not in this source. It could change SAFE_MISS counts (ON 1–5 per
  cell).
- The max offset (90°) and the score were fixed before the run, not tuned. A sweep variant (periodic yaw oscillation)
  was not tested.
- No aborted attempts. Kernel fault count 0 → 0.
