"""Opt-in diagnostic sink for DEV diagnosis runs (2026-12-04, FINAL-approach diagnosis at 205 bars). Default OFF.

SINK is None by default, and every instrumented site checks it before computing anything, so with SINK None no
extra tensor is computed and no code path changes. A caller (a run script, never the actor or a learned component)
may set SINK to a callable(name: str, values: dict). Instrumented sites then pass detached copies of intermediate
values. Emitting never changes a returned value, a random stream, module state or a configuration; the values are
read-only records (safety_filter._apply_r6: the R6 rule's per-candidate components; planner_a.PrivilegedTeacherA.act:
the trailing-approach branch). Not an observation, never an actor input.
"""
from __future__ import annotations

import torch

SINK = None


def emit(name: str, **values):
    """Pass detached copies of values to SINK (no-op when SINK is None)."""
    if SINK is None:
        return
    SINK(name, {k: (v.detach().clone() if torch.is_tensor(v) else v) for k, v in values.items()})
