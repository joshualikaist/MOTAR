# Independent source review r0 — teacher trailing approach

Verdict: **SCOPED PASS**, no open P1/P2 findings in the reviewed patch.

Reviewer: independent fresh-context Codex child `/root/teacher_trailing_source_review`. Model: **UNKNOWN** (not exposed by the environment). Root supplied the engineering intent and files, without its source-review verdict. Usage inherited the root's user-reported 44% snapshot at 2026-12-02 06:06:15.474642 UTC; it is not live telemetry.

Worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base and review HEAD `868237085ede8f38aa2197303509e92260e542f5`. Read AGENTS, latest shared handoff, helper status, latest WORKLOG, Beads state and relevant project/decision context before review. This child did not claim or mutate the root's Beads issue, shared continuation metadata, WORKLOG or source: the assignment authorized writes only in this audit directory. The helper status provides the newer 44% observation; the historical latest handoff's 1% observation is not treated as current.

The reviewed changes are exactly `motar_vnext/planner_a.py`, `motar_vnext/imitation/teacher.py`, and new `tests/test_vnext_teacher_trailing.py`. Their before/after SHA-256 bindings match in `machine_bindings.json`; `diff.patch` captures the tracked diff and `new_test_source.py` preserves the new test bytes. The scope is source correctness, stage privilege isolation, canonical wiring and bounded pure CPU controls. Teacher performance qualification, full PUBLIC_CPU integration and repaired-motion outcome generalization are outside this verdict.

Findings and controls:

- GT selection still occurs through `known = mode_in(mode, (OBSERVE, FINAL)) & confirmed`, then `tp/tv/ta` use gated values. The trailing override additionally requires `known` and horizontal speed strictly greater than 0.2 m/s. Independent mode × confirmation × speed controls verify 76 exact fallback cases and four positive changed cases. Forbidden/unconfirmed cases stay exact even when target GT tensors are replaced with NaNs; no forbidden GT value reaches the request. Target GT is not written to the student, belief, observed map, deployable subgoal or mode state.
- Radial-only replay is explicit: canonical `TeacherConfig(trailing_approach=False)` reaches the low-level core. Against the actual HEAD implementation loaded as a private module, a 128-env mixed batch repeated three times produces bit-exact velocity, yaw, known mask and latch state with this switch false. Reset behavior also matches. `TeacherConfig` defaults true; the low-level helper defaults false for existing direct callers. JSON/dataclass reconstruction preserves an explicitly false setting. A configuration lacking the new field intentionally selects the new canonical default; old records need the explicit false replay flag.
- The tangent is the positive 90-degree rotation of the target-to-ego offset. `atan2(cross(offset, behind), dot(offset, behind))` therefore gives the correct sign for the shortest rotation toward the rear. Six off-axis positive controls across both directions strictly reduce rear-angle error under a small relative-position update and show no radial component at the OBSERVE standoff. The front-side antipodal case has a deterministic nonzero orbit under the supplied test; either direction is geometrically valid there.
- In FINAL the private latch is computed before `arrange`; a latched env has `arrange=False` and uses `final_hold_speed`, preserving the FINAL hold radius instead of switching to the 2.5 m OBSERVE standoff. Independent controls verify equal old/new radial projections at six azimuths, latch persistence without a new detection, clearing on leaving FINAL, and rejection for absent detection, clipping, lack of confirmation and excessive closing speed. The tangent remains active as intended.
- Zero and near-zero target separation, zero/threshold/moving target speeds, and far distances produce finite outputs for finite valid input tensors. Under the tested zero-acceleration target controls the relative velocity request is at most sqrt(2) m/s; the radial and tangent components each have their own one m/s cap, and the pre-existing downstream horizontal velocity cap still governs execution. This is a bounded request component, not a claim that the unfiltered request always has norm <= 2 m/s after target feedforward.
- `LocalMotionA`, `ModeMachine`, `PlannerConfig` and `PlannerA` ASTs are identical to HEAD. The source diff changes neither R6 filtering/observed-map handling, filter thresholds, contact/outcome thresholds, action shapes/scales, student observation serialization, nor the mode/hold execution wiring. The canonical teacher only passes the new config field to its private expert core. Existing action conversion and non-learned pipeline D/F execution remain in place.
- Supplied tests are non-vacuous (changed confirmed moving-target positive controls accompany the negative controls). They import normal modules and introduce no persistent module stubs or environment mutations. They cover three behavior groups. Additional independent tests supply wiring, replay, sign, range-degeneracy and latch-angle controls absent from the supplied three.

Validation: **9/9 tests PASS**, zero failures/errors/skips, 0.193 s unittest time. This includes all three supplied tests plus six independent tests in `controls.py`. Exact command:

```bash
ulimit -v 4194304
CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH=/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext \
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
nice -n 10 taskset -c 10 timeout -k 5s 60s \
/home/fair/miniconda3/envs/aerialgym/bin/python -B \
/home/fair/motar_tmp/vnext_continuation_20261202/teacher_source_review_r0/controls.py
```

Torch 2.4.1+cu121, CUDA hidden and unavailable, torch threads one. Imports resolved inside the named worktree. Before and after substantive compute, full boot kernel logs were saved; `Machine check|segfault|general protection` counts are **0 -> 0**. The audit CPU process has ended. Root was notified `ENDED` after source stability and kernel bindings, releasing its held host/source freeze.

Limits: optional saved FilterInputs were not loaded or recomputed in this source audit; any particular observed-map rejection cause is **NOT_INDEPENDENTLY_VERIFIED here**. This does not prevent a source-correctness conclusion. No long bench, training, GPU use, checkpoint load, source modification or performance acceptance occurred. A scoped PASS does not promote the existing teacher/C1prime qualification state.

**Git Traceability**: Branch `vnext/dev`; Base SHA `868237085ede8f38aa2197303509e92260e542f5`; New Commit SHA NONE (read-only reviewer); Changed Files NONE in repository (only files in this external audit directory); Tests 9/9 PASS; Working Tree at binding contains the same two modified source files and one untracked supplied test as received; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity preserved, no raw/checkpoint writes or loads. Source hashes in `machine_bindings.json` bind the reviewed snapshot even if root resumes edits after ENDED.
