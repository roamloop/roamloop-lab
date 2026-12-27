"""Independent event replay and indistinguishability checks over every allowed script."""

from contextlib import closing
from importlib.util import find_spec
from itertools import permutations
import json
from pathlib import Path
import unittest

from routing import (
    DEADLINE,
    IDS,
    LIMIT,
    WINDOWS,
    ReceiptEnv,
    choose,
    command,
    proof,
    run,
    worlds,
)
from study import benchmark, plans, report, totals


class CertificateTests(unittest.TestCase):
    def test_certificate_and_independent_counting_bounds(self):
        data = report()
        self.assertEqual(
            data, json.loads(Path(__file__).with_name("certificate.json").read_text())
        )
        panel = data["eval"]
        # From the published windows: three calls, only one slot can cover two rows.
        self.assertEqual(panel["fixed"]["certified"], 2 * (2 + 1 + 1))
        self.assertEqual(panel["pointer"]["certified"], 2 * 3 * (2 + 1))
        self.assertEqual(panel["feedback"]["certified"], 24)
        self.assertEqual(panel["no_reads"]["correct"], 12)
        self.assertEqual(panel["fixed"]["scripts"], 1695)
        self.assertEqual(panel["pointer"]["scripts"], 1883)
        self.assertTrue(set(WINDOWS["train"]).isdisjoint(WINDOWS["eval"]))

    def test_every_formula_matches_all_realized_calls_and_replies(self):
        raw = set(plans(False))
        extended = set(plans(True))
        self.assertTrue(raw < extended)
        for split in WINDOWS:
            for plan in extended:
                actual = benchmark(split, plan)
                self.assertEqual(actual, totals(split, plan), (split, plan))
                n = len(worlds(split))
                self.assertEqual(2 * actual["correct"], n + actual["certified"])

    def test_paired_histories_identical_until_first_complete_target_receipt(self):
        for split in WINDOWS:
            panel = worlds(split)
            for a, b in zip(panel[::2], panel[1::2], strict=True):
                for plan in plans(True):
                    env1, env2 = ReceiptEnv(a), ReceiptEnv(b)
                    left, right = env1.reset(), env2.reset()
                    for token in plan:
                        self.assertEqual(left, right)
                        action = command(left, token)
                        left, right = env1.step(action), env2.step(action)
                        if proof(left):
                            self.assertEqual(
                                (proof(left), proof(right)), ("exact", "short")
                            )
                            break
                    else:
                        self.assertEqual(left, right)

    def test_identifier_permutation_and_healthy_negative_control(self):
        for split, panel in report().items():
            for method in ("fixed", "pointer", "feedback"):
                reference = panel[method]
                positional = [run(w, reference.get("plan")) for w in worlds(split)]
                for ids in [*permutations(IDS), *permutations(("F-9", "R-33", "A-50"))]:
                    runs = [run(w, reference.get("plan")) for w in worlds(split, ids)]
                    self.assertEqual(runs, positional)
                    for field in runs[0]:
                        self.assertEqual(sum(r[field] for r in runs), reference[field])
        health = report()["healthy"]
        self.assertEqual(health["fixed"]["certified"], health["feedback"]["certified"])
        self.assertLess(health["fixed"]["fee"], health["feedback"]["fee"])


class BoundaryTests(unittest.TestCase):
    def test_deferred_concurrent_arrivals_and_deadline(self):
        env = ReceiptEnv(worlds("healthy")[0])
        view = env.reset()
        for token in ("-", "-", "S0", "L1"):
            view = env.step(command(view, token))
        self.assertEqual([r["due"] for r in view["replies"]], [4, 4])
        self.assertEqual(view["fee"], 4)
        self.assertEqual(view["remaining"], LIMIT - 2)
        with self.assertRaises(ValueError):
            env.step({"op": "wait"})
        self.assertEqual(env.step(choose(view))["reward"], 1)
        late = ReceiptEnv(worlds("healthy")[0])
        view = late.reset()
        for token in ("-", "-", "-", "S0"):
            view = late.step(command(view, token))
        self.assertEqual(view["pending"][0]["due"], 5)
        self.assertEqual(view["fee"], 3)
        self.assertEqual(late.step({"op": "submit", "answer": "exact"})["reward"], 0)

    def test_evidence_budget_and_no_answer_leak(self):
        env = ReceiptEnv(worlds("eval")[0])
        view = env.reset()
        self.assertNotIn("row", view)
        self.assertNotIn("label", view)
        with self.assertRaises(ValueError):
            env.reset()
        with self.assertRaises(ValueError):
            env.step({"op": "read", "id": IDS[0], "source": "ledger", "units": 10})
        self.assertEqual(env.state(), view)
        for _ in range(LIMIT):
            view = env.step(command(view, "I"))
        with self.assertRaises(ValueError):
            env.step(command(view, "L*"))
        view["replies"][0].update(ticket="selected", units=10)
        self.assertEqual(env.step({"op": "submit", "answer": "exact"})["reward"], 0)
        self.assertEqual(env.reset()["clock"], 0)

    def test_throttle_and_missing_field_are_distinct(self):
        for row, expected in enumerate(("submit", "ledger", "scanner", "scanner")):
            world = next(w for w in worlds("eval") if w.row == row)
            env = ReceiptEnv(world)
            view = env.reset()
            for _ in range(2):
                view = env.step(choose(view))
            self.assertEqual(choose(view).get("source", "submit"), expected)
            self.assertEqual(view["clock"], 2)


@unittest.skipUnless(find_spec("openenv"), "optional openenv==1.2.0")
class OpenEnvTests(unittest.TestCase):
    def test_real_sdk_serialization_over_all_worlds(self):
        from openenv_adapter import RoutingAction, RoutingEnvironment
        from openenv.core.env_server import (
            Environment,
            deserialize_action,
            serialize_observation,
        )

        for split in WINDOWS:
            for world in worlds(split):
                with closing(RoutingEnvironment(world)) as env:
                    self.assertIsInstance(env, Environment)
                    obs = env.reset()
                    while not obs.done:
                        view = serialize_observation(obs)["observation"]["view"]
                        obs = env.step(deserialize_action(choose(view), RoutingAction))
                    self.assertEqual(obs.reward, 1)
                    self.assertEqual(env.state.view, obs.view)
                    self.assertLessEqual(env.state.step_count, DEADLINE + 1)


if __name__ == "__main__":
    unittest.main()
