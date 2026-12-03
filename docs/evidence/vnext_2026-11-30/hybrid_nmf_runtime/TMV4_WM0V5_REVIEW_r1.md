> Committed copy (2026-12-04) of `/home/fair/motar_tmp/vnext_tmv4_20261204/review_r1/REVIEW.md` (sha256 `f6bf6f0a37e799fed5a1ac5a2d9765041e975610d641d0adcf014404fb961f31`), reproduced verbatim below this header; reviewer scripts and outputs stay in that directory, bound by `SHA256SUMS` (sha256 `68653d471f0fcdfdac6e9957159d456729b99813d124bd600fdd35cd3203c5f9`).

# TM-v4 (WM-0 v5) independent review r1

Reviewer: Claude Opus 5.5 (fresh context, read-only audit), 2026-12-04. I did not produce this work. Writes only to
`~/motar_tmp/vnext_tmv4_20261204/review_r1/`. No existing record, plan, scan output, source or runner was modified;
nothing was committed; no rebind, GPU, training or evaluation. Host: CPU only, cores 20/21 (pinned with taskset,
never 4/5), nice 10, `ulimit -v` 4 GiB, `timeout -k`, `CUDA_VISIBLE_DEVICES=""`, one BLAS thread. Kernel fault count
(`journalctl -k -b 0`, Machine check|segfault|general protection) 0 before and 0 after my jobs. Usage: USAGE_UNKNOWN
(no provider-visible signal).

Subject: WM-0 v5 = the WM-0 v4 generator unchanged + the H1 data-only rule-B repair in `motar_vnext/wm/nmf/data.py`,
accepted under the scope-limited plan of D-2026-12-04-1 (`TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md`, sha `df5c435d…`);
producer records d52192f8 (plan) and ebf5334a (result, bindings).

## Verdict: PASS_WITH_LIMITS

The scan is valid evidence for the label its plan produces, **ACCEPT_WITH_LIMITS**: every hard criterion H1–H10b and
the H10c HOLD rule pass on all 2052 planned seeds, and I reproduce every number from the raw JSONL with my own code
and on 52 regenerated seeds (byte-identical trajectories). The plan was pinned and committed before any scan code
existed, the thresholds equal TM-v3's (only H11 demoted and checks added, none loosened), and the freeze, generator and
H1 source hashes re-verify now. The runner r5 adapter's scan-level checks accept the summary and refuse 11/11
negative controls.

The limits are about scope and wording, not about the measurements:
- the scope sentence "goals reachable by a target that never stops" is stronger than the evidence, which is about
  this generator's lattice (P2-1);
- the selection of excluded goals is not benign for the stated purpose, and one direct contrast number should be
  stated (P2-2);
- v4 review findings that v5 inherits unchanged are not carried into the v5 record (P2-3);
- an adapter gap in the downstream runner (P2-4, outside this scan) and minor factual / wording points (P3).

No P0 or P1 finding.

## Findings

### P0
None.

### P1
None.

### P2 (should fix in a dated amendment / the adoption record; no rerun needed)

**P2-1 — The scope statement is generator-relative, but it is worded as a property of the motion rules.**
- D-2026-12-04-1 and result §1 say that corr=C now means "goals reachable by a target that never stops" (≥ 0.525 m/s
  in dense zones, 45 °/s, ≤ 1.0 m/s², ≥ 0.20 m). The plan §2 says it correctly: "goal cells **the generator** cannot
  enter and leave under these rules are outside the scope".
- The kept set is `Lattice.goal_cells` of this design: 0.5 m cells, 16 headings, R_F 1.40 m, R_S 0.70 m only inside
  a 4.0 m zone, entry and exit inside the zone. The v4 review measured this on 40 scan scenes. With no zone and
  slow arcs at the rule limit (r = 0.637 m), the corr=C upper bound was 0.693. At the implemented 0.70 m it was
  0.687, and the zone version on the same seeds reached 0.648.
- So a few percentage points of corr=C mass that the rules allow are excluded by design choices. A continuous planner
  is not bounded by 0.69 at all (the v4 review says LIMITED_VALIDITY).
- Fix: in the adoption record and in any later citation, say "goals that WM-0 v4's lattice can enter and leave under
  these rules", not "goals a never-stopping target can reach". This does not change the label.

**P2-2 — The excluded mass is a selective cut of exactly what corr=C is meant to produce. Say so with the contrast
number, not only as "the preference remains".**
- The records correctly refuse to read retention 0.615 as "38 % weaker". But the characterisation shows that the
  selection works against the factor: the excluded mass is the densest, narrowest and most occluded goal mass.
- On the factor's own weighting variable (rho3), the C − I goal-mass density contrast drops from 0.110 (v2 support)
  to 0.079 (kept): **−29 %** (0.0787 / 0.1104 = 0.71) (my recompute: C 0.1988 → 0.1451, I 0.0884 → 0.0664).
- The result gives both numbers but not the ratio. The WORKLOG line "Hypothesis … rejected as a reading: the loss is
  selective (pockets)" can be read as reassurance, which it is not.
- corr=I loses the same kind of cells (X width 1.86 m vs K 5.38 m), so both arms lose their enclosed-pocket goals.
- Descriptive addition (mine, `xvisit_check.out`; 20 scenes with density ≥ 0.12, 10 C and 10 I; LIMITED_VALIDITY):
  - "Excluded" means never a goal or endpoint. It does not mean never occupied: the target still passes through
    X cells in 2.8 % of frames (C 315/11200, I 307/11200).
  - 91 % of frames are on fast-recurrent cells.
  - Result §5's phrase "the deepest, most enclosed pockets are not reachable" should read "are never goals; the
    target only passes through them in about 3 % of frames in dense scenes".
- For a hidden-object position predictor, this means the training data almost never holds the target in the most
  occluded places. The record says "the analysis does not say how this affects what a predictor learns". That is
  correct, but it should name the direction of the risk: the hardest hidden cases are under-represented.

**P2-3 — Open v4 review findings are inherited unchanged and are not listed in the v5 record.** The generator bytes
are the v4 bytes, so the following still apply:
- v4 review P2-1: the M2 agent redraw changes the agent-start distribution in 4 scenes. The scenes.py docstring
  (lines 37-38: "Obstacles, agent starts … are unchanged") and README line 11 still say agent starts are unchanged.
  v5 still has 4 agent redraws.
- v4 review P2-2: the effective-support test is vacuous (`n_removed >= 0`), and there are no tests for the M2 or
  agent redraws.
- v4 P3s: the `goal_cells` cache is keyed by the first `free_main`; the stale `BehaviourTarget2D` docstring;
  continuous-time lateral jerk on fast turns of about 4.6 m/s³, which the frame-level H9 cannot see.
- The v4 P3 "stale M1 meta after rule B" is fixed by the H1 data.py: `b_meta_stale_detectable` is 0 of 105, and the
  B meta matched the regenerated scenes.
- Fix: list these as open, inherited limits in the adoption record.

**P2-4 (runner, outside this scan; report only, nothing modified) — `generator_binding.check_hard` does not require
the declared criteria to be present.**
- On the real summary with in-memory edits, the adapter accepts:
  - no `hard` block at all (`check_hard` returns `{}`);
  - `hard` with H2 deleted;
  - no `failed_hard` field.
- It refuses a declared failing H11, a CONDITIONAL label, a REJECT label, a false H5, a non-empty `failed_hard` and
  an unknown criterion id.
- This summary is complete (all of H1–H10c are present and PASS), so the acceptance here is not affected. But the
  acceptance / review JSON that will bind this scan should enumerate the hard ids it relies on, or the adapter needs a
  required-keys check (review before use).

### P3 (minor)
- **Smoke count.** Result §2 says the smoke had "10 rule-B scenes". `scan/smoke/s.jsonl` has 9 (B 9, C 6, I 5), and
  none of them redrew. The redraw path was first exercised by the three real seeds in the full scan, and earlier by
  the H1 real-seed review.
- **Units of the characterisation.** `c_obs` (labelled "clearance to the nearest obstacle") is the distance from
  cell centre to the centre of the nearest occupied cell (`obstacle_distance_m`, as the plan defines it). The distance
  to the obstacle face is about 0.25 m smaller, so X 0.54 m means about 0.29 m to the face. `w_free` is built from the
  same centre distances (about +0.5 m against physical width for odd-cell corridors). The table header should say
  "centre-to-centre".
- **Occlusion wording.** `occl` viewpoints are drawn from the fast-recurrent cells, so they are the target's own
  circulating space, not the agent's. "Hidden from almost all nearby viewpoints" should name that. X occl is mean
  0.85 and median 0.95, so "almost all" fits the median only.
- **Pooling.** The pooled K/X means weight scenes by mass, so X over-represents dense scenes. The per-density-bin
  strata (all 5 bins, both corr levels, 6 metrics: 0 reversals, checked) show that the contrast is not a composition
  artefact. Scene-equal rho3 means (C: K 0.152, X 0.246) keep the direction.
- **Rule-B start distribution is now conditional on admissibility.**
  - `m1_start_w` = rule weights restricted to admissible cells, renormalised. I verified this exactly on 17 B seeds.
    It is the exact effective distribution: draw, then redraw on its own stream.
  - The rule mass removed per scene in that sample ranges from 0 to 0.30 (median about 0.027).
  - H10c counts only the 3 realised redraws. The distribution change in the other B scenes is real but small, and it
    is disclosed only implicitly (through `m1_start_w_rule` / `m1_start_w`).
- **Not-applicable fallbacks recorded as 0.**
  - data.py writes `rule_B_m1_fallbacks = int(getattr(tgt, "fallbacks", 0))`, so a goal-family (RouteTarget2D)
    B target would record "not applicable" as 0. The scan's H10b check mirrors this (`fb[0] or 0`).
  - It is never exercised: the B targets in all 105 B scenes are BehaviourTarget2D.
  - Fallbacks are report-only; H8 uses guard counters (4104/4104 integer, 0 null).
- **Import path.** run_scan.sh sets
  `PYTHONPATH=/home/fair/motar_tmp/vnext_20261202_claude/imitation/src_snapshot`. That snapshot's regular package
  `motar_vnext/__init__.py` (docstring only) becomes the parent package, and its `__path__` is extended by `_paths`.
  `scenes` and `data` were asserted (path and sha) to come from the WM-0 v4 and H1 roots.
  - I regenerated 52 seeds with `python -I` and no PYTHONPATH. All 104 trajectories are sha-identical, so the
    outputs do not depend on that path.
  - Copied from the TM-v3 runner; cosmetic.
- **Self-referential checks.** H10a's rule-B admissibility uses the generator's own `Lattice.start_admissible`, as
  the plan specifies. My regeneration recomputed the B support, the weights, the first draw and the redraw
  independently, but admissibility also through `lat.start_admissible`.
  - The real independence is that `rollout` fails closed on an inadmissible start, and all 2052 generated.
- **The scan is not blind.**
  - 2049/2052 seeds were known from the v4 scan to pass every H2–H10b criterion, and H1_REAL_SEEDS had already
    generated the 3 repaired seeds before the plan was pinned.
  - The plan disclosed this ("expected to equal v4"), and the criteria were inherited, not chosen. The new
    information is the 3 seeds, the rule-B checks, H8 counter handling and the §6 characterisation.
  - The user's demotion of H11 was made knowing that H11 fails. This is what D-2026-12-04-1 discloses.
- **Reviewer model of the H1 source review.** The H1 source review and the real-seed review (Codex) record
  `actual_model: UNKNOWN`. This is outside this review's scope, but AGENTS.md asks for the model to be recorded.

## Item-by-item results

| # | Check | Result | Evidence / numbers |
|---|---|---|---|
| 1a | Plan pinned before scan | PASS | Plan sha `df5c435d…` = repo file = `git show d52192f8:` = external copy. Order: PLAN_SHA256 01:51:30, commit d52192f8 01:52:03, tool copies 01:52:08, `scan_v5.py` 01:54:22, smoke 01:55:09, `analyse_v5.py` 01:57:04, `run_scan.sh` 01:57:54, FREEZE 01:58:04, SCAN_START 01:58:09, last JSONL 02:08:29, summary 02:08:37, commit ebf5334a 02:10:15. No other v5 scan output found under `~/motar_tmp`. A concurrent unit (post_acq_decomp) finished at 01:54:22, before the scan. |
| 1b | Criteria vs TM-v3 | PASS | `diff analyse_v4.py analyse_v5.py`: constants TOL, CLEAR/SAG, SLOW_CAP 0.15, REDRAW_HOLD 127/4104, ZONE 5.5, diversity −10 %, ETH KS ≤ v2 unchanged. RET_MIN/H11 removed from `hard` (decision). Changes: H1 = ok == 2052; H8 null counter fails; H10a/b add rule B; H10c denominator 4104 (stricter than v4's 4098) and counts B redraws. Verdict logic: REJECT on any H1–H10b FAIL, then HOLD on H10c, then ACCEPT / ACCEPT_WITH_LIMITS; labels as plan §8. Nothing loosened. |
| 2a | Seed coverage | PASS | 12 files; 2052 records, 2052 unique, equal to the planned set; each file contiguous and ordered from its header start; split matches; 2052 ok, 0 failing; every header's scenes / data / scan / metrics sha equals FREEZE; affinities {1,2,3,6,7,9,10,11,13,15,16,17} (no 4/5); max seed wall 5.38 s; 12 logs `rc=0`. |
| 2b | Kinematics (from JSONL) | PASS | 4104 trajectories, 2,298,240 frames. Frames < 0.3 m/s: 0. v_min 0.525344 (seed 100001 M1). Longest < 0.3 m/s: 0 s. End stalls 0. Max \|a\| 0.817586. Max turn (frames > 0.4 m/s) 43.00146 °/s. Min clearance 0.205510 m; 0 frames in occupied cells; 0 outside. H2c 0 (max slow-frame distance to an endpoint 4.41 m < 5.5). H2d goal 4.12 %, patrol 3.63 %, wander 0.86 %, wall 3.55 %, eth 0.15 %, mixture 2.65 %. H9 jerk p99 upper bin edge 2.8 (wander 2.9) in every family, all ≤ v2. |
| 2c | H8 / counters | PASS | 4104 guard counters, all integers, 0 null, sum 0. Scene aggregates are `None` in exactly the 105 B scenes, with the B scope string. Non-B aggregates equal the object sums. Fallback null = 1148, all RouteTarget2D (goal), never counted as 0; measured mean 0.665. The guard counter is live (scenes.py:969 counts dense plan samples in occupied cells / outside). |
| 2d | Starts / meta / redraws | PASS | 0 violations, 0 mismatches. Redraws: M1 I/C 77, M1 B 3 (400028, 400041, 400289), M2 8 (4 with an agent redraw, all among the 8). Total 88/4104 = 2.144 % ≤ 3.095 %. 0 relocations. `b_redrawn` == `redrawn[0]` in all B scenes. Stale-meta flags 0/105. |
| 2e | L-H11 retention | MATCH | C n 1011: mean 0.61523, median 0.65227, p5 0.22434, min 0.04552. I n 1041: 0.84663 / 0.86972 / 0.64075 / 0.24796. By density, C: 0.736 (0–0.04), 0.729, 0.632, 0.523, 0.413 (0.16–0.20). \|K mass − retention\| ≤ 5e-11 in every scene. |
| 2f | v4 parity | PASS | 2049 shared seeds: M1 and M2 sha equal in 2049/2049. Every other per-seed field (metrics dicts, start cells, retention, goal legs, endpoints, …) is identical except fields that are new or redefined in v5 (counters, redrawn semantics, charac). The 3 v4 failures (all B) are now ok. |
| 2g | Regeneration (52 seeds, my own code) | PASS | Sample: all 3 B redraws, 12 random other B, all 4 agent redraws, 6 M1 I/C redraws, the extreme seeds per metric, the 2 densest per family × corr. 104/104 trajectory sha equal to the JSONL. From xy frame differences: min speed 0.52454, 0 segments < 0.3 m/s, \|v̄ − \|Δxy\|/dt\| ≤ 0.025. \|a\| 0.81759 (Δv), 0.78738 (Δ²xy). Turn 43.0015 (velocity) / 43.24 (xy heading) °/s. Brute-force clearance to every occupied square and the border: frames 0.20551 m, 10× sub-samples 0.20294 m. |
| 2h | Rule B (17 seeds) | PASS | Rule weights = `exp(−dborder/2)` on free_main ∧ ¬occ ∧ ¬visible ∧ d ≥ 8 m (exact). Effective `m1_start_w` = rule restricted to admissible cells, renormalised (exact). First draw reproduced with rng [seed, 2, 1]. Redraw iff the first draw is inadmissible. The start is the first draw when not redrawn. The start is in the support and admissible, never visible, min distance 10.12 m. For the 3 repaired seeds: M1/M2 sha, chosen start and first draw equal `H1_REAL_SEEDS_2026-12-04.json`, and M2 equals a fresh base `make_scene` (M2 preserved). Aggregates `None`; the `rule_B_original_scene_counters` are kept. |
| 3a | Freeze | PASS | `sha256sum -c FREEZE_SHA256.txt`: 51/51 OK now (the single "improperly formatted" line is the timestamp header). The TM-v3 FREEZE: 28/28 OK. |
| 3b | Generator unchanged | PASS | The 17 wm0_v4 entries in the v5 FREEZE are identical to the TM-v3 FREEZE. The wm0_v4 tree has exactly 17 non-cache files, and none is newer than the TM-v3 freeze. |
| 3c | H1 source | PASS | `H1_SOURCE_SHA256.txt` (sha `58a08860…`): 22/22 OK, 22 files exactly. `diff -rq` against the reviewed GPU port (`vnext_nmf_gpu_20261203/source`, `PORT_SOURCE_SHA256.txt` `8efbe0aa…`, 22/22 OK): only `data.py` differs. The diff (`data_py_vs_gpu_port.diff`) equals `H1_DATA_REPAIR_r1.patch` apart from file headers. The adapter `check_tree`/`check_source` on an in-memory binding: accepted, changed_files = [data.py], and the compatibility-review fields match. |
| 4 | Characterisation | PASS_WITH_LIMITS | Code matches plan §6: weights (C (rho3 + 0.02)², I uniform, per-scene mass 1); K = goal_cells ∧ free_main, X = free_main \ K; inscribed-disk width over r 0.50..5.00 step 0.25; rho3/rho6; d_geo by Dijkstra on `S.grid_graph(free_main)` from rec cells; occl from 32 rec viewpoints, rng [seed, 9901], 10 m; bins as fixed. Pooled means recomputed exactly (C: K/X c_obs 0.889/0.538, w_free 3.61/1.61, rho3 0.145/0.285, rho6 0.118/0.217, d_geo 0.132/2.244, occl 0.628/0.855; occl non-finite X 1.54 %). Quoted strata numbers are confirmed (densest-bin X d_geo 3.09 vs sparsest 1.50; I X width 1.86 vs K 5.38). The direction holds in all 4 splits and all 5 density bins for both corr levels. Wording: P2-2 and the P3 units / occlusion points. |
| 4b | Correction wording (issue doc) | PASS | The appended correction is append-only (no deleted lines since c445453c). It states that 0.69 is a measured design bound on 40 scenes, not a mathematical one; that retention ≠ "factor 38 % weaker"; frames (11.3 %) vs trajectories (1285/4104 = 31 %, verified at `WM0V2_RUNNER_R3_2026-12-03.md:54`); and that the v4 zeros cover 2049 seeds. Correct. The decision record says "measured upper bound 0.69 on 40 scenes for this lattice design". |
| 5 | Scope faithful to D-2026-12-04-1 | PASS_WITH_LIMITS | Option (b) as the user chose it. Generator bytes unchanged; no motion-rule change; no "visit within d m"; H11 not in `hard`, only under `disclosed_limits` with no PASS field; v4 TM3_REJECT records untouched; `adopted_for_nmf: false`; no acceptance/review/adoption JSON written; review status PENDING. The scope sentence is over-general (P2-1). |
| 6 | Adapter scan-level checks (read-only) | PASS | Runner r5_r3 `generator_binding.py` imported, not modified. On the real summary: `check_verdict_fields` OK; `check_hard` OK (informational: sample_size); `_scan_tm` "full JSONL records and headers", full_record_proof true, files_sha256 `0119c0ac…` (equals ADAPTER_PRECHECK); `check_scan` OK (n_seeds 2052, failing 0). Refused, as they must be (11/11): declared failing H11, CONDITIONAL label, REJECT label, H5 false, failed_hard non-empty, unknown hard id, failing seed listed, n_seeds 2049, a header dropped, wrong tag v4, a JSONL with one record removed. Positive control (scratch layout restored) accepted. Gaps: P2-4. |

Diversity and ETH (reported, not checked in depth; they only decide between ACCEPT and ACCEPT_WITH_LIMITS, and their
failure makes the label more conservative): the summary and the bindings agree (D2 eth FAIL, D3 FAIL_BY_SPEC, ETH KS
worse than v2 in 4/4). Per-family dense/sparse counts are short for eth, wall and mixture (informational).

## Scripts and outputs (this directory)

| file | what |
|---|---|
| `recompute.py` → `recompute.out` | Coverage, header hashes vs FREEZE, H1–H10c, counters, retention, characterisation pooling, full v4 parity, recomputed from the raw JSONL with reviewer code (no import of the scan/analysis code). |
| `regen_check.py` → `regen_check.out`, `regen_summary.out` | 52-seed regeneration through `data.make_split_scene` (`python -I`, no PYTHONPATH): sha, xy-based kinematics, brute-force clearance, rule-B support/weights/draw/redraw/effective support, M2 preservation and agreement with H1_REAL_SEEDS. |
| `xvisit_check.py` → `xvisit_check.out` | Share of trajectory frames in X / rec / K\rec cells on 20 dense scenes (descriptive, for P2-2). |
| `adapter_check.py` → `adapter_check.out` | Runner r5 adapter scan-level functions + in-memory `check_tree` on the real summary, with 11 negative controls, a positive control and 3 gap probes (scratch copy in the session scratchpad, removed afterwards). |
| `data_py_vs_gpu_port.diff` | `diff -u` of data.py: reviewed GPU port → H1 source. |
| `kernel_faults_before.txt`, `kernel_faults_after.txt` | 0 / 0. |

## What the adoption record should carry (for the producer)
- Label ACCEPT_WITH_LIMITS (plan), review r1 PASS_WITH_LIMITS, with P2-1…P2-4 either fixed in a dated amendment or
  listed as open.
- L-H11 numbers; the C − I rho3 contrast 0.110 → 0.079 (−29 %); the inherited v4 P2/P3 findings; corr=C scope worded
  as generator-relative.
- The acceptance JSON binding `TMV4_SCAN_SUMMARY.json` (sha `65111560…`) should list the hard ids it relies on
  (P2-4).
