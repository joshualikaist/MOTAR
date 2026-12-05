# T0 confirmation repair: completed paired DEV — 2026-12-06

**Result audit PASS_WITH_LIMITS**, independently recomputed and reviewed. The structural T0 latch bug is repaired and real
T0 SUCCESS is now observed. Its closed-loop success remains poor. This is DEV, not teacher qualification, D2
reselection, sensor sufficiency, a student remedy or training admission. Read the companion machine-readable JSON.

User “고쳐” approved this narrow unit. Base5427935d; implementation/CPU/plan4b04e4d6; launch amendment and measured
source94421acc. Plans: [original](PLAN_T0_REPAIR_2026-12-06.md), [A1](PLAN_T0_REPAIR_A1_2026-12-06.md).
Source/CPU/plan/A1 reviews are recorded alongside this result. All source/plan commits preceded measurement.

## Fixed paired cohort and results

Seeds7201/7202,128 environments per density,600×0.1s, R6 teacher F fixes ON. Both arms have the exact same gid,
scene and route-failure cohort. At205 bars, the same one ROUTE_FAIL is excluded from each arm; all other episodes
complete. No exclusions at20. No model/cohort selection, no training and no change to F, reward, target or outcome rules.

| Arm | Bars | SUCCESS | Wilson95% | CRASH / TARGET_COLLISION | Ever FINAL | Ever executed latch / total latch steps | Intervention / non-SCAN steps; / alive steps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T | 20 | 83/128 (64.84%) | 56.25–72.57% | 0 / 0 | 91 | 84 / 1190 | 4.99% / 4.54% |
| T | 205 | 58/127 (45.67%) | 37.26–54.33% | 0 / 1 | 93 | 65 / 1179 | 13.36% / 12.30% |
| T0 | 20 | 3/128 (2.34%) | 0.80–6.66% | 0 / 0 | 91 | 41 / 1300 | 7.39% / 6.94% |
| T0 | 205 | 1/127 (0.79%) | 0.14–4.33% | 0 / 1 | 85 | 17 / 573 | 14.16% / 13.24% |

T0 SAFE_MISS:4 at20 bars and0 at205; TIMEOUT:121 and125. T TIMEOUT:45 and68. No other outcome counts are nonzero.
Paired T0−T success differences are −62.50pp and −44.88pp; only-T success pairs80/57, only-T0 pairs0/0. These are
descriptive, with no preregistered efficacy or qualification verdict. Historical T0 zero-success records remain unchanged.

T0 target-GT labelled steps are exactly0 at both densities; measured-track steps42,983/35,236. Positive T GT steps
19,544/20,765. Privilege counters cover the full launch batch, including the excluded205-bar gid111's18 alive
labelled steps; exact valid-only privilege counts are NOT_RECORDED. Outcome/intervention denominators correctly
exclude that gid. The zero-GT check covers the whole batch and positive counts exceed the excluded18-step bound,
so the target-provenance control remains non-vacuous. CPU GT twins and actual filter-input tests separately support
correct target/covariance provenance; these flags alone are not a full dynamic taint proof.

## What this resolves and what remains unknown

The wrapper now separates tracking confirmation from actual GT use. Measured T0 can execute the private latch while
its F still receives measured target state/covariance. The default privileged T is bit-identical to frozen source in
512 fixed conditions and48 stateful calls (4,480 output comparisons). Both direct entry points forward configured GT
modes. Actor, student D state, controller and success rule are unchanged. Seven regression tests plus independent
positive/negative/GT-isolation controls detect both the old defect and the tempting GT-leaking repair.

On the new data, T0 reaches FINAL91/128 and85/127, but succeeds3/128 and1/127. Conditional success after ever FINAL
is3/91 and1/85; after ever executed latch3/41 and1/17. Thus search/FINAL entry is often achieved, while finishing is
rare. Aggregate latch steps are not continuous one-second hold. **Per-step hold/reset causes are NOT_RECORDED**;
these results do not identify whether distance entry/keep bands, relative speed, detection, clipping, visibility,
mode/latch continuity, tracking error or filter intervention broke the hold. Do not blame F alone or infer task
impossibility, necessary GT target state, or a student-memory defect from these aggregates. T0 still uses GT map and
teacher F fixes; success does not prove fully camera-only deployability.

Recommended next decision: motar-5la.44, an opt-in logging-only diagnostic of the actual hold predicates and measured
tracking errors before selecting any repair. Student-filter .42 and original host-receipt .43 remain separate; global
PUBLIC_CPU restoration .38 remains open. No next unit or training was started. The user reported20% remaining during
closeout; no new long work was begun after that observation.

## Execution, validation and preserved limitations

First launcher attempt **ABORTED_BEFORE_DRIVER** on Python3.8 Path.is_relative_to incompatibility: a root mistake
missed in static review. No preflight/eval or GPU measurement data. Original run_r1/log preserved. A1 executed the
corrected import guard's positive/negative controls on the actual Python3.8 interpreter, received independent review,
and was committed before the new exclusive run_r2. No measured result triggered this change or changed the cohort.

R2 preflight and both evals completed with internal host_valid=true; enclosing and internal kernel counts0→0. All
HEAD and clean-tree state matched at every stage boundary. The file-content manifest covers8,016 existing tracked
file paths out of8,019 committed paths; three broken historical results/source_manifest.json symlinks are omitted.
Their unavailable target bytes are NOT_RECORDED. Independent post-run link texts match committed symlink blobs (see companion JSON and review); no
executable source is omitted. The team observed the tracked source/docs/test freeze throughout the GPU job. Eval launcher wall times were340.65s (T) and340.49s (T0);
whole-GPU peak2,898MB, RSS peak below1.25GiB, available RAM minimum above16.82GiB, disk above6.07GB. These are resource
observations, not performance comparisons. RustDesk and TensorBoard6006 were retained. All owned evaluation processes
ended before analysis/record edits. Premeasurement analyzer184 checks PASS; independent result audit PASS_WITH_LIMITS (manifest/privilege-counter coverage and inherited CPU limitations disclosed).

Global PUBLIC_CPU is **FAIL** (5,274 tests,33 failures,13 errors). A selected frozen-source baseline reproduces43
failing IDs; one root index/staging error was resolved and the P1c checkpoint test skips in that frozen checkout
while its current missing-checkpoint failure matches prior evidence. No whole-suite PASS is claimed. Final relevant
53 tests PASS; all27 failure-trace Python files match base. See [CPU record](CPU_T0_REPAIR_2026-12-06.json) and
[CPU review](REVIEW_T0_REPAIR_CPU_2026-12-06.md), including preserved harness/preparation errors and scoped limits.
Original52 artifact/checkpoint hashes still match. No old raw, D2, preregistration, result or checkpoint was rewritten.

## Reproduction and traceability

Raw, launch receipts, ordered source manifest and per-env vectors:
`/home/fair/motar_tmp/vnext_t0_repair_20261206/run_r2/`. Aborted attempt: `run_r1/` and `GPU_UNIT.log` in the same parent.
Analysis: `analyze_r2.py`, `ANALYSIS_R2.json`; command `CUDA_VISIBLE_DEVICES='' python3 -B <parent>/analyze_r2.py`.
The script exclusively creates its output: inspect the existing bound output instead of overwriting it. Paths and
SHA-256 bindings, configs, identities, cohort checks and launch/resource receipts are in the companion result JSON.
Independent reviews use model UNKNOWN when provider identity is not exposed; no literal Opus attestation is claimed.

Git traceability: branch vnext/dev; base5427935d; implementation4b04e4d6; A1/measured source94421acc; final record commit
is the commit containing this file. Source paths: motar_vnext/imitation/teacher.py, motar_vnext/bench.py,
motar_vnext/bench_batched.py, tools/vnext_student_imitation.py, tests/test_vnext_t0_confirmation.py,
tests/test_vnext_student_driver.py. Records: WORKLOG.md, docs/EXPERIMENTS.md, docs/PROJECT_STATE.md,
docs/evidence/vnext_2026-11-30/LINEAGE_NOTES.md and the named student_imitation CPU/plan/review/result files.
Remote Push NO; Main Merge NO. Old raw/checkpoint52 hash bindings preserved; new raw remains external and hash-bound.
