"""Optional local Python OpenEnv binding. No server, model client or file loader."""

import os
from typing import Any, Literal

os.environ.setdefault("FASTMCP_ENV_FILE", os.devnull)
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from openenv.core.env_server import Action, Environment, Observation, State
from pydantic import Field
from routing import ReceiptEnv


class RoutingAction(Action, extra="forbid", strict=True, frozen=True):
    op: Literal["read", "wait", "submit"]
    source: Literal["index", "ledger", "scanner"] | None = None
    id: str | None = None
    answer: Literal["exact", "short"] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, max_length=0)


class RoutingObservation(Observation):
    view: dict[str, Any]


class RoutingState(State):
    view: dict[str, Any]


class RoutingEnvironment(Environment[RoutingAction, RoutingObservation, RoutingState]):
    def __init__(self, world):
        super().__init__()
        self._sim = ReceiptEnv(world)
        self._closed = False
        self._episode = 0

    def reset(self, seed=None, episode_id=None):
        if self._closed or seed is not None or episode_id is not None:
            raise ValueError("expected an open, evaluator-owned scenario")
        view = self._sim.reset()
        self._episode += 1
        return RoutingObservation(view=view, done=False, reward=0.0)

    def step(self, action, timeout_s=None):
        if self._closed or type(action) is not RoutingAction or timeout_s is not None:
            raise ValueError("expected a RoutingAction")
        data = RoutingAction.model_validate(vars(action)).model_dump(
            exclude_none=True, exclude={"metadata"}
        )
        view = self._sim.step(data)
        return RoutingObservation(
            view=view, done=view["done"], reward=float(view["reward"])
        )

    @property
    def state(self):
        if self._closed:
            raise ValueError("closed")
        return RoutingState(
            view=self._sim.state(),
            step_count=self._sim.steps,
            episode_id=f"run-{self._episode}",
        )

    def close(self):
        self._closed = True
