# Why FINAL does not close at 205 bars (NOT_CLOSE) — diagnosis, 2026-12-04

DEV, descriptive. Not a gate, not qualification, not independently reviewed. Usage: USAGE_UNKNOWN.
Machine record: `FINAL_DIAG_2026-12-04.json` (built by `make_record.py` from the unit's outputs; no hand-typed
numbers). Plans, scripts, raw archives and `SHA256SUMS` are in `~/motar_tmp/vnext_final_diag_20261204/`, bound in the
JSON by SHA-256. Branch `vnext/final-diag` (local, not pushed), source commit 7e6b85a8.

## Question and sets

In the new-rule cohort (`NEWRULE_COHORT_2026-12-04.md`), the teacher entered FINAL but never came within 0.60 m with a
detection (FINAL_NO_HOLD / NOT_CLOSE) in 13 of 18 normal post-acquisition failures and 14 of 20 gt_search timeouts
(205 bars, CUDA, N = 64, seed 102). This unit labels those 27 episodes by cause. Normal and gt_search are not
route-paired (shared target RNG, 8dd1a889), so the arms are reported separately.

## Method

1. **Read-only pass.** The labelling rule (`PLAN_LABELS.md`) was written before any per-episode FINAL field was read.
   It was applied to the cohort archives (`LABELS_readonly.json`). The traces showed F's reason code but not which R6
   component binds, so that stayed NOT_RECORDED.
2. **Opt-in diagnostic logging** (branch `vnext/final-diag`, commit 7e6b85a8).
   - `motar_vnext/diag.py` adds a sink that is None by default.
   - The sink receives guarded, read-only emits from `safety_filter._apply_r6` and from
     `PrivilegedTeacherA.act` (the trailing branch).
   - `tests/test_vnext_diag.py` has 4 tests, each with a positive control.
   - All `test_vnext_*` modules: 507 tests, 1 failure. The failure is
     `test_vnext_design_page.test_record_values_equal_their_sources`, and it also fails on the base vnext/dev
     checkout, so it predates this change.
3. **Reference checks** (`RUN_PLAN.md`, written before launch):
   - R0 on CPU, N = 8, seed 102, normal arm, 300 steps:
     - OFF reproduces the native probe P1 (teacher 4df92164) exactly: all 53 trace and 22 extra arrays (PASS).
     - ON equals OFF in all 75 arrays (PASS), so actions and outcomes are unchanged.
   - R1 on CUDA, N = 64, seed 102, 205 bars, diag ON, arms normal and gt_search:
     - All 53 trace arrays (actions, positions, judge fields, outcomes) are byte-identical to the cohort's CUDA runs.
     - Only 7 runner-side belief statistics in extra.npz differ, at the level of float reduction order (q is a
       thresholded statistic). They do not enter control.
   - The R1 labels therefore equal the read-only labels episode for episode.
   - Kernel fault count 0 → 0. Peak RSS 1.5 GiB. Peak whole-GPU memory 5.3–5.4 GB, including another agent's job.
     Each run took about 7.5 min.

## Cause breakdown (27 target episodes)

Primary label: the committed rule of PLAN_LABELS.md, first match wins.

| Primary label (rule) | Normal (13) | gt_search (14) | Cause |
| --- | --- | --- | --- |
| MODE_CHURN: FINAL < 50 % of the time after the first entry; aborts by detection gap | 6 | 10 | (c) out of view |
| MODE_CHURN: aborts by clipped box (image edge) | 1 | 2 | (c) / (e) |
| S4_FILTER_CUT (NO_FEASIBLE) | 0 | 1 | (a) filter |
| CLOSING_NO_PROGRESS: the command closes, but d does not fall below 0.60 | 6 | 1 | see below |
| TEACHER_ARRANGE / HOLD_LAW / SPEED_CAP / RESPONSE_LAG | 0 | 0 | (f) / (d) |

### Why FINAL is aborted (RUN_PLAN item 3)

The abort kind is set by GT visibility over the 4 gap steps.

| Abort kind | Normal | gt_search |
| --- | --- | --- |
| NOT_VISIBLE: OCCLUDED (target behind bars, not out of the FOV) | 16 | 16 |
| MIXED (partly visible) | 4 | 5 |
| CLIPPED | 3 | 5 |
| DETECTOR_MISS (visible, not detected) | 1 | 1 |
| NOT_VISIBLE: OUT_OF_FOV | 0 | 0 |

- **Gap lengths (post hoc).** The gap runs from the last detection to the next. It was ≤ 1.0 s in 16 of 21 normal
  gaps and 14 of 22 gt_search gaps, and ≤ 2.0 s in 20/21 and 18/22. The median was 0.8 s / 0.7 s. In gt_search, 3 gaps
  were never re-detected.
- **The trigger.** FINAL aborts after `lost_final_s` = 0.3 s without a detection.
- **After the first abort,** the episodes spent most of the remaining time in OBSERVE or in lost modes. Re-entering
  FINAL needs another 3 s OBSERVE dwell.

### What the filter does in FINAL (RUN_PLAN item 2)

On FINAL steps where F changed the command, the binding component of the request candidate was:

| Binding component | Normal (657 steps) | gt_search (759 steps) |
| --- | --- | --- |
| OBSTACLE_OCCUPIED (HARD/SOFT occupied on every path that clears the target) | 419 | 514 |
| OBSTACLE_UNKNOWN (only unknown space fails) | 226 | 238 |
| TARGET_KEEPOUT (some path is obstacle-clear; the keep-out decides) | 12 | 7 |

- **What binds.** Obstacle clearance in the measured map binds: occupied cells about two thirds of the time, unknown
  space about one third. The target keep-out (0.52 m in FINAL) almost never binds.
- **Phantom occupancy (post hoc, corrected).** R6 distances are capped at 0.30 m. The planned phantom test therefore
  applies only to the uncapped steps, which are 0–48 % of FINAL steps per episode. Phantom cells (a mapped occupied cell
  more than 0.20 m nearer than any real obstacle) appear on 0–35 % of FINAL steps per episode.
- **Target-trail occupancy.** An occupied cell within 0.10 m of the GT target's 0–10 s trail, with no bar within
  0.40 m, appears in 8 of 27 episodes on ≥ 40 % of their OBSTACLE_OCCUPIED steps. This is consistent with a missed
  dynamic mask held by `occ_hold_s` = 10 s; not tested as a cause.

### CLOSING_NO_PROGRESS (post-hoc grouping, from the logged timelines)

| Group | Normal | gt_search | Mechanism |
| --- | --- | --- | --- |
| SAFE_MISS while still closing | 2 (env 45, 50) | 0 | (f) judgement band vs approach speed |
| Late FINAL entry, then timeout while closing | 2 (env 0, 42) | 1 (env 42) | (e) timing |
| Repeated occlusion aborts (3–4 per episode) | 2 (env 33, 57) | 0 | (c) |

- **SAFE_MISS while still closing.** Normal env 9 (MODE_CHURN) also ended this way, so 3 of the 3 normal SAFE_MISS
  episodes fall in this group. In the last second the teacher still commanded 0.06–0.10 m/s of closing, F did not
  intervene, and d fell from 0.82–0.85 m to 0.70 m. The relative speed stayed ≤ 0.30 m/s, so the 1 s band
  0.70–0.85 m completed as SAFE_MISS before the drone could reach 0.60 m.

### Causes not supported

- **(d) Speed or closing-rate limit:** rejected. SPEED_CAP held 0–3 % of the not-close FINAL steps. The median target
  speed in FINAL was 0.7–1.5 m/s, and the drone matched it.
- **The teacher's arrange branch** (OBSERVE standoff inside FINAL): never the largest share.
- **(b) Geometry:** acts through occlusion (c) and obstacle clearance (a). No episode was blocked by the gap width alone.
  This is not separable with the logged fields.

## Examples

| Cause | Arm, env | Timeline |
| --- | --- | --- |
| (c) occlusion | normal 18 | FINAL at 16.3 s, 3 aborts, all OCCLUDED (gaps 0.9 / 1.1 / 0.7 s); min d 2.61 m at 16.3 s; F binding occupied 109, unknown 29 |
| (c) occlusion | gt_search 3 | FINAL at 16.9 s, aborts OCCLUDED ×2 (gaps 6.7 / 0.7 s); min d 1.34 m at 21.0 s, NO_FEASIBLE by occupied cells, GT clearance 0.42 m |
| (c) occlusion | normal/gt_search 14 (same scene) | FINAL at 9.0 s, aborts OCCLUDED ×2 (0.6 / 0.6 s); min d 2.25 m at 28.7 s, REDIRECTED by occupied cells, GT clearance 0.62 m |
| (c) clipped | normal/gt_search 27 | FINAL at 20.5 s, aborts CLIPPED + MIXED; min d 0.76 m at 31.1 s; target at 1.44 m/s |
| (a) filter | gt_search 18 | FINAL at 10.9 s, 5 aborts; min d 0.67 m at 58.1 s; F binding occupied 57, unknown 58 |
| (f) SAFE_MISS while closing | normal 45 | FINAL at 9.1 s; d 0.85 → 0.71 m over the last 1 s, relative speed ≤ 0.24 m/s, teacher radial ≥ 0.09 m/s, F reason NONE; SAFE_MISS at 18.0 s |
| (f) SAFE_MISS while closing | normal 50 | d 0.82 → 0.70 m, SAFE_MISS at 36.7 s |
| (e) late entry | normal 0 | FINAL at 52.5 s; d 0.625 m at the 60 s timeout, still closing at 0.05–0.07 m/s, F reason NONE |

## Recommendation (not implemented)

**Smallest fix to test next.** Let FINAL ride through short occlusions by raising `PlannerConfig.lost_final_s` from
0.3 s to 1.0 s, the value of `lost_observe_s`.
- It is one D parameter and touches neither the teacher law nor the filter.
- It addresses the largest label: MODE_CHURN (FINAL aborts, mostly by occlusion) in 7/13 and 12/14 episodes. 30 of
  the 43 non-clipped gaps lasted ≤ 1.0 s.
- Proposed test: a DEV A/B on the same two cells (CUDA, N = 64, seed 102, diag ON), reported unpaired.
- **Risk.** D is shared with the student, which would coast on its KF track for up to 1 s (about 1.5 m of target
  motion). F still applies the keep-out with the track σ.
- **Alternative if this is not enough:** skip the 3 s OBSERVE dwell when FINAL is re-entered after an occlusion abort.

**Second item, for the user.** SAFE_MISS completes while the hold law is still closing at ≤ 0.30 m/s (3 normal
episodes). This is a judgement-rule matter (D-2026-12-04-2): for example, SAFE_MISS only once the approach has settled.
Not changed here.

## Limits

- DEV, one seed, one run per arm. Labels are rule-based descriptions of logged fields, not causal proof.
- The phantom, trail, gap-length and CLOSING_NO_PROGRESS groupings are post hoc. They were written after reading
  ANALYSIS_R1 and are marked as such in `supplement_r1.py`.
- The binding component is that of the request candidate (index 0). Which obstacle cell is nearest was not recorded.
- Teacher only. The student was not measured.
