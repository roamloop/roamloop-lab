"""Exact schedule search. Recheck each winning certificate on the event simulator."""

from collections import Counter
from itertools import product
import json

from routing import DEADLINE, LATENCY, LIMIT, PRICE, WINDOWS, run, worlds


def plans(pointer):
    tokens = ("-", "I", "L0", "L1", "L2", "S0", "S1", "S2")
    if pointer:
        tokens += ("L*", "S*")
    for plan in product(tokens, repeat=DEADLINE):
        if DEADLINE - plan.count("-") > LIMIT:
            continue
        if any(t.endswith("*") and "I" not in plan[:i] for i, t in enumerate(plan)):
            continue
        yield plan


def totals(split, plan):
    """Coverage formula over label pairs, without running the interactive environment."""
    scripts = []
    for t, token in enumerate(plan):
        if token == "-":
            continue
        source = {"I": "index", "L": "ledger", "S": "scanner"}[token[0]]
        scripts.append((t, token, t + LATENCY[source], PRICE[source]))
    covered = fees = calls = elapsed = 0
    for windows, selected in product(WINDOWS[split], range(3)):
        # An early complete response cancels the remaining script, never prior invoices.
        end = DEADLINE + 1
        for t, token, due, cost in scripts:
            if t >= end:
                break
            calls += 1
            fees += cost
            if token != "I" and token[1] in (str(selected), "*") and due <= DEADLINE:
                if windows[int(token[0] == "S")][t] == "+":
                    end = min(end, due)
        elapsed += min(end, DEADLINE)
        covered += int(end <= DEADLINE)
    return {
        "certified": 2 * covered,
        "correct": 3 * len(WINDOWS[split]) + covered,
        "fee": 2 * fees,
        "calls": 2 * calls,
        "elapsed": 2 * elapsed,
    }


def benchmark(split, plan=None):
    counts = Counter()
    for world in worlds(split):
        counts.update(run(world, plan))
    return dict(counts)


def fixed(split, pointer):
    hist = Counter()
    best = None
    for plan in plans(pointer):
        stats = totals(split, plan)
        hist[stats["certified"]] += 1
        rank = (
            -stats["certified"],
            stats["fee"],
            stats["calls"],
            stats["elapsed"],
            plan,
        )
        if best is None or rank < best[0]:
            best = (rank, plan, stats)
    _, plan, stats = best
    if benchmark(split, plan) != stats:
        raise AssertionError("coverage formula and event simulation disagree")
    return {
        "scripts": sum(hist.values()),
        "coverage_histogram": {str(k): v for k, v in sorted(hist.items())},
        "plan": list(plan),
        **stats,
    }


def report():
    return {
        split: {
            "worlds": len(worlds(split)),
            "no_reads": benchmark(split, ("-",) * DEADLINE),
            "fixed": fixed(split, False),
            "pointer": fixed(split, True),
            "feedback": benchmark(split),
        }
        for split in WINDOWS
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
