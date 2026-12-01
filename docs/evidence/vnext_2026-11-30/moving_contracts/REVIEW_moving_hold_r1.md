# Independent read-only review — moving-target unit

Reviewer: Codex, inherited Codex model (exact provider model ID unavailable). Date: 2026-12-02 KST.

Scope: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, HEAD `92322e8cb3f426bb8039cc8e3eaa421659d541a3`; implementation range `7d0645e..92322e8` (core commit `75cb825`, wrapper commit `92322e8`). Read actual diff, AGENTS.md, latest WORKLOG, Beads ready state, D-2026-12-01-5 and D-2026-12-02-2, relevant implementations/tests and existing external moving-target audit. No tests, heavy compute, GPU use, repository edits, git mutation or process changes. Report written only in this own audit directory. Usage: USAGE_UNKNOWN; helper says the Dec-1 user 30% report is LAST_OBSERVED_NOT_LIVE, not a current allowance.

Verdict: **HOLD for moving-task readiness / C1′**. The source establishes useful moving-target plumbing, but it does not implement the accepted success rule and does not yet establish safe, successful closed-loop moving-target following. This is a source review, not a new measured gate result.

## Actionable findings

### F1 — P1: Success still implements the superseded task

`motar_vnext/outcome_reward.py:23-30,61-75`; callers `aerial_gym/task/navrl_task/navrl_vnext.py:1077` and `motar_vnext/bench.py:579`.

The current default remains success radius 0.70 m, hold 2.0 s, low-relative-speed gate, hold band to 0.85 m, detection share 80%, and a majority vote over the last second. It is not the D-2026-12-02-2 rule: engage within 0.60 m while visible / clear LOS, then follow for 1 s without contact and within the accepted band. Analytically, a continuous 0.65 m hold can be SUCCESS under current code, while a valid 1 s follow at 0.55 m cannot yet finish. SUCCESS also does not require that the rule latch actually engaged; `final_mode` is sufficient.

Implement the accepted event/hold semantics centrally and propagate the latch/engagement event if it is part of the rule. Add positive controls completing exactly the accepted one-second follow, and negatives for wrong engagement radius, contact, LOS/visibility loss and band excursion. Resolve the explicit latest user requirement of success within 0.60 m when encoding the hold band, rather than carrying the old 0.70/0.85 majority rule silently. Existing historical records must remain unchanged.

This gap is already candidly marked NOT implemented in the final WORKLOG entry; it is a current blocker, not a newly discovered regression caused by the wrapper commit.

### F2 — P1: New keep-out hold path does not match executed C-H / queued commands

`motar_vnext/safety_filter.py:343-349` versus `:630-655`; deployed command representation in `motar_vnext/pipeline.py:520-523`.

The new hold branch predicts `p + v*min(t,latency) + candidate*max(t-latency,0)`, a straight world-frame path. The actual C-H contract re-rotates a heading-frame command as yaw changes, and the obstacle rollout explicitly models yaw and the sent-command queue. The hold branch ignores both `yaw_rate_cmd` and `sent_cmds_H`. Since `either` permits a candidate when this branch is clear even if its correctly modelled brake path hits the moving target, an inaccurate hold prediction can override a real rejection. Turning near the target and latency with a nonconstant command history are the affected triggers.

Use a hold rollout with the same yaw, in-flight command chronology, latency and sampling convention as the obstacle rollout, changing only the continuation duration. Add positive and negative controls with nonzero yaw and nontrivial queued commands. The current `TargetKeepoutTest` is straight-line with zero yaw/no queue and does not cover this defect.

### F3 — P1: `either` combines safety claims for incompatible continuations

`motar_vnext/safety_filter.py:350-352,673-692`; comparable R5 combination at `:595-600`.

Obstacle checks certify the brake / finite-hold escape continuations; target keep-out accepts if *either* brake or unlimited candidate hold avoids the target. A candidate can therefore pass because brake clears obstacles and hold clears the target, even though brake hits the target and hold hits a measured obstacle/unknown boundary. There is no requirement that one continuation passes both checks, and no continuation choice is carried to execution. This is a false-feasibility class in the new rule, not a claim that a particular unrun Isaac episode collided.

Evaluate each continuation against both measured-map obstacle constraints and moving-target keep-out, then accept only a common valid continuation and implement its fallback semantics. If using a receding-horizon heuristic instead, record the limitation explicitly and add a combined head-on target + measured obstacle counterexample with a valid lateral escape positive control. Isolated target-only feasibility counts do not qualify joint safety/liveness.

### F4 — P1 requirement gap: Presence motion is not obstacle-bounded

`motar_vnext/belief.py:44-52,122-153`; `motar_vnext/pipeline.py:373-375`.

The region is the arena minus a permanent exclusion around the episode's initial vehicle position. Motion is a 3x3 average blur; reseeding is an unconstrained Gaussian masked only by that region. Neither has an obstacle transition constraint. Thus presence can pass through measured occupied walls, and a target can never receive presence in the initial exclusion even after legitimately flying into it later. Raising the blur coefficient to 1.5 is not a 1.5 m/s reachable-set bound: it diffuses mass to adjacent 1 m cells every 0.1 s and suppresses directed motion relative to a true moving track. The initial exclusion is appropriate as initial evidence, not a permanent moving-target impossibility.

Provide a motion/transition model constrained by available obstacle evidence and speed, with initial exclusions allowed to refill when reachable. Keep privileged route geometry outside the online actor path. Qualify wall-crossing, route-around-wall, directed travel and return-to-start positive/negative controls. The prior external audit already admits the diffusion limitation; obstacle-bounded learned motion remains open rather than completed.

### F5 — P2: A failed route initialization silently creates a static episode

`motar_vnext/moving_target.py:159-175,218-226,248`; wrapper `aerial_gym/task/navrl_task/navrl_vnext.py:1204-1211,1465-1471`.

Any failure to obtain a plan within the finite goal draws sets `active=False` and loads a zero-length route. It remains still forever because stepping uses `active` and never retries inactive starts. A route-safe point can still exhaust the finite draws; wrapper placement can also fall back to the original task goal if no new candidate is valid. The wrapper logs a static-fallback count but continues normal reward and SUCCESS classification. Consequently a nominal moving-target unit can include hovering episodes without the explicit test-only static switch.

Resample/retry or refuse/mark the episode invalid under a preregistered policy; do not count it as an ordinary moving episode. Add a forced-planning-failure negative case paired with a nonzero successful-route positive control. Existing DEV smokes observed zero start fallbacks; this finding is an untested reachable source path, not a claim they contained fallback episodes.

## Positive controls and evidence quality

The added controls are meaningfully non-vacuous in their narrow scopes: route tests require every target to move, check nonzero replacement-route counts, and show straight-line target collisions in the same scenes; FINAL gate tests admit the current moving case and reject it under the replay setting; latch tests verify matched-velocity output and show old-latch failure; keep-out tests preserve a head-on escape while rejecting stop/approach; wrapper tests require movement, bar clearance, nonzero critic velocity and a static replay control. Track velocity in the actor comes from the deployable KF (`pipeline.py:408-413`), and filter target state comes from that track (`:464-468`), while route GT is simulator-side. No direct new GT-actor input found in the inspected diff. Normal R6 uses measured map classes (`:475-476`), not the proposed predicted occupancy. This is static provenance assessment, not a new end-to-end GPU isolation measurement.

However, the 400-case fitted-response test starts with already matched velocity, uses a straight constant-velocity target, synthesizes track velocity algebraically, supplies uninterrupted detections, and omits the actual KF, 2-D turns/stops, map, filter, delay queue and reacquisition (`tests/test_vnext_moving_target.py:151-203`). Its accepted distance is still up to 0.70 m. It cannot qualify the accepted full task or disprove the current closed-loop failures.

Existing DEV bench results in `/home/fair/motar_tmp/vnext_20261201_codex/moving_target/AUDIT.md`, section 3, show the current moving implementation has 0/32 successes at 205 bars (6 contacts), and 0/32 at 20 bars (16 contacts), with frequent NO_FEASIBLE. These are prior CPU development observations, not new tests by this reviewer and not Isaac results. The source report says straight-line 1-D following passes while turns/stops/KF lag/filter stalls remain open. This distinction must survive handoff and readiness wording.

## Remaining boundaries

- Isaac target-motion behavior and cost are NOT_TESTED on GPU. Existing B0 and ordering results are historical static-target evidence; they do not qualify moving dynamics/schema v2. New approval and an appropriate plan/preregistration remain necessary by run type.
- Cruise-speed draws are correctly within 1.0–1.5 m/s and the ego cap is 2.0 m/s. Actual target speed includes ramps, corner slowdown and route-end stops; the tests require only a mean above 0.5 m/s and maximum at most 1.5. Acceleration and heading preferences are documented design choices; the prior audit reports acceleration spikes, so `a_max=1.0` must not be presented as a strict realized acceleration bound.
- D-2026-12-02-2's imitation pipeline, learned obstacle-bounded predictor, quadrotor shape, sky false depth, dynamic obstacles and fresh acceptance evaluation are not established by this unit. No C1′ readiness or acceptance PASS follows from these commits.
- Prior `LaunchResume.test_resume_and_no_overwrite` failure is recorded as pre-existing at `7d0645e`; it was not rerun or reclassified here. Historical full PUBLIC_CPU FAIL remains historical; this review makes no full-suite claim.

## Git Traceability

Branch: `vnext/dev`. Base SHA: `7d0645e` (review range). Reviewed HEAD: `92322e8cb3f426bb8039cc8e3eaa421659d541a3`. New Commit SHA: NONE. Changed Files: only this external report. Tests: NOT_RUN by instruction; read-only source review. Working Tree: clean at initial and final inspection. Remote Push: NO. Main Merge: NO. Raw/Checkpoint Integrity: no writes to source, raw, checkpoints or prior evidence. Other agents may continue after this snapshot.
