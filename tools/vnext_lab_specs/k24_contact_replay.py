"""k24 contact diagnosis replay (DEV, 2026-12-08; first run by
~/motar_tmp/vnext_watch_k24_contact_diag_20261208/replay_k24.py).

Replays the four k24 validation cells with default rules and full telemetry, must reproduce the recorded
validation, and keeps the native per-env arrays (native_per_env.npz) for the contact and timeout analysis.
Unlike the first driver, which replayed all four cells and then wrote a verdict, the run stops at the first cell
that does not reproduce the record; cell folders are named REPLAY_<i> (were replay_k24_<i>).
"""

from tools.vnext_lab import Arm, Experiment, NativeCapture
from tools.vnext_lab_specs import K24_ACTOR, K24_VALIDATION

EXPERIMENT = Experiment(
    name="k24_contact_replay",
    question="Where and why does k24 touch the target or time out? (replay with native per-env arrays)",
    actor=K24_ACTOR,
    arms=(Arm("REPLAY", (0, 1, 2, 3), reference=K24_VALIDATION, must_match=True),),
    recorders=(NativeCapture(),),
)
