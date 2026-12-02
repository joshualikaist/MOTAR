# Open issue: the simulated target nearly stops and pivots at tight corners (2026-12-02)

- **Status:** OPEN. Design discussion with the user; not yet fixed.
- **Where seen:** WM-0A 2-D target generator (`~/motar_tmp/vnext_20261202_claude/wm0/motar_vnext/wm/scenes.py`), in every
  behaviour family (goal, patrol, wander, wall, eth, mixture). The repository generator `motar_vnext/moving_target.py`
  uses the same fillet and corner-slow-down design (D-2026-12-02-5; Codex D5 at `b643a89`), so it probably shares the
  behaviour. To be measured there after the dense-scene route fix lands.

## Symptom (measured, WM-0A audit, 12 seeds × 6 families)
- Where a corner's tangent fillet does not fit the free space, the speed profile drops almost to zero and the heading
  turns in place at the 45 °/s cap.
- Time below 0.3 m/s: 7–17 % per family, in stretches of up to about 6 s.
- Hard limits hold: max turn rate 44.9 °/s, |a| ≤ 0.99 m/s², 0 target–obstacle events.
- This violates the intent of D-2026-12-02-5 (no hover, no stops) and makes the target easier to find and re-acquire
  than the real drone would be.
- The ETH-shaped family's straight legs in clutter have a median of about 2 s, against 5.8 s in the ETH flight.

## Why it happens (mechanism)
- Constraints: turn rate ≤ 45 °/s and total acceleration ≤ 1.0 m/s².
- At speed v, the minimum turn radius is R_min = v / ω_max: 1.27 m at 1.0 m/s, 1.91 m at 1.5 m/s. Speed and turn
  radius are coupled through the lateral acceleration v²/R ≤ 1.0 m/s².
- A fillet needs free space of roughly R·(sec(θ/2) − 1) beyond the polyline vertex, plus the tracking margin of 0.75 m.
  In corridors narrower than this, the only feasible way to make the turn is to slow down until R is small enough. At
  sharp angles (θ > ~90°) in tight space that means nearly zero speed.
- The route planner chooses the path without knowing these kinematics: shortest or hugging polylines with sharp
  vertices. So infeasible corners are created first and absorbed by braking afterwards.

## Options to discuss (not decided)
1. **Kinematics-aware route planning.** Plan in (x, y, heading) with a Dubins or curvature-bounded lattice, or a hybrid
   A* with a minimum turn radius tied to the cruise speed. Routes then avoid corners that cannot be taken at speed,
   preferring wider detours. Cost: slower planning.
2. **Corner feasibility filter on goal choice.** Reject or penalise goals and legs whose polyline has a vertex that
   cannot be filleted at ≥ v_min (for example 0.7 m/s) within the free space. Cheap, but it biases target behaviour
   towards open areas.
3. **Local smoothing with clearance.** Optimise the path (an elastic band or a B-spline with a clearance constraint)
   before the speed profile, letting corners cut inside the 0.75 m tracking margin when clearance to the obstacle
   surface still exceeds the target size plus a safety distance. It needs a margin decision.
4. **Allow a speed floor with a turn-in-place exception only below a clearance threshold,** and report it as a
   behaviour ("slows at tight corners"). This matches some real pilots, but it must be measured against real data
   first. There is no ETH evidence of stops; the one flight was in open sky.
5. **Combination:** 2 for goal choice plus 3 for smoothing, with 1 kept as a later upgrade.

## Acceptance (proposed)
- Over at least 200 episodes per family on dense and sparse scenes:
  - time below 0.3 m/s < 1 %;
  - no stretch longer than 0.5 s;
  - turn rate ≤ 45 °/s and |a| ≤ 1.0 m/s² still hold;
  - 0 target–obstacle contacts;
  - leg and turn statistics closer to the ETH calibration (`~/motar_tmp/vnext_20261202_claude/RESULTS.md` Task B).
- The same check runs on the repository generator, after the dense-scene route-failure fix.

## Related
- D-2026-12-01-5, D-2026-12-02-3, D-2026-12-02-5.
- `docs/evidence/vnext_2026-11-30/moving_repairs/RESULT.md` (D5 implementation).
- WM-0A results: `~/motar_tmp/vnext_20261202_claude/wm0/out/WM0A_TABLES.md`, whose kinematics table reports the
  low-speed share per family.
