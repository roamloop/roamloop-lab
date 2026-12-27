"""Isolated process. The only allowed peer is one assigned IPv4 loopback port."""
import asyncio
from contextlib import AsyncExitStack
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import sys

site, port, capacity, role = sys.argv[1:]
port, capacity = int(port), int(capacity)
HOST = "127.0.0.1"
sys.path.insert(0, site)


def local_only(event, args):
    if event in ("socket.connect", "socket.bind", "socket.sendto"):
        if args[0].family not in (socket.AF_INET, socket.AF_INET6):
            return
        if event == "socket.bind" and args[0].family == socket.AF_INET6 and (
                args[1][:2] == ("::1", 0) and sys._getframe(1).f_code.co_name == "_has_ipv6"):
            raise PermissionError("IPv6 feature probe disabled")
        if event == "socket.connect" and role == "client" and args[1][:2] == (HOST, port):
            return
    elif event.startswith("socket.get"):
        if event == "socket.getaddrinfo" and args[0] == HOST and args[1] == port:
            return
    else:
        return
    Path("blocked").write_text(event)
    raise PermissionError("Only the assigned IPv4 loopback socket is allowed")


sys.addaudithook(local_only)
from importlib.metadata import version
assert version("openenv-roamloop-lab-env") == "0.1." + str(capacity - 1)


def serve():
    import uvicorn
    import roamloop_lab_env.app as application
    assert Path(application.__file__).is_relative_to(site)
    listener = socket.socket(fileno=int(role))
    assert listener.getsockname() == (HOST, port)
    config = uvicorn.Config(application.app, host=HOST, port=port, loop="asyncio", http="h11",
                            ws="websockets-sansio", access_log=False, log_level="critical")
    uvicorn.Server(config).run(sockets=[listener])


def http(path, data=None):
    conn = HTTPConnection(HOST, port, timeout=6)
    try:
        if data is not None:
            conn.request("POST", path, json.dumps(data), {"Content-Type": "application/json"})
        else:
            conn.request("GET", path)
        response = conn.getresponse()
        body = response.read()
        return response.status, json.loads(body) if body.startswith(b"{") else None
    finally:
        conn.close()


def http_checks():
    health, body = http("/health")
    assert health == 200 and body["status"] == "healthy"
    schema, body = http("/schema")
    assert schema == 200 and {"action", "observation", "state", "reset"} <= body.keys()
    metadata, body = http("/metadata")
    assert metadata == 200
    info = dict(health=health, schema=schema, metadata=metadata, metadata_version=body["version"])
    r, start = http("/reset", {"exercise": "evidence", "episode_id": "http"})
    s, state = http("/state")
    v, _ = http("/step", {"action": {"op": "stop"}})
    bad, _ = http("/step", {"action": {"op": "invalid"}})
    if capacity == 1:
        # Preserve the evidence of a known limitation. No HTTP training success is counted.
        assert [r, s, v, bad] == [200, 200, 500, 422]
        assert start["observation"]["exercise"] == "evidence"
        assert state["view"] == {} and state["episode_id"] is None
    else:
        assert body["version"] == "0.1.1" and body["name"] == "roamloop_lab_env"
        assert [r, s, v, bad] == [404] * 4
    return dict(**info, reset=r, state=s, valid_step=v, invalid_step=bad,
                status="stateless_http_step_fails" if capacity == 1 else "standalone_controls_disabled")


def choose(view):
    """Independent player. Its only input is the public decision view."""
    if "clock" in view:
        op = "wait"
        if view["clock"] + 1 >= view["release_at"]:
            op = "tick" if view["mode"] == "direct" else ("commit" if view["pending"] else "prepare")
        return {"op": op}
    verdicts = {}
    for parcel in "ABC":
        target, docs = view["manifest"][parcel], view["evidence"][parcel]
        def read(source):
            return {"op": "read", "line": parcel, "source": source}
        if "invoice" not in docs:
            return read("invoice")
        invoice = docs["invoice"]
        verdicts[parcel] = "escalate"
        if invoice["copies"] != 1 or invoice["units"] != target["units"]:
            continue
        route = invoice["route"]
        if route not in docs:
            return read(route)
        goods = docs[route]
        if route == "carrier":
            if goods["shipped"]:
                continue
            review = not goods["booked"]
        else:
            if goods["sku"] != target["sku"]:
                continue
            review = goods["reserved"] < target["units"]
        if invoice["terms"] == "prepaid":
            if "payment" not in docs:
                return read("payment")
            paid = docs["payment"]["captured"]
            if paid > target["due"]:
                continue
            review |= paid < target["due"]
        verdicts[parcel] = "review" if review else "clear"
    return {"op": "submit", "verdicts": verdicts}


async def rejects(operation, code):
    try:
        await operation
    except RuntimeError as error:
        assert str(error).endswith(f"(code: {code})"), str(error)
        return code
    raise AssertionError(f"expected SDK error {code}")


async def exercise():
    from openenv import AutoEnv, AutoAction
    Client = AutoEnv.get_env_class("roamloop_lab")
    Action = AutoAction.from_env("roamloop_lab")
    assert Path(sys.modules[Client.__module__].__file__).is_relative_to(site)

    def session():
        return Client(base_url=f"http://{HOST}:{port}", connect_timeout_s=5, message_timeout_s=8)

    async def full():
        async with session() as extra:
            return await rejects(extra.reset(), "CAPACITY_REACHED")

    async def fresh(client):
        state = await client.state()
        assert state.episode_id is None and state.step_count == 0 and not state.view and not state.done

    async def episode(client, name, split, seed):
        eid = f"{name}-{split}-{seed}"
        result = await client.reset(exercise=name, split=split, seed=seed, episode_id=eid)
        trace = []
        while True:
            state = await client.state()
            assert state.episode_id == eid and state.exercise == name and state.step_count == len(trace)
            obs = result.observation
            assert state.view == obs.view and obs.exercise == name
            assert result.reward == obs.reward == state.reward
            assert result.done == obs.done == state.done
            if result.done:
                break
            assert result.reward == 0 and len(trace) < 64
            action = choose(obs.view)
            trace.append([obs.view, action])
            result = await client.step(Action(**action))
        expected = 1.0 if name == "timing" else (100 - 5 * (len(trace) - 1)) / 100
        assert result.reward == expected
        return [trace, float(result.reward)]

    # Same task and ID on two active sockets must still have independent state.
    async def lifecycle():
        async with AsyncExitStack() as stack:
            clients = [await stack.enter_async_context(session()) for _ in range(capacity)]
            await asyncio.gather(*(fresh(c) for c in clients))
            await asyncio.gather(*(c.reset(exercise="timing", split="eval", seed=0, episode_id="shared")
                                   for c in clients))
            assert len(list(Path("tmp").rglob("episode.sqlite"))) == capacity
            before = [await c.state() for c in clients]
            await clients[-1].step(Action(op="wait"))
            assert (await clients[-1].state()).step_count == 1
            assert await full() == "CAPACITY_REACHED"
            if capacity == 2:
                assert await clients[0].state() == before[0]
            # Force an actual transport drop mid-episode. No app endpoint is replaced.
            clients[-1]._ws.transport.abort()
            for _ in range(150):
                if len(list(Path("tmp").rglob("episode.sqlite"))) == capacity - 1:
                    break
                await asyncio.sleep(0.02)
            else:
                raise AssertionError("dropped session database was retained")
            async with session() as replacement:
                await fresh(replacement)
                await replacement.reset(exercise="evidence", seed=7, episode_id="replacement")
                await replacement.step(Action(op="read", line="A", source="invoice"))
                assert (await replacement.state()).view["remaining"] == 7
                if capacity == 2:
                    assert await clients[0].state() == before[0]
                    await clients[0].step(Action(op="wait"))
                    assert (await replacement.state()).view["remaining"] == 7
                assert await full() == "CAPACITY_REACHED"
        return {"max_active": capacity, "next_connection": "CAPACITY_REACHED",
                "distinct_active_databases": capacity, "aborted_session_storage_released": True,
                "fresh_after_transport_drop": True, "same_id_isolated": capacity == 2 or None}

    async def controls(client):
        await client.reset(exercise="evidence")
        before = await client.state()
        errors = {
            "wrong_exercise": await rejects(client.step(Action(op="wait")), "VALIDATION_ERROR"),
            "incomplete_read": await rejects(client.step(Action(op="read")), "EXECUTION_ERROR"),
            "mid_episode_reset": await rejects(client.reset(), "EXECUTION_ERROR"),
        }
        assert await client.state() == before
        terminal = await client.step(Action(op="submit", verdicts=dict.fromkeys("ABC", "clear")))
        assert terminal.done and terminal.reward == 0
        done = await client.state()
        errors["after_terminal"] = await rejects(client.step(Action(op="stop")), "EXECUTION_ERROR")
        assert await client.state() == done
        result = await client.reset(exercise="timing")
        while not result.done:
            result = await client.step(Action(op="wait"))
        assert result.reward == 0 and (await client.state()).done
        return {"error_codes": errors, "invalid_state_unchanged": True, "unread_guess": 0, "always_wait": 0}

    report = {"http": http_checks(), "sessions": await lifecycle(), "results": {}}
    async with AsyncExitStack() as stack:
        clients = [await stack.enter_async_context(session()) for _ in range(capacity)]
        await asyncio.gather(*(fresh(c) for c in clients))
        report["controls"] = await controls(clients[0])
        for name in ("timing", "evidence"):
            report["results"][name] = {}
            for split in ("train", "eval"):
                rows = []
                for start in range(0, 24, capacity):
                    rows.extend(await asyncio.gather(*(episode(c, name, split, start + i)
                                                        for i, c in enumerate(clients))))
                digest = sha256(json.dumps(rows, separators=(",", ":"), sort_keys=True).encode())
                report["results"][name][split] = {
                    "episodes": len(rows), "decisions": sum(len(r[0]) for r in rows),
                    "mean_reward": round(sum(r[1] for r in rows) / len(rows), 8),
                    "trace_sha256": digest.hexdigest(),
                }
    return report


if __name__ == "__main__":
    if role == "client":
        print(json.dumps(asyncio.run(exercise())))
    else:
        serve()
