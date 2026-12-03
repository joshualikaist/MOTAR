# TM-v2 (WM-0 v3) — design choice and acceptance criteria, fixed BEFORE the seed scan (2026-12-03, DEV)

Written before any v3 trajectory was measured. The only measurement taken before this file is the v2 diagnostic
`diag/diag_v2_legs.out` (60 v2 scenes, seeds 10000-10059, not NMF seeds), used for the design choice below.
Status labels are DEV. CPU only; no GPU, no training. Bead motar-5la.31.

## 1. Lineage
- TM-v1 = WM-0 v1 + v2 (`wm0/`, `wm0_v2/`; frozen, never edited). TM-v2 = **WM-0 v3** at
  `~/motar_tmp/vnext_20261202_claude/wm0_v3/` (copy of v2, fix in `scenes.py`). Results are never pooled across lineages.

## 2. Design choice (user direction: option 5 first, option 1 = structural candidate)
- Diagnostic (v2): speed dips below 1.0 m/s occur 0.8-1.7 times per 10 m of path in every family (34-59 % of time
  below 1.0 m/s except eth 20 %). An option-5-only leg filter (keep v2 polylines, reject every leg with a vertex that
  cannot be filleted at r >= 1.27 m) would reject almost every leg longer than ~5 m, i.e. it cannot keep the
  families' behaviour. So the fix combines the two:
  - **Option 1 core (planning):** every route is planned on a curvature-bounded state lattice (cell centre x 16
    grid-vector headings; primitives = straight steps and exact circular-arc turns of radius R = 1.40 m for heading
    changes of 1-4 lattice headings), with every primitive clearance-checked against GT occupancy. The executed path
    is the exact primitive geometry (no fillet guessing).
  - **Option 5 (goal/waypoint filter):** goals, patrol waypoints, wander/eth leg ends and wall goals are restricted
    to lattice states in the largest strongly connected component of the lattice (states from which the target can
    always continue without stopping). Goals that cannot be turned through are thereby never drawn. The family's draw
    rule is otherwise kept (same weights, distances, leg statistics).
  - Speed profile: path-parametrised, v <= v_cruise, turn rate <= 43 deg/s design (45 limit), lateral <= 0.8 m/s^2,
    longitudinal <= 0.6 m/s^2. On an R = 1.40 m arc the speed limit is min(v_cruise, 1.051) >= 1.0 m/s, so the profile
    never needs to go below 1.0 m/s. The generator fails closed (raises) if any sample's planned speed < v_lo.
  - Clearance: every planned point keeps >= 0.20 m Euclidean distance to every GT-occupied cell square and to the arena
    border (checked on a 0.025 m raster with a conservative margin).
  - Start: the scene's drawn start cell is kept. The initial heading is free (any of 16). If no heading at the start
    cell can reach the recurrent component, the start is moved deterministically to the nearest cell that can (counted
    in meta, reported; never silent).

## 3. Scan
All 2052 planned seeds (train 100000-101507, val 200000-200153, test_id 300000-300089, test_ho 400000-400299) through
the NMF scene path `data.make_split_scene` (incl. start rule B), v3 root; compared with the existing v2 scan records
and a v2 re-generation for per-trajectory metrics. Trajectories audited: M1 (after start rule B where it applies) and M2.

## 4. Acceptance criteria (from PLAN_target_motion_and_M1_v2.md §1.6; thresholds not changed after measurement)

Hard criteria (all trajectories, all families; frame differences at dt = 0.25 s; numerical tolerance stated):
| id | metric | criterion |
|---|---|---|
| H1 | generation failures (exceptions) | 0 of 2052 seeds |
| H2 | unnecessary stops: share of frames with v < 0.3 m/s | < 1 % per family (expected 0) |
| H2b | minimum frame speed (spec 1.0-1.5 m/s, never stops) | >= 1.0 - 1e-6 m/s in every trajectory |
| H3 | longest run with v < 0.3 m/s | <= 0.5 s |
| H4 | route-end stalls (frames at the end with v < 0.3) | 0 |
| H5 | max frame-difference total acceleration |a| (incl. centripetal) | <= 1.0 + 1e-6 m/s^2 |
| H6 | max frame-difference velocity-heading rate (frames with v > 0.5) | <= 45 + 1e-6 deg/s |
| H7 | GT collisions / min clearance | 0 frames inside an occupied cell or outside the arena; min exact Euclidean clearance of frame positions >= 0.20 - 0.02 m (0.02 m = the max chord sag between frames on an R=1.40 m arc at 1.5 m/s, bounded and stated) |
| H8 | safety holds | 0 (v3 has no hold mechanism; guard events counted, must be 0) |
| H9 | jerk p99 (frame differences) | v3 <= v2, per family |
| H10 | start relocations | reported; > 1 % of trajectories => HOLD |

Diversity criteria (paired by seed and trajectory, v3/v2 ratio of per-family means; seed-level paired bootstrap 2000
resamples, 95 % CI; PASS if the CI lower bound of (v3 - v2) / v2 >= -10 %):
| id | metric |
|---|---|
| D1 | heading-change entropy: Shannon entropy (bits) of |velocity-heading change over 1 s| on frames with v > 0.5, bins of 10 deg over [0, 180] |
| D2 | tortuosity: mean over non-overlapping 10 s windows of path length / chord (chord >= 0.5 m) |
| D3 | speed coefficient of variation (std / mean of frame speed) |
| D4 | spatial coverage: distinct 0.5 m cells visited by the M1 trajectory (goal-rule impact proxy) |
| D5 | path length over the horizon |

A-priori disclosure for D3 (written before measuring): the user's speed spec (1.0-1.5 m/s, never stop) removes the
0-1.0 m/s band that dominates v2's speed variation, so D3 is expected to FAIL by construction. It is reported as
FAIL_BY_SPEC (a conflict between §1.6 and D-2026-12-01-5 for the user), not hidden and not redefined.

ETH comparison (point estimates, reported): KS distance of (a) straight-run durations and (b) turn magnitudes
(10 deg/s threshold, SG window 1.1 s at 10 Hz, as in taskB/shape_stats.py) against ETH ds5 drone0 airborne
(t >= 30 s), eth family and all families pooled; criterion: KS(v3) <= KS(v2) for each. NOT_RUN if the ETH file is
unreadable (then stated, never substituted).

Verdict labels: **TM2_ACCEPT** (all hard + all diversity + ETH PASS), **TM2_ACCEPT_WITH_LIMITS** (all hard PASS; some
diversity/ETH FAIL, each disclosed; the user decides on adoption), **TM2_REJECT** (any hard FAIL), **HOLD** (H10).
Until the independent review has finished the verdict is reported as CONDITIONAL at most.
