# watch_v1 PPO implementation and launch, 2026-12-08

Scope: user-authorized implementation of the existing dated watch_v1 training plan, CPU tests, CUDA smoke with
pause/resume, one independent pre-launch review including source92c71712, and training launch. No push/main merge.
Read [the fixed plan](PLAN_WATCH_V1_TRAIN_2026-12-07.md) for scientific settings; it remains unchanged.

The driver implements arm W only: watch_v1/corner LOS, simple_v1, latch OFF, actor mask ON, fresh critic and the
original DAgger-best actor. It preserves the native camera-only actor inputs. There is no success replay or teacher
training data. Forty-eight updates are continuous; validation saves a separate best actor without restoring it into
the learner. A KL rollback discards only its own update. First-batch reward audit occurs before PPO.

Retain initial, current full-state and best validation actors plus compact cell/update records; owned scratch,
consumed scene cache and unselected intermediate checkpoints are removed only after their durable event receipt.
Resume binds the same source SHA and plan bytes and restores full PPO state; it resumes from the last completed
event, with incomplete attempts kept separately. It never admits old partial rollout rows.

Execution uses the stricter launch-command/human-plan outer timeout64800s, not the conflicting resources field108000s.
The stale text mentioning prefetch during arm P is interpreted as the single W collection. No mathematical,
population, reward or seed change follows. Range gate/approach ceiling remains unset: the current committed reward
is used, and the k1 audit reports its contribution rather than silently tuning it.

GPU smoke is an engineering check only. Production acceptance is the existing exact paired McNemar final-test rule;
startup/finite PPO updates do not establish learning. Global PUBLIC_CPU is not claimed to pass; focused checks and
all actual failures/repairs are preserved in the machine companion. Historical old-definition raw deletions remain
explicit in WORKLOG; the initial actor and retained R0 reference were re-hashed after approved pin cleanup.

Validation and independent-review details are in IMPLEMENT_WATCH_V1_TRAIN_2026-12-08.json. During source freeze,
live process, logs and continuation are external at ~/motar_tmp/vnext_watch_train_20261208/CONTINUATION.json.
