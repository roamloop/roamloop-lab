"""Typed OpenEnv client and SDK auto-discovery exports."""
from openenv.core.client_types import StepResult
from openenv.core.env_client import EnvClient

from .models import RoamloopLabAction, RoamloopLabObservation, RoamloopLabState


class RoamloopLabEnv(EnvClient[RoamloopLabAction, RoamloopLabObservation, RoamloopLabState]):
    def _step_payload(self, action: RoamloopLabAction) -> dict:
        return action.model_dump(mode="json", exclude_none=True)

    def _parse_result(self, payload: dict) -> StepResult[RoamloopLabObservation]:
        obs = RoamloopLabObservation.model_validate(
            {**payload["observation"], "reward": payload["reward"], "done": payload["done"]}
        )
        return StepResult(observation=obs, reward=obs.reward, done=obs.done)

    def _parse_state(self, payload: dict) -> RoamloopLabState:
        return RoamloopLabState.model_validate(payload)
