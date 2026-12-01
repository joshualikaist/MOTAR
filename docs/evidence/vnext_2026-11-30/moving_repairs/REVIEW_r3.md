Two P2 findings prevent acceptance:

- **P2 — Zero timestep silently commits NaN velocity.** In `GTRouteTarget.step`, `cfg.validate(0)` passes. With an initialized target, displacement divided by zero produces NaN velocity; acceleration and heading comparisons against NaN are false, while the unchanged position passes clearance certification. The method returns NaNs without recording a failure. Require a finite, strictly positive `dt` before route extension or arithmetic, and add a regression.

- **P2 — Completed route prefixes eventually exhaust the primitive buffer.** `_extend_routes` keeps appending to `_raw`, and `_load_route` rebuilds the entire historical route. Neither removes traversed primitives or rebases `s`. Once the accumulated route exceeds `max_route_pts`—4096 by default—otherwise valid continuing motion aborts with “target route primitive buffer exhausted or degenerate.” Trim completed prefixes while preserving the current primitive, tangent, and braking lookahead; test repeated extensions with a small buffer.

By inspection, tangent fillets, the conservative rounding budget, backward/forward speed envelopes, intervening-node corner checks, and swept clearance certificates are internally consistent. Lookahead includes braking distance and checks current-carrot continuity after rebuilding. Ordinary planning and execution-certificate failures are sticky and explicitly abort. The 3.5–9-second setting is a sampled goal-distance prior, not a realized straight-duration guarantee.

Review scope: supplied source text only. No tools, runtime/tests, GPU, training, or independent hash verification. The imported route planner and externally handled attitude behavior were not supplied for review. Root usage: `USAGE_UNKNOWN`.
