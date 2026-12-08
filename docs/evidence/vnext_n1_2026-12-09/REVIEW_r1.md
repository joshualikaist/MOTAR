# Pre-launch review: N1 (episode length, search-speed floor, moving obstacles off)

Reviewer: Claude Opus 5.5, 2026-12-09. Scope: scratch tree commits `25b95ff..1e4cde3` (7 commits, the base is
`25b95ff`, the baseline commit itself; `25b95ff~1` does not exist), `PLAN_N1_DRAFT.md/.json`, `N1_BENCH_CONFIG.json`,
`README.md`, `probe/`, the test logs. Nothing outside `review/` was written; no CUDA was used; CPU work ran on
cores 16-23 with the required prefix.

## Verdict: GO_WITH_FIXES

The code is sound for the data it will produce. Default-off behaviour is bit-identical to the baseline (verified
across trees, below). The draw-only mode is correct by construction in the production counter path, and its counter
test catches a known-bad implementation. One pre-registered reading rule is wrong, and it is the rule for the
user's question (Q3, "is a retrain needed?"). Because the labels are fixed before data, fix it before launch. The P2
items are cheap and should go in before launch too.

## What I verified (evidence in this folder)

1. **Default off = identical records.** `xtree.py` ran `bench.run_batch` (reference) and
   `bench_batched.run_batch_batched(rng='counter')` with the search-reward plan's reward/outcome/planner, moving
   obstacles 2 (default), 6 envs, 80 steps, once on `baseline_tree` (25b95ff) and once on `tree` (1e4cde3), in separate
   processes. Results (`xcmp.py`): all 72 (reference) and 73 (counter) baseline tensor keys are bit-identical. The only
   additions are `crash_class` and `path_m`. The prepared counter scene digest is equal. `asdict(cfg)` gains only
   `moving_obstacle_draws`.
   - Downstream readers of the new field:
     - `vnext_search_train.Backend._cell` compares only the reward/outcome/planner sub-configs.
     - `vnext_lab.compare` uses `per_env`, `scene_digest` and `observation_digest`, which are unchanged.
     - `SI.per_env` takes fixed keys, and `SRD.cell` copies only `watch_*` native keys into `per_env`.
     - `PREP.preparation_identity` hashes `asdict(cfg)`, so the cache keys change. That is harmless: the source
       identity changes anyway.
     - No in-tree code compares a whole-config or whole-result digest with a stored value (searched
       `config_sha|result_digest|asdict`).
   - What does change meaning: `vnext_hold_diagnosis.result_digest` / `full_result_digest` and the lab's
     `NativeCapture` npz now include the two new keys, so they cannot be compared with pre-port records (P3-5).
2. **Draw-only.**
   - `join_dynobs` returns the same concatenation the old code built. In "on" mode, `scene.bar_xy` is the same object
     as before. `GTRouteTarget.reset` and `target_tape` copy the geometry to numpy at reset, so later in-place
     updates of the moving bars never reach the route. That makes the draw-only route equal by construction.
   - `_tape_one` uses only `moving_target_cfg`, `arena_half_m`, `dt` and the seed, so the different `cfg` does not
     matter. `validate_prepared` expects `num_bars + moving_obstacles` bars and `dynobs is None` for draw-only.
   - The loop, rendering, `surface_class`, `crash_class_counts` and the realism record all key on
     `cfg.moving_obstacles` / `dynobs is not None`. Nothing is simulated, rendered or counted in draw-only.
   - `sky_false_ranges` draws a fixed number per step, so the realism stream position is equal after setup.
3. **Mutation tests** (`mut1.diff`, `mut2.diff`, logs):
   - Bad implementation 1, which drops the route keep-out in draw-only: `test_counter_scene` FAILS (good).
     `test_reference_bench_and_legacy` PASSES (it does not detect it).
   - Bad implementation 2, one extra `g_real` draw in the draw-only reference bench (stream shifted): all 3 tests PASS.
4. **Floor.**
   - It acts only in `PA.SEARCHING_MODES = (SEARCH, RE_SEARCH)`, on `v_des` just before `pipe.command`, in both
     benches.
   - The policy request is O-frame (`AC.actions_to_request`). The zero-speed fallback uses `out.yaw`, the same yaw as
     the action conversion.
   - `command_requested` (`u_pol`) records the floored request.
   - No training caller passes the keyword, and `SRD.cell` passes it only when it is not None. It cannot leak into
     training.
5. **Lab.**
   - Loading fails closed: the weights SHA is checked before `torch.load`, `load_state_dict` is strict, and the
     loaded actor digest is checked. Kind `full` goes through `RC.load_full`'s SHA check.
   - `--resume` requires the same description (which includes all `--param` values), spec SHA, lab SHA, selection,
     smoke mode/steps and source SHA. It re-hashes completed RESULT.json files.
   - Resume keeps the first attempt's `kernel_before`, so `final_status` turns any change between attempts into
     HOST_FAULT.
   - Actions are deterministic and nothing reads the global RNG, so resumed cells equal uninterrupted ones.
   - The parity references resolve to `run/<ARM>/validation_k36_<ARM>_{i}/RESULT.json` (`RC.event_id` + `evaluate_cells`).
   - The CTRL reward used for the SEARCH parity arm does not enter `compare()`.
6. **Analysis.**
   - Success-by-T counts a success only if `t_end <= T`.
   - The length-rule arithmetic is correct: `curve[T] >= curve[120] - 0.25*gain` is the same as capturing 75 % of the
     gain.
   - Exact McNemar is correct. The bar test is `>` 10 %, so equal passes, as D-2026-12-09-1 requires.
   - Under watch_v1, SUCCESS overrides TIMEOUT on the last step, so the prefix outcome logic is sound.
7. **Run-time limits.** `compute_timeout_s` 1800 per cell is comfortable: about 290 s per 1,200-step cell.
   `per_batch_timeout_s` is 1800.
8. **Tests at HEAD.** `test_vnext_n1_analyse.py`: 10 tests OK (rerun). I did not rerun the 470-534 s bench modules;
   I relied on the logs.

## Findings

### P1-1: the retrain reading rule ignores direction, and its test encodes the wrong reading

- **Where:**
  - `tools/vnext_n1_analyse.py:342-352` (`reading()`, `moving_on_vs_off`);
  - `tests/test_vnext_n1_analyse.py:207-213`: the M2 arm gets 8 `moving_obstacle` crashes, and the test expects
    `RETRAIN_INDICATED`;
  - `PLAN_N1_DRAFT.json` `reading_rules_dev.retrain`, and the plan .md "DEV reading rules".
- **Failure scenario 1:** CTRL_60_M2 (obstacles on) has crashes on moving obstacles, which cannot happen in CTRL_60.
  Or it loses successes to them. Then the on−off difference excludes 0, and the label says RETRAIN_INDICATED.
  - In fact, removing the obstacles made the trained policy better, which is evidence against a retrain.
  - This is the most likely data pattern, so the headline answer to the user's Q3 would probably be wrong.
- **Failure scenario 2 (the other side):** `RETRAIN_NOT_INDICATED` is issued whenever all CIs contain 0. With about
  256 episodes per density, the resolution is about ±5-6 pp for success. My simulation, at 20 % discordance, gives
  a mean CI width of 11 pp. For collisions it is about ±2-2.5 pp.
  - Four tests run without correction, but this rule fires on non-significance, so the label reads absence of
    evidence as evidence of absence.
- **Fix (before data):**
  - Make the rule one-sided on degradation: RETRAIN_INDICATED only if, at some density, off is worse than on.
    That means success_off < success_on, or collision_off > collision_on, with the paired test significant in that
    direction. Also issue it if CTRL_60's combined collision rate is above 10 % at a density.
  - Report the collision comparison twice: all collisions, and excluding crash class `moving_obstacle` (the
    like-for-like static-bar measure).
  - Replace `RETRAIN_NOT_INDICATED` with `NO_DEGRADATION_DETECTED`, and add `INCONCLUSIVE` when the degradation-side
    bound exceeds a margin declared now (for example 5 pp success, 3 pp collision).
  - Update the test so that on-arm moving-obstacle crashes do **not** give RETRAIN_INDICATED, and add a test where
    the off arm is worse.

### P2-1: the "exact paired 95 % CI" is not exact for the difference, and it fails on one-sided discordance

- **Where:** `tools/vnext_n1_analyse.py:58-67`; plan `measures.moving_obstacles`; README.
- **The problem:** it is the Clopper-Pearson interval of only_a/m, scaled by the observed m/n, which treats the
  discordant share as known. Its zero-exclusion is the exact McNemar test, so the decisions stay valid, but its bounds
  are not.
  - When only_b = 0, the upper bound is exactly m/n.
- **Simulated coverage** (`paired_ci_coverage.py`, n = 256, 4,000 reps):
  - p10 = .05, p01 = 0: **48 %**. This is exactly the moving-obstacle collision pattern.
  - p10 = .03, p01 = .01: 91 %.
  - Balanced cases: 95-98 %.
- **Fix:** report a Tango score or Newcombe hybrid-score interval for the magnitude (keep the exact McNemar p for the
  decision), or rename it "conditional interval (decision-equivalent to exact McNemar)". Either way, report the
  per-density detectable difference.

### P2-2: the environment card is incomplete (the user's explicit-card rule)

- **Where:** `PLAN_N1_DRAFT.md` "Environment" / `.json` `environment`.
- **Missing elements:**
  - **Target start placement:** `hidden = "occluded"`, so the target starts behind a bar, with line of sight from the
    start blocked (`bench.py:190, 422`).
  - **The target appears in depth:** `depth_target_range: true`.
  - **The watch_v1 success definition:** r 0.4-0.8 m, `watch_s` 1.0 s counted cumulatively, 8 px margin,
    corner LOS, near 1.0 m.
  - **The moving obstacles still in the parity arms and Q3:** a 0.3 m cylinder, 3 m tall, ±0.6 m sine at 0.25 rad/s
    (≤ 0.15 m/s), rendered in depth and collision-tested; the target route keeps a 0.95 m swept box from them. These
    are exactly the implementer priors the user objected to on 12-09.
  - **Vehicle speed caps:** fixed cap 2.0 m/s, policy vmax.
- **Sensor line:** "top 19 rows invalid" is at full resolution (468 rows). At the stated 78 × 58 it is 2 rows
  (`top_invalid_frac` 0.0406).
- **Decision ID:** the 10 % bar is cited as D-2026-12-08-3. It should be D-2026-12-09-1 (obstacle + target combined),
  which corrects it.

### P2-3: Q3's pairing (same target route with obstacles on and drawn only) is checked on only 1 of 4 cells, never at run time

- **Where:**
  - `probe/dynobs_off.py`: draw-only was compared only on 142001/170/0, 128 of 512 episodes.
  - `tools/vnext_success_replay.py:586-594` records no tape digest.
  - `scene_digest` cannot be used, because it includes the bars and moving obstacles, which differ by design.
- **Failure scenario:** a port or merge slip that changes the route keep-out in draw-only would make CTRL_60 a
  different scene set. The Q3 discordance would then mix route changes with obstacle effects, and nothing would flag
  it.
- **Fix:** add a per-env tape digest (P, V, fail) to `per_env_extra`, and have the analysis require equality between
  each `X_60_M2` / `X_60` pair. Also require the 601-point prefix equality between the 60 s and 120 s tapes. Or run
  the draw-only probe on all 4 cells before launch: about 10-15 min of CPU.

### P2-4: the reference-bench draw-only test does not prove its claim

- **Where:** `tests/test_vnext_n1_eval.py:191-216`.
- **What the mutation tests show:** both known-bad implementations pass it (point 3 above). This does not affect the
  N1 data, which is counter mode, and the counter test catches the route mutation.
- **The overstated claim:** the plan's validity text and README item 3 say "CPU tests show ... reference bench ...
  shared realism generator ... drawn identically".
- **Fix:** capture `g_real.get_state()` after setup (a monkeypatched `REAL.sky_false_ranges`, or the
  `simulation_hook`), and compare on with draw-only. Run the route comparison over enough envs and steps to diverge,
  for example 16 envs × 300 steps. Or soften the claim to cover counter mode only.

### P2-5: the reviewed code is the scratch tree; the launch runs a port

- **Where:** plan `code.commit`.
- **Masked tests:** `test_canonical_docs`, `test_experiment_index`, `test_vnext_design_page` and
  `test_vnext_search_memory` could not run in the scratch (no `results/` or `field_data/`, missing history). A
  failure that N1 causes there is hidden by the 21 "environmental" failures.
- **Docs:** `docs/CODE_MAP.md:82` lists the lab specs (N1 is missing). `CODE_MAP.md:140-143` asks for a re-check of
  any diff to `tools/vnext_lab.py`. The pending cleanup series (`~/motar_tmp/cleanup_audit_20261209/patches`) touches
  no N1 code file.
- **Fix:**
  - After the GPU run ends, port onto `vnext/dev` and confirm that `git diff` equals `N1.patch`.
  - Rerun `test_vnext_n1_eval`, `test_vnext_n1_analyse` and `test_vnext_lab`, plus the 4 masked modules, on the
    ported head.
  - Add N1 to CODE_MAP.

### P3 (minor)

1. **The smoke prefix gate is vacuous** (plan `smoke.after`; `vnext_lab.py:527`). `--smoke-steps 700` applies to every
   arm, so the smoke CTRL_60 and CTRL_120 are both 700-step runs of the same config. "Prefix must read EQUAL" then
   shows plumbing only. Say so in the plan.
2. **Route-failure exclusion differs by one step between the cell and the analysis.**
   - The cell uses `fail_step <= steps` (`vnext_success_replay.py:512`). The analysis uses `fail_step < T/DT`
     (`vnext_n1_analyse.py:134`) and ignores `per_env.prior_route_excluded`.
   - An episode with fail_step == 600 is ROUTE_FAIL in the 60 s cell but counted at T = 60.
   - The probe found 0 failures, so nothing changes now. Add an assertion that `prior_route_excluded` agrees, or
     align the rule.
3. **The KM `sighted_by` extrapolates the plateau.** It reports 75/90/120 s for 60 s arms (`vnext_n1_analyse.py:99`).
   Mask it beyond the arm's horizon in the JSON.
4. **Plan text errors.**
   - `limits[2]` says the prefix is "checked ... on the GPU parity arms". It is checked on CTRL_60 vs CTRL_120.
   - `also_reported` promises "the same labels at T = 60 for the floor". The analysis computes only the comparisons,
     not labels, at T = 60.
5. **Whole-result digests change across the port.** `vnext_hold_diagnosis.result_digest`, `full_result_digest`
   and `NativeCapture` npz now include `crash_class` and `path_m`. State this in the port commit.
6. **The lab's module-path guard misses the benches.** It does not include `motar_vnext.bench` / `bench_batched`
   (`vnext_lab.py:419-421`). A stale import would still fail loudly on the new keyword or config field. Add them for
   clarity.
7. **Preparation timeout.** 1,200 s per preparation is enough for the probed 100-280 s with the geometry cache. The
   dynobs probe recorded 982 s once, on a loaded host without the cache. Watch the first 120 s preparation.
8. **Open question 4 (safety-stopped arm)** must be resolved by reading the run's STATE before launch. The K24 `full`
   load into a search-train updater is exercised only by the smoke. That is acceptable, because it fails closed.

## Answers to the specific questions

- **Item 1:** yes, bit-identical apart from the two declared additions (verified). No reader breaks. Whole-result
  digests and NativeCapture files change (P3-5).
- **Item 2:**
  - Counter mode: correct by construction, and the test is discriminating for the route keep-out.
  - Reference bench: correct by code reading, but the test is not discriminating (P2-4).
  - Runtime evidence of the pairing is missing (P2-3).
- **Item 3:** correct. It is SEARCH/RE_SEARCH only, before latch, caps and filter, default off, and absent from every
  training path.
- **Item 4:** correct. Loading fails closed; resume refuses a changed spec, parameters or head and never duplicates
  or mixes cells. The parity arms compare per_env, scene digest and observation digest against the run's
  `validation_k36` folders.
- **Item 5:** holds by construction: per-env tapes generated step by step, counter RNG keyed by step, `episode_s`
  used only for the loop bound and the initial t_end. The CPU test passed (n = 2). The GPU analysis rechecks all
  512 episodes, including observation hashes and commands. That is adequate.
- **Item 6:**
  - Success-by-T and the McNemar test are correct.
  - The paired CI is conditional, not exact (P2-1).
  - RETRAIN_NOT_INDICATED / RETRAIN_INDICATED is not a sound reading (P1-1).
  - The combined collision bar per density is correct.
- **Item 7:** the arm table matches the spec. The environment card is incomplete (P2-2). Resources are consistent:
  8,700 s estimate, 18,000 s hard limit, 0.3 GB of disk.
