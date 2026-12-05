# Independent T0 contract review — 2026-12-05

Reviewer: `/root/t0_independent_contract_review`; model: UNKNOWN; usage: USAGE_UNKNOWN. Fresh source reconstruction, read-only. Scope: pinned source `/home/fair/motar_tmp/vnext_student_20261205/pin_033f5aa6`, identified by its existing pin path. No imports, tests, simulation, NPZ decoding, checkpoint loading, GPU work or large-file hashing. Source and running experiment were not changed. This report is a static audit, not a new measured outcome.

**Static diagnosis: PASS (structural proof found). T0 as a controlled no-GT-information ablation: FAIL. The claim “GT target information is required for completion” is NOT_ESTABLISHED by T-versus-T0.**

## P1: T0 cannot produce SUCCESS through the recorded evaluation path

Source references below are relative to the pinned root.

1. `tools/vnext_student_imitation.py:214–218`: T uses `TeacherConfig()`; T0 differs by `gt_target_modes=()`.
2. `motar_vnext/imitation/privilege.py:81–96`: `use = mode_in(mode, self.gt_target_modes) & confirmed`. For the empty allowed-mode tuple, `used_gt` is always false. Returned position/velocity fall back to the deployable track and acceleration to zero. Thus no GT target value is selected for control through these accessors.
3. `motar_vnext/imitation/teacher.py:211–229`: despite the deployable track possibly being confirmed, the wrapper passes **`confirmed=used_gt`**, not `pipe.modes.confirmed`, to `PrivilegedTeacherA.act`.
4. `motar_vnext/planner_a.py:986–994`: core `known = tracking_mode & confirmed`; therefore T0 `known` is false. The latch is cleared with `self.latched &= FINAL & known` and can only be set with a trigger containing `known`. T0 teacher latch is identically false, including on a perfect confirmed, visible, unclipped, stationary-relative track at 0.55 m. The same `known` also disables trailing-approach use (`1015–1017`), so this ablation changes more than the state estimate's precision.
5. `tools/vnext_student_imitation.py:889–909`: teacher0 evaluation uses no student and beta=1. `imitation/dagger_batched.py:64–95` creates the audited GTView with T0's empty mode tuple; GPU teacher subclass only overrides reach-grid construction (`gpu_port.py:715–741`), so the audited act remains inherited. No-student evaluation produces all-true `exec_t`/teacher mask and forwards `tout.latched` and `tout.known` in `BenchRequest`.
6. `bench_batched.py:638–649`: the teacher oracle carries that mask and false latch; `allow_latch = ~teacher_mask` disables the deployable STOP-HOLD latch for these teacher rows. `gpu_port.py:422–451` masks the deployable latch and substitutes the teacher latch. `gpu_port.py:566` publishes this as `finfo['d_latch']`; `bench_batched.py:649,753–755` supplies it to outcome judgement. Dispatch is the batched pipeline (`bench_batched.py:473`; `gpu_port.py:663–670`; `pipeline.py:458–467` delegates to `_command`).
7. `outcome_reward.py:267–283`: new-rule SUCCESS requires `follow = base & latched & unclipped & ...`. With false latch every step, `follow`, entry and holding are false; hold stays zero and cannot reach positive `hold_steps_needed` (`203–215`). Default `hold_entry_r_m=0.60`, hold=1 s and dt=0.1 select this rule (`59–69`). This is independent of pose error, visibility, target speed or actual distance.

Therefore the fixed T0 teacher evaluation has no SUCCESS path. Its zero success cannot identify which physical/perceptual limitation would prevent an otherwise enabled deployable hold. This does not prove the student would succeed after a wiring repair. The beta=0 student arm uses an all-false teacher mask and **does retain its own deployable latch**; the structural T0 impossibility must not be generalized to every student rollout.

## T/T0 is also a bundled privileged-state comparison

`gpu_port.py:512–521` uses `oracle['teacher_known']` for GT target replacement and zero target sigma in the teacher's R6 filter. T0's known=false selects track state/sigma; T selects GT state/zero sigma in allowed confirmed modes. Both still use the teacher filter configuration and GT map correction in SEARCH (`teacher.py:207–209`; defaults `35–43`). Consequently T0 means “no selected GT target state”, not “fully unprivileged teacher”. The observed T/T0 difference bundles planner/latch eligibility, trailing-approach eligibility and filter target-state precision/uncertainty. No isolated sensor-information causal effect is established.

## What existing records can and cannot show

`tools/vnext_student_imitation.py:501–507` retains per-environment terminal outcome/time, first detection/FINAL time, end mode, intervention/scan/alive counts, minimum clearance/range, route exclusions and scene digest. It does **not** retain per-step GT/track error, relative velocity, executed latch, box clipping, detection/visibility, outcome hold counter or FINAL abort cause. Even `latched_steps` returned by bench (`812`) is omitted from `per_env`; probe override bits are sampled instead.

`dagger_batched.py:98–144` stores sampled actor observation, teacher action, mode, IDs/time-step, privilege and executed override flags. `dataset.py:41–57` confirms no GT state/judgement telemetry is in the shard. Actor vector (`obs_builder.py:58–78`) contains estimated track position/velocity and covariance, last box range/clipping and detection age, ego velocity, mode and previous deployable latch. It is not an exact GT error trace. `PROBE_STRIDE=20` as called at `vnext_student_imitation.py:908–909` means samples 20 steps apart (2 s at dt=.1), too coarse to reconstruct ten consecutive hold steps. The actor's latch field is read before this step's command; executed-latch override bit is a distinct after-command observation.

Read only the existing small `run_T1/eval_T0/eval.json` header/summary: declares probe schema `vnext-imitation-v1`, stride20, 30,427 rows and the above 14 fields; NPZ bytes were not opened or hash-verified. It declares 0/512 and 0/510 successes, yet FINAL was entered in 358 and 349 episodes respectively. Those declarations are compatible with the static defect; they are not independently recomputed raw counts. SAFE_MISS does not require the success latch (`outcome_reward.py:289–302`), so its nonzero count does not falsify this diagnosis.

## Discriminating controls / falsifiers after the active run ends

No controls below were run here. Preserve the fixed historical experiment. Any teacher/filter/rule repair needs a user decision; no proposed repair is authorization.

- Bounded synthetic positive/negative: identical perfect confirmed FINAL track, non-clipped detection and settled velocity at 0.55 m. Reconstruct T and T0 teacher outputs, requester/command routing and OutcomeTracker, rather than only testing a detached boolean formula. Under fixed source T can latch and complete; T0 cannot. The T positive control must genuinely reach SUCCESS, not merely assert the negative T0 case.
- A true T0 teacher-latch=true or SUCCESS record from the **same verified fixed source**, default outcome contract and beta=1 teacher path would falsify this reachability proof and require tracing alternate hooks/mutations. A student beta=0 success or legacy outcome configuration is not that falsifier.
- To assess information sufficiency after user-authorized separation of “confirmed track” from “GT used”, a no-GT target controller must retain valid latch and approach eligibility. Matched, clean reruns could then test completion. A successful no-GT run would refute “GT is necessary” in that scope; continuing failure would still need per-step errors/hold-predicate decomposition to distinguish estimator quality, clipping/FOV, aborts, relative speed and filtering. Neither statistical T/T0 significance nor offline imitation MSE repairs the current confound.
- Needed future diagnostic telemetry: per-step pre/post motion timestamps, mode/confirmation, used-GT/known, teacher and deployable/executed latch, true and estimated relative position/velocity, raw detection/clipping/FOV/occlusion, requested/executed command and filter reason, each success predicate and hold counter. These must remain evaluation-only, never actor inputs. Existing probe alone cannot recover them.

## Limits / integrity

Pin identity is reported by its path; no independent full-tree/hash/runtime import provenance was established in this static phase. The proof applies to the inspected fixed source and declared default settings; actual output byte/provenance validation remains with the root's post-TRAIN_EXIT audit. No claim that physical tracking is adequate, no new experiment, no source repair, no repository write, no commit/push/merge. Running training PID592910 and TensorBoard untouched.
