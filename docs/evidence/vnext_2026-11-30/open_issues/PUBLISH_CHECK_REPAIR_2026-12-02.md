# Publication check repair after CHECKS_FAILED at 843e55e6 (2026-12-02)

Scope: the guarded publish of `vnext/dev` (D-2026-12-02-10, publication on request, cron off) stopped with
`CHECKS_FAILED`. This note classifies each new PUBLIC_CPU failure and records the repair. No GPU run, no training,
no change to a preregistration, result or raw file. Tests only; no outcome claim.

External evidence (operator state folder, not committed):

| File | SHA-256 |
| --- | --- |
| `~/motar_tmp/vnext_20261202_claude/publish_state_843e55e6/last.json` | `701aa9514867a5bcdca70703d7c9a4d6e7c76e801ad244268902085600568f48` |
| `~/motar_tmp/vnext_20261202_claude/publish_state_843e55e6/checks_843e55e6dd5c.log` | `0599cfef50da1a3fe0767e47d61efcf89a6e7f7b7cd535b7e0e0ea32a7da4f56` |
| `~/motar_tmp/vnext_20261202_claude/publish_state_843e55e6/suite_843e55e6dd5c.log` | `e1353ca89ba7257d8fe0729b216891005b57d4f8246db8ba7d8e63c7c82b0e91` |
| `~/motar_tmp/vnext_20261202_claude/publish_now.sh` (operator copy; only the suite timeout differs, 7200 s) | `926e2186a337df0fa57c7bb896be2a3b3cee5380fd8ea00b61dfb92387d46a14` |

## New failures and classification

| Test | Class | Cause | Repair |
| --- | --- | --- | --- |
| `test_vnext_design_page` (2 FAIL) | stale site record | `outcome_hold_s` record said 2.0; source `OutcomeConfig.hold_s` is 1.0 (D-2026-12-02-2) | record value re-derived from its source with the test's own `py_default`; note names D-2026-12-02-2; page rebuilt by `tools/build_vnext_design_page.py` (`--check` PASS) |
| `test_vnext_order_tools` (3 ERROR, `KeyError 'motar_vnext/imitation/__init__.py'`) | tool bug | `source_pins()` (via `vnext_entry.source_hashes`) hashes `motar_vnext/**/*.py` with `rglob`; `source_paths()` listed only top-level `motar_vnext/*.py`, so the new `motar_vnext/imitation/` package had pins but no path | `source_paths()` uses the same `rglob` key set. A new launch now needs an exact preregistration row for every subpackage file too (stricter, not weaker). `vnext_order_analyse.validity` scopes the exact-row requirement to the sources the launch itself pinned (falls back to all sources when the launch recorded no pins), so a historical launch is not failed for files added after it |
| `test_vnext_isaac_wrapper.Placement.test_hidden_and_observe_band` (ERROR, route failure) | fixture infeasible under the route rules | see below | second half of the test (OBSERVE-band starts) uses a 4.5 m lattice instead of the 3 m lattice; the hidden-placement half keeps the 3 m lattice; every assertion unchanged |
| `test_sitl_s5_safety` (3 new ids) | environmental | PX4 v1.14.3 tree deleted 2026-12-02 (user-approved); the cached origin/main list `suite_7d3d2817….fail` predates the deletion | none; the rerun uses a new state folder so origin/main's list is recomputed in the current environment |

### Placement fixture

Measured on the fixture (bars half 0.3 m at 3 m pitch, centre bar removed, OBSERVE fraction 1.0, 4 envs):
env 0's placed target is at (23.12, 21.23), inside a corridor of the inflated route boxes (bar half 0.3 + support
0.158 + tracking margin 0.75 = 1.21 m half width, leaving 0.58 m, two 0.25 m cells). Goal anchors need a free 3x3
neighbourhood; of 9,728 goal-room cells in the start's component only 144 lie within the leg prior (speed 1.10 m/s x
3.5–9.0 s = 3.86–9.93 m). The reset's draws ended goal_unsafe 1,027, goal_tight 551, goal_pocket 26 (the only A*
successes, all failing the continuation exit check), goal_outside 3, so reset raised the explicit route failure
(no stationary fallback). The generator follows its rules: the placement's `start_has_route_room` is a documented
necessary check only. Across builds of 4/8/16/32 envs the 3 m lattice failed every build (1–4 envs each); the
4.5 m lattice passed 124/124 envs (4/8/16/32/64) with no relaxed first leg and every target 0.92–2.25 m from the
nearest bar box. No collision, limit or no-stop rule was changed.

Open (not repaired here, needs a decision): OBSERVE/hidden placement does not check that a legal first route leg
exists, so a dense production scene can still raise the reset route failure. Making placement route-aware would
change the start distribution and is outside this repair.

## Tests

`test_vnext_design_page`, `test_vnext_isaac_wrapper`, `test_vnext_order_tools`, `test_experiment_index`,
`test_vnext_pipeline`, `test_vnext_c1_prereqs`: 159 tests OK (cores 6,7,12,13, CPU only). Pin-check controls
(ad hoc): full table 0 problems; table without the 8 imitation rows 8 problems; scoped historical-style 0; scoped
with a pinned source row removed 1 problem.
