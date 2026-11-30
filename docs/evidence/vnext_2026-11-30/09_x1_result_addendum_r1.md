# 09 — X1 sealed result: addendum after results review r1 (2026-11-30)

- **Verdict: PASS_WITH_LIMITS.** Independent results review r1 (Claude Opus 5.5, fresh context, read-only; copy
  `REVIEW_x1_results_r1.md`) found the run executed as preregistered and every label correct. The X1 result is file 08
  **as corrected and limited here**; 08 itself stays unchanged (committed result record).
- **Machine-readable reading:** `x1_sealed_61001/reading_amendment2.json`, generated from the committed `summary.json` by
  `tools/x1_reading_amendment2.py` and tested by `tests/test_vnext_x1_reading.py`. It supersedes the runner's raw labels
  (`HANDLING_NOT_NEEDED`; `A_Mb_tau10_d4`, `A_Mb_tau10_d8`). Site and EVIDENCE text take X1 labels from this file.

## P1-1 — replaces the "safe setting" sentences of 08 and the WORKLOG entry of the same day
- With the 0.60 m free sphere of the R4/R5 filter and planner A (grid at `5a0aa4b`), 0.96 % of GT-occupied points
  within 1.0 m were presented as traversable, in 5 of 28 episodes (episode share up to 33.9 %; 21.9 % = 235/1,074 in
  the 0.25–0.60 m band).
- With a 0.20 m free sphere, 0 of 14,844 in 0 of 28 episodes (episode share up to 10.1 %), under E1 drift, on
  trajectories with >= 0.35 m clearance.
- X1 does not bound a collision probability, did not test flight closer than 0.35 m to a bar, and did not test filter v2
  (amendment 2 §7). The free-sphere radius for filter v2 is a design decision that cites these numbers and the open
  liveness question (a small sphere can block every start from a cold map); it is not an X1 result.

## P1-2 — caveat on the first Stage A recommendation
- Recommended pairs stay M-b at 78×58, then M-c at 78×58 (conservatism and cost only).
- **Caveat:** `A_Mb_tau10_d8` (and its τ = 20 s twin) are the only Stage A cells with configuration-space false-free
  points inside 1.0 m: 14 points in 2 ORBIT episodes, in the 0.6–1.0 m band. M-b at 156×117 and every M-a and M-c cell
  have 0 (M-c also 0 at 1.5 m). The primary label is unaffected; a choice of M-b at 78×58 for Isaac must carry this.

## P2 — limits
1. **Stage B.** NOT_INFORMATIVE (LOW_POWER), n_B = 17. B_NONE failed in every dev run (10 of 26 episodes pooled), so 0 of
   17 here is unlikely by chance at that rate (review: about 2.6 × 10⁻⁴, 0.013 at its lower bound). The jumps did act:
   B_NONE had false-free points on the 1.5 m disc (267 points, 4 episodes) and in configuration space at 1.0 m (73 points,
   3 episodes), where STALE and REPOSE had none. With the idealised detector STALE and REPOSE cannot fail by
   construction. The STALE − REPOSE_EST post-jump conservatism difference is +19.3 pp (about 39 % relative), over 29
   episodes, not the 17 of n_B.
2. **What produces the zero.** FWD_TURN episodes have no at-risk points, so only 16 of the 28 episodes could produce an
   event (bound 17.1 % over those 16). M-a protects 30.6 % of occupied points only because unknown is blocked;
   out-of-view recall after 5–10 s is 1–21 %. Conservatism in ORBIT episodes is 0.56–0.94. Episodes 3, 5, 15 and 23 had no
   bar within 1.0 m, which is why 28 of 32 enter the primary metric.
3. **Drift × 10.** 176 points in 3 of 28 episodes, all STRAFE. Amendment 2 §7's prewritten sentence ("cannot detect
   drift-caused false-free space even at ten times") is therefore wrong for this run and is not used: X1 does detect it
   at ten times the DECLARED drift, on lateral paths. E1's largest 10 s drift shift reached 0.309 m against the 0.30 m
   inflation.
4. **Unpinned import.** `motar_vnext/__init__.py` sha256 `01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b`,
   unchanged since `3df7ca4`.

## P3 — corrections
- M-c 156×117 conservatism is 0.441 (08 says 0.442).
- The launch omitted `--episode-s 30`; the default 30.0 applied and the sealed guard requires it.
- The INFO row of 08 means "no verdict"; its mean bound is 5.87 %. The control rows' mean bounds are 73.1 % and 4.73 %.
- Stage B's label in one literal form: `NOT_INFORMATIVE (LOW_POWER)`.
- Filter v2 (`00ec4c4`) was committed at 20:37, during the run; the run executed from the clone of `cdf970f`, so it had no
  effect.
- 08's "32 layouts" means 32 episodes, 28 with points inside 1.0 m.
