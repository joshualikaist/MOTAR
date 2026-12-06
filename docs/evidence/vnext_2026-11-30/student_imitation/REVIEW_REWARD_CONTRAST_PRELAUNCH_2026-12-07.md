# Pre-launch review of the L-vs-P reward contrast, 2026-12-07

Committed verbatim copy. Reviewer: independent fresh-context Claude Code subagent, Opus 5.5. Verdict PASS_WITH_FINDINGS, no P1.
Source: `/home/fair/motar_tmp/vnext_reward_contrast_20261207/review_prelaunch/REVIEW.md` sha256 `ed16338709b5b5f4f397ef4da7c2d46510bb57c43d40bf2a62bfe688f93582fe`. Findings are addressed in [PLAN_REWARD_CONTRAST_A1_2026-12-07.md](PLAN_REWARD_CONTRAST_A1_2026-12-07.md).

---

# Pre-launch review: L-vs-P reward contrast (DEV), 2026-12-07

- Reviewer: independent fresh-context Claude Code subagent, model **Opus 5.5** (claude-opus-5-5). Read-only on the repo.
- Scope: `git diff 34ec345d..6f60b899` (fc8022a8, d2dff21b, ddf03ea4, 6f60b899) on `vnext/dev`, worktree
  `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext` (HEAD 6f60b899, tree clean). The smoke receipts are in
  `~/motar_tmp/vnext_reward_contrast_20261207/` (SMOKE_SUMMARY.json, smoke_r1/, smoke_r2/). The A8 run
  `~/motar_tmp/vnext_success_replay_20261206/run_A8_r1` was read for the base rates.
- Tests run on CPU (`CUDA_VISIBLE_DEVICES=""`, taskset 0-3, PYTHONNOUSERSITE=1, aerialgym py3.8, `unittest discover`):
  test_vnext_ppo_actor_mask 6/6 OK, test_vnext_reward_contrast 9/9 OK, test_vnext_reward_candidate 10/10 OK,
  test_vnext_reward_diagnostics 3/3 OK, test_vnext_student_batched_hooks 10/10 OK. The full PUBLIC_CPU suite was not run.

## Verdict: **PASS_WITH_FINDINGS**

No finding blocks the launch (no P1). One P2 concerns the decision rule. The plan is still pre-data, so it can be fixed
now with a dated amendment, or kept and its weakness recorded in the plan's limits before launch. The P3 items are notes
and cheap hardening.

## Checks

### 1. potential_v1 correctness: PASS
- PBRS form: the term is `gamma*Phi(s_{t+1}) - Phi_prev` (outcome_reward.py:532-534), with `Phi_prev` reset to 0
  (outcome_reward.py:436, 444). Phi_prev was computed at step t-1, so it does not depend on a_t, and the shaping is
  potential-based on the history. The discounted sum telescopes to `gamma^T*Phi_T - 0`.
- Terminal zeroing: `eligible &= outcome == NONE` (outcome_reward.py:469-470). Every terminal outcome, TIMEOUT included,
  gives Phi=0. TIMEOUT is assigned at the last step (bench_batched.py: `timeout = alive & last`, then `outc.step`).
  Dead envs get `oc = NONE` but `shaping_safe` includes `alive`, so their Phi is also 0. The complete-episode
  discounted shaping sum is therefore exactly 0. Smoke k=1 confirms this on GPU: P−L discounted return 6.5e-9, while
  the undiscounted potential sum is −0.016, which shows the term was non-zero.
- GAE consistency: `finite_horizon_gae(gamma=0.99, lam=0.95)` (success_replay.py:22) treats TIMEOUT as terminal
  with no bootstrap. It enforces `done == alive & ~next_alive` and forbids in-column resets (success_replay.py:32-36).
  That matches Phi_T=0, and shaping_gamma 0.99 equals the GAE gamma. Selective reset is unit-tested (candidate test
  :103), and the bench never resets mid-column.
- Inputs are validated before any state mutation (outcome_reward.py:446-471). Phi lies in [0,3]. The positive-only
  bound refuses potential_v1 (outcome_reward.py:416-418).
- Observation contract: the actor observation is only `OB.pack_actor(out.actor)` (tools/vnext_success_replay.py:375).
  `judge_*` and `reward_term_*` go into the tape and telemetry only (vnext_success_replay.py:402-404,
  bench_batched.py:874-878), and the critic and reward are the only GT consumers. No GT reaches the actor.
- Legacy arithmetic is unchanged: `overshoot_boundary = d_star_m` for legacy (outcome_reward.py:512), and no potential
  key is added (test :29). bench.py:745-748 has `rel_speed`/`tvis` defined in scope.

### 2. Actor mask: PASS
- Masked rows are dropped by boolean indexing (`surrogate[rows].mean()`, success_replay.py:500), so they get exactly
  zero actor gradient. A minibatch with no actor rows takes no actor Adam step and no clip (success_replay.py:505-517).
  Advantage normalisation (:439) and epoch/final KL (:522, :544) use actor rows only. GAE and the critic use every
  alive row (:427, :502-503). With the flag OFF the code is the original path (:441-442, :489-491), and with no
  overridden rows the masked path is the same mean (tests :68, :78).
- SCAN rows: the student's XY and yaw are fully replaced (pipeline.py:504-508: XY=0, yaw = scan rate). Z is always
  ALT_HOLD (pipeline.py:~595). The latch replaces XY and yaw fully (planner_a.py:523-526), and its trigger depends on
  state only, not on v_des (planner_a.py:512-516). Enforced RECOVER/HOLD replaces XY and yaw (pipeline.py:499-503).
  So every masked row's sampled action had no effect, and masking is correct. The command delay (`cmd_hist[k_delay]`)
  does not change this: an overridden command never enters the history. Safety-filter F changes are partial and are
  deliberately not masked.

### 3. Arm fairness: PASS
- Both arms load one saved `shared/initial_state.pth` (actor, critic, both Adam states, shuffle and update RNGs)
  (vnext_reward_contrast.py:542-553). For update k, both arms use the same train_spec and action seed
  `collection_seed_base+k` (:611-612). The global RNG is re-seeded per event (:564), and the PPO update runs in an
  isolated per-updater RNG (success_replay.py:358-369).
- Scenes: L takes the in-memory prefetched object, and P reloads from the disk cache. `load_cached` verifies the
  content hash and the scene digest against the manifest (vnext_scene_preparation.py:234-238), so an in-place mutation
  by L's run cannot reach P.
- Smoke r2 (checked here): the k=1 L/P configs differ only in `reward_cfg.reward_version`. Scene digests are equal,
  k=1 observation digests and per-episode outcomes are equal, and actor_rows/masked_rows are equal (704/256).
- The two arms share no RMS, critic or optimizer state. `reward_config` asserts that L equals the native bench
  default (:53-65). P is `RewardConfig(reward_version, shaping_gamma)`, which differs from it only in the version
  (shaping_gamma already defaults to 0.99).

### 4. Resume and rotation: PASS (CPU-tested; a CUDA mid-event crash has not been exercised)
- `STATE.json` is written atomically (tmp + fsync + replace). Events are completed in order. On resume, only the first
  incomplete event's partial outputs are renamed aside (:526-536), and the event re-runs from the saved state with the
  same seeds. Plan bytes and source SHA are enforced (:524-525).
- `rotate` (:583-592) deletes only this run's recorded per-update `*_state.pth`. It skips states with k < current that
  are at validation points, and the arm's current checkpoint. A missed rotation is caught at the next one. `prune`
  (:445-456) deletes only cache entries inside `out` and keeps their manifests. Validation and test scene entries are
  never pruned.
- The fake-backend test (contrast test :146) checks that a resumed run equals an uninterrupted one for actor, critic,
  optimizer, histories and decision, including a partial file. The smoke checked pause and resume at an event boundary
  on CUDA.

### 5. Evaluation: PASS, with the P2 below
- check_plan asserts that train (121001-121048), validation (122001/2) and test (123001/2) seeds are disjoint.
  Validation and test use deterministic actions. The logging reward (L for k=0 and the test, the arm's own reward for
  validation) never feeds back into dynamics or actions.
- Metrics (density_summary :140-171) drop route-excluded episodes and compute success, CRASH, TC, SAFE_MISS,
  TIMEOUT, contact episodes, entry, success-given-entry and intervention share from per-episode outcomes. The paired
  test populations are checked for equal size (:748-750). The decision rule is in the committed plan JSON (d2dff21b)
  before any full-run data, and the smoke-only amendment is dated.

### 6. Resources: PASS
- Caps: watchdog GPU 7900 MiB, RSS 15 GiB, available RAM 3 GiB, disk 2 GB, 1800 s per batch, 1200 s preparation,
  `timeout -k 30 108000`, `prlimit --as`. Kernel counts are taken per cell (compact) and per launch (full). Cores 4/5
  are refused (:452-453).
- A second PPOUpdate on the GPU adds about 20 MB. The extra tape columns (about 22 x 1.6 MB) are negligible against
  A8's 6 GiB tape.
- Disk at review time: 3.7 GB free. Measured sizes: state.pth 9.1 MB x (16 kept + 2), weights 1.8 MB x ~19, eval
  telemetry about 3-6 MB x up to 108 cells, about 0.4 MB of JSON per training update x 2 copies x 96, and one or two
  11 MB training scene entries at a time. That is about 0.5-1.0 GB, consistent with the plan's 0.8 GB, and the guard
  still has margin. Other sessions writing to `/` can trip the guard, but the run is resumable.

### 7. What the smoke supports
- It exercises the exact CUDA driver: both arms, the mask, the GPU potential term (non-zero), one accepted update and
  one KL rollback, pause and resume, rotation, prefetch and prune, the entry funnel, the final test and labels,
  TensorBoard, and the kernel and source checks.
- It does not exercise the full-scale 656x600 batch with the new columns (A8 covers the same path without them), a
  mid-event crash and resume on CUDA, the safety stop on GPU, `minibatches_without_actor_rows > 0`, or 22 h disk and
  time. That is adequate for a DEV launch.

## Findings

### P2-1: the contrast label's absolute 2 % TC cap sits at the initial policy's own TC rate, and only P must meet it
- Where: `decide()` tools/vnext_reward_contrast.py:308-317. Plan JSON `decision.contrast_label`; plan MD "Decision
  rule".
- Evidence, from A8 with the same initial student and settings: training batches had TARGET_COLLISION 8-15/656
  (1.2-2.3 %; `run_A8_r1/A/r*_train_*/RESULT.json`). Validation at 205 bars had 4/128 (3.1 %) in r1 and 0/128 in r2.
- Why it matters: at 512 test episodes per density the cap is at most 10 TC. If P's true TC equals the initial
  policy's, `P_PROMISING_DEV` becomes close to a coin flip decided by TC noise, whatever the success effect. The
  rule is also asymmetric: L_final is never held to the cap. A P effect of +3 pp could therefore be labelled
  NO_CLEAR_GAIN only because the baseline is borderline unsafe. The same issue makes `best` selection (:179-183)
  often fall back to k=0 or to "initial".
- Suggested fix, a dated pre-data amendment: make P's safety condition relative to L_final on the paired test set.
  For example, `TC_P <= TC_L + 1 pp` and `CRASH_P <= CRASH_L + 1 pp` per density, or `TC_P <= max(2 %, TC_initial + 1 pp)`.
  Alternatively, keep the absolute cap but report `P_safety_met` as a separate label and not a gate on the contrast.
  At minimum, add to the plan's limits that the initial TC is about 1.5-3 %, so the 2 % cap is not a discriminating
  criterion.

### P3 notes
1. **Arm difference is band_v1 + PBRS, not PBRS alone.** By PBRS invariance, P has band_v1's optimum
   (outcome_reward.py:512 moves the overshoot boundary from 0.60 to 0.40 m), so the objective changes as well as the
   shaping. The plan's question says so. Results wording should not attribute a P effect to "shaping" alone, which
   would need a band_v1-only arm.
2. **Power not quantified.** The plan's limits are qualitative. At a ~2-3 % base rate with one training seed pair, a
   ≥ +3 pp macro difference has no uncertainty attached, and training-seed variance is unmeasured. Add one line: the
   McNemar learning label needs about ≥ 15 vs 5 discordant pairs (about +1 pp net) to reach p < 0.05, and the
   contrast label is a point estimate.
3. **No runtime pairing assertion.** Fairness relies on the cache identity and digest. Add a fail-closed check in
   `Runner.update` (:599-) that P's `scene_digest` equals L's for the same k, and that the k=1 `observation_digest`
   values are equal. Otherwise make both a mandatory item of the results review; the data is recorded in the
   UPDATE.json files.
4. **GAE gamma is not tied to the plan.** `reward_config` (:62-64) checks `shaping_gamma == plan.ppo.gamma`, but
   PPOUpdate always uses the hard-coded default `finite_horizon_gae(gamma=0.99)` (success_replay.py:22, :427). This is
   consistent today. Assert `inspect.signature(SR.finite_horizon_gae).parameters['gamma'].default == plan['ppo']['gamma']`.
5. **Masked-KL scope.** The rollback KL ignores policy drift on latched or SCAN states (success_replay.py:522, :544).
   That is acceptable, because those actions are never executed, but report `preupdate`/full-row KL at the end as
   well for drift monitoring.
6. **Diluted actor_loss logging.** Minibatches without actor rows add 0 to `aloss` but count in `nb`
   (success_replay.py:519-521), which biases the logged actor_loss toward 0. This is cosmetic only.
7. **Fallback `best` silently equals initial** (:723). Record `best: null` explicitly in the RESULT and label
   `X_best` as `initial_fallback`.
8. **TensorBoard duplicates on resume.** A re-run event writes its scalars twice. Note this in the results review.
9. **SIGTERM from `timeout`.** Python's default SIGTERM handling exits without writing `LAUNCH_xx_ABORT.json`, and
   CURRENT_STATUS stays RUNNING_DEV. The resume path itself is unaffected. The operator should inspect `STATE.json`
   and not the status file.
10. **Wall-time asymmetry.** The next-scene prefetch runs only during P's collection (:607-609). Outcomes are
    simulation-time deterministic, so they are unaffected, but per-arm wall-time comparisons are not valid.
11. **Divergent critic difficulty.** P's critic must also learn −Phi_prev, which depends on hold count and visibility.
    Different critic error and the GAE λ=0.95 bias are part of the "reward" treatment, not a separate confound. Note
    this in the interpretation.
