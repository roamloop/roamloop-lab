# RoamLoop Lab

**English** · [简体中文](#中文概览) · [Hub Release Guide](hub/RELEASE.md) · [WebSocket Transport](transport/README.md)

**Stateful verifiable RL & acceptance environments for enterprise AI agents — built for AAIF OpenEnv and Prime Intellect `verifiers`.**

Most public agent benchmarks can be gamed with static lookup heuristics. `RoamLoop Lab` ships deterministic, non-lookup multi-system environments where agents must actively manage evidence budgets, asynchronous timing, cumulative-vs-delta refund math, and shared-inventory cutoffs.

- **Non-lookup routing proof**: Across 24 held-out rate-limited worlds, exhaustive search over all 1,883 static schedules caps out at **18/24**; adaptive feedback routing solves **24/24**.
- **Cumulative-vs-delta refund trap**: A policy that picks the right action class on **32/32** tickets still over-refunds **15/32** when prior settled refunds are ignored.
- **Native AAIF OpenEnv (persistent WebSocket) + Prime Intellect `verifiers` plugins** — zero paid API calls required to run locally.

---

## Try it in 10 seconds

```sh
# 1. Run full stdlib verification across all 5 environments
python3 -IB verify.py

# 2. Run the 32-ticket cumulative-vs-delta refund benchmark
(cd tickets && python3 -B baseline.py)
```

To verify wheel installation, persistent WebSocket OpenEnv sessions, and Prime Intellect `verifiers` end-to-end:

```sh
python3 -IB verify.py --sdk
```

---

## Environments Included

| Environment | Core Agent Skill Tested | Key Result | Package |
|---|---|---|---|
| **Evidence Routing** | 3 parcels, 12 possible records, 8-read budget; identical opening states require different outcomes | Fixed 8-read schedule: 7/24 · Adaptive: **24/24** | [`hub/prime-evidence`](hub/prime-evidence/README.md) |
| **Async Timing** | Permission-gated dispatch under webhook lag & queue contention | Deterministic rule baseline passes 100% (wiring sanity pack) | [`hub/prime-timing`](hub/prime-timing/README.md) |
| **Rate-Limited Routing** | Dynamic endpoint selection under 429 limits & hidden failures | Exhaustive static ceiling: **18/24** · Adaptive: **24/24** | [`routing/`](routing/README.md) |
| **Multi-Turn Refund Tickets** | Bilingual ticket edits mixing cumulative targets and prior settled refunds | Naive delta policy: 17/32 exact · Exact state ledger: **32/32** | [`tickets/`](tickets/README.md) |
| **Shared Inventory Cutoffs** | Constrained wave scheduling across competing order cutoffs | Cutoff-ordered: 461 vs omniscient upper bound: 513 | [`waves/`](waves/README.md) |

---

## 中文概览

`RoamLoop Lab` 是一套面向 **AAIF OpenEnv（持久 WebSocket）** 与 **Prime Intellect `verifiers`** 的有状态可验证企业级 RL 评测与后训练环境套件：

- **不可查表路由证明**：在 24 个限流留出世界中，穷举全部 1,883 种静态策略上限仅 **18/24**，按反馈自适应路由达成 **24/24**；
- **多轮改口补差陷阱**：32 道双语改单工单中，忽略已结退款的策略虽然动作分类全对，逐分金额仅对 **17/32**；
- **零外部密钥秒跑**：`python3 -IB verify.py` 即可在 Python 3.11+ 本地完整复验。

开源协议：[Apache-2.0](LICENSE)。
