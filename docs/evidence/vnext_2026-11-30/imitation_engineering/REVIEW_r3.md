# MOTAR vNext engineering review r3 — small final delta

2026-12-02. Reviewer `/root/engineering_review`, independent Codex worker. Session identifies GPT-6-based Codex; exact backend/model version is NOT_RECORDED (not exposed). Repository `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch vnext/dev, base/observed HEAD0b1eee1d855861bb34c1a0e5ecc26f252ca7864a plus authors' working edits.

**PASS_WITH_LIMITS for this small source delta; no new P1/P2 found.** This carries no performance qualification or research GO decision.

- `RingBuffer.save_shard` now resolves the final `.npz` filename and opens it exclusively with `xb`, passing the stream to NumPy. The same-path negative control confirms FileExistsError and byte preservation; the valid shard still round-trips exactly. Disk-budget and schema rejection controls remain included. No historical shard was edited.
- The DEV validation tool uses an explicit `--num-bars` default20 and passes it into BenchConfig. It resolves the output path and checks actual repository ancestry, and refuses an existing nonempty directory before collection. Loss summaries divide by the number of available first/last samples, correcting short-run summaries. This is CPU DEV tooling, not a dense-teacher qualification.
- Spec §23 now accurately distinguishes stored clipped labels/actual overrides from teacher API raw requests and F-hook metrics. It explicitly states per-sample raw-request/intervention receipts are not implemented. This limitation matches the inspected dataset schema; no implementation claim was inferred.

Targeted validation, from tests/, PYTHONPATH=.., CUDA_VISIBLE_DEVICES empty, PYTHONNOUSERSITE=1, OMP/OPENBLAS/MKL threads1, core21, nice10, virtual-memory cap16GiB, timeout60s with10s kill grace:

```text
python -B -m unittest test_vnext_imitation.TestDataset.test_shard_round_trip_budget_and_schema
Ran 1 test in 0.400s — OK
```

`git diff --check` passed. No repeated broad suite, GPU, training or qualification run was started. R1/r2 source/test conclusions retain their stated limits. Bench, pipeline, planner and dagger hashes below remain identical to r2.

Concurrency limit: current working status additionally contains Claude-owned `moving_target.py` edits and new `tests/test_vnext_route_lookahead.py`. These are outside r3 and were not reviewed or modified. This report does not assert that every current working file still matches r2, or validate any live cohort's source freeze. Qualification/snapshot provenance requires the root's separate exact-byte checks.

Usage is inherited root95% explicit user report, LAST_OBSERVED_NOT_LIVE, observed2026-12-02T02:13:00.469770+00:00. Current live usage is USAGE_UNKNOWN.

| Reviewed path | SHA-256 |
| --- | --- |
| `motar_vnext/imitation/dataset.py` | `098f7e508d543cdd134fa059c3bda98e805cfe97547066893ea1a21b44caa5b9` |
| `tools/vnext_bc_bench_validate.py` | `c64b524045b896f77c4940c06b2851effaee0106736831ed6d84ad9f01e5a157` |
| `tests/test_vnext_imitation.py` | `0b9efa6ef518e247ba1387d2037b49bc3b09e7d41031f41b30e7ba088163b119` |
| `docs/plans/vnext_design_spec_2026-11-30.md` | `4401c1c6acee564d867106cbf67c2fa6cd538eeb7e811b5142a368a89c3b081a` |
| `motar_vnext/bench.py` | `a4cb7aa637ac59adfaa16950419bf19a7a7f0193c7869584d8496b5678964541` |
| `motar_vnext/pipeline.py` | `d956e2e436207d7a25edd1b73e10d1fa68f5851adac10e99a3bcb98b4b2b1899` |
| `motar_vnext/planner_a.py` | `440dd03cff855dc7d4b694d8d0a5f1c8a064e3d8c01180618833cf271eca1f2b` |
| `motar_vnext/imitation/dagger.py` | `a40a5d2291ab8d590332174736c34bdf7d9904ea861428af498818583f04aa61` |

Git Traceability: Branch vnext/dev; Base SHA/observed HEAD0b1eee1d855861bb34c1a0e5ecc26f252ca7864a; New Commit SHA NONE; Changed Files only this external REVIEW_r3.md; Tests1 targeted PASS; Working Tree authors' dirty/new files preserved; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity no existing evidence/checkpoint edited. Earlier review reports/bindings were preserved.
