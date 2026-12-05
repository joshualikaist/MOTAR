# Amendment A2 to PREREG_SAFETY_CONFIRM_2026-12-05 — before any run, after pre-gate review r2

Written and committed **before any smoke or measured run**. The preregistration (5ef4cf19) and A1 (da4bfb1a) stay
byte-unchanged; where they differ, A2 wins. Cause: pre-gate review r2 (Claude Opus 5.5 subagent) of A1:
**PASS_WITH_FINDINGS**, no P1; copy in `REVIEW_SAFETY_CONFIRM_r2_2026-12-05.md`. Usage: USAGE_UNKNOWN.

## Changes

1. **Run commit passed explicitly (r2 P2-1).** `analyze_confirm.py <runs> <out> <repo> <run_commit>`. Every run must
   carry `run_commit`; it must be an ancestor of HEAD; and `git diff --quiet <run_commit> HEAD -- motar_vnext
   aerial_gym` plus the preregistration, A1 and A2 must hold. So records and logs may be committed after the runs and the
   verdict stays reproducible. `run_commit` is the commit of this amendment (the HEAD the smoke, known-bad and A/B runs
   start from); no commit is made between the smoke and the end of the last A/B run (the runner itself requires a clean
   tree and HEAD = plan commit at start and end).
2. **Operating characteristics of the safety part (r2 P2-2).** Reviewer's Poisson simulation, ≈ 6 crashes and ≈ 6
   target collisions per OFF arm (DEV rates): P(S2 ∧ S3 ∧ S4 pass) = 0.31 at equal rates; 0.95 at DEV-like AB rates
   (0 crashes, 2 target collisions); 0.067 at +50 % on both; 0.052 with target collisions doubled only; 0.56 with crashes
   traded for target collisions (0, 6). The rule is therefore strongly conservative: at equal rates it fails about
   two times in three. A NOT_CONFIRMED caused by S2–S4 alone is weak evidence of harm; the record reports it with the
   event list and the defaults stay OFF (D-2026-12-05-2).
3. **Kernel-fault precedence (r2 P3-1).** A run whose kernel fault count rose is kernel-voided even if it also raised
   an exception; its cell may then be rerun as a pair (A1 item 4). A failed run without a kernel rise → INVALID.
4. **Unexpected folders (r2 P3-2)** in `runs/ab/` and unused `_rerun1` folders are listed in the analysis output; the
   record reports them (a breach of "no other runs" is stated as a deviation, the verdict uses only the defined pairs).
5. **Outcome codes outside the map (r2 P3-3)** (e.g. −1 from a truncated run) make the run invalid instead of crashing.
6. **Voided originals recorded (r2 P3-4)** in `pairing.<cell>.voided_original` when a rerun pair is used.
7. **Docstring and hashes (r2 P3-5).** The analysis docstring states the A1/A2 rule; the runner hash is checked against
   the A1 table value (72f321c6…), not only against the file.
8. **Scheduler pinning enforced (r2 P3-6):** `sched.sh` refuses to start if its CPU affinity includes core 4 or 5.
9. **GPU gate race (r1/r2 P3-7), documented, not changed:** a new runner may not yet show in `nvidia-smi` during the
   15 s after its launch, so the per-launch count can briefly undercount; bounded by the 3-own-runner cap
   (≤ 4 compute processes with the remote-desktop one).

## Files (full sha256; `~/motar_tmp/vnext_safety_confirm_20261205/scripts/`)

| file | sha256 |
|---|---|
| sf_runner.py | 72f321c6fe6bfe79c5e3f0b86bfcfb35066ad1e73176da5eb9af713f7cbf2c4e |
| make_plan_sf.py | 023189cdf2df200e1a1e8584821c7371273e771d1ff4c8da259ddfb9645634f5 |
| run_job_sf.sh | a2ac56fbba86cd0c253b3ca123cd4a5b0dd40706966f3ac8c8bca254a85f4206 |
| sched.sh | e5c66c1613ed0767790619f9035f89e20988acf0a1bf5bc2abd6cba717cdad3a |
| analyze_confirm.py | 687ff5237d93abbc30cc3f76608b358762f642166ed1f870b26b19e292b6ab52 |
| gate_known_bad.py | 152856b728da8cc20b960bb7ec9da7f2cbb2c85c2c714d6fce8dec3f5b6e4a2f |
| mock_check.py | 4a94974cb0bc01cf610fd26a29469f392e613a72d02f9657f4775e9ffd1b7959 |
| analyze_confirm_r1.py (the A1 version, kept) | eceec72386d8e943856ed65eac59167e4fb541c675d5272e036fb3a82b77cde9 |

Checks before any run: `--selftest` OK; `mock_check.py` 13 of 13 scenarios as expected (A1's 12 plus a truncated run
with outcome −1 → INVALID).
