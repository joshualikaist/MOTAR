"""C1' expert imitation for MOTAR vNext (D-2026-12-02-2: BC -> DAgger from a privileged planner-A teacher, then PPO).

Modules:
- actions:   teacher request (O-frame velocity, yaw rate) <-> policy action [-1, 1]^4 (navrl_vnext convention C-H).
- privilege: per-sample privilege flags and the audited ground-truth view handed to the teacher.
- teacher:   PrivilegedTeacher = planner A's E_A with stage-dependent privilege (SEARCH: GT occupancy + the student's
             own belief, never the GT target; OBSERVE / FINAL: GT target relative state).
- dataset:   RAM ring buffer of (student observation exactly as the actor sees it, teacher action, mode, ids, flags) and
             a compact, disk-budgeted shard format.
- student:   the PPO actor (rl_games model 'navrl_squashed_gaussian' around network 'vnext_c'), built the way rl_games
             builds it, so a BC state_dict loads into PPO unchanged; rl_games-compatible checkpoint writer.
- bc:        behaviour-cloning trainer (loss on the deterministic action tanh(mu)).
- dagger:    bench collection with beta mixing, aggregation, stopping rule.

Ground truth never enters the student's inputs: the student is called with the packed actor observation only
(obs_builder.pack_actor(out.actor)); the teacher's GT is recorded only as flags.
"""
