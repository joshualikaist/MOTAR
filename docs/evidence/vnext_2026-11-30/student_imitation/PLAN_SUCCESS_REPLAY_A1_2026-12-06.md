# Success replay DEV A1: explicit UTF-8 journal I/O

Before any main training, pilot R1 on source `98e94a58` aborted after its8env×20step rollout and before optimizer.update. The internal after-journal decode used locale-dependent ASCII and encountered valid non-ASCII journal bytes. What changed the locale is UNPROVEN. Original inner `INVALID_HOST` and outer `INCOMPLETE_DEV` are preserved; enclosing readable journals are0→0 and source exact. No accepted pilot update or main training occurred.

This amendment changes only driver kernel-journal subprocess decoding to explicit UTF-8 strict and journal-file writing to UTF-8. No reward, native D/F, task outcome, observation, seed, checkpoint, optimizer, thresholds or plan values change. New external launcher `gpu_unit_r3.py` retains all previous caps/guards and adds explicit UTF-8 journal I/O; exclusive outputs become `gpu_unit_r2`, `pilot_r2`, `run_r2`. Pilot repeats the disclosed already-seen83101 DEV seed; no pilot rows enter main training or selection. Original immutable plan remains unchanged.

Actual CPU controls under forced C locale accept exact non-ASCII UTF-8 journal bytes and count a positive segfault marker; invalid UTF-8, empty/no-entry journal and query failure reject. Seven controls PASS, actual full journals0→0. Independent amendment review and clean local commit required before new bounded pilot; main training follows only on accepted preflight. No retrospective PASS or efficacy claim.

Bindings:

- `/home/fair/motar_tmp/vnext_success_replay_20261206/gpu_unit_r1/UNIT_ABORT.json` SHA256 `88cabd91fbbb16523bf6d908d6b8fc744771c9127a4bb2750cb9b3498fa44b63`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/gpu_unit_r1/preflight.RECEIPT.json` SHA256 `eea553e6e8fe618efb702c3f64c71c424802569ace83d6cb3fecc72b1bf422a8`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/gpu_unit_r1/preflight.log` SHA256 `7376d37928ff964b5b51931b8ee54a300fc578677b547c0cb89b878ae6826c2a`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/pilot_r1/UNIT_ABORT.json` SHA256 `858d0519418c508cb4b87fae71ff9251a4121cc96bdc3362fb4c1cf1601fe53c`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/JOURNAL_UTF8_CONTROLS.json` SHA256 `64a1a4de6990d6bf041d0abe88295754154a774d297261bd166e4e777b691931`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/JOURNAL_UTF8_CONTROLS.log` SHA256 `7737c42146b7bf38d2dffeb0c6922e0e27202f090ac2efa62d197587a0cc1eb5`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/journal_utf8_controls.py` SHA256 `995e3b1791702278b056a0f709ab2c41134e5bf587fda88aa9544affcd413512`.
- `/home/fair/motar_tmp/vnext_success_replay_20261206/gpu_unit_r3.py` SHA256 `e9dc49b290f5fce73cce467b05aa1e5b23c874a368ab1d25581eb6a04fab3dfa`.
