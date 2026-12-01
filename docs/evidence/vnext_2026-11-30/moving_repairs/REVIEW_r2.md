Reviewed only the supplied full-source blocks and diff. SHA-256 values identify the packet; I did not independently recompute them or inspect root. No tools, tests, live-usage checks, or GPU work were performed. Root usage remains `USAGE_UNKNOWN`.

Remaining concrete findings:

1. **P1 — Moving-obstacle sweep can lose the vehicle’s starting position.**
   In `navrl_vnext.py`, `true_state()` returns `.to(...)` tensors without cloning, and `observe()` stores that position as `self.sim.p`. When the simulator updates an already matching device/dtype tensor in place, `judge()` reads the updated endpoint as `p0`. The sweep then omits the vehicle’s actual travel and can miss a collision. Store a dedicated cloned position at the start of the control interval. The supplied bench adapter replaces its position tensor, so it does not exercise this failure.

2. **P1 — Moving-obstacle collision chronology still includes a stale endpoint check.**
   `judge()` obtains `lo, hi = self.boxes(task)` at `self.t`, then checks the post-physics vehicle position against those pre-step obstacle boxes. The added relative sweep uses `t → t+dt`, but taking its minimum with the stale point clearance retains false crashes. For example, with obstacle half-width 0.30 m, obstacle x moving `0 → −0.015`, and vehicle x moving `0.500 → 0.475`, true swept clearance remains approximately 0.190 m. The stale endpoint calculation gives 0.175 m and declares CRASH. Use endpoint geometry at `t+dt` alongside the correctly preserved start state.

3. **P1 — The teacher’s obstacle oracle can omit an obstacle intersecting a continuation.**
   `scene.nearest_surface_distance()` selects only 32 bars nearest the mean of all queried points. Both oracle filter paths use this helper. With more than 32 bars, an obstacle near an outer portion of a candidate rollout can be omitted because other bars are nearer that shared mean. There is no certificate that omitted bars cannot intersect the rollout. Consequently, even the repaired joint continuation check can accept an obstacle-intersecting teacher candidate. Check all relevant bars in chunks, or establish a conservative exclusion bound.

4. **P2 — Rotated quad detections can be clipped while reporting `clipped=False`.**
   `detector_emulator.emulate()` now projects full rotated corners for width and height, but horizontal clipping still uses the fixed `cfg.clip_width_m` guard. In the wrapper that guard is 0.222 m; a square quad envelope rotated 45° can project substantially wider. The returned visible box may therefore be truncated at an image edge without setting the flag used by range estimation, FINAL transitions, and latch eligibility. Derive horizontal clipping from the projected physical envelope.

5. **P2 — Teacher latch telemetry always counts the student latch.**
   Teacher commands call `pipe.command(..., allow_latch=False)`, which clears `pipe.modes.latched`. Nevertheless, `bench.run_batch()` accumulates `latched_steps` from that student tensor. Outcome judgement correctly receives `teacher.latched`, so teacher results can contain latch-dependent SUCCESS while reporting zero latched steps. Count the teacher latch in teacher mode.

6. **P2 — The current ordering SUCCESS control cannot produce SUCCESS.**
   `vnext_order_run.py` configures `FINAL_060` with `latch=0`. The current `OutcomeConfig` selects `_step_follow()`, whose SUCCESS condition requires `stop_latched=True`. Thus this control cannot satisfy V4’s SUCCESS-realisation requirement, regardless of how accurately it holds 0.60 m. Supply an explicit control-only latch with the intended semantics, or explicitly select the historical outcome contract for historical replay.

7. **P2 — The ordering development bench still caps commands at 1.5 m/s.**
   `bench_task_class()` defines `_TC.max_velocity = 1.5`. Its installation bypasses `contract_problems()`, so this survives despite the declared 2.0 m/s environment contract. `VNextRuntime` then uses 1.5 for action scaling and command capping. This materially changes moving-target pursuit and prevents that adapter from validating the current command path.

8. **P2 — Known-bad reward analysis still substitutes the historical configuration.**
   Baseline recomputation correctly uses recorded `reward_config`, with the historical fallback when absent. However, `kb_table()` constructs every known-bad from `RewardConfig(first_detect_aligned=False)`. For current logs recording `True`, each known-bad changes alignment eligibility in addition to its named mutation. Those comparisons no longer isolate the stated defect and can change validity-gate results for the wrong reason. Derive each batch’s mutation from its resolved recorded configuration.

9. **P2 — Bench placement uses target support sampled too late.**
   `_place_target()` checks route-safe placement using the initial half-extents `[0.10, 0.10, 0.04]`, with support approximately 0.147 m. Quad dimensions are sampled afterward; their support can approach 0.158 m, and `mtgt.reset()` uses that larger support. A candidate accepted during placement can consequently fail route initialization. Sample the quad dimensions before placement and use the same conservative support throughout.

Several repairs are supported at source level: generic track-near occupied-hold erasure is absent; `BarScene.to()` preserves orientation and quad flags; projection uses unshrunk corners; placement operations are chunked; normal R5/R6 alternatives combine obstacle and target checks on the same generated continuation; and target motion includes vector-acceleration projection plus swept-step certification.

The teacher’s target-GT substitutions are gated by deployable confirmation in tracking modes, and its latch storage is separate. Joint target protection is nevertheless conditional: accepted teacher level `ORACLE` never checks the supplied target, while `R6_ORACLE` requires `r6_target_keepout=True`.

The launcher contains the requested C1 prior values and clearly labels the 1.1 kg reference as a translational surrogate with unmatched inertia/geometry. Vehicle installation and gain-reset implementation are present in the supplied sources; actual instance selection and live installation remain unverified. The 5° bound applies to the injected wobble vector, with acceleration-induced tilt added separately. None of these source observations constitutes runtime qualification.
