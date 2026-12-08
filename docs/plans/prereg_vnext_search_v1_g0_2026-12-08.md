# Preregistration: search_v1 gate G0 — can the belief carry a search reward? (2026-12-08)

Status: PREREGISTERED_NOT_RUN. Branch `vnext/dev`. Family `vnext` in `docs/EXPERIMENTS.md`.
Authorisation: the user approved starting G0 on 2026-12-08 ("커밋 승인. … 탐색 보상의 사전 검사(G0)는 … 이것도 승인").
G1 (search_v1 training) is a separate gate and needs a new user approval after this gate's verdict and the
confirmation of rule set C.

## 1. Question and why

In the k24 watch_v1 policy's validation cells, 90 of 512 episodes time out without a single target detection. That
count is the same in every arm of the rule A/B, so the rule layer does not reach these episodes. The proposed fix is
`search_v1` (design consult 2026-12-08, `~/motar_tmp/vnext_search_reward_design_20261208/FABLE_SEARCH_REWARD_DESIGN.md`,
SHA-256 in the 2026-12-08 WORKLOG entry). It pays for belief mass that the camera rules out before the first sighting,
weighted by the belief's remaining "still undetected" probability:

- `m_t = clamp(eta · mass_ruled_out_t, 0, 1)`, `S_0 = 1`, `S_t = S_{t-1}(1 - m_t)`.
- Before the first ground-truth sighting it pays `k_s · S_{t-1} · m_t`. SCAN override steps pay 0 but still update S.
- At the first sighting it pays `k_s · S_{t-1}`. After that it pays nothing. (§4 fixes the sighting used here: within
  the 10 m detection range.)

The reward depends entirely on the deployable belief (`motar_vnext/belief.py`, a random-walk presence grid). It can
only help if the belief carries information about where the target is. G0 checks this before any training. It checks
four things:

1. Calibration: does the belief's predicted detection probability match observed detections, and what `eta` does that
   imply?
2. Discrimination: is the predicted detection probability higher on the steps where a detection actually happens?
3. Belief diagnosis: in the never-detected episodes, has the belief already ruled out the true target region? If so,
   the belief is the bottleneck and a reward built on it cannot help.
4. Known-bad control: if the scripted planner search finds the target better than a scripted spin-in-place on ground
   truth, does the reward also rank it higher, in total and in its belief-shaping part alone?

G0 makes no claim about any policy's performance.

## 2. Data

One GPU data-collection run (DEV label; no policy is trained or selected), followed by a CPU analysis.

- **Scenes**: the k24 watch_v1 validation cells 0–3, already used for the contact diagnosis and the rule A/B:
  - seeds 142001 and 142002;
  - 170 and 205 bars;
  - 128 environments per cell, 512 episodes in total, 600 steps (60 s);
  - environments with a prior route exclusion are removed, as in every earlier analysis.
- **Rule set C ON** (repository flags from commit 78f32ef4): `final_clip_grace_frames=5`,
  `final_exit_keepout_ramp_s=3.0`, `target_escape_priority=True`, `target_escape_known_first=True`. G1 would train
  under C.
- **Arms**, all with the same D/F layer and planner configuration:
  - `POLICY`: the k24 PPO actor, deterministic (state SHA-256 79cde655…6972, actor digest 34e306fa…6b27);
  - `PLANNER`: planner A's scripted motion (`pipe.motion_a`, the teacher's greedy belief search);
  - `SPIN`: commanded velocity 0 and yaw rate +1.5708 rad/s (`AC.YAW_RATE_MAX`), the known-bad search control.
- **Recorder**, read-only:
  - In the driver process only, `DeterministicPresenceBelief.update` is wrapped to copy each step's pre-update
    belief probability and seen-cell mask. These are the same tensors `pipeline.step` uses for `mass_ruled_out`.
  - The requester hook then records per step and per environment:
    - `hazard_pre = p_detect · Σ p_pre · seen`, the belief's predicted detection probability this step;
    - `mass_ruled_out`;
    - the detection flag;
    - the belief at the ground-truth target cell, the belief mass ranked above it, and the belief mass within 1.5 m
      of the target together with its cell count;
    - entropy;
    - positions.
  - Ground truth is read from the bench's `sim` dict. It is never written to the pipeline, the actor or any RNG.
- **Code**:
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/run_g0.py` (driver);
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/g0_analyse.py` (analysis, with the synthetic self-test);
  - both committed with this file before the run.
- **Output**: `~/motar_tmp/vnext_search_v1_g0_20261208/run/`, bound by SHA-256 in the result record.
- **Launch** (from the worktree, after this file and both scripts are committed and the tree is clean):

  ```bash
  B=~/motar_tmp/vnext_search_v1_g0_20261208; SHA=$(git rev-parse HEAD)
  echo "kernel_faults_before=$(journalctl -k -b 0 --no-pager | grep -cE 'Machine check|segfault|general protection') $(date -Is) sha=$SHA" > $B/KERNEL_BEFORE.txt
  PYTHONNOUSERSITE=1 PYTHONPATH=$PWD nohup timeout -k 30 4800 nice -n 10 taskset -c 0-3,6-11 prlimit --as=60000000000 \
    /home/fair/miniconda3/envs/aerialgym/bin/python -B docs/evidence/vnext_search_v1_g0_2026-12-08/run_g0.py $SHA > $B/run_g0.log 2>&1 &
  # after the process exits:
  echo "kernel_faults_after=$(journalctl -k -b 0 --no-pager | grep -cE 'Machine check|segfault|general protection') $(date -Is)" > $B/KERNEL_AFTER.txt
  CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 /home/fair/miniconda3/envs/aerialgym/bin/python -B \
    docs/evidence/vnext_search_v1_g0_2026-12-08/g0_analyse.py $B/run $B/G0_ANALYSIS.json
  ```

  One GPU job at a time; no tracked file is edited and no other CPU work runs during the GPU run.

## 3. Validity checks

If any of these fails, the verdict is G0_VOID and nothing is interpreted.

- **V1, recorder parity**: each `POLICY` cell's `per_env` (all fields) and observation digest equal the port check's
  ON cell (`~/motar_tmp/vnext_watch_k24_rule_port_20261208/cells_ON/ON_i`, same code and flags). The driver aborts
  otherwise.
- **V2, consistency**: on alive steps without a detection, `hazard_pre` equals `mass_ruled_out` within 1e-6, over a
  non-zero number of steps. This shows the recorder read the same belief the reward will read.
- **V3, ground-truth cell and frame**: on every alive step with the target inside the grid, the recorded cell centre
  is within 0.5 m (per axis) of the target; the recorder's alive mask equals the telemetry's; the estimated position
  equals the true position on every step (drift off, so the belief grid and the world frame coincide; the driver
  aborts otherwise).
- **V4, host**: the kernel fault count is unchanged, and all 12 cells completed.

## 4. Definitions

- **At-risk steps of an episode**: its alive steps up to and including the first detection, or all its alive steps
  if there is no detection. The event is the first detection (the `det_valid` flag; false positives included, as in
  `t_first_det`). **Paid** at-risk steps are those without the SCAN override (search_v1 pays nothing on SCAN steps);
  the event counts for the paid set only if it falls on a paid step.
- **Never-detected timeout**: outcome `timeout` and `t_first_det` null. This is the A/B's `TO_never`.
- **Density ratio**: `rho_t = mass_local_t / (n_local_t / n_region_t)`, the belief mass within 1.5 m of the true
  target divided by the uniform-prior expectation. It is 1 under a uniform belief. Below 0.1 means "ruled out".
- **Settlement event**: the first alive step with `judge_sighted` and `judge_distance` ≤ 10 m (the belief's
  detection range; the emulated detector reaches about 11.6 m). This is the only settlement event that can carry a
  GO. The design consult's any-range sighting is reported descriptively only. Reason, from data recorded before this
  preregistration (the port check's ON cells, which the G0 `POLICY` arm must reproduce under V1): all 90
  never-detected timeouts were sighted at some range and none within 10 m, 47 of those 90 first sightings fell on
  SCAN steps (median step 41), and 340 of 510 any-range settlements were on SCAN steps. An any-range settlement would
  close the search reward in every episode it is meant to change, half of them before the policy controls the
  vehicle. (simple_v1 itself counts an any-range sighting as observable progress, `outcome_reward.py`; this choice is
  about the search reward only.) Within-range settlements in the same data: 414 of 512, 134 on SCAN steps.
- **Search return** (k_s = 2), with `m_t = clamp(eta · mass_ruled_out_t, 0, 1)`, `S_0 = 1`:
  - before settlement, each step updates `S_t = S_{t-1}(1 − m_t)` and pays `k_s · S_{t-1} · m_t` on paid steps and
    nothing on SCAN steps (that amount is the *forfeit*);
  - the settlement step pays `k_s · S_{t-1}`, also when it is a SCAN step, and S becomes 0;
  - `G` = harvest (paid before settlement) + settlement payment = `k_s − forfeit` for a settled episode and
    `k_s(1 − S_T) − forfeit` otherwise; `G_gamma` discounts every payment by 0.99^t from t = 0.
  G1 would use exactly these rules.

## 5. Criteria

All criteria use the `POLICY` arm unless stated otherwise. Every bootstrap uses B = 2000 resamples with seed 20261208
and resamples whole episodes (pairs for C4).

| Id | Measure | Pass rule |
| --- | --- | --- |
| C1 calibration | `eta* = O / E` over **paid** at-risk steps: first detections on paid steps over the summed `hazard_pre` of paid at-risk steps | `0.25 ≤ eta* ≤ 4`. `eta_sel` is the grid value {0.25, 0.5, 1, 2, 4} nearest `eta*` in log2 (a tie goes to the lower value); it is the eta for G1 only if C1 passes. If `eta*` is undefined the analysis uses 1.0. |
| C2 discrimination | AUC of `hazard_pre` for "this paid at-risk step is the first detection", pooled over episodes | AUC ≥ 0.70 and the bootstrap 2.5th percentile ≥ 0.60 |
| C3 belief | For each never-detected timeout: the share of alive steps from t ≥ 10 s, with the target in the grid, where `rho_t < 0.1` | Median share over episodes ≤ 0.5. Tested only if there are ≥ 30 such episodes **and** PC-a and PC-b hold. |
| C4-GT precondition | Paired over (cell, env) valid in both arms, ground truth only, `PLANNER` minus `SPIN`: (i) mean of `0.99^{t_s} · 1[settled]`; (ii) mean of `1[settled by 60 s]` | Both bootstrap 2.5th percentiles > 0 (the planner settles earlier **and** at least as often); otherwise C4 is NOT_INFORMATIVE (the known-bad control is not bad on ground truth) |
| C4 known-bad (if informative) | (a) total: mean `G(PLANNER) − G(SPIN)` and the same for `G_gamma`, at `eta_sel`; (b) shaping: mean harvest difference over the common window (steps where both arms are alive and neither has settled, each arm with its own S) | All three bootstrap 2.5th percentiles > 0 |

C3 positive controls, both required for C3 to be tested: **PC-a** — at step 0 (the uniform prior), `rho` is within
[0.8, 1.25] in at least 95 % of the `POLICY` environments whose target is inside the grid; **PC-b** — on the step
after two consecutive at-risk steps whose true cell was seen without a detection (pooled over the three arms; the
statistic is arm-independent), the median `rho` is below 0.1 over at least 30 cases (a case is a step; several may
come from one episode), i.e. the ruled-out test fires
when the truth was in fact looked at. The synthetic self-test in `g0_analyse.py` runs first and fails closed. It
checks AUC, the survival return (a settled episode pays k_s minus the forfeit; a settlement on a SCAN step still
pays), `rho`, calibration by phase, the common-window harvest and the verdict order.

## 6. Verdict

The verdict is the first rule that applies, in this order:

1. **G0_VOID**: any of V1–V4 fails.
2. **G0_STOP_BELIEF**: C3 was tested and fails. The belief has mostly ruled out the true region in the
   never-detected episodes, so search_v1 is not trained. The next step is a belief or motion-model repair, as a new
   proposal.
3. **G0_GO_CONDITIONAL**: C1 is in range, C2 passes, C3 was tested and passes, and C4 passes (informative, total and
   shaping). The label stays CONDITIONAL until the independent results review. Training then still needs the user's
   G1 approval. G1 uses `eta_sel`, the within-range settlement, k_s = 2, and keeps simple_v1's existing first_sight
   term at its weight 1.0.
4. **G0_HOLD**: anything else, with every failing or untested criterion named. A C4 NOT_INFORMATIVE says nothing
   about the reward (the spin control found the target at least as well as the planner); a C4 FAIL with an
   informative precondition says the reward ranks spinning at least as high as the scripted search, and G1 does not
   start with it.

## 7. Descriptive outputs

These carry no verdict. For each arm and for both settlement events (within range, any range):

- outcomes; detections and those on SCAN steps; any-range and within-range sightings; settlements and those on SCAN
  steps; never-detected timeouts, how many settle and how many were sighted at any range;
- median time to first detection; first detections without a full-frame sighting (false positives and clipped true
  detections);
- mean G and G_gamma, and for C4 the breakdown into harvest, settlement payment and forfeit, plus the number of pairs
  that settled on the same SCAN step (their difference is zero by construction);
- harvest: the mean `1 − S_T` of unsettled episodes, and the mean no-settlement `1 − S` at 10, 30 and 60 s over the
  episodes still alive then (what looking around would earn if the target were never found);
- `S_T` of the unsettled never-detected timeouts (median, quartiles, S at 10, 30 and 60 s), as a check on whether
  the late signal vanishes;
- the share of steps before settlement whose applied horizontal command is below 0.2 m/s (stationary share).

Also reported: calibration by arm and by phase (all, SCAN, paid steps); for C2, the AUC on all at-risk steps, the
AUC of a uniform-coverage hazard (`0.85 · seen cells / region cells`), a time-only AUC (earlier = higher) and
time-stratified AUCs (10 s bins) of the belief and of the uniform-coverage hazard, which show how much the belief adds
beyond elapsed time and raw coverage; the list of never-detected episodes, compared with the 90 of the A/B arms.

## 8. Limits fixed in advance

- The cells are not fresh: they were used for the diagnosis and the A/B, and the settlement-event choice in §4 uses
  counts from the port check's data on them. G0 tests the belief and the reward's properties, not a policy; no
  threshold was tuned on G0 measurements. All per-step belief quantities are new measurements.
- One policy, the scripted planner and one spin rate. The calibration holds for this belief and detector emulator
  only: p_detect 0.85, 10 m belief range (detector up to about 11.6 m), a random-walk motion model at 1.5 m/s. The
  real detector's p_detect is unknown.
- About 40 % of first detections fall on the start-up SCAN steps, where all arms behave identically and the reward
  pays nothing; C1 and C2 therefore use paid steps only, which are fewer.
- The AUC pools steps from different episodes, and its bootstrap resamples episodes.
- A G0_GO_CONDITIONAL says the reward is informative, the belief has not ruled out the truth in the never-detected
  episodes, and the reward ranks the scripted search above spinning in total and in shaping alone. It does not say
  that training with it will reduce never-detected timeouts. That is G1's question.

## 9. Review

Pre-run review r1 (Opus 5.5, fresh context; `docs/evidence/vnext_search_v1_g0_2026-12-08/REVIEW_prerun_r1.md`):
PASS_WITH_FIXES, P1-1 (C4 ground-truth precondition), P1-2 (any-range settlement cannot carry a GO), P2-1 (G
definition with the SCAN forfeit), P2-2 (C1/C2 on paid steps, time baselines), P2-3 (PC-b required), P2-4 (C4
breakdown) and the P3 notes (frame assertion, single bootstrap seed, unsettled S_T, detection wording, launch record,
self-test coverage, detector range) were applied before this file was committed. A short re-review (r2) of the
changes precedes the run. A results review follows before any GO wording.

Re-review r2 (Opus 5.5; `REVIEW_prerun_r2.md`): PASS_WITH_FIXES, no P1. R2-P2-1 (the C4 precondition also requires
settling at least as often by 60 s) and R2-P2-2 (a second driver smoke covering the frame assertion) were applied,
with these P3 notes: a G0_VOID record instead of a crash on an incomplete run, the stationary share per settlement
event and its 0.2 m/s threshold, the eta tie rule, `eta_for_G1` only when C1 passes, the first_sight wording, the
"still alive" wording, `-B` in the launch, PC-b case wording, and a self-test case for the C4 precondition. The
reviewer stated that no further round is needed once both P2 fixes are applied as written.
