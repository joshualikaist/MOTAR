# Prospective M1 factorial analyzer independent review, r1

Date: 2026-12-02. Verdict: **CHANGES_REQUESTED — one P2, no P1**. This is a read-only analyzer audit, not a factorial study, sampler-readiness assessment, TM-v2 adoption or development-value GO.

Reviewer: `/root/factorial_analysis_review`, fresh-context Codex subagent. Model configuration inherited from root; the exact runtime model/version identifier is not exposed to this reviewer. No alternative model identity is asserted.

## Audited snapshot and authority

Worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, HEAD `134b7f6029abf099d5a78ed65d2f76d644658328`.

- `tools/vnext_wm0_factorial_analyse.py`: SHA-256 `6b75a6724b221d85e031f13bb898dd104fe145e84d2673081e8cb66c959c82be`.
- `tests/test_vnext_wm0_factorial_analysis.py`: SHA-256 `ef91be6c37e798596af99bfadbf3685e935982a77ea7128db514ffaa3cf063c5`.

These exact hashes matched before and after review. The current dirty source was reviewed, rather than the older six-test preparation record. Criteria: approved external `PLAN_target_motion_and_M1_v2.md` section 2 and root's specified analyzer acceptance criteria. Read latest handoff, worktree AGENTS.md, latest WORKLOG, Beads prime/ready/in-progress and root helper status. Root usage state: last explicit user report 100% remaining in a confirmed new quota window, observed 2026-12-02T03:31:41.653412+00:00; not live telemetry or a wall deadline.

## P2-1 — provenance hashes can bind bytes other than those analysed

Location: analyzer lines 161–165, `main()`.

The CLI reads and parses the raw and plan files, completes analysis, and only then reopens those paths for their hashes. A producer appending/replacing raw data or a plan revision during bootstrap can therefore produce an apparently bound result whose hash identifies different input bytes. Exclusive output creation does not prevent this mismatch.

A deterministic external probe changes only our synthetic raw path after parsing and before `analyse()` returns. The report says opt/A0 RMST mean **42 s**, but its `raw_sha256` identifies the final all-censored file, for which the mean is **90 s**. Original analysed raw hash: `08bfadb1831ca601e69ec63e500d1fd2d77556bed5219676472d0eac7b2392f9`; reported/final raw hash: `2e294d490a3074374d99c9e84e1da45372d8bb1ded531a57dadde61c9f3929a7`. This is a controlled interleaving of normal read/mutate operations, not a repository/source mutation.

Fix: capture raw and plan bytes once, compute hashes from those captured buffers and parse those same buffers. If concurrent path changes are forbidden by contract, additionally compare before output and fail closed on a changed path. Add a mutation-during-analysis regression alongside the existing successful CLI/hash and no-overwrite controls. Capture analysis-source identity before executing the analysis as well if source freeze is not externally guaranteed.

## Verified behavior

- Both baselines use all four paired arms. Start `((A1-A0)+(A3-A2))/2`, motion `((A2-A0)+(A3-A1))/2`, interaction `A3-A1-A2+A0` are correct.
- Bootstrap resamples whole scene rows. Relative effects resample the baseline denominator with the numerator; RMST benefit fractions negate and reverse interval endpoints correctly.
- Missing and error scenes remain visible, with `INCOMPLETE` instead of a selective full-study success claim. Duplicates, unexpected scene keys and mixed lineage fail closed.
- Undetected M1 must remain 90 s. Inclusive 60 s and 90 s detection boundaries are correct; a censored 90 s observation does not count as detected.
- Density/kind/cell strata and family separation are emitted. Missing pre-detection measurements retain n=0/null; paired metric counts disclose excluded scenes.
- Output uses exclusive creation and preserves prior result bytes when rerun is refused.
- Complete outputs are descriptive. No GO is issued without TM-v2/generalization; those remain explicitly NOT_TESTED.

Common replay origin and fixed-map oracle semantics are declared input contracts. The current row schema cannot independently prove the sensor/viewpoint origin of supplied scores or A3 implementation; those require producer provenance/source review. No claim about sampler readiness is made here.

## Validation

Current repository tests: **8 tests PASS**, unittest reported **0.189 s**. Command:

```text
ulimit -v 8388608
CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TMPDIR=<review>/tmp timeout -k 5s 120s taskset -c 10 nice -n 10 /home/fair/miniconda3/envs/aerialgym/bin/python -B -m unittest discover -s tests -p test_vnext_wm0_factorial_analysis.py -v
```

Independent external probe: valid positive control accepts **5 scenes**; duplicate, mixed-lineage and uncensored-negative controls reject. Detection-boundary positive controls exercise 60/60.01/90 detected and 90 censored. Hash-binding negative control exposes P2-1. Artifacts: `review_probe.py`, `probe_results.json`, and `race_*` synthetic fixtures/result in this review directory. The CLI was actually exercised; no simulator, GPU, training or checkpoint loading occurred. Both compute calls were subsecond under CPU10/nice10/8 GiB virtual memory/120 s caps. No long unit was started; kernel before/after was not recorded for these short checks. Full PUBLIC_CPU suite was not run in this scoped read-only review.

## Git Traceability

Branch: `vnext/dev`. Base/observed HEAD: `134b7f6029abf099d5a78ed65d2f76d644658328` (root helper session base `75f6caf731e3f8832f7395968739759eada8a648`). New Commit SHA: none; instructed read-only/no commit. Changed Files: no repository files by reviewer; external artifacts only under the assigned review directory. Tests: eight current tests and external probes as above. Working Tree before/after: existing modified `motar_vnext/moving_target.py`, `tests/test_vnext_wm0_factorial_analysis.py`, `tools/vnext_wm0_factorial_analyse.py`; existing untracked `tests/test_vnext_route_lookahead.py`. Remote Push: NO. Main Merge: NO. Raw/Checkpoint Integrity: existing raw and checkpoints untouched; only reviewer-owned synthetic inputs mutated for the controlled probe. No reviewer jobs remain running. Root retains WORKLOG/Beads integration responsibility under the read-only delegation.
