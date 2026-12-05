# Independent A1 launcher compatibility review — 2026-12-06

Reviewer `/root/t0_repair_review`; model UNKNOWN; usage USAGE_UNKNOWN. Scope: PLAN_T0_REPAIR_A1_2026-12-06.md, gpu_unit_r2.py and analyze_r2.py before measurement. Repository HEAD observed4b04e4d65d17e8ade3462bd7d9eb06a796bb55e6; amendment/records are being finalized for a new clean local commit. Own audit writes only, no GPU/production imports or evaluation.

**GO for A1's exact compatibility correction and reviewed DEV repeat, conditional on committing A1/review and launching from its clean expected full HEAD.** Original cohort and all earlier source/CPU limitations remain fixed. No training, qualification, D2 reselection or global PUBLIC_CPU PASS follows.

## Failure and review correction

I missed the Python3.8 Path.is_relative_to incompatibility in the earlier static review. That review did not establish the import guard's runtime compatibility. The actual r1 log contains its AttributeError and enclosing CalledProcessError at the import-location subprocess. The stages loop follows this guard in source. Original run_r1 contains only LAUNCH.json, SOURCE_BEFORE.json and TRACKED_MANIFEST.json, with no preflight log/PID/receipt, eval directory or stage kernel snapshots. ATTEMPT_R1_ABORT.json's log SHA matches the preserved actual log.

This supports ABORTED_BEFORE_DRIVER and no evaluation data created; it is not a teacher outcome, an observed clean stage host receipt or a completed GPU run. No r1 file was modified by this reviewer, and no old attempt was relabelled PASS.

## Exact changes and actual interpreter controls

Independently compared full script contents, not just diff summaries. gpu_unit_r2.py equals the original launcher with exactly two replacements: run_r1 -> run_r2 and the import guard's Python3.8-compatible resolved-path parent containment. analyze_r2.py equals the original analyzer with exactly two path replacements: run_r1 -> run_r2 and ANALYSIS.json -> ANALYSIS_R2.json. All cohort arguments, caps, source/kernel gates, exclusive creation, validation and analysis criteria are unchanged.

Extracted the guard string from the actual r2 launcher AST, then executed that exact string under `/home/fair/miniconda3/envs/aerialgym/bin/python`, actual Python3.8.20, with worktree cwd/PYTHONPATH. Both project modules motar_vnext and aerial_gym were accepted (rc0). Replacing only the requested module tuple with stdlib json produced the expected AssertionError (rc1), demonstrating rejection of an outside module without rejecting the valid project pair. Resolving both root and module origins also checks the actual path behind symlinks.

The reviewer control ran core13/nice10, CUDA hidden, PYTHONNOUSERSITE1, no-bytecode writes, one OMP/MKL/OpenBLAS thread, VM1GiB and timeout30s/kill-after5s; child controls have timeout20s. It imported only stdlib tools and located project specs. No Torch/CUDA module or driver/simulator was imported. AST parsing of both revised scripts passed under the actual Python3.8 interpreter. Full control code, exit codes and hashes are in A1_BINDINGS.json and a1_guard_review.py.

## Plan and continuation

A1 explicitly preserves aborted r1 artifacts, names new r2 script/output/log paths, requires its amendment and independent review committed before launch, and retains seeds7201/7202, both128-env densities, both T/T0 arms and600-step horizon. It fixes no teacher, filter, reward, outcome, observation, checkpoint or data-dependent selection. Its source-freeze/resource/receipt/pairing/provenance/finite gates and descriptive interpretation limits inherit the original plan. A failed repeat is preserved and stops the unit.

No new executable source finding is open within this exact A1 diff. Actual r2 preflight/evaluation/resource/kernel/source/provenance/completion results remain NOT_TESTED by this reviewer. The previously observed global PUBLIC_CPU FAIL, selected-baseline limitations and scoped CPU audit remain unchanged.

## Git Traceability

Branch vnext/dev; observed base for A1=4b04e4d65d17e8ade3462bd7d9eb06a796bb55e6; reviewer new commit NONE; reviewer repository changes NONE; actual Python3.8 guard positive/negative controls PASS. Root-owned amendment/docs are uncommitted at review time. Remote Push NO; Main Merge NO; original run/raw/checkpoint integrity preserved by reviewer (read only).
