from collections import defaultdict
from dataclasses import replace
from itertools import product
import json
import unittest

from baseline import apportion, decide, evaluate
from tickets import TicketEnv, allocate, cases, oracle


def through_chat(case):
    env = TicketEnv(case)
    obs = env.reset()
    while not obs["closed"]:
        obs = env.step({"op": "next"})
    return env


class TicketsTest(unittest.TestCase):
    def test_transcript_and_ledger_bounds(self):
        buckets = defaultdict(set)
        bags = defaultdict(set)
        for c in cases():
            env = TicketEnv(c)
            states = [env.state()]
            while not states[-1]["closed"]:
                states.append(env.step({"op": "next"}))
            self.assertTrue(all(s["ledger"] is None and not s["reward"] for s in states))
            canonical = json.dumps(oracle(c), sort_keys=True)
            buckets[json.dumps(states)].add(canonical)
            bags[json.dumps((c.order, sorted(c.messages), c.ledger))].add(canonical)
        self.assertEqual([len(g) for g in buckets.values()], [4] * 8)
        self.assertEqual([len(g) for g in bags.values()], [2] * 16)

    def test_transition_guards(self):
        c = next(cases())
        env = TicketEnv(c)
        initial = env.state()
        self.assertEqual(
            set(initial), {"order", "turns", "ledger", "closed", "steps", "done", "reward"}
        )
        for bad in ({"op": "read"}, {"op": "submit", "answer": oracle(c)}, {"op": "next", "paid": 1}):
            with self.assertRaises(ValueError):
                env.step(bad)
            self.assertEqual(env.state(), initial)
        env = through_chat(c)
        guess = env.step({"op": "submit", "answer": oracle(c)})
        self.assertTrue(guess["done"])
        self.assertEqual(guess["reward"], 0)
        with self.assertRaises(ValueError):
            env.step({"op": "read"})
        self.assertEqual(env.reset(), initial)
        env = through_chat(c)
        obs = env.step({"op": "read"})
        obs["order"]["tax"] = 0
        obs["ledger"]["posted"] = 999
        self.assertEqual(env.state()["order"], c.order)
        self.assertEqual(env.state()["ledger"], c.ledger)

    def test_no_partial_or_numeric_type_credit(self):
        c = next(cases())
        for bad in ({"cash_now": 3569.0}, {"points_now": True}, {"notes": "ok"}, {"lines": []}):
            env = through_chat(c)
            env.step({"op": "read"})
            before = env.state()
            with self.assertRaises(ValueError):
                env.step({"op": "read"})
            self.assertEqual(before, env.state())
            self.assertEqual(env.step({"op": "submit", "answer": oracle(c) | bad})["reward"], 0)

    def test_independent_rounding_and_conservation(self):
        self.assertEqual(allocate(2, [1, 1, 1]), [1, 1, 0])
        for weights in product((1, 3, 11), repeat=3):
            for total in range(18):
                units = allocate(total, weights)
                self.assertEqual(sum(units), total)
                self.assertEqual(apportion(total, weights), units)
        # First two identical units get different tax cents, even in one SKU.
        zs = list(cases())
        self.assertEqual(oracle(zs[0])["lines"][0]["tax"], 95)
        self.assertEqual(oracle(zs[4])["lines"][0]["tax"], 48)

    def test_hand_checked_bill_and_pending_boundaries(self):
        c = list(cases())[1]
        answer = oracle(c)
        self.assertEqual(
            answer["lines"],
            [
                dict(sku="Z4", cancel=2, tax=95, freight=76, used=82),
                dict(sku="B7", cancel=1, tax=36, freight=28, used=31),
                dict(sku="R2", cancel=0, tax=0, freight=0, used=0),
            ],
        )
        self.assertEqual((answer["refund_to"], answer["points_to"]), (3569, 61))
        self.assertEqual((answer["cash_now"], answer["points_now"]), (3486, 59))
        for posted, returned, pending, status in [
            (83, 2, 3486, "wait"),
            (83, 2, 3487, "review"),
            (83, 62, 0, "review"),
            (3570, 1, 0, "review"),
            (3569, 61, 0, "settled"),
            (3569, 60, 0, "apply"),
        ]:
            variant = replace(c, ledger=dict(posted=posted, returned=returned, pending=pending))
            actual = decide(through_chat(variant).step({"op": "read"}))
            self.assertEqual(actual, oracle(variant))
            self.assertEqual(actual["decision"], status)
            self.assertEqual((actual["cash_now"], actual["points_now"]), (0, int(status == "apply")))

    def test_withdraw_and_rename(self):
        c = next(cases())
        empty = replace(
            c, quantities=(0, 0, 0), messages=c.messages + (("顾客", "撤回全部撤单申请。"),)
        )
        renamed = replace(
            c,
            order=c.order | {"items": (("R9", 3, 1253), *c.order["items"][1:])},
            messages=tuple((r, t.replace("Z4", "R9")) for r, t in c.messages),
        )
        for case in (empty, renamed):
            obs = through_chat(case).step({"op": "read"})
            self.assertEqual(decide(json.loads(json.dumps(obs))), oracle(case))
        self.assertEqual(oracle(empty)["decision"], "settled")

    def test_measured_controls(self):
        expected = {
            "rules": (32, 32, 0),
            "first_only": (0, 27, 24),
            "floor_only": (0, 29, 0),
            "uncapped": (16, 32, 12),
            "ignore_pending": (24, 24, 8),
            "target_as_delta": (17, 32, 15),
        }
        for rule, (correct, status, excess) in expected.items():
            self.assertEqual(
                evaluate("eval", rule), dict(n=32, exact=correct, decision=status, excess=excess)
            )
        self.assertEqual(evaluate("train", "rules")["exact"], 32)
        self.assertEqual(evaluate("train", "uncapped")["exact"], 32)


if __name__ == "__main__":
    unittest.main()
