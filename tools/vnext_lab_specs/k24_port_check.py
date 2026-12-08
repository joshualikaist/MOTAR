"""k24 rule port check (DEV, 2026-12-08; first run by ~/motar_tmp/vnext_watch_k24_rule_port_20261208/run_port.py).

OFF: cell 0 with every rule flag at its default must equal the recorded k24 validation cell 0.
ON:  cells 0-3 with rule set C from the committed flags, compared (report only) with DEV A/B arm C, which used
     in-process wrappers. Recorded: 511 of 512 envs equal (cell 1 env 56 differs at the SCAN handoff).
"""

from tools.vnext_lab import Arm, Experiment, Reference
from tools.vnext_lab_specs import K24_ACTOR, K24_VALIDATION, MOTAR_TMP, RULE_C_FILTER, RULE_C_PLANNER

AB_ARM_C = Reference(str(MOTAR_TMP / "vnext_watch_k24_rule_ab_20261208" / "cells_C"), "C_{i}", "DEV A/B arm C")

EXPERIMENT = Experiment(
    name="k24_port_check",
    question="Do the committed rule flags reproduce k24 when OFF and DEV arm C when ON?",
    actor=K24_ACTOR,
    arms=(
        Arm("OFF", (0,), reference=K24_VALIDATION, must_match=True),
        Arm("ON", (0, 1, 2, 3), planner=RULE_C_PLANNER, filter=RULE_C_FILTER, reference=AB_ARM_C),
    ),
)
