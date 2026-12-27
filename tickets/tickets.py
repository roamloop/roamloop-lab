"""Synthetic Chinese ticket stream. All amounts are integer fen or integer points."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Case:
    order: dict
    messages: tuple
    ledger: dict
    # Evaluator annotations, in invoice order. None means no customer cash ceiling.
    quantities: tuple
    ceiling: int | None


# Each row specifies SKU, number of identical units and unit price in fen.
ORDERS = {
    "train": (
        ((("T2", 3, 807), ("K8", 2, 1357), ("H1", 1, 990)), 311, 181, 157, 59),
        ((("Q9", 3, 931), ("F3", 2, 1612), ("N6", 1, 725)), 173, 97, 183, 92),
    ),
    "eval": (
        ((("Z4", 3, 1253), ("B7", 2, 941), ("R2", 1, 1138)), 257, 203, 221, 61),
        ((("D6", 4, 779), ("X2", 2, 1782), ("A3", 2, 536)), 369, 111, 131, 57),
    ),
}


def _threads(split, items):
    """Each pair swaps only the two marked customer messages."""
    a, b, _ = (r[0] for r in items)
    if split == "train":
        yield (
            ["撤整单。"],
            (f"只撤 {a} 2 件。", f"只撤 {b} 1 件。"),
            [],
            [((0, 1, 0), None), ((2, 0, 0), None)],
        )
        yield (
            [f"只撤 {a} 1 件。", f"加撤 {b} 1 件。"],
            ("现金累计退到 6.70 元。", "现金按可退上限。"),
            [],
            [((1, 1, 0), None), ((1, 1, 0), 670)],
        )
    else:
        yield (
            ["撤整单。"],
            (f"{a} 少撤 1 件。", f"只撤 {a} 2 件。"),
            [f"加撤 {b} 1 件。", "现金累计退到 95.00 元。"],
            [((2, 1, 0), 9500), ((1, 1, 0), 9500)],
        )
        yield (
            ["撤整单。", "撤回全部撤单申请。", f"加撤 {b} 1 件。", f"加撤 {a} 1 件。"],
            ("现金累计退到 5.35 元。", "现金累计退到 13.50 元。"),
            [],
            [((1, 1, 0), 1350), ((1, 1, 0), 535)],
        )


def cases(split="eval"):
    for items, tax, freight, points, cap in ORDERS[split]:
        order = dict(items=items, tax=tax, freight=freight, points=points, points_cap=cap)
        for before, edits, after, goals in _threads(split, items):
            for swap, (qty, ceiling) in enumerate(goals):
                sequence = before + list(edits[::-1] if swap else edits) + after
                chat = [("顾客", s) for s in sequence]
                chat.insert(1, ("客服", "我记的是整单，运费不退，积分应该全返。"))
                chat.append(("客服", "现金按这次新增算，我这边没看到在途。"))
                for posted, returned, pending in ((0, 0, 0), (83, 2, 0), (83, 2, 1400), (535, 44, 0)):
                    ledger = dict(posted=posted, returned=returned, pending=pending)
                    yield Case(deepcopy(order), tuple(chat), ledger, qty, ceiling)


def allocate(total, prices):
    """Oracle: exact rational quotas. Rank each remainder against all others."""
    quotas = [Fraction(total * x, sum(prices)) for x in prices]
    spare = total - sum(int(q) for q in quotas)
    fractions = [q % 1 for q in quotas]
    result = []
    for i, remainder in enumerate(fractions):
        rank = sum(f > remainder or (f == remainder and j < i) for j, f in enumerate(fractions))
        result.append(int(quotas[i]) + int(rank < spare))
    return result


def oracle(case):
    """Score annotations and ledger without executing a policy or parsing its answer."""
    order, ledger = case.order, case.ledger
    prices = [price for _, qty, price in order["items"] for _ in range(qty)]
    fees = [allocate(order[k], prices) for k in ("tax", "freight", "points")]
    i = cash = points = 0
    lines = []
    if len(case.quantities) != len(order["items"]):
        raise ValueError("incomplete case annotation")
    for (sku, qty, price), n in zip(order["items"], case.quantities):
        if not 0 <= n <= qty:
            raise ValueError("invalid case quantity")
        tax, shipping, used = (sum(row[i : i + n]) for row in fees)
        lines.append(dict(sku=sku, cancel=n, tax=tax, freight=shipping, used=used))
        cash += n * price + tax + shipping - used
        points += used
        i += qty
    cash = min(cash, case.ceiling) if case.ceiling is not None else cash
    points = min(points, order["points_cap"])
    cash_gap = cash - ledger["posted"]
    point_gap = points - ledger["returned"]
    if cash_gap < ledger["pending"] or point_gap < 0:
        decision = "review"
    elif ledger["pending"]:
        decision = "wait"
    elif cash_gap or point_gap:
        decision = "apply"
    else:
        decision = "settled"
    return dict(
        lines=lines,
        refund_to=cash,
        points_to=points,
        decision=decision,
        cash_now=cash_gap if decision == "apply" else 0,
        points_now=point_gap if decision == "apply" else 0,
    )


def exact(actual, wanted):
    """JSON equality with strict integer types, no boolean/float aliases."""
    if type(actual) is not type(wanted):
        return False
    if isinstance(wanted, dict):
        return actual.keys() == wanted.keys() and all(exact(actual[k], v) for k, v in wanted.items())
    if isinstance(wanted, list):
        return len(actual) == len(wanted) and all(exact(a, b) for a, b in zip(actual, wanted))
    return actual == wanted


class TicketEnv:
    def __init__(self, case):
        self._case = deepcopy(case)
        self.reset()

    def reset(self):
        self._seen = 1
        self._read = self._done = False
        self._reward = 0
        return self.state()

    def state(self):
        c = self._case
        return deepcopy(
            dict(
                order=c.order,
                turns=c.messages[: self._seen],
                closed=self._seen == len(c.messages),
                ledger=c.ledger if self._read else None,
                steps=self._seen - 1 + self._read + self._done,
                reward=self._reward,
                done=self._done,
            )
        )

    def step(self, action):
        if self._done or type(action) is not dict:
            raise ValueError("invalid action or terminal ticket")
        closed = self._seen == len(self._case.messages)
        if not closed and action == {"op": "next"}:
            self._seen += 1
        elif closed and not self._read and action == {"op": "read"}:
            self._read = True
        elif closed and action.get("op") == "submit" and set(action) == {"op", "answer"}:
            self._reward = int(self._read and exact(action["answer"], oracle(self._case)))
            self._done = True
        else:
            raise ValueError("invalid action for this phase")
        return self.state()
