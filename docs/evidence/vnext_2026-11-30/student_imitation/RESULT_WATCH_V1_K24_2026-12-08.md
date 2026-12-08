# watch_v1 PPO: user stop after 24 updates

The authorized 24-update DEV unit ended at **06:59:30 KST on 2026-12-08**, after validation 24.
All 24 updates were accepted, with no KL rollback. Independent result audit: **PASS_WITH_LIMITS**.
This records a completed user budget, not completion of the original 48-update protocol. Native
`INCOMPLETE_DEV` remains unchanged; the external explanation is `USER_PAUSED_AFTER_K24_EVALUATION`.
Original fresh final test: **NOT_RUN**. No update 25 was admitted and no learner remains running.

## Result and safety

Each evaluation uses the same 512 paired scenes: 256 at 170 bars and 256 at 205 bars. This is
`watch_v1` (whole target in frame, 0.40–0.80 m, 1 s cumulative), latch OFF, `simple_v1` reward.
It is not comparable with earlier STOP-HOLD task success rates. The PPO actor starts from the
DAgger-best student; this is not a scratch-PPO comparison or a new teacher qualification.

| Updates | Success, 170 bars | Success, 205 bars | Combined success | Target contacts, 170 / 205 | Obstacle crashes, 170 / 205 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 104/256 (40.6%) | 101/256 (39.5%) | 205/512 (40.0%) | 8 / 1 | 0 / 0 |
| 6 | 138/256 (53.9%) | 130/256 (50.8%) | 268/512 (52.3%) | 5 / 6 | 1 / 1 |
| 12 | 149/256 (58.2%) | 134/256 (52.3%) | 283/512 (55.3%) | 5 / 7 | 0 / 2 |
| 18 | 149/256 (58.2%) | 165/256 (64.5%) | 314/512 (61.3%) | 7 / 3 | 1 / 1 |
| 24 | 157/256 (61.3%) | 163/256 (63.7%) | 320/512 (62.5%) | 9 / 10 | 1 / 1 |

Initial to 24: +115 successes, **+22.46 percentage points**. The last six updates add only six
net successes (+1.17 points): 64 scenes gain success and 58 lose it (descriptive paired exact
McNemar p=0.651). Target contacts increase from 10 to 19; 13 scenes gain a contact and four lose
one. These repeated-validation statistics are descriptive, not a new confirmatory test.

No evaluation satisfies the plan's per-density CRASH <=2% and TARGET_COLLISION <=2% eligibility.
At 24, target contact is **3.52% / 3.91%**, above the 2% limit at both densities; obstacle crash
is 0.39% at each. Thus `best=None` is correct. Update-24 outcomes partition exactly into
320 successes, 171 timeouts, 19 target contacts and two obstacle crashes; zero out of bounds.
The earlier k6 assessment omitted its one OOB episode; the independent additive review includes
it, and the original observer record remains unchanged.

## What improved, and what remains uncertain

Detected scenes are 419 initially and 419 at 24. Eligible watch entry rises 243 to 348, while
detected-but-no-entry timeouts fall 174 to 67. Thus the aggregate improvement is largely in
approaching after acquisition; this ever-detected count alone does not measure detection speed.
Entry is flat from 18 to 24 (349 to 348). There is no recorded impact trajectory from which to
establish that closing speed, lost visibility, a filter or reward design caused the contacts.

Fixed-validation mean episodic return rises 13.070 to 13.362 from 18 to 24, even as the terminal
component falls 5.898 to 5.840. Approach reward rises 6.926 to 7.193 and the time penalty shrinks
from -2.044 to -1.967. Return alone therefore does not establish a better safe-success tradeoff.
This component decomposition motivates diagnosis; it is not proof of reward exploitation.
Training-batch return uses different sampled scenes and must not be substituted for these means.

Recommendation: preserve update 24, diagnose the 19 target-contact failures with bounded logging
of distance, closing speed, visibility, filter intervention and reward terms, then change one
identified mechanism. A small continuation compared with an unchanged baseline is preferable to
an open-ended extension. A fresh-scene test is needed before a generalization claim. Further
training might improve success, but the last six updates provide weak support for extending the
same settings. Scratch PPO versus student initialization remains **NOT_TESTED**.

## Execution, budget change and integrity

The original `run_r1` stopped before k5 optimization after four accepted updates because the
float32-native/float64-diagnostic audit disagreed. Its negative result, STATE and raw cells are
preserved. The committed diagnostic amendment `0a6494e7` leaves the scientific plan unchanged.
A 246.684 s CUDA smoke completed (rc0, source unchanged, kernel0 to0), and independent repair
closure GO verified 26 native cells / 112 episode evaluations. A source-bound fork restored
full k4 optimizer/RNG state; the repeated k5 cell matches all recorded scientific fields of the
original failed collection. Timing and source provenance are distinct and are not claimed equal.

The user then capped the run at 24 and requested automatic 12/18 assessments. Before execution,
external `stop24/PLAN_r2.json`, five synthetic CPU controls and independent GO fixed a read-only
observer and exact PID/UID/start-tick/command/process-group pidfd stop guard. The guard wrote
K12/K18/K24 assessments and signalled only the owned learner after validation 24 admission. The
48-update source and preregistered final-test rule were never rewritten.

Resumed production lasted 16,240.215 s (about 4 h 30 min); the wrapper reports kernel **0 to0**,
clean source unchanged at `0a6494e72c680db84d6324cbfff2d316a2312f00`, rc1 from the explicit SIGTERM.
The guard and learner have ended; TensorBoard is a separate read-only display. Source freeze
has ended. No new GPU run was launched for this assessment, and no push/main merge is made.

Current full state: `/home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/update_k24_W_state.pth`
(9,138,586 bytes), SHA-256
`79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972`.
Initial actor/state references remain. **Neither the k18 actor nor its full state survives the
preexisting checkpoint rotation**; its evaluation evidence remains. Do not promise rollback to18.
Protected initial/R0 artifacts are unchanged; large raw and weights remain outside Git.

The companion JSON binds native result/update cells, parent/fork/smoke/closure, repeated k5,
pre-execution budget plan/review, milestone reports, final stop, result audit and retained
checkpoints by absolute path and SHA-256. The independent review is copied byte for byte into
[REVIEW_WATCH_V1_K24_2026-12-08.md](REVIEW_WATCH_V1_K24_2026-12-08.md).
Existing plans, raw records and earlier negative results were not edited. Global PUBLIC_CPU
was not rerun or relabelled by this documentation closeout.
