# Runner r5_v5_r1: source_exec fix after the phase-1 data failure — 2026-12-04

Producer record. It is not a runner review, and the new generation is not yet reviewed. Usage USAGE_UNKNOWN.

## Why

The first real DEV launch on `runner_r5_v5` failed in phase-1 data with FAILED_PHASE (WORKLOG 2026-12-04; DATA_RECEIPT
`0675656b…`). `source_exec.main` ran the verified entry in a plain dict scope named `__main__`, while
`sys.modules['__main__']` was still `source_exec` itself. The entry `vnext_nmf_gen.py` hands its top-level `work`
function to `mp.Pool`, which pickles functions by module name. Pickling therefore failed:
`PicklingError: Can't pickle <function work>: attribute lookup work on __main__ failed`. `vnext_nmf_eval.py` has the
same pattern.

## What changed

A new generation, `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5_r1`, with manifest sha
`4de7bbcd0c7d75c078e283bce963b1d0dc19c7d73a33a7f373113da9c0e52a51`. `runner_r5_v5` and every earlier generation are
untouched (byte-identical before and after).

`rebind.py` cannot change code, so the generation was built by `make_generation.py`. It follows the same discipline:
- it checks the parent's 14 runner files against the parent manifest;
- it copies the 13 unchanged files and the revised `source_exec.py`;
- it writes a new manifest in which only `source_exec.py`'s hash changes, with a `code_revisions` entry and
  `revision` r5_v5_r1;
- it fsyncs and publishes with `renameat2(RENAME_NOREPLACE)`.

The generator binding (`589e0e57…`) and the environment binding (`62f0d43e…`) are unchanged copies. Both are
re-validated in the new generation: the generator gate gives ACCEPT_WITH_LIMITS over 2052 seeds, and the real
`bind_env --compare` gives PASS with no drift.

`source_exec.py` (`ba45e113…` → `e136c1ad…`) changes in one place:

```python
    _refuse_reexec_start_methods()
    main_mod = types.ModuleType('__main__')
    main_mod.__dict__.update(__file__=str(entry), __package__=None, __cached__=None, __spec__=None,
                             __loader__=None)
    sys.modules['__main__'] = main_mod
    exec(compile(data, str(entry), 'exec', dont_inherit=True), main_mod.__dict__)
```

`_refuse_reexec_start_methods` replaces `multiprocessing.spawn.get_preparation_data`, which both spawn and forkserver
call (fork does not), with a function that raises a clear RuntimeError. Those start methods would re-run the entry by
path, outside the exact-source guard. Neither `vnext_nmf_gen.py` nor `vnext_nmf_eval.py` sets a start method, so they
use the Linux default, fork; the controls show `get_start_method()` is `fork`. Every exact-source check, the HERE
finder, the protected-root finder and the entry digest check are unchanged.

The two stale test oracles (KNOWN_STALE_TEST_ORACLE in the runner_r5_v5 review) were left unchanged, to keep the code
change to one file.

## Controls (real, not inert; CPU cores 6/7, nice 10, 12 GiB VM cap, kernel faults 0 → 0)

`controls.py` → `CONTROLS.json`: **17/17 expectations met**.

| control | result |
| --- | --- |
| V: phase-1 `common_bindings()` of the new generation | verify_frozen, A4, generator gate (ACCEPT_WITH_LIMITS, 2052 seeds) and real `bind_env --compare` PASS, drift [] |
| C1: real `vnext_nmf_gen.py` via new source_exec, Pool workers 2, seeds train 105000–105003 (outside every NMF range) | rc 0; 4 scenes, 8 episodes (m1 4, m2 4), 0 errors |
| C1b: real runner `shard_check.py` via source_exec on that shard | PASS |
| N1: same gen via the parent's source_exec | rc 1, PicklingError (the defect is reproduced) |
| C2: real `vnext_nmf_eval.py` Pool path via new source_exec, workers 2, arms A,opt, test_ho 401000–401001 | rc 0; 2 records, no errors |
| N2: same eval via the parent's source_exec | rc 1, PicklingError |
| C3: analyse, collision gate, device_probe, bind_env `--help`; nmf_timed_train with no arguments | `__main__` bodies run (exit 0; usage exit 2) |
| N3: clone with one tampered runner entry; an entry outside approved source | refused ("runner approved source drift"; "entry is outside frozen runner/project source"); untampered clone passes |
| S: clone with an approved probe entry: fork Pool with a `__main__` worker; spawn; forkserver | fork `RESULT [1, 4, 9] fork`; spawn and forkserver refused with the message |

The entries the phases run through source_exec were scanned for Pool, pickling of `__main__` functions and
`__main__` guards:
- Only `vnext_nmf_gen.py` and `vnext_nmf_eval.py` use multiprocessing.
- `shard_check.py` and `vnext_nmf_train.py` only unpickle data.
- `vnext_nmf_analyse.py`, the collision gate, `device_probe.py`, `bind_env.py` and `nmf_timed_train.py` have
  `__main__` guards and are covered by C3.

## Synthetic suite (documented command, CPU2)

107 tests: 104 PASS, 2 FAIL, 1 SKIP. These are the same two KNOWN_STALE_TEST_ORACLE failures as on runner_r5_v5 (lines
1858 and 1352, same assertion messages). The suite run left the generation unchanged.

## Not done / open

- A fresh independent review of runner_r5_v5_r1 is required before relaunch.
- The relaunch must use a new phase-1 root; the failed root stays as evidence.
- CUDA execution is NOT_TESTED. Earlier open items stand: P2-4, P22 LIMITED_VALIDITY, and the stale-oracle tests.

## Bindings

- Work dir: `/home/fair/motar_tmp/vnext_nmf_v5_runner_r1_20261204/`. `SHA256SUMS` `f6b61b87…` covers
  `make_generation.py`, `make_generation.out`, `SOURCE_EXEC_r5_v5_r1.diff`, `src/source_exec.py`, `controls.py`,
  `controls_r1/CONTROLS.json`, `tests/r1_full1.log`, the prior-generation hash list and the kernel counts.
