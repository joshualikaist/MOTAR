# MOTAR vNext engineering review r2

Review date 2026-12-02. Reviewer: independent Codex worker `/root/engineering_review`, same fresh-context reviewer as r1. Session identity is GPT-6-based Codex; exact backend/model-version identifier is **NOT_RECORDED** because it is not exposed. Repository `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base and observed HEAD `0b1eee1d855861bb34c1a0e5ecc26f252ca7864a`, with other agents' dirty/new files. This is a follow-up review of actual working bytes.

**Source-review verdict: PASS_WITH_LIMITS for the reviewed r1 repairs and dynamic-obstacle placement delta.** Both r1 P2 findings are resolved on the bytes below; no additional P1/P2 was established in this delta. This is not a teacher-qualification or research GO decision. Original r1 remains immutable.

## Repairs checked

**r1 P2-1, actual overrides — resolved.** `motar_vnext/imitation/dagger.py:138–142` now removes mode-only SCAN/LATCH/RECOVER bits and rebuilds them from actual post-command `d_scan`, `d_latch`, `d_enforced`. Dead-state metadata is retained separately. The r1 production-command reproducer, unchanged at sibling `repro_override.py`, now reports:

```text
input_xy = [[0.20000000298, 0.30000001192]]
executed_xy = [[0.20000000298, 0.30000001192]]
d_enforced = [False]
recorded_override = [0]
weight = [1.0]
```

The added recorder control accepts non-enforced RECOVER/HOLD and suppresses enforced RECOVER/SCAN samples: overrides `[0, 0, 4, 1]`, weights `[1, 1, 0, 0]`. Existing first-frame latch control still passes.

**r1 P2-2, missing latency field — resolved by explicit admission policy.** Canonical teacher and `DG.collect` reject ORACLE, R6_ORACLE and R6_ORACLE_L. Repeating the former failing R6_ORACLE_L one-step fixture now raises a clear ValueError in both entry paths, rather than a KeyError during command processing. In addition, `pipeline.py:496–497` normalizes legacy oracle configuration to measured-map R6 whenever structured teacher context exists. The ordinary accepted R6 beta-one equivalence control and beta-zero target-perturbation control both pass. Rejecting oracle imitation is consistent with the observed-map teacher/student contract; no capability loss is misrepresented as a test pass.

## Dynamic-obstacle placement

Reviewed `bench.py:336–355` against the actual geometry setup in `moving_target.py:139–147` and `realism.MovingObstacles`.

- For a moving target, rejection uses the same axis-aligned inflation as route initialization: dynamic obstacle half-extent `.95` plus the same scalar conservative target support plus `tracking_margin_m`. Testing both absolute-coordinate deltas catches inflated-box corners that the old 2m radial test missed.
- The additional 2m start exclusion remains, conservatively separating the pursuer from the moving obstacle's swept geometry. The sampled centres stay in the same arena interior as the original MovingObstacles sampler. Only offending centres are replaced; obstacle count and sampled phases are retained.
- The loop checks the original sample and at most 128 replacement samples. Exhaustion raises instead of deleting obstacles or moving them to a far sentinel. `moving_target.py` has no working diff and was not edited by this review.
- The new seed11 / eight-env / 20-bar regression checks all 22 primitives survive, both dynamic centres remain within the arena, and no target start lies inside the exact inflated dynamic AABBs, then calls real `GTRouteTarget.reset` and executes a step. This regression passed.

Side effects and limits: valid draws are now conditional on start safety, and additional draws consume `g_real`, also used later for sky false-depth sampling. Thus later sky samples can change for all environments in a batch if any environment requires resampling. This is an expected new source/sampling contract, not paired equivalence with historical source. Future qualification must use a new labelled cohort and preserve previous failures. The regression establishes initialization for its fixture; it does not establish 60s route reliability, dense-scene success or collision performance. The change does not repair Claude-owned route algorithms or authorize their modification.

The root's old-source seven-case FINAL-gate diagnosis was supplied as context, not independently remeasured here. This review does not claim that the scan handoff meets any performance bar or justify a FINAL condition waiver.

## Validation and scope

Executed from tests/, PYTHONPATH=.., CUDA_VISIBLE_DEVICES empty, PYTHONNOUSERSITE=1, OMP/OPENBLAS/MKL threads1, core21, nice10, virtual-memory cap16GiB, timeout90s with10s kill grace:

```text
python -B -m unittest test_vnext_imitation_requester test_vnext_imitation_privacy
Ran 14 tests in 8.439s — OK
```

This includes new dynamic-placement, override and oracle-rejection controls, canonical beta-one parity and controlled full beta-zero trajectory independence. Separate r1 repros used the same isolation and timeout30s and produced the repaired outcomes above. `git diff --check` passed. r1's unchanged warm-start code/testing assessment carries forward; this round did not rerun all warm-start or PUBLIC_CPU tests. No GPU/Isaac run, 64-episode teacher cohort or end-to-end training run was performed.

Teacher qualification is still NOT_TESTED by this review. Each 20-/205-bar stratum independently needs >=64 episodes, success >=80%, two-sided Wilson95 lower >=70%, contact <=2%, and obstacle crashes0. New code/short fixtures do not satisfy those gates.

Usage state: inherited root95% explicit user observation at2026-12-02T02:13:00.469770+00:00 remains LAST_OBSERVED_NOT_LIVE. Current live quota is USAGE_UNKNOWN; no reset/exhaustion is inferred.

## Reviewed byte bindings

Full current source/test bindings are below; r1 binding manifest remains untouched. Changed/new-to-r2 paths relative to r1 are marked `delta`. Unchanged files retain the r1 review scope.

| Path | SHA-256 | Scope |
| --- | --- | --- |
| `aerial_gym/rl_training/rl_games/early_stop_a2c_agent.py` | `902615a8d2177eb275b2f157cf8bd19b3430c44376b5b376d3f5bd26d4bf469b` | unchanged r1 |
| `docs/plans/vnext_design_spec_2026-11-30.md` | `05fe17cd4562b1667cf128208bc02ed2dd9753a45454e56ff5849611c9bbafcd` | delta |
| `motar_vnext/bench.py` | `a4cb7aa637ac59adfaa16950419bf19a7a7f0193c7869584d8496b5678964541` | delta |
| `motar_vnext/imitation/__init__.py` | `6c7e7c82409421794ebf50fb46dfc782615eff41fdcae9400bbcd6e5b9a9219e` | unchanged r1 |
| `motar_vnext/imitation/actions.py` | `027332313d64a67212b701f3072a1fefd6dea3d32472eb97291e7c5088a8b3cc` | unchanged r1 |
| `motar_vnext/imitation/bc.py` | `b752b15e3a663052a7f897522cdfa8a885afd3fbb1a55f6609c67dd40f815178` | unchanged r1 |
| `motar_vnext/imitation/dagger.py` | `a40a5d2291ab8d590332174736c34bdf7d9904ea861428af498818583f04aa61` | delta |
| `motar_vnext/imitation/dataset.py` | `a1ab36e97eec2743cb4427d1fb36ce02d29b27fca4c488aced70716724d5ea1a` | unchanged r1 |
| `motar_vnext/imitation/privilege.py` | `51f016a8090bbb88337659d26780610bbd6fdefbb10a0c57661eb63e5f2b97e8` | unchanged r1 |
| `motar_vnext/imitation/student.py` | `04f0318549fad7eeb88432af3532c8e73e4c293a664add8218e8e1dce178ef5a` | unchanged r1 |
| `motar_vnext/imitation/teacher.py` | `87ed8b6441993076fe4a15f02bd57ad5b0810897b19fb27776c6935bde080275` | unchanged r1 |
| `motar_vnext/moving_target.py` | `eacbad49a74b121133350bdb5fcfa4699011a6a6401610bf5b789bbb1fa273c5` | delta |
| `motar_vnext/pipeline.py` | `d956e2e436207d7a25edd1b73e10d1fa68f5851adac10e99a3bcb98b4b2b1899` | delta |
| `motar_vnext/planner_a.py` | `440dd03cff855dc7d4b694d8d0a5f1c8a064e3d8c01180618833cf271eca1f2b` | unchanged r1 |
| `motar_vnext/realism.py` | `ce9cad4edffc392de6310b2519db3d825cfbe92c1cd1cc830ca064af1c2fa635` | delta |
| `tests/test_vnext_imitation.py` | `bb5056c3c978c5215e90e6197271ace246a1b115ff59fac1c513987c69d0086f` | unchanged r1 |
| `tests/test_vnext_imitation_handoff.py` | `7ded57b4cedaf29cdf5f1e20a8e91e50f2be97611253df58be409c2a5aa77413` | unchanged r1 |
| `tests/test_vnext_imitation_privacy.py` | `ec7a4ca7b72c030de3df44d7fb05e0488682c773439c3c612b049357a4ce0116` | unchanged r1 |
| `tests/test_vnext_imitation_requester.py` | `5385f392f98727471d1f64a1bca963af381ed81747b2a7692f7b291504d493a4` | delta |
| `tests/test_vnext_imitation_warmstart.py` | `23153a9e09cfc93b2b8ab9e4bf1f705f8c8797499ef18fb7bfd386d6fa973236` | unchanged r1 |
| `tools/train_vnext_c.sh` | `d9eeeaf7c0540fdf75a1e0fc1a4402841f49ef2566810bb968f693b38b0cc7ba` | unchanged r1 |
| `tools/vnext_bc_bench_validate.py` | `c404329950327e2c9d01a280a696dd7a83d335b27379141434a818c254217fb2` | unchanged r1 |
| `tools/vnext_bc_check_ckpt.py` | `ab45e56eadb77f250264a52f87e70b85de3de418bbf80a982e1f5fed842736de` | unchanged r1 |
| `tools/vnext_entry.py` | `58fe2bded6b505680732f5d24041ee1a1e13d9a4270750cefd5a37fff4456e9c` | unchanged r1 |

Git Traceability: Branch vnext/dev; Base SHA and observed HEAD0b1eee1d855861bb34c1a0e5ecc26f252ca7864a; New Commit SHA NONE (read-only reviewer); Changed Files only this external REVIEW_r2.md; Tests as above; Working Tree retains authors' dirty/new files, no reviewer source change; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity no existing evidence/checkpoint bytes edited. Only this r2 report was written in this round.
