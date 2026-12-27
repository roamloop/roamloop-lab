"""One isolated synthetic episode per environment. No provider or service connection."""
from threading import RLock
from uuid import uuid4

from openenv.core.env_server import Environment

from .models import LabReset, RoamloopLabAction, RoamloopLabObservation, RoamloopLabState
from ._timing.catalog import tasks
from ._timing.openenv_adapter import TimingEnvironment, WorkerAction
from ._evidence.core import cases
from ._evidence.openenv_adapter import EvidenceEnvironment, EvidenceAction


class RoamloopLabEnvironment(Environment[RoamloopLabAction, RoamloopLabObservation, RoamloopLabState]):
    # Every connection owns its game, lock and SQLite storage. Catalogs are read-only.
    SUPPORTS_CONCURRENT_SESSIONS = True

    def get_metadata(self):
        return super().get_metadata().model_copy(update={
            "name": "roamloop_lab_env", "version": "0.1.1",
            "description": "Synthetic dispatch timing and parcel evidence over WebSocket.",
        })

    def __init__(self):
        super().__init__()
        self._lock = RLock()
        self._game = None
        self._closed = False

    def _public(self, obs):
        return RoamloopLabObservation(exercise=self._exercise, view=obs.view,
                                      done=obs.done, reward=obs.reward)

    def reset(self, seed=None, episode_id=None, exercise="timing", split="train"):
        params = LabReset(seed=seed, episode_id=episode_id, exercise=exercise, split=split)
        with self._lock:
            if self._closed:
                raise ValueError("closed environment")
            if self._game is not None and not self._game.state.done:
                raise ValueError("finish this episode before resetting")
            if params.exercise == "timing":
                constructor, catalog = TimingEnvironment, tasks(params.split)
            else:
                constructor, catalog = EvidenceEnvironment, tuple(cases(params.split))
            key = catalog[(params.seed or 0) % len(catalog)].key
            game = constructor(key)
            try:
                obs = game.reset()
            except BaseException:
                game.close()
                raise
            if self._game is not None:
                self._game.close()
            self._game = game
            self._exercise = params.exercise
            self._eid = params.episode_id if params.episode_id is not None else uuid4().hex
            return self._public(obs)

    def step(self, action: RoamloopLabAction, timeout_s=None):
        with self._lock:
            if self._game is None or self._game.state.done:
                raise ValueError("reset before stepping")
            if timeout_s is not None:
                raise ValueError("per-action timeouts are unsupported")
            if type(action) is not RoamloopLabAction:
                raise ValueError("expected RoamloopLabAction")
            checked = RoamloopLabAction.model_validate(vars(action))
            payload = checked.model_dump(exclude={"metadata"}, exclude_none=True)
            kind = WorkerAction if self._exercise == "timing" else EvidenceAction
            return self._public(self._game.step(kind.model_validate(payload)))

    @property
    def state(self):
        with self._lock:
            if self._game is None:
                return RoamloopLabState()
            s = self._game.state
            return RoamloopLabState(episode_id=self._eid, exercise=self._exercise,
                                     step_count=s.step_count, view=s.view, done=s.done, reward=s.reward)

    def close(self):
        with self._lock:
            if self._game is not None:
                self._game.close()
                self._game = None
            self._closed = True
