"""Installed-only SDK probes. The launcher supplies an empty HOME and a wheel target."""
import asyncio
from contextlib import asynccontextmanager, closing
from hashlib import sha256
from importlib import import_module, metadata
from importlib.util import find_spec
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))
from validate_local import attempts, deny_network, ipv6_probes

sys.addaudithook(deny_network)
site, module = sys.argv[1:]
sys.path.insert(0, site)
assert find_spec("roamloop_reconcile") is None, "standalone test requires a clean SDK venv"
splits = ("train", "eval")


def summaries(rows):
    assert len(rows) == 24 and all(r[1] > 0 for r in rows)
    trace = json.dumps(rows, separators=(",", ":"), sort_keys=True).encode()
    return dict(episodes=len(rows), decisions=sum(len(r[0]) for r in rows),
                mean_reward=round(sum(r[1] for r in rows) / len(rows), 8),
                trace_sha256=sha256(trace).hexdigest())


async def prime():
    import verifiers.v1 as vf
    from verifiers.v1.trace import AgentInfo, TraceTask
    from verifiers.v1.utils.loaders import load_environment, resolve_env_config

    dist = module.replace("_", "-")
    timing = module == "roamloop_training"
    report = {}
    for split in splits:
        cfg = resolve_env_config({"taskset": {"id": dist, "split": split}})
        env = load_environment(cfg)
        assert type(env).__module__ == module + ".vf_adapter"
        if timing:
            from roamloop_training.game import policy
        else:
            from roamloop_evidence.policies import decision

        class Player:
            @asynccontextmanager
            async def interaction(self, task):
                self.moves = []
                self.trace = vf.Trace(task=TraceTask.from_task(task), agent=AgentInfo(config=cfg.player))
                yield self

            async def turn(self, text):
                view = json.loads(text)
                action = {"op": policy(view)} if timing else decision(view)
                if self.invalid:
                    action = {"op": "unknown"}
                self.moves.append([view, action])
                return vf.Segment(messages=[vf.AssistantMessage(content=json.dumps(action))])

        async def episode(task, invalid):
            player = Player()
            player.invalid = invalid
            await env.run(task, SimpleNamespace(player=player))
            return [player.moves, float(player.trace.reward)]

        tasks = list(env.taskset)
        assert len(set(t.data.id for t in tasks)) == 24
        report[split] = summaries([await episode(t, False) for t in tasks])
        assert (await episode(tasks[0], True))[1] == 0
    return {"loaded_id": dist, "results": report, "invalid_zero": 2}


def openenv():
    from openenv import AutoEnv, AutoAction
    from openenv.core.env_server import deserialize_action, serialize_observation
    from openenv.auto._discovery import get_discovery
    name = "roamloop_lab"
    info = AutoEnv.get_env_info(name)
    assert info["spec_version"] in (1, "1") and info["name"] == name + "_env"
    client_cls = AutoEnv.get_env_class(name)
    action_cls = AutoAction.from_env(name)
    observation_cls = get_discovery().get_environment_by_name(name).get_observation_class()
    assert client_cls.__name__ == "RoamloopLabEnv" and action_cls.__name__ == "RoamloopLabAction"
    from importlib.resources import files
    from yaml import safe_load
    manifest = safe_load(files(module).joinpath("openenv.yaml").read_text())
    target, attr = manifest["app"].split(":")
    app = getattr(import_module(target), attr)
    dist = metadata.distribution(info["package"])
    entry, = [ep for ep in dist.entry_points if ep.name == "server"]
    assert entry.load() is import_module(target).main
    from roamloop_lab_env.environment import RoamloopLabEnvironment
    from roamloop_lab_env._timing.game import policy
    from roamloop_lab_env._evidence.policies import decision
    routes = sorted({route.path for route in app.routes if hasattr(route, "path")})
    expected = ["/reset", "/step", "/state", "/ws"]
    assert all(route in routes for route in expected), routes
    # No URL, HTTP, WebSocket, Docker, or service call. Exercise both SDK codecs in memory.
    client = object.__new__(client_cls)

    def encode_obs(obs):
        result = client._parse_result(json.loads(json.dumps(serialize_observation(obs))))
        assert isinstance(result.observation, observation_cls) and result.observation == obs
        assert result.done == obs.done and result.reward == obs.reward

    def rejected(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("action was accepted")

    output = {}
    for exercise in ("timing", "evidence"):
        output[exercise] = {}
        with closing(RoamloopLabEnvironment()) as env:
            for split in splits:
                rows = []
                for seed in range(24):
                    obs = env.reset(seed=seed, episode_id="sample", exercise=exercise, split=split)
                    encode_obs(obs)
                    assert env.state.episode_id == "sample"
                    moves = []
                    while not obs.done:
                        view = obs.view
                        move = {"op": policy(view)} if exercise == "timing" else decision(view)
                        moves.append([view, move])
                        body = client._step_payload(action_cls(**move))
                        obs = env.step(deserialize_action(json.loads(json.dumps(body)), action_cls))
                        encode_obs(obs)
                        s = client._parse_state(env.state.model_dump(mode="json"))
                        assert s.step_count == len(moves) and s.view == obs.view
                        assert s.done == obs.done and s.reward == obs.reward
                        assert obs.done or obs.reward == 0
                    rejected(lambda: env.step(action_cls(**move)))
                    rows.append([moves, float(obs.reward)])
                output[exercise][split] = summaries(rows)
            rejected(lambda: env.reset(seed=-1))
            env.reset(exercise=exercise)
            rejected(lambda: env.reset(exercise=exercise))
            rejected(lambda: env.step(action_cls(op="stop" if exercise == "timing" else "wait")))
            assert env.state.step_count == 0
        rejected(lambda: env.reset())
    with closing(RoamloopLabEnvironment()) as env:
        env.reset(exercise="evidence")
        obs = env.step(action_cls(op="submit", verdicts=dict.fromkeys("ABC", "clear")))
        assert obs.done and obs.reward == 0
        env.reset(exercise="timing")
        while not env.state.done:
            env.step(action_cls(op="wait"))
        assert env.state.reward == 0
    return {"discovery": info, "routes": expected, "results": output,
            "entry_point": entry.value, "manifest_app": manifest["app"],
            "controls": ["unfinished_reset", "wrong_exercise", "terminal_step", "negative_seed",
                         "closed_reset", "unread_guess_zero", "wait_only_zero"]}


if __name__ == "__main__":
    result = openenv() if module == "roamloop_lab_env" else asyncio.run(prime())
    assert Path(import_module(module).__file__).is_relative_to(site)
    for key, imported in list(sys.modules.items()):
        if key.startswith("roamloop_"):
            assert Path(imported.__file__).is_relative_to(site), key
    assert not attempts, attempts
    result["blocked_ipv6_feature_probes"] = len(ipv6_probes)
    print(json.dumps(result))
