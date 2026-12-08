# Code map (vNext line, 2026-12-08)

What code exists, what the current research line actually runs, and what is history. Read this before reviewing a
vNext change: it replaces re-deriving the call chain from the sources. File and line counts in sections 1–3 are
tracked files at `3906587a` (2026-12-09); the transitive-load estimate in section 1, section 6 and the folder counts
come from the read-only inventory at `4b68ff48` (2026-12-08). Status labels:

- **CURRENT**: run by the watch_v1 line now.
- **LIBRARY**: a module whose own `main()` belongs to a finished experiment, but whose functions the current line
  imports. Do not delete.
- **IDLE**: the Isaac Gym / rl_games C1 path; not run now, still wired into `tools/train_vnext_c.sh` and
  `aerial_gym/.../navrl_vnext`.
- **FINISHED**: used by one completed experiment; kept because receipts or tests cite it.
- **FROZEN / HOLD** (outside vNext): pinned by tests, receipts or a user decision; never move.

## 1. At a glance

| Place | Python files | Lines | vNext part |
| --- | --- | --- | --- |
| `motar_vnext/` | 36 | 15,096 | all |
| `tools/` | 444 | 153,906 | 27 `vnext_*` files, 14,694 lines; `vnext_lab_specs/` 5 files, 210 lines |
| `tests/` | 380 | 111,100 | 58 `test_vnext_*` files, 19,714 lines |
| `aerial_gym/` | 255 | 62,132 | simulator fork; vNext loads 4 files by path |
| `~/motar_tmp/vnext_*` (outside Git) | 59 folders | — | one driver script per experiment |

- Full `PUBLIC_CPU` suite at `7dcf34f2`: 5,413 tests, 1,841 s, 31 failures and 15 errors (45 ids), the recorded
  baseline in [`PROJECT_STATE.md`](PROJECT_STATE.md), *Known problems*. `--family vnext` at `641bdb06`: 895 tests,
  894 s (WORKLOG).
- A vNext experiment driver transitively loads about 19,500 lines (40 files), listed in section 2.

## 2. What a vNext experiment runs

```
experiment spec  tools/vnext_lab_specs/<name>.py (20-110 lines: actor, arms, references, recorders)
└─ tools/vnext_lab.py               runner: source/spec checks, guards, scene store, actor digest,     CURRENT
   │                                cell loop, parity, kernel counts, LAB_SUMMARY.json
   │  (before 2026-12-08 each experiment had its own driver calling the chain below directly, e.g.
   │   ~/motar_tmp/.../run_port.py, docs/evidence/.../run_g0.py; those records are unchanged)
└─ tools/vnext_watch_train.py      625   plan, reward/outcome/planner config, NativeBackend    CURRENT
   (tools/vnext_search_train.py   936   two arms CTRL/SEARCH from the k24 state; subclasses its
    NativeBackend per arm and reuses its reward audit and watch metrics; D-2026-12-08-2)        CURRENT
   ├─ tools/vnext_reward_contrast.py 999 load_full, configure_resources, NativeBackend base    LIBRARY
   ├─ tools/vnext_success_replay.py 1233 cell() = one evaluation cell, PPORequester, guards    LIBRARY
   │   └─ tools/vnext_student_imitation.py 1481 source_state, determinism, bench_cfg        LIBRARY
   ├─ tools/vnext_scene_preparation.py 499 prepared-scene cache (subprocess, hashed)          CURRENT
   └─ motar_vnext/bench_batched.run_batch_batched                                             CURRENT
        per step:  pipe.step(frame)  →  requester_hook(step, out, pipe, sim)  →  pipe.command(...)
                   →  dynamics, outcome, reward  →  transition_hook(step, snapshot)
        pipe = gpu_port.BatchedPipeline (subclass of pipeline.VNextPipeline)
               perception → local_map → belief → track → planner_a.ModeMachine → sub-goal → obs_builder
               pipe.command: STOP-HOLD latch, SCAN, caps, safety_filter (R6), ALT_HOLD
```

A new evaluation experiment on a trained actor is a spec, not a driver: `Arm(name, cells, planner=..., filter=...,
command='policy'|'planner'|'spin', reference=..., must_match=...)`, plus optional read-only `Recorder`s (per-step
observers; examples: `NativeCapture` in the runner, the G0 belief recorder in `search_v1_g0.py`). Show a spec with
`python -B tools/vnext_lab.py <spec> --list`. Underneath, the runner uses the same hooks the old drivers patched:
the requester (the actor; its command replaced for scripted arms), `SRD.cell(planner_cfg=...)` and a wrapper around
`SI.bench_cfg` for filter settings. Files loaded by path from `aerial_gym/`: `target_route_planner`,
`speed_governor`, `vnext_network`, `navrl_action_models`.

## 3. `motar_vnext/` by layer

| Layer | Files (lines) | Status |
| --- | --- | --- |
| Scene and sensors | `scene` (211), `geometry` (141), `detector_emulator` (244), `realism` (112), `moving_target` (1308) | CURRENT |
| Per-step pipeline | `pipeline` (643), `local_map` (274), `belief` (384), `obs_builder` (307) | CURRENT |
| Decisions | `planner_a` (1089: ModeMachine D, LocalMotionA E, teacher A), `safety_filter` (1016: S0…R6) | CURRENT |
| Episode loop and judge | `bench` (930, CPU reference), `bench_batched` (961, GPU), `outcome_reward` (832) | CURRENT |
| GPU port | `gpu_port` (919, subclasses without host syncs), `rng` (115, counter RNG) | CURRENT |
| Learning | `imitation/success_replay` (586, native PPO), `imitation/student` (233), `imitation/actions` (57), `imitation/reward_diagnostics` (45) | CURRENT |
| Imitation (BC/DAgger) | `imitation/{bc, dagger, dagger_batched, dataset, privilege, teacher}` (1,223) | LIBRARY (student T1 lineage) |
| Infra | `diag` (21), `segment_certificate` (345) | CURRENT |
| Isaac C1 | `warp_integrate` (252), `x1_memory` (1165; navrl_vnext uses its drift model) | IDLE |
| Finished | `x2f` (515), `imitation/hold_diagnostic` (169), `imitation/nmf_belief` (571, needs `motar_vnext.wm`, which was never committed; the reviewed source copy is `~/motar_tmp/vnext_nmf_repair_20261202/source/`), `imitation/opt_belief` (398) | FINISHED |

Pairs to keep in step (equivalence is held by tests only): `bench` ↔ `bench_batched`, `pipeline` ↔ `gpu_port`
(`test_vnext_gpu_port`).

## 4. `tools/vnext_*` by status

| Status | Files |
| --- | --- |
| CURRENT drivers | `vnext_lab` (+ `vnext_lab_specs/`: `k24_port_check`, `k24_rule_ab`, `k24_contact_replay`, `search_v1_g0`, `n1_episode_length`), `vnext_watch_train` (train), `vnext_search_train` (train, two reward arms), `vnext_watch_eval` (evaluate), `vnext_training_dashboard`, `vnext_n1_analyse` (reads `n1_episode_length` runs) |
| LIBRARY | `vnext_reward_contrast`, `vnext_success_replay`, `vnext_student_imitation`, `vnext_scene_preparation` (+ `tools/runtime_fingerprint.py`) |
| IDLE (Isaac C1) | `vnext_entry`, `vnext_run_guard`, `vnext_bc_check_ckpt`, `vnext_display_budget` |
| FINISHED | `vnext_x1_run`; `vnext_x2f_run`, `vnext_x2f_analyse`; `vnext_b0_run`, `vnext_b0_warp_gpu`, `vnext_tgt3_compare`; `vnext_filter_v2_bench`; `vnext_reward_order_check`; `vnext_order_run`, `vnext_order_analyse` (tests load it by path); `vnext_bc_bench_validate` (hash-pinned by `vnext_entry`); `vnext_wm0_factorial_analyse`; `vnext_nmf_collision_gate`; `vnext_hold_diagnosis` |

## 5. Known duplication (candidates for a shared module)

| What | Copies |
| --- | --- |
| Evaluation-cell loops | 5: `success_replay.cell` (the shared one), `watch_eval.run_cell`/`teacher_cell`, `hold_diagnosis.run_cell`, `student_imitation.run_eval_arm` |
| Training loops | 4: `reward_contrast.Runner`, `watch_train.Runner`, `search_train.Runner` (two arms; reuses `watch_train`'s cell path and audit), `success_replay.run` |
| Plan/config helpers | `check_plan` ×4, `plan_for_mode` ×4, `new_updater` ×5, `reward_config` ×4, `decide` ×4, `paired` ×3 (+ `train_spec` ×2: `search_train`'s list starts at its first update) |
| Provenance/IO helpers | sha256 ×7, exclusive write ×7, git state ×6, kernel-fault count ×7 (+ `compact_kernel_log`) |
| Statistics | `wilson` ×5, `mcnemar_exact` ×3 |
| Resource guards | 4 mechanisms (`vnext_run_guard`, `order_run`, `Watchdog`, `StrictWatchdog`) |
| External experiment drivers | k24 harness family (4 drivers, about 70 % identical) → 4 specs for `vnext_lab` (2026-12-08). Not ported: teacher-cohort runner copied 13× (65–95 % identical), GPU unit launchers about 15×, NMF runner packages |

## 6. Outside vNext: `tools/` families (412 files, 138,966 lines)

| Family | Files | Lines | Last change | Status |
| --- | --- | --- | --- | --- |
| `navrl_*` (Policy F era) | 85 | 41,282 | 09-11 | FROZEN: runtime SHA pins in `navrl_task.py`, receipts, launchers |
| Camera-only line (`cam*`, `camera_*`) | 47 | 20,943 | 11-28 | HOLD: separate lineage (AGENTS), launchers, ros2 |
| `sitl_*` | 27 | 13,598 | 11-12 | FROZEN: byte pin in `test_sitl_owned_session` |
| Paper / site / figures | 14 | 9,234 | 12-04 | FROZEN: manifest SHA pins |
| Renderer (`renderer_validation/`, RC, D8) | 49 | 9,219 | 09-14 | FROZEN: source manifests, byte comparisons |
| Perception + external datasets | 30 | 7,286 | 09-09 | archivable only as a unit (ARCHITECTURE cites one file) |
| October qualification (`h_r3`, `s_l1*`, `eq1*`, `e_l0`, `boia`, `occlusion`) | ~63 | ~15,100 | 10-19 | movable only with its tests and `motar_eval/` (reviewed plan) |
| Repo infrastructure (`run_tests`, `check_public_docs`, `agent_session`, …) | 20 | 3,491 | 12-05 | KEEP |
| `kroc2027`, `gr_*`, hooks/T-LOAD, `realveh/oakd`, `b1r`, `eth_ds5`, target-motion | 53 | 13,702 | 09–11 | FROZEN or HOLD (imports, receipts, user decision on B1-R) |
| Policy F misc, September audits, `archive/` | 23 | 4,976 | 09 | mostly FROZEN (aerial_gym code and launchers cite them) |
| Unreferenced (tier A: no test, receipt, doc, code or launcher names them) | 11 | 1,684 | 08–10 | archive candidates |

`motar_eval/` (58 files) and `ros2/` are not used by vNext; `ros1/motar_vnext_ros` is (gateway, tested by
`test_vnext_gateway_core`; `test_vnext_gateway_caps` ties its defaults to the simulation caps). Details and pins: `docs/cleanup/preserved_contract_paths.md`, `tools/README.md`.

## 7. Tests

- `tools/run_tests.py` discovers every `tests/test_*.py` into one process; profiles are `PUBLIC_CPU` (all but the
  `GPU_REQUIRED` ids), `GPU_REQUIRED`, `FULL_RESEARCH`.
- `--family vnext` imports only `test_vnext_*` plus the guard tests below (`FAMILIES` in `tools/run_tests.py`):
  the fast check while working on this line. The gate for `main` and publication stays the whole suite.
- Non-vNext tests that guard code vNext runs: `test_quiet_rl_io`, `test_navrl_import_origin`, `test_training_safety`,
  `test_ppo_update_safety`, `test_navrl_speed_governor`, `test_navrl_governor_lateral_knobs`,
  `test_navrl_target_route_planner`, `test_runtime_fingerprint`, plus the repository guards (`test_branch_policy`,
  `test_experiment_index`, `test_canonical_docs`, …).
- The other ~290 legacy test files test legacy features only.

## 8. Experiment folders outside Git (`~/motar_tmp/vnext_*`)

59 folders (2026-11-30 → 12-08). Patterns: the k24 replay harness (`vnext_watch_k24_*`, 3 drivers), the teacher-cohort
recorder chain (12-03 → 12-05, 13 drivers), GPU unit launchers (12-06 →), and NMF runner packages copied per
generation. Largest: `vnext_20261202_claude` 1.6 GB, `vnext_20261130` 1.3 GB, `vnext_revalidate_20261202` 533 MB,
`vnext_safety_filter_20261205` 500 MB, `vnext_codex_takeover_20261203` 384 MB. Couplings: the k24 drivers hard-code
`vnext_watch_train_20261208/run_r2` (the k24 checkpoint); every NMF runner boots `vnext_nmf_repair_20261202/source`.

## 9. For reviewers

Start from section 2. A new experiment that runs through `tools/vnext_lab.py` is reviewed as its spec, any recorder
in it and its analysis. The runner was reviewed independently (2026-12-08, rounds r1-r3) and reproduced the old
drivers' cells (WORKLOG 2026-12-08, `~/motar_tmp/vnext_lab_check_20261208/`); review it again only where a diff
changes `tools/vnext_lab.py` after that check.
