# Review r1: vnext/safety-filter, diff d9c593b3..e0bb0575

Reviewer: independent, read-only (Claude Opus 5.5 subagent), 2026-12-05. Scope: `motar_vnext/safety_filter.py`
(read in full) and `tests/test_vnext_safety_fixes.py`. Call sites read: `pipeline.py` `_command` (FilterInputs,
teacher-mask branch, info merge), `gpu_port.py` (the same branch), `bench.py` (`dynamics_step`, delay buffer,
BenchConfig priors), `planner_a.py` (`_recover_update`, `_scan_update`). Nothing in the worktree was modified.
Evidence: scripts `chk_*.py` and `test_run.log` in this directory. All CPU, cores 6-11, nice 10, `timeout -k`, no GPU.

## Verdict: FAIL (one P1)

OFF identity holds: I found no change on the default path, and the committed test passes. Fix (a) is sound as a
directional bound for delay 2, and it is not weaker than 'const' below about 1.85 m/s. Fix (b) has a selection bug in
FINAL. There it replaces a fully feasible, keep-out-clear redirect with a candidate that flies toward the closing
target, entering both SOFT unknown space and the FINAL floor. This is the scene class the fix is meant for, so it must
be fixed before measuring.

Test run: `python -m unittest test_vnext_safety_fixes` gave 9 tests OK in 19.5 s (`test_run.log`).

## P1 (must fix before measuring)

### P1-1. A target escape wins the request-cost selection over normally feasible candidates; in FINAL it can fly toward the target
`safety_filter.py:617-618` (`feasible = feasible | target_escape["ok"]`) together with `safety_filter.py:680-681`
(the admission rule `sep > brake_min + target_escape_gain_m`).

- **What the code does.** Under a threat, `te["ok"]` candidates are added to the general feasible set. The selection
  is then `argmin |c - v_des|` over that set. A te candidate closer to the request therefore beats a `normal_ok`
  candidate, even though `normal_ok` is clear of SOFT unknown and of the target keep-out.
- **Why the admission rule is weak.** The test is only relative to braking. Under a threat `brake_min` is often near 0,
  so any candidate whose predicted minimum separation exceeds about 0.05 m is admitted. That includes candidates
  heading toward the target.
- **Concrete case** (`chk_case1.py`):
  - Scene: `approach_map` with no nearby bar, vehicle at x = 0.9, at rest, FINAL. The target is at x = 3.9 and
    closes at 1.2 m/s. `r6_target_keepout`, 'either'.
  - The request is (0.8, 0), toward the target.
  - OFF selects (0.69, 0.40), REDIRECTED. It is `normal_ok`, so its continuation clears the 0.52 m FINAL floor and
    unknown space.
  - ON selects (0.77, 0.21), reason ESCAPE. It is not `normal_ok` (target-blocked on both the standard and the hold
    continuation). Its velocity component toward the target is 0.77 m/s. Its predicted minimum separation is 0.095 m,
    against a 0.52 m floor, which is effectively a collision course. It was admitted only because
    0.095 > 0.000 + 0.05.
  - A second case: the request (0, 0.8) gives the te candidate (0, 0.8), with minimum separation 0.367 m below the
    floor, over the same `normal_ok` redirect.
- **How often** (`chk_displace2.py`). Over 4 positions × 3 target distances × 12 request directions × OBSERVE/FINAL,
  37 cases selected a te-only candidate although a `normal_ok` non-brake candidate existed. All 37 were in FINAL.
  This is exactly the regime of T1-T3.
- **Why this is a P1.**
  - It is a safety relaxation outside the requirement. The requirement asks for priority over SOFT unknown when
    escaping is the only option; here a known-free, keep-out-clear option is discarded for one that enters unknown
    space.
  - The selected motion moves toward the target, which the requirement excludes.
  - The module docstring says "a brake selection is replaced by the one with the largest separation". That describes
    the override path only, not this cost-path admission.
- **Suggested fix** (any one, plus a test):
  - (i) Use `te["ok"]` only in the brake-replacement override (lines 630-634). Do not OR it into `feasible`, or OR it
    in only for envs where `(normal_ok | escape_ok)[:, :-1]` has no non-brake candidate.
  - (ii) Keep it in `feasible`, but rank te candidates by `sep` rather than by request cost, and never above a
    `normal_ok` candidate.
  - In addition, consider requiring `sep >= floor` when such a candidate exists, or a non-negative range rate after
    the latency. Otherwise "beats braking by 5 cm" admits near-collision courses.
- **Test gap.** No test has a threat while `normal_ok` candidates exist, so the committed tests could not catch this.
  Add that case: FINAL, a request toward the target, and an observed free side. Assert that the selection is the OFF
  `normal_ok` candidate, or at least that it does not reduce the range and keeps `sep >= floor` when possible. Pair it
  with the existing frozen-case positive control.

## P2 (should fix or document)

### P2-1. The docstring's brake-model bound "over the whole prior" does not hold for the command delay: the model double-counts an in-flight command for a delay-1 plant
`safety_filter.py:88-95` (claim), `safety_filter.py:351-358` and `inflight_of` at `:381-389` (the `n` = 2 budget).
Test `tests/test_vnext_safety_fixes.py:221`.

- **Mechanism.**
  - Deployable levels always roll out n = round(0.2/0.1) = 2 in-flight commands: `sent_H[1]`, then `sent_H[0]`, then
    the candidate.
  - A k = 1 plant has already applied `sent_H[1]` before now; that is in v0. Its future is `sent_H[0]`, then the
    candidate.
  - The model therefore integrates the older command a second time.
  - When that older command opposes the current motion (redirect, brake, escape, reversal), the model under-predicts
    the k = 1 plant's reach, also along v0 and along a forward candidate. These are the directions the docstring says
    are bounded.
- **Measured** (`chk_bound.py`, `bench.dynamics_step`):

  | Case | v0 | In-flight (older, newer) | Candidate | τ | k | Model short of the plant by |
  | --- | --- | --- | --- | --- | --- | --- |
  | Brake | (0.8, 0) | (-0.5, 0), (1.0, 0) | zero | 0.35 | 1 | 3.4 cm |
  | Forward | (0.8, 0) | (-0.5, 0), (1.0, 0) | (1.0, 0) | 0.35 | 1 | 3.4 cm |
  | Forward | (0.5, 0) | (-1.0, 0), (1.5, 0) | (1.5, 0) | 0.35 | 1 | 9.0 cm |

  The HARD margin is 4 cm. The gap grows as 0.1 s × |older command| and reaches about 0.2 m for a 2 m/s reversal.
- **Test coverage.** `BrakeModelBoundTest` only uses in-flight commands that are non-negative along the checked
  direction (line 221), so it cannot see this.
- **Context.** The 'const' model has the same gap, so this is not a regression. But requirement (a) asks for
  conservatism "plus the command delay", and the docstring states the bound holds over delay 1-2.
- **Suggested fix.** Check both delay hypotheses (n = 1 and n = 2; it costs one extra rollout pair) and block if
  either fails. Otherwise narrow the docstring claim to "delay 2, or in-flight commands not opposing the direction",
  and add the opposing-in-flight case to the test as a documented limit.

### P2-2. The bound is per-direction, not 2-D path containment; obstacles beside a turning path are not covered
`safety_filter.py:88-93`. The test checks reach projected on v0 and on u only (`test_vnext_safety_fixes.py:224-236`).

- **Measured** (`chk_bound.py`): the largest distance from a plant path point to the first-order model path is
  **9.1 cm**. That case is v0 = (2, 0), candidate (1.4, 1.4), τ = 0.15, k = 1, where the faster plant turns earlier
  and inside the model path. For 'const' the worst is 14.7 cm.
- The obstacle checks are distance-to-path checks, so a bar on the inside of a turn can be reached by the plant
  without being touched by the model.
- (a) is an improvement over 'const' here, but the docstring sentence "the model bounds how far the plant travels"
  reads stronger than what is shown. State that it is a bound along v0 and along non-reversing candidates (delay 2),
  not a swept-path envelope, and give the measured lateral gap.

### P2-3. A target escape enters never-observed space at up to 1.0 m/s with nothing checked there; this should be stated, and B without A inherits O1
`safety_filter.py:205` and `:679-681`.

- Unknown space is deliberately unchecked, which the requirement allows. But the docstring does not say how much
  blind travel this admits.
- At 1.0 m/s the first-order stopping reach from the decision is about 0.55 m, including the 0.2 s latency
  (`chk_speed.py`). An unseen bar of radius 0.10-0.15 m inside that region can be hit.
- The occupied check uses the same 0.30 m SOFT margin as the normal rule, so it is no weaker than OFF for mapped
  obstacles.
- In arm B ('const' model), however, escapes at 1.0 m/s are checked with a brake model that under-predicts the
  τ = 0.35 plant by about 0.17 m at 1.0 m/s (0.359 vs 0.530 m, `chk_speed.py`). The margin from SOFT to the bench
  crash radius is 0.30 - 0.18 = 0.12 m. That is the O1 mechanism, now reachable at the escape speed.
- Recommend one of:
  - documenting this and interpreting arm B's obstacle CRASH endpoint accordingly;
  - deriving `target_escape_vmax_mps` from the blind-space stopping reach;
  - recommending B only together with A.

## P3 (minor)

- **P3-1. `_fo_step` is not exact in the saturated branch** (`safety_filter.py:265-270`).
  - Saturation is decided at the step start and a_lim is held for the whole step. When the plant desaturates
    mid-step (|dv| falls below a_lim·τ = 2.1 m/s), the real deceleration drops below a_lim, so the model
    over-decelerates.
  - Measured from 2.2 m/s: the model ends the step at 1.900 m/s, a fine integration at 1.909 m/s; the displacement
    differs by 0.1 mm, and the carried-over effect is a few mm (`chk_bound.py`).
  - This is non-conservative but negligible. Fix the "integrated exactly" wording, or split the step at the
    desaturation time.
  - Broadcasting ([N, C, 2] with [N, 1, 1] masks) and dtype (float32/float64 preserved; `E` is a Python float) are
    correct.
- **P3-2. At high speed 'first_order' is less conservative than 'const'.** Brake reach from a held speed with the
  delay-2 in-flight commands:

  | Speed | first_order | const | Plant max |
  | --- | --- | --- | --- |
  | 2.0 m/s | 1.100 m | 1.170 m | 1.060 m |
  | 2.5 m/s | 1.385 m | 1.770 m | 1.343 m |

  Above about 1.85 m/s, opting in relaxes the filter relative to OFF. It is still a bound for the bench prior, so
  this is fine in the bench. For deployment it depends on the real vehicle's τ and a_max, which are still UNKNOWN.
  Worth one sentence in the docstring.
  - Across 6,912 direction/τ/k checks, 'const' covered the plant while 'first_order' fell more than 1 cm short in
    only 1 case, by 1.3 cm (`chk_relax.py`).
- **P3-3. `target_keepout_blocked` still uses `tau_v_s` under 'first_order'** (`safety_filter.py:420`). With
  `brake_model='first_order'`, the moving-target escape's monotonic-reference index `k = ceil((lat + tau_v_s)/dt)`
  still uses 0.25 s although the modelled response is 0.35 s. The effect is more restrictive, not less, but it is
  inconsistent.
- **P3-4. `brake_model` changes every level that uses `rollout_points`** (R2-R5, ORACLE, R6*), not only R6 as
  PLAN_SAFETY_FIX_AB says ("every plant response in an R6 rollout"). This is harmless as an opt-in, but the docs
  should say so.
- **P3-5. `feasible_share` is diluted whenever B is on** (`safety_filter.py:869-874`, `:773-777`).
  - `te_on` is true whenever a target state is present, and the pipeline always passes `track.x`.
  - The 32 ring candidates are always False in `normal_ok | escape_ok`, so the share's denominator grows from 88 to
    120 on every step, even with no threat. ON vs OFF `feasible_share` is not comparable.
  - Either exclude `only` from the denominator or say so in the A/B report.
- **P3-6. Latent shape crash in mixed teacher/student batches** (`pipeline.py:594-608`, `gpu_port.py:462-476`).
  - Trigger: `teacher_mask` is partially true and the student `filter_cfg` has `target_escape_priority=True` but
    `r6_target_keepout=False`. BenchConfig's default `filter_cfg` has the keep-out off.
  - The teacher F (`r6_target_keepout=True`) has C = 121 candidates, the student F C = 89.
  - `mixed_info`'s `torch.where(mask, b, a)` on `r6.normal_ok` and the other per-candidate keys then fails.
  - The planned runner (R6 + keep-out for all) does not hit this. A guard or an assert would make it explicit.
- **P3-7. D's logic sees a target escape as ESCAPE.**
  - This breaks the NO_FEASIBLE streak (`planner_a.py:385-388`: RECOVER entry) and FINAL `abort_on_no_feasible`
    (`planner_a.py:472`).
  - `nonbrake_feasible` (`safety_filter.py:644`) excludes te-only candidates, so RECOVER/HOLD exit does not count
    them.
  - This is probably intended, but it is a behaviour change of D under B and should be recorded with the A/B (RECOVER
    entries and FINAL aborts per arm).
- **P3-8. Config dictionaries gain keys.** `x2f.config_dict` / `asdict(BenchConfig)` now include 8 new
  `filter_cfg` keys. Any byte or hash comparison of recorded configs against pre-change runs will differ even with
  identical behaviour.
- **P3-9. The ground-truth tests are weak, though I found no leak.**
  - `test_new_code_names_no_ground_truth` is a word scan of two functions.
  - The poison test poisons fields that R6 never read before the change either, so it cannot fail on the new code.
  - The real GT path is pipeline-level: the teacher branch substitutes the GT target into `tfx`, by design.
  - My own audit: the new code reads only `x.p`, `x.target_p/v/sigma/active` and map distances. In the deployable
    student path (`pipeline.py:516-520`) these are `p_est` and the track. GT reaches them only in the R6_ORACLE
    `teacher_target` branch and the teacher-mask branch, both pre-existing and documented. **No new GT leak.**
  - Note that the planned A/B measures B on the teacher's GT target (σ = 0, exact velocity), as the plan says, so
    the threat gate's sensitivity to track velocity noise (`approach > 0.2 m/s`) is untested.
- **P3-10. The (b) tests use only the held-velocity rollout.** `TargetEscapeTest` has no `sent_cmds_H` and no yaw
  rate, so (b) is never exercised on the in-flight and arc rollout path that production always takes.

## Checked and found correct

- **OFF identity.**
  - The default `brake_model` is 'const'. The only additions on the default path are a ValueError guard and an unused
    `fo` flag.
  - In `_rollout_inflight` the const arithmetic was only moved into an else branch: `sp`, `a_resp`, `a_brake`, the
    clamp and the update order are unchanged.
  - The candidate concatenation order is unchanged (`[cs[:-1], esc, zeros]`). `te_on` is False, so `r6_select` gets
    `target_escape=None`.
  - The reason assignment is unchanged, and the detail keys are unchanged when OFF (the test asserts the key set).
  - The test compares against the base commit's module loaded from git: 72 cases covering NONE, REDIRECTED,
    NO_FEASIBLE and ESCAPE, with digest positive controls for both flags.
- **`only` mask index range** (`:862-863`). It is `[C-1-D·S_t, C-1)`, which matches the te ring placed immediately
  before the brake.
- **Threat.** The track's own velocity toward the vehicle, `target_active`, and the brake continuation inside
  0.52 m + 2σ.
- **Occupied veto.** Both the standard and the escape-hold rollouts must stay at least 0.30 m from occupied or
  stale-occupied voxels, which is stricter than HARD. The independent recomputation in `test_observed_bar_still_vetoes`
  confirms it, with non-vacuous controls.
- **Override when no te candidate is selected by cost.** It fires only on a brake selection and chooses the largest
  `sep`. It cannot pre-empt the inside-SOFT escape override, which runs first and leaves a non-brake index.
- **Rest-position argument.** For delay 2, x∞ = x0 + τ·v0 + ∫u dt makes τ_max the worst case along v0 and along
  non-reversing candidates, including the a_max limit. The test reproduces this on the delay-2 grid, and the 'const'
  positive control falls at least 5 cm short.
