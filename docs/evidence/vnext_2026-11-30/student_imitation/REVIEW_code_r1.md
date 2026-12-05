# REVIEW r1 — student imitation driver and batched requester hooks (uncommitted diff on vnext/dev @ b004cdad)

Reviewer: Claude Code subagent, model Opus 5.5 (claude-opus-5-5), fresh context, read-only. Date 2026-12-05.
Scope: `motar_vnext/imitation/dagger_batched.py` (diff), `tools/run_tests.py` (diff), new `tools/vnext_student_imitation.py`,
`tests/test_vnext_student_{batched_hooks,batched_isolation,gt_ast,driver}.py`, against
`docs/evidence/vnext_2026-11-30/student_imitation/PLAN_STUDENT_IMITATION_2026-12-05.md` (§1.3, 3, 5, 7, 8, 12).

## Verdict: FAIL (1 P1)

The observation contract holds in the new code. The P1 is a resource-safety stop rule (§8.1 / §12.5) that is silently
not enforced: the driver's watchdog thread dies on start.

## P1

**P1-1 Watchdog never runs; §12.5 limits (GPU > 7.0 GB, MemAvailable < 3 GiB, RSS > 15 GiB, disk < 2 GB) are not
enforced, and receipts record a fake peak.** `tools/vnext_student_imitation.py:321` sets `self.run = run` (a Path) and
`:327` sets `self._stop = threading.Event()`. Both shadow `threading.Thread` methods: `Thread.start()` calls
`self.run()` → `TypeError: 'PosixPath' object is not callable`; the daemon thread dies with a stderr traceback and the
run continues unguarded. `self._stop` also shadows `Thread._stop`, so `is_alive()`/`join()` raise. Reproduced on CPU
(scratch script): thread exception `TypeError("'PosixPath' object is not callable")`, no ABORT file although
`min_avail_gib=1e9` should abort at once, `peak` stays `{gpu_used_mb: 0, rss_gib: 0, min_avail: inf, min_disk: inf}`
which `clean_nan` writes as 0/None into `watchdog_peak` of every receipt (silently wrong record).
Fix: rename the attributes (`self.run_dir`, `self._halt`), update `run_check`/`run()`; add a CPU test that starts the
thread with an impossible limit and asserts the ABORT file appears and the process exit path is taken (patch
`os._exit`), plus a positive control (normal limits → no ABORT, peak > 0 after a sample).

## P2

**P2-1 UNSAFE_STUDENT stop still runs S6 and may select the unsafe iteration as best.** `run_dagger` updates `best`
(`:1252`) before the halt test (`:1265`), and `cmd_train` runs S6 whenever `best_ckpt` exists (`:1161-1172`). Plan §8.3
says "Stop DAgger and diagnose" for an unsafe student; continuing to S6 spends the last DEV-eval look (D8) on a
checkpoint from a stopped, possibly unsafe lineage. Fix: on `halt == "UNSAFE_STUDENT"` skip S6 (record
`DAGGER_STOPPED_UNSAFE`), and exclude a halting-unsafe iteration from `best`.

**P2-2 Student arms are always labelled by teacher T, even when D2 chose T0.** `teacher_cfg("student")` returns
`TeacherConfig()` (`:213`), used by `run_eval_arm` (`:872`) for S4/S6 and by `cmd_eval` (`:924-927`, which also records
T's `teacher_id`). In `cmd_train` the S4/S6 records carry the chosen teacher's `teacher_id` (`:1153`, `:1170`) while
their on-policy MSE is against T — record and labels disagree when D2 = T0 (§12.4, §2.3 "fidelity always against the
same teacher_id"). Outcomes are unaffected (β = 0, `mask_hint="none"`, teacher never executes). Fix: pass the chosen
teacher config to student arms (`run_eval_arm(..., tcfg=tc)`) and in `cmd_eval` add `--label-teacher {T,T0}` read from
D2.json.

**P2-3 Missing D2.json silently selects T.** `:1019` defaults to `{"chosen": "T"}`. §12.4 requires the choice to be
recorded before S1-data. Fix: refuse to start `train` without `RUN/D2.json` unless `--teacher` is given, and record
`override` in bc.json (already done for `--teacher`).

**P2-4 Launcher timeout shorter than the train process.** §12.9 runs `train` (S1 data + S3 + S4 + S5 + S6, plan §4:
≈ 6–7.5 h GPU) through `gpu.sh` with the default `TMO=18000` s (5 h, §11 launcher). The timeout would SIGTERM the
process inside DAgger; Python's default SIGTERM handler exits without the `except BaseException` path, so no
`train.json` receipt is written. Fix: set `TMO` ≥ 36000 for `train` in the run command, and install a SIGTERM handler
that raises `SystemExit` so `finish_train` records the stop.

**P2-5 Hook/twin coverage gaps worth closing before the long run.**
(a) N1 positive control 1 (`tests/test_vnext_student_batched_isolation.py:93-96`): when OBSERVE/FINAL states exist at
β = 0 but no label differs, the test silently falls back to the β = 1 twin instead of failing. The plan allows the
fallback only when no OBSERVE/FINAL state is reached. Fix: `if gm.sum() > 0: assertGreater((diff & gm).sum(), 0)` else
fallback. (b) The CPU hook test `test_hook_reaches_teacher_only` has no label-change positive control (only the call
count); add an assertion that at least one label differs (or rely explicitly on N1 and say so).

## P3

- P3-1 GT-level refusal (N3) is not in the driver path: `Collector.batch` calls `BBB.run_batch_batched` directly
  (`:531`), bypassing `collect_batched`'s check. CLI choices limit levels to R6/OFF today; add
  `if level in SF.GT_LEVELS or level == "R6_ORACLE_L": raise` in `Collector.batch`.
- P3-2 Prefetch key/scene check: `run_batch_batched` validates `num_envs/env_offset/steps/seed` of a prepared scene but
  not `num_bars` (`bench_batched.py:406-408`). Keys `(seed, bars, offset)` are correct today; add
  `prep["scene"].bar_xy.shape[1] == bars` in `Collector.batch`.
- P3-3 `dagger_best.pth` is not exclusive: if it exists it is kept even when a resumed run selects a different source
  (`:1291-1294`). Compare its sha256 with the selected source and refuse on mismatch.
- P3-4 Evicted counts per iteration (§12.5) are not recorded, only `evicted_total`. Record
  `bincount(buf.data["iteration"][buf.indices()])` per iteration row.
- P3-5 Resume edge cases: crash before `bc.json` → `prev["bc"]` KeyError (`:1077`); resume after S6 → `mkdir(exist_ok=False)`
  error (`:1169`); a re-run without `--resume` after a watchdog `os._exit` fails at `bc_best.pth` (xb) only after the
  ~45 min collection. Check these preconditions at start.
- P3-6 Probe shard teacher identity is not checked against the chosen teacher (N3 "refuses a buffer whose teacher_id
  differs"); store `teacher_id` in the shard `extra` and verify on load (`:1072-1074`, `:921-922`).
- P3-7 Report: `(d["intervention_share"] or 0)` treats a missing share as passing (`:1333`); `None` rates raise
  TypeError. Treat None as NOT_RECORDED → FAIL/NOT_EVALUABLE. `eval_SOFF` is paired with T, plan §11 pairs it with
  eval_S (descriptive only).
- P3-8 `cmd_eval`/`cmd_calib` write no receipt on an exception (only the log). Wrap like `cmd_train`.
- P3-9 `decide-teacher` does not check that eval_T and eval_T0 share the source SHA and `host_valid`.
- P3-10 N2 scans only callees named `self.student|student|pol|policy`; a call via `model(...)`, `self.model(...)` or
  `ST.StudentPolicy(m)(x)` would not be found. Add those callee forms (and `a2c_network`) to rule (b).
- P3-11 G-BC uses the same validation split for best-checkpoint selection (41 looks) and for the gate; plan-conformant
  (§3.4 "keep the best-val checkpoint") but slightly optimistic; note in the record.

## Checked and found correct

- Observation isolation: student input is only `obs = OB.pack_actor(out.actor)` → `self.student(obs.detach().clone())`
  (`dagger_batched.py:71,77`); `teacher_view_hook` result goes only into `PV.GTView` (`:72`); the driver never calls
  the student (BC/DAgger read obs only from the RingBuffer); stored fields are obs | label | ids | flags. At β = 0
  `mask_hint="none"` so the teacher filter/latch never executes (`gpu_port.py:437-439`, `bench_batched.py:647`). The
  DEV-eval probe is used only for `probe_val`, never in training; eval arms in the train process record into no
  buffer (`probe_buf=None`). Seeds: BC 2101–2104, DAgger 2200+10i+{1,2}, eval 7001/7002 — disjoint.
- Record stride: `rec_keep` masks storage only; statistics use `keep` (`dagger_batched.py:108-123`); defaults keep the
  old behaviour; obs/label/step/episode come from the same stage entry (alignment correct).
- Teacher config: T = `TeacherConfig()`, T0 = `gt_target_modes=()`; pipeline F = R6 + keep-out with old defaults;
  teacher F = `SF.teacher_filter_config(F)` asserted first_order + escape priority + source check (`:233-254`).
- β schedule 0.5/0.25/0.125/0.0625/0…; loop order collect → checks → StopRule → refit; refit skipped on resume when
  `student_iter{i+1}.pth` exists (no double refit); replay loads each saved collecting student and checks every batch
  digest; normalisation frozen in refit (`fit_norm=False`, `model.eval()` in every forward); split by episode hash with
  the same salt for BC and refit (no val→train leakage); checkpoint selection = best mean β = 0 success of the two
  densities on the iteration's own scenes, using the collecting student that produced those outcomes.
- §8.3 checks (unsafe at β = 0 and iteration 1; MSE +50 % twice; −10 pp vs best earlier β = 0 per density), G-BC
  (per-density ≤ 0.5 × own constant, per-mode < own-mode constant, shuffled ≥ 0.9 × const, untrained > BC), D2 rule
  (|Δ| ≤ 5 pp and McNemar p ≥ 0.05 at both densities), §8.4 labels, ROUTE_FAIL exclusion and identical-gid-set
  assertion, intervention share = interv / (alive − SCAN), exact McNemar, paired bootstrap (fixed seed), Wilson.
- Capacity rule min(2.2 M, 1.6 M, (MemAvailable − 12 GiB)/4570); exclusive creates for receipts, eval dirs, D2,
  bc.json, checkpoints (`xb`), probe shard; REPORT falls back to a timestamped name.
- Determinism: TF32 off after the rl_games import and asserted per batch; cuDNN deterministic, benchmark off,
  `use_deterministic_algorithms(True, warn_only=True)`, `CUBLAS_WORKSPACE_CONFIG` set before CUDA init.

## Tests run (CPU only, `CUDA_VISIBLE_DEVICES=""`, cores 6-11)

`python -B -m unittest -v test_vnext_student_gt_ast test_vnext_student_driver test_vnext_student_batched_hooks
test_vnext_student_batched_isolation` (from `tests/`): 16 tests, OK (2 skipped: N1 GPU_REQUIRED), 1,261 s
(the CPU hook tests are slow). The full PUBLIC_CPU suite was not run. The watchdog defect was reproduced with a scratch
script outside the repository.

## Not checked

- N1 on CUDA (GPU_REQUIRED; GPU left to the other job). Bit-exact CUDA repeat, VRAM and throughput (S1's job).
- `prepare_counter_scene` independence from filter level beyond reading its source; `OR.summarise_contacts` on
  filtered tensors; rl_games RunningMeanStd internals beyond `student.py`.
