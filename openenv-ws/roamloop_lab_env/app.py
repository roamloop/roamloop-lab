"""SDK application factory. Importing this module never starts the server."""
import os

from openenv.core.env_server import create_app

from .environment import RoamloopLabEnvironment
from .models import LabReset, RoamloopLabAction, RoamloopLabObservation, RoamloopLabState

app = create_app(RoamloopLabEnvironment, RoamloopLabAction, RoamloopLabObservation,
                 mode="production", max_concurrent_envs=2,
                 env_name="roamloop_lab_env", state_cls=RoamloopLabState, reset_cls=LabReset)


def main():
    import uvicorn
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
