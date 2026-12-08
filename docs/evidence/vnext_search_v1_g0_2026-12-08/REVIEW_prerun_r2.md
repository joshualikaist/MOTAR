# Independent pre-run re-review r2 — search_v1 gate G0 (2026-12-08)

- Reviewer: Claude Code subagent, model **Opus 5.5** (claude-opus-5-5), fresh context, read-only on the repository.
  I wrote only this file.
- Worktree / branch: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, `vnext/dev`, HEAD `e02326c8` plus
  uncommitted files. Hashes were taken at the start and again at the end of the review (16:37 KST) and did not change:
  - `docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md` — `2bb3ac63f495cfb1ab500a99fe10568f7c2b405598aeb624544a447057397335`
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/run_g0.py` — `8cc6ae0eb78aa862c3a4557f07fe948a50c5e734b910be85c3dec484972df73e`
  - `docs/evidence/vnext_search_v1_g0_2026-12-08/g0_analyse.py` — `ba3f33bca4acab99e464cff7b79958ed6d3c44bcac3cd2ae322f4f517526d5bc`
- Inputs read: the three files, `REVIEW_prerun_r1.md`, the r1-era drafts in `~/motar_tmp/vnext_search_v1_g0_20261208/draft/`
  (the draft `run_g0.py` is the r1-reviewed version `8e9012ba…`; the only change since then is the frame assertion),
  `motar_vnext/bench_batched.py` (p_est/drift 640-668), `motar_vnext/bench.py` (BenchConfig drift defaults 117-118,
  dynamics_step 227-252), `motar_vnext/gpu_port.py` (`_command` 422-567, the d_scan flag), `motar_vnext/planner_a.py`
  (SCAN hand-off 342-368, mode update 445-500), `tools/vnext_success_replay.py` (`cell`, no exception handling),
  the port check's `run_port.py`, `RUN_PLAN.md`, `KERNEL_*.txt`, `PORT_SUMMARY.json`.
- What I ran (CPU only, `CUDA_VISIBLE_DEVICES=""`, aerialgym python with `PYTHONNOUSERSITE=1 -B`, scripts in my
  scratch directory, each under a few seconds):
  1. `g0_analyse.py --selftest` → `SELFTEST OK`.
  2. Every analysis function on `smoke_1796713415` with `CELLS=(0,)`: load_arm, integrity, C1-C4, verdict,
     describe and harvest for both settlement events. All paths run (0.5 s). Integrity is OK in all arms (alive
     mismatch 0; hazard_pre vs mass_ruled_out max |diff| 0.0; GT cell error never above 0.5 m).
  3. Ground-truth counts recomputed from the port-check ON cells (`cells_ON/ON_0..3`, POLICY, rule set C).
  4. Synthetic checks of `c4_known_bad` (PASS, NOT_INFORMATIVE, FAIL and a crossing case), `at_risk` without a
     detection in all three phases, and `rho_after_two_misses`.
  5. A timing estimate of the C2 bootstrap at full size (512 episodes × 600 steps): about 36 s.

## Summary verdict: **PASS_WITH_FIXES** (no P1; two P2s, both cheap)

Every r1 finding has been addressed. P1-2, P2-1, P2-2, P2-3 and P2-4 are resolved. P1-1 is resolved for the
discounted ranking. One gap remains (R2-P2-1). The ground-truth precondition uses only the *discounted* settlement.
That precondition also licenses the *undiscounted* total-G test, and that test mainly measures settlement counts by
60 s. If the planner settles earlier but less often, C4 is "informative", the G test fails, and §6.4's sentence blames
the reward even though the reward is right. This is the r1 P1-1 failure mode again, for one of the three tests. The
verdict label stays G0_HOLD either way, so this is P2, not P1. The frame assertion in `run_g0.py` is correct, but the
smoke never ran it (R2-P2-2). I found no new bug that changes a verdict. Text and code agree on every criterion,
threshold and verdict rule. The launch block runs as written and matches the analysis's file expectations.

| Id | Sev | Where | Finding (short) |
| --- | --- | --- | --- |
| R2-P2-1 | P2 | g0_analyse.py:288-290, 297-299; prereg:134-135, 156-159 | GT precondition is discounted only, but it also gates the undiscounted G test (a count-by-60 s test) |
| R2-P2-2 | P2 | run_g0.py:82-83 | The new frame assertion was never smoked (smoke 16:03 predates it; file 16:25) |
| R2-P3-1..12 | P3 | various | See §D |

## A. Status of the r1 findings

| r1 | Status | Evidence (file:line) |
| --- | --- | --- |
| **P1-1** GT precondition for C4 | **PARTIAL** (residual = R2-P2-1) | Precondition added: prereg:134, g0_analyse.py:285-290. NOT_INFORMATIVE status: g0_analyse.py:299. HOLD reason "known-bad control not bad on ground truth": g0_analyse.py:372-373. §6.4 wording limited to informative failures: prereg:156-159. Shaping-only test: prereg:135, g0_analyse.py:266-277, 293-298. The selftest covers verdict precedence with NOT_INFORMATIVE (g0_analyse.py:417), but not `c4_known_bad`'s own precondition logic. My synthetic runs: PLANNER better → PASS; SPIN better → NOT_INFORMATIVE; PLANNER settles more but harvests less → FAIL (total_ok True, shaping_ok False). Gap: the settled-by-60 s indicator is computed (289) but gates nothing; see R2-P2-1. |
| **P1-2** any-range cannot carry a GO | **RESOLVED** | Only the within-range event (judge_sighted and judge_distance ≤ 10 m) can carry a GO: prereg:107-115, g0_analyse.py:7-8, 95, 249 (`returns` default `det_range`), 282 (C4 uses the default), 441 (`settle='det_range'`). Any-range is descriptive only (445-446). `verdict()` no longer selects a variant (359-378). The §4 rationale is reworded and no longer leans on the 2026-12-07 decision (prereg:113-114). I recomputed every number in prereg:110-115 from `cells_ON/ON_0..3`: 512 episodes, 0 route-excluded; 90 never-detected timeouts, all sighted at some range, none within 10 m; 47 of 90 first sightings on SCAN, median step 41; 340 of 510 any-range settlements on SCAN; 414 of 512 within-range settlements, 134 on SCAN; 158 of 419 first detections on SCAN (prereg §8 "about 40 %"). |
| **P2-1** G formula with the SCAN forfeit | **RESOLVED** | prereg:116-122 states harvest, forfeit, settlement on a SCAN step, and `G = k_s − forfeit` / `k_s(1 − S_T) − forfeit`, and binds G1 to these rules. Code: g0_analyse.py:41-65. Algebra checked: the harvest plus the forfeit before t_s telescopes to `k_s(1 − S_{t_s−1})`. Selftest: 389-392. |
| **P2-2** C1/C2 dominated by SCAN | **RESOLVED** | `at_risk` phases: g0_analyse.py:126-139. C1 on paid steps with all/SCAN reported: 142-159. eta for G1 = paid eta_sel: prereg:131, g0_analyse.py:155-156. C2 gated on paid steps: 183-199. Time-only, time-stratified and uniform-coverage baselines are reported: 195-197. Checked: the start-up SCAN hand-off needs a confirmed (3-of-5) visible detection (planner_a.py:350-353), so a first detection cannot end the scan on its own step and the paid/SCAN label at the event step is predictable. Only 2 of 261 paid first detections in the port data fall on the first post-scan step. The O/E and AUC restriction is therefore not selected on the outcome. Residual design note: R2-P3-3. |
| **P2-3** C3 positive control required | **RESOLVED** | PC-b is required: prereg:133, 137-141; g0_analyse.py:23, 206-217, 232-236. The index arithmetic was checked on a synthetic episode: misses at steps 2-3 and 5-6-7 give cases at steps 4 and 7, as intended. Smoke: n = 16, median 0.031, so PC-b fails there on n, correctly. Counting note: R2-P3-5. |
| **P2-4** C4 breakdown | **RESOLVED** | Per-arm harvest / settle_pay / forfeit / settled / settled_on_scan: g0_analyse.py:300-305. Pairs settled on the same SCAN step: 295-296. Zero-length common windows: 310. Common-window shaping difference: 293-294. The r1 "pairs where SPIN does not settle" subset was replaced by the common-window definition, which is a reasonable substitute. |
| P3-A1 parity branch untested | open (unchanged) | run_g0.py:208-222 is identical to the port check's working `ndiff`/digest code. RESULT.json carries no NaN literals (null), and all port ON cells and the smoke cells have non-null `observation_digest`, so the comparison is not vacuous. It fails closed. |
| P3-B1 frame assertion | **RESOLVED** in code, not smoked | run_g0.py:82-83. With `drift_mps = jump_rate_hz = 0` (bench.py:117-118; no tool overrides them), `p_est = p + zeros` (bench_batched.py:510, 657), which is bit-equal. The only way it fires is a NaN position, and then it fails closed. The start is the origin (bench_batched.py:423), so the belief O frame equals the world frame. See R2-P2-2. |
| P3-D1 single bootstrap seed | RESOLVED | g0_analyse.py:19, 187, 261; prereg:126-127. |
| P3-D2 S_T of unsettled never-detected | RESOLVED | g0_analyse.py:333-338, 353-355; prereg:173-174. |
| P3-D3 detection wording | RESOLVED | g0_analyse.py:340, 350; prereg:167-168. |
| P3-D4 never-list comparison | open | Still a manual comparison of `never_keys` (349) against the A/B's 90. |
| P3-D5 integrity additions | not applied | Optional. On the smoke, recorder `det_valid & alive` equals telemetry `detected` in all arms (0 mismatches), and `belief_updates` = 60 = recorder rows. |
| P3-D6 selftest coverage | PARTIAL | Verdict order added (408-418). `at_risk` without a detection, `c4_known_bad` and `rho_after_two_misses` are not in the selftest. I exercised all three and they behave as specified (R2-P3-4). |
| P3-E1 detector range | RESOLVED | prereg:107-108, 188. |
| P3-E2 SCAN mask vs actuation delay | not mentioned | Negligible for G0 (a G1 note). |
| P3-E3 eta tie rule | open | `min` picks the lower grid value (g0_analyse.py:149); the prereg does not say so (R2-P3-7). |
| P3-F1 launch record | RESOLVED | prereg:68-81 (see §C). |
| P3-F2 `__pycache__` | RESOLVED | There is no `__pycache__` in the evidence folder now, and `*.pyc` and `*/__pycache__/` are ignored. |

## B. Checks of the changed code (no verdict-changing bug found)

- **survival_return** (41-65): the settlement step pays `k_s·S_{t−1}`, on SCAN steps too. It sets S = 0 and does not
  apply `m_t`. Payments are discounted from t = 0, and the forfeit is excluded from G_gamma. The settlement step is
  always alive (`sighted` is ANDed with alive, line 90), and alive is a prefix in the port data (0 non-prefix
  episodes of 512), so `break` on not-alive is safe.
- **at_risk** (126-139): an episode without a detection keeps its alive steps, and the event is None in all phases
  (synthetic: all = 0-7, paid = 3-7, scan = 0-2). The event counts only if its step is kept.
  Steps after the within-range settlement but before the first detection are still counted as "paid" at-risk steps.
  In the port data that is 180 of 103,922 paid at-risk steps (the gap is at most 3 steps), which is negligible.
- **calibration / c1_calibration** (142-159): O/E per phase. A NaN or zero eta gives `eta_selected = None` and
  `in_range = False`. The selftest checks all/paid/SCAN values exactly.
- **c2_discrimination** (183-199): pooled paid steps, whole-episode bootstrap, `nanpercentile` (fail-closed when no
  resample has an event). The uniform-coverage, time-only, time-stratified and all-steps AUCs are descriptive. The
  smoke has only 1 paid event (CI meaningless, not evidence); the port data imply about 261 paid events over about
  104k steps.
- **rho_after_two_misses / c3_belief** (206-242): checked above. `tested` requires ≥ 30 never-detected episodes with
  belief steps at t ≥ 10 s, PC-a ≥ 0.95 and PC-b. A NaN PC-a or PC-b fails closed.
- **returns / common_window_harvest / c4_known_bad** (245-312): pairing on (cell, env). The window is
  `[0, min(end_P, end_S, t_s^P, t_s^S))`, with each arm's own m and S, and SCAN steps unpaid but updating S. All
  bootstraps share the seed and therefore the resample indices (consistent pairing). `informative` uses a strict
  `> 0`.
- **verdict** (359-378): VOID → STOP_BELIEF → GO_CONDITIONAL → HOLD, and every failing or untested criterion is
  named. It matches prereg §6.
- **main** (422-454): the selftest runs first. Parity requires all POLICY cells equal and exactly 12 cells. The
  kernel files are read from `run.parent`. R2-P3-1 (an incomplete run crashes instead of writing G0_VOID) and
  R2-P3-8 (label) are notes.
- **run_g0.py:82-83**: correct (see P3-B1 above); `SRD.cell` has no try/except, so the RuntimeError aborts the run.

## C. Preregistration ↔ code agreement, launch block

| Item | Prereg | Code | Agree |
| --- | --- | --- | --- |
| V1 parity | 87-89 | run_g0.py:208-222; g0_analyse.py:428-429 | yes |
| V2 hazard = mro on alive non-detection steps, ≤ 1e-6, n > 0 | 90-91 | 106-122 (all arms, stricter) | yes |
| V3 cell ≤ 0.5 m, alive equality, p_est = p_true | 92-95 | 112, 117-119, run_g0.py:82-83 | yes |
| V4 kernel unchanged, 12 cells | 96 | 429-432 | yes |
| At-risk, paid, event-on-paid-step | 100-103 | 126-139 | yes |
| Settlement = sighted ∧ distance ≤ 10 m | 107-109 | 95, 249 | yes |
| Search return, forfeit, SCAN settlement, G_gamma | 116-122 | 41-65 | yes |
| C1 paid O/E, [0.25, 4], log2-nearest grid | 131 | 142-159 | yes (tie rule unstated, R2-P3-7) |
| C2 paid AUC ≥ 0.70, lo ≥ 0.60 | 132 | 183-199 | yes |
| C3 share rho < 0.1 at t ≥ 10 s, median ≤ 0.5, ≥ 30, PC-a, PC-b | 133, 137-141 | 220-242 | yes |
| C4-GT discounted settlement, lo > 0 | 134 | 285-290 | yes (design gap R2-P2-1) |
| C4 G, G_gamma, common-window harvest, all lo > 0 | 135 | 291-299 | yes |
| B = 2000, seed 20261208, episodes / pairs | 126-127 | 19, 187-190, 259-263 | yes |
| Verdict order | 147-159 | 359-378 | yes |
| §7 descriptive outputs | 163-180 | 315-356, 444-446 | yes, except R2-P3-2 and R2-P3-9 |

Launch block (prereg:70-79):
- It runs as written from the worktree. `B=~/…` expands in the assignment. The `KERNEL_BEFORE.txt` /
  `KERNEL_AFTER.txt` format `kernel_faults_X=N …` parses with `split()[0].split('=')[1]` (g0_analyse.py:430-431),
  and both files sit in `$B` = `run.parent`. `$B/run` does not exist yet, so `exist_ok=False` will pass. The analysis
  command, its output path and its interpreter are named.
- Caps match the port check's RUN_PLAN: `timeout -k 30`, `prlimit --as` 60 GB, `taskset -c 0-3,6-11`, `nice -n 10`.
  The cap is 4800 s against about 12 × 175-222 s per cell (port-check wall times) ≈ 35-45 min, a margin of about
  1.8×.
- Since the port check (78f32ef4) only WORKLOG has changed in HEAD, so the V1 reference is the same code.

## D. New findings

### R2-P2-1 — the discounted-only GT precondition also licenses the undiscounted total test (P2)

- `informative = gt_ci[0] > 0` (g0_analyse.py:290) uses `0.99^{t_s}·1[settled]`. With 0.1 s steps,
  `0.99^{100} = 0.37` and `0.99^{300} = 0.05`, so this measure rewards settling *early* (the first ~20 s).
- `total_ok` (297) also requires the **undiscounted** `G` difference to exceed 0. For a settled episode
  `G = k_s − forfeit`; the start-up forfeit is identical in both arms. So `ΔG ≈ k_s·(settled_P − settled_S)` plus the
  unsettled harvest gap, which is the **settled-by-60 s** difference.
- Synthetic crossing case (200 pairs; PLANNER settles 60 % at 8 s, SPIN 80 % at 30 s):
  - precondition informative: discounted CI [0.20, 0.26];
  - settled-by-60 s CI [−0.26, −0.15];
  - ΔG CI [−0.15, −0.09], ΔG_gamma CI [0.30, 0.39];
  - status **FAIL**.
  §6.4 (prereg:157-159) would then record "the reward ranks spinning at least as high as the scripted search". But on
  the undiscounted count the spin control *did* find the target more often, so the reward ranks correctly. The label
  stays G0_HOLD, but the recorded reason would steer the next design wrongly. This crossing is plausible here: SPIN
  continues the start-up scan in place, while PLANNER trades early coverage for travel.
- **Fix (choose one before the run):**
  - (a) Recommended. g0_analyse.py:290 → `informative = gt_ci[0] > 0 and by60_ci[0] > 0`. prereg:134 pass rule →
    "Bootstrap 2.5th percentiles of both the discounted difference and the settled-by-60 s difference
    (`1[settled]`, PLANNER minus SPIN) > 0; otherwise C4 is NOT_INFORMATIVE". Add one selftest case (crossing →
    NOT_INFORMATIVE).
  - (b) Keep the discounted precondition and drop the undiscounted G from the pass rule. G stays reported; C4 total
    = G_gamma only, which matches PPO's discounted objective. Change prereg:135 "All three" → "both", and
    g0_analyse.py:297 → `total_ok = ciGg[0] > 0`.

### R2-P2-2 — the changed runner path was not smoked (P2, process)

- The only smoke, `smoke_1796713415` (16:03), ran the r1 draft of `run_g0.py`. The frame assertion (run_g0.py:82-83)
  was added afterwards (file mtime 16:25), so it has never executed.
- By code reading it holds (`p + zeros` is bit-equal, the keys exist, and both tensors share device and dtype).
  If it fired, the run would abort at step 0 of POLICY_0 (fail-closed).
- The user's gate checklist still asks to smoke every changed runner path before commit.
- **Fix:** run `run_g0.py SMOKE` once more (32 envs × 60 steps × 3 arms, about 30 s GPU, scratch output). Confirm
  there is no RECORDER error and 60 rows per arm. Cite the new smoke folder in the WORKLOG.

### P3 notes (no change required for the run)

- **R2-P3-1** — `main` (g0_analyse.py:427-433) loads all 12 cells before `verdict()`. After a V1 abort, a host abort
  or a timeout, `load_arm` raises `FileNotFoundError`, so no `G0_VOID` record is written. The run still fails closed,
  but the record is missing. Option: write a VOID report when `parity_ok` or `kernel_ok` is False, or when cells are
  missing.
- **R2-P3-2** — `describe` `presettle_stationary_share` (341, 356) always uses the within-range settlement. Its
  any-range value is therefore a copy (smoke: identical 0.944 for both variants). The 0.2 m/s threshold is not in
  prereg §7 (175). This output is descriptive only.
- **R2-P3-3** — C2's gate is a pooled AUC, and elapsed time can carry part of it. The time-only AUC is computed in
  one direction only ("earlier = higher", 195). If events rise with time, it understates the confound; report
  `max(A, 1 − A)` as well. Ask the results review to read the time-stratified AUC (196) against the gate before any GO
  wording. C4's shaping test partly guards this.
- **R2-P3-4** — the selftest still lacks `c4_known_bad` (precondition, pairing), `at_risk` without a detection and
  `rho_after_two_misses`. prereg:203 lists "self-test coverage" as applied, which is only partly true. I ran all
  three ad hoc and they are correct; adding them would make the fail-closed selftest complete.
- **R2-P3-5** — PC-b counts steps, not episodes. A run of k consecutive misses yields k − 1 correlated cases, so 30
  cases could come from very few episodes. Also report the number of distinct (arm, cell, env), or require ≥ 10
  episodes.
- **R2-P3-6** — the r1 P3-D5 integrity additions are not implemented. They are cheap, and the smoke shows 0
  mismatches.
- **R2-P3-7** — state in prereg §5 that an exact log2 tie picks the lower grid value (g0_analyse.py:149).
- **R2-P3-8** — `eta_for_G1` (436, 441) is filled even when C1 fails: with the nearest grid value, or 1.0 when eta*
  is NaN or 0. Name it `eta_used_for_C4` or null it when C1 fails, so a HOLD record does not read like a G1 setting.
  prereg:155 "first_sight 1" is not defined in this file; cite the simple_v1 term it refers to.
- **R2-P3-9** — prereg:171-172 "mean no-settlement 1 − S at 10, 30 and 60 s **over all episodes**". The code (319-322)
  averages over episodes still alive at that time. Correct the wording or the code.
- **R2-P3-10** — the run command (prereg:73-74) has no `-B`. The `.pyc` files under `tools/` and `motar_vnext/`
  already exist and are git-ignored, so nothing new is expected, but `-B` avoids runtime files under `tools/` (AGENTS
  freeze rule).
- **R2-P3-11** — breakdown: the per-arm forfeit (302) is whole-episode. A common-window forfeit per arm would separate
  RECOVER→SCAN forfeits (PLANNER only) from belief shaping when reading a C4 shaping failure.
- **R2-P3-12** (outside the three files) — the uncommitted `WORKLOG.md` diff edits a line of the committed
  2026-12-08 port-check entry: run_port.log hash suffix "…34" → "…b736". The new value is the correct SHA-256
  `d5804ff8…eb736`. WORKLOG is append-only, so a correction line in the new entry would keep the committed text
  intact. This is not a gate issue.

## E. Design concerns that could mislead a verdict

- R2-P2-1 above is the only one that can attach a wrong interpretation to a verdict.
- C3 is not vacuous here, even though the 90 never-detected targets were never sighted within 10 m. The belief rules
  out cells that are seen without a detection, including cells inside 10 m where the target was hidden. PC-b tests
  exactly that mechanism.
- C4-GT may well come out NOT_INFORMATIVE: the smoke had SPIN ahead (14 vs 12 settlements in 6 s; not evidence).
  The verdict would then be HOLD with the correct reason, which is the intended behaviour.

## F. Exact fixes for PASS

1. **R2-P2-1**: apply fix (a) or (b) above in g0_analyse.py:290 (or 297) and prereg:134 (or 135), plus one selftest
   case.
2. **R2-P2-2**: one SMOKE run of the final `run_g0.py` before commit, cited in the WORKLOG.

With these two applied as written, the files are ready to commit and run, and no further review round is needed.
P3 items are optional. If R2-P2-1 is not applied, write the limitation into prereg §8: "a C4 FAIL on undiscounted G
is not attributed to the reward unless the settled-by-60 s GT difference also favours PLANNER".
