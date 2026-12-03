# Teacher search failures: why the teacher missed the target, and a GT-search upper bound (DEV)

This is a DEV analysis, not a qualification. It ran on the CPU only and follows the user's decision of 2026-12-03.
GT positions of the drone and the target are used for judgement and for one teacher-only arm; they never become a
student input. The rule was fixed before computing in [PLAN_SEARCH_FAILURE_2026-12-03.md](PLAN_SEARCH_FAILURE_2026-12-03.md).
The numbers are in the [machine record](SEARCH_FAILURE_2026-12-03.json), and the independent review is
[REVIEW_search_failure_r1_2026-12-03.md](REVIEW_search_failure_r1_2026-12-03.md) (Opus 5.5, PASS_WITH_LIMITS, no P1).

**Setup.** Current `vnext/dev` source, with `motar_vnext` byte-identical to the R3 search-fix commit cc184961. Episodes
use 20 bars and last 60 s; seeds 102–109 with 8 envs each give 64 episodes per arm. The seed-106 normal run reproduces
all 52 R3 trace fields byte for byte. All 16 runs completed with kernel fault count 0 → 0.

## Upper bound: the teacher searches with the GT target position

| arm | success | Wilson 95 % | target acquired (OBSERVE) | Wilson 95 % |
| --- | ---: | --- | ---: | --- |
| normal teacher | 43/64 | 0.550–0.774 | 46/64 | 0.599–0.814 |
| GT target in SEARCH | 62/64 | 0.893–0.991 | 64/64 | 0.943–1.000 |

- **Paired comparison.** Success changed in 19 episodes, all in the GT arm's favour (19 to 0; exact McNemar
  p = 3.8e-6). Acquisition changed in 18, again all in the GT arm's favour (18 to 0).
- **Seed 106 (the R3 cohort).** Success goes from 4/8 to 8/8.
- **What the GT arm changes.** Only the teacher's own SEARCH and RE_SEARCH viewpoint choice. Motion primitives, the map
  (unknown space still blocks), filter R6, speeds, detector and mode machine are unchanged. It is therefore an
  oracle-information arm of this teacher, not an absolute ceiling.

## Classification of the 21 normal-arm failures (fixed rule)

| class | count | meaning |
| --- | ---: | --- |
| B (no opportunity) | 0 | Never observable within reach in time. Also 0 at the 1.2 m/s search speed |
| C_det | 0 | Target in the camera view ≥ 1 s without acquisition. No failure had any in-view search step |
| A (prediction wrong) | 6 | Opportunity existed; belief ranked the target low (q ≥ 0.5) |
| C_exec | 13 | Opportunity existed; the q rule did not rank the target low |
| C_post | 2 | Acquired in time, then timed out |

Examples:
- **103/5 (A).** The target was within 10 m in line of sight for 32 s of search, but never in the camera view
  (belief q ≈ 1.0).
- **106/0 (R3 env0, A).** Same pattern for 11 s.
- **106/6 (C_exec).** A reachable opportunity existed from 2.5 s, yet the drone ended 18.6 m from the target.
  With GT search it succeeded.

**Limits.**
- **A vs C_exec is weak (review F1).** In every failure the student belief was almost uniform during search: support
  is about 1,400 of 1,600 cells and the target cell is only 1.07–1.38× the uniform value (a post-hoc diagnostic, not in
  the plan). Two C_exec cases sit at q = 0.499. So C_exec does not mean "the belief was right but execution failed".
  The GT arm acquires all 13 C_exec cases with unchanged motion. Both labels therefore describe search coverage on an
  uninformative belief.
- **B = 0 rules out geometric unobservability only (review F2).** It uses lenient reachability: the static GT map,
  moving obstacles ignored, 2.0 m/s and a 2 s turn. The earliest opportunity came 2.0–9.5 s after the start.
- **Scope.**
  - T_post is derived from the data: 11.6 s, giving a deadline of 48.4 s.
  - All runs have zero ego drift.
  - Only 20 bars were run; 205 bars is NOT_RUN.
  - The normal arm (43/64, current source) is not comparable with the historical teacher64 (13/64, older source).

## What it implies

These scene rules allow about 97 % success when the target position is known:
- 60 s timeout;
- target starts 5–15 m away, hidden behind a bar;
- 20-bar map;
- target moves at 1.0–1.5 m/s, search speed 1.2 m/s, speed cap 2.0 m/s.

So the 80 % bar is not infeasible by geometry or time for this teacher. The shortfall comes from search information:
- the belief stays near-uniform;
- the searcher moves about 0.8 m/s on average;
- in 16 of 19 search failures it never had 10 m line of sight to the moving target while searching (the
  analyzer's count; the reviewer counted 15).

Whether the bar is reachable without GT depends on a better search policy or prior, which was not tested here.
