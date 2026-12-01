# F5 route failure repair — 2026-12-02

Author: Codex, inherited Codex model (exact provider ID unavailable). Root task: Beads motar-5la.16 (root claimed). Usage USAGE_UNKNOWN; inherited Dec-1 30% report is stale and not a live allowance.

Changed only `motar_vnext/moving_target.py` and new `tests/test_vnext_route_failure.py`. No staging, commit, WORKLOG/index edit, GPU use, raw/prereg/checkpoint modification. Other worktree edits belong to root/other workers.

Unsafe starts and exhausted initial planning no longer install a static fallback route. Reset raises RuntimeError with all failed environment IDs and specific reasons. End-of-route planning exhaustion also raises explicitly instead of returning a stationary target and retrying on later scored steps. A sticky failure map prevents catching the error and then continuing normal step/scoring; a successful reset of the affected environments clears it. A pending reason is recorded before initialization/replanning so a planning exception also leaves subsequent steps blocked. The legacy `start_fallback` receipt field is preserved and now counts rejected initialization, not accepted hovering episodes. Goal sampling, the frozen planner, route geometry and successful target dynamics are unchanged.

Validation, CUDA hidden, cores 2/3, nice 10, 24 GiB address-space cap, CPU limit 120 s, timeout -k 10s 120s:

- New failure/positive-control suite: 4 tests PASS, final run 0.027 s (see test_route_failure.log; actual log is authoritative).
- Existing RouteTargetTest: 2 tests PASS in 3.001 s (24 x 600 moving-target route steps, no bar contact, nonzero movement/replanning; test_existing_route_target.log).
- git diff --check for the two owned paths PASS.

The new suite covers unsafe start with a simultaneously accepted valid environment; initial goal exhaustion; route-end exhaustion; failure remaining sticky after the initial exception; successful reset recovery; real valid-route initialization, movement and route replacement. Exhaustion is deterministically injected by setting the admissible goal-attempt budget to zero in the test object, then restoring normal config for the valid recovery control.

Limits: no new end-to-end wrapper/bench test or GPU measurement. Any real scene whose finite goal draws cannot yield a route now aborts the DEV run; it is not automatically resampled or retried. Runtime logs must retain the exception, and a new authorized output unit/run is needed if a failed measured run is restarted. Partial batch reset may have initialized valid environments before the failure is raised; no step is allowed while failed environments remain. This repair does not address success semantics, target keep-out, moving belief or following performance.

Git Traceability: branch vnext/dev; base HEAD 92322e8cb3f426bb8039cc8e3eaa421659d541a3; new commit NONE; changed files the two paths above; tests 4 new + 2 existing PASS, no full-suite claim; owned working paths modified/untracked and intentionally left for root integration; remote push NO; main merge NO; raw/checkpoint integrity preserved. No owned running processes remain.
