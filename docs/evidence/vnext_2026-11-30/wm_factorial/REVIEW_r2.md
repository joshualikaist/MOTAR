# Prospective M1 factorial analyzer independent review, r2

Date: 2026-12-02. Verdict: **PASS within analyzer-review scope; no open P1/P2**. R1 P2-1 is repaired and independently rechecked. No factorial study, sampler readiness, TM-v2 adoption, development-value GO, or full-suite result is implied.

Reviewer: `/root/factorial_analysis_review`, fresh-context Codex subagent continuing its own r1 review. Model configuration inherited from root; exact runtime model/version identifier is not exposed. This report does not assert another model identity.

## Exact reviewed snapshot

Worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, HEAD `134b7f6029abf099d5a78ed65d2f76d644658328`. Reviewed current dirty bytes under root's two-file freeze:

- `tools/vnext_wm0_factorial_analyse.py`: SHA-256 `4360af8f73dafcb817e2931ac5024e3c76692d058d56e3a7d95179dea265e95a`.
- `tests/test_vnext_wm0_factorial_analysis.py`: SHA-256 `20196eb7634967211cb257990235838c5ae67184784f28b009c9685f07967204`.

Both hashes matched before and after this re-review. Approved plan/criteria and r1 scope remain unchanged. Helper status still holds the explicit user 100% quota report observed 2026-12-02T03:31:41.653412+00:00 as LAST_OBSERVED_NOT_LIVE, with no wall deadline. No current quota measurement is invented.

## Repair assessment

`main()` now captures raw and plan bytes, computes their hashes from those same buffers and parses those buffers. The result therefore binds precisely the bytes used by analysis. Analysis source hash is captured before the analysis call under the externally guaranteed source freeze. A final path-content check rejects raw or plan changes before the exclusive output is opened.

Independent synthetic probe `review_probe_r2.py` exercises actual CLI `main()` with a controlled mutation after analysis:

| Control | Observed outcome |
|---|---|
| Unchanged valid raw and plan | Accepted, COMPLETE_DESCRIPTIVE, n=3, A0 mean42 s; both input hashes match |
| Replace raw with all-censored data after parsing | ValueError `input changed during analysis`; no output created |
| Change plan bootstrap count after parsing | Same ValueError; no output created |

The positive control prevents a vacuous always-reject result. Probe details are machine-readable in `probe_results_r2.json`. Only reviewer-owned synthetic files were mutated. R1's failing synthetic artifacts remain preserved.

The current focused suite reports **9 tests PASS, 0.206 s**. The added raw/plan mutation test retains the successful CLI/hash control and prior-output preservation control. Existing paired effects, ratio denominator, censoring, inclusion, missing-score and fail-closed tests remain passing. R1's statistical findings stand: formulas and paired numerator/denominator bootstrap are correct; incomplete results remain visible; no development-value GO is issued.

Common replay origin and fixed-map oracle semantics remain producer contracts requiring producer source/provenance review. Their sampler implementation/readiness was intentionally outside this review.

## Execution and traceability

Both rechecks used CPU10, nice10, 8 GiB virtual-memory cap, timeout120 s with 5 s kill grace, hidden CUDA, PYTHONNOUSERSITE=1, bytecode disabled and numerical-library thread counts1. They were subsecond CPU checks. No long unit was started; kernel before/after was not recorded for these short checks. No GPU, simulator, training, checkpoint load or full PUBLIC_CPU suite was run.

**Git Traceability:** Branch `vnext/dev`; Base/observed HEAD `134b7f6029abf099d5a78ed65d2f76d644658328` (root session helper base `75f6caf731e3f8832f7395968739759eada8a648`); New Commit SHA none, per read-only/no-commit instruction; Changed Files no repository files by reviewer, external r2 artifacts only in this assigned directory; Tests nine focused tests and independent three-case probe as above; Working Tree before/after existing modified `motar_vnext/moving_target.py`, `tests/test_vnext_wm0_factorial_analysis.py`, `tools/vnext_wm0_factorial_analyse.py`, and existing untracked `tests/test_vnext_route_lookahead.py`; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity existing raw/checkpoints untouched. No reviewer jobs remain running. Root retains WORKLOG/Beads integration responsibility.
