"""Experiment specs for tools/vnext_lab.py: one file per experiment, read in a minute.

| Spec | Question | Arms | First run (bespoke driver) |
| --- | --- | --- | --- |
| `k24_port_check` | Do the committed rule flags reproduce k24 when OFF and DEV arm C when ON? | OFF, ON | 2026-12-08 `run_port.py` |
| `k24_rule_ab` | Which final-approach rule changes reduce target collisions of k24? | A, B, C0, C | 2026-12-08 `run_ab.py` (in-process wrappers) |
| `k24_contact_replay` | Replay the k24 validation cells and keep the native per-env arrays | REPLAY | 2026-12-08 `replay_k24.py` |
| `search_v1_g0` | Data for gate G0 of the search_v1 reward (belief recorder) | POLICY, PLANNER, SPIN | 2026-12-08 `run_g0.py` |

The bespoke drivers stay where they ran (`~/motar_tmp/vnext_watch_k24_*`, `docs/evidence/vnext_search_v1_g0_2026-12-08`);
their records are unchanged. Show a spec without running it: `python -B tools/vnext_lab.py <spec> --list`.

Below: the k24 watch_v1 actor and the rule set every k24 spec shares.
"""

from pathlib import Path

from tools.vnext_lab import Actor, Reference

MOTAR_TMP = Path.home() / "motar_tmp"
K24_RUN = MOTAR_TMP / "vnext_watch_train_20261208" / "run_r2"

# Watch-v1 PPO actor after 24 updates (WORKLOG 2026-12-08, 04a0b74a).
K24_ACTOR = Actor(path=str(K24_RUN / "W" / "update_k24_W_state.pth"),
                  sha256="79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972",
                  digest="34e306fac7cc79e70b5aa7a29d754dafe087f048e0e6864ce0ddcb33b8416b27")

# The recorded k24 validation (cells 0-3: seeds 142001/142002, 170/205 bars, 128 envs).
K24_VALIDATION = Reference(str(K24_RUN / "W" / "validation_k24_W_VALIDATION.json"), label="recorded k24 validation")

# Rule set C (DEV A/B arm C, committed as default-OFF flags in 78f32ef4).
RULE_C_PLANNER = dict(final_clip_grace_frames=5, final_exit_keepout_ramp_s=3.0)
RULE_C_FILTER = dict(target_escape_priority=True, target_escape_known_first=True)

# The port check's ON cells: rule set C from the committed flags.
PORT_ON = Reference(str(MOTAR_TMP / "vnext_watch_k24_rule_port_20261208" / "cells_ON"), "ON_{i}", "port check ON")
