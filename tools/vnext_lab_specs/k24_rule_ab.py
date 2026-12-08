"""k24 final-approach rule A/B (DEV, 2026-12-08; first run by ~/motar_tmp/vnext_watch_k24_rule_ab_20261208/run_ab.py).

The first run changed the rules with in-process wrappers (rule_patches.py). This spec uses the committed flags
instead, so arms B and C0 here have not been run yet; A is the k24 configuration and C equals the port check's ON.

A:  every flag at its default (must equal the recorded k24 validation cell 0).
B:  FINAL clip grace 5 frames and a 3 s post-FINAL keep-out ramp.
C0: B plus target-escape priority in the safety filter.
C:  C0 plus known-first target escape (rule set C).
"""

from tools.vnext_lab import Arm, Experiment
from tools.vnext_lab_specs import K24_ACTOR, K24_VALIDATION, PORT_ON, RULE_C_FILTER, RULE_C_PLANNER

CELLS = (0, 1, 2, 3)

EXPERIMENT = Experiment(
    name="k24_rule_ab",
    question="Which final-approach rule changes reduce the target collisions of k24?",
    actor=K24_ACTOR,
    arms=(
        Arm("A", (0,), reference=K24_VALIDATION, must_match=True),
        Arm("B", CELLS, planner=RULE_C_PLANNER),
        Arm("C0", CELLS, planner=RULE_C_PLANNER, filter=dict(target_escape_priority=True)),
        Arm("C", CELLS, planner=RULE_C_PLANNER, filter=RULE_C_FILTER, reference=PORT_ON),
    ),
)
