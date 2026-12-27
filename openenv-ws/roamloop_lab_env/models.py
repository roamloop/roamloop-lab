"""Public OpenEnv protocol. Each action maps to exactly one task-specific action."""
from typing import Any, Literal

from openenv.core.env_server import Action, Observation, State
from openenv.core.env_server.types import ResetRequest
from pydantic import Field

Exercise = Literal["timing", "evidence"]


class LabReset(ResetRequest, extra="forbid", strict=True):
    exercise: Exercise = "timing"
    split: Literal["train", "eval"] = "train"


class RoamloopLabAction(Action, extra="forbid", strict=True):
    op: Literal["tick", "wait", "prepare", "commit", "read", "stop", "submit"]
    line: Literal["A", "B", "C"] | None = None
    source: Literal["invoice", "stock", "carrier", "payment"] | None = None
    verdicts: dict[str, Literal["clear", "review", "escalate"]] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, max_length=0)


class RoamloopLabObservation(Observation):
    exercise: Exercise
    view: dict[str, Any]


class RoamloopLabState(State):
    exercise: Exercise | None = None
    view: dict[str, Any] = Field(default_factory=dict)
    done: bool = False
    reward: float = 0.0
