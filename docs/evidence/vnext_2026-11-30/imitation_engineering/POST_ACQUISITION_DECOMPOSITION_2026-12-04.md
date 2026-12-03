# Why dense-scene runs fail after the target is found — 2026-12-04 (motar-5la.39)

DEV, read-only. Existing 205-bar archives of the 2026-12-03 search cohorts (seeds 102-109, 64 episodes per arm), no
new run, no GPU, no source change. Taxonomy fixed and committed first (`PLAN_POST_ACQUISITION_2026-12-04.md`, commit
f5af2e62). Machine record: `POST_ACQUISITION_DECOMPOSITION_2026-12-04.json`. Usage USAGE_UNKNOWN. Not reviewed
independently yet; labels are operational descriptions of logged events, not causal proof.

## What the drone has to do after acquisition

OBSERVE (follow at 2.5 m) → FINAL (entry: 3 s in OBSERVE, track ≤ 2.6 m, fresh detection) → close to ≤ 0.60 m with a
detection and settle (teacher latch) → hold 1 s inside (0.40, 0.70] m, target visible, relative speed ≤ 0.15 m/s.
The teacher uses the true target state in OBSERVE/FINAL, so these failures are not tracking-estimate errors.

## Funnel (all 64 episodes per arm)

| Arm | Acquired | Entered FINAL | Hold started | Success |
| --- | --- | --- | --- | --- |
| normal | 52 | 49 | 30 | 21 |
| GT-search | 64 | 62 | 41 | 31 |
| speed2 | 52 | 47 | 34 | 25 |
| coverage | 51 | 47 | 28 | 19 |

Almost every acquired episode reaches FINAL. The loss is inside FINAL: 28-40 % of FINAL entrants never start the
1-s hold (normal 19/49), and 24-32 % of started holds break (normal 9/30).

## Failure modes (pre-specified labels)

| Label | normal C_post (28) | GT-search timeouts (31) | speed2 (25) | coverage (28) |
| --- | --- | --- | --- | --- |
| FINAL entered, never within 0.60 m with detection (FINAL_NO_HOLD / NOT_CLOSE) | 16 | 18 | 12 | 15 |
| FINAL entered, close but never latched (FINAL_NO_HOLD / LATCH) | 1 | 2 | 0 | 1 |
| Hold broken by relative speed > 0.15 m/s (HOLD_BROKEN / SPEED) | 7 | 7 | 7 | 7 |
| Hold broken, latch dropped / 80 % detection reset / still holding at 60 s | 1 / 1 / 0 | 2 / 0 / 1 | 1 / 0 / 1 | 1 / 1 / 0 |
| Track lost for most of the time after acquisition, never FINAL | 1 | 1 | 2 | 2 |
| Approach blocked before FINAL | 0 | 0 | 1 | 0 |
| Target contact | 1 | 0 | 1 | 1 |

speed2 / coverage columns: their failures acquired by the same 48.9 s deadline. All 31 GT-search timeouts acquired
by the deadline. 17 of the 28 normal C_post episodes are also GT-search timeouts (5 with identical post-acquisition
rows: same acquisition, same trajectory), so the columns are not independent.

## What stops the approach (EXPLORATORY, post hoc, not in the plan)

- In failing episodes the safety filter cuts the closing command (filter reason ≠ NONE and closing speed reduced by
  > 0.10 m/s) on a median 26 % of FINAL steps and 28 % of OBSERVE steps; in successes 8 % and 7 %. The median true
  distance while in FINAL is 2.6 m in failures and 1.0 m in successes. The target keeps moving at ~1.1 m/s, so each
  stop costs distance; FINAL has no distance-based exit (it aborts only on 0.3 s without detection or a clipped box).
- At these cut steps (normal C_post, FINAL) the filter reported NO_FEASIBLE 583, ESCAPE 413, REDIRECTED 381 times;
  the drone was ≥ 1 m from every true obstacle surface on 69 % of them (median 1.2 m), at a median 2.8 m from the
  target. Which constraint made the candidates infeasible (obstacle envelope ahead, observed-map unknown space, or
  the target keep-out) is NOT_RECORDED: the reason code does not say.
- Split of the 16 normal NOT_CLOSE episodes: 7 obstructed (filter cut ≥ 25 % or obstacle-near ≥ 50 % of FINAL
  steps), 4 track mostly lost, 3 hovering near the standoff (min distance ≤ 0.70 m but never latched), 2 slow
  without visible obstruction. GT-search 18: 8 near the standoff, 6 obstructed, 2 lost, 2 slow.
- Hold breaks (normal, 9 with a break step): median relative speed at the break 0.18 m/s against the 0.15 m/s limit;
  the filter was cutting at 4 of 9. The velocity match to a turning target is just outside the tolerance.

## Contacts (5 contact episodes = 3 distinct scenes)

1. **normal and coverage, seed 102 env 5, t = 15.7 s, FINAL (identical trajectories).** The filter reported
   NO_FEASIBLE for the last 3.4 s and commanded zero velocity while the teacher asked for up to 2.4 m/s; the drone
   stood still 0.72 m from a bar surface. The target flew straight in at up to 1.35 m/s (closing 0.76-1.33 m/s over
   the last second, drone 0). Mover: target. Latch never engaged.
2. **normal and coverage, seed 104 env 2, t = 9.5 s, SEARCH→CONFIRM (identical).** The target came from outside the
   view at 1.15-1.5 m/s and was first detected 0.2 s before contact; no track existed, so no keep-out could act. The
   drone had slowed to 0.1 m/s (closing −0.03). Mover: target. This one is a search-phase contact, not C_post.
3. **speed2, seed 104 env 2, t = 10.2 s, OBSERVE.** Same scene with faster search: first detection 0.9 s before
   contact, OBSERVE entered at 0.86 m with the target closing at 1.15 m/s. The filter went NO_FEASIBLE and zeroed
   the command, but the drone still closed at 0.3-0.45 m/s from earlier commands (2-step delay). Mover: mainly
   the target, with a drone contribution.

Common pattern: the target's route avoids bars but not the drone, and the only response available to the
non-learned layer is to stop. When the target closes faster than the drone can be braked or moved aside, the
0.40 m contact radius is crossed. The keep-out sigma at contact is NOT_RECORDED.

The GT-search arm's one obstacle crash (seed 104 env 2, t = 15.0 s) is also post-acquisition: OBSERVE chase at
1.9-2.0 m/s about 6 m behind the target, the filter redirected then went NO_FEASIBLE, the drone braked from 1.98 m/s
but clearance fell from 2.25 m to 0.17 m (vehicle radius 0.18 m). Braking started too late for that speed.

## Bottleneck

The dense-scene post-acquisition bottleneck is the FINAL approach on a moving target in clutter: closing from ~2.6 m
to 0.60 m while the safety filter repeatedly stops the drone (approach planner / standoff controller together with
the safety filter), then holding the relative speed within 0.15 m/s for 1 s (standoff controller). Re-loss of the
track is a minor share (1-2 primary labels, 4 of 16 NOT_CLOSE). Search belief is not implicated for these episodes.
Target speed matters through the interaction: the drone is capable of 2 m/s, but every filter stop lets the
1.0-1.5 m/s target pull away. Contacts point to the missing evasive action (stop-only response) and to late
detection at close range, not to the drone driving into the target.

## Limits

DEV, 8 seeds × 8 envs per arm, source cohorts concurrent-host LIMITED_VALIDITY; arms share scenes and many identical
post-acquisition trajectories. Labels are rule-based on logged fields; the obstacle-near threshold (1.0 m) and the
exploratory split are judgement choices. The filter's binding constraint is not logged. Teacher only (true target
state in OBSERVE/FINAL); the deployable student is not measured. Two analysis-script attempts are preserved outside
Git (print error; a contact without acquisition was first skipped); neither changed a label or count. Raw archives
unchanged; external outputs and hashes in `/home/fair/motar_tmp/post_acq_decomp_20261204/SHA256SUMS`.
