# Review r2: NMF collision criterion A3 (checker, tests, amendment text, binding JSON)

- Reviewer: fresh-context, read-only independent reviewer, Claude Opus 5.5 (claude-opus-5-5), 2026-12-03. I also wrote
  review r1, so r2 is not independent of r1's framing.
- Scope: the uncommitted files in `MOTAR-vnext` (`vnext/dev`, HEAD `c126567e`):
  - `tools/vnext_nmf_collision_gate.py`, sha `ae358a3c…`
  - `tests/test_vnext_nmf_collision_gate.py`, sha `73f84ad2…`
  - `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.md`
  - `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.json`
- CPU work was light (one analyzer run on synthetic data, one test file) on cores 12 and 14 with `nice -n 10`. No GPU,
  training or evaluation, and no repository writes.

## Verdict: PASS_WITH_LIMITS

The r1 findings are fixed. The P1 reproduction is now refused. What remains is two P3 limits that need only wording
(below). I found no way for a `hyb` collision to be hidden, and no valid evaluator output that would be refused.

## How the r1 findings were checked

| r1 finding | Status | Evidence |
| --- | --- | --- |
| P1-1: summary not bound to the records | FIXED | `endpoint_means` (`:137-149`) recomputes `M1_rmst`, `M2_rmst`, `OL_m1_nll` and `OL_m2_nll` for hyb, A and C the same way as analyzer `scene_endpoints` (:24-38). `check_summary` (`:193-211`) compares both n and the mean (relative 1e-9) and refuses on a mismatch. **The r1 reproduction rerun:** records X (analyzer NOT_SUPPORTED) with the real summary of run Y (SUPPORTED) now gives exit 2, `summary means[hyb][M1_rmst] 20.99 != 22.99 recomputed from the records`. **Positive control:** records X with their own real summary gives exit 0, final NOT_SUPPORTED. **Tolerance:** the analyzer uses `np.mean` (pairwise summation) and the checker uses `sum/len`. For a few hundred values of magnitude ≤ 90, the difference is about 1e-14 relative, far below 1e-9. The real-analyzer integration tests pass both ways. |
| P2-1: binding JSON missing | FIXED (commit pending) | The JSON exists. I recomputed all 15 listed sha256 values (13 external, including the analyzer `3107dc08…`, `evaluate.py`, `episodes.py`, `sensing.py`, RUN_PLAN r1, A1, A2, RUNNER_FROZEN_r4, BUDGET, the base-rate JSON and the two empty eval files; plus 2 repository files): all match the current bytes. `phase2_output_exists_at_fixing: false` agrees with what I see: the r4 root still has 12 files and none is newer than `STATUS_prepare.json`. As the requester notes, the WORKLOG entry and the commit come next. The criterion is fixed in Git only once they land, before phase-2 execute. |
| P2-2: own-cell FREE rule | FIXED | A3 §1 now describes `sensing.observe` setting `m[a_ij] = FREE`, and that one entry can extend into later collision frames. This matches `sensing.py:122`. |
| P3-1: crashes on malformed input | FIXED | Rerun: a non-object record line, a summary that is a list, a list-valued `m1`, and a missing output directory now all give exit 2 (`REFUSED`). The first three write a REFUSED file. For the missing directory the refusal is only printed, because no file can be written there. The broad exception catch at `:321` turns any unexpected error into a refusal, which is safe because no verdict is issued. |
| P3-2: NOT_RECORDED text | FIXED | A3 lines 120-122 now say that this path cannot occur with real evaluator records. |
| P3-3: run label | FIXED | `run_label` is in both the EVALUATED and the REFUSED output (`:36`, `:234`, `:322`). |
| P3-4: float seed, numpy skip, line-of-sight wording | FIXED | A seed of `400000.0` is now refused (`:115-116`). The integration class is skipped when numpy is missing (`:318-324`). §1 mentions the line-of-sight occupancy. |

Tests: 26 of 26 pass (`python -B -m unittest discover -s tests -p test_vnext_nmf_collision_gate.py`, 4.4 s).
- New negative tests: a summary from another run (unit and real-analyzer), malformed types, and a CLI malformed-input
  test.
- Each has a positive control: the clean and self-consistent cases are accepted, with non-zero episode counts asserted.

## Remaining findings

### P3-A: the claim itself is still taken on trust

- **What is verified:** whether the summary's means come from these records.
- **What is not:** whether `claim.parts`/`claim.verdict` were produced by the frozen analyzer from those means. The
  `--analyzer` hash pin shows only that the frozen file exists. It does not show that this file wrote the summary.
- **Reproduction:** I took the real summary of records X, rewrote `claim` to all-true/SUPPORTED, and left the means
  untouched. The gate accepted it: exit 0, final SUPPORTED.
- **Severity:** reaching this needs a hand-edited summary or a non-frozen analyzer, so it is outside an
  honest-operator threat model, and it does not affect the collision count. But A3 §5 does not state the limit.
- **Suggested change, any one of these:**
  1. State in §5 that `claim` is not recomputed, and that the hash pin does not prove the summary's provenance.
  2. Cheap partial check: require `claim.parts[k] == (summary.contrasts[k][2] < 0)`, and check
     `contrasts[k][0]` (the paired mean) and `contrasts[k][3]` (n) against the records, all with the standard library.
  3. Bind the analyzer run itself (command, input sha256, output sha256) in the phase-2 records.

### P3-B: A3 wording

- **"not re-implemented":** §5 line 100 says the frozen analyzer is "not edited or re-implemented". The checker now
  re-implements the analyzer's per-arm endpoint means, read-only, to bind the summary. Suggest "not edited; only its
  per-arm endpoint means are recomputed, for binding".
- **Run label:** `RUN_LABEL` is a fixed constant for DEV under A1. If this tool is ever reused for a judgment run, it
  will need a new amendment and a new label. This is acceptable here, but worth one sentence.

## Criterion re-check

| # | Requirement | Result |
| --- | --- | --- |
| 1 | hyb total = 0 over test_ho 400000..400299, M1 + M2(LOST); > 0 gives NOT_SUPPORTED; other arms reported only; final = analyzer AND gate | PASS. Unchanged from r1, retested. |
| 2 | Frozen analyzer unchanged and schema matched | PASS. The sha matches; the `[mean or None, n]` layout and NaN contrasts are handled. |
| 3 | Producer facts in A3 | PASS, including the own-cell rule and the line-of-sight wording. |
| 4 | Non-vacuous tests | PASS. 26 of 26; every negative test has a positive control. |
| 5 | Base rate | PASS. Unchanged from r1 (1,836 records, 9,561 / 9,005 arm-episodes, 3 frames, seed 55, oracle arms only). It now also sits in the binding JSON, whose base-rate file sha256 matches. |
| 6 | Fixed before phase-2 output | PASS on the current files (12 prepare files, empty eval files). Conditional on committing before phase-2 execute. |
| R | AGENTS.md | No preregistration edited; wording within limits; DEV label carried. Still needed: the WORKLOG entry, the commit, and, if the experiment-index test covers this folder, the EXPERIMENTS.md mention (NOT_TESTED by me). |

## Not tested

- The full PUBLIC_CPU suite, which is running concurrently.
- `tests/test_experiment_index.py` with the new A3 files.
