# Full-geometry CPU route validation v1 — FAIL/INCOMPLETE

Frozen source `74041a869cd161a23e8a0894d5fb047abcf17f05`; preregistration `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`.
Raw run: `/home/fair/motar_tmp/vnext_revalidate_20261202/route_full_v1`. Independent measured-data audit PASS confirms the gate failure; see `REVIEW_full_geometry_results_r0.md`.

| Static-bar slots + two moving obstacles | Complete 60s episodes | Intended | Outcome |
| --- | ---: | ---: | --- |
| 205 + 2 | 160 | 224 | FAIL at seed203 |
| 20 + 2 | 0 | 224 | NOT_RUN_AFTER_FAILURE |

Dense seeds101,102,103,104,202 finish all600 steps. Dense203 fails after339 fully measured steps for all32 targets:
`env26: route-end replan exhausted goal draws without a valid route (lookahead_attempts=64); stationary fallback forbidden`.
Dense301 and all seven sparse cells retain unlaunched terminal receipts. This is not a 160-episode qualification.

The recorded prefixes contain 106848 environment steps and 213696 individual moving-box sweeps. Independent raw-position analysis finds zero support contacts, static/dynamic unsafe sweeps, stationary steps or endpoint slow steps. Maximum vector acceleration is 0.857175209m/s²; velocity-direction rate 40.566961117degrees/s; velocity/displacement mismatch 7.4505806e-08m/s. These are measured-prefix diagnostics, not completed-gate acceptance.

Slow (<0.3m/s) steps total2201; necessity is NOT_CLASSIFIED. Kernel0→0; frozen source/plan/runner/driver and receipt hashes match. NPZ hashes are post-execution/review hashes; driver launch NPZ hashes were NOT_RECORDED. Full geometry/position metrics were re-derived from stable bytes, not substituted proxies.

Machine result `FULL_GEOMETRY_RESULT_v1_2026-12-02.json` and `FULL_GEOMETRY_RAW_BINDINGS_v1_2026-12-02.json` bind all measurements and raw paths. Old failures and this attempt remain unchanged. A repair needs new committed source, a plan amendment and an entirely new14-cell run. Teacher qualification, C1′, GPU/Isaac, TM-v2, diversity, ETH matching and main publication remain open.
