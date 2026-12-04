# Amendment A1 to PREREG_SAFETY_CONFIRM_2026-12-05 — before any run, after pre-gate review r1

Written and committed **before any smoke or measured run** of this unit. The preregistration
`PREREG_SAFETY_CONFIRM_2026-12-05.md` (commit 5ef4cf19) stays byte-unchanged; where they differ, this amendment wins.
Cause: independent pre-gate review r1 (Claude Opus 5.5 subagent), verdict **FAIL** with two P1 findings in the analysis
script; copy in `REVIEW_SAFETY_CONFIRM_r1_2026-12-05.md`. Usage: USAGE_UNKNOWN.

## Changes

1. **Run identity is checked, not inferred from folder names (r1 P1-1).** For every run used, `analyze_confirm.py`
   checks PLAN.json and RESULT.json against the cell it fills: teacher arm, filter arm, filter flags and the recorded
   `filter_cfg` (`brake_model`, `target_escape_priority`, level R6, keep-out 2.0 m), seed, bar count, N = 64, 60 s,
   CUDA, the exact scope (`SAFETY_CONFIRM_PREREG`; known-bad `SAFETY_CONFIRM_KNOWN_BAD`; smoke runs never count), the
   outcome rules (SAFE_MISS closing gate on, 0.05 m/s), 64 envs, the trace hashes, and that **all runs share one commit,
   one runner hash and one prereg hash, equal to HEAD and the files at analysis time**. The set must give exactly 16
   cells and 1,024 pairs. Any failure → INVALID.
2. **A failed rule-sensitivity check makes the set INVALID (r1 P1-2)**, as the preregistration already said.
3. **Errored, missing or partial runs** give INVALID without crashing the analysis (r1 P2-1).
4. **Rerun policy (r1 P2-2).** Only a run voided by a rise of the kernel fault count may be rerun, once, and then **both
   arms of that cell** are rerun into `<cell>_OFF_rerun1` / `<cell>_AB_rerun1`; the analysis uses the rerun pair only in
   that case. Any other failure (exception, timeout, cap kill) → INVALID, no rerun.
5. **Known-bad first, as a gate (r1 P2-3, P2-8).** The two known-bad OFF runs run first; `gate_known_bad.py` must
   pass (env 10 CRASH at 22.3 s in 205/s102/normal; env 10 TARGET_COLLISION at 11.0 s in 205/s103/normal, end times
   within 0.05 s of DEV) before any A/B run is launched. If it fails, no A/B run starts and the unit is INVALID. This is
   a reproduction check of the event pipeline, not a power check at claim scale; the rule's operating characteristics
   are stated below instead.
6. **New criterion S4 (r1 P2-5):** TARGET_COLLISION_AB ≤ TARGET_COLLISION_OFF (pooled). The DEV pattern of (a) alone
   (CRASH 3→0, TARGET_COLLISION 3→6) would have passed S2 and S3; the claim covers both event types. Verdict:
   CONFIRMED iff S1, S2, S3 and S4 hold (validity as before plus items 1–5).
7. **Cluster bootstrap over the 8 layouts (r1 P2-7)** (bar count × seed; the `normal` and `gt_search` cells of a layout
   share their scenes and are resampled together), 20,000 resamples, `default_rng(20261205)`, numpy's default linear
   percentile. The Newcombe paired interval is unchanged. S1 still needs both lower bounds ≥ −3 pp.
8. **Seed statement corrected (r1 P2-6).** A broader search than the preregistration's finds 110, 111 and 114 only in
   `wm0/out/*.jsonl` of earlier units (a separate world-model generator, not this bench) and 112 only in old-repository
   clone documents. Bench PLAN files use seeds 101–109, 203, 1001, 5001; bench job lines only 102 and 103. The four seeds
   (110, 111, 112, 114) are therefore new for this bench; they are kept.
9. **Operating characteristics (r1 P2-4; reviewer's simulation of the r0 rule, stated so the verdict is read
   correctly).** S1 passes with probability ≈ 0.91 at a true Δ = 0 and ≈ 0.02 at Δ = −3 pp (the layout bootstrap is
   somewhat more conservative). S2 passes ≈ 0.54 when event rates are equal, ≈ 0.16 at +50 %, ≈ 0.10 at double; with
   the DEV rates ≈ 12 events per arm are expected. S4 makes the safety part stricter still. So the rule errs toward
   keeping the defaults OFF: a NOT_CONFIRMED caused by S2–S4 alone is weak evidence of harm, and a CONFIRMED is not a
   rate claim. Both are reported with the event list.
10. **Launch details (r1 P2-9, P3).** The scheduler runs under `taskset -c 6-11 nice -n 10`; `run_job_sf.sh` exports
    `CUDA_VISIBLE_DEVICES=0` for CUDA jobs. The runner's START/RESULT still carry the DEV runner's `DEV_ONLY` scope
    label (byte-identical runner); PLAN.json's `scope` is authoritative. capwatch reads a failed GPU memory query as
    −1 (no kill); the process-group RSS cap and the per-launch gate remain.
11. **Scope note (r1 P3).** The claim covers 20 and 205 bars and the `normal` / `gt_search` teacher arms in this bench.
    Applying the default to other teacher runs is an extrapolation for the coordinator / user to state.

## Files (full sha256; scripts in `~/motar_tmp/vnext_safety_confirm_20261205/scripts/`)

| file | sha256 |
|---|---|
| sf_runner.py | 72f321c6fe6bfe79c5e3f0b86bfcfb35066ad1e73176da5eb9af713f7cbf2c4e |
| make_plan_sf.py | 023189cdf2df200e1a1e8584821c7371273e771d1ff4c8da259ddfb9645634f5 |
| run_job_sf.sh | a2ac56fbba86cd0c253b3ca123cd4a5b0dd40706966f3ac8c8bca254a85f4206 |
| sched.sh | 6a98a9d20b2856445db177dc73e9e935e50a3ca95941e1ea19b45f9e44de9bf4 |
| analyze_confirm.py | eceec72386d8e943856ed65eac59167e4fb541c675d5272e036fb3a82b77cde9 |
| gate_known_bad.py | 152856b728da8cc20b960bb7ec9da7f2cbb2c85c2c714d6fce8dec3f5b6e4a2f |
| mock_check.py | 5cd79d72c0fa838796312b6ed52801617f94e7b5c1e32e8e7a7e10493409b815 |
| analyze_confirm_r0.py (the reviewed r0, kept) | 0affa1a3b2a1cef534d2dfb2fb33d07eda5e012d05f74d6b07bbd5a57521e5d5 |
| capwatch.py (`~/motar_tmp/vnext_newrule_cohort_20261204/`) | 12e1f370fb59fca24eb0b88616f92df71ae55bdc845b3cacb4c863c6733d10f4 |

Checks of the revised analysis before any run: `--selftest` OK; `mock_check.py` builds synthetic run folders and gets
the expected verdict in 12 of 12 scenarios (equal arms CONFIRMED; 10 fewer successes per cell, or one extra target
collision, NOT_CONFIRMED; AB flags under an OFF folder name, N = 32, a smoke-scope run, no OFF timeouts (sensitivity
fails), an errored run, a kernel-voided run without rerun, a missing cell and an unreproduced known-bad all INVALID; a
kernel-voided run with a rerun pair CONFIRMED).

## Order of execution (replaces "Execution" 2–3)

1. Commit this amendment; review r2 of the fix (same reviewer); fix any P1 before the first run.
2. Smoke the exact launch path with scope `SAFETY_CONFIRM_SMOKE` (205 bars, seed 110, `normal`, OFF and AB, 30 steps).
3. Known-bad runs → `gate_known_bad.py` → only on PASS the 32 A/B runs.
4. `analyze_confirm.py runs <out> <repo>`; record, WORKLOG, LINEAGE_NOTES; local commit.
