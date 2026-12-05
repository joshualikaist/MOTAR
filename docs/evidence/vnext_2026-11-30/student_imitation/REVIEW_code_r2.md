# REVIEW r2: student imitation driver, batched hooks, deterministic belief (uncommitted, vnext/dev @ b004cdad)

Reviewer: Claude Code subagent, Opus 5.5 (claude-opus-5-5), read-only, 2026-12-05. Inputs: `tracked_r2.diff`, the
untracked driver and tests, CUDA evidence in `~/motar_tmp/vnext_student_20261205/s0/` (read only), plan §12.

## Verdict: PASS_WITH_FINDINGS (0 P1, 2 P2)

## r1 findings: status

| r1 | Status | Evidence |
| --- | --- | --- |
| P1-1 watchdog dead | FIXED | `run_dir`/`_halt` (`vnext_student_imitation.py:324,330`); `DriverWatchdogTest` ran OK on CPU: ABORT written for the impossible limit, none for normal limits, peak > 0 |
| P2-1 UNSAFE → S6 | FIXED | best only when `halt is None` (`:1316`); `DAGGER_UNSAFE_STUDENT` returns before S6 (`:1199-1201`) |
| P2-2 student labels by T | FIXED | `label_teacher` required for student arms (`:882-885`); train passes the D2 choice (`:1189,1211`); `cmd_eval` reads D2/`--teacher` (`:930`) and records that teacher's id (`:947`) |
| P2-3 D2 missing | FIXED | `:1048-1053` |
| P2-4 timeout / SIGTERM | PARTLY: see P2-1 below | handler at `:1452-1453`; `gpu.sh` default `TMO=36000` |
| P2-5 N1 fallback; hook spy | FIXED | `test_vnext_student_batched_isolation.py:95-98`; the GTView spy asserts the +2 m shift reaches GTView only (`test_vnext_student_batched_hooks.py`) |
| P3-1 GT levels | FIXED `:517-518` |  |
| P3-3 dagger_best hash | FIXED `:1344-1345` |  |
| P3-4 eviction | FIXED as eviction volume per iteration (`:1282`). It is not a count per source iteration, which is acceptable |  |
| P3-5 resume preconditions | FIXED (bc.json check `:1054`, S6 skip if done `:1209`) |  |
| P3-7 report None / SOFF pairing | FIXED `:1370-1376,1391-1393`; share from raw sums `:1273-1278` |  |
| P3-8 receipts on error | FIXED for calib/eval |  |
| P3-9 decide-teacher checks | FIXED `:959-963` |  |
| P3-2 prep bar count, P3-6 probe teacher_id, P3-10 N2 callee forms | OPEN (minor, unchanged) |  |
| smoke gate bypass | OK: `--smoke-ignore-gate` refused without `--allow-dirty` (`:1180-1182`), and a dirty tree is the smoke case only |  |

## DeterministicPresenceBelief (`gpu_port.py:340-399`, switch at `:416-417`)

The equivalence argument holds.
- **Original.** `zeros.scatter_add_(1, bi, ab).scatter_add_(1, ai, ba)` (`belief.py:168`). On the CPU the
  dim-1 scatter iterates each row's index in ascending edge order; rows run in parallel, and the per-row order is serial.
  The expanded-index fast path is only for dim 0. So cell c accumulates `0 + ab[e]` over {e: b[e]=c} in ascending e,
  then `ba[e]` over {e: a[e]=c} in ascending e.
- **New.** `_incidence` lists exactly that sequence: b-side columns e, then a-side columns E+e, both ascending. It sums
  `incoming = 0 + src[inc[:,0]] + src[inc[:,1]] + …`, the same left fold in the same order.
- **Padding.** It points at a zero column, so it adds `+0.0` last. `x + 0.0 == x` bit for bit, except for `x = -0.0`.
  A -0.0 cannot arise here: `ab = p·allowed·weight` with `p = exp(·) ≥ 0`, `allowed ∈ {0, 1}` and `weight > 0` gives
  +0.0 or a positive value; the fold starts at +0.0; NaN and Inf propagate identically. Every grid cell has ≥ 2
  incident edges, so K ≥ 2.
- **Degree.** The degree is still a float `scatter_add_`, but its terms are 0/1 with sums ≤ 4, so it is exact in any
  order. `stay` and `p * stay + incoming` are unchanged.
- **Measured.**
  - `DeterministicBeliefTest` passes (bit-equal on the CPU, 1 and several substeps, with a non-vacuous perturbation).
  - The whole `test_vnext_gpu_port` passes (12 tests), including the Level A legacy byte-equality, which runs the
    batched pipeline against `bench.run_batch`.
  - On CUDA, `diag_twin4.log` shows two N = 64, 600-step β = 0 runs with 0 of 37,917 differing obs rows and labels
    (previously 37,443 differed). The teacher-shift twin B kept obs identical with 1,713 label rows changed (a positive
    control). `n1_run3.log` passes N1 on CUDA.
- **Other float atomics in the batched path.** I grepped `motar_vnext/*.py` and `imitation/*.py` (excluding
  nmf/opt_belief) for `scatter_add_`, `index_add_`, `accumulate=True`, `scatter_reduce`, `put_`, weighted `bincount`
  and `histc`. The remaining ones are integer (`local_map.py:151,159` int32 counts; `dagger_batched.py:116-117` long
  counts) or idempotent (`gpu_port` `index_fill_`, and `belief.py:132` bool `scatter_` with unique in-grid indices plus
  a dummy slot). I found no other float atomic.
  - Not verified on CUDA: the β = 1 teacher path at 205 bars over 600 steps (see P3-1). The smoke `calib` repeat (N = 8,
    30 steps, β = 1, 20 bars) was identical.

## P2

**P2-1 The receipt can still be lost on a timeout.** `finish_train` (`:1225-1230`) calls `pf.close()` →
`ProcessPoolExecutor.shutdown(wait=True)` before `rc.finish`. During collection the prefetch worker is almost always
preparing a scene (124 s up to ≈ 8 min at N = 512). After SIGTERM, `timeout -k 30` SIGKILLs the process before the
shutdown returns, so no `train.json` is written. The same order applies on any exception. Fix: in `finish_train` (and
in the calib/eval error paths) write the receipt first, then close; or on SystemExit terminate the worker
(`for p in ex._processes.values(): p.terminate()`, then `shutdown(wait=False)`).

**P2-2 Record the two deviations before launch.** This is process, not code.
- (a) `torch.use_deterministic_algorithms` was removed (`:265-272`). It deviates from plan §12.3.
- (b) The belief transport changed after the plan's commit. It is numerically identical on the CPU, but CUDA runs now
  differ from every earlier CUDA cohort. Those are the plan's R7 teacher numbers, §3.1 throughput and the port Level B
  records; they are not reproducible byte for byte with this code and stay descriptive.

Both belong in a dated amendment next to the plan (the committed plan is not edited), together with the evidence
(`diag_twin{,3,4}.log`). Also update the `gpu_port.py` module docstring list (`:1-19`), which does not mention
`DeterministicPresenceBelief`.

## P3

- P3-1 The S1 calib gate (§12.9: N = 64, 150 steps, 20 bars, β = 1) is the only reproducibility gate now that
  deterministic algorithms are off. DAgger replay recovery relies on β > 0 student-mixed batches at 205 bars over 600
  steps. Add one calib repeat at 205 bars and one with a student at β = 0.5, or accept a replay digest abort as the
  failure mode (it is fail-safe).
- P3-2 `DriverWatchdogTest`'s "ok" watchdog uses the default limits on live host state: whole-GPU > 7,000 MB through
  nvidia-smi, which ignores `CUDA_VISIBLE_DEVICES=""`, or free disk < 2 GB (8 GB free now). Either makes it write
  `ABORT_ok` and the test fail while another GPU job runs or the disk fills. Pass `gpu_max_mb=inf, min_disk_gb=0,
  min_avail_gib=0, max_rss_gib=inf` to the "ok" instance.
- P3-3 `cmd_report` reads `["eval"]` from `eval.json`. An ERROR receipt (no `eval` key) raises KeyError, and
  `host_valid`/`verdict` of the arms is not checked there. Skip or flag non-DONE or host-invalid arms.
- P3-4 `if __name__ == "__main__": unittest.main()` now sits before the new test classes in
  `test_vnext_gpu_port.py` and `test_vnext_student_batched_hooks.py`. Discovery runs them, but running the file
  directly skips them. Move the guard to the end.
- P3-5 Still open from r1: P3-2 (bar count of a prepared scene), P3-6 (probe shard teacher_id), P3-10 (N2 callee
  forms `model(...)`, `self.model(...)`).

## Tests run (CPU, `CUDA_VISIBLE_DEVICES=""`, cores 6-11, nice 10)

- `test_vnext_gpu_port`: 12 OK (DeterministicBeliefTest and Level A included).
- `DriverWatchdogTest`: OK.
- r1 run of N2, driver helpers and hooks: 16 OK (2 GPU skips). Not re-run in full for r2.

## Not checked

The full PUBLIC_CPU suite, and any new CUDA run (the GPU belongs to the other job). I read the CUDA logs only.
