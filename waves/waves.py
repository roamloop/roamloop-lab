"""One carrier slot per tick. Public observations deliberately exclude future events."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
import json


def valid(ok, message):
    if not ok:
        raise ValueError(message)


def number(x, minimum=0):
    return type(x) is int and x >= minimum


def fits(stock, q):
    return all(stock.get(k, 0) >= n for k, n in q.items())


def last(order):
    return order["due"] - order["lead"]


def wait():
    return {"op": "wait"}


def read():
    return {"op": "read"}


def ship(order):
    return {"op": "ship", "id": order["id"], "version": order["version"]}


def available(state):
    return [o for o in state["orders"] if o["release"] <= state["t"] <= last(o)
            and fits(state["stock"], o["q"])]


def validate(plan):
    h, stock = plan["horizon"], plan["stock"]
    valid(number(h, 1) and stock and all(isinstance(k, str) and k and number(n)
          for k, n in stock.items()), "invalid horizon or initial stock")

    def quantities(q):
        valid(bool(q) and all(k in stock and number(n, 1) for k, n in q.items()), "invalid SKU")

    def check(o):
        valid(set(o) == {"id", "release", "due", "lead", "q", "value"}, "order fields")
        valid(isinstance(o["id"], str) and o["id"] and number(o["release"]) and
              number(o["lead"], 1) and number(o["due"], 1) and number(o["value"], 1)
              and o["release"] <= last(o) and o["due"] <= h, "order window")
        quantities(o["q"])

    known = {}
    for o in plan["orders"]:
        check(o)
        valid(o["id"] not in known, "duplicate order")
        known[o["id"]] = o
    prior = 0
    for e in plan.get("events", []):
        valid(number(e["at"], 1) and prior <= e["at"] < h and number(e["delay"]), "event clock")
        prior = e["at"]
        op = e["op"]
        valid(op in ("add", "replace", "cancel", "supply"), "event operation")
        field = {"cancel":"id", "supply":"q"}.get(op,"order")
        valid(set(e) == {"op", "at", "delay", field}, "event fields")
        if op == "supply":
            quantities(e["q"])
        elif op == "cancel":
            valid(e["id"] in known and known[e["id"]] is not None, "unknown order")
            known[e["id"]] = None
        else:
            o = e["order"]
            check(o)
            i = o["id"]
            valid((op == "add" and i not in known) or
                  (op == "replace" and known.get(i) is not None), "invalid revision")
            valid(last(o) >= prior, "event outside window")
            known[i] = o


class Wave:
    """The evaluator owns this object. Policies receive only a copy from state()."""

    def __init__(self, plan):
        self.reset(plan)

    def reset(self, plan):
        validate(plan)
        p = deepcopy(plan)
        self.t, self.h = 0, p["horizon"]
        self.total = Counter(p["stock"])
        self.stock = self.total.copy()
        self.orders = {o["id"]: dict(o, version=1) for o in p["orders"]}
        self.events = p.get("events", [])
        self.revisions = {i: 1 for i in self.orders}
        self.mail, self.log = [], []
        self.transit, self.delivered = {}, {}
        self.cancelled, self.expired = set(), set()
        self.short_at_expiry = set()
        self.stats = Counter()
        self.feedback = "reset"
        self._sync()
        self.check()
        return self.state()

    def _sync(self):
        self.known, self.visible = self.orders.copy(), self.stock.copy()
        self.seen = self.revisions.copy()
        self.checked = self.t

    def state(self):
        state = dict(t=self.t, horizon=self.h, done=self.t == self.h,
                     stock=dict(self.visible), checked=self.checked, feedback=self.feedback,
                     orders=[self.known[i] for i in sorted(self.known) if last(self.known[i]) >= self.t],
                     in_transit=sorted(self.transit), delivered=sorted(self.delivered))
        return deepcopy(state)

    def _event(self, e):
        if e["op"] == "supply":
            self.stock.update(e["q"])
            self.total.update(e["q"])
            self.mail.append((e, None, None))
            return "received"
        i = e.get("id") or e["order"]["id"]
        if e["op"] != "add" and i not in self.orders:
            return "already_closed"
        rev = self.revisions.get(i, 0) + 1
        self.revisions[i] = rev
        if e["op"] == "cancel":
            self.cancelled.add(i)
            del self.orders[i]
            order = None
        else:
            order = dict(e["order"], version=rev)
            self.orders[i] = order
        self.mail.append((e, i, order))
        return "accepted"

    def _begin(self):
        for i, (arrival, o) in list(self.transit.items()):
            if arrival == self.t:
                assert arrival <= o["due"]
                self.delivered[i] = o
                del self.transit[i]
                self.log.append(dict(t=self.t, event="delivery", order=o))
        for i, o in list(self.orders.items()):
            if last(o) < self.t:
                self.expired.add(i)
                if not fits(self.stock, o["q"]):
                    self.short_at_expiry.add(i)
                del self.orders[i]
                self.log.append(dict(t=self.t, event="expired", order=o))

        for e in self.events:
            if e["at"] == self.t:
                result = self._event(e)
                self.log.append(dict(t=self.t, event=e["op"], data=e, result=result))
        for e, i, order in self.mail:
            if e["at"] + e["delay"] != self.t or e["at"] <= self.checked:
                continue
            if i is None:
                self.visible.update(e["q"])
            elif i not in self.transit and i not in self.delivered:
                rev = self.revisions[i] if order is None else order["version"]
                if rev > self.seen.get(i, 0):
                    self.seen[i] = rev
                    if order is None:
                        self.known.pop(i, None)
                    else:
                        self.known[i] = order
    def step(self, action):
        valid(self.t < self.h and isinstance(action, dict), "terminal or invalid action")
        op = action.get("op")
        valid(op in ("read", "wait", "ship"), "invalid operation")
        if op == "ship":
            valid(set(action) == {"op","id","version"} and isinstance(action["id"], str)
                  and number(action["version"], 1), "ship needs ID and version")
            i = action["id"]
            o = self.orders.get(i)
            if i not in self.known or self.known[i]["version"] != action["version"]:
                result = "unobserved"
            elif not o or o["version"] != action["version"]:
                self.known.pop(i)
                result = "changed"
            elif not o["release"] <= self.t <= last(o):
                result = "outside_window"
            elif not fits(self.visible, o["q"]):
                result = "insufficient_visible_stock"
                self.stats["short_attempts"] += 1
            else:
                self.stock.subtract(o["q"])
                self.visible.subtract(o["q"])
                self.transit[i] = (self.t + o["lead"], o)
                del self.orders[i], self.known[i]
                result = "dispatched"
        else:
            valid(set(action) == {"op"}, "unexpected action fields")
            if op == "read":
                self._sync()
            result = op
        self.stats[op] += 1
        self.feedback = result
        self.log.append(dict(t=self.t, action=deepcopy(action), result=result))
        self.t += 1
        self._begin()
        self.check()
        return self.state()

    def check(self):
        accounted = self.stock.copy()
        for o in [*self.delivered.values(), *(x[1] for x in self.transit.values())]:
            accounted.update(o["q"])
        assert accounted == self.total and all(0 <= self.visible[k] <= n for k,n in self.stock.items())
        parts = [set(self.orders), set(self.transit), set(self.delivered), self.cancelled, self.expired]
        assert set.union(*parts) == set(self.revisions)
        assert sum(map(len, parts)) == len(self.revisions)
        assert sum(self.stats[k] for k in ("read","ship","wait")) == self.t
        if self.t == self.h:
            assert not self.transit and not self.orders

    def audit(self):
        self.check()
        return deepcopy(dict(score=sum(o["value"] for o in self.delivered.values()),
            delivered=sorted(self.delivered), expired=sorted(self.expired),
            expired_short=sorted(self.short_at_expiry), cancelled=sorted(self.cancelled),
            reads=self.stats["read"], attempts=self.stats["ship"], waits=self.stats["wait"],
            short_attempts=self.stats["short_attempts"], stock=dict(self.stock), supply=dict(self.total),
            timeline=self.log))


def earliest(s):
    jobs = available(s)
    return ship(min(jobs, key=lambda x:(last(x), -x["value"], x["id"]))) if jobs else wait()


def density(s):
    jobs = available(s)
    return ship(min(jobs,key=lambda x:(-x["value"]/sum(x["q"].values()), last(x), x["id"]))) if jobs else wait()


def replan(s):
    """Exact deterministic DP for the visible order book, recomputed after every action."""
    items = sorted(s["stock"])
    jobs = sorted(s["orders"], key=lambda o:(last(o),o["id"]))
    usage = [tuple(o["q"].get(k,0) for k in items) for o in jobs]

    @lru_cache(None)
    def value(t, mask, stock):
        if t >= s["horizon"] or not mask:
            return 0, None
        best, choice = -1, None
        for i,o in enumerate(jobs):
            if mask & (1<<i) and o["release"] <= t <= last(o):
                rest = tuple(a-b for a,b in zip(stock,usage[i]))
                if min(rest) >= 0:
                    reward = o["value"] + value(t+1, mask ^ (1<<i), rest)[0]
                    if reward > best:
                        best, choice = reward, i
        idle = value(t+1, mask, stock)[0]
        return (idle,None) if idle > best else (best,choice)

    _, j = value(s["t"], (1<<len(jobs))-1, tuple(s["stock"][k] for k in items))
    return wait() if j is None else ship(jobs[j])


def refresh(s):
    action = replan(s)
    if s["feedback"] == "changed" or (action == wait() and s["checked"] < s["t"]):
        return read()
    return action


def run(plan, policy):
    env = Wave(plan)
    while not env.state()["done"]:
        env.step(policy(env.state()))
    return env.audit()


def key(state):
    return json.dumps(state, sort_keys=True, separators=(",",":"))


def solve(worlds, oracle=False):
    """Public-history decision tree for a finite uniform prior, or a relaxed upper bound."""
    if oracle:
        assert len(worlds)==1
        worlds[0]._sync()
    s = worlds[0].state()
    assert all(w.state()==s for w in worlds)
    if s["done"]:
        return sum(w.audit()["score"] for w in worlds), None
    moves = [ship(o) for o in available(s)] + [wait()]
    if not oracle:
        moves.append(read())
    best, tree = -1, None
    for move in moves:
        groups = {}
        for w in worlds:
            nxt = deepcopy(w)
            obs = nxt.step(move)
            groups.setdefault(key(obs),[]).append(nxt)
        score, children = 0, {}
        for label, group in groups.items():
            total, child = solve(group,oracle)
            score += total
            children[label] = child
        if score > best:
            best, tree = score, (move,children)
    return best, tree


def follow(plan, tree):
    w = Wave(plan)
    while not w.state()["done"]:
        move,children = tree
        tree = children[key(w.step(move))]
    return w.audit()

