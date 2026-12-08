"""N1 (DEV evaluation, 2026-12-09): success against episode length, and a forced minimum search speed, for the final
policies of the search-reward run (tools/vnext_search_train.py) on its 4 validation cells (seeds 142001/142002,
170/205 bars, 512 episodes), deterministic actions, rule set C OFF.

  CTRL_60_M2 / SEARCH_60_M2: 60 s with the 2 moving obstacles of the training run, must equal the run's own
                        validation_k36 cells (weights and lab path check);
  CTRL_60:              60 s without moving obstacles, paired with CTRL_60_M2 (is a retrain needed without them?);
  *_120:                120 s; success by T is read from these (prefix equivalence, tests/test_vnext_n1_eval.py);
  *_120_F12:            120 s with an evaluation-only 1.2 m/s floor on the request in SEARCH / RE_SEARCH;
  K24_120:              the k24 starting state at 120 s (reference).
Every arm except the two _M2 parity arms runs without moving obstacles (moving_obstacles 0) on the same scenes: the
2 obstacles are still drawn and kept out of the target route, so bars, target route, start pose and every later
random draw equal the obstacles-on scene (moving_obstacle_draws).
Launch parameters (--param KEY=VALUE): run_dir, and {ctrl,search}_{weights,sha256,digest} of the k36 actor files
(student.save_checkpoint; the run's weights records carry path, sha256 and actor_digest).
Analysis: tools/vnext_n1_analyse.py.
"""

from pathlib import Path

from tools.vnext_lab import Actor, Arm, Experiment, Reference, launch_parameter
from tools.vnext_lab_specs import K24_ACTOR

PARAMETERS = ("run_dir", "ctrl_weights", "ctrl_sha256", "ctrl_digest", "search_weights", "search_sha256",
              "search_digest")
CELLS = (0, 1, 2, 3)
LONG_S = 120.0
FLOOR_MPS = 1.2
MOVING_OBSTACLES_RUN = 2
PREPARATION_TIMEOUT_S = 2400
NO_MOVING = dict(moving_obstacles=0, moving_obstacle_draws=MOVING_OBSTACLES_RUN)
VALIDATION_K = 36
TELEMETRY_KEYS = ('alive', 'outcome', 'mode', 'detected', 'command_requested', 'command_applied', 'obs_sha256',
                  'prior_route_excluded')


def build(params):
    run_dir = Path(launch_parameter(params, "run_dir"))
    actors = {name: Actor(launch_parameter(params, name.lower() + "_weights"),
                          launch_parameter(params, name.lower() + "_sha256"),
                          launch_parameter(params, name.lower() + "_digest"), kind="weights")
              for name in ("CTRL", "SEARCH")}
    arms = [Arm(name + "_60_M2", CELLS, actor=actor, must_match=True, moving_obstacles=MOVING_OBSTACLES_RUN,
                reference=Reference(str(run_dir / name), "validation_k%02d_%s_{i}" % (VALIDATION_K, name),
                                    "run validation k%d %s" % (VALIDATION_K, name)))
            for name, actor in actors.items()]
    arms.append(Arm("CTRL_60", CELLS, actor=actors["CTRL"], **NO_MOVING))
    for floor in (None, FLOOR_MPS):
        for name, actor in actors.items():
            arms.append(Arm("%s_120%s" % (name, "" if floor is None else "_F12"), CELLS, actor=actor,
                            episode_s=LONG_S, search_speed_floor_mps=floor, **NO_MOVING))
    arms.append(Arm("K24_120", CELLS, actor=K24_ACTOR, episode_s=LONG_S, **NO_MOVING))
    return Experiment(
        name="n1_episode_length",
        question="How does success of the search-reward run's final policies grow with the episode length "
                 "(60/75/90/120 s), does a 1.2 m/s minimum search speed help, and does removing the moving "
                 "obstacles change CTRL's success or collisions (retrain needed)?",
        actor=None, arms=tuple(arms), telemetry_keys=TELEMETRY_KEYS, plan="search_reward_v1", episode_extras=True,
        resources=dict(preparation_timeout_s=PREPARATION_TIMEOUT_S),
        parameters=dict(long_s=LONG_S, floor_mps=FLOOR_MPS, horizons_s=[60, 75, 90, 120],
                        validation_k=VALIDATION_K, moving_obstacles=0,
                        moving_obstacle_draws=MOVING_OBSTACLES_RUN, parity_moving_obstacles=MOVING_OBSTACLES_RUN))
