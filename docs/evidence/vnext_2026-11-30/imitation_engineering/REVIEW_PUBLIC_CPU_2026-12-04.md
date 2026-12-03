# PUBLIC_CPU failure audit and scoped CLI repair review

Reviewer: `/root/public_cpu_failure_audit`, fresh context; model UNKNOWN. Base `c445453c0a3811dce9e45bc1ad2e9d656e18e19a`; measured suite HEAD `e59b8e81eb0bef08daf92df8669b825c45d68568`. Read-only repository audit; no commit, GPU, SITL or scientific cohort.

## Verdict

The full PUBLIC_CPU result remains **FAIL**: 5157 tests in 1933.450 s, 27 failures, 9 errors, 39 skipped and 10 expected failures. Original receipts bind source freeze and kernel 0→0; audit recomputed suite-log SHA. The bounded checkpoint CLI correction is **PASS in its stated scope**. A full baseline or corrected fullsuite was not run, so neither receives a PASS.

## Actual failure causes

| Category | Failures | Errors | Evidence |
| --- | ---: | ---: | --- |
| Missing fixed historical Policy F/P1c checkpoints | 5 | 6 | Explicit missing-file traces; independent BOIA and S3a acceptance-path reproduction; includes BOIA secondary UnboundLocalError following missing checkpoint |
| Missing historical raw log/result directory | 1 | 2 | Fixed stopcap `off/205bars.log`, physical-target result directory and summary absent |
| Historical worktree/revision contracts | 4 | 0 | CAM-K1/CAM-S2 receipt absolute paths name MOTAR-camonly; S4R frozen command does too; CAM-S3 checks changed paths since335a1fa against historical allowlist |
| Missing unpublished local DOCX | 1 | 0 | Link target `paper/MOTAR_draft_2026-09-26.docx` absent; document deliberately local/untracked in test contract |
| Missing external PX4 source and logger alias | 12 | 1 | Representative faithful path returns missing `.../PX4-Autopilot/src/modules/logger/logger.cpp` before link factory, explaining links=[]; logger-stop separately rejects missing px4-logger alias |
| Checkpoint CLI child import | 3 | 0 | Identical old 3-test suite fails without PYTHONPATH and passes with repository PYTHONPATH; fixed below |
| Validation harness hard-limit conflict | 1 | 0 | Fullsuite outer hard RLIMIT_AS8GiB; existing bench child preexec sets16GiB. Small subprocess counterexample fails at8 and accepts16 |
| Total | 27 | 9 | Exact36-event census in CLASSIFICATION.json |

All **19 distinct repository source/test files appearing in failure tracebacks**, read from the measured suite HEAD using git, are byte-identical to base. This is not a historical baseline suite run and does not prove every shared-state interaction absent. CAM-S3's allowlist already has an inadmissible `.beads/config.yaml` change at base relative335a1fa; the new adapter is not required to trigger that refusal.

No recorded failing trace shows ENOSPC or MemoryError. Low free disk is real, but not a measured cause of these36 events. The single hard-limit conflict was introduced by the validation harness configuration; do not label every event preexisting. No actual memory exhaustion was reproduced.

## Adapter coverage and bounded controls

The full runner discovers all tests in one process, and selects all18 new adapter tests (none skips; none appears among the exhaustive failure/error list). Separately, an isolated adapter18→old handoff3 run passed all18 adapter tests and reproduced the same three import failures. Standalone old handoff3 also reproduced them without the adapter; supplying PYTHONPATH accepted all3. This refutes adapter execution being necessary for those failures.

S5 representative reproduction used only its fake session/MAVLink path; no PX4/Gazebo process was started. Captured failure is before `link_factory` due absent external logger.cpp, rather than a memory or disk error. The actual error is retained in `s5_capture.log`; its capture driver returning0 is not a S5 test PASS. Native negative reproduction exit1 values are expected failure observations, not passing test suites.

## Independent review of actual CLI repair

Reviewed only root's actual two-file diff: `tools/vnext_bc_check_ckpt.py` now derives repository ROOT from its own resolved file path and inserts it before torch/local imports; it does not mutate the environment. Existing handoff tests remove child PYTHONPATH and execute the CLI from a temporary external working directory. Checkpoint validation/model contents are unchanged; the tests exercise full acceptance, weights-to-full conversion and wrong schema/tampered weight/renamed-key rejection.

Fresh source-frozen **handoff3 → adapter18 → handoff3 =24 tests PASS, no failures/errors/skips**, with the child PYTHONPATH absent and child cwd external. Exact source/test SHA before/after match; complete kernel logs0→0. Reviewed diff and hashes are in REVIEW_RESULT.json and ROOT_CLI_REPAIR_REVIEWED.patch. CPU10/nice10, CUDA hidden, one thread,16GiB address-space cap and timeout-k5/180s; no scientific simulation/cohort or actual GPU. This ordering covers the diagnosed child-import failure and adapter interaction, not universal global-state independence.

## Required next scope

1. Preserve the original fullsuite FAIL. Locally commit the reviewed small CLI fix and this evidence; do not report a corrected global PASS.
2. Keep missing raw/checkpoints/external PX4 dependencies and obsolete worktree/allowlist/local-DOCX contracts as explicit follow-up issues. Do not fake artifacts, relax recorded experiment guards, or edit frozen preregistrations to satisfy tests.
3. A future whole-suite harness must allow the existing16GiB child hard-cap (or use a bounded external RSS watchdog) and bind child import roots. A capped targeted order-tools rerun is needed to claim its complete test PASS; the small limit counterexample establishes only the mechanism.
4. Rerun full PUBLIC_CPU only after the declared fixture/contract scope is addressed. No repeated full run is useful now merely to rediscover missing evidence.

Original artifacts and negative controls stay unchanged. Initial STATIC_AUDIT.json included an extra nonexistent prereg path and STATIC_AUDIT_r2.json observed root's later two-file repair; neither is used for the19-file git-HEAD proof. CLASSIFICATION.json binds the actual immutable measured HEAD. No raw/checkpoint/legacy receipt was modified.

Git Traceability: branch vnext/dev; base c445453c0a3811dce9e45bc1ad2e9d656e18e19a; new commit NONE (reviewer); changed repository files NONE by reviewer; tests recorded above; worktree has root's reviewed two-file repair; remote push NO; main merge NO; raw/checkpoint integrity PRESERVED.
