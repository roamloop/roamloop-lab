# RoamLoop Lab

[中文](#中文) · [OpenEnv and verifiers](hub/RELEASE.md) · [WebSocket session tests](transport/README.md)

**Right action on 32 tickets. Wrong amount on 15.** A support ticket says how much the customer should receive in total. A previous refund may have settled. Paying the stated total again can overpay, even when the policy picks exactly the right kind of action.

Run the fixed synthetic ticket set from the source root with Python 3.11+. No model, account or network required.

```sh
(cd tickets && python3 -B baseline.py)
python3 -IB verify.py
```

Inspect the evaluation split. The rule that substitutes a cumulative total for the remaining delta gets **17/32** amounts exactly right. The reference rule gets **32/32**. Both are hand-written baselines. The examples use a constrained Chinese grammar.

## What to compare

| Task | Reproducible result | Try changing |
|---|---|---|
| [Tickets](tickets/README.md) | 32/32 action classes can conceal 15 overpayments | A settled amount, a pending refund or a later edit |
| [Routing](routing/README.md) | On 24 constructed worlds, the strongest of 1,883 allowed fixed templates certifies 18. A feedback rule certifies 24 with the same total reads. Fixed reads cost less on the healthy control. | Retry cost or index price |
| [Waves](waves/README.md) | Cutoff order scored 461. Replanning scored 459. The full-information upper bound was 513. | Shared stock and deadlines |
| [Evidence](hub/prime-evidence/README.md) | Three parcels, twelve possible records and eight reads. The fixed eight-read baseline passed 7/24. | Which documents a policy asks for |
| [Timing](hub/prime-timing/README.md) | A simple rule passes this wiring check | Which evidence arrives first |

These scores cover different tasks. Do not add them together. A private holdout or an independently contributed case would test transfer.

## Integrity and SDK checks

The verifier copies only manifest entries to an isolated directory. In a Git checkout it tolerates Git metadata, unlisted root `.github/` metadata and unlisted Python bytecode cache directories. Modified tracked inputs still fail. In a clean archive it expects exactly the recorded files. Use `python3 -IB verify.py --strict` for a freshly unpacked archive. Do not build a virtual environment inside it.

After installing the optional dependencies described in the [Hub guide](hub/RELEASE.md) and the [transport notes](transport/README.md), run `python3 -IB verify.py --sdk` for local wheel, WebSocket and verifiers checks. The SDK exercises apply to the two introductory environments. The other tasks are local experiments.

## 中文

客服确认要退的是累计金额。如果已有退款到账，照抄总额会重复支付。上面两条命令在合成工单上比较手写策略，并在临时副本核验五项任务。32 张评估工单中，直接照抄的策略连动作类型也都选对，金额却只对了 17 张。路由题的上限仅适用于文档里限定的模板集合，不能推断真实服务的故障率。

[Contribute a test](CONTRIBUTING.md) · [Apache-2.0](LICENSE)
