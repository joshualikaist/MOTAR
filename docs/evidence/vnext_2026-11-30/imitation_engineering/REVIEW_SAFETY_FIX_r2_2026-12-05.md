# Review r2: vnext/safety-filter, diff e0bb0575..cdbf1812

Reviewer: independent, read-only (Claude Opus 5.5 subagent), 2026-12-05. I checked against the r1 findings in
`REVIEW_r1.md`. Nothing in the worktree was modified. All CPU work ran on cores 6-11 at nice 10 under `timeout -k`;
no GPU. Evidence is in this folder: `chk_r2.py`, `chk_r2b.py`, `chk_case1.py`, `chk_displace2.py` and
`test_run_r2.log`.

## Verdict: PASS_WITH_FINDINGS

P1-1 is fixed. I found no new P1 or P2 defect. The remaining items are P2 limits that are documented rather than
fixed, plus P3s.

Test run at cdbf1812: `test_vnext_safety_fixes` ran 11 tests, all OK, in 19.2 s (`test_run_r2.log`).

## P1-1: FIXED

- **The code change.** `r6_select` no longer ORs `te["ok"]` into `feasible` (`safety_filter.py:623`).
  - Target escapes now act only through the brake-replacement override, which is unchanged at `:633-637`.
  - So a cost-selected non-brake candidate (`normal_ok` or `escape_ok`) can no longer be displaced.
- **The r1 cases** (`chk_r2.py` part 3: the r1 grid, plus request magnitudes 0 and 0.2, 600 cases):
  - With a non-zero request, the r1 displacement cases are gone. Every case in which ON differs from OFF is a
    target-escape selection that replaced a brake.
  - No selected target escape moves toward the target. 550 escapes were selected; 0 had a velocity component toward
    the target above 0.05 m/s.
  - The two r1 example cases now give the same output as OFF; `test_threat_never_displaces_a_feasible_candidate`
    asserts exactly this.
- **Behaviour that remains, and is acceptable (P3-A below).** In 19 of the 600 cases, OFF's request-cost rule had
  already chosen the brake (NO_FEASIBLE) although a `normal_ok` non-brake candidate existed. ON then replaced the brake
  with the largest-separation target escape, which is not `normal_ok`.
  - Inspected example (`chk_r2b.py`): FINAL, request (-0.4, 0.69), target closing head-on.
  - The `normal_ok` candidate (0.69, 0.40) heads toward the target, with a predicted minimum separation of 0.184 m
    under a 0.52 m floor.
  - The chosen escape (-0.71, -0.71) at 1.0 m/s retreats, with a predicted minimum separation of 0.499 m.
  - This is consistent with the new docstring ("used only when F would otherwise select the brake") and is the safer
    choice for the target.

## New defects introduced by cdbf1812: none found

- **OFF identity.** With the flag off, `te_ring` is False, so `te` is None and the `feas` branch is skipped. The
  default path is therefore unchanged. The base-commit digest test still passes.
- **Ring present whenever the flag is set, even without the keep-out.**
  - Admission is all-False and the `only` mask removes the ring from the normal and escape sets.
  - Over the 48 R6 cases of `cases()` (`chk_r2.py` part 2), flag-on-without-keep-out matches flag-off with 0
    mismatches. I compared the command, reason, `feasible_share`, `nonbrake_feasible`, and `normal_ok` / `escape_ok`
    restricted to the standard candidates; the ring is never admissible.
  - This also fixes the r1 P3-6 mixed teacher/student shape crash. The teacher's `tcfg` is derived from `fcfg`, so
    both carry the flag and the ring, and the candidate count C matches.
  - Cost: the 32 ring candidates are rolled out on every step while the flag is set, which is compute only.
- **`feasible_share`** (`:880-881`). The ring columns are dropped before the mean, so the share is taken over the
  same 88 standard candidates as OFF. It is value-identical in the comparison above, and in the receding-target case
  as well.
- **Reason and detail keys.** Reason assignment is unchanged. When the flag is on, `target_threat`,
  `target_escape_ok` and `target_escape_sel` are present, including without the keep-out. When the flag is off, no
  keys are added (asserted by the OFF test). `bench` reads only `inside_hard` / `inside_soft` from `r6`.

## New tests: both non-vacuous

I ran them against the r1 code by swapping in e0bb0575's `safety_filter.py` (`chk_r2.py` part 1). Both FAIL there.

- **`test_threat_never_displaces_a_feasible_candidate`** fails on e0bb0575. Its positive controls: OFF moves and is
  not NO_FEASIBLE, and at least one threat is detected.
  - Its scope is narrow: one position, two requests, FINAL only. It does not pin down the brake-replacement case (P3-A).
- **`test_ring_shape_without_keepout`** fails on e0bb0575, where the candidate shapes differ. Its positive control:
  target escapes are admitted when the keep-out is on.
  - **P3-B:** its last assertion, `feasible_share.shape`, is always [N] and so tests nothing.
  - It does not assert that flag-on-without-keep-out equals flag-off in value. `chk_r2.py` shows that it does;
    adding that assertion, for example over `cases()`, would lock it in.

## Status of the r1 P2 / P3 items

| r1 item | Status |
| --- | --- |
| P2-1 one-step-delay double count | **Documented as a limit** (docstring `:91-97`), not fixed. Measured gap 3.4-9 cm, up to about 0.2 m for a 2 m/s reversal. The docstring says "several cm (more at high reversal speed)"; giving the measured numbers would help. |
| P2-2 per-direction, not 2-D path | **Documented.** The docstring says "a few cm off"; the measured worst is 9.1 cm for first_order (14.7 cm for const). Suggest stating ~9 cm. |
| P2-3 blind travel, and B without A | **Documented** ("about 0.55 m of travel at 1.0 m/s ... under-predicted as for (a)"). Arm B's obstacle CRASH must still be read with this in mind. |
| P3-1 `_fo_step` "integrated exactly" | Open (wording still at `:87`, `:206`). Negligible effect (mm). |
| P3-2 const brakes longer above 1.85 m/s | Documented. |
| P3-3 `tau_v_s` in `target_keepout_blocked` | Open (`:426`). Effect: more restrictive only. |
| P3-4 `brake_model` affects R2-R5 / ORACLE too | Open. Docs only. |
| P3-5 `feasible_share` dilution | **Fixed.** |
| P3-6 mixed-batch shape crash | **Fixed** (ring whenever the flag is set). |
| P3-7 ESCAPE breaks the NO_FEASIBLE streak (RECOVER entry, FINAL abort); `nonbrake_feasible` excludes target escapes | Open. Record RECOVER entries and FINAL aborts per arm in the A/B. |
| P3-8 `asdict` config keys | Open. Note only. |
| P3-9 weak ground-truth tests | Open. Again, no ground-truth leak found in the new code. |
| P3-10 (b) tests only on held-velocity rollouts | Open. No test of target escape with `sent_cmds_H` or a yaw rate. |

## New P3

- **P3-A. The override can pick a not-`normal_ok` target escape over an existing `normal_ok` non-brake candidate.**
  This happens when the request-cost rule had already chosen the brake: 19 of 600 grid cases, all in FINAL.
  - The choice is by largest separation, and in the inspected case it is clearly the safer one.
  - It does mean entering unknown space although a known-clear candidate existed.
  - If that should not happen, rank by (`normal_ok`, `sep`). Otherwise document it and add a test.
- **P3-B.** The vacuous `feasible_share.shape` assertion and the missing value-equality assertion, both described
  above.
