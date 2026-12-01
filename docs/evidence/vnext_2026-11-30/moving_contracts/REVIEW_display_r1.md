# Display-budget repair — independent review r1

Date: 2026-12-02. Reviewer: fresh delegated Codex agent, developer-provided identity GPT-6; exact serving variant is not exposed. This is not an Opus review. Account usage: USAGE_UNKNOWN; the 2026-12-01 user report of 30% remaining is stale, not a current quota measurement.

## Verdict and scope

**PASS for the reviewed CPU planning arithmetic and launcher integration only.** Initial findings below were repaired during review and the repaired files were independently re-read. No remaining blocking finding was identified in this limited scope. **No C1/C1′ GO, new B0 qualification, GPU approval, or GPU execution is provided by this report.**

Reviewed the actual dirty files against HEAD/base `92322e8cb3f426bb8039cc8e3eaa421659d541a3` on `vnext/dev`: `tools/train_vnext_c.sh`, new `tools/vnext_display_budget.py`, new `tests/test_vnext_display_budget.py`. Also read worktree AGENTS.md, the latest handoff/session status, latest WORKLOG/Beads state, D-2026-12-02-2, and the relevant entry/settings contracts. Other agents' changes are outside this verdict.

Final reviewed SHA-256 values:

| File | SHA-256 |
| --- | --- |
| tools/train_vnext_c.sh | 54d48c0b57d9f5a5d3b2f7f0789a9cd776ba61192010bebfab2a667d63867987 |
| tools/vnext_display_budget.py | 867553cfddc17c8adb356a6d67f47572b0284da93a1057fab3ecc7a93d374b08 |
| tests/test_vnext_display_budget.py | b0be549a8a1ef2ea7962f168a801d13e3b4be33b14a2099cb3914cc9ab4c5bd8 |

## Findings and resolution

1. **Resolved, launch blocker:** the initial exported `VNEXT_VRAM_PLAN` survived environment sanitisation but was unknown to `navrl_vnext.settings_from_env`, so a valid budget could still fail the entry guard. Independently reproduced the actual parser error. The final launcher captures the path in local `VRAM_PLAN_PATH` and unsets the exported VNEXT name. Actual `--preflight-only` execution confirmed the path is printed intact, the unknown VNEXT name is absent from the resulting environment, and exit status is zero. The claim that sanitisation itself stripped this name was incorrect; its prefix list does not strip VNEXT names.

2. **Resolved, fail-open telemetry inherited from base:** the original compute-app query used `... | grep ... || true`; query failure was indistinguishable from a successful empty process list. A no-write mock of the actual block returned success with compute-query rc9 and memory.used=590. The final launcher checks the raw compute-query exit status before RustDesk filtering. Independently repeated the actual final block: query rc9 -> exit3; successful empty list -> accepted; RustDesk -> accepted; training.py -> exit3. The new test covers a nonzero query status.

3. **Resolved, scope mismatch:** the original plan's `use_warp:true` bound the runner flag but omitted the separate `VNEXT_WARP` renderer/integrator setting. The final plan and measurement scopes include `vnext_warp`, passed from the actual launcher environment via a CLI limited to 0/1. The helper rejects a renderer mismatch; tests contain matching and mismatching renderer controls.

## Arithmetic, provenance, and guard assessment

The fixed 350 MiB cap is removed. Acceptance uses current measured whole-GPU baseline plus a finite positive planned increment, with total <=7444 MiB or the selected stricter positive limit. The planned increment must cover the evidence's positive measured whole-GPU peak minus its measured display baseline, and evidence must explicitly include the first PPO update. Plan and evidence SHA-256 values are recorded alongside the resolved evidence path, basis, scope, and measured increment.

Scope requires route motion, observation schema v2, actor vector 40, 128 environments, runner use_warp true, the requested 2048/1024 minibatch, and the actual vNext renderer. Missing plans, incompatible evidence, unreadable memory, multiple GPU memory rows, competing compute processes, or query failures reject the launch. Tests include positive controls, the exact cap boundary, static-B0 evidence rejection, malformed increments, evidence hash changes, wrong scope, and first-update rejection.

The source/preregistration/PYTHONPATH entry remains in the launch path. Disk checks, NavRL concurrent-training exclusion, runtime VRAM guard parameters, OOM handling, host-fault checks, caps, and preregistered minibatch fallback remain present. Review did not re-execute those unchanged runtime mechanisms.

The helper validates declared measurement/provenance fields and arithmetic; it does not independently establish that a JSON record came from an eligible, fault-free B0 run on the intended source/configuration. Its returned `PLANNING_CHECK_ONLY` qualification correctly retains B0 scope/source review and run approval as separate prerequisites. The supplied tests use explicitly synthetic CPU fixtures. Historical static B0's 6920 MiB increment is neither an automatic fallback nor moving/schema-v2 qualification. A new eligible moving/schema-v2 B0 and its source/configuration review remain required before C1 readiness can be considered.

## Independent validation

No GPU, actual nvidia-smi, training, heavy suite, commit, or repository mutation was performed. Tests that create temporary files were not independently run because the reviewer was restricted to writing this report. The author's reported focused 12-test PASS was not substituted for independent execution.

Independent no-write CPU checks performed:

- `bash -n tools/train_vnext_c.sh`: exit0.
- Actual shell compute-query block with mocked shell-function telemetry: the four cases and return codes recorded above.
- Actual launcher `b0 --preflight-only` with a plan-path sentinel: exit0, preserved local path, no exported `VNEXT_VRAM_PLAN`; no disk/GPU preflight or launch executed.
- Actual helper executed with in-memory read fixtures: 590+6800=7390 accepted; 590+6854=7444 accepted; 591+6854 rejected; stricter7443 rejected; increment6799 below measured6800 rejected; wrong renderer rejected; missing first-update inclusion rejected; static measurement scope rejected. Synthetic values are test data, not measurements.

## Git Traceability

Branch: `vnext/dev`. Base/HEAD: `92322e8cb3f426bb8039cc8e3eaa421659d541a3`. New commit: none. Reviewer changed only this external report. Reviewed source remains dirty under its authors' ownership; other dirty paths are outside scope. Tests: limited no-write CPU checks above; no full-suite PASS claim. Remote Push: NO. Main Merge: NO. Raw/Checkpoint Integrity: no raw data, checkpoint, preregistration, or recorded result was changed.
