"""RoamLoop receipt routing. All identities, fields and timing windows are synthetic."""

from dataclasses import dataclass
from itertools import product

LIMIT = 3
DEADLINE = 4
LATENCY = {"index": 1, "ledger": 1, "scanner": 2}
PRICE = {"index": 2, "ledger": 1, "scanner": 3}
IDS = ("P7", "N4", "V2")
LABELS = ("exact", "short")

# Each character describes the response to a call issued at t=0,1,2,3.
# + complete receipt, . missing quantity, digit 429 with absolute retry_at.
# Column order is ledger, scanner. A row stays fixed for one run.
WINDOWS = {
    "train": (("++++", "333+"), ("333+", "++++"), ("....", "++++")),
    "eval": (("++55", "...."), ("22++", "...."), ("5555", "++++"), ("....", "22++")),
    "healthy": (("++++", "++++"),),
}


@dataclass(frozen=True)
class World:
    split: str
    row: int
    selected: int
    label: str
    ids: tuple = IDS

    def __post_init__(self):
        if (
            self.split not in WINDOWS
            or self.row not in range(len(WINDOWS[self.split]))
            or self.selected not in range(3)
            or self.label not in LABELS
            or type(self.ids) is not tuple
            or len(self.ids) != 3
            or any(not isinstance(i, str) or not i for i in self.ids)
            or len(set(self.ids)) != 3
        ):
            raise ValueError("invalid world")


def worlds(split, ids=IDS):
    return [
        World(split, r, i, y, ids)
        for r, i, y in product(range(len(WINDOWS[split])), range(3), LABELS)
    ]


def proof(view):
    """Public fact recognizer. A ticket match without its quantity is insufficient."""
    for reply in view["replies"]:
        if reply.get("ticket") == "selected" and "units" in reply:
            return "exact" if reply["units"] == view["expected_units"] else "short"
    return None


class ReceiptEnv:
    """The evaluator binds a world once. The policy receives disconnected views."""

    def __init__(self, world):
        self._world = world
        self._started = False

    def reset(self):
        if self._started and not self.done:
            raise ValueError("finish the active episode")
        self._started = True
        self.clock = self.calls = self.fee = self.steps = 0
        self.reward = 0
        self.done = False
        self._pending = []
        self._replies = []
        return self.state()

    def state(self):
        if not self._started:
            raise ValueError("call reset first")
        return {
            "ids": list(self._world.ids),
            "expected_units": 10,
            "clock": self.clock,
            "remaining": LIMIT - self.calls,
            "deadline": DEADLINE,
            "fee": self.fee,
            "replies": [dict(r) for r in self._replies],
            "pending": [dict(q) for q in self._pending],
            "done": self.done,
            "reward": self.reward,
        }

    def _reply(self, q):
        w = self._world
        target = w.ids[w.selected]
        if q["source"] == "index":
            return {**q, "status": 200, "id": target}
        col = 0 if q["source"] == "ledger" else 1
        symbol = WINDOWS[w.split][w.row][col][q["sent"]]
        if symbol.isdigit():
            return {**q, "status": 429, "retry_at": int(symbol)}
        chosen = q["id"] == target
        reply = {**q, "status": 200, "ticket": "selected" if chosen else "other"}
        if symbol == "+":
            reply["units"] = 9 if chosen and w.label == "short" else 10
        return reply

    def step(self, action):
        if not self._started or self.done or type(action) is not dict:
            raise ValueError("expected one action in an active episode")
        op = action.get("op")
        if op == "submit":
            if set(action) != {"op", "answer"} or action["answer"] not in LABELS:
                raise ValueError("submit exact or short")
            self.reward = int(
                proof(self.state()) == action["answer"] == self._world.label
            )
            self.steps += 1
            self.done = True
            return self.state()
        if self.clock == DEADLINE:
            raise ValueError("only a terminal answer may follow the deadline")
        if op == "read":
            source = action.get("source")
            expected = {"op", "source"} if source == "index" else {"op", "source", "id"}
            if (
                set(action) != expected
                or source not in ("ledger", "scanner", "index")
                or self.calls >= LIMIT
                or (source != "index" and action["id"] not in self._world.ids)
            ):
                raise ValueError("invalid query or exhausted budget")
            self._pending.append(
                {
                    "source": source,
                    "sent": self.clock,
                    "due": self.clock + LATENCY[source],
                    **({"id": action["id"]} if "id" in action else {}),
                }
            )
            self.calls += 1
            self.fee += PRICE[source]
        elif action != {"op": "wait"}:
            raise ValueError("unknown action")
        self.clock += 1
        self.steps += 1
        self._replies.extend(
            self._reply(q) for q in self._pending if q["due"] == self.clock
        )
        self._pending = [q for q in self._pending if q["due"] > self.clock]
        return self.state()


def command(view, token):
    if token == "-":
        return {"op": "wait"}
    if token == "I":
        return {"op": "read", "source": "index"}
    target = (
        next(r["id"] for r in view["replies"] if r["source"] == "index")
        if token[1] == "*"
        else view["ids"][int(token[1])]
    )
    return {
        "op": "read",
        "source": {"L": "ledger", "S": "scanner"}[token[0]],
        "id": target,
    }


def choose(view, plan=None):
    """A fixed script or a single feedback rule shared across the three panels."""
    found = proof(view)
    if found or view["clock"] == DEADLINE:
        return {"op": "submit", "answer": found or "exact"}
    if plan is not None:
        return command(view, plan[view["clock"]])
    if view["clock"] == 0:
        return command(view, "I")
    if view["clock"] == 1:
        return command(view, "L*")
    if not view["remaining"]:
        return command(view, "-")
    first = view["replies"][-1]
    retry = first.get("retry_at", DEADLINE)
    if retry < DEADLINE:
        return command(view, "L*" if view["clock"] >= retry else "-")
    return command(view, "S*")


def run(world, plan=None):
    env = ReceiptEnv(world)
    view = env.reset()
    while not view["done"]:
        action = choose(view, plan)
        view = env.step(action)
    return {
        "certified": view["reward"],
        "correct": int(world.label == action["answer"]),
        "fee": env.fee,
        "calls": env.calls,
        "elapsed": env.clock,
    }
