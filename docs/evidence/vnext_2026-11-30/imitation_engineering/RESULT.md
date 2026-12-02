# C1′ imitation engineering — 2026-12-02

Status: **ENGINEERING_COMPLETE; TEACHER_HOLD; C1′ NOT_READY / NOT_RUN**. Source base `0b1eee1` on `vnext/dev`.
CPU DEV only; no GPU run, training approval, preregistration commit, push or main merge.

Machine-readable evidence and hashes: [VALIDATION.json](VALIDATION.json). This record extends the vNext family;
read the preserved [previous repairs](../moving_repairs/RESULT.md) for its original HOLD and limitations.

## Engineering scope

- One canonical privileged teacher reuses planner-A motion/private latch. SEARCH/CONFIRM never use GT target;
  confirmed OBSERVE/FINAL may use it. GT occupancy corrects only observed cells before inflation, every primitive
  is tested, and executed filtering uses observed geometry. Student actor tensors and latch remain separate.
- BC/DAgger package, beta-mixed bench requester, episode-disjoint data, strict full-checkpoint PPO handoff and
  actual critic-only warmup are integrated. Actual D overrides are recorded after command. The first latch frame
  is included; RECOVER mode without enforcement does not erase a sample's weight. Shards refuse overwrite.
- D4–D7 are reflected in the existing design spec. The updated C1′ preregistration remains an external mutable
  draft; an Isaac collection/DAgger driver and full C1′ execution are not claimed implemented.

## Baseline diagnosis

Immutable b643a89/20 bars/seed102/32 episodes reproduces17 success,1 contact,14 timeout. Of the seven detected but
never-FINAL cases, five had confirmed tracks during startup SCAN which kept turning; one first detected at57.1s;
one never confirmed. The four cases that entered OBSERVE stayed beyond the2.6m FINAL threshold (minimum estimated
range4.49–5.54m), with the existing dwell requirement also blocking their late arrivals. The withdrawn speed gate
blocked zero steps. Altitude/LOS entry gates are not in the executed implementation. No success, distance or dwell
criterion is relaxed. A confirmed-current-unclipped startup-track handoff to OBSERVE is the DEV candidate; a single
hit still completes the scan. `scan_confirm_handoff=False` preserves full-scan replay.

The first four completed observed-map R6 cohorts (seeds102–105,8 environments each) total7/32 success,
0 contact and1 obstacle crash. This is **NOT_QUALIFIED**; the required zero-crash criterion is already
violated. The remaining32 planned episodes are still running under their original caps at closeout; no final64
rate is invented. The queued scan-off control was cancelled before starting when the user reported0% usage.
205-bar qualification still waits for Claude's target-route repair commit. Old oracle performance cannot qualify
the new observed-map expert. These partial32 results are DEV, not a final64 judgement or a matched old-oracle comparison.

## Validation and limits

Independent [r1](REVIEW_r1.md) found two P2 issues; [r2](REVIEW_r2.md) confirms their repair and
[r3](REVIEW_r3.md) audits the final shard/tool/doc delta. Source reviews are PASS_WITH_LIMITS, not performance GO.
The full PUBLIC_CPU attempt hit its1200s cap with F/E markers and is not PASS. Focused50 tests PASS355.711s; checkpoint/PPO/entry/launcher22 tests PASS1.204s; final shard overwrite control
was rechecked by the independent reviewer (1PASS). The two reproduced early PUBLIC_CPU failures concern legacy
absolute worktree receipt paths and a committed stage3 allowlist that predates this unit; see
[the bounded audit](REVIEW_public.md). Other F/E causes remain unassigned, so the full-suite attempt stays incomplete. Kernel counts are recorded separately; no pre-run count is invented for the first failed recorder.

External root: `/home/fair/motar_tmp/vnext_engineering_20261202/`. Preserve failed recorder/import/counter attempts,
large-batch aborts and partial suite logs. The candidate source snapshot precedes Claude's current moving-target
edit; these runs cannot be silently transferred to later motion source. Wall timings under concurrent CPU work
are diagnostics only, not latency evidence.


## Usage-based closeout and continuation

The user reported current remaining usage0% and requested closeout. No additional long unit starts. Four owned
CPU cohorts already in flight may complete under their original1200s/16GiB/CUDA-hidden caps; exact PIDs, commands,
cores and safe continuation are in VALIDATION.json and the external `closeout_processes.json`. Do not mistake them
for completed results. Source-only engineering is verified; teacher performance, final64 aggregation,205-bar
qualification and C1′ remain unfinished. Read `~/motar_tmp/agent_sessions/latest_handoff.json` before continuation.
Claude-owned `moving_target.py` and `tests/test_vnext_route_lookahead.py` are deliberately excluded from this commit.
