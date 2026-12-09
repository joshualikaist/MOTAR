# N1 review r3 (diff-only): a7ac3e34, analysis reading for runs without a 120 s horizon

Reviewer: Claude Opus 5.5, 2026-12-09.

- **Method:** read-only `git --no-optional-locks` on the live worktree.
- **Not done:** no Python, no CUDA, and nothing written under /home/fair/workspaces.

## Verdict: GO

The fix is correct and cannot hide a full-length run's 120 s reading. The rest of `analyse()` and `markdown()` is
safe for the full run, including K24_120.

## Scope checks (git only)

- **The commit itself:** `a7ac3e34~1..a7ac3e34` touches only `tools/vnext_n1_analyse.py` (+3) and
  `tests/test_vnext_n1_analyse.py` (+13).
- **What lies between the port and the commit:** `815822f7..a7ac3e34` also contains d9e6a9f9 (the launch commit)
  and 11bfe6dc (search-reward docs and the front page). Neither touches an N1 code path.
- **Blob comparison** of the 9 N1 files: 815822f7 is byte-identical to scratch 2421d8a for every file.
  - `bench.py`, `bench_batched.py`, `vnext_success_replay.py`, `vnext_lab.py`, the N1 spec, `test_vnext_n1_eval.py`
    and `test_vnext_lab.py` are unchanged up to a7ac3e34.
  - The running GPU evaluation therefore executes exactly the code reviewed in r1/r2.

## 1. Is the fix correct?

- **Where the KeyError came from:** `success_by_T` has keys `horizons(eps)` = {T in 60/75/90/120 : T ≤ the arm's
  smallest horizon_s + 1e-3}. With 700 smoke steps that is {60} only, so `curve[120]` raised KeyError.
- **The new branch:** it records `NOT_EVALUATED_SHORT_EPISODES` with `gain_60_to_120` None and `speed` None, then
  skips the arm.
- **Why skipping the speed rule is correct:** that rule reads `by_T["120"]`, which would also be missing.
- **Markdown:** `pct(None)` prints "-", and the speed prints "None". No crash.
- **Other readings:** the retrain reading (T = 60), the comparisons, the prefix and the route pairing are untouched.
  The saved smoke analyses show them working: routes EQUAL, prefix EQUAL.
- **Test:** the new test checks both the label and that success-by-T has only {60}. Correct.

## 2. Can it mask a full-length run?

No.

- `horizon_s` = `record["steps"] * 0.1`, and every 120 s arm cell of the full run has `steps` = 1200
  (`arm_steps = round(120/0.1)`), so T = 120 is always present.
- The only ways to get fewer steps are `--smoke` (`smoke_steps`) or a code change. `--resume` refuses a changed
  smoke mode or smoke steps, so a run cannot mix lengths.
- A partial run (an aborted arm) still has 1200-step cells for every 120 s arm present, so it reads normally.

**Optional hardening (P3, no rerun needed):** issue `NOT_EVALUATED_SHORT_EPISODES` only when LAB_SUMMARY says
`smoke: true`, or when the arm's name length (120) exceeds its recorded horizon in a smoke. Raise otherwise. A
non-smoke 120 s arm without a T = 120 would then fail loudly instead of printing a label.

## 3. Other fragility in a full run (read through)

- **K24_120:**
  - `ARM_NAME` matches "K24" as the policy, so it is parsed as (K24, 120, no floor, no moving obstacles).
  - It gets its own length label. Its speed is None, because there is no `K24_120_F12` comparison.
  - It is in no SEARCH/CTRL, floor or moving comparison.
  - The route pairing compares it by prefix digest with the reference `CTRL_120` (the sorted first name). It uses
    the same scenes, because its bench overrides equal the other 120 s arms', so it is expected EQUAL.
  - Nothing in the analysis depends on the actor, so the k24 state needs no special case.
- **Markdown in the full run:**
  - The collision table takes each arm's max T.
  - The "Sighted by 120 s" column is "-" for 60 s arms and populated for 120 s arms (r2 KM fix).
  - The paired and moving tables iterate whatever `by_T` holds.
  - `search_speed` handles empty step sets (`or 0.0`).
  - JSON values are Python floats, bools, ints or None, so `allow_nan=False` will not trip.
- **Remaining theoretical KeyError/TypeError:** `curve[60]` is None only if every episode of an arm were
  route-excluded at 60 s. The probe found 0 route failures, and the cell would already have raised
  INVALID_EXCLUSIONS above 2 %. Not a practical risk.

No new findings beyond the optional P3 above.
