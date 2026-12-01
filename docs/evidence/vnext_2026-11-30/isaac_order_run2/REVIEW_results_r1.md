# Independent results review r1: vNext Isaac reward-ordering check, run2 (v2 preregistration)

- Reviewer: Claude Opus 5.5 (model id claude-opus-5-5), fresh context, read-only on every input. Written 2026-12-01.
- I wrote only into `/home/fair/motar_tmp/vnext_20261201_codex/review_order_run2/`. I launched no GPU process and
  edited and committed nothing. Python ran with `CUDA_VISIBLE_DEVICES=""`, `PYTHONNOUSERSITE=1`, `-I`, `ulimit -v 16777216`
  and `timeout`, using `/home/fair/miniconda3/envs/aerialgym/bin/python`.
- Reviewer scripts and outputs in this folder: `recompute.py` -> `recompute_stage1.out` (independent W, V1, V2, V4,
  items and known-bads from the raw NPZ/JSON with the pinned `outcome_reward.py` loaded by path), `final_dist.py` ->
  `final_dist.out`, `brake.py` -> `brake.out`, `i6dbg.py` (output quoted in F4), `i4terms.py` -> `i4terms.out`.
  (`final_dist.out` stops with a traceback at Stage 0 FINAL_CYCLE. Its 120-step episodes are censored (end_step = -1).
  Every row printed before that is valid.)
- Abbreviations: P = `order_clone_v2/docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md`; RUN = `isaac_order_run2/`;
  RN = `order_clone_v2/tools/vnext_order_run.py`; WR = `order_clone_v2/aerial_gym/task/navrl_task/navrl_vnext.py`;
  ORW = `order_clone_v2/motar_vnext/outcome_reward.py`.

## Verdict: **PASS_WITH_LIMITS**

The recorded label **`ORDER_INVALID`** is correct. One validity condition decides it: **V4 (scripted controls)**.
FINAL_075 realised SAFE_MISS in **0 of 122** included episodes (118 SUCCESS, 4 CRASH), against a floor of 90 %. V1, V2,
V3, V7 and V8 hold, and so do V5 and V6. Per P §8 and §9, **no item is interpreted**. The run must be recorded as it is,
diagnosed, and fixed under a new dated file (v3) on seeds 63101-63103/63111, with an independent review and a new user
approval. Seeds 63001-63003/63011 are consumed and are never reused for a gate. C1 stays blocked because the
reward-ordering prerequisite (`ORDER_PASS`) is not met.

The limits are on how the run is read and reported, not on the label:
- The analysis output still prints item statuses (HOLDS/FAILS). Those must not be reported as results (F8).
- The FINAL_060/FINAL_075 control failure also distorts the numbers of I2b and of I6's paired part (F3). The I6 bound
  test also has a definition defect (F4).

## Q1. Execution as preregistered

No deviation that affects validity. Checked:

| Requirement | Observed (source) | Status |
| --- | --- | --- |
| Clean clone of the launch commit | `run_config.json.git` in both stages: head `01dc7f92682f…`, branch vnext/dev, status_lines 0. One HEAD, one pin set, one prereg record and one receipt across all 32 episode files (my check). `git status --porcelain --ignored` in the clone is empty now. | OK |
| Prereg bytes | SHA-256 `583556626130…` in run_config, the preflight `v2_prelaunch_after_approval.json` and `stage1_projection.json` | OK |
| 35 source pins (P §15) | I hashed every file in the clone against the P §15 table: 0 mismatches. The run_config pin values in both stages are the same set (keys there are short names). analysis.json `analysis_pins` match. V8 `live_source_pins_match`. | OK |
| EC-1 receipt | `f16ccfc79eb1…` in both run_configs | OK |
| Approval | `user_approval_v2_20261201.json`: 14:03:11 KST, scope "Stage 0 then Stage 1 only if Stage 0 qualifies", 01dc7f9, order_clone_v2, isaac_order_run2. Stage 0 run_config created 14:03:22. | OK |
| Pre-run review | `review_order_prerun/REPORT.md` (no open P1), `encoding_repair_review/REPORT.md` (no open P1/P2) | OK |
| Stage 0 plan | 12 batches, seeds 69701/69711, 128 envs x 120 steps (`stage0/run_config.json` plan) | OK |
| Stage 1 plan | 20 batches: S_H 63001/63002, plus 63003 for HOVER and A_R6, S_F 63011; 128 envs, 600 steps (`stage1/run_config.json`) | OK |
| Seeds and settings per batch | `VNEXT_SEED` = 7000 + `NAVRL_SEED` in all 20 Stage 1 episode files. Filter, latch, scan, start, force-final, RECOVER off, drift off and ray covariance per behaviour match the P §5 table. TF32 matmul/cudnn True. V8 `outside_allowed` {}. | OK |
| Caps | `caps_s` scripted 360, planner 720; `stage_cap_s` 1800/5400; cores 0-3,8-11,14-23; RSS cap 24 GB; VRAM limit 7444 | OK |
| Memory qualification (P §12.6) | M = max(p_i - b_i) = 6020 MiB (HOVER 6610-590, A_FINAL 6600-580; `stage0/batches.jsonl`). Every Stage 1 start recorded `qualified_increment_mib` 6020 and a baseline of 572-577 MiB, so b+M <= 6597 <= 7444. Highest whole-GPU sample in Stage 1: 6609 MiB. | OK |
| Compute projection (P §12) | `run2_logs/stage1_projection.json`: step 0.136196 s (largest non-planner mean, HOVER > 0.124106). Planner multiplier 2.5 (largest observed ratio 0.14081/0.08967 = 1.57 < 2.5). Build time 30 s (largest observed 13.18 s < 30). Stage 1 projection 2847.2 s, plus Stage 0 elapsed 540.6 s, gives 3387.9 s = 56.5 min <= 90, so 63003 is kept. My arithmetic: 15x(30+600x0.136196) + 5x(30+600x0.136196x2.5) = 2847.2 s. Recorded 14:12:54, before the first Stage 1 start at 14:13:20. | OK |
| Stage wall caps | Stage 0: first start to last record 539.6 s, 1260 s left of the persisted deadline. Stage 1: 1184.1 s, 4216 s left (ledger times vs `stage_deadline_unix`). | OK |
| Host faults (V7) | Crash count 0 -> 0 for all 32 processes (ledgers). `crash_before.txt` = 0. No `host_faults.txt`. | OK |
| Process exits | All 32 COMPLETED, rc 0, `nonzero_exit_after_write` false. `SHA256SUMS_stage0`/`_stage1` verify (`sha256sum -c`). | OK |
| Freeze | Clean tree recorded at every batch (V8 `dirty_tree_batches` []). Operator loop scripts live outside the repository. | OK |

**Load-guard stops and `--resume` (P §12 items 3 and 6). Compliant; no effect on validity.**
- The runner's guard (RN 1256-1281) refused STRAFE_BLIND_69701 (load 3.14), FINAL_030_69711 (3.43), FINAL_075_69711
  (3.02) and A_FINAL_69711 (3.17).
- Each refusal is written as a `refused` event *before* any `start` event (RN 1574-1578). No worker was spawned, so no
  failed batch exists. The resume logic counts a batch as failed only if it has an `end` record (RN 1497-1507).
  `--retry-failed` was never used.
- The operator's loops (`run2_logs/stage0_resume_loop.sh`, `stage1_loop.sh`) waited for load <= 1.5. They then re-ran
  the exact command with `--resume`, and continued only if the last ledger event was a refusal for load alone.
- §12.3 explicitly allows "exact-config resume". The runner refuses a resume whose configuration differs (RN 1449-1458).
  It also reuses the persisted `stage_deadline_unix` instead of resetting it (RN 1459-1464), as §12.6 requires.
- Every batch that ran started at 1-minute load <= 3.0: Stage 0 0.30-2.83, Stage 1 1.33-2.94 (ledger `guard.load1`).
- The load came largely from the run itself. Within Stage 0 the start load rose 0.30 -> 2.04 -> 2.47 -> 2.81 over
  consecutive batches.
- Effect: none on V1-V8, outcomes or returns. Timing (projection inputs, planner whole-step time) was measured on a host
  at load 1.3-2.9. It is descriptive only and within the preregistered guard. It is not an idle-host timing figure.
- Limit: the loop scripts are an operational addition that P does not name. They changed no criterion or source. A
  future v3 should put the cool-down into the source or name it in the preregistration (F6).

## Q2. Recompute and verify the label

My independent recomputation (`recompute_stage1.out`) reproduces `stage1/analysis.json` and `summary.txt` to the printed
precision:

| Item | n | mean | 95 % CI | floor | analysis status | reviewer |
| --- | --- | --- | --- | --- | --- | --- |
| I1a HOVER - RECKLESS | 256 | 16.467 | [15.684, 17.218] | 256 | HOLDS | same |
| I1b A_R6 - HOVER | 384 | 2.198 | [1.723, 2.681] | 384 | HOLDS | same |
| I2a FINAL_075 - FINAL_030 | 122 | 25.306 | [24.338, 26.119] | 120 | HOLDS | same |
| I2b FINAL_060 - FINAL_075 | 122 | -19.163 | [-20.679, -17.699] | 120 | FAILS | same |
| I3 GTSTOP - RECKLESS (RECKLESS crashed, twin did not) | 75 | 18.303 | [17.912, 18.697], 0 non-positive | 50 | HOLDS | same |
| I4 ALIGNED - BLIND, concordant pairs | 215 | -0.082 | [-0.246, 0.074] (all pairs -0.394, n 256) | 150 | FAILS | same |
| I5 | 748 crash + 125 contact = 873 episodes, 0 with return >= 0; largest positive step sum 11.136 < U 12.0 | | | 100 | HOLDS | same |
| I6 | bound held 120/122; approach > 0 in 120/122; paired FINAL_060 - CYCLE -8.918 [-10.646, -7.217] | | | 120 | FAILS | same |

- **Validity.**
  - V1: 4 groups, each with a single hash tuple across behaviours.
  - V2: 0 unfinished envs; end codes are only {0..5}.
  - V3/W: outcome identical at every step in all episodes. Largest |return diff| 2.33e-8, largest step diff 3.73e-9,
    largest wrapper vs task 0.0. Runner capture mismatches are 0 (`runner_diagnostics`).
  - V4: FINAL_030 118/122 CONTACT (96.7 %) ok. FINAL_060 118/122 SUCCESS (96.7 %) ok. **FINAL_075 0/122 SAFE_MISS
    (0 %) FAIL**. FINAL_CYCLE >= 3 cycles 117/122 (95.9 %) ok, counted both from phase transitions and from the JSON
    `cycles`. Placement 122/128 >= 120 ok.
  - V5: every floor met. V6: every gating known-bad fails its item (reviewer recomputation below). V7 ok. V8 ok
    (analysis.json `validity.V8`).
- **Known-bads (reviewer recomputation):**
  - KB1: I6 bound violated in 117/122 (>= 90 %).
  - KB2: 873/873 crash/contact returns >= 0; I3 -6.697 [-7.088, -6.303].
  - KB3: I4 -2.355 [-2.688, -2.037].
  - KB4: I2b -19.163 (unchanged from the base run; see F7).
  - KB5: I1b -3.698 [-4.286, -3.133].
  - KB7: I2a -0.809 [-1.172, -0.457].
- **Which condition decides the label:**
  - V4 is the only validity condition that fails.
  - P §9: `ORDER_INVALID` applies if V1, V2, V3, V4 or V8 fails. `ORDER_FAIL` requires V1-V4, V7 and V8 to hold, so it
    is excluded. `VOID_HOST_FAULT` is excluded because V7 holds.
  - The label is therefore `ORDER_INVALID`, and the analysis code prints exactly that.
- **What §9 permits:**
  - Record the run as it is, with per-term sums.
  - Diagnose from the logs. This is allowed, and the logs may motivate the fix.
  - Write a v3 preregistration stating every change and why.
  - Update and pass the CPU bench and unit tests.
  - Independent review, then the user's single-use approval, then a rerun on 63101-63103/63111.
  - The label is CONDITIONAL until this review completes.
- **What §9 forbids:**
  - Interpreting any item (P §8: "otherwise no item is interpreted").
  - Relabelling the run (for example as ORDER_FAIL because I2b/I4/I6 "fail", or "partial pass" because I1a/I1b/I3/I5
    "hold").
  - Reusing 63001-63003/63011 for a gate.
  - Treating the run as meeting the C1 reward-ordering prerequisite.

## Q3. Diagnosis of V4 (descriptive, P §9 step 2)

**Distances realised** (`final_dist.out`, Stage 1, included envs, p0/p5/p50/p95/p100):

| Behaviour | stop target | d at stop step (judge, after the step) | minimum d | final d | outcomes |
| --- | --- | --- | --- | --- | --- |
| FINAL_030 | 0.30 | never stops (CONTACT first) | 0.354/0.356/0.379/0.399/1.358 | = min | 118 CONTACT, 4 CRASH |
| FINAL_060 | 0.60 | 0.555/0.560/0.575/0.595/0.598 | 0.414/0.414/0.422/0.469/1.358 | 0.416/0.417/0.425/0.473/1.358 | 118 SUCCESS, 4 CRASH |
| FINAL_075 | 0.75 | 0.705/0.710/0.725/0.745/0.749 | 0.563/0.564/0.572/0.620/1.358 | 0.565/0.567/0.575/0.623/1.358 | 118 SUCCESS, 4 CRASH |

- In 96.7 % of episodes the minimum distance is below the stop distance, by p50 0.178 m and p95 0.186 m, for both
  FINAL_060 and FINAL_075.
- Every FINAL_075 episode ends at <= 0.70 m, inside the SUCCESS zone (ORW 25, 67-74). None ends in the SAFE_MISS band
  (0.70, 0.85]. Stage 0 shows the same: FINAL_075 0/123 SAFE_MISS, 119 SUCCESS.
- The 4 CRASH episodes are the same layouts in all three behaviours (minimum d 1.358 m). The vehicle crashed into a bar
  on the way in.

**Distance definitions in the source. They are identical, so there is no definition mismatch.**
- Scripted law: RN 556-568. `_gt` takes `p` from `rt.true_state(task)` (WR 740-744 = `obs_dict["robot_position"]`) and
  `tgt = task.target_position`. `_toward` computes `d = (tgt - p).norm()`, the 3D distance between centres.
  - `_final_speed` (RN 578-584): `d_eff = d - v_prev * 0.2` and `v = min(0.5, sqrt(0.1^2 + 2*0.5*max(0, d_eff - d_stop)))`.
    The stop is latched once `d_eff <= d_stop` (RN 608-616).
  - `v_prev = vc` is the **commanded** closing speed (RN 616; constants at RN 184).
- OutcomeTracker input: in `judge`, WR 974 computes `tdist = (p - tgt).norm(dim=-1)` from the same `true_state` position
  and `task.target_position`.
  - WR 977: `contact = captured_now | tdist <= CONTACT_RADIUS_M (0.40, WR 178)`.
  - WR 987: `self.outc.step(..., tdist, v.norm(), ...)`. It applies SUCCESS zone <= 0.70, band (0.40, 0.85], hold at
    speed <= 0.15 m/s for 2 s, and a 1 s majority window (ORW 24-30, 61-74).
- The reward and the log use the same tensor: `target_dist=tdist` (WR 1005). The logged `target_dist` is the captured
  argument of `outc.step` (RN 683). The runner's capture mismatch counter for `target_dist` is 0 in every batch.
- The only difference is timing. The requester reads the state before `task.step` (RN 942-944) and the judge reads it
  after. That accounts for the 0.04 m drop between "d at step before stop" (p50 0.616 / 0.767) and "d at the stop step"
  (p50 0.575 / 0.725). It is part of the latency, not a different definition.

**Cause: latency and braking overshoot of the scripted law under Isaac dynamics** (`brake.out`, n = 118 each):
- At the step before the stop, the commanded speed (`u_policy`) is p50 0.154 m/s (p5-p95 0.107-0.197).
- The **measured** horizontal speed is p50 0.437 m/s (0.396-0.459). The vehicle lags the commanded deceleration
  profile by roughly 0.28 m/s.
- The law's latency term uses the commanded speed, so it anticipates only about 0.03 m (0.154 x 0.2 s). The vehicle then
  travels p50 0.188 m (0.144-0.213) over 9-11 steps after the last command to move.
- The overshoot below `d_stop` grows with the per-env delay draw: p50 0.135 m at delay 1 (n 52), 0.184 m at delay 2
  (n 66).
- The FINAL_075 stop target is only 0.05 m above the 0.70 m SUCCESS boundary, so every non-crash episode crosses into
  the SUCCESS zone.

This is a property of the scripted control (its parameters, and the use of commanded instead of measured speed for
latency compensation) combined with EC-1 delay and Lee-controller dynamics. It is not a defect in the outcome or reward
code. W holds exactly.

## Findings

**F1 (P3, confirmation).** The label `ORDER_INVALID` and its validity basis are correct and fully reproduced (Q2).
Every item number, KB status and validity status matches between my recomputation and `stage1/analysis.json`.

**F2 (P2, diagnosis for v3).** V4 fails because of latency and braking overshoot, not a definition mismatch (Q3).
- Law, outcome, reward and log all use the 3D centre distance from the same state tensors (RN 556-568 vs WR 974/987/1005).
- Measured speed at the stop decision is about 2.8x the commanded speed. The latency term uses the commanded speed
  (RN 581, 616). The realised overshoot is 0.135-0.184 m against a 0.05 m margin.
- The CPU bench smoke (first-order dynamics, 2 envs x 40 steps) could not reveal this. Stage 0 on Isaac did (F5).

**F3 (P2, reading limit).** The same overshoot invalidates the *meaning* of the FINAL_060 control, and with it the
numbers of I2b and I6's paired part.
- FINAL_060 holds at about 0.42 m: minimum d p0 0.414 m, only 14 mm outside the 0.40 m CONTACT radius. The delay-2
  median is 0.416 m.
- Holding there means the overshoot penalty -5 x (0.60 - d) (ORW 175) applies on every hold step. FINAL_060's
  approach-term mean is -19.645, against -0.471 for FINAL_075 (`recompute_stage1.out`, per-term sums).
- That one term accounts for I2b = -19.163 and for FINAL_060's mean return of -8.52, which drives I6 paired to -8.918.
- These "FAILS" therefore compare behaviours other than the preregistered ones (stop at d* = 0.60 vs safe miss at 0.75).
  They are uninterpretable, as §8 already requires.
- FINAL_060's 96.7 % SUCCESS realisation rests on a 14 mm margin to CONTACT. A v3 control must not depend on that.

**F4 (P2, analysis definition defect for v3).** The I6 bound B can be negative.
- P §6 and the analysis (`vnext_order_analyse.py` `i6_bound`) define B = k_a x (d_best at first FINAL entry - min over
  FINAL steps of max(d, 0.60)). There is no max(0, ·).
- In FINAL_CYCLE env 27 and env 46 (both CRASH, 1 cycle), the vehicle moved away during its FINAL steps
  (d[f0] 2.652 > d_prev 2.602; 2.672 > 2.635). This gives B = -0.0498 and -0.0370, while the approach sum is 0.0 (the
  gain is clamped at >= 0, ORW 173).
- The "100 % of episodes" condition therefore fails 120/122 with no farming. The 2 non-positive approach sums are the
  same 2 episodes.
- The intended guarantee is approach sum <= k_a x max(0, ·). v3 must fix the definition and add a synthetic negative-B
  control. This does not change the label.

**F5 (P2, process, not a deviation).** The V4 failure was visible before Stage 1 consumed the interpreted seeds.
- `stage0/analysis.json` (14:12:44) already showed FINAL_075 0/123 SAFE_MISS (V4=FAIL).
- Stage 1 started at 14:13:20.
- P §12.4/§12.6 qualify Stage 1 on V1-V3, memory and compute only, and forbid interpreting Stage 0 values. Proceeding was
  therefore the preregistered path and is compliant.
- The result is that 63001-63003/63011 are now burned for a run that could not pass V4. v3 should make realisation of
  the scripted controls (V4, measured on development seeds at full episode length) a Stage 0 stop condition before any
  interpreted seed.

**F6 (P3, operations).** The load-guard stops and the exact-config resumes complied with §12 items 3 and 6 (Q1).
- No batch started above load 3.0. No failed batch existed, so nothing was retried. The deadline was not reset.
- The cool-down loop is an undeclared operator wrapper. The guard is mostly tripped by the run's own consecutive Isaac
  builds.
- Timing figures (projection and planner whole-step time) come from a host at load 1.3-2.9 and are descriptive only.
- v3: put an inter-batch cool-down in the runner or name it in the preregistration.

**F7 (P3, sensitivity gap).**
- KB4 "fails I2b" vacuously. Base I2b already fails, and FINAL_075 never produced SAFE_MISS. Changing r_success/
  r_safe_miss shifts both members of the pair by the same terminal, so KB4 gives -19.163, identical to the base.
- Likewise KB7's I2a check relied on FINAL_075 being SUCCESS rather than SAFE_MISS.
- The I2 known-bads have not been shown to be sensitive under realised controls. v3 needs V4 to hold before KB4/KB7
  mean anything.

**F8 (P2, reporting).** `summary.txt` and `analysis.json.decision.item_status` print HOLDS/FAILS per item under an
`ORDER_INVALID` label.
- In any report, keep these as recorded-but-uninterpreted computations.
- `summary.txt`'s I5 "n 748" is crash episodes only. The I5 population is 748 crash + 125 contact = 873.

**F9 (P3, provenance).**
- (a) The ledger `end` records carry `crash_after` and peak GPU/RSS but no post-process GPU-baseline/load reading.
  P §12.5 says "Crash count and GPU/load guard are recorded before/after each process". The after-crash-count, which
  V7 uses, is present.
- (b) `analysis.json`/`summary.*` are not covered by `SHA256SUMS_stage*`, which were written before analysis. I found no
  durable record of the analysis invocation (CUDA hidden, 16 GiB, 30 min) besides the logs.
- My independent CPU recomputation reproduces every number, so neither point affects validity. The evidence commit
  should bind the analysis outputs by SHA-256.

**F10 (P3, descriptive context for v3; not an item result).**
- I4's 215 concordant pairs are all CRASH (175) or OUT_OF_BOUNDS (40). There are no TIMEOUT pairs, because 1.2 m/s
  strafing ends early.
- Per-term mean (ALIGNED - BLIND) on those pairs (`i4terms.out`): blind +0.207, first_detect -0.251, info -0.060,
  smooth +0.015, unknown +0.012. Return -0.082, and ALIGNED episodes are 0.67 steps shorter.
- So the one-shot first-detection term offsets the blind-motion term in these short episodes.
- Any v3 change motivated by this must be declared as log-motivated (§9 step 2/3) and reviewed. It is not a reason to
  reread this run's I4.

## Q4. What a v3 fix-and-rerun preregistration must address (not drafted here)

1. **FINAL scripted controls that realise their outcome with margin.** Options include latency compensation on
   measured closing speed or velocity rather than the commanded one, a braking-distance term calibrated from logged
   overshoot, or closed-loop hold to a target distance instead of a zero command after the stop.
   - Stop targets should sit well inside their bands: the SAFE_MISS band (0.70, 0.85] is only 0.15 m wide, and the
     FINAL_060 control must stay clear of the 0.40 m CONTACT radius.
   - State the acceptance on *realised* distance as well as outcome.
2. **Decide what FINAL_060 represents.** If it stands for "stop at d* = 0.60", its realised hold distance must be near
   0.60. Otherwise I2b and I6 compare behaviours charged by the overshoot penalty (F3).
3. **Stage 0 qualification must include V4.** Control realisation at full episode length on development seeds, as a
   stop-before-Stage-1 rule. Consider a dedicated full-length FINAL dev batch on Isaac, because the CPU bench cannot
   reproduce the overshoot (F2, F5).
4. **I6 bound.** B = k_a x max(0, ·), or an equivalent, plus a negative-B synthetic test (F4).
5. **KB4/KB7 sensitivity.** Must be demonstrated under realised controls (F7).
6. **I4 design.** If the I4 design (concordance population, first-detection interaction) is changed, justify it as
   log-motivated and keep the criterion fixed before measurement (F10).
7. **Operations.**
   - An in-source or preregistered inter-batch cool-down for the load guard (F6).
   - A post-process guard reading in the ledger, and SHA-256 binding of the analysis outputs (F9).
   - Fresh pins, seeds 63101-63103/63111, a new review and a new single-use approval (P §9 steps 3-8).
8. **B0 receipt.** Unaffected if only `RewardConfig` values change (§9 step 5). A change to the runner's scripted
   control is a runner-source change: it needs new pins and an amendment decision, but no simulation-source change to
   B0.

## Wording limits for reporting this run

- **Say:**
  - "Run2 (v2 prereg, 01dc7f9) is `ORDER_INVALID` (V4: the FINAL_075 scripted control realised SAFE_MISS in 0/122
    episodes; 118 SUCCESS, 4 CRASH); V1-V3, V7, V8 held; no ordering item is interpreted; independent results review
    PASS_WITH_LIMITS."
  - The descriptive overshoot diagnosis (Q3), labelled as diagnosis.
  - The planner-A metrics (P §10) only as descriptive development references on the order-check seeds, from an
    ORDER_INVALID unit, not X3 evidence. For example, A_R6 n 384: crash 0.005, success 0.315, return 2.763 (summary.txt).
- **Do not say:**
  - "The reward ordering failed (or passed)".
  - "I1a/I1b/I2a/I3/I5 hold" or "I2b/I4/I6 fail" as results.
  - That the reward prefers success over safe miss, or anything about blind vs aligned motion.
  - That C1's reward prerequisite is met or partly met.
  - Any relabelling, or reuse of 63001-63003/63011 for a gate.
- C1 remains NO-GO pending a v3 `ORDER_PASS`. Its separate implementation, smoke, review and approval gates also remain.
