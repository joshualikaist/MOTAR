# DEV run plan: PPO under watch_v1 with simple_v1, latch OFF, 2026-12-07

Status: **PLANNED_NOT_RUN**, label DEV (D-2026-12-03-1). Machine record, seeds and the training bar list:
[`PLAN_WATCH_V1_TRAIN_2026-12-07.json`](PLAN_WATCH_V1_TRAIN_2026-12-07.json). Decisions: D-2026-12-07-2 (rule and
reward), D-2026-12-07-3 (latch OFF). Written before any data of this unit. The driver `tools/vnext_watch_train.py`
is **not implemented yet**. Launch only after the driver, its CPU tests, a CUDA smoke and one Opus pre-launch review.

## Question and why this design

Can PPO improve the camera-only DAgger-best student once the task is the watch_v1 rule? Under the old STOP-HOLD rule,
the same student scored 2.6 %. Under watch_v1 it scores 40.1 % with the latch OFF, while the teacher scores 56.8 %
([eval](RESULT_WATCH_V1_EVAL_2026-12-07.md)). At a 40 % base rate, a gain of a few points is measurable on 1,024 paired
episodes. Earlier runs could not measure such a gain because their base rate was only ~3 %. The old rule is
abandoned, so there is no legacy control arm. The run is one arm, compared with its own initial policy on the same
scenes.

## Arm W

| item | value |
|---|---|
| initial actor | `run_T1/dagger_best.pth`, sha256 `921e7fef…6710a` (same as A8 and L-vs-P) |
| critic | fresh, seed 87003 |
| outcome | `OutcomeConfig(success_rule="watch_v1", watch_los="corners")` |
| reward | `RewardConfig(reward_version="simple_v1")`, defaults at base SHA: approach 1.0 x (max(d_prev,0.6) - max(d,0.6)) after first sight, first_sight +1, watch +0.2 per step, SUCCESS +10, CRASH/TC/OOB -10, TIMEOUT 0, time -0.005 |
| latch | OFF: `PlannerConfig(stop_hold_latch=False)` (D-2026-12-07-3) |
| filter / scan / recover | R6 / ON / OFF (bench defaults) |
| PPO | actor lr 3e-5, critic lr 1e-4, gamma 0.99, lambda 0.95, clip 0.2, 4 epochs, minibatch 2624, grad norm 1.0, entropy 0, KL 0.04 → roll back that update |
| actor mask | ON. With the latch OFF it removes `d_scan \| d_enforced` rows from the actor loss and the KL. Those rows stay in GAE and the critic. |
| success replay / teacher rows | none |

## Schedule

- k = 0: validation of the initial policy.
- k = 1..48: collect 656 episodes x 600 steps on scene seed 141000+k (bars from the JSON list, uniform 165..205) with
  action seed 144000+k, then update. Training is continuous: there is no incumbent restore, and a KL rollback
  discards only that update.
- **First-batch audit (k = 1, before any update):** write the per-term reward means split by outcome and assert that
  the terms sum to the total. A NaN or a sum mismatch aborts the run.
- Validation at k = 0, 6, 12, ..., 48: 256 episodes per density (170 and 205 bars, seeds 142001/142002), with
  deterministic actions. Best-by-validation is kept separately; to be admissible it needs CRASH ≤ 2 % and TC ≤ 2 % at
  both densities. Ties are ranked by macro success, then lower CRASH+TC, then lower intervention share, then earlier k.
- Final test, run once after k = 48: fresh seeds 143001 (170 bars) and 143002 (205 bars), 512 episodes per density,
  deterministic. It covers the initial, final and best policies; identical actors are evaluated once. Test results
  never feed selection.
- Recorded and in TensorBoard (`~/motar_tmp/vnext_watch_train_20261208/tb`): reward terms (also by outcome), return,
  actor/critic loss, KL, rollbacks, masked rows, training success/crash/TC, watch-step histogram, watch-loss breakdown
  (frame / occlusion / distance), intervention share, validation per density, and wall times.

## Stop rules

- A training batch with CRASH ≥ ceil(0.10 n) or TC ≥ ceil(0.10 n) stops the run before its update. The final policy
  is then the state before that batch.
- The unit also stops on any of these: a kernel fault-count increase; a source change; a watchdog breach (GPU 7900
  MiB, RSS 15 GiB, available RAM 3 GiB, free disk 2 GB); a batch over 1800 s; a scene preparation over 1200 s; or
  the whole launch exceeding `timeout -k 30 64800`. `--resume` continues after the last completed event, with the
  same plan bytes and SHA enforced.

## Decision rule (fixed now, descriptive DEV labels)

- **Primary:** final-test success, macro over the two densities.
- **W_LEARNS_DEV:** on the pooled 1,024 paired test episodes, the final policy has more final-only than initial-only
  successes (exact two-sided McNemar p < 0.05), and its CRASH ≤ 2 % and TC ≤ 2 % at each density.
- **W_UNSAFE_DEV:** the success condition holds but the safety condition fails.
- **NO_LEARNING_DEV:** otherwise.
- The following are reported but never upgrade a label: per-density McNemar, the best-by-validation policy, curves,
  reward terms, the watch-loss breakdown and the intervention share.

## Resources, disk, duration

- Execution options are the same as L-vs-P: owned scene cache, TF32 off, main process on cores 0-3,6-11,
  preparation on 12-15, never cores 4/5, and training on the GPU (D-2026-12-04-6).
- Disk was 2.8 GB free when this plan was written; the guard is 2 GB and the forecast is about 0.4 GB. **Launch
  only with ≥ 3.5 GB free.** The old-definition cleanup is a separate step that needs the user's per-item approval.
- Expected duration is about 11-12 h: 48 x ~670 s batches, plus 9 validation points and the final test.

## Work before launch (in order)

1. Driver `tools/vnext_watch_train.py`: adapt `tools/vnext_reward_contrast.py` to one arm, the watch_v1 outcome,
   simple_v1 and `stop_hold_latch=False`, and add the first-batch audit. `check_plan` must assert every field of
   the JSON.
2. CPU tests for plan checking, reward wiring (the terms sum to the total; the latch never engages) and resume.
3. A CUDA smoke with the JSON overrides and fresh seeds 149001.., including pause/resume. The smoke is not evidence.
4. Commit, then one Opus 5.5 pre-launch review of the committed plan, driver and smoke. The review also covers the
   watch_v1/simple_v1 source of 92c71712, which has had no independent review yet. Fix its findings, then launch.

## Limits

- This is a DEV run with one seed and one initial checkpoint.
- With a single arm, a gain is attributable to PPO+simple_v1 jointly, not to the reward alone.
- GT is used only for judging success and for the reward; the actor stays camera-only.
- The approach term can be larger than the terminals within one episode: the eval measured per-episode approach
  sums of -21.8 to 26.0, because the target is sighted at any range. The sum telescopes, so the first-sight distance
  bounds it, and the k = 1 audit checks it. This plan does not change it. The eval WORKLOG proposed a sighting range
  gate and an approach ceiling. That proposal is open for the user; adopting it needs a dated amendment before launch.
