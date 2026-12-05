# Results review r1: safety-filter confirmatory A/B (OFF vs AB), 2026-12-05

Reviewer: independent read-only results review (Claude Opus 5.5 subagent). Nothing in the repository, scripts or run
folders was edited. The only files written are in `~/motar_tmp/vnext_safety_confirm_20261205/review_results/`:
this report, `A.json` and `A.stdout` (re-run of the bound analysis), and `TABLES_rerun.md` (tables regenerated from
`A.json`). My own check scripts are in the session scratchpad (`audit_runs.py`, `recompute.py`). CPU cores 6-11 only,
no GPU.

## Verdict: PASS_WITH_FINDINGS

The executed runs match the preregistration as amended by A1 and A2. The analysis reproduces byte for byte. Its
numbers match my own independent recomputation from the raw RESULT.json and npz files. The reported verdict
**CONFIRMED (S1, S2, S3, S4 all hold; validity holds)** follows from the data under the preregistered rule. Until the
record's own review is done it is still CONDITIONAL (AGENTS.md / prereg). No P1 or P2 findings. The P3 findings are
documentation gaps and limits on what the claim can say. The record must carry them.

## 1. Hashes (A1 / A2 tables vs files)

| file | A2 sha256 | file now | match |
|---|---|---|---|
| sf_runner.py | 72f321c6…2c4e | 72f321c6…2c4e | yes (also = A1, = prereg prefix) |
| make_plan_sf.py | 023189cd…34f5 | same | yes (also = A1, = prereg prefix) |
| run_job_sf.sh | a2ac56fb…4206 | same | yes (= A1; the prereg's 4a1d5932…62ec was superseded by A1) |
| sched.sh | e5c66c16…e9bf4 | same | yes (A1's 6a98a9d2… superseded by A2; old file not kept) |
| analyze_confirm.py | 687ff523…b52 | same | yes; also `analysis_script_sha256` in CONFIRM_ANALYSIS.json |
| gate_known_bad.py | 152856b7…e4a2f | same | yes (= A1) |
| mock_check.py | 4a94974c…7959 | same | yes (A1's 5cd79d72… superseded) |
| analyze_confirm_r1.py | eceec723…cde9 | same | yes (= A1's analyze_confirm.py) |
| analyze_confirm_r0.py | (A1) 0affa1a3…d5e5 | same | yes (= prereg prefix) |
| capwatch.py (newrule unit) | (A1) 12e1f370…10f4 | same | yes |

Not hashed in any amendment: `chain.sh` (70c2d170fa3cd9aeafeafd1a7701b2222ab6620493d6de13dd743d1fe7e49cf9, mtime
08:33:37, after the smoke) and `make_confirm_tables.py`
(65a60c440ce42b64e1c0e939aa8ea92bdbbbde6506ebb6a39030b30e2a11b240, mtime 08:38:45, written while the A/B runs were
going). See P3-1.

Git: worktree HEAD = 86b569fd (branch `vnext/safety-confirm`), tree clean. Commit times: prereg 5ef4cf19 08:14:44,
A1 da4bfb1a 08:27:53, A2 86b569fd 08:32:46, all before the smoke start at 08:32:51. Since 5ef4cf19 only A1, A2 and the
two pre-gate reviews changed; the prereg and A1 are byte-unchanged at HEAD. Every PLAN.json carries
`prereg_sha256` bf60aa49…5ee0, which is the prereg file at HEAD, and every `sources` hash matches the worktree files now.

## 2. Run set, gate order, host and caps

- **Set.** `runs/ab/` holds exactly 32 run folders: bars {20, 205} × seeds {110, 111, 112, 114} × teacher arms
  {normal, gt_search} × filter arms {OFF, AB}. There are no `_rerun1` folders and no others; the analysis's
  `unexpected_folders` lists only the files `sched.jsonl` and `sched.out` (P3-3). `runs/known_bad/` holds exactly
  b205_s102_normal_OFF and b205_s103_normal_OFF. The job files contain exactly these 34 lines plus the 2 smoke lines.
- **Per-run identity (checked by my own script, independent of analyze_confirm.load).** For all 34 runs the following
  match the cell: PLAN scope (`SAFETY_CONFIRM_PREREG` / `SAFETY_CONFIRM_KNOWN_BAD`), bars, seed, teacher arm (PLAN,
  RESULT, START), filter arm, flags (`{}` or `{brake_model: first_order, target_escape_priority: True}`), the recorded
  `filter_cfg` (R6, `r6_target_keepout=True`, `d_min_target_m=2.0`, and `brake_model` / `target_escape_priority` per
  arm), the outcome rules (`safe_miss_closing_gate=True`, 0.05 m/s), N = 64, 60 s, CUDA, `max_steps` None, and
  steps = bench_steps = 600. Every run has commit 86b569fd and runner hash 72f321c6…. PLAN, trace and extra hashes match
  RESULT, and START's plan hash matches too. `motar_vnext.__file__` resolves inside the worktree, with
  modules_resolved_in_root > 0. Behaviour matches the label: `tesc_sel` records exist only in the AB traces, with 3 to
  55 escape selections per AB cell; the OFF traces have none.
- **Smoke excluded.** Two runs with scope `SAFETY_CONFIRM_SMOKE`, 30 steps, in `runs/smoke/`. The analysis reads only
  `ab/` and `known_bad/` and checks the exact scope.
- **Gate before A/B.** `chain_start` 08:33:37. The known-bad runs ended at 08:37:24 and 08:38:21. GATE.json says PASS
  with `gate_rc` 0 at 08:38:22. The A/B scheduler started at 08:38:22, its first PLAN.json was written at 08:38:22 and
  its first launch was at 08:38:37. chain.sh runs these steps strictly one after another (`exit 3` on a gate failure),
  and every ab PLAN.json mtime is at or after the gate time. `chain_end` 09:38:36.
- **Known-bad reproduction.** O1 env 10 CRASH at t_end 22.3 s; T1 env 10 TARGET_COLLISION at 11.0 s. Beyond the gate,
  I compared the two re-runs with the DEV runs in `~/motar_tmp/vnext_safety_filter_20261205/runs/ab/`: the outcome
  and t_end vectors are identical in all 64 envs of both cells. This is good evidence that a run is deterministic
  across concurrency and core placement.
- **Kernel faults.** Every sched.jsonl start, launch, end and done event shows a count of 0. The RESULT.json
  kernel_before / kernel_after counts are 0 / 0 and `valid_host` is True. All 72 `kernel_*.log` files are empty. I
  confirmed the check is not vacuous: user `fair` is in group `adm`, and `journalctl -k -b 0` returns 11,152 lines of
  this boot (since 2026-11-27) with 0 matches.
- **Caps.** All 36 CAPWATCH.json files have `breach` null and rc 0. Peak whole-GPU memory was 5,278 MiB (cap 7,444)
  and peak process-group RSS was about 1.27 GiB (cap 12 GiB). Machine-wide CUDA compute processes before a launch were
  at most 3 (rule ≤ 3), VRAM before a launch at most 3,644 MiB (rule ≤ 5,200), and own concurrent runners at most 3.
  Cores used were {0, 1, 2}, never 4 or 5. All 34 scheduler `end` events have rc 0, and no run has an `error.log`.
- **TF32.** `tf32 = [False, False]` in all 34 RESULT.json files.

## 3. Re-run of the bound analysis

Command as specified (CPU, `taskset -c 6-11`, `nice 10`), output `review_results/A.json`: rc 0, and
`cmp A.json runs/CONFIRM_ANALYSIS.json` says **byte-identical**. `--selftest` returns OK. `make_confirm_tables.py
A.json` gives output byte-identical to `runs/TABLES.md`.

## 4. Independent recomputation (my own code, raw RESULT.json and npz)

| quantity | analysis | mine |
|---|---|---|
| pairs | 1,024 | 1,024 |
| success OFF / AB | 701 / 724 | 701 / 724 |
| a (both) / b (AB only) / c (OFF only) / d (neither) | – / 74 / 51 / – | 650 / 74 / 51 / 249 |
| Δ | +0.02246 | +0.0224609 |
| Newcombe paired 95 % | [+0.00101, +0.04391] | [+0.001012, +0.043914] (same φ correction); plain φ [+0.001098, +0.043829]; paired Wald [+0.0011, +0.0438] |
| 8-layout cluster bootstrap 95 % (default_rng 20261205) | [+0.00391, +0.04004] | [+0.00391, +0.04004]; rng seeds 1 and 2: lower bound +0.0029 |
| 16-cell bootstrap (original prereg, superseded by A1) | – | [0.0, +0.0479] (still ≥ −3 pp) |
| leave-one-layout-out Δ | – | +1.79 to +2.90 pp |
| CRASH OFF / AB | 2 / 0 | 2 / 0 |
| TARGET_COLLISION OFF / AB | 6 / 4 | 6 / 4 |
| SE OFF / AB | 8 / 4 | 8 / 4 |
| OUT_OF_BOUNDS OFF / AB | 2 / 1 | 2 / 1 |
| CONTACT, SAFE_MISS, FINAL_REACHED, running | 0 | 0 in both arms (outcome codes seen: 0, 2, 3, 5, 7 only) |
| binomial P(X ≥ 4 \| 12, ½) | 0.927 | 0.927 |
| static scenes identical | 16 / 16 | 16 / 16 (bar_xy, bar_r, bar_h) |
| routes identical up to earlier termination | per cell 34–62 / 64 | same per cell; 798 / 1,024 in total |

Other consistency checks: in every run `summary.counts` equals the counts of `result.outcome`, each env's `alive`
column sum equals `alive_steps`, t_end = alive_steps × 0.1 s, and every TIMEOUT ends at 60.0 s. So there are no
truncated runs or unmapped codes. The first target position (step 0) is identical between arms in all 16 cells.

Criteria: S1 both lower bounds (+0.10 pp, +0.39 pp) ≥ −3 pp → holds, with a 3.1 pp margin at the tighter bound.
S2 4 ≤ 8, S3 0 ≤ 2, S4 4 ≤ 6 → hold. `safety_events_low` = False (12 ≥ 4). Rule sensitivity: OFF vs OFF passes, the
−31 successes case fails S1, +1 TC fails S2 and S4, and +1 CRASH fails S3. Validity holds. **CONFIRMED follows.**

## 5. Run logs and results vs validity

Every run.log has exactly the module-path line followed by step lines 100 to 600. No log contains a Traceback,
warning, error or NaN. No `error.log` exists, every `error` is None and every scheduler rc is 0. All runs have 64
envs and 600 steps. Wall time was 161 to 413 s; the short 161 s run (b20_s114_gt_search_AB) ran last with no other
own runner and has 600 steps. Nothing contradicts validity.

## Findings

No P1. No P2.

**P3-1 — Two scripts that shaped the run sequence and the tables are not hashed in a committed document.**
`scripts/chain.sh` (sha256 70c2d170…1cf9) carries the "known-bad, then gate, then A/B" order. It was written at
08:33:37, after A2 and the smoke. `scripts/make_confirm_tables.py` (65a60c44…b11240) was written at 08:38:45, during
the A/B runs. Neither changes the verdict: the order is independently shown by the sched.jsonl / GATE.json
timestamps, and the tables regenerate byte-identically from the bound analysis JSON. The record should list both
hashes and state when each file was written.

**P3-2 — RESULT.json / START.json scope labels say `DEV_ONLY_NOT_QUALIFICATION` / `DEV_ONLY`.** This is documented
in A1 item 10 (runner byte-identical to DEV; PLAN.json scope is authoritative), and the analysis checks PLAN scope
exactly. The record should repeat this so that a reader of a RESULT.json is not misled.

**P3-3 — `unexpected_folders` lists the files `sched.jsonl` and `sched.out`, not run folders**
(`analyze_confirm.py:304`, glob without `is_dir()`). This is cosmetic. The record should say that no unexpected run
folder exists (A2 item 4) instead of copying the list as is.

**P3-4 — OUT_OF_BOUNDS is outside SE by the preregistered definition (SE = CRASH + TARGET_COLLISION).** OOB went
2 → 1, so including it would not change S2. The record should report OOB next to S2 because it is also a failure end.

**P3-5 — The analysis does not check `steps == 600` / `bench_steps` itself.** It relies on `max_steps is None`, the
error field, the 64-outcome count and the code map. In this data set I checked steps = bench_steps = 600 for all 34
runs, so there is no effect. Noted for reuse of the script.

### Claim limits the record must carry (P3, wording)

**P3-6 — The claim must stay a non-inferiority claim and must not claim a success gain.** The observed +2.25 pp
(74 vs 51 discordant pairs; exact McNemar two-sided p ≈ 0.049, my calculation) is descriptive. Superiority was not
preregistered. The Newcombe lower bound is only +0.10 pp. The 16-cell bootstrap lower bound is 0.0, and its 205-bar
descriptive Newcombe interval includes 0 ([−1.49, +6.17] pp). Supported wording: "AB was non-inferior to OFF in
success at a −3 pp margin (both 95 % lower bounds above 0)."

**P3-7 — Scene-paired, not route-paired.** Static scenes are identical in all 16 pairs. Target routes stayed
identical up to the earlier termination in only 798 of 1,024 env pairs; in the 20-bar `normal` cells only 34–42 of 64
did. The cause is the shared target-route RNG (prereg "Pairing caveat"). The Newcombe interval treats envs as
independent pairs, so it is the second bound and the layout bootstrap is the primary one. Descriptively, Δ is +2.5 pp
among the 798 route-identical pairs and +1.3 pp among the 226 others, so the sign does not come from route
divergence.

**P3-8 — Small event counts; S2–S4 show "not more events", not a reduction.** The counts are CRASH 2 → 0,
TARGET_COLLISION 6 → 4 and SE 8 → 4 (binomial P = 0.927, i.e. compatible with equal rates). Per pair:

- Crashes: both OFF only (205/s112/normal env 11; 205/s112/gt_search env 62).
- Target collisions: 1 is in both arms (20/s111/normal env 62, same time and closing speeds). 5 are OFF only, 2 of
  them with diverged routes. 3 are AB only, all on identical routes (205/s110/normal env 19, 205/s110/gt_search
  env 24, 205/s112/normal env 46).

So AB does not remove target collisions; it trades 5 for 3 in this sample. Also, all 10 target collisions are
attributed to the target (`target_collision_by` = 2, i.e. the target closing speed exceeds the vehicle's). In 5 of
them the vehicle's own closing speed is ≤ 0.07 m/s, so the target ran into a nearly stationary vehicle. The record
must not state a rate reduction. A1 item 9 and A2 item 2 already say that a CONFIRMED is not a rate claim.

**P3-9 — Privileged expert.** The tested system is the privileged teacher: R6 filter plus target keep-out
2.0 m. In confirmed OBSERVE / FINAL the expert filter gets the GT target position (σ = 0) and velocity
(`motar_vnext/pipeline.py:575-586`). GT obstacle occupancy corrects observed cells, and the `gt_search` arm also gets
an oracle search belief. The result therefore supports "AB as the default for this privileged teacher in this bench
(20 / 205 bars, `normal` / `gt_search`, CUDA N = 64, seeds 110/111/112/114)". It does not support anything about the
deployable track-based filter path, where (b) is NOT_TESTED (prereg, D-2026-12-05-2), about a student policy, or
about other densities or hardware. One seed set and one commit only.

## Bottom line

The 34 runs are exactly the preregistered set, from one commit. All are valid: no errors, kernel 0 / 0, TF32 off,
no cap breaches. The gate passed before any A/B launch and the known-bad cells reproduce the DEV runs bit for bit.
The bound analysis reproduces byte for byte and its numbers agree with an independent recomputation. **CONFIRMED is
the correct verdict under the A1/A2 rule** (still CONDITIONAL until the record review). The record must limit the
claim to: non-inferior success (no gain claimed); no more crashes or target collisions in a small sample (2 → 0, 6 → 4,
with 3 AB-only target collisions); scene-paired rather than route-paired; the privileged teacher only.
