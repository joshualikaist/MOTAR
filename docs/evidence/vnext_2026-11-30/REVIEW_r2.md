# Independent review r2 — MOTAR vNext spec v3 (§20) and module v0 (commit c14dcb6)

**Verdict: ACCEPT_WITH_FIXES** for writing the **X1** and **X2-F** preregistrations.

The fixes are listed in §4 and §5. They can be made inside those preregistrations; no third spec review is needed first.

**Scoped exception.** FINAL_APPROACH and H8 remain **MAJOR_REVISION**. §20 introduces two new P1s there (N-P1a, N-P1b). Neither blocks X1. They block X2-F only if X2-F episodes include FINAL_APPROACH, and the fix proposed below is to end X2-F episodes at FINAL_APPROACH entry.

## Reviewer and method

- **Reviewer:** Claude Opus 5.5 (`claude-opus-5-5`), fresh-context independent reviewer, 2026-11-30.
- **Material:** commit `c14dcb6` on `vnext/dev`. Everything was read with `git show c14dcb6:<path>`:
  - spec `docs/plans/vnext_design_spec_2026-11-30.md` (cited `spec:N`);
  - `REVIEW_r1.md`;
  - evidence `E01`..`E05`;
  - `docs/DECISIONS.md` D-2026-11-30-1;
  - `motar_vnext/*.py`, `tests/test_vnext_modules.py`;
  - `aerial_gym/task/navrl_task/speed_governor.py`, `docs/a5_ablation_table.md`.
- **Other read-only checks:**
  - `git log`/`describe` on `~/workspaces/px4_ws/PX4-Autopilot{,-v1.18.0}`;
  - `grep` of the 11-26 param dump;
  - `dpkg -l` for ROS packages;
  - `df -h /`;
  - WORKLOG.md:27186-27196 in the camonly-s2b worktree (for the 624×468 OOM record);
  - a glance at `~/motar_tmp/vnext_20261130/smoke_bench_v0c.log`.
- **What I did not do:** edit, stage or commit anything; run tests, simulators, GPU jobs or the bench. A PX4 v1.18.0 `make px4_sitl gazebo-classic` was running, and I left it alone.
- **Usage state:** USAGE_UNKNOWN (no provider-visible usage signal is available to this subagent).

---

## 1. Status of the r1 P1 findings

| r1 | Status | Reason |
|---|---|---|
| **P1-1** terminal success hides the stop; H8 cannot discriminate | **PARTIAL** | **Fixed:** §20.1 (spec:925-954) makes success a simulated stop (‖v_rel‖ ≤ 0.15 m/s), a 2 s hold, min distance > 0.40 m over stop and hold, and ≥ 80 % detection during the hold. It adds entry gates (hover ≤ 0.2 m/s, \|Δz\| ≤ 0.1 m, d_start 2.0 m) and abort rules. H8 arm (i) can now make contact.<br>**Not adopted from r1:** propagating range and jitter error into the braking law ("stop at 0.5 + 2σ, then creep"); tying the 0.40 m contact radius to airframe geometry.<br>**New problem:** the success band (0.40, 0.50] is narrower than the orientation spread of box-size ranging, so success is decided by target orientation, not by the control law (**N-P1a**). H8 is non-discriminating again, for a new reason.<br>**Code:** not implemented. `bench.py:305` still ends at the first step with d ≤ 0.5, `closing ≤ 0.5 m/s`. |
| **P1-2** belief region removes the true drone cell | **RESOLVED** (spec and code), residual P2 | **Spec:** the region is all flyable space, and negative information comes only from detector misses (spec:958-959).<br>**Code agrees:** `belief.py:37-38` (region all True, except a 1 m start exclusion at :40-47) and `belief.py:84-88` (the only down-weighting is `seen & ~detected`). Depth is used only for line of sight (`belief.py:61-82`).<br>**Residual:** cell-level visibility is too coarse; the true cell can still be down-weighted (**N-P2-1**). |
| **P1-3** yaw moves the vehicle; straight rollouts | **RESOLVED in spec; NOT implemented**; convention not pinned | **Spec:** arc rollouts with yaw rate, plus dwa_arc as a comparator (spec:967).<br>**Code:** rollouts are still straight (`safety_filter.py:94-134`), `FilterInputs` has no yaw-rate field (`:146-165`), and dwa_arc is absent (`LEVELS`, `:32`).<br>**Convention:** the bench applies commands in O with no H→O re-rotation (`bench.py:274-288`), so the bench contains no arc effect at all (**N-P2-6**).<br>**Not retracted:** the rationale "yaw does not move the vehicle" (spec:303). |
| **P1-4** target volume vs F3 | **PARTIAL** | §20.3 rules 1-4 (spec:968-972) fix the box-mask and see-through-carving problems. The sphere rule, however, either leaves an unmapped, unblocked hole or deadlocks FINAL whenever r_t exceeds the FINAL keep-out (**N-P1b**). The retreat corridor ages to STALE_FREE after 5 s (**N-P2-4**).<br>**Code:** not implemented. The bench uses a GT pixel mask (`bench.py:214`). |
| **P1-5** X2-F behind a self-safe A | **PARTIAL** | **Fixed:** the requester must be non-self-safe, and intervention share is reported per arm (spec:973-976).<br>**Weak options:** option 1 (A with the envelope check off) is a 1.2 m/s requester, so it stresses filters weakly. Option 2 (S3-W command replay) cannot run in the analytic bench, and an open-loop replay is not reactive.<br>**Missing:** r1's "repeat S0-vs-F with C" rule.<br>**Code:** no switch exists. Planner A's reachability test uses the same F3 grid as the filter (`planner_a.py:129-134`). (**N-P2-7**) |
| **P1-6** degenerate H1/H2 split | **RESOLVED**, P2 details | **Fixed:** classification at t_b uses each frame's actual depth-pixel state (spec:990-992), which is independent of the map arm. The H2 threshold τ is left to the preregistration.<br>**Still to define:** how the pixel states of one obstacle are aggregated; the case where no t_b exists (the obstacle first appears inside the stopping distance); and the braking model that defines t_b (**N-P2-12**). |

---

## 2. Spot checks of §20 factual statements

| # | §20 statement (spec line) | Checked against | Result |
|---|---|---|---|
| 1 | Vehicle firmware PX4 v1.18.0, "user confirmed" (spec:900) | DECLARED; no artefact | Label correct. **But** the only MEASURED artefacts say v1.17.0: E02:107-108, ULog header `d6f12ad1c4` = tag v1.17.0, ULogs 74-77 dated 11-25 23:53 to 11-26 00:00 with unknown clock basis. "Reflashed after that" is an unlabelled inference (INFERRED). → **N-P2-14** |
| 2 | v1.18.0 commit `935addf1d6`, released 2026-11-24 02:09 UTC (MEASURED, GitHub) | Local clone: tag `v1.18.0` → `935addf1d6bec6e9…`, commit date 2026-11-23 17:05:53 −0800 (= 11-24 01:05 UTC) | Hash **OK**. I could not check the release time offline; it is plausible as a publish time after the commit. |
| 3 | `d6f12ad1c4` equals the v1.17.0 commit (MEASURED) | E02:108 (GitHub compare) | OK |
| 4 | riskcap: no TTC term, cap never below 2.0 m/s (spec:901) | `speed_governor.py:465-475` (cap = fixed 2.0 + release·(free − fixed)); `ttc_s` is only used by mode "ttc" | **OK.** The line numbers are exact. The body (spec:277) still says "and TTC"; §20 overrides it. |
| 5 | Prior filter series: fixed −3.11 pp; stopcap −6.47 pp / 19.8 % timeout; omni 49.8 % timeout / 70.2 % intervention; dwa_arc −7.70 pp / 11.1 % (spec:904-909) | `a5_ablation_table.md:12-17, 27-33` | **Numbers OK.** Omitted: omni's crash −11.16 pp (7.61 %, the largest reduction); `dwa_arc − stopcap` crash −1.23 pp CI[−3.19, +0.74] (n.s.); and the caveats that all arms ran at inference time on a riskcap-adapted frozen policy (out of distribution) in sim. → P3-r2-4 |
| 6 | 624×468 rendering OOM at 64/128 envs (spec:1005) | E01:77; camonly-s2b WORKLOG.md:27188-27196 | **Overstated.** 128 envs: `torch.OutOfMemoryError` (MEASURED). 64 envs: a cuDNN internal error in the **target segmenter's** convolution, counted as OOM by amendment 1. The failing stage was detection, not rendering. → P3-r2-3 |
| 7 | VRAM per use (156×117 or 78×58 training) (spec:1007-1011) | "근거 —" | PROPOSED without basis. This is acceptable only because X1/B0 will measure it, but X1 must then fix or vary the depth resolution (**N-P2-10**). |
| 8 | Disk: 4.9 GB free before the PX4 v1.18 build (spec:922) | `df -h /` now: **2.1 GB free, 99 %** (build running) | Plausible as a historical value, but stale. §14 (spec:716, 742) says 3.6 GB and §18 (spec:863) says 2.9 GB. → **N-P2-15** |
| 9 | ROS Noetic, MAVROS 1.20.1, gazebo_ros 2.9.3 installed; gazebo_plugins missing (spec:920-921) | `dpkg -l` | OK |
| 10 | Sim target half extent 0.14 m (spec:917) | `navrl_detector.py:332` (0.14, 0.14, 0.06) | OK. The bench target is 0.10 m half (`scene.py:58`), a different size. → P3-r2-6 |
| 11 | EKF2 EV_CTRL 11, HGT_REF 3, GPS off; 11-26 dump (spec:1047-1048) | Param dump: `EKF2_EV_CTRL,11`, `EKF2_HGT_REF,3`, `EKF2_GPS_CTRL,0`, `SYS_AUTOSTART,4050` | OK. The firmware version that produced this dump is unknown (see row 1). |
| 12 | 12,000-epoch cost 13.1 h wall (11.7 h env-only) (spec:918) | E04:113 (per r1) | OK |
| 13 | VIO drift 0.2–0.7 % (spec:916) | E02:143 (per r1) | OK |
| 14 | "The code already does this" for the belief (spec:959, 964) | `belief.py:20-38, 84-95` | OK. See §1 (P1-2) and §3. |

---

## 3. Code at c14dcb6 versus §20

### 3a. Consistent with §20, as claimed

- **TargetBelief region** is all cells, with only a 1 m start exclusion (`belief.py:37-47`). Occupied and observed-free cells are not removed.
- **Down-weighting** comes only from detector misses on cells judged seen (`belief.py:84-88`). Depth decides visibility only (`belief.py:61-82`). Invalid depth gives no evidence unless the coarse occluder map clears the line of sight (`:79-81`).
- **Belief grid** is arena-scale (±20 m, 1 m cells), fixed in O, and not a ring buffer (`belief.py:19-21, 31-36`).
- **DepthClass SUSPECT classes are unused**; only valid and invalid exist (`bench.py:177-185`), as §20.10 requires.
- **Invalid depth never clears space** (`local_map.py:127-145`), and a test covers it (`tests/test_vnext_modules.py:116`).

### 3b. Not implemented yet (expected at v0, listed as asked)

| §20 item | Code state |
|---|---|
| §20.1 stop-and-hold success | `bench.py:305` is the old instantaneous rule: `fin & d ≤ 0.5 & detected & closing ≤ 0.5 m/s`. No hold, no all-axis speed bound, no ≥ 80 % detection retention. |
| §20.1 FINAL gates and aborts | `planner_a.py:86-89` has none of these:<br>• target speed ≤ 0.2 m/s<br>• \|Δz\| ≤ 0.1 m<br>• line of sight<br>• VIO quality<br>• truncation abort<br>• NO_FEASIBLE abort<br>The values also differ: `final_start_d_m` 3.5 vs d_start 2.0; `lost_final_s` 0.5 vs 0.3 s; `final_v_term` 0.25 vs arm (i) 0.3 (`planner_a.py:38-45`). |
| §20.2 p_d(range, image position, occlusion, truncation) | Scalar `p_detect` 0.85 (`belief.py:23`; bench `bench.py:52, 198`). |
| §20.2 viewpoint-diversity gate | Absent. Every frame applies `log(1 − p_d)` (`belief.py:86-88`). |
| §20.2 mass-preserving, obstacle-bounded diffusion | `avg_pool2d` with replicate padding, blind to obstacles (`belief.py:89-94`); inactive by default (speed 0). |
| §20.2 / §20.5 epoch on TargetBelief, ObjectEstimate, MotionReference, EgoState | Absent. `LocalMap.epoch` changes only on reset (`local_map.py:89`). |
| §20.3 arc rollouts; dwa_arc, CBF-QP and backup-controller comparators; latency oracle | Absent. Straight rollouts (`safety_filter.py:94-134`); `LEVELS` = S0, S0b, R1-R5, ORACLE (`:32`). |
| §20.3 leave-one-out and 2×2 R1×R3 | The ladder is cumulative (`safety_filter.py:204-217`). There is no way to compose "full F minus Rk". |
| §20.3 target-volume sphere (r_t, ray truncation) | Absent. The bench uses a GT pixel mask (`bench.py:214`). |
| §20.3 retreat along remembered free space | Only `mark_self_free` (r = 0.18 m), which goes STALE after `tau_trust` 5 s (`local_map.py:171-186, 189-202`). |
| §20.3 / P1-5 non-self-safe requester | No switch. Planner A always filters by the F3 grid (`planner_a.py:129-134`). |
| §20.4 t_b classification and per-collision sensor record | No per-collision log in `bench.py`. |
| §20.5 jump detection, frame buffer, re-pose, pose_unc | Absent. The jump model is a position offset only (`bench.py:203-212`). |
| §20.5 GT-perturbation invariance test | Absent. Tests cover only geometry, scene, local_map and safety_filter (`tests/test_vnext_modules.py:36-202`). belief, planner_a and bench have no tests. |
| §20.6 target range from box size and track | The bench measures the target position with unbiased white noise σ = 0.05 + 0.03·d (`bench.py:199-200`). There is no orientation bias and no see-through in the depth (the target box is opaque, `scene.py:126-139`). |
| §20.7 mission metrics | `summarise` has a median time to detection, but no survival analysis and no intervention **share** (only the mean |Δv| in m/s, `bench.py:320, 337`). |

### 3c. Code that contradicts §20 (not just missing)

These are folded into the findings below:

- **R5 keep-out in FINAL** is 0.45 + 2σ (`safety_filter.py:209-217`), while §20.3 says 0.45 m. With σ > 0.025 m the keep-out exceeds the 0.50 m success radius (N-P1a).
- **Command frame:** the bench integrates O-frame commands with no H→O re-rotation (`bench.py:274-288`), so arcs cannot arise (N-P2-6).
- **GT pixel labels feed deployable inputs** (`bench.py:219, 246`; and `:214`) (N-P2-8).
- **ORACLE uses a different margin:** 0.02 m (`safety_filter.py:202`), versus vehicle_r + margin = 0.30 m plus voxel dilation for the map levels (`bench.py:256-266`). It also has no target keep-out (N-P2-9).
- **Bench motion inputs are mixed:** the true velocity `v` goes to planner and filter, but the position is estimated (`bench.py:227, 230`). ORACLE gets the true position (`:236`).

---

## 4. New findings

Severity: P1 would make a design decision or an experiment wrong. P2 is a material gap that must be fixed before or inside the named preregistration. P3 is minor.

### P1 (scoped to FINAL_APPROACH / H8; does not block X1)

**N-P1a. The success band (0.40, 0.50] cannot be met by box-size ranging for all target orientations, so H8 measures orientation luck, not the braking law.**

- **Evidence:**
  - spec:926-928 (stop at ≤ 0.5 m, min > 0.40 m);
  - spec:1016-1017 (range from RGB box size, ±15 % by orientation);
  - E02:60 (frontal width 0.165–0.222 m, INFERRED; the ratio does not depend on fx);
  - `safety_filter.py:209-217` (FINAL keep-out 0.45 + 2σ);
  - D-2026-11-30-1 (contact < 0.40 m is a proposed number, fixed per preregistration, not by the user).
- **Arithmetic (INFERRED):**
  - Box ranging gives true d = e · W_true / W_prior, so for a given estimate e the true distance spans a factor 0.222 / 0.165 = 1.345.
  - The band allows a factor 0.50 / 0.40 = 1.25 < 1.345. No stopping threshold e keeps every orientation inside the band, even with zero overshoot, latency and jitter.
  - Hover jitter, PX4 position hold and r1's ≈ 0.13 m overshoot estimate only widen the gap.
  - Separately, the code's keep-out 0.45 + 2σ is > 0.50 whenever σ > 0.025 m. At 0.5 m the bench's own measurement σ is 0.065 m (`bench.py:199`), so under R5 success is almost unreachable.
- **Consequence for H8:** arms (i)–(iii) would differ mainly through which orientations they meet.
- **Sim versus field:** the bench's unbiased white noise hides this (§3b). The sim would show a feasible band that the real estimator cannot deliver, while §20.1 claims sim adjudication only.
- **Fix (choose and preregister one):**
  - (a) Define contact from airframe geometry (hull clearance; physical touch is at a centre distance of about 0.30–0.37 m) and preregister the margin. This widens the band.
  - (b) Add an orientation-aware near-range estimator (detector-estimated target yaw, or the cooperative target's broadcast attitude — a user decision).
  - (c) Accept a preregistered success probability < 1 and model orientation bias in the sim range model.

  In every case:
  - keep the FINAL keep-out strictly below the success radius, or make it the stopping target;
  - model range error in the sim as a per-episode orientation bias, not white noise.

**N-P1b. The §20.3 target-sphere rule either leaves an unmapped and unblocked region next to the hidden drone or deadlocks FINAL whenever r_t exceeds the FINAL keep-out.**

- **Evidence:**
  - spec:969 (cells inside r_t = half-width + 2σ are DYNAMIC and **excluded from static-layer updates**);
  - spec:971 (the filter treats the target sphere only as a safety sphere — OBSERVE d_min, FINAL 0.45 m — and "does not block it as unknown");
  - spec:937 (d_start 2.0 m);
  - spec:1017 (box-size range error ±15 %).
- **Arithmetic:** at 2–3 m, the along-ray σ from box ranging is roughly 0.15–0.45 m, so r_t ≈ 0.45–1.05 m, which is at or above the FINAL keep-out of 0.45 m.
- **Two readings, both broken:**
  - If unknown inside r_t still blocks under F3, the cells in the band 0.45 m..r_t were never updated (excluded during OBSERVE as well), stay UNKNOWN or STALE, and FINAL hits NO_FEASIBLE and aborts (spec:943). This is r1 P1-4 (iii) again.
  - If they do not block (the literal reading of rule 3), any static obstacle in that band is invisible to F. By mission design, occluders stand next to the hidden drone.
- **Hidden by the bench:** the bench removes bars within 0.6 m of the target and places targets ≥ 0.6 m from bar surfaces (`bench.py:96-97, 122-123`), so it cannot expose this.
- **Fix:**
  - Gate exclusion per pixel: only pixels inside the detector mask, and only depths in a window around the track range, [d̂ − extent − kσ_r, d̂ + extent + kσ_r] along those rays.
  - Integrate all non-mask pixels normally, including inside r_t.
  - Require keep-out ≥ the lateral exclusion radius, or forbid FINAL entry until r_t ≤ keep-out.
  - Add an X2-F/H8 test scene with an occluder 0.5–1.0 m from the hovering target.

### P2 (blocking marked per preregistration)

| ID | Blocks | Finding | Evidence | Fix |
|---|---|---|---|---|
| N-P2-1 | H7 (not X1/X2-F) | **Negative information can still hit the true cell.**<br>• "Seen" tests one pixel at the 1 m cell centre, at a fixed 1.5 m altitude, with `occlusion_tol` 0.5 m.<br>• A drone ≤ 0.5 m behind an occluder surface, or in the occluded part of the cell, is counted as seen-and-missed.<br>• Misses are applied every frame, with no diversity gate.<br>• The bench draws misses independently per frame (`bench.py:198`), so the belief's independence assumption is true by construction there. | `belief.py:21-25, 61-82, 84-88`; `bench.py:96-97, 122-123` | • Sample several points per cell, or use the cell's angular footprint.<br>• Use a tolerance tied to cell size and range σ.<br>• Add a floor or an ESS limit on negative evidence.<br>• Log the posterior mass at the true cell as an H7 diagnostic.<br>• Draw misses correlated per viewpoint in the bench.<br>• Place some targets 0.2–0.5 m behind occluders. |
| N-P2-2 | H8 | **The hover gate (track speed ≤ 0.2 m/s) and its abort read a noisy derivative.**<br>• Box-range noise at 2 m (±0.3 m) through a CV-KF (q_acc 0.5, 10 Hz) gives velocity noise around 0.2 m/s.<br>• The gate and the abort will flicker. | `belief.py:110-123`; spec:933, 942 | Gate on a time-windowed speed with hysteresis, or on bearing rate plus range-rate separately. Preregister false-abort rates in hover-only scenes. |
| N-P2-3 | H8 | **The truncation abort conflicts with the success geometry.**<br>• At d = 0.5 m the camera is ≈ 0.425 m from the target centre. A 0.36 m prop-tip span subtends ≈ 46° of the 66.7° HFOV, leaving ≈ ±10° (≈ 0.08 m lateral) before the box touches the edge.<br>• "Box truncated → abort" (spec:940) will often fire during the 2 s hold.<br>• Near-range detection and focus are unverified (spec:1018). | spec:940, 929; E02:55 (span) | • Allow truncation in the hold phase; use centroid plus visible-edge tracking.<br>• Or move the stopping target outward (see N-P1a).<br>• Make R6 a precondition for any real-system H8 claim. |
| N-P2-4 | H8, X2-F (if FINAL is included) | **The retreat corridor goes stale.** `mark_self_free` cells age into STALE_FREE after `tau_trust` 5 s, and F3 then blocks them. Rule 4 (retreat along remembered free space) fails after any OBSERVE longer than 5 s. | `local_map.py:171-186, 189-202`; spec:972 | Keep the self-swept volume in a separate layer with its own trust time, or exempt it from staleness. Dynamic objects are handled by the track keep-out. |
| N-P2-5 | X2-F | **The ladder cannot express the §20.3 design.**<br>• The code ladder is cumulative.<br>• Under F3 (unknown = blocked) R3 (invalid at MinZ) is subsumed by R4, so "leave R3 out of full F" is a no-op.<br>• The body's arm table (spec:335-340, S0/F1/F2/F3) conflicts with leave-one-out.<br>• The blind cap state per arm is not tabulated. | `safety_filter.py:32, 204-225`; spec:313-346, 977-982 | Preregister one arm table: components R1, R2, R3, R4, R5 and blind cap marked on or off per arm. State which components are nested, and drop no-op contrasts. |
| N-P2-6 | X2-F (and P1-3) | **The command-frame convention is not pinned in the bench.**<br>• The gateway re-rotates H→O with the latest yaw (spec:372, 967).<br>• The bench applies O-frame commands as they are, delayed 1–2 steps (`bench.py:274-288`).<br>• Arc rollouts would be tested against dynamics with no arc effect, and filter rankings would not transfer. | spec:372, 499-500, 967; `bench.py:268-288` | Pick one convention (the gateway re-rotation per §5.2, or latch in O for the validity window) and use it in bench, Isaac and gateway alike. Add a unit test that a yaw-rate step produces the predicted arc. |
| N-P2-7 | X2-F | **The requester is not specified enough to stress the filters.**<br>• Option 1 (A with reach off) is 1.2 m/s.<br>• Option 2 (S3-W replay) is not runnable in the analytic bench, and an open-loop replay is non-reactive.<br>• The rankings may depend on the requester (r1). | spec:973-976; `planner_a.py:26, 129-134` | • Preregister a requester family: A with reach off at v_search ∈ {1.2, 2.0, 2.5} m/s; a straight-to-belief-maximum requester; a noise-perturbed variant.<br>• Report each arm per requester and require rank stability.<br>• Keep r1's "repeat with C once it exists" rule.<br>• Add a `reach_check` switch to PlannerConfig. |
| N-P2-8 | X2-F | **GT pixel labels leak into deployable inputs, and unevenly across arms.**<br>• The occluder map always drops target pixels, even when undetected (`bench.py:219`).<br>• The S0 corridor drops target pixels using GT `kind` (`:246`).<br>• R4/R5 drop them only when detected (`:214`), so an undetected target becomes OCCUPIED in `lmap` for R4/R5 but is invisible to S0.<br>• The §20.5 GT-perturbation test (target position, hidden position, occupancy outside the footprint) would not catch label leaks inside the footprint. | `bench.py:214, 219, 246`; spec:1004 | • Route every target-pixel mask through the detector output only, with the same rule for all arms.<br>• Extend the invariance test: replace `kind` with a constant and require identical module inputs except through `detected`. |
| N-P2-9 | X2-F | **The ORACLE gap mixes margin with information.**<br>• The oracle blocks at centre-to-surface < vehicle_r + 0.02 = 0.22 m. The map arms block at 0.30 m plus up to one voxel of dilation.<br>• The oracle has no target keep-out.<br>• It also gets the true per-env delay, which is delay knowledge (information) and fine, but should be stated.<br>• No latency oracle exists. | `safety_filter.py:197-202, 209`; `bench.py:233-236, 256-266` | Use the same inflation in the oracle and in the map arms; add R5 to the oracle; implement the latency oracle (estimated map, zero delay); write both definitions into the preregistration. |
| N-P2-10 | X1 | **The X1 measurement contract is undefined, and the code metric is near-vacuous.**<br>• `false_free` counts only FREE at the vehicle's true position while it is inside an obstacle (clearance < 0). The crash rule (clearance < 0.18 m) ends the episode at the same step, so this measures almost nothing.<br>• Undefined:<br>&nbsp;&nbsp;– the "stopping envelope" (states, speeds, latency and a_max used);<br>&nbsp;&nbsp;– the GT voxelisation rule (any-overlap or centre-inside);<br>&nbsp;&nbsp;– the denominator;<br>&nbsp;&nbsp;– how UNKNOWN and STALE_FREE count;<br>&nbsp;&nbsp;– the statistical unit;<br>&nbsp;&nbsp;– the "≤ 1 %" derivation (spec:1035);<br>&nbsp;&nbsp;– the known-bad "unknown = free" implementation.<br>• X1 also needs an **open-loop scripted trajectory driver**; the bench couples the map to planner A in closed loop.<br>• Depth resolution is unfixed (78×58 bench vs 156×117 training candidate).<br>• The sensor model has no stereo range noise (DECLARED f·B), no sky and no see-through; state this or add it. | `bench.py:297-299, 112, 166-227`; spec:1035, 1009, 564-569 | Write these definitions into the X1 preregistration with a GT-occupancy comparator. Add depth resolution as a factor (or fix it to the training value). Gate X1 on a passing known-bad control: the unknown = free map must exceed the threshold. |
| N-P2-11 | X1 | **The drift and jump model cannot test what X1 claims ("frame buffer necessity").**<br>• Drift is a position-only random walk in m/s, not 0.2–0.7 % of distance; there is no yaw drift (yaw error rotates the map) and no velocity discontinuity at a jump.<br>• Jumps are a fixed 0.8 m.<br>• There is no frame buffer, re-pose, jump detection or pose_unc.<br>• §20.5 says re-pose only after VIO stabilises, and OpenVINS jumps can be errors, so re-posing with the true delta is an oracle. | `bench.py:56-58, 203-212`; spec:1001-1003; E02:143 | • X1 arms: no handling / STALE-on-jump / frame-buffer re-pose with the **estimated** delta / the same with the true delta (labelled oracle).<br>• Drift ∝ distance, plus yaw drift.<br>• Jump sizes drawn around the DECLARED 0.73–1.19 m. |
| N-P2-12 | X2 (H1/H2) | **t_b details are missing.**<br>• How the pixel states of one obstacle are aggregated (any valid? majority? valid inside the envelope?).<br>• A category for "no t_b" (first seen inside the stopping distance).<br>• Which braking model defines t_b: true a_max and delay, not the arm's filter.<br>• Exposure normalisation, so slower arms do not reduce B-type counts merely through less exposure. | spec:990-992 | Preregister these. |
| N-P2-13 | X2-F | **The intervention-share metric and gate are missing.**<br>• The user's auxiliary-filter gate is about intervention **share** (≤ 0.10, E01:88 per r1).<br>• The bench reports only the mean |Δv|.<br>• The omni precedent (70.2 % share, 49.8 % timeout), and a 4-env smoke at `~/motar_tmp/vnext_20261130/smoke_bench_v0c.log` (R4 4/4 timeouts, min target distance ≥ 9.7 m; not evidence), both point to the F3 freeze risk. | `bench.py:270-271, 320`; spec:911 | Define the share (steps with reason ≠ NONE ÷ alive steps), report it per phase, and preregister the gate and its consequence for F3. |
| N-P2-14 | X5/SITL (not X1/X2-F) | **The firmware switch rests on a DECLARED claim that contradicts the last MEASURED artefact.**<br>• E02 F6 still says the matter is "settled: v1.17.0".<br>• D-2026-11-30-1 approved a v1.17.0 SITL install.<br>• The 11-26 param dump used for SITL has unknown firmware provenance.<br>• The offboard yaw-rate-limit reading (MC_YAWRATE_MAX only) came from v1.17.0 source. | spec:900, 1047; E02:104-108; DECISIONS D-2026-11-30-1 | • Request a post-reflash ULog header or `ver all` (an R-item).<br>• Add an E02 row for the declaration.<br>• Label "reflashed after 11-26" INFERRED.<br>• Amend D-2026-11-30-1 to v1.18.0.<br>• Re-check the yaw-limit path in the local v1.18.0 tree. |
| N-P2-15 | B0/X5 | **Disk is at 2.1 GB free (99 %, `df` today) with the v1.18 build running.**<br>• §14 says 3.6 GB; §18 says 2.9 GB.<br>• About 10 MB of ULog per SITL episode, plus gazebo_plugins, will not fit a meaningful SITL campaign. | `df -h /`; spec:716, 742, 863, 922; E04:173 | Add a disk budget table to B0, with a log-off mode and per-item deletion approvals. |

### P3

| ID | Finding | Evidence | Fix |
|---|---|---|---|
| P3-r2-1 | The body still says v1.17.0 in several places. §20 overrides them, but the tables are cited elsewhere. | spec:110, 151, 257, 752, 850, 863, 869 | Mark them "superseded by §20.0", or edit them. |
| P3-r2-2 | The false "yaw does not move the vehicle" rationale is not retracted. | spec:303 | Strike it in §20.3. |
| P3-r2-3 | VRAM wording: the OOM was in the 624×468 detection/segmentation stage; the 64-env failure was a cuDNN error classified as OOM by amendment. | E01:77; s2b WORKLOG:27188-27196 | Reword. |
| P3-r2-4 | The prior-series table omits omni's −11.16 pp crash, the n.s. `dwa_arc − stopcap` crash difference, and the frozen-policy / sim-only caveats. | `a5_ablation_table.md:16-17, 21, 62-65` | Add them. |
| P3-r2-5 | The belief is 2-D at a fixed 1.5 m altitude, equal to the bench flight altitude. This is an undeclared assumption about target altitude. | `belief.py:22, 36`; `bench.py:38` | Declare it, or add altitude layers. |
| P3-r2-6 | Target sizes differ: bench 0.20 m (`scene.py:58`), Isaac 0.28 m, real prop-tip span about 0.36 m. Contact and keep-out are centre distances, so their physical meaning differs by model. | `scene.py:58`; `navrl_detector.py:332`; E02:55 | Use one target extent across bench, Isaac and Gazebo, or record the difference. |
| P3-r2-7 | The \|Δz\| ≤ 0.1 m gate is about the size of the unresolved 2.5° mount-pitch uncertainty at 2 m (≈ 0.09 m). | spec:936; spec:117 | State the vertical estimator and its σ. |
| P3-r2-8 | §18's data requests still list R1–R5; R6 lives only in §20.6 and the request file. | spec:867-872, 1018 | Add R6 to §18. |
| P3-r2-9 | H3 is defined by tilt strata, which §20.8 forbids as post-treatment. | spec:809, 1033 | Redefine H3 on the commanded or reference-arm tilt. |
| P3-r2-10 | belief.py, planner_a.py and bench.py have no unit tests, including no known-bad control. | `tests/test_vnext_modules.py:36-202` | Add them before running any preregistered bench. |
| P3-r2-11 | **Process.** WORKLOG reports deleting the session-built v1.17.0 SITL tree. D-2026-11-30-1 requires per-item deletion approval, and I found no recorded approval in the material. It may exist outside it. | WORKLOG (c14dcb6 diff); D-2026-11-30-1 | Record the approval, or note it as an exception. |
| P3-r2-12 | **Process.** The planner and the bench use the true velocity; only the position carries VIO error. | `bench.py:227, 230` | Declare this, or add a velocity-error model. |

---

## 5. Preregistration checklists (the fixes behind ACCEPT_WITH_FIXES)

**X1 (memory benchmark)** must contain:
1. The N-P2-10 metric contract: envelope, GT voxelisation, denominator, handling of UNKNOWN and STALE, statistical unit, threshold derivation, and the known-bad control.
2. An open-loop trajectory set and depth resolution as a factor (N-P2-10).
3. The drift and jump arms with estimated versus oracle re-pose (N-P2-11).
4. A stated sensor model (no stereo noise, sky or see-through, unless added).
5. Unit tests for the metric code (P3-r2-10).
6. The dev / validation / sealed split (§20.8).

**X2-F (filter ladder)** must contain:
1. Episodes end at FINAL_APPROACH entry, or FINAL is excluded from the primary metric until N-P1a and N-P1b are fixed.
2. The arm table (N-P2-5).
3. The command convention and arc rollouts implemented, plus the dwa_arc arm (N-P2-6, P1-3).
4. The requester family and rank-stability rule (N-P2-7).
5. GT-leak removal and the extended invariance test (N-P2-8).
6. A margin-matched information oracle and a latency oracle (N-P2-9).
7. The intervention-share metric and the user's auxiliary-filter gate (N-P2-13).
8. TOST margins and one primary metric (§20.8).
9. If CBF-QP and backup-controller arms are deferred, say so.

**FINAL_APPROACH / H8:** a fourth spec revision of §20.1 and §20.3 (N-P1a, N-P1b, N-P2-2..4) before H8 is preregistered.

## 6. Good, and should be kept

- §20 accepts nearly every r1 point explicitly, and records that §20 overrides the body.
- The firmware conflict is disclosed rather than hidden.
- The belief now follows the correct principle: negative evidence comes only from the detector; depth gives line of sight only. The code already does this.
- The scope stays tight: hover-only FINAL, co-altitude, field adjudication deferred, sim-only claims.
- The H1/H2 classification now uses an arm-independent sensor record at a physically defined moment.
- The statistics are now sound: a sealed test set, pre-treatment strata, TOST, 5 training seeds, and multiplicity control set in each preregistration.
- The adaptive-LR arm is dropped, with its NaN record cited. The DepthClass suspect classes are disabled until validated.
