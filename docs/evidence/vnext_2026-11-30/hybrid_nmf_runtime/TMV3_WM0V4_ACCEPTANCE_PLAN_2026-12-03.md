# TM-v3 (WM-0 v4) — design and acceptance criteria, fixed BEFORE any v4 trajectory is generated (2026-12-03, DEV)

Written before WM-0 v4 exists and before any v4 trajectory is measured. Thresholds below are derived only from the
recorded v2/v3 numbers (`~/motar_tmp/vnext_tmv2_20261203/scan/TM2_SCAN_SUMMARY.json` sha `6712f4e9…`, review r1
`TMV2_WM0V3_REVIEW_r1.md`). Status labels are DEV. CPU only; no GPU, no training. Bead motar-5la.31.

## 1. Lineage and inputs
- TM-v1 = WM-0 v1/v2, TM-v2 = WM-0 v3 (TM2_REJECT). **TM-v3 = WM-0 v4** at `~/motar_tmp/vnext_20261202_claude/wm0_v4/`
  (new copy of v3; v1/v2/v3 are never edited). Results are never pooled across lineages.
- User decision (direct, 2026-12-03, AskUserQuestion answer "밀집 목표 근처만 감속 허용 (권장)"): only near dense /
  narrow goals may the target slow down, to a floor of 0.5 m/s (never stops); corr=C goals are kept. Everywhere else the
  speed stays 1.0–1.5 m/s. Turn rate <= 45 deg/s, total |a| <= 1.0 m/s^2 incl. centripetal, GT clearance >= 0.20 m,
  0 collisions, no route-end stops.

## 2. Design (v3 back end kept; three changes)
1. **Dense-endpoint slow zone (precise definition).**
   - *Fast lattice* = the v3 lattice (16 headings, exact turns of radius R_F = 1.40 m >= v_lo / 45 deg/s = 1.27 m,
     >= 0.20 m footprint clearance). *Fast-recurrent states* = its largest strongly connected component (v3 `rec`).
   - A *dense endpoint* is a route endpoint whose cell has **no fast-recurrent state** (so reaching it, or leaving
     it, requires a turn radius < 1.27 m at 1.0 m/s, or a pocket the fast lattice cannot turn through). Route endpoints
     are the goals drawn from the scene's goal weights (goal legs, patrol waypoints, wall goals, escape legs) and the
     trajectory's start cell (a departure is the time reverse of an arrival; flagged to the user as an interpretation).
     Wander / eth heading-walk leg ends are not goal-weight draws and stay fast-recurrent only (as v3).
   - Its *slow zone* Z(g) = cells whose centre is within **R_Z = 3.0 m** (Euclidean) of the endpoint's cell centre.
   - *Slow primitives*: turns of radius R_S = 0.70 m (at the design turn rate 43 deg/s the speed limit is
     0.70 x 0.750 = 0.525 m/s >= 0.5 m/s floor; lateral 0.39 m/s^2), same 0.20 m footprint clearance. They are used
     only inside Z(g) (both end cells of the primitive inside Z(g)), only on the entry path from a fast-recurrent state
     to g and the exit path from g back to a fast-recurrent state; the rest of every route is on the fast lattice.
   - A dense goal is *admissible* iff inside Z(g) a state at g has both an entry path from and an exit path to a
     fast-recurrent state. Goal draws use the scene's goal weights over fast-recurrent cells ∪ admissible dense cells
     (v3: fast-recurrent cells only). Inadmissible cells are the only goal-weight mass removed.
   - The generator raises (fail closed) if any planned speed < 0.5 m/s, or < 1.0 m/s at a path sample farther than
     R_Z + 1.5 m from every dense endpoint of the trajectory.
2. **Curvature-continuous turns (jerk).** Every turn primitive (fast and slow) is clothoid – arc – clothoid with a
   linear curvature ramp from 0 (curvature is 0 at every primitive boundary, so the path is G2-continuous); small turns
   are clothoid pairs. The speed profile keeps v <= v_cruise, turn rate <= 43 deg/s design, lateral <= 0.8 m/s^2,
   longitudinal <= A_LON <= 0.6 m/s^2. Clearance of the new footprints is re-checked exactly as in v3.
3. **Start-rule-preserving starts + truthful meta.** The drawn start cell is kept if it is admissible (fast-reachable
   to the recurrent set, or a dense endpoint with an exit path). Otherwise (make_scene M1 and M2 only) the start is
   **redrawn deterministically from the same rule's support restricted to admissible cells** (own RNG sub-stream), and
   `extra["m1_start_w"]` is set to that restricted support (this is exactly the effective start distribution). The
   target's `rollout` itself never moves a start: called directly on an inadmissible start (e.g. by
   `data._apply_start_B`) it raises (fail closed). Meta fields derived from a target are computed from the cell
   actually used; meta records the redraw, the dense endpoints, and the sha256 of the trajectory the M1/M2 meta
   describes (so a consumer that replaces a trajectory, like start rule B, can detect stale meta).
- Unchanged: obstacles, agent starts, start-rule supports, family draw rules (except the admissible set above), the
  per-target cruise speed draw.
- Design parameters that may be tuned **only on dev seeds 20000–20059** (never NMF seeds) before the scan, each value
  recorded with its reason before the scan: R_Z in [2.5, 4.0] m, clothoid sharpness, A_LON, slow-primitive cost factor,
  walk turn penalty. The analysis code (`analyse_v4.py`, `tm_metrics_v4.py`) is hash-frozen in `FREEZE_SHA256.txt`
  before the scan (review r1 P3).

## 3. Scan
All 2052 planned seeds (train 100000–101507, val 200000–200153, test_id 300000–300089, test_ho 400000–400299) through
`data.make_split_scene` (incl. start rule B) on the v4 root; v2 and v3 per-trajectory records are reused from the TM-v2
scan (same scan code path; their JSONL are sha-bound). Trajectories audited: M1 (after rule B where it applies) and M2
= 4104. CPU only, never cores 4/5, not 12/14; nice 10; per-job memory cap; `timeout -k`; kernel fault count before and
after (a rise voids the scan).

## 4. Acceptance criteria (fixed now; not changed after measurement)

Hard criteria (all trajectories; frame differences at dt = 0.25 s):
| id | metric | criterion | source of threshold |
|---|---|---|---|
| H1 | generation failures | 0 of 2052 seeds | v3 plan |
| H2 | frames with v < 0.3 m/s | 0 | user: never stops |
| H2b | minimum frame speed | >= 0.5 - 1e-6 m/s | user floor |
| H2c | frames with v < 1.0 - 1e-6 m/s outside the slow zone: farther than R_Z + 1.5 m from every dense endpoint recorded for that trajectory | 0 | user: slow only near dense goals; 1.5 m = deceleration 1.05→0.525 m/s at <= 0.6 m/s^2 (0.69 m) + primitive overhang, stated before measuring |
| H2d | share of frames with v < 1.0 m/s, pooled per family | <= 15 % in every family | v2: 42.9 % overall, 23.0 % (eth) – 55.9 % (wall) per family; the cap is below v2's lowest family and about one third of v2 overall, so 1.0–1.5 m/s stays the dominant regime |
| H3 | longest run with v < 0.3 m/s | 0 s | |
| H4 | route-end stalls (end frames with v < 0.3) | 0 | |
| H5 | max frame-difference |a| incl. centripetal | <= 1.0 + 1e-6 m/s^2 | |
| H6 | max velocity-heading rate (frames with both speeds > 0.4 m/s, i.e. all frames under the 0.5 floor) | <= 45 + 1e-6 deg/s | |
| H7 | frames in occupied cells / outside / min exact clearance of frames | 0 / 0 / >= 0.18 m | v3 plan (tolerance kept) |
| H8 | guard events | 0 | |
| H9 | pooled jerk p99 (0.1 m/s^3 bins) per family | v4 <= v2 per family (v2: goal 3.9, patrol 4.0, wander 4.0, wall 4.5, eth 3.4, mixture 4.1) | v3 plan |
| H10a | start-rule integrity: M1 I/C start cell outside the scene's start-rule support (unrestricted `_hidden_start_weights` with in-view cells removed), M2 start not (GT-visible from the M2 agent, free_main, 3–6 m), B start outside the B support (data.py formula) | 0 violations | review r1 P1-1 |
| H10b | meta truthfulness on make_scene output: hidden-pocket flag, redraw flag, effective support containing the used cell, recorded trajectory sha = actual (M1 for I/C, M2 for all) | 0 mismatches | review r1 P1-1, P2-3 |
| H11 | corr=C goal-weight mass retained vs v2 (v2 goal support = free_main): Σ goal_w over v4 goal cells / Σ goal_w over free_main, per scene (M1 scene goal weights) | mean over corr=C scenes >= 0.90 AND mean over corr=I scenes >= 0.90 | parent plan §1.6 "goal distribution within −10 % of TM-v1"; v3 retained only 0.504 (C) / 0.776 (I) on 60 train scenes |

HOLD criterion: H10c start redraw share (trajectories whose start cell differs from the first draw) > 3.1 % of the
4104 trajectories (v3's relocation share 127/4104) => HOLD.

Reported (not in the verdict): v3 retention on the same 2052 scenes, wall-goal-cell retention, share of goal legs
ending in a dense endpoint (C vs I), slow-frame share per stratum (corr, kind, density), longest run below 1.0 m/s,
per-family dense/sparse trajectory counts (parent §1.6 asks >= 200 each; shortfall disclosed, not in the verdict).

Diversity criteria (vs v2, paired by seed; seed-level bootstrap 2000 resamples, 95 % CI; PASS if the CI lower bound of
(v4 - v2) / v2 >= -10 % in every family; definitions as the TM-v2 plan, unchanged): D1 heading-change entropy, D2
tortuosity, D3 speed CV, D4 coverage (M1 cells), D5 path length. A-priori disclosure for D3: the 1.0–1.5 m/s rule
with a 15 % slow cap removes most of v2's speed variation, so D3 is again expected to FAIL; it is reported as
FAIL_BY_SPEC, not hidden.

ETH comparison: KS distance of straight-run durations and turn magnitudes against ETH ds5 drone0 airborne (as TM-v2),
eth family and all families; criterion KS(v4) <= KS(v2) for each of the four. NOT_RUN if the ETH file is unreadable.

Verdict labels: **TM3_ACCEPT** (all hard + all diversity + ETH PASS), **TM3_ACCEPT_WITH_LIMITS** (all hard PASS; some
diversity / ETH FAIL, each disclosed; the user decides on adoption), **TM3_REJECT** (any hard FAIL: H1–H9, H10a, H10b,
H11), **HOLD** (H10c, only when no hard FAIL). Until the independent review has finished the verdict is reported as
CONDITIONAL at most.
