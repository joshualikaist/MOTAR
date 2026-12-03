# Review r1: NMF collision criterion A3 (checker, tests, amendment text)

- Reviewer: fresh-context, read-only independent reviewer, Claude Opus 5.5 (claude-opus-5-5), 2026-12-03.
- Scope: the uncommitted files in `MOTAR-vnext` (branch `vnext/dev`, HEAD `c126567e`):
  `tools/vnext_nmf_collision_gate.py`, `tests/test_vnext_nmf_collision_gate.py` and
  `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.md`.
- Method: I read the checker, the tests, the A3 text, the frozen analyzer, `evaluate.py`, WM-0 `episodes.py` and
  `sensing.py`, the r4 runner (`phase2_full_dev.py`, `runner_common.py`) and `tools/vnext_nmf_eval.py`. I ran the
  test file, counted the WM-0 base rate on my own, and ran synthetic reproductions in a scratch directory. All CPU work
  ran on cores 12 and 14 with `nice -n 10`, `CUDA_VISIBLE_DEVICES=` and `PYTHONNOUSERSITE=1`. No GPU, training or
  evaluation was run, and no repository file was changed.

## Verdict: FAIL

The core logic is right. Collisions are counted exactly from the records, M2 is counted on LOST scenes only (matching
the analyzer), the hyb-only gate works, the final verdict is analyzer AND gate, and the checker refuses malformed
records. All 22 tests pass and none is vacuous.

The verdict is FAIL because of one P1: the checker does not tie the analyzer summary to the records it gates. A
summary from another run on the same seeds is accepted, and the result is a `final_verdict` of `SUPPORTED`, with exit
code 0, for records whose own analyzer verdict is `NOT_SUPPORTED`. The A3 text (§5) presents the summary cross-checks
as a safeguard, but they do not catch this. A second, P2, problem: the machine-readable file that A3 names as its
binding does not exist. Both fixes are small. Fix them, then run review r2.

## Findings

### P1-1: the summary is not bound to the records, so a wrong final verdict can be issued

- **Where:** `tools/vnext_nmf_collision_gate.py:130-168` (`check_summary`) and `:189-190`.
- **What the checker compares:** only `n_scenes`, `errors`, the internal consistency of `claim.parts`/`claim.verdict`,
  and the collision means and counts (`M1_coll`, `M2_coll`).
- **Why that does not identify the run:**
  - `m2_status` comes from the scene alone (`evaluate.py:203-204`, `E.m2_preloss(sc)`), so the M2 counts are the same
    for every run on the test_ho seeds.
  - With the collision-free outcome the criterion expects, every collision mean is 0.
  - So any summary from the same seed set passes every cross-check: a stale one, one from a different training run,
    or one whose path was mixed up.
- **Reproduction** (scratch, real frozen analyzer, the test file's synthetic `records()`):
  - Run X, `records(hyb_better=False)`: the analyzer says `NOT_SUPPORTED`.
  - Run Y, `records(hyb_better=True)`: the analyzer says `SUPPORTED`.
  - `gate --records X.jsonl --summary Y_S.json` returns exit 0 with
    `{"collision_gate": "PASS", "analyzer_claim_verdict": "SUPPORTED", "final_verdict": "SUPPORTED"}`.
- **Fix:** add a check that depends on the run.
  - Cheapest: recompute every `means[arm][k]` for `M1_rmst` and `M2_rmst` (plain floats from the records, standard
    library only) and compare each with a tolerance. The analyzer computes these with `np.mean`, so allow about 1e-9
    relative.
  - Stronger: also recompute `OL_m2_nll` for `hyb`, `A` and `C`, the per-scene `-mean(logp)` averaged.
  - Then add a negative test (records X with summary Y is refused) and keep the existing positive controls.
  - Rerunning the analyzer inside the gate is a possible alternative. It is weaker because the bootstrap depends on
    the numpy version (see the camera-only study memory), so comparing the means is the better fix.
  - Separately, the gate cannot see whether `--analyzer` is the file that actually produced the summary; the hash pin
    only proves that the frozen file exists. Say so in A3 §5.

### P2-1: the binding JSON named by A3 does not exist

- **Where:** A3 text, lines 8 and 157: "Machine-readable form and SHA-256 bindings:
  `NMF_COLLISION_CRITERION_A3_2026-12-03.json`" and "the JSON binds them by hash".
- **What I found:** `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/` has no such file, and `git status` shows
  only the three files under review.
- **Related claims I could not check:** §5 says "the counts and the run are in the JSON record and the WORKLOG", but
  there is no WORKLOG entry yet. The SHA-256 bindings of the checker, the test file, the analyzer, README PLAN, A1, A2
  and `RUN_PLAN_r1.json` also could not be checked.
- **Why it matters:** "fixed before any phase-2 output exists" holds only once A3, its JSON and the checker are
  committed before phase-2 execute (AGENTS.md: preregistrations and amendments are committed before execution). As of
  now nothing is committed.
- **Fix:** write the JSON with sha256 of the checker, the tests, the A3 markdown, the frozen analyzer (`3107dc08…`),
  `evaluate.py`, `episodes.py`, `sensing.py`, the r4 runner freeze, A1, A2 and `RUN_PLAN_r1`. Commit it together with
  the checker, the tests and a WORKLOG entry before any phase-2 execute.

### P2-2: A3 does not record the agent-cell FREE rule or how "observed free" is meant

- **Where:** A3 lines 17-19 ("cells it has itself observed free") and line 23 ("expected by construction").
- **What the code does:** `sensing.observe` (WM-0 `sensing.py:122`) sets the vehicle's own cell to FREE every frame,
  whatever the ground truth says. So after a corner-clip frame inside an occupied cell, that cell becomes FREE in the
  own map. Later straight-line moves may then pass through it, and a single clip can turn into more collisions.
- **Effect on the gate:** none (collisions are still counted). It is a factual gap in the "by construction" reasoning
  and in the §3 mechanism paragraph. The amendment should state it, still marked as a code reading that has not been
  replayed.

### P3-1: malformed input can crash the checker instead of refusing

- **Where:** `vnext_nmf_collision_gate.py:107-123` and `:130-131`. `evaluate()` assumes each record and the summary is
  a dict; only `Refusal`, `OSError` and `ValueError` are caught (`:275`).
- **Reproduction:**
  - A record line `[1,2]` gives an `AttributeError` traceback with exit 1 and no output file.
  - A summary file containing `[]` does the same.
  - An `--out` in a directory that does not exist raises a second, uncaught error on the refusal path (`:278`).
- **Severity:** these fail safe (no verdict is issued), but they do not produce the documented `REFUSED`/exit 2.
- **Fix:** add type checks for `dict` and refuse on `TypeError`/`AttributeError`.

### P3-2: A3 §5 says an incomplete reported arm causes no refusal, but in practice it does

- **Where:** A3 line 114 ("An incomplete arm that is only reported is written as `NOT_RECORDED`; it causes no
  refusal"), checker `:121-123`.
- **What happens:** the evaluator leaves an arm entry out only when that arm raises an exception, and then it fills
  `errors` (`evaluate.py:217-219`). `check_scope` refuses any record with errors. So for real records, an incomplete
  reported arm always leads to a refusal. Only the synthetic test, which deletes an entry without setting an error,
  reaches the `NOT_RECORDED` path.
- **Severity:** the behaviour errs on the conservative side and matches the runner's `check_eval`. Only the text should
  change.

### P3-3: the output does not carry the run label

- **Where:** checker `:191-196`.
- **What is missing:** the gate JSON prints `final_verdict: "SUPPORTED"` but has no field for the DEV label that A1
  sets, or for the "not judgment evidence" scope that PREPARATION §5 requires.
- **Fix:** add a `run_label` argument (required, or fixed to `DEV`) and a `scope` note, so the JSON cannot be quoted
  without its label.

### P3-4: minor robustness gaps

- **Float seeds:** a seed written as `400000.0` passes the scope check, because Python treats it as equal to the
  integer and hashes it the same (shown in the scratch run). The real evaluator writes integer seeds, so this is
  cosmetic.
- **`--records` arguments:** they are not deduplicated by path. Passing the same file twice is refused as duplicate
  seeds, which is correct.
- **Interpreter in the integration test:** it runs the analyzer with `sys.executable`. Under an interpreter without
  numpy it fails instead of skipping. It is fine under the `aerialgym` environment.

## Criterion checks

| # | Requirement | Result |
| --- | --- | --- |
| 1 | hyb total collisions = 0 over test_ho 400000..400299, M1 + M2(LOST); hyb > 0 gives NOT_SUPPORTED; other arms reported only; final = analyzer AND gate | PASS (`tally` :72-104, `evaluate` :171-196). The seed set is exact, the split is checked, duplicates are refused, every LOST scene needs a hyb M2 entry |
| 1a | Final verdict cannot be wrong | FAIL, see P1-1 (a summary from another run is accepted) |
| 2 | Frozen analyzer unchanged, sha `3107dc08…` | PASS. The sha256 of the frozen file and of the repair `source/tools/` copy both match. The checker pins it (`:29`, `:270`) |
| 2a | Matches the analyzer schema and its M2-on-LOST rule | PASS. `scene_endpoints` (analyzer :24-31) uses `m1[arm]` on every scene and `m2[arm]` only when `m2_status=="LOST"`. `means[arm][k] = [mean or None, n]` (:93) matches `check_summary`, including `None` when n = 0. `claim.parts` has exactly the four keys (:108-112). NaN contrasts are written as `NaN`, which `json.load` reads; the real summary in my reproduction contains NaN and the gate handled it |
| 3 | Producer facts in A3 §1 | PASS with P2-2. `choose_view` takes a 1.5 m move only if `segment_reachable` (0.1 m spacing, `int(1.5/0.1)+1` = 16 points) finds every sample in the motion map (`episodes.py:100-116`). `LearnedArm.motion_free = own == FREE` (`evaluate.py:92-93`). `Wm0Arm` delegates to `ArmState.motion_free` (`episodes.py:184-185`), which uses `~sc.occ` only for `known`. NMF arms = opt, A, vi, orc_gen and the six learned arms, without `known` (`evaluate.py:24-26`). `Agent.act` adds 1 per 0.25 s frame whose end cell is GT-occupied (`episodes.py:83-97`); 1.5 m/s × 0.25 s = 0.375 m per frame, as stated. The runner uses `WM0_ROOT=wm0_v2` (`runner_common.py:39`); `episodes.py` and `sensing.py` are identical in `wm0` and `wm0_v2`. The arms supply the line-of-sight occupancy as well as the belief (`orc_gen` uses GT occupancy for that), so "only supplies the belief" is slightly narrow (P3 wording) |
| 4 | Non-vacuous tests | PASS. 22/22 OK (`python -B -m unittest discover -s tests -p test_vnext_nmf_collision_gate.py -v`, about 2.2 s). Zero collisions gives PASS with hyb m1_episodes = 300 and m2_episodes = 200 asserted. One collision in M1 or M2 gives NOT_SUPPORTED. Each refusal has a positive control. The real-analyzer integration covers both outcomes. Missing: a summary-from-another-run negative test (P1-1) and a non-dict-input refusal test (P3-1) |
| 5 | Base rate | PASS. My own count over `wm0/out/*.jsonl`: 10 files, 1,836 records, 9,561 M1 and 9,005 M2(LOST) arm-episodes, 3 collision frames: `wm0_main` seed 55 `known` M1 1, `wm0_main` seed 55 `orc_gen` M2 1, `wm0a_eth` seed 55 `orc_gen` M1 1. There are 0 M2 entries on non-LOST scenes and 0 entries without a collisions field (11 old records have `m2_status` None and no M2). This matches the A3 tables and `WM0_COLLISION_BASERATE.json` (per-file sha256 checked against the current files; totals 1,836 / 3 equal). Arms present: A, iso, known, online_loc, opt, orc_exact, orc_gen, orc_glob, orc_loc, pess, vi; no `hyb`, as A3 says. "Cause UNEXPLAINED (not tested)" is labelled honestly; the corner-clipping reading agrees with the code |
| 6 | Fixed before any phase-2 output | PASS on the files that exist, conditional on commit (P2-1). The r4 root has 12 files, all dated 2026-12-03 13:18 (BUDGET, STATUS_prepare, data ×2, checks ×2, kernel ×2, logs ×4), with no ckpt or eval. `hybrid_nmf/out/eval_test_ho.jsonl` and `eval_test_id.jsonl` are 0 bytes (sha `e3b0c442…`). The only test_ho output is `out/smoke/eval_smoke.jsonl` (2026-12-02 16:39); I did not read its contents. The A3 markdown is dated 13:29 and the checker 13:27 |
| R | AGENTS.md rules | No preregistration was edited (PREPARATION §5 is unchanged; A3 is a new dated file). The wording is limited ("regression and safety sanity check", "not a research result", the DEV label is kept). §2 cites a user decision relayed through the root session; I could not check it from the files. D-2026-11-30-4 does say "Any obstacle collision is CRASH". A3's absolute hyb = 0 is stricter than D-2026-12-02-7's "collisions unchanged", and A3 §2 says so openly. Still missing: the WORKLOG entry, the binding JSON (P2-1), and an EXPERIMENTS.md mention of the new A3 record if the index test covers this folder (I did not test this) |

## What I did not check

- The full PUBLIC_CPU suite with this test file: NOT_TESTED.
- Whether the seed-55 collisions come from corner clipping: NOT_TESTED (that would need a replay).
- The user decision relayed in A3 §2: not verifiable from the files.

## Required before r2

1. P1-1: bind the summary to the records (recompute the RMST means, and ideally the OL NLL means), and add the
   negative test with a positive control.
2. P2-1: create and bind the A3 JSON, and commit it with the checker, the tests and a WORKLOG entry before phase-2
   execute.
3. P2-2: describe the own-cell FREE rule in A3 §1 and §3.
4. P3s: optional but recommended (type-check refusals, text for the `NOT_RECORDED` path, run label in the output).
