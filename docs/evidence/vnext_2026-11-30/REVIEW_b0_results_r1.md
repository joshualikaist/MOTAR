# B0 GPU smoke: independent results review r1

- **Reviewer:** Claude Code subagent, model **Opus 5.5** (`claude-opus-5-5`), fresh context, read-only, 2026-12-01.
  It wrote only this file, in `~/motar_tmp/vnext_20261130/b0_review_results_r1/`. Nothing ran on the GPU.
- **Target:** `docs/plans/prereg_vnext_b0_v1_2026-12-01.md` and `..._amendment1_2026-12-01.md` (`vnext/dev` at `7af9896`).
  The run used the clean clone `~/motar_tmp/vnext_20261130/b0_clone/clone_1cf065d` at `1cf065d`. Outputs are in
  `~/motar_tmp/vnext_20261130/b0_run1/` and the clone's `aerial_gym/rl_training/rl_games/runs/ppo_261201_*`.
- **What I read:** summary.json, run_config.json, process_log.json, vram_poll.csv (recomputed), all 16 process logs,
  all 15 run folders (receipt, report, train.log, digest, stats), b0e_equiv.json, b0m.json, the launch, load and
  driver logs, and TensorBoard wall times for both main smokes. Code: `tools/vnext_b0_run.py`,
  `tools/vnext_tgt3_compare.py`, `motar_vnext/obs_builder.py`, `motar_vnext/belief.py` (CVTrack), the T-GT3 hooks in
  `navrl_vnext.py`, and `early_stop_a2c_agent.py` around the crash site. I also read the pre-run review
  `b0_review_r1/REVIEW.md`.

## Verdict for the B0 label: **PASS_WITH_LIMITS**

`B0_PASS_O_REVIEW` (Warp path) is the label the preregistered rules give, and it stands. There is no P1 finding. The
run matches the preregistration and amendment 1, with the procedural deviations listed under P2-3. Section 6 of the
preregistration requires `track_corr_xy` to be explained in a written, reviewed record. P2-4 gives that explanation: the
field is zero by construction of the target tracker, not a numerical bug. The label stays `B0_PASS_O_REVIEW`; labels
are never upgraded. The limits are P2-1 to P2-5 below.

## Q1: was the run as preregistered?

| Item | Evidence | Result |
| --- | --- | --- |
| Pins | `sha256sum` of all 36 pinned paths in the clone vs the section 12 table: 36/36 equal. The preregistration in the clone is byte-identical to the worktree copy (SHA `7847cfd7...`, as in run_config). | met |
| Commit, clean tree | Clone HEAD is `1cf065d`. `git status --ignored` shows only `!! aerial_gym/rl_training/rl_games/runs/`. Amendment 1 was committed at 02:59:10, before the driver started at 03:01:03. | met |
| Launch place | Clean clone, as amendment 1 section 1 allows. Receipts show `aerial_gym` resolving inside the clone. | met (sanctioned deviation) |
| Settings | Receipts of all 15 runs: 128 envs; epochs 20 (main) and 2 (T-GT3); `NAVRL_ALT_HOLD_VMAX` 0.5; yaw cap 1.5708; 205 bars with no curriculum; 600-step episodes; drift 0; RECOVER off; SCAN on. Main runs have `START_OBSERVE_FRAC` 0. Each arm's switches (`VNEXT_WARP`, `VNEXT_TEST`, `TGT3` gt/move/det, `FAR_M`=5 for movefar5 only, OBSERVE_FRAC 1.0 for Aobs, Aobs2, det and gtobs) match section 4.5. | met |
| Seeds | `NAVRL_SEED` 69601/69602 with `VNEXT_SEED` 76601/76602 (7000+S). No replacement seeds. | met |
| Caps | Wall caps 0.5 h and 0.25 h. `taskset 0-3,8-11,14-23` in the launcher. GPU time used: 565.9 s of the 75-min budget. | met |
| Display, preflight | Baseline 324 MiB (20/20 samples), limit 450. Preflight load1 2.66. No foreign apps. | met |
| Load <= 3.0 at each GPU process | The 30-s trace has three readings above 3.0 inside GPU windows: **03:01:27 3.30** (torch main smoke, 03:01:10-03:04:14), **03:06:57 3.87** (end of gt-s69601, start of move-s69601), **03:07:27 3.74** (movefar5). The Warp main smoke (03:04:14-03:05:54) read 1.31-1.70. | **not met for 4 processes**: see P2-3 |
| Host crash count | 0 before and 0 after every process; 0 now (`journalctl -k -b 0`). | met (H) |
| No C1 | No C1 run folder or process; the only rl_games run folders are the 15 B0 ones. | met |
| No checkpoint used | No `--checkpoint` in any argv. All 15 logs say "checkpoint : fresh weights". The 2 checkpoints written match the SHA-256 values in the summary. | met |

## Q2: are the labels correct?

- **M:** PASS. `centre` 14.523 % vs native 14.479 % (`all` 7.744 %, `any` 23.224 %), as INFERRED in the preregistration.
- **E:** `E_PASS` is correct.
  - E1, 4 gating cases: ambiguous 6-10 of 72,384 pixels, kind mismatch 0, max |dr| 1.29e-5 m, direction error at most
    1.26e-7, 137-210 target pixels. The +1 deg control produced 2,058 mismatches (floor 100).
  - E2 (M-c recip): 0 class mismatches in 8 frames plus the stress frame. The half-voxel control produced 2,152
    INTERIOR mismatches (floor 100). The classifier control produced 10 mismatches, all BOUNDARY, as in the CPU dry run.
  - The "each kind >= 20 px" rule leaves out CEILING when no ceiling is present (tool docstring line 15). That is a
    reasonable reading; seed 104 covers CEILING with 29,614 px.
- **V:** met on both paths.
  - Recomputed from vram_poll.csv: torch peak 6,857 MiB over 735 samples, Warp 6,790 MiB over 402 samples. Both match
    duration / 0.25 s. The largest gap between samples was 0.255 s in the whole file.
  - No "out of memory", "OutOfMemory" or "CUDA error" in any of the 15 train.log or process logs, so the amendment's
    P2-3 rule does not apply.
  - The T-GT3 peak of 7,244 MiB is outside V's scope (V covers the main smokes) and is below 7,444 anyway. Its meaning
    for C1 is in P2-2.
- **P:** both main smokes are COMPLETED with 20 epochs (`MAX EPOCHS NUM!`, rc 0).
- **O:** met as preregistered, with one unexplained field.
  - stats.json exists and is non-empty for all 15 runs, so the amendment's P2-2 rule is satisfied.
  - No run stopped on a non-finite value.
  - Warp main smoke: 0 constant map/belief cells (torch: 2), against the 3,072 threshold.
  - Modes seen: {0, 1, 2, 4, 7} (SEARCH, CONFIRM, OBSERVE, RE_SEARCH, SCAN). FINAL was never seen, so
    `mode_onehot[3]`, `[5]`, `[6]` and `stop_hold_latched` are correctly allowed.
  - `track_corr_xy` is not on the preregistered list of fields allowed to be constant, so `B0_PASS_O_REVIEW` is the
    correct label. The explanation is in P2-4.
- **G (T-GT3):** all 10 comparisons PASS, with counts consistent with the comparison code:
  - The twin and gt comparisons compared every observation: 4,224 = 128 envs x 33 observations.
  - move/69601 compared 2,408 env-observations (57.0 %), with 77 envs reaching >= 16 compared observations.
    move/69602 compared 2,301 (54.5 %) with 69 envs. The floors are 50 % and 64 envs.
  - det: 117/128 envs differ, and 117 envs of Aobs sensed the target (floor 32). differ: 128/128 envs differ.
  - Scope, from the digests: in A-s69601, Aobs-s69601 and A-s69602, every one of the 4,224 env-observations at
    k <= 33 is mode 7 (SCAN). Every T-GT3 claim therefore reads "start-up scan phase only", as amendment 1 requires
    (more in P3-2).
- **Path choice:** Warp is correct. Both paths are eligible and Warp's median step of 3.971 s is below the torch
  path's 8.156 s.
- **Label precedence:** I traced `evaluate()` with these records. Every earlier label is excluded, the twin controls
  pass and every control passes. One unexplained field gives `B0_PASS_O_REVIEW`.

## Findings

### P2-1: the T-GT3 exits (`EXITED_1`) are a latent crash, not by design. They do not invalidate T-GT3.
- **What happened:** all 13 T-GT3 logs end with
  `early_stop_a2c_agent.py:1678 self.save(... "last_" + checkpoint_name)` and then
  `UnboundLocalError: local variable 'checkpoint_name' referenced before assignment`. Before that the log shows
  `WARNING: Max epochs reached before any env terminated at least once`.
- **Cause:** `checkpoint_name` is assigned only at line 1412, in the branch that runs once some episode has finished.
  A T-GT3 run is 2 x 32 = 64 steps, shorter than a 600-step episode, so no env terminates. The save at max_epochs then
  references the unassigned name. The main smokes escaped because the timeouts at step 600 (epoch 19) defined it.
- **Effect on T-GT3:** none. The crash comes after epoch 2's rollout and update. Every T-GT3 digest has 65 lines
  (k = 1..65) and a stats.json. The comparison refuses missing k values and compared all 128 x 33 observations. VRAM
  for the whole run, including the first PPO update, was polled.
- **What was wrong beforehand:** preregistration section 8 expected one `last_*` checkpoint per process (15, about
  0.2 GB); only 2 were written. The pre-run review repeated that expectation. No rule gates on the T-GT3 exit status,
  so no label changes; the pre-run review's P3-5 asked the results review to name the cause, and this is it.
- **Hazard for later runs:** any training-runner run that reaches max_epochs before any episode ends crashes the same
  way. At 600-step episodes that means fewer than 19 epochs with no crash or success. Fix it (a fallback name) or
  avoid such runs before the ordering check or the C1 smoke uses this runner for short runs. Record the 13 `EXITED_1`
  exits as "post-window crash in the checkpoint save, not a B0 failure".

### P2-2: VRAM has less headroom than the main-smoke peak suggests.
- **The transient:** every process shows the same start-up transient.
  - The polled whole-GPU value rises to a plateau (about 6,780), spikes for at most one 0.25 s sample, dips, and then
    settles at 6,668-6,674.
  - The spike's polled amplitude ranged from 6,780 to **7,244 MiB** (gt-s69602 at +15.66 s: 6,780, then 7,244, then
    6,358, then 6,668). In A-s69602 it read 6,826, then 6,554.
  - In the Warp main smoke the poll caught only 6,790 MiB (at +18.9 s), followed by a flat 6,672 for 80 s.
- **When it happens (INFERRED):** it coincides with the first PPO update. PyTorch `max_memory_reserved` jumped from
  1,514 MB (steps=32) to 1,968 MB (steps=64) and then stayed at 1,968 to step 640. `torch.backends.cudnn.benchmark =
  True` (rl_games `torch_runner.py:79`) together with the conv encoder is a candidate cause; the source is not
  identified.
- **The true peak is unknown:** the code path is the same in every process, so the Warp main smoke's true peak was
  probably at least about 7,244 MiB (INFERRED). V was preregistered on polled peaks and is met as written. The
  preregistration's assumption that the 400 MiB margin covers peaks the poll misses is already 454 MiB stretched
  (7,244 - 6,790).
- **Headroom at the B0 display baseline of 324 MiB:** 200 MiB to the V line (7,444); 600 MiB to the PyTorch-reported
  capacity (7,844); 948 MiB to 8,192. No OOM occurred in 15/15 process starts.
- **For C1 (Q4):**
  - Plan with **7,244 MiB**, not 6,790, as the B0 floor for the Warp path.
  - Require the display at launch to be about 330-350 MiB at most, not the B0 preflight's 450. At 450 MiB the
    transient would reach about 7,370, leaving 74 MiB to the V line.
  - Keep OOM as a V failure, and keep the minibatch-1,024 fallback ready.
  - Add an in-run guard, as amendment 1 P2-5 asks:
    - whole-GPU poll at 0.25 s or faster, plus `max_memory_reserved` per report;
    - alarm if the post-first-update plateau rises more than about 400 MiB above B0's 6,672 (about 7,070), or if any
      sample after epoch 1 exceeds 7,444;
    - stop on OOM.
  - Any C1 change that adds GPU memory (25 % in-view starts, the E1 drift model, RECOVER, map or crop size) is not
    covered by B0. B0 is a floor (amendment 1 P2-5). The C1 smoke (epochs 6-25 in the C1 draft) must re-measure it,
    with a finer poll around the first update.

### P2-3: load recording deviated, and four processes' timing is LIMITED_VALIDITY.
- **Recording:** amendment 1 section 1 says the operator records load before every GPU process (`uptime` lines in the
  launch log). The launch log has only 3 lines (wait start, load ok at 2.89, end). Per-process readings were replaced
  by a 30-s background trace that starts at 03:01:27, 17 s after the torch smoke began. The trace is denser than
  required, but it is not the recording the amendment describes.
- **Readings above 3.0 inside GPU windows:**
  - 03:01:27, 3.30: torch main smoke.
  - 03:06:57, 3.87: gt-s69601 and move-s69601.
  - 03:07:27, 3.74: movefar5.
- **Consequence under the amendment:** the step times of those processes are LIMITED_VALIDITY. That covers the torch
  path's 8.16 s and 7.53 h. It cannot flip the path choice: the gap is a factor of 2.05, while T-LOAD's 15-27 %
  disjoint-core slowdown is far smaller. T-GT3 timings are not used. The **Warp main smoke** window was clean
  (1.31-1.70), so the C1 projection is not affected.
- **Cause of the 03:06:57 spike:** not identified. No file under `/home/fair` was written in that window apart from
  B0's own. The hourly cron runs at :17, outside the window. The journal shows tracker-miner-fs activity at 03:07:18
  (a candidate, INFERRED).
- **Minor:** the driver log is at `b0_clone/b0_run1.driver.log`, not at the section 9 path. run_config.json does not
  record the process environment (pre-run review P3-4, still open).

### P2-4: `track_corr_xy` is constant by construction (isotropic tracker), not a bug. The label stands.
- **The code:**
  - `obs_builder.actor_vector` rotates the track covariance into the heading frame:
    `Hxy = -c s Pxx + (c^2 - s^2) Pxy + c s Pyy` and `corr = Hxy / (sx sy)`.
  - `belief.CVTrack` makes the x-y block of P isotropic:
    - P starts as `100 * I` and resets to `sigma^2 * I` at a new track.
    - Q = G Gᵀ q² is separable per axis.
    - F couples each position only with its own velocity.
    - The measurement noise is `R = sigma^2 * I`; `correct()` says "meas_sigma [N] isotropic std".
  - So `Pxy = 0` and `Pxx = Pyy` hold exactly, in float32 too: the operations are mirror-identical and the cross
    terms are exact zeros. `(-c)*s*Pxx` is then the exact negative of `c*s*Pyy`, so `Hxy` is exactly 0 for every yaw,
    and `corr = 0` whenever the track is active.
- **Measured:** in the Warp main smoke stats, `track_corr_xy` has min = max = 0 over 81,920 samples. Its sibling
  fields are not constant: `track_active` mean 0.039, `track_std_H` max 1.0.
- **It is genuine, not an artefact.** The same arithmetic also makes **`track_std_H[0]` equal to `track_std_H[1]`
  exactly** (means 0.005298590410234283 and 0.005298590410234283). `[2]` agrees to 8 digits. So 4 of the actor's 37
  vector dims carry one scalar, and one dim is dead.
- **Harmless for the run:** `normalize_input: True` maps a constant dim to 0, and no non-finite value occurred.
- **Does it change the label? No.**
  - The preregistered rule names the fields allowed to be constant, and this one is not among them.
    `B0_PASS_O_REVIEW` is therefore right, and it is not upgraded.
  - This section is the written explanation the label requires. The parent still has to record it, reviewed, before
    the ordering check is committed.
- **Design gap to decide before C1:** the detector emulator's range error lies along the ray (range factor
  0.862-1.160 per episode) and is anisotropic. The tracker models it as isotropic, so the actor never sees the shape
  of the range uncertainty that the field was meant to carry. Either:
  - **(a)** accept it, and list `track_corr_xy` as constant by construction (and `std_H[0] = std_H[1]` as a duplicate)
    in the ordering-check and C1 preregistrations; or
  - **(b)** use a ray-aligned measurement covariance, `R = sigma_r^2 u uᵀ + sigma_perp^2 (I - u uᵀ)`. That changes the
    observation content, so it needs the CPU tests, a T-GT2 rerun and a fresh constant-field check on the GPU.

### P2-5: the C1 projection of 3.67 h is sound as a projection on an idle host. Report it as a range.
- **Arithmetic:** the median of epochs 6-20 is 3.9714 s, and 3.9714 x 3,000 x 1.108 / 3,600 = 3.667 h. Correct.
- **B0's own wall/step ratio** (MEASURED, TensorBoard event wall times):
  - Warp: median 4.169 s per epoch (mean 4.239) over epochs 6-20. Wall/step is about 1.05, so 3,000 epochs project
    to **3.47-3.53 h**. The borrowed S3-W factor of 1.108 is about 5 % conservative.
  - Torch: 8.361 s per epoch, a ratio of about 1.03.
- **Biases (amendment 1 P2-5):**
  - Upward: B0 ran with `VNEXT_PROFILE=1` synchronisations and digest I/O.
  - Unmeasured: C1 adds 25 % in-view starts (OBSERVE/FINAL work), the E1 drift code, RECOVER (undecided) and more
    frequent resets. B0's reset epochs cost about +0.4 s (epoch 19: 4.375 s).
- **Host load:** T-LOAD's 15-27 % disjoint-core slowdown gives 4.2-4.7 h, and a smoke epoch of 4.57-5.04 s. That is
  at or above the C1 draft's 4.5 h / 4.87 s launch rule. C1 and its smoke need an idle host for the rule to hold.
- **Not preregistered:** the summary's `c1_within_launch_rule` uses the driver constant 4.5 h, which appears in the C1
  draft, not in the B0 preregistration. It is informative only.
- **Suggested wording:** "projection 3.5-3.7 h on an idle host (INFERRED from 20 epochs of a random policy); not a
  measurement".

### P3
- **P3-1: out_of_bounds 3 in 20 epochs.** The 3 OOB terminations are out of 128 finished episodes (2.3 %); the other
  125 were timeouts.
  - The two paths gave identical counts (same seed). Placements were 255 occluded and 1 other.
  - With ALT_HOLD (vz from F is 0, reference 1.5 m) the exits are probably horizontal. Which bound was crossed is
    NOT_RECORDED.
  - A grep finds no arena-bound term in `safety_filter.py` or `planner_a.py` (INFERRED: F and D do not prevent OOB).
    The OOB penalty is -5, against -20 for a crash.
  - C1 should report OOB by bound (xy vs z) and check that a learned policy does not prefer OOB to the risk of a crash.
  - B0's crash count of 0 and intervention share of 0.025 say nothing about F. The random policy is in SCAN for 12.9 %
    of env-steps and barely translates; the preregistration's section 2 forbids such readings.
- **P3-2: the T-GT3 window is SCAN only.** The policy is overridden and the vehicle does not translate there, so leaks
  through F, planner A or motion cannot show in the GPU T-GT3 at all. The twin control also does not exercise the
  determinism of action sampling. Only the CPU T-GT2 (`VNEXT_SCAN=0`) covers those paths. The next Isaac
  preregistration should include non-scan arms (amendment 1 already plans this).
- **P3-3: move coverage is close to its floors.** 57.0 % and 54.5 % against 50 %; 77 and 69 envs against 64. The cause
  is the over-conservative `farbar` stop (pre-run review P3-7). The size of the perturbation (envs where the target
  moved or bars were shifted) is still not recorded (pre-run review P3-6).
- **P3-4: PyTorch memory was about twice the estimate.** The INFERRED estimate was 0.8-1.0 GB. Measured:
  `max_memory_reserved` 1,934-1,968 MB, `max_memory_allocated` 1,674-1,685 MB. The whole-GPU plateau still fits.
- **P3-5: where the Warp-path step goes.** Profiled vNext stages total about 32 ms per observation (pipeline 26.3,
  render 2.7, critic 1.85, emulator 1.0, depth 0.39), out of about 124 ms per env step (3.97 s / 32). About 92 ms is
  base Isaac, NavRLTask and unprofiled wrapper work. If C1 needs speed, start with the pipeline.
- **P3-6: predictions vs actuals.** Each T-GT3 process took 21 s (predicted about 2 min), and total GPU time was
  9.4 min (predicted 35-40). No effect on any label.

## Summary for the parent
- **Label:** `B0_PASS_O_REVIEW` on the Warp path stands, with limits (**PASS_WITH_LIMITS**).
- **The O explanation:** `track_corr_xy` is identically 0 because `CVTrack` is isotropic. `track_std_H[0]` and `[1]`
  are exact duplicates. This is a design choice to accept or fix, not a bug.
- **T-GT3** PASS holds, start-up scan phase only. The `EXITED_1` exits are a latent `checkpoint_name` crash after the
  window. Fix it before any run that can end before an episode does.
- **Timing:** the torch step time is LIMITED_VALIDITY (load 3.30); the Warp timing is clean. The C1 projection is
  3.5-3.7 h on an idle host, and could reach 4.2-4.7 h under disjoint-core load.
- **C1 VRAM:** plan from 7,244 MiB (200 MiB to the V line, 600 MiB to capacity), keep the display at about 330-350 MiB
  at most, and run an in-run guard plus the C1 smoke's own measurement.
