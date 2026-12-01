# ISAAC_ORDER — vNext Isaac scripted reward-ordering check and planner-A baseline (preregistration v3: fix-and-rerun after run2 ORDER_INVALID on V4)

- **Status: COMMITTED 2026-12-01, NOT_RUN, GPU_NOT_APPROVED.** Committed from the reviewed external draft
  `~/motar_tmp/vnext_20261201_codex/v3_prep/prereg_vnext_isaac_order_v3_DRAFT.md` (sha256 `60d3b2fe…`) with the pin table
  filled and the review r2 P3 wording applied. It authorizes nothing by itself.
- **Authorization: the user's renewed, explicit approval is required** for this v3 unit (Stage 0 on development seeds, then
  the interpreted stage on 63101-63103 / 63111 only if Stage 0 qualifies, including the new V4 stop rule). The v2
  approval (2026-12-01 ~14:02 KST) was single-use and was consumed by run2. No PPO, checkpoint evaluation or C1 GPU run is
  authorized by this file.
- **Basis:** this is the section-9 fix-and-rerun path of `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md` (v2,
  committed, immutable) after run2 (`docs/evidence/vnext_2026-11-30/isaac_order_run2/RESULT.md`, label `ORDER_INVALID`,
  V4: FINAL_075 realised SAFE_MISS in 0/122; independent results review r1 `REVIEW_results_r1.md`, PASS_WITH_LIMITS).
  **Everything in v2 stands unless a numbered change below replaces it.** The claim, the six items and their statistics,
  thresholds, coverage floors, known-bads, the bootstrap, the environment contract, the B0 receipt and the B0 source
  exceptions are unchanged. Run2's seeds 63001-63003 / 63011 are spent and never reused; run2 is never relabelled.
- **Source base:** `vnext/dev`, parent `c341258` plus the local v3 source/test commits `e95ec73` and `5f83a55` (review r1
  fixes) (runner, analysis, tests, WORKLOG only). The launch commit is the commit that contains this preregistration with its filled pin table.
- **Pre-run review:** independent pre-run review r1 (Claude Opus 5.5, fresh context) of `e95ec73` + this draft:
  **GO_WITH_FIXES** (`~/motar_tmp/vnext_20261201_codex/review_order_v3_prerun/REVIEW_prerun_r1.md`; P1-1 disk, P2-1
  compute rule, P2-2 mixed-length Stage 0 path, P3-1..6). "Review r1" below means this pre-run review unless it says
  results review. All findings are addressed in this revision (C3a, C5, C7, C9 B0 decision, §6, §7a). Re-review r2 of `5f83a55` + this
  draft: **GO**, no P1/P2 (`REVIEW_prerun_r2.md`; copies of r1 and r2 in `docs/evidence/vnext_2026-11-30/isaac_order_v3_prep/`).
- **Log-motivated changes (v2 section 9 step 2/3):** every change below was motivated by run2's logs or its review. This is
  allowed by v2 section 9 and is disclosed here; no run2 item is reread or reinterpreted.

## 0. What run2 showed (diagnosis; descriptive, from the logs)

- The v2 GT-scripted FINAL law (`tools/vnext_order_run.py` at `01dc7f9`, `FINAL_LAW`, `_final_speed`) computes
  v = min(0.5, sqrt(0.1² + 2·0.5·max(0, d − v_prev·0.2 − d_stop))) with **v_prev = the previous commanded speed** and
  latches a zero command once d − v_prev·0.2 ≤ d_stop.
- **Index alignment (resolved here).** Replaying the law from the logged inputs reproduces every logged command exactly:
  with d = `target_dist_prev[k]` (which equals `target_dist[k−1]` bit-for-bit in every alive step) and v_prev =
  ‖`u_policy[k−1, :2]`‖, the recomputed speed equals ‖`u_policy[k, :2]`‖ to 1.9e-7 over 4,166 (FINAL_060) and 3,810
  (FINAL_075) decision steps up to the stop. `u_policy` is logged in **m/s** (it is the wrapper's F input `u_f_in` = the
  O-frame `v_des` after caps, `navrl_vnext.VNextRuntime.command` → `pipeline._command`), **not** the normalised action.
  So the review's 0.154 m/s (median commanded speed at the step before the stop; p5-p95 0.108-0.196) is correct, and
  multiplying ‖u_policy‖ by 1.5 (0.230 m/s) is the units error; with v_prev inflated ×1.5 the latency term grows and the
  recomputed law falls to its 0.10 m/s floor, which is where the earlier 0.10-vs-0.23 mismatch came from.
  Script: `~/motar_tmp/vnext_20261201_codex/v3_prep/align_check4.py` (outputs in the v3_prep folder).
- At the step before the stop the measured horizontal speed is 0.437 m/s (median) versus 0.154 m/s commanded: the vehicle
  lags the commanded deceleration profile. The latency term anticipates 0.154·0.2 ≈ 0.03 m; the vehicle then travels a
  further ~0.19 m, so FINAL_060 rests at ~0.42 m and FINAL_075 at ~0.57 m (inside SUCCESS).
- **Speed-response model (development, fitted on run2's spent FINAL logs, never a result):** horizontal speed after a
  dead time of (delay + 1) control steps through two first-order lags with α = 0.35 and 0.5 per 0.1 s (≈0.23 s and
  0.14 s), RMSE 0.0176 m/s (delay 1, 162 envs) / 0.0171 m/s (delay 2, 222 envs) over the approach and post-stop steps of
  FINAL_030/060/075 (`fit_plant.py`, `plant_fit.json`). Effective response ≈ 0.6-0.7 s from decision to motion, which is
  why a 0.2 s commanded-speed latency term cannot work. On this model the v2 law reproduces run2 (SAFE_MISS control
  lands in SUCCESS; SUCCESS control overshoots its stop by ~0.15-0.18 m) — a CPU negative control in the test suite.

## 1. Changes versus v2 (exhaustive)

### C1. GT-scripted FINAL controls: closed-loop distance hold on the measured state (replaces v2 section 5 "GT-scripted FINAL approach")

- **Law** (`tools/vnext_order_run.py` `final_hold_speed`, constants `FINAL_LAW`): every step until the outcome or the
  timeout (no open-loop latch), with d the 3D GT centre distance, v_c the **measured** GT closing speed (true vehicle
  velocity projected on the vehicle-to-target line) and e = d − d_hold − v_c·T_la:
  command = min(0.5, k_p·e, sqrt(2·a_b·e)) m/s toward the target for e > 0, and max(−0.3, k_p·e) (back away) for e ≤ 0;
  T_la = 0.5 s, k_p = 1.2 s⁻¹, a_b = 0.4 m/s², approach cap 0.5 m/s (as v2), retreat cap 0.3 m/s. Direction: the
  horizontal GT bearing; yaw toward the GT bearing, gain 2.0, clamp 90 deg/s (unchanged). D forced FINAL by the committed
  switch (unchanged). GT is used only by the scripted requester, never as an actor input (unchanged contract).
- **Why this form:** measured-speed look-ahead with T_la ≈ the fitted dead time + lag removes the commanded-speed latency
  error; sqrt(2·a_b·e) is the braking-distance cap v²/(2a) with a derated a_b = 0.4 m/s² (run2's effective deceleration
  after delay was ≈0.75 m/s²); the linear k_p·e region and the back-off branch make it a hold, so any residual overshoot
  is corrected instead of latched. On the fitted model the hold is over-damped (approaches from above).
- **Hold targets** (`FINAL_HOLD_M`; behaviour ids are kept as historical names so that items, analysis and pairing are
  unchanged):

  | Id (historical) | Intended outcome | v2 stop | v3 hold target | Reason |
  | --- | --- | --- | --- | --- |
  | FINAL_030 | CONTACT (≤ 0.40 m) | 0.30 | **0.10 m** | steady crawl speed at 0.40 m ≈ k_p·0.30/(1+k_p·T_la) ≈ 0.23 m/s > the 0.15 m/s hold speed, so no stop-and-hold can complete before contact; faster last 0.2 m keeps KB7 sensitive (model I2a under KB7 −4.7 at 0.10, −3.8 at 0.20, −1.1 at 0.30) |
  | FINAL_060 | SUCCESS ((0.40, 0.70]) | 0.60 | **0.60 m** | **FINAL_060 stands for "stop at d* = 0.60 m, the reward's designed stop distance"**. Realised (over-damped) ≈ 0.61-0.63 m: 0.07-0.09 m inside 0.70, ≥ 0.2 m outside contact, and no overshoot-penalty charge (d ≥ d*) |
  | FINAL_075 | SAFE_MISS ((0.70, 0.85]) | 0.75 | **0.77 m** | realised ≈ 0.77-0.79 m, near the band centre 0.775 (≥ 0.06 m from both edges) |

- **Realisation, development evidence (never results):**
  - Fitted Isaac model (`robust_hold.py`, `robust_hold.json`; targets 0.30/0.60/0.775 there, 500 episodes each, d0 ∈
    U(1.4, 2.6), delay U{1,2}): nominal and ±30 % lag perturbation: CONTACT / SUCCESS / SAFE_MISS 500/500 each; SUCCESS
    terminal d p0-p100 0.608-0.625; SAFE_MISS 0.782-0.788. Stress (±50 % lag and one extra dead-time step): still 500/500;
    SUCCESS minimum d p0 0.526, SAFE_MISS minimum d p0 0.720. Test-suite model check with the actual targets
    (0.10/0.60/0.77, ±30 %): 96/96 each, SUCCESS median in [0.55, 0.65], SAFE_MISS in [0.75, 0.80].
  - CPU bench (real VNextRuntime, bench first-order dynamics τ 0.15-0.35 s), dev seed 69811, 205 bars, 16 envs × 600
    steps (`bench_final_probe.py` output): FINAL_030 16/16 CONTACT (terminal 0.379-0.399); FINAL_060 16/16 SUCCESS
    (0.602-0.626); FINAL_075 16/16 SAFE_MISS (0.771-0.783). Launch-path S_F smoke: section 6.
  - The CPU bench cannot reproduce Isaac's Lee-controller/PhysX response; Isaac realisation is decided by V4 in Stage 0
    (C3) before any interpreted seed.
- **FINAL_CYCLE** keeps its schedule (GO until d ≤ 1.6 m, RETREAT 0.5 m/s until d ≥ 2.6 m, 5 cycles, HOLD at 2.5 m); its
  GO phase uses the same hold law toward 0.60 m. In GO the command is 0.5 m/s in both v2 and v3 (e > 0.7 m when d > 1.6 m
  at v_c ≤ 0.5), so the cycle is essentially unchanged; run2 Stage 1 realised ≥ 3 cycles in 117/122.
- `stop_step` / `PHASE_STOPPED` now mark the first decision with e ≤ 0 (bookkeeping only); with the over-damped hold it
  often stays −1. No item or validity rule reads it.

### C2. V4 adds a realised-distance margin (v2 section 8 V4, stricter)

V4 as in v2 (FINAL_030/060/075 realise CONTACT / SUCCESS / SAFE_MISS in ≥ 90 % of included episodes; FINAL_CYCLE ≥ 3
cycles in ≥ 90 %; S_F placement ≥ 120/128) **and** the median terminal centre distance of the episodes that realised the
intended outcome lies at least **0.03 m inside** the band: FINAL_060 ∈ [0.43, 0.67] m, FINAL_075 ∈ [0.73, 0.82] m.
The analysis also reports p0/p5/p50/p95/p100 of terminal and minimum distances for each control. Reason: run2's FINAL_060
passed V4 at 0.42 m (14 mm from contact) while its overshoot penalty dominated I2b and I6 (review F3); a control on a band
edge must not pass V4.

### C3. Stage 0 stop rule for control realisation (v2 sections 12.4/12.6)

- Stage 0's four FINAL controls (FINAL_030, FINAL_060, FINAL_075, FINAL_CYCLE; `STAGE0_FULL_LENGTH`) play **whole 600-step
  episodes**; the other 8 Stage 0 batches keep the 120-step prefix. The Stage 0 analysis computes V4 exactly as Stage 1
  does (including C2). **Stage 1 (here: the interpreted stage `v3`) is refused by the runner unless the Stage 0 summary has
  V1, V2, V3 and V4 true** and Stage 0's recorded per-batch step map matches (`qualification_problems`). A V4 failure in
  Stage 0 ends the unit before any interpreted seed is used: record, diagnose, new dated file.
- Why full length: SUCCESS / SAFE_MISS need approach (~4 s) plus settle plus the 2 s hold (model and bench: 30-80 steps),
  but FINAL_CYCLE's ≥ 3 cycles need ~150+ steps; whole episodes avoid a censoring rule.
- **Compute effect (INFERRED from run2's measured largest non-planner step 0.136196 s and v2's 30 s build allowance):**
  the four batches add at most 4 × 480 × 0.136 s ≈ 4.4 min (the three stop controls end in ~5-8 s of sim time, so less).
  Stage 0 projection: 5 × (30 + 120·0.136) + 3 × (30 + 120·0.136·2.5) + 4 × (30 + 600·0.136) ≈ 890 s ≈ 14.8 min, plus
  cool-down waits (C5). **Disk effect:** at most 4 × 128 × 480 × 102 B ≈ 25.1 MB more raw (Stage 0 maximum now
  (8·120 + 4·600)·128·102 B ≈ 43.9 MB uncompressed); run2's compressed full-length FINAL logs were 1.0-3.7 MB per batch.
- Stage 0 wall cap: **40 min** (v2: 30 min), to hold the full-length batches and the in-runner cool-down.

### C3a. Stricter Stage 0 V4 floor (review r1 P3-3)

In Stage 0, each of FINAL_030 / FINAL_060 / FINAL_075 / FINAL_CYCLE must realise its control in **≥ 95 %** of included
episodes (`STAGE0_V4_MIN_SHARE`; the interpreted V4 floor stays 90 %), in addition to V4 holding (with the C2 margin).
Reason: a marginal Stage 0 pass (90-93 %) could still produce `ORDER_INVALID` in the interpreted stage and burn its seeds.
Residual risk, stated: run2's S_F episodes lost ≈ 3 % to bar crashes on the way in (4/122), so the realistic ceiling is
≈ 96-97 %; a Stage 0 refusal at 95 % costs a new dated file and approval, but no interpreted seed. Implemented in
`qualification_problems` (reads `analysis.json` V4 shares after the hash check).

### C4. Stage 0 development seeds

Stage 0 uses **development seeds 69721 (S_H) and 69731 (S_F)**, never run on Isaac (v1/v2 used 69701/69711, disclosed
in v2 section 17.3). Disclosure: after review r1, the CPU bench `--stage stage0` smoke (section 6, review r1 P2-2) ran these
seeds on the **bench backend** (2 envs, 60 bars, first-order bench dynamics, different scene generator from Isaac); that
smoke informs nothing about Isaac layouts and no constant was changed after it. The controller constants were fitted on run2's spent interpreted logs (63011) and checked on bench dev
seeds 69801-69811, not on any v3 seed.

### C5. In-runner cool-down (v2 section 12 item 3; replaces run2's operator wait-and-`--resume` loop)

Before every Isaac batch the runner waits until the 1-minute load average is **≤ 1.5** (`LOAD_WAIT_MAX`), polling every
10 s, inside the stage deadline, and appends a ledger `cooldown` event (threshold, start/end load, waited seconds, polls,
status). If the deadline comes first the event is `UNIT_WALL_CAP` and the stage stops (no retry). The GPU guard's hard
refusal at load > 3.0 is unchanged. Timing remains descriptive (run2 review Q1).
**Idle start (review r1 P3-4):** the runner refuses to *start* the interpreted stage (any non-`--resume` launch of `v3`)
unless the 1-min load is ≤ **1.0** (`IDLE_LOAD_START_MAX`), checked before any batch, so a host loaded by foreign work
cannot consume interpreted seeds through a mid-stage `UNIT_WALL_CAP`. The preflight also records the idle baseline load
and requires no foreign compute job (v2 §12.3 unchanged otherwise).

**Compute projection rule (v2 section 12), amended and implemented (review r1 P2-1)** — `compute_projection` in
`tools/vnext_order_run.py`, also printed by `vnext_order_run.py project --qualification-run <stage0>`; the `v3` launch
computes it itself, writes `stage_projection.json` (exclusive) and refuses unless it is `COMPUTE_QUALIFIED` with the
requested `--drop-63003` choice. Nothing is applied by hand. Fixed before measurement:
- step s = max(0.124106 s, largest Stage 0 non-planner mean step); planner ratio r = max(2.5, largest observed
  planner/non-planner mean-step ratio over all pairs); build b = max(30 s, largest Stage 0 `build_s`) (as v2);
- Stage 0 elapsed E0 = last ledger `end` − min(run_config `created`, first `start`) (so every Stage 0 wait is inside E0);
- **counted waits:** every Stage 0 ledger `cooldown` event with status OK **except the first** (the wait before the first
  batch measures the host before the unit, not the unit's own load); **per-batch allowance W = max(30 s, median of the
  counted waits)** — the median is robust to one long wait; W = 30 s if none are counted;
- projected stage P = n_scripted·(b + 600 s) + n_planner·(b + 600 s·r) + n_batches·W;
- total T = E0 + P ≤ 90 min with all 20 batches; otherwise drop 63003 for both HOVER and A_R6 (18 batches) and recompute;
  otherwise HOLD (no interpreted stage). No other reduction.
- **Worked total (INFERRED from run2's measured costs: s = 0.136196 s, r = 2.5, b = 30 s; E0 ≈ 16 min = 960 s per the
  review's estimate with 12 cool-downs ≈ 40-45 s; W = 45 s):** compute 15·111.718 + 5·234.294 = 2,847.2 s; cool-down
  20·45 = 900 s; **T = 960 + 2,847.2 + 900 = 4,707 s ≈ 78.5 min ≤ 90 → 63103 kept.** Break-even: 63103 is kept while
  W ≤ (5,400 − 960 − 2,847.2)/20 = 79.6 s; with the drop (compute 2,501.2 s, 18 batches) while W ≤ (5,400 − 960 −
  2,501.2)/18 = 107.7 s; above that, HOLD. Each extra minute of E0 lowers these by 3.0 s and 3.3 s. Unit test
  `test_compute_projection_rule` checks W, E0, P, the drop order, the requested-drop match, a robust outlier (900 s wait
  ignored by the median) and a HOLD case.

### C6. I6 bound with max(0, ·) (v2 section 6, I6)

B = k_a · **max(0,** max(target_dist_prev at the first FINAL step, d*) − min over FINAL steps of max(d, d*)**)**. Reason:
run2 FINAL_CYCLE envs 27 and 46 entered FINAL while moving away and crashed, giving B < 0 with a zero approach sum (review
F4). The intended guarantee is approach sum ≤ k_a·max(0, ·). A synthetic negative-B case and a positive control are in the
test suite. All other I6 conditions are unchanged.

### C7. Records and provenance (review F9)

- The ledger `end` record now carries a post-process guard reading (`guard_after`: 1-min load and, on Isaac, whole-GPU
  used MiB).
- The analysis writes `SHA256SUMS_analysis` (exclusive create) binding `analysis.json`, `summary.json`, `summary.txt` and
  chaining every `SHA256SUMS_<stage>` of the run folder, and records its invocation (argv, interpreter,
  `CUDA_VISIBLE_DEVICES`, `PYTHONNOUSERSITE`, RLIMIT_AS) in `analysis.json`.
- `SHA256SUMS_analysis` also binds the run folder's ledger `batches.jsonl` (review r1 P3-2). The `v3` qualification
  check verifies `summary.json`, `analysis.json` and `batches.jsonl` of Stage 0 against `SHA256SUMS_analysis` and refuses
  on any mismatch (a summary or ledger changed after the analysis cannot qualify).
- V2 is evaluated per batch: unfinished episodes are allowed only in a batch whose recorded step cap is below 600 (needed by
  C3; identical to v2 for uniform stages).
- Reporting rule restated (review F8): under any label other than ORDER_PASS / ORDER_FAIL, printed item statuses are
  recorded computations, not results; I5's population is CRASH + CONTACT episodes.

### C8. Stages, seeds, folders

- Interpreted stage name **`v3`** = seeds S_H **63101, 63102** (all S_H behaviours) and **63103** (HOVER, A_R6); S_F
  **63111**; 128 envs; 600 steps; 20 batches (18 if 63003-rule drops 63103). The runner refuses `--stage stage1`
  (`SPENT_STAGES`: run2's seeds).
- VOID_HOST_FAULT replacement: **63201-63203, 63211** (unchanged reservation).
- CPU bench development seeds (disclosed; never results): 69801, 69802, 69803, 69811 (unchanged); Stage 0 69721/69731 (C4).
- New clean clone `/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v3`; new output
  `/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run3/` (`stage0/`, `v3/`). Run1/run2 folders and clones untouched.

### C9. Source pins (filled at commit)

Only `tools/vnext_order_run.py` and `tools/vnext_order_analyse.py` change among the 35 v2 pins. Their v3 hashes are
filled below; the other 33 pins and the three B0 evidence hashes must equal v2 section 15 exactly.

Every `source_pins()` source with its full SHA-256 (v2 section 15 copied verbatim except the two changed rows; the runner
parses this table and refuses a launch on any missing or changed row):

| Source path | SHA-256 |
| --- | --- |
| `tools/vnext_entry.py` | `d08de3d57cf3732c0de0c74ab64d99ab67dbf2bc8b686939cf9596b9b8fd8b76` |
| `tools/train_vnext_c.sh` | `3ef89d80b8217b93b31c4dffe1eb78447cb0c84e0ace77591a97fbd0901f7328` |
| `aerial_gym/task/navrl_task/navrl_vnext.py` | `fe2de4919b1a40e8eaa94a548b5809c962e28c2013285d6c0219d2e28aaa4979` |
| `aerial_gym/task/navrl_task/vnext_warp_render.py` | `f7813895f9916a86dac2ef7e678437d3fdb8d33bf1b70da5a2ed3fd29e9f59a6` |
| `aerial_gym/rl_training/rl_games/vnext_network.py` | `e9089ac0cddf55091699dff845eefda02a523345d7d5a333e1765e72c20c4897` |
| `aerial_gym/rl_training/rl_games/ppo_vnext_c.yaml` | `d8a84c728613bbbc116a9d7050239d51f9bba7f22bdf394f80cc19028b9fcb4a` |
| `aerial_gym/rl_training/rl_games/ppo_vnext_c_mb1024.yaml` | `9521f26e21be2ab614b18cd803308ee01c421d4219616c723b8d6ba245468f2a` |
| `aerial_gym/rl_training/rl_games/runner.py` | `54975b442b3aeda63b7e82b8501b67697401c293c29cdc893c7e6477d8a0842a` |
| `aerial_gym/rl_training/rl_games/early_stop_a2c_agent.py` | `6dcaf7017be9859bf5e8e7d1986cc8e7c3b93cecd6ab4e045e6449d66297ad00` |
| `aerial_gym/rl_training/rl_games/navrl_action_models.py` | `234e13f2895c1f04e3d4266b5175ea40eab9082b73d463077206cc595ea48e1f` |
| `aerial_gym/rl_training/rl_games/ppo_update_safety.py` | `e8c78d74b591dcfe0c2441f39f243cdc1ca7efd27af5ec0fd83edd425cff7556` |
| `aerial_gym/task/navrl_task/navrl_task.py` | `c54616567da64cc5fa8d210ba51f4452af623c10a1a5934db58482f5d761cd0d` |
| `aerial_gym/config/task_config/navrl_task_config.py` | `f35e1959cb6f7035937642c479bb073d05d8ce3796db9e7c8e9e036c992b6267` |
| `aerial_gym/config/env_config/navrl_bars_env.py` | `990cc63edfd635d4b3461bebd98d9981d23b9eb6e44f027f7c295e80530848f8` |
| `aerial_gym/config/asset_config/env_object_config.py` | `ec7e269548536c9781691a90ffcc92eb99905431c782eed2009f036ad17debb7` |
| `aerial_gym/config/controller_config/lee_controller_config_navrl.py` | `718482296f3a72f8eccb1528a33285e2c9151697c44a38d320f798c3a0c6de36` |
| `aerial_gym/config/robot_config/navrl_quad_config.py` | `a76f8a3dd1ce7a39614a989ecf3b6a493e7703f2f4cbaa7f77132a9e6322223e` |
| `tools/vnext_run_guard.py` | `f73d4557329a52f79e6e7142b0cb730f69427ebf098662eae6ca1da21fbf3b9f` |
| `motar_vnext/__init__.py` | `01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b` |
| `motar_vnext/belief.py` | `1e28de62810d7518b645a9b4c473043f1c847a4f7a91db98c9904ca3ffb4f1ad` |
| `motar_vnext/bench.py` | `6de5136df44edc90e85a6806edf730db65e90518a7ae27bbe580b9fb90d94fdc` |
| `motar_vnext/detector_emulator.py` | `91095fe27d9067444feaf85eccb1461fbd4bada2a28c48bb3997bb42fa72f806` |
| `motar_vnext/geometry.py` | `bfdcbf0a99799903df41e5efb3ff85aace569811a019ce660d6536f178065563` |
| `motar_vnext/local_map.py` | `69114c761ad78bf1e218c4bf05eb1c0e26b0d4a9f1535e90aeaf015289276439` |
| `motar_vnext/obs_builder.py` | `6ecc3ff95c34c6fcfa61563301dd9f97675f402b6dda95e04db8a7c6fd6d1627` |
| `motar_vnext/outcome_reward.py` | `b0a199e5bf6a67e7e1a429dfdd4f20aed2d12027fa11657d28855596906e36d6` |
| `motar_vnext/pipeline.py` | `f7432c01d568090d4f3ff6068374542d825a0b2a0fb47efabe81977d8ee9c312` |
| `motar_vnext/planner_a.py` | `7dc38e03aa1083e8ef914fd08a139913affdc5111b064530cfc7ef1f8fb686a2` |
| `motar_vnext/safety_filter.py` | `bc8ff3c1e796e9e4724a4d958ca670315dce4ac0060ee779467b760962f8dcf1` |
| `motar_vnext/scene.py` | `f3a13ae455bf28472fa36f710be479cf5dd309dc0ab17b61af644e8decb6089c` |
| `motar_vnext/warp_integrate.py` | `777d84a7d59343baad63a82d05d1eb1691f22e962a2f4ee4332f17f96d075021` |
| `motar_vnext/x1_memory.py` | `6d804ac9ec62829de3b0231bc7f42ed1e5e73f4c46b82568d3718109d7a05995` |
| `motar_vnext/x2f.py` | `b19e8c7f7c738a6bfc2a37482141abe167548073580b29df9816c10bd0d30252` |
| `tools/vnext_order_run.py` | `46700ad41aba4577e597c21071138376c0ab846c5d1a32272fa2e1dd624561c4` |
| `tools/vnext_order_analyse.py` | `dbab9bebc99f192f25bf252fd29dda1922c192e5eae00b88d56f2e6b8d66d06f` |

B0 exceptions and measured-source bindings, unchanged from v2 section 15:

The **only** B0 environment-pin exception keys are `navrl_vnext`, `motar_vnext/belief.py`,
`motar_vnext/bench.py`, `motar_vnext/pipeline.py`, `motar_vnext/planner_a.py`, `motar_vnext/safety_filter.py`,
`motar_vnext/x2f.py`. Each key's reason and old B0 hash follows; its allowed new hash is the table above.

| Receipt key | B0 SHA-256 | Reason |
| --- | --- | --- |
| `navrl_vnext` | a211f61d7553dc57556f92bf4ffd665b9e41e95d56cfb96c104724305f21c169 | F-only reward inputs; E1 capability (off here); ray covariance default; OOB-by-bound records and test-only no-scan capability (off here). |
| `motar_vnext/belief.py` | a111d89fb4427917c8aec051817fd220a68431a5d6bb4e51f311219e0c974e34 | Optional ray-aligned CVTrack covariance rather than isotropic covariance. |
| `motar_vnext/pipeline.py` | c0a8b73d74db6d1976b9a46896de107cc85a7b5e7513dc23ba16c9fb2ad4a5c3 | Ray covariance plumbing; already-sent heading commands retained and passed to rollouts; automatic R6 scan default. |
| `motar_vnext/safety_filter.py` | d8cbb44c250ee2250d848bcc611c73be511e9f9264d82c2c9e1c88d363cb3b11 | Option A: roll out already-sent commands during delay; voxel-local free sphere at current position. |
| `motar_vnext/planner_a.py` | 3b64f7e011e57e0477e1f33cd0b2a522546624ef43c3aefd7b7100144665d7cd | scan_enable None resolves to ON with R6 in pipeline; explicit per-behavior switch remains controlling. |
| `motar_vnext/bench.py` | 5f381cedee884648314f7809d79502ece43bbfc8746fbccd1323f04f33959a08 | Episode-end snapshots of RECOVER/SCAN counters; CPU development backend helper bytes, not Isaac dynamics. |
| `motar_vnext/x2f.py` | 0502dd74a3fee917c24c26ebd246dcb468c677eebee7013d0ace15ac7d587569 | Validation seeds moved to 62105–62108; X2-F helper is hashed but not invoked by ordering. |

Additional measured-source bindings:

| Record | SHA-256 |
| --- | --- |
| `docs/evidence/vnext_2026-11-30/b0_run1/summary.json` | `4f7eec41ecfae0a03f0ad10322fb3f4a271afaee539e1a7684fea66c3673a17a` |
| `docs/evidence/vnext_2026-11-30/b0_run1/run_config.json` | `a184471053e2e68e501c316e0e66ca8abe1d36c20f14dfcaf4221c87d4c39998` |
| `docs/evidence/vnext_2026-11-30/REVIEW_b0_results_r1.md` | `dd1b7e054aa19a96782e71f997a477004b6f272e470a35d3c9db6981e3e28bab` |

**B0 decision (v2 section 9 step 5).** Step 5 reads "if only `RewardConfig` values change, B0's VRAM and timing stand ...;
otherwise a B0 amendment decides". **This section is that B0 amendment decision:** no B0 rerun; B0's label
`B0_PASS_O_REVIEW` and its receipt stay unchanged and are not superseded. Basis: no `RewardConfig` value, simulation source,
wrapper, controller, filter, sensor or environment setting changes; the diff `c341258..(launch commit)` is empty over every
B0 receipt key (`PIN_KEYS_ENV` plus `motar_vnext/*`, checked by `pin_problems`) — only the scripted test driver and the
offline analysis change; the 33 other pins and three B0 evidence hashes are byte-identical (independent review r1 checked
36/38 rows identical). Precedent: v2 §17.3 decided the same for a runner-only change. Memory is requalified anyway: Stage 0
re-measures M, now with longer FINAL batches.

## 2. Unchanged (explicitly)

Claim and section 2 wording; EC-1 and allowed receipt differences (section 3); S_H/S_F placement (section 4); all other
behaviours (HOVER, RECKLESS, RECKLESS_GTSTOP, A_R6, STRAFE_BLIND, STRAFE_ALIGNED, A_OFF, A_FINAL); item statistics, holds
conditions and floors I1a-I6 (except C6's max(0,·)); bootstrap (10,000, seed 20261201, percentile); known-bads KB1-KB7 and
their gating; W tolerance 1e-3; decision labels and consequences (section 9, with C3's Stage 0 rule); planner-A
descriptive baseline (section 10); process caps 360/720 s, RSS 24 GiB, cores 0-3,8-11,14-23 (runner) / 6,7,12,13
(driver/analysis), never cpu4/5; VRAM cap 7,444 MiB and the b+M rule; Stage 1 wall cap 90 min; analysis CPU-only, 16 GiB,
30 min. I4's design is **not** changed: run2's I4 term split (review F10: first-detection offsets the blind term in short
CRASH/OOB pairs) is disclosed but deliberately not acted on, to avoid a log-motivated change of an item criterion.

## 3. Expected effect on items (development model priors, not results)

On the fitted model (hold law, 300 episodes per control, ±30 % lag; `kb_margin_model.py`, approach/overshoot/terminal terms
only): I2a = FINAL_075 − FINAL_030 ≈ +22.3, I2b = FINAL_060 − FINAL_075 ≈ +6.2. **KB4** (r_success 2, r_safe_miss 4) gives
I2b ≈ −1.8 and **KB7** (r_contact +12) gives I2a ≈ −4.7 at the 0.10 m contact target: both known-bads now flip their items
once the controls realise their outcomes (run2 review F7: they were vacuous there). The synthetic suite shows the same with
realised distances 0.62/0.78 and a slow contact crawl (`test_v3_realistic_controls_keep_kb4_kb7_sensitive`). Power
statements of v2 section 6.1 are otherwise unchanged.

## 4. Known limits added by v3

- The controller was tuned on a model fitted to spent run2 logs; Isaac may differ (yaw coupling, lateral offset, mount
  randomisation, PhysX contact). C3 makes that a Stage 0 stop condition instead of an interpreted-seed failure.
- The over-damped hold realises FINAL_060 slightly above d* (≈0.61-0.63 m). FINAL_060 therefore tests "stop at d*" from
  the far side; it does not test the overshoot penalty (FINAL_030 does, on its way to contact).
- Planner A / the runtime FINAL chain is not changed by v3 (section 5).

## 5. Planner-A / runtime FINAL finding (report only; C1 scope, needs the user)

`motar_vnext/planner_a.py` `LocalMotionA` (lines ~665-671) uses the **same** v2 law (commanded-speed latency
`v_close_prev`·0.2 s, latched zero once d_eff ≤ 0.60). The runtime STOP-HOLD latch (`ModesD.stop_hold`, ~line 406) uses a
measured closing speed but the same 0.2 s look-ahead and no braking term. Quantification (development):
- fitted Isaac model, 1,000 episodes: latch ON — SUCCESS 905, CONTACT 95, terminal d p5/p50/p95 0.398/0.459/0.520;
  latch OFF — CONTACT 184, p50 0.437 (`planner_a_check.py`, `planner_a_check.json`);
- run2 Isaac A_FINAL (spent, ORDER_INVALID unit; descriptive development reference only, not X3): 117 SUCCESS / 5 TIMEOUT
  of 122; minimum d p0/p5/p50/p95 0.417/0.439/0.520/0.640 m (38.5 % below 0.50 m); first-latch GT distance p50 0.615 m;
- CPU bench A_FINAL (section 6; bench first-order dynamics are faster than Isaac): SUCCESS 16/16, minimum d p0/p5/p50
  0.449/0.483/0.564 m.
Planner A therefore settles ~0.08 m inside d* in Isaac with ~2 cm worst-case margin to the 0.40 m contact radius. Changing
it is C1 scope and requires the user; v3 only describes A_FINAL (no verdict), as v2 did.

## 6. CPU preflight evidence (development, DEV_NOT_INTERPRETED)

**Current source bytes after review r1 fixes (commit `5f83a55`):** `tools/vnext_order_run.py`
`46700ad41aba4577e597c21071138376c0ab846c5d1a32272fa2e1dd624561c4`, `tools/vnext_order_analyse.py`
`dbab9bebc99f192f25bf252fd29dda1922c192e5eae00b88d56f2e6b8d66d06f` — the pins to fill in C9 unless review changes the
bytes. CPU only, `CUDA_VISIBLE_DEVICES=""`, kernel fault count 0 before and after. Folder:
`~/motar_tmp/vnext_20261201_codex/v3_prep/`.

Review r1 fix round (on the current bytes):
- **Ordering-tool tests: 41 OK** in 48.3 s (`tests/order_tools_tests_r3.log`). Added: `test_compute_projection_rule`
  (W median robust to a 900 s outlier, first wait excluded, E0, compute, drop order, requested-drop match, floor, HOLD
  case), `test_mixed_length_stage0_v2_v4` (positive: censored envs in 120-step batches keep V2, V4 computed and held on
  the 600-step FINAL batches; negative: an unfinished env in a 600-step FINAL batch → V2 false → ORDER_INVALID), idle-start
  refusal (load 2.0 refused / 0.2 not), qualification hash checks (summary changed after analysis → refused; ledger
  appended → refused; positive control after re-binding) and the 95 % Stage 0 floor (0.93 refused, 0.95 qualified).
  `test_experiment_index` 9 OK (`tests/experiment_index_r2.log`).
- **CPU bench `--stage stage0` smoke** (runner path `run_one` per-batch `--max-steps`, recorded `batch_max_steps`, mixed
  analysis): `bench_stage0_2x40/`, bench backend, seeds 69721/69731 (disclosed in C4), 2 envs, `--max-steps 40`, 60 bars:
  12/12 COMPLETED rc 0; `batch_max_steps` 40 for 8 batches and 600 for the four FINAL controls; FINAL_060 played 59 of its
  600 allowed steps (episodes ended by outcome). Analysis (DEV_NOT_INTERPRETED): V1 V2 V3 V4 true, V2 lists the four
  full-length batches, 8 censored-batch unfinished entries allowed, none in a full-length batch; FINAL_030/060/075/CYCLE
  2/2 each (terminal p50 0.384 / 0.623 / 0.782 m); V8 false (no prereg). `SHA256SUMS_analysis` binds `batches.jsonl`
  (`80e7b5cc…`). `vnext_order_run.py project` on it: COMPUTE_QUALIFIED, W = 30 s (floor; bench has no cool-down events),
  totals 3,311 s / 2,930 s (development numbers only).

Earlier evidence (commit `e95ec73` bytes: runner `ac9ef9c4…`, analysis `0add5d49…`; the FINAL law, requesters and
per-episode logging are byte-identical in the current runner — the r1 changes touch projection, qualification, idle-start,
CLI and analysis-sums code only):

- **Ordering-tool tests** (e95ec73): **39 tests OK** in 351.5 s (`tests/order_tools_tests_r2.log`;
  r1 failed only the LaunchResume subprocess test because the test process's own `ulimit -v 16000000` was below the bench
  child's 16 GiB RLIMIT_AS — the historical parent-cap pitfall, not a code fault; r2 used a 17 GiB parent cap).
  New/changed: law shape (numpy = torch), v3 realisation on the fitted model (positive), v2 law reproduces run2's
  overshoot (negative), bench FINAL realisation through the real runtime, Stage 0 full-length plan, the Stage 0 V4 stop
  rule in `qualification_problems` (V4 false → refused; FINAL batches at 120 steps → refused; positive control qualified),
  cool-down wait (wait/OK, idle/no wait, deadline → UNIT_WALL_CAP), spent `stage1` refusal, V4 margin negative controls
  (0.42 m and 0.72 m holds → ORDER_INVALID), I6 negative-B case (B = 0, holds; old definition −0.05 violated) with
  positive control, KB4/KB7 sensitivity on the good and on a v3-realistic synthetic run, `SHA256SUMS_analysis` and
  invocation record.
- **`tests/test_experiment_index.py`**: 9 tests OK (`tests/experiment_index.log`).
- **All-12-behaviour launch-path bench smoke**, dev seeds 69801/69802/69803/69811, 2 envs × 40 steps, 60 bars:
  `bench_all12_2x40/` — 20/20 batches COMPLETED rc 0; analysis DEV_NOT_INTERPRETED, V1 V2 V3 true; V4 false (40-step
  episodes cannot complete holds/cycles) and V8 false (no preregistration), as expected for this smoke.
  `SHA256SUMS_bench_dev` `fe71f3f7…`, `SHA256SUMS_analysis` `17477235…`.
- **Full-length S_F launch-path bench smoke**, dev seed 69811, 16 envs × 600 steps, 205 bars, FINAL_030/060/075/CYCLE +
  A_FINAL: `bench_sf_full_16x600/` — 5/5 COMPLETED rc 0; DEV_NOT_INTERPRETED; V1 V2 V3 **V4 true** (V8 false: no prereg).

  | Control | Realised | Terminal centre distance p0 / p5 / p50 / p95 / p100 (m) |
  | --- | --- | --- |
  | FINAL_030 | CONTACT 16/16 | 0.379 / 0.380 / 0.389 / 0.399 / 0.399 |
  | FINAL_060 | SUCCESS 16/16 | 0.602 / 0.603 / 0.621 / 0.626 / 0.626 (margin band [0.43, 0.67] ok) |
  | FINAL_075 | SAFE_MISS 16/16 | 0.771 / 0.771 / 0.781 / 0.783 / 0.783 (margin band [0.73, 0.82] ok) |
  | FINAL_CYCLE | ≥ 3 cycles 16/16 | — |
  | A_FINAL (planner A, descriptive) | SUCCESS 16/16 | min d 0.449 / 0.483 / 0.564 / 0.609 / 0.618 |

  Computed, not interpreted (bench development values): I2a +22.48 [22.34, 22.62], I2b +6.16 [6.157, 6.163], I6 bound
  16/16 and paired +11.26; **KB4 → I2b −1.84 (fails), KB7 → I2a −4.52 (fails), KB1 → I6 fails**. These show that the
  known-bads can fail once the controls realise their outcomes; they are not ordering results.
  `SHA256SUMS_bench_dev` `f6c0d8c8…`, `SHA256SUMS_analysis` `7144435d…`.

## 7. Procedure (v2 section 12 / 12.1 with C3, C5, C8)

1. Independent pre-run review of this draft, the source diff and the CPU evidence (fresh context; Opus 5.5 or the user's
   authorized reviewer), no open P1; resolve findings.
2. Commit the preregistration with its filled pin table and the EXPERIMENTS entry; create the clean clone `order_clone_v3`;
   verify pins/origin/host/disk; obtain **the user's renewed explicit approval**.
3. Stage 0 (`--stage stage0`, 128 envs, `--max-steps 120`; the runner plays the four FINAL controls at 600) into
   `isaac_order_run3/stage0`; analysis with `--dev-floors`. Stage 0 qualifies only with V1-V4 true (C3), each FINAL control realised in >= 95 % (C3a), the
   Stage 0 records matching `SHA256SUMS_analysis` (C7), the memory rule and the compute rule (C5). Expect the interpreted
   launch to wait for 1-min load <= 1.0 after the Stage 0 analysis (idle-start rule).
4. Interpreted stage (`--stage v3 --qualification-run <stage0>`) into `isaac_order_run3/v3`; analysis; independent results
   review; separate local record commit. No `--retry-failed`, no resume of run1/run2.

```bash
C=/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v3
P=docs/plans/prereg_vnext_isaac_order_v3_2026-12-01.md
R=/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json
O=/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run3
PY=/home/fair/miniconda3/envs/aerialgym/bin/python
cd "$C"
PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac \
  --stage stage0 --prereg "$P" --ec1-receipt "$R" --out "$O/stage0" --envs 128 --max-steps 120
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2" --dev-floors' \
  _ "$PY" "$O/stage0"
# Only if Stage 0 V1-V4, memory and compute qualify (the runner re-checks V1-V4 and refuses otherwise):
PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac \
  --stage v3 --prereg "$P" --ec1-receipt "$R" --qualification-run "$O/stage0" --out "$O/v3" --envs 128
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2"' \
  _ "$PY" "$O/v3"
```

## 7a. Disk arithmetic (review r1 P1-1; nothing is deleted by this unit)

The runner's own preflight refuses a stage unless free space ≥ that stage's planned raw log size + 1 GiB
(`launch`: Σ per-batch steps × envs × 102 B + 1,073,741,824 B).

| Item | Bytes | Source |
| --- | --- | --- |
| Clean clone `order_clone_v3` (sparse, historical `results/**` excluded, as v2 §17.2) | ≈ 272,867,957 | `du -sb order_clone_v2` (same sparse layout; v3 adds a few kB) |
| Stage 0 preflight need: (8·120 + 4·600)·128·102 + 2³⁰ | 43,868,160 + 1,073,741,824 = **1,117,609,984** | runner formula |
| Stage 0 outputs left on disk (bound: raw size; run2 Stage 0 used 9,590,528 B compressed) | ≤ 43,868,160 | run2 `du -sb` |
| Stage 1 (`v3`) preflight need: 20·128·600·102 + 2³⁰ | 156,672,000 + 1,073,741,824 = **1,230,413,824** | runner formula |
| Analyses (two folders' `analysis.json`/`summary.*`) | ≤ 1,000,000 | run2 ≈ 70 kB each |

**Minimum free space before creating `order_clone_v3`:** clone + Stage 0 outputs + Stage 1 preflight + analyses =
272,867,957 + 43,868,160 + 1,230,413,824 + 1,000,000 = **1,548,149,941 B (≈ 1.55 GB)**. Recommended: **≥ 1.75 GB**
(≈ 200 MB slack for concurrent writers: journal, claude-mem, other sessions' logs). Stage 1's preflight is binding.
Observed: 1,352,167,424 B (review r1, earlier on 2026-12-01) and 2,641,764,352 B (`df -B1 /`, this preparation, later the
same day; the change was not made by this unit). Free space is a moving quantity: re-check `df -B1 /` immediately before
creating the clone and before each stage. If it is below the minimum, the user decides what to free (each deletion needs
approval; no backup precondition) or approves a narrower sparse clone, which must still contain every runtime source,
configuration, resource, the preregistration and the three B0 evidence files (v2 §17.2 rule).

## 8. Release conditions

Free disk ≥ the section-7a minimum before the clone and per stage; the section-15 pin table filled and matching the final bytes; this draft reviewed with no open P1; the CPU tests and the
all-behaviour bench smoke recorded; a clean committed clone; and **the user's renewed explicit approval for this single
v3 unit**. Until then this is a NOT_RUN draft, not permission to launch.
