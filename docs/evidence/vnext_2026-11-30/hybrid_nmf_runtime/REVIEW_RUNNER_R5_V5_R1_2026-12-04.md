<!-- Verbatim copy of the independent runner review of runner_r5_v5_r1.
Source: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5_r1/REVIEW.md sha256 0fc1403c1e22d024306d1862cec7a6051cfb2c358eea1498f4dcd36532a9bd4f
Log sums: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5_r1/SHA256SUMS_logs sha256 c2759e879ec57d9d8b8647d9bb7971d09c4e91b3e665018e0dda0758dd9f760f
Reviewer: Claude Code (Opus 5.5, claude-opus-5-5), fresh-context read-only subagent. Verdict PASS_WITH_LIMITS. -->

# Independent review: runner_r5_v5_r1 (source_exec `__main__` fix) before relaunching phase 1

Date: 2026-12-04. Reviewer: Claude Code (Opus 5.5, claude-opus-5-5), a fresh-context reviewer subagent working
read-only. This is the same reviewer who wrote the runner_r5_v5 review. Usage: USAGE_UNKNOWN.

Subject: `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5_r1`, manifest sha
`4de7bbcd0c7d75c078e283bce963b1d0dc19c7d73a33a7f373113da9c0e52a51`. Its parent is runner_r5_v5 (manifest 10cb562a…).

Host rules followed for every check:
- CPU cores 20 and 21 only (E-cores), nice 10, VM caps, `timeout -k`, CUDA hidden, no GPU.
- Kernel fault count 0 → 0.
- runner_r5_v5 and runner_r5_v5_r1 were byte-identical before and after (`gens_before/after.sha256`).

Cores 20 and 21 were shared with another session's nice-19 `gen_cache.py` jobs pinned there. Wall times below are
therefore inflated; I use CPU seconds where it matters.

## Correction to my runner_r5_v5 review

My earlier PASS_WITH_LIMITS missed the real defect. I checked entries only with `--help`, no-argument runs and dry
runs, and none of those ever pickled a `__main__` function through a real `mp.Pool`. The lesson applied here: every
stage the phases run was exercised for real on CPU, end to end, except the CUDA parts.

## Verdict: PASS_WITH_LIMITS

- **Phase-1 relaunch may proceed** under these conditions:
  - use a new, non-existing root;
  - `launch_stage.sh` points `RUN` at runner_r5_v5_r1 and names this review;
  - the host is idle enough for the runner's own preflight (load1 ≤ 2.0).
- No change to runner bytes is required for phase 1.
- One phase-2 risk (P2-1, evaluation cap) must be measured, and if necessary amended, before `phase2_full_dev.py
  execute`.

## 1. The fix itself

**Diff.** Only `source_exec.main` changed. The verified entry bytes now run in `types.ModuleType('__main__')`,
registered as `sys.modules['__main__']`.

The guard order is unchanged:
1. runner approval and the HERE finder are installed at import;
2. `install_guard` checks the binding, the `NMF_ROOT`/`WM0_ROOT` equality, the snapshot digest and the
   protected-root finder;
3. the entry must be in the approved map and match its digest;
4. only then does the new code run.

The original source_exec module stays reachable as `sys.modules['source_exec']` (aliased at import). Its finders
stay on `sys.meta_path`.

**Controls I re-ran myself** (`controls_review.py` → `controls/CONTROLS_REVIEW.json`):

| control | result |
| --- | --- |
| K1: real `vnext_nmf_gen.py` via the r1 source_exec, Pool workers 2 (train 106000–106001) | rc 0; 2 scenes, 4 episodes, 0 errors |
| K2: same command via the parent runner_r5_v5 | rc 1, `PicklingError … attribute lookup work on __main__ failed` (defect reproduced) |
| K3: tampered approved entry in a clone; untampered clone | refused (`runner approved source drift`); untampered runs |
| P2: inside an entry | `__name__ == '__main__'`; `sys.modules['__main__'].__dict__ is globals()`; `source_exec` in `sys.modules`; 2 `SourceOnlyFinder` on `meta_path`. An unapproved `.py` file in the runner dir is refused at start |
| P1: fork Pool with a worker function and a class defined in `__main__`, with instances returned by reference | `RESULT [1, 4, 9] fork` |
| spawn Pool, forkserver Pool, spawn `Process()`, `ProcessPoolExecutor(mp_context=spawn)`, forkserver with `set_forkserver_preload([])` | 5/5 refused with the source_exec message. The entry ran exactly once in each case: no child re-ran it |

**Is the `get_preparation_data` override sound and complete?** It is sound for every stdlib path that would
re-run the entry:
- `popen_spawn_posix._launch` and `popen_forkserver._launch` both call `spawn.get_preparation_data` through the
  module attribute, and `forkserver.ensure_running` also calls it when preloading;
- `concurrent.futures` and `torch.multiprocessing` go through the same Popen classes;
- the patch is process-wide and is inherited by fork children.

It is not complete against an entry that deliberately restores the attribute, or that re-executes itself through
`subprocess`. That is outside this integrity threat model, and no NMF entry does either. Only `vnext_nmf_gen.py` and
`vnext_nmf_eval.py` use multiprocessing, with the default fork start method. CUDA children use no Pool.

**Manifest and publication.**
- 13 files are byte-equal to the parent; only `source_exec.py` (e136c1ad…) and the manifest differ.
- All 14 manifest hashes verify.
- `code_revisions` records the previous and new source_exec sha, the failure receipt and log, and the diff sha.
- `derived_from.review_sha256` equals my previous REVIEW.md (27f1227c…).
- The parent manifest sha matches. Publication used `renameat2(RENAME_NOREPLACE)`, and the parent is unchanged.
- `STAGING_CODE_BINDING.json` is not copied. That is fine: the manifest exists, so the bootstrap never reads it.
- My checks: `verify_frozen` passes with manifest 4de7bbcd; generator gate ACCEPT_WITH_LIMITS over 2052 seeds; A4
  matches; tools (gate 3ab38d9a, analyzer 3107dc08) match; the real `bind_env --compare` through the r1 source_exec
  gives PASS, drift [] (`bindcmp.log`).
- Documented suite rerun: 107 tests, 104 PASS, 2 FAIL, 1 SKIP. These are the same two KNOWN_STALE_TEST_ORACLE
  failures as before (`suite_r1.log`).

## 2. End-to-end CPU smoke of everything after phase-1 data (`smoke_e2e.py` → `smoke/SMOKE_RESULT.json`)

The smoke used the generation's real orchestration: `R.Supervisor`, `R.run_unit` (journal kernel checks),
`guarded_python_argv` → r1 `source_exec`, `child_env`, and the real phase functions. I patched only the cores
(20/21), the data core (20), and `ARM_DEVICE`, which I set to cpu for every arm because no GPU was allowed.

| stage | what ran | result |
| --- | --- | --- |
| E1 | `P1.data_body`: exact production gen/shard_check argv (101500–101507 / 200150–200153, workers 1) | DATA_READY; train 8 episodes (m1 4, m2 4), val 8 (4/4); gen 32.6 s / 14.3 s |
| E2 | `device_probe.py --device cpu` (real) | PASS; the same provenance checked as cuda gives 3+ problems (negative control) |
| E3 | the six arms with `P1.train_command` (phase-1 flags) via `nmf_timed_train`, two lanes; `done` = `P1.check_arm` + `P1.timing_record` + `P1.covered` | 6/6 completed, step 2, covered (train m1 3 / m2 4 after warm-up; val 4/4); warm-up recorded; timing receipts accepted |
| E4 | timing extracted exactly as `P2.load_receipt` does, then `P2.budgets` | arithmetic runs. On CPU-trained VI arms it refuses (B 20–25 ks > 16200), as designed. Not a prediction: the GPU port projects about 3.5 ks per VI arm on CUDA |
| E5 | `nmf_checkpoint_preflight.py` (`P2.preflight_command`) | PASS, 6 arms |
| E6 | `vnext_nmf_eval.py`, all 10 arms, workers 2 (learned arms loaded, fork Pool), test_ho 401000–401003 and test_id 301000–301001; `P2.check_eval` with the base shifted by +1000 | PASS 4/4 and 2/2 records, 0 problems |
| E7 | analyzer on both splits; collision gate | analyzer OK. The gate **correctly REFUSED** because the seeds are not 400000–400299 (my seeds were out of range on purpose) |
| E7b | **synthetic fixture** (`gate_fixture.py`): the 4 real records copied onto seed labels 400000–400299; real analyzer, then real gate | gate EVALUATED (the verdict is meaningless, fixture only). Changing one hyb collision count → REFUSED (summary/record cross-check) |

The only parts of phase 1 and phase 2 that no control has run are the CUDA paths:
- the CUDA device probe;
- `configure_device('cuda')` under source_exec with a 32 GiB `RLIMIT_AS`;
- `torch.cuda.synchronize` probes in `nmf_timed_train`;
- CUDA provenance acceptance;
- loading a CUDA-trained checkpoint on CPU.

Each has supporting evidence:
- P22 ran CUDA training under the same 32 GiB cap.
- The GPU-port smoke shows the device name "NVIDIA GeForce RTX 3070" and the TF32/determinism flags exactly as
  `CUDA_FLAGS` requires.
- The GPU-port timing ran all six arms' backward under deterministic mode, including hyb_unif and hyb_nores.
- `_atomic_save_weights` moves tensors to CPU before saving.
- `load_models` uses `map_location='cpu'`.

The phase-1 train stage runs the probe first and fails closed, so these stay NOT_TESTED until its receipt shows them.

## Findings

**P0 / P1:** none for phase 1.

**P2-1: the phase-2 test_ho evaluation may exceed its 18000 s cap.**

Evaluation throughput at full scale has never been measured. The 2026-12-02 attempt produced zero evaluation records.
The cap allows 120 s per scene per worker (300 scenes, 2 workers).

Measured with the smoke checkpoints (`eval_cost_bench.log`, CPU seconds, E-core 21):
- easy scenes, where detection is fast: about 148 CPU-s per scene, of which orc_gen is about 50 s and each VI arm
  20–24 s;
- the two scenes that ran to the 90 s M1 cap: about 585–616 s wall in the contended smoke, roughly 420 CPU-s.

The E-core to P-core factor, from the same hyb validation episodes compared with the GPU_PORT P-core reference
(m1 5.16 s vs 1.54 s; m2 1.50 s vs 0.65 s), is about 2.3–3.4×. That projects about 45–65 s per easy scene and
about 125–180 s per capped scene on production P-cores 12 and 14. With a realistic mix, the 18000 s cap is
borderline.

The cost depends on detection times, so better-trained models may be cheaper. A failure here would come only after
about 4–6 h of training and would void the unit (FAILED_PHASE).

Required before `phase2_full_dev.py execute`:
1. Measure the eval cost on core 12 with the phase-1 calibration checkpoints, on about 6 out-of-range seeds. This is
   CPU only, about 15 min.
2. If the projected test_ho time exceeds about 0.7 × 18000 s, write a dated A6 that raises the eval caps and/or
   workers, and rechecks the 86400 s unit sum, before any phase-2 output exists. The runner's `EVAL` constants are
   frozen code, so this needs a new generation and review.

test_id (90 scenes, cap 7200 s) projects to about 3.8–5.6 ks, which is fine. Phase-2 data generation (1500 seeds,
cap 7200 s) projects to about 3.75–5.3 ks, from the scan's 2.49 s mean per seed and the phase-1 measurement.

**P3-1: the override's scope** is correct for its threat model; see section 1. Do not describe it as preventing
deliberate subprocess re-execution.

**P3-2:** the same two stale test oracles remain. Manifest `test_command` is still the old one (CPU2). Record that
the evidence for this generation is the producer's record plus this review.

**P3-3: launcher.** `launch_stage.sh` hard-codes `RUN=…/runner_r5_v5` and names the old review (27f1227c…). Both
must be updated, using a new file or a dated copy. The previous phase-1 root exists, so use a new root.

At review time load1 was about 5–6, from other sessions' jobs on cores 6/7 and 19–21. The runner's preflight
(load1 ≤ 2.0, idle target cores) will refuse until the host is quieter. Do not override this: it also protects the
calibration timings that the phase-2 budgets come from.

**P3-4:** The synthetic gate fixture's SUPPORTED output is meaningless, because the records are replicated. Never
cite it.

## Files

- `controls_review.py`, `controls/` (CONTROLS_REVIEW.json and logs)
- `smoke_e2e.py`, `smoke_e2e.log`, `smoke/` (SMOKE_RESULT.json, the receipts and the toy checkpoints)
- `gate_fixture.py` / `.log`, `gate_fixture/`
- `eval_cost_bench.py` / `.log`
- `bindcmp.py` / `.log`
- `suite_r1.log`
- `gens_before/after.sha256`, `kernel_before/after.txt`
- `SHA256SUMS_logs`

`suite_tmp/` (34 MB) holds synthetic fixtures and is not evidence. It can be deleted by the user.
