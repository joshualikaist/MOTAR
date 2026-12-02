# MOTAR vNext engineering review r1

Review date: 2026-12-02. Reviewer: independent fresh-context Codex agent `/root/engineering_review`. The session identifies the assistant as GPT-6-based Codex; an exact backend/model-version identifier is not exposed to this worker, so that value is **NOT_RECORDED**. No model identity is inferred from capability or account history.

Repository `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base and observed HEAD `0b1eee1d855861bb34c1a0e5ecc26f252ca7864a`. Review covers the actual dirty working files and new imitation files, not merely the base commit. Exact reviewed source/test/spec bytes are bound by sibling `source_sha256.json`. This report is a source review, not a teacher-performance gate decision. Two P2 defects remain open on these bytes; no P1 defect was established.

Authorization and usage: read-only review from the root task, writes confined to this audit directory. Read AGENTS.md, latest shared handoff, latest WORKLOG/Beads state and supplied engineering prompt. Root's 95% explicit user report (observed 2026-12-02T02:13:00.469770+00:00) is inherited as LAST_OBSERVED_NOT_LIVE. Current live remaining quota is USAGE_UNKNOWN. No GPU activity, training, source mutation, commit or external artifact mutation was performed.

## Findings

### P2-1 — Recorded RECOVER override can disagree with actual executed D control

`motar_vnext/imitation/dagger.py:136–138` removes the teacher's predicted latch bit and inserts actual `finfo['d_latch']`, but retains the teacher's mode-derived SCAN/RECOVER bits. `teacher.py:208` (the RECOVER/HOLD bit assignment near the end of `act`) marks every RECOVER/HOLD state regardless of whether D enforced a replacement. `pipeline.py:499` applies RECOVER/HOLD replacement only when `cfg.enforce_recover_hold` is true; `PipelineConfig.enforce_recover_hold` defaults false and the bench's `pipeline_config` does not enable it. In a beta-zero student rollout with `recover_enable=True`, the student command therefore executes in RECOVER/HOLD while the dataset records OVR_RECOVER and silently assigns weight zero.

Impact: incorrect executed-command provenance and dropped BC/DAgger samples/on-policy-MSE terms precisely on recovery states. This is an opt-in recovery configuration, not a claim that the default recover-disabled run already encounters it.

Reproduction: sibling `repro_override.py` invokes the production command method with a controlled pass-through F and then the production recorder. CPU output was:

```text
input_xy = [[0.20000000298, 0.30000001192]]
executed_xy = [[0.20000000298, 0.30000001192]]
d_enforced = [False]
recorded_override = [4]
weight = [0.0]
```

The label's `tout.override` carries bit 4, but actual D does not replace this student's request. Build all execution override bits from post-command flags (`d_scan`, `d_latch`, `d_enforced`) and the alive mask, and include positive controls with enforcement enabled and disabled. Preserve the independent teacher-label privilege record.

### P2-2 — Canonical teacher/requester drops the required latency oracle field

`motar_vnext/bench.py:550–557` replaces the existing oracle dictionary with teacher context and discards `latency_s`. `motar_vnext/pipeline.py:539–540` still indexes `oracle['latency_s']` for the supported `R6_ORACLE_L` configuration. This is not covered by the `SF.GT_LEVELS` normalization, since that set is only ORACLE/R6_ORACLE. Thus accepted canonical teacher configuration and imitation collection can crash at their first command instead of executing or rejecting the configuration clearly.

CPU reproduction (one step; no route planning/GPU):

```python
from dataclasses import replace
from motar_vnext import bench as B, safety_filter as F
cfg = B.BenchConfig(num_envs=1, num_bars=8, hidden='any',
    target_motion='static', moving_obstacles=0, cam_downsample=16,
    episode_s=1., target_quad=False, sky_false_p=0., behaviour='teacher',
    filter_cfg=replace(F.FilterConfig(), level='R6_ORACLE_L'))
B.run_batch(cfg, max_steps=1)
```

Observed `KeyError: 'latency_s'` at pipeline.py:540, called from bench.py:560. Decide whether this imitation configuration is supported: retain the selected student latency context while keeping teacher measured-map R6 independent, or fail closed with a clear configuration ValueError before stepping. Cover teacher-only, beta-zero and mixed selection, plus an accepted ordinary R6 control.

## Criteria checked and limits

- Target access: actual teacher passes confirmed-and-alive to `GTView.target_state_est`; permitted modes are OBSERVE/FINAL. SEARCH, RE_SEARCH, CONFIRM, SCAN, HOLD and RECOVER use measured fallback state. Both `PrivilegedTeacherA` and the filter substitution apply confirmed OBSERVE/FINAL gates. No future target route is consumed by the teacher.
- Map privilege: `reach_grid` intersects GT occupancy with window-ordered `n_obs > 0` **before** dilation; measured unknown/stale-free masking remains. Every primitive is processed in chunks; the former nearest-K cutoff is absent. Positive and negative seen/unseen fixtures pass.
- Student separation: requester calls the student with packed actor observation only. Teacher owns its LocalMotionA and latch. Beta-zero teacher-GT twin completes its controlled 12-step trajectory with identical actor/position/outcome and changed labels; canonical beta-one test matches actor/position/mode/detection for five steps. These tests are controlled CPU fixtures, not proof of arbitrary full-route performance.
- Recording: actual first-latch bit is recorded after command and tested; P2-1 concerns remaining mode-derived bits.
- Checkpoints: positive full checkpoint strict-load, actual installed stock `A2CBase.set_full_state_weights`, weights conversion/admission separation, actor/critic/optimizer schema checks, finiteness, current action contract and model SHA binding are implemented. Entry records checkpoint file SHA, path and lineage and rechecks file SHA before runner transfer. This does not establish that arbitrary caller-supplied lineage metadata is scientifically sufficient; judgment prerequisites must bind actual demonstration sources.
- Warm-up: production train_epoch skips actor minibatches/optimizer/scaler/scheduler while running the central critic. It snapshots/restores actor buffers/state and tests the unfreeze boundary plus exception/rollback. The installed rl_games implementation was read to verify central `train_net` performs critic optimizer updates. CPU tests exercise the extracted production epoch with instrumented actor and critic; real Isaac/CUDA restore and warm-up remain NOT_TESTED.
- Launcher: initialization is C1-only, CPU checker validation is isolated, action std/mu/KL/freeze settings have positive and negative preflight tests, recursive imitation source hashing is present. No GPU was started by preflight tests.
- Teacher qualification remains **NOT_TESTED** by this review: each 20-/205-bar stratum needs at least 64 episodes, success >=80%, two-sided Wilson95 lower >=70%, contact <=2%, obstacle crashes 0. No pooling, short fixture pass or old unqualified teacher result establishes these bars. Dense route repair and final source qualification remain separate requirements.

## Validation

CPU command executed from tests/ with PYTHONPATH=.., CUDA_VISIBLE_DEVICES empty, PYTHONNOUSERSITE=1, OMP/OPENBLAS/MKL threads 1, taskset core21, nice10, virtual memory cap16GiB, timeout150s (kill grace10s):

```text
python -B -m unittest test_vnext_imitation_privacy test_vnext_imitation_requester test_vnext_imitation_warmstart
Ran 18 tests in 17.063s — OK
```

P2 reproductions used the same CPU isolation and timeout30s. `git diff --check` passed. No full PUBLIC_CPU pass or hardware qualification is claimed. Other agents may change files after this byte-bound review; revisions require a follow-up review of the changed bytes.

Git Traceability: Branch vnext/dev; Base SHA and observed HEAD 0b1eee1d855861bb34c1a0e5ecc26f252ca7864a; New Commit SHA NONE (read-only reviewer); Changed Files only this external audit directory; Tests as above; Working Tree retains other agents' in-progress edits/new files listed in the source manifest; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity no existing raw/checkpoint bytes edited.
