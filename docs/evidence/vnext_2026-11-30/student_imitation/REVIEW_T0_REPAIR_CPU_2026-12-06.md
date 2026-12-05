# Independent final CPU evidence review — 2026-12-06

Reviewer `/root/t0_repair_review`; model UNKNOWN; usage USAGE_UNKNOWN. Read-only actual log/classification/source audit for the approved DEV T0 repair, branch vnext/dev, base5427935dd0be62b5545e51704955021d9f2caa6a. Own audit writes only. No GPU, simulation, training, checkpoint load or production imports. Bounded stdlib audit ran core13/nice10, hidden CUDA, PYTHONNOUSERSITE1, one BLAS thread, VM1GiB, timeout60s/kill-after5s.

**Audit: PASS_WITH_LIMITS. Full PUBLIC_CPU remains FAIL.** No unresolved repair-attributable source failure was identified. The earlier narrow source/CPU and DEV-plan GO remains scoped to this repair unit; it is not global suite PASS, qualification or training admission. Launch still requires the clean committed intended source/plan and matching expected HEAD after records are complete.

## Observed results and classification

| Check | Actual result |
| --- | --- |
| Full PUBLIC_CPU | 5,274 tests,33 failures,13 errors,48 skipped,10 expected failures; 11 profile exclusions; FAIL |
| Frozen selected-failure baseline | 46 tests,31 failures,13 errors,1 skipped; FAIL; includes a passing teacher-identity positive control |
| Final relevant rerun R2 | 53 tests PASS: T0 regression, student-driver helpers, canonical docs, experiment index and branch policy |
| Relevant rerun R1 | 41 tests,2 import errors: missing PYTHONPATH; preserved FAIL |
| Full CPU host observations | Four full kernel snapshots, specified fault count0 throughout |

Independently parsed all46 current negative events and all44 frozen negative events. The44 frozen events cover43 distinct currently failing test IDs (one test has a subtest plus parent error). For40 event pairs, the decisive exception/assertion line matches after source-root and temporary-path normalization. Four additional event pairs have the same FileNotFoundError and the same missing historical-artifact suffix; their absolute artifact roots differ because the identical code resolves a sibling aerial_gym_simulator directory relative to different checkout parents. Thus these are matching negative controls with an explicit location limitation, not a claim of identical environments.

Independently checked all27 repository Python files named by the current failure tracebacks: each current byte sequence matches git base5427935d, the frozen pin033f5aa6 file, and the classification's SHA. This corroborates the source-scope separation. It does not prove every transitive dependency, fixture, environment or full-suite shared-state interaction identical. The frozen execution selected the current failing IDs, rather than rerunning all5,274 tests.

Two current failing IDs do not have an executed matching negative in that selected baseline:

- Experiment-index Read-first/Lineage: root introduced a bookkeeping failure by linking the new plan before staging its file. The full log explicitly names PLAN_T0_REPAIR_2026-12-06.md as untracked. The baseline index test passes. Named staging corrected it and the final53-test run includes the index suite PASS. Preserve the original full FAIL; do not classify this as pre-existing.
- Ref5in D1 continuation: current failure explicitly reports the missing historical P1c checkpoint. The frozen baseline SKIPs because its untracked run/evidence directory is absent; this is not an executed failure reproduction. Independently read the earlier public_cpu_r1/suite.log and confirmed the same test failed there for the same missing P1c checkpoint. The unresolved artifact issue belongs to motar-5la.38, whose captured Beads record already records global-suite artifact/environment blockers. Do not promote this SKIP to matching FAIL or claim all current negatives reproduced.

The new T0 and student-driver helper tests appear in neither the full failure list nor its trace source paths. Their direct independent controls were already reviewed; final53 PASS provides the relevant in-process regression/docs/index check after bookkeeping resolution. It does not erase the full-suite failure.

## Execution and integrity limits

EXECUTION_COMMANDS.json explicitly labels its command/environment/cap records as post-hoc transcription from root's actual exec calls, not an automatic contemporaneous receipt. The commands are consistent with the scripts and logs: full PUBLIC_CPU under24,000,000KiB/timeout2400-k10/nice10/hiddenCUDA, baseline selected execution under24,000,000KiB/timeout300-k5, and final53 under12,000,000KiB/timeout180-k5 with explicit worktree PYTHONPATH. A recorded affinity adjustment changed the ordinary full-suite process from core12 to12-15. Cores4/5 remained excluded; no speed/latency comparison is claimed. These command records are useful provenance with their stated transcription limitation.

The full log reports elapsed1776.550s, not a quota observation. Four full kernel journals before/mid/after/final independently recount0 specified faults, and their hashes are bound. Logs, classification, baseline result/runner, affinity adjustment, Beads snapshot, execution-command transcription and root CPU summary are bound in CPU_FINAL_BINDINGS.json. The root summary's full FAIL, explicit bookkeeping/native-D1 exceptions and selected-baseline limitation agree with the inspected evidence.

Reviewer parser's first count assertion stopped because two unittest negative headers include descriptive lines before their separator. The external reader was corrected to parse the header independently of that formatting; its bounded rerun completed. This was a reviewer log-reader issue, not a new production/test failure. The script is preserved as cpu_final_audit.py.

No global fixture restoration, assertion weakening or broad skip was made by this reviewer. Source/plan hashes reviewed previously remain the governing prelaunch bindings; no source changes are requested by this CPU evidence audit.

## Git Traceability

Branch vnext/dev; base5427935dd0be62b5545e51704955021d9f2caa6a; reviewer new commit NONE; reviewer repository changes NONE. Root-owned approved source/tests/docs are staged or being finalized for their local commit. Tests and limits above. Remote Push NO; Main Merge NO; old raw/checkpoint files not written or loaded by reviewer. Global PUBLIC_CPU blockers remain open under motar-5la.38.

## Final docstring binding update

After this audit, the regression module header was corrected from 'no simulator or CUDA' to 'no Isaac Gym or CUDA', accurately reflecting that direct entry-point tests run the lightweight CPU Bench simulator. Independently confirmed that replacing this one docstring phrase reproduces the exact prior FINAL_RECEIPT test-file SHA; executable test logic is unchanged. CPU_FINAL_BINDINGS.json binds the current test file and records the prior hash explicitly. The old receipt remains a truthful binding of the originally executed bytes, rather than being rewritten. Root plans one final relevant53 rerun after staging the complete CPU record/review; this reviewer does not claim that future run PASS before it occurs.
