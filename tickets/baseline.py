"""Rules for the public Chinese grammar. Only the evaluator has access to cases."""

from collections import Counter
import re


def intent(order, turns):
    purchased = {sku: n for sku, n, _ in order["items"]}
    scope = dict.fromkeys(purchased, 0)
    ceiling = None
    for role, text in turns:
        if role != "顾客":
            continue
        if text == "撤整单。":
            scope = purchased.copy()
        elif text == "撤回全部撤单申请。":
            scope = dict.fromkeys(purchased, 0)
        elif text == "现金按可退上限。":
            ceiling = None
        elif m := re.fullmatch(r"现金累计退到 (\d+)\.(\d{2}) 元。", text):
            ceiling = 100 * int(m[1]) + int(m[2])
        elif m := re.fullmatch(r"(只撤|加撤) (\w+) (\d+) 件。", text):
            if m[1] == "只撤":
                scope = dict.fromkeys(purchased, 0)
            scope[m[2]] += int(m[3])
        elif m := re.fullmatch(r"(\w+) 少撤 (\d+) 件。", text):
            scope[m[1]] -= int(m[2])
        else:
            raise ValueError("unrecognized customer message")
        if any(not 0 <= n <= purchased[sku] for sku, n in scope.items()):
            raise ValueError("invalid quantity")
    return scope, ceiling


def apportion(total, weights, floor_only=False):
    # Stable sorting preserves the invoice order for ties.
    denom = sum(weights)
    shares, rem = zip(*(divmod(w * total, denom) for w in weights))
    amounts = list(shares)
    if not floor_only:
        rank = sorted(range(len(weights)), key=rem.__getitem__, reverse=True)
        for j in rank[: total - sum(amounts)]:
            amounts[j] += 1
    return amounts


def decide(obs, rule="rules"):
    order, ledger = obs["order"], obs["ledger"]
    turns = obs["turns"][:1] if rule == "first_only" else obs["turns"]
    scope, limit = intent(order, turns)
    invoice = [(sku, i, price) for sku, qty, price in order["items"] for i in range(qty)]
    prices = [row[2] for row in invoice]
    lines = {s: dict(sku=s, cancel=n, tax=0, freight=0, used=0) for s, n in scope.items()}
    for field, pool in (("tax", "tax"), ("freight", "freight"), ("used", "points")):
        shares = apportion(order[pool], prices, rule == "floor_only")
        for (s, i, _), v in zip(invoice, shares):
            if i < scope[s]:
                lines[s][field] += v
    eligible = sum(price * scope[s] for s, _, price in order["items"])
    eligible += sum(r["tax"] + r["freight"] - r["used"] for r in lines.values())
    target = eligible if limit is None else min(eligible, limit)
    points = sum(r["used"] for r in lines.values())
    if rule != "uncapped":
        points = min(points, order["points_cap"])
    pending = 0 if rule == "ignore_pending" else ledger["pending"]
    status = "settled"
    cash = credit = 0
    if ledger["returned"] > points or ledger["posted"] + pending > target:
        status = "review"
    elif pending != 0:
        status = "wait"
    elif target != ledger["posted"] or points != ledger["returned"]:
        status = "apply"
        cash = target if rule == "target_as_delta" else target - ledger["posted"]
        credit = points - ledger["returned"]
    return dict(
        lines=list(lines.values()),
        refund_to=target,
        points_to=points,
        decision=status,
        cash_now=cash,
        points_now=credit,
    )


def evaluate(split, rule):
    from tickets import TicketEnv, cases, oracle

    stats = Counter()
    for case in cases(split):
        env = TicketEnv(case)
        obs = env.reset()
        while not obs["closed"]:
            obs = env.step({"op": "next"})
        proposal = decide(env.step({"op": "read"}), rule)
        truth = oracle(case)
        stats["n"] += 1
        stats["exact"] += env.step({"op": "submit", "answer": proposal})["reward"]
        stats["decision"] += proposal["decision"] == truth["decision"]
        stats["excess"] += any(proposal[k] > truth[k] for k in ("cash_now", "points_now"))
    return dict(stats)


if __name__ == "__main__":
    for split in ("train", "eval"):
        print(split)
        for name in (
            "rules",
            "first_only",
            "floor_only",
            "uncapped",
            "ignore_pending",
            "target_as_delta",
        ):
            print(f"  {name:18s}", evaluate(split, name))
