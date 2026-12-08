# Independent pre-run review r1 — search_v1 gate G0 (2026-12-08)

- Reviewer: Claude Code subagent, model **Opus 5.5** (claude-opus-5-5), fresh context, read-only on the repository.
- Worktree / branch: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, `vnext/dev`, HEAD `e02326c8` + uncommitted files.
- Files reviewed (SHA-256 of the versions read; mtimes 16:03–16:07 KST, read after the last change):
  - `docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md` — `b28699fb956a1c2d3bea8961b411c97b86d149de735aa713e083298de3541a9e`
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/run_g0.py` — `8e9012baa62c28f173c5bd93fc9d9a7e99c1f1a46423344c3bea3db2c5cc1c6c`
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/g0_analyse.py` — `87953669397a9ecd86310f8178ef096deccf6c860878bb5c0d671ab795f13e2d`
- Source read: `motar_vnext/pipeline.py` (step 330-433, motion_a, command), `belief.py`, `gpu_port.py`
  (DeterministicPresenceBelief 342-401, BatchedPipeline 405-420, `_command` 422-570, `_bp_step`), `bench_batched.py`
  (`_run_batch_batched` 392-960), `tools/vnext_success_replay.py` (PPORequester 358-463, `cell` 466-570),
  `outcome_reward.py` (codes, watch sighted), `imitation/actions.py`, `planner_a.py` (scan_rate, yaw cap, reseed),
  `tools/vnext_watch_train.py` (plan, NativeBackend), `tools/vnext_reward_contrast.py` (NativeBackend, load_full,
  kernel log), the port-check driver `~/motar_tmp/vnext_watch_k24_rule_port_20261208/run_port.py`, the design note
  `FABLE_SEARCH_REWARD_DESIGN.md`, AGENTS.md.
- What I ran (CPU only, `CUDA_VISIBLE_DEVICES=""`, aerialgym python, each a few seconds; nothing written to the repo):
  1. `g0_analyse.selftest()` → SELFTEST OK.
  2. All analysis functions on the smoke `smoke_1796713415` with `CELLS=(0,)` (load_arm, integrity, C1-C4, harvest,
     describe): every path runs; integrity ok in all arms (alive mismatch 0; hazard_pre vs mass_ruled_out max |diff|
     0.0 over 1745/1735/1844 steps; GT cell error never > 0.5 m over 1920 steps).
  3. Per-env identity of the recorder rows across arms through each env's start-up SCAN (smoke): 0 of 32 envs differ.
  4. Ground-truth event statistics from the port-check ON cells (POLICY, rule set C ON, the same 4 cells; DEV data
     the authors already hold; the G0 POLICY arm must reproduce them exactly by V1).
  5. `verdict()` precedence on synthetic inputs, survival return with SCAN steps, `at_risk` without a detection.

## Summary verdict: **PASS_WITH_FIXES**

The driver (`run_g0.py`) is sound: the recorder is neutral, the monkeypatch hits the belief that is actually used
from step 0, the recorded quantities are correctly indexed and time-aligned, the PLANNER arm is the native planner
path, and the run is safely bounded. No change to `run_g0.py` is required. The analysis code implements the
preregistration as written, with one text/code inconsistency (P2-1). Two **criteria-design** problems must be fixed in
the preregistration and `g0_analyse.py` before the run, because they can produce a verdict that misattributes the
cause (P1-1, P1-2). Both fixes use telemetry the driver already records.

| Id | Sev | Where | Finding (short) |
| --- | --- | --- | --- |
| P1-1 | P1 | prereg 116, 136-137; g0_analyse.py 225-236, 287-289 | SPIN is assumed, never verified, to be bad at the settlement event; C4 mixes the GT settlement term with belief shaping |
| P1-2 | P1 | prereg 92-100, 132-135; g0_analyse.py 20, 287-289 | `any_range` may carry a GO although it settles the search term in all 90 motivating episodes (half on SCAN steps) |
| P2-1 | P2 | prereg 101-104 vs 17-18; g0_analyse.py 37-54 | §4 "G = k_s if settles" is false with SCAN forfeiture (code is right); settlement on a SCAN step pays — unstated |
| P2-2 | P2 | g0_analyse.py 115-162; prereg 113-114 | C1 (eta, carried to G1) and C2 are dominated by the unpaid, arm-identical start-up SCAN; AUC has a time confound |
| P2-3 | P2 | g0_analyse.py 179-200; prereg 118-120 | C3 has no required control showing it can fail; PC-a only checks normalisation |
| P2-4 | P2 | g0_analyse.py 203-278 | No decomposition of G into shaping vs settlement; no count of pairs settled identically during SCAN |
| P3-x | P3 | various | Notes (frame assertion, untested parity path, seeds, wording, launch record) — §F/§G below |

---

## A. Recorder neutrality — **PASS**

- `_recording_update` (run_g0.py:64-68) copies `self.prob()` (= `logp.exp()`, no side effect) and `seen.clone()`,
  then calls the original update with the same arguments. Nothing aliases: the original keeps `self.last_seen = seen`
  (the caller's tensor), not the clone. `record()` (75-104) reads `sim`, `out`, `pipe.belief` and only appends a CPU
  tensor to `REC.rows`; no write-back to pipeline, belief, scene, track, map, requester or outcome state.
- RNG: the bench uses the counter RNG (stateless per step); the actor is deterministic; `record()` draws no random
  numbers. Control flow: the only effects are two fail-closed `RuntimeError`s (no captured update / wrong belief
  instance) and a per-step host sync (`.cpu()`), which changes timing only.
- Monkeypatch target: `BatchedPipeline.__init__` re-classes the `B.PresenceBelief` instance to
  `DeterministicPresenceBelief` (gpu_port.py:418-419); the class attribute is replaced at run_g0 import time
  (run_g0.py:71), before any pipeline exists, and method lookup happens at call time, so step 0 is covered. Smoke
  confirms: `belief_updates` = 60 = recorder rows, and V2 max |hazard_pre − mass_ruled_out| = 0.0. `record()` also
  asserts the captured instance `is pipe.belief`. No teacher (and no second belief) exists with behaviour `planner`.
- Parity guard (V1): POLICY per_env (all fields; NaN serialised as null, so `None == None` compares correctly) plus the
  observation digest (SHA-256 over every actor observation of every step, including the belief crop and map) against
  `cells_ON/ON_i` from the same code (78f32ef4 → e02326c8 changed only WORKLOG). That is a strong guard: any
  perturbation of belief, map, track, dynamics or RNG would change the digest. Cross-process determinism of this path
  is already shown (port OFF_0 reproduced the recorded k24 validation cell). The guard covers the POLICY arm only, but
  the recorder code path is arm-independent, so this is sufficient.
- P3-A1: the parity branch (run_g0.py:206-220) never ran in the smoke (smoke skips it). It is a copy of
  `run_port.py`'s working `ndiff`/digest code and fails closed (abort after the first POLICY cell), so the risk is a
  lost few minutes, not a wrong verdict.

## B. Correctness of recorded quantities — **PASS** (one P3)

- Grid index: `ci = floor((x+h)/c)`, `cj = floor((y+h)/c)`, `idx = ci·n + cj` (run_g0.py:84-87) equals
  `window_cells` (belief.py:86-91) and the `meshgrid(c, c, 'ij')` layout of `centres` (x varies with the first index).
  V3 is a real check of this convention (a transposed index would give errors of metres); smoke: 0 violations.
- `hazard_pre = p_detect·Σ pre·seen` vs `mass_out = p_detect·Σ prob·(seen & ~det)` (pipeline.py:409): `pre` is the
  same `prob()` taken inside the very next call (`belief.update`, pipeline.py:410), so they are identical on
  non-detection steps (smoke 0.0) and differ only on detection steps, where `mass_ruled_out` is 0 by construction.
  Using `hazard_pre` (not `mass_ruled_out`) for C1/C2 is the correct choice.
- rho: `mass_local / (n_local / n_region)`. For the moving target (`drone_speed_bound_mps` 1.5 > 0) `region` stays all
  True, so `n_region` = 1600; the reset prior excludes only the cells within 1 m of the start, so the uniform-prior rho
  is 1600/1596 ≈ 1.0025 (smoke PC-a share 1.0). `n_local` ≥ 2 for any in-grid target, so no division problem.
- Frames: `start = (0, 0, alt)`; `drift_mps = jump_rate_hz = 0` in `BenchConfig` and `SI.bench_cfg` does not set them,
  so `p_est == p_true` and the belief's O frame equals the world frame of `sim['target_p']`; the belief grid (±20 m)
  covers the arena (±20 m). **Note**: V3 cannot detect a frame offset (it is self-consistent by construction); it is
  correct here only because drift is off. P3-B1: add `assert torch.equal(sim['p_est'], sim['p_true'])` in `record()`
  so the frame assumption fails closed.
- Time alignment: at step t the frame is rendered with `scene.target_p = tape[0][t]`; `sim['target_p']` is that same
  tensor (the bench rebinds, not mutates, it after dynamics); `pre` at step t is the belief after the step-(t−1)
  update including motion, i.e. the prediction for time t. Aligned.
- Alive: recorder `sim['alive']` and telemetry `alive` (= `alive_pre` of the transition hook) are the same tensor
  object at step t (after the route-fail exclusion); V3's equality check is therefore exact (smoke 0 mismatches).
  `judge_sighted` / `judge_distance` are the post-transition judgement at t+dt for the step-t row, which is the same
  pairing the bench reward uses (`rew.step` at step t gets `out.mass_ruled_out` of frame t and `sighted_now` of t).

## C. Arms — **PASS** (comparison caveats feed P1-1 and P2-4)

- PLANNER: `pipe.motion_a(out, search_yaw_hold=False)` is exactly the native `planner_like` branch for behaviour
  `planner` (bench_batched.py:682-683). With a tuple return, `request` becomes None, so `teacher_mask` is None and
  `allow_latch = planner_like = True` as in the native path; `stop_hold_latch` is False in the plan, so no latch.
  The actor still runs but only writes the requester's own buffers. Equivalent to the native planner (no recorded
  reference exists; P3-C1: an optional 32-env smoke against `run_batch_batched(requester_hook=None)` would prove it).
- SPIN: v = 0 (O frame), yaw = +1.5708 rad/s; the planner `yaw_rate_max` is also 1.5708, so not clamped (smoke:
  applied yaw 1.5708, speed 0 after the scan).
- D layer: D's start-up SCAN overrides every requester, so all three arms are **identical per env until that env's
  scan ends** (verified on the smoke: 0 of 32 envs differ). In the port-check POLICY data (rule C ON, these cells):
  SCAN lasts 42-43 steps in most envs (min 4); **134 of 414 `det_range` settlements and 340 of 510 `any_range`
  settlements happen on SCAN steps**; 158 of 419 first detections are on SCAN steps. Such pairs contribute exactly 0
  to the C4 differences (dilution, not bias). PLANNER can also incur RECOVER→SCAN forfeits and crash truncation that
  SPIN cannot; both are legitimate properties of the reward, but they are additional reasons C4 can move for reasons
  other than search quality (see P2-4).

## D. Analysis code vs preregistration — **PASS** with P2-1 and P3 notes

Checked and correct: `at_risk` (includes the detection step, excludes later steps; alive is a prefix in this bench),
C1 O/E and the log2-nearest grid choice, NaN handling (`in_range` False on NaN; `nanpercentile`), AUC (Mann-Whitney
with average ranks; ties ½), whole-episode bootstrap with fixed seed, C3 masks (t ≥ 10 s = step ≥ 100, alive,
GT in grid; tested only with ≥ 30 episodes and PC-a ≥ 0.95), the "two consecutive misses" index (`i+2`), survival
recursion (pay mask `~d_scan`, S updated on SCAN steps, settlement pays `k_s·S_{t−1}` and skips `m_t`), discount
from t = 0, route-excluded envs skipped before outcome mapping, outcome codes (0..7 match `OUTCOME_NAMES`),
pairing on (cell, env), verdict precedence (VOID → STOP_BELIEF → GO → HOLD; synthetic tests give exactly the §6
labels, `det_range` preferred when both pass).

- **P2-1 (prereg 101-104 vs 17-18; g0_analyse.py 37-54).** §4 says "`G = k_s` if the episode settles". With §1's rule
  "SCAN steps pay 0 but still update S", a settled episode earns `k_s − k_s·Σ_{SCAN t<t_s} S_{t−1} m_t`, not `k_s`
  (synthetic check: two SCAN steps then settlement → G = 1.62 with k_s = 2). The start-up SCAN (~42 steps) precedes
  almost every settlement, and in the smoke it removes ~0.37 of S (eta 2), so this is not a corner case. The code is
  the correct reading of §1 (and of the design note, whose "exactly k_s if detected" has the same flaw). Also
  unstated: a settlement **on** a SCAN step still pays `k_s·S_{t−1}` in the code (134/414 `det_range` settlements
  in the port data are on SCAN steps). Fix: correct §4's formula, state the SCAN-step settlement rule, and state that
  G1's implementation must use the same rule.
- P3-D1: the `G_gamma` bootstrap uses seed `SEED + 1` (g0_analyse.py:230); the prereg says seed 20261208. Harmless,
  but say so in the prereg.
- P3-D2: `describe()` "S_T of the never-detected timeouts" (258-264) includes episodes settled at a sighting (S = 0);
  under `any_range` that is all 90 (median 0.0 in the smoke). For the design's "late-signal vanishing" check, report
  it over unsettled never-detected episodes.
- P3-D3: "first detections without a GT sighting" (265) compares the frame-t detection with the t+dt fully-in-frame
  judgement; it includes clipped or edge true detections (more so under SPIN at 9°/step), not only false positives.
- P3-D4: the "compared with the 90 of the A/B arms" output (§7) is only `never_keys`; the comparison is manual.
- P3-D5: cheap integrity additions: `belief_updates == rec rows` per cell; recorder `det_valid & alive` equals
  telemetry `detected`.
- P3-D6: the selftest does not cover verdict precedence, `at_risk` without a detection, or C4 pairing; I exercised
  them ad hoc and they behave as specified; adding them would make the fail-closed selftest complete.

## E. Criteria design

### P1-1 — the known-bad control is not verified bad, and C4 cannot tell reward quality from search quality

- C4 compares total G, which for any settled episode is `k_s − forfeit` regardless of how it was found, and for an
  unsettled one is the belief harvest. So the paired `G(PLANNER) − G(SPIN)` is mostly the **ground-truth settlement
  difference** plus the harvest gap of unsettled pairs. C4 therefore passes whenever the planner settles more often,
  even if the belief shaping pays spinning as much as searching (the hacking risk the design names), and it fails
  whenever spinning genuinely reaches the settlement event more often — in which case a correct reward *should* rank
  SPIN higher.
- Spinning is not known-bad for this event by construction: the target starts 5-15 m from the start
  (`target_dist_range`) and moves at 1.0-1.5 m/s; a spinning vehicle sees the whole 10 m disc every 4 s. The smoke
  already shows SPIN ahead on ground truth (6 s, not evidence): `det_range` settled 14 vs 12, any-range sighted
  28 vs 24, and C4 `diff_G` −0.085 with CI [−0.204, −0.005].
- Consequence: §6.4's sentence "the reward does not rank the scripted planner above spinning, and G1 does not start
  with it" would be stated about a reward that may be ranking correctly; and a C4 PASS would not show that the
  shaping resists spin-harvesting.
- **Required fix (before the run):** add a ground-truth precondition per variant, from recorded telemetry: paired over
  the same pairs, `D_GT = γ^{t_s}·1[settled]` (and the settled-by-60 s indicator) PLANNER minus SPIN, B = 2000,
  fixed seed. Only if its 2.5th percentile > 0 is SPIN "verified known-bad" and C4 evaluated as now; otherwise C4 for
  that variant is **NOT_INFORMATIVE** (neither pass nor fail), and if no variant is informative the verdict is
  G0_HOLD with the reason "known-bad control not bad on ground truth". Restrict §6.4's wording to informative C4
  failures. (P2-4 adds the shaping-only view.)

### P1-2 — `any_range` must not be able to carry a GO

- In the port-check POLICY data on these cells (rule C ON; V1 requires G0's POLICY arm to reproduce them exactly):
  all 90 never-detected timeouts were sighted at any range, **none within 10 m**; their first sighting has median
  step 41, and **47 of 90 first sightings are on SCAN steps**. Under `any_range` the search term therefore settles in
  every one of the episodes §1 says the reward is meant to fix, about half of them before the policy controls the
  vehicle (SCAN pays the remainder automatically). Overall, 340 of 512 `any_range` settlements are on SCAN steps.
  A GO with `any_range` (§6.3 fallback; `verdict()` picks it when only it passes C4) would select a variant that is
  structurally inert on the target population.
- **Required fix:** make `det_range` the only GO-eligible variant (keep `any_range` computed and reported), **or** add
  an eligibility rule fixed now, e.g. "the selected variant leaves ≥ 50 % of POLICY never-detected timeouts unsettled
  at 60 s, and < 50 % of all its settlements fall on SCAN steps". Also reword §4's rationale: simple_v1 already treats
  an any-range GT sighting as observable under the 2026-12-07 decision (outcome_reward.py:594-596), so the reason for
  preferring `det_range` is the inert-on-the-90 property, not that decision.

### P2-2 — C1 and C2 are dominated by the unpaid, arm-identical start-up SCAN

- 158 of 419 first detections (38 %) occur on SCAN steps (port data). During the scan the prior is uniform over the
  40 m arena while the target was placed 5-15 m away, hidden; hazard is high (fresh mass swept) and detections are
  frequent, then both fall after the scan. Effects: eta* (smoke 2.1, from the scan alone) mixes a prior-misspecified
  phase that the reward never pays with the paid phase — and eta_sel is fixed for G1 here; the pooled AUC partly
  scores "early vs late" (the uniform-coverage baseline does not control this, because seen-cell counts do not decay
  with time).
- Fix (recommended in the same amendment): report C1 and C2 separately for SCAN and non-SCAN at-risk steps (events
  on non-SCAN steps, exposure = hazard on non-SCAN at-risk steps), add a time-only baseline AUC (e.g. the
  cross-episode mean hazard at that step index) and/or a time-stratified AUC, and state which eta governs G1 if the
  SCAN and non-SCAN etas fall in different grid cells. Preferably gate C2 on non-SCAN steps, the steps the reward
  actually pays.

### P2-3 — C3 can pass vacuously

- C3 passes when the belief has *not* ruled out the true region. PC-a only shows that rho ≈ 1 under the uniform
  prior (it accepts a valid case and checks normalisation/index); nothing required shows that the test detects a
  ruled-out region. The descriptive "rho after two consecutive GT misses" (smoke median 0.031, n = 5) is that control.
- Fix: make it required (e.g. n ≥ 30 and median rho < 0.1; otherwise C3 NOT_TESTED → HOLD), per AGENTS "pair every
  negative test with a positive control and assert a non-zero count".

### P2-4 — C4 needs a decomposition to be interpretable

- Report per arm and variant: the shaping part `k_s Σ_{paying t<t_s} S_{t−1} m_t`, the settlement part, the forfeited
  SCAN part, the paired shaping-only difference (all pairs and pairs where SPIN does not settle), and the number of
  pairs whose settlement falls on an identical SCAN step (zero difference by construction). Descriptive only; it is
  what lets the results review attribute a C4 outcome.

### Other design points (no change required)

- C1 range [0.25, 4] can fail; C2 0.70 / 0.60 and C3 0.1 / 0.5 are defensible and can fail. Thresholds were not
  tuned on these numbers; the two-variant design was motivated by the smoke and is disclosed (§4, §8).
- The variant selection rule is fixed before measurement; with P1-2 applied it is also sensible.
- P3-E1: detector range reaches ~11.6 m (range_scale up to 1.16) while the belief models 10 m; first detections
  beyond 10 m get hazard only from nearer cells (a limit to name in §8).
- P3-E2: `mass_ruled_out_t` measures the effect of commands ≤ t−1 (plus the 1-2 step actuation delay) while the SCAN
  mask marks command t; the boundary misattribution is a few steps per scan (negligible for G0; G1 should note it).
- P3-E3: eta_sel on an exact log2 tie picks the lower grid value (deterministic; say so).

## F. Run safety — **PASS** (P3 notes)

- Clean-tree + expected-SHA guard (run_g0.py:141-143), output `~/motar_tmp/vnext_search_v1_g0_20261208/run`
  created with `exist_ok=False` (refuses reuse), summary rewritten after every cell, actor checkpoint SHA and actor
  digest checked, per-cell kernel snapshot with `INVALID_HOST` abort inside `SRD.cell`, per-cell compute timeout
  1800 s, the plan's resources (GPU jobs 1, preparation on cores 12-15, never 4/5), same caps as the port check.
- Time: the port check took ~190 s per 128-env cell (5 cells in 16 min including preparation); 12 cells ≈ 40-45 min
  vs the 4800 s cap (~1.8× margin). The recorder adds one small host sync per step. Disk: ~0.1 GB expected vs 11 GB
  free on `/`.
- P3-F1: the launch command (env vars, `PYTHONPATH`, `timeout -k 30 4800`, `prlimit --as=60e9`, `taskset -c
  0-3,6-11`, `nice -n 10`) and the `KERNEL_BEFORE.txt` / `KERNEL_AFTER.txt` files that `g0_analyse.main` reads from
  the run's parent folder in the form `kernel_faults_before=N …` (g0_analyse.py:323-324) are not in any committed
  file. Record the exact command (as the port check's RUN_PLAN did) before launch; the analysis fails closed if they
  are missing. Also name the analysis interpreter (aerialgym, `PYTHONNOUSERSITE=1`) for bootstrap reproducibility.
- P3-F2: `docs/evidence/vnext_search_v1_g0_2026-12-08/__pycache__/` exists (created 16:05:57 by the author's selftest,
  not by this review); it is ignored by `.gitignore` (`*.pyc`), so it does not break the clean-tree guard. Do not
  stage it. The tree was changing during this review (`docs/EXPERIMENTS.md` became modified); the review binds the
  three hashes above.

## G. Required fixes for PASS (exact)

1. **P1-1**: add the ground-truth precondition for C4 (paired `γ^{t_s}·1[settled]` and settled-by-60 s, PLANNER −
   SPIN, per variant, bootstrap B = 2000 with a stated seed); C4 is evaluated only when its 2.5th percentile > 0,
   otherwise NOT_INFORMATIVE; HOLD reason "known-bad control not bad on ground truth"; restrict §6.4's sentence to
   informative failures. Implement in `c4_known_bad`/`verdict` and the selftest.
2. **P1-2**: make `det_range` the only GO-eligible variant (or add the fixed eligibility rule above) in §4/§6 and in
   `verdict()` (g0_analyse.py:287-289); fix §4's rationale.

Strongly recommended in the same amendment (P2): correct §4's G formula and state the SCAN-step settlement rule
(P2-1); SCAN/non-SCAN split and a time baseline for C1/C2, and say which eta governs G1 (P2-2); make the two-miss
control required for C3 (P2-3); add the C4 decomposition (P2-4). `run_g0.py` needs no change (optional P3-B1 frame
assertion). Since the files are not yet committed, these are edits to the draft, not amendments; a short r2
re-review of the changed lines is advisable.
