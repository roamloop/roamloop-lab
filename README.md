# RoamLoop · Which record changes the decision?

[中文](#五种可复跑的订单决策) · [Distribution notes](hub/RELEASE.md) · [Socket tests](transport/README.md)

**A policy chose the right action category on all 32 orders and still proposed too much on 15.** The error is easy to miss. An order's cumulative refund target and the remaining amount differ whenever part of that target is already settled. Try [the ticket exercise](tickets/README.md).

Unpack the archive in a clean directory. Run from this directory using Python 3.11+. The first command needs only the standard library.

```sh
python3 -IB verify.py
```

The SDK check also installs the packaged wheels in temporary paths, starts local WebSocket servers and exercises independent clients. Use a separate POSIX Python 3.11 environment with the versions listed in [the transport report](transport/README.md) and [the Hub notes](hub/RELEASE.md). No paid model or remote shop is needed.

```sh
python -IB verify.py --sdk
```

Use persistent WebSocket sessions for the OpenEnv exercises. The original 0.1.0 wheel returns HTTP 500 if a valid action follows a separate HTTP reset. Prefer the [editable 0.1.1 source](openenv-ws/README.md) or its [experimental wheel](transport/experimental/) for a two-session local trial. It disables those standalone HTTP actions. Read its [test record](transport/result.json) before considering any deployment. No remote validation or upload has taken place.

## 五种可复跑的订单决策

| 想测试哪种错误 | 第一条能复查的结果 | 范围 |
|---|---|---|
| [时序](hub/prime-timing/README.md) | 只按许可时刻和队列状态执行的规则已能通过 | 入门，供接线检查 |
| [三件货，八次读取](hub/prime-evidence/README.md) | 24 题里，固定读八次通过 7 题。顺着发票查全和遇冲突停查都通过 24 题，后者少读 15 次 | 入门，证据选择 |
| [查询限流](routing/README.md) | 24 个留出世界，固定 ID、索引占位、按反馈选路分别持证通过 8、18、24 个。健康对照里固定策略成本更低 | 进阶，限定策略类的穷举及适配 |
| [多轮改口](tickets/README.md) | 32 单中，照抄累计目标为本次补差，动作类型全对，逐分正确仅 17 单；强规则 32 单 | 进阶，中文受限语法与自定义政策 |
| [共享库存](waves/README.md) | 24 个种子按截单顺序得 461 分，重新规划得 459 分，密度优先 432 分，刷新 438 分。513 是全知上界 | 进阶，有限窗口调度 |

前两种练习已经打成独立 verifiers 插件和 OpenEnv 环境。后三种是独立的本地研究任务，没有统一上架。这里的全部分数来自公开合成输入和手写策略。各题预算、单位、可见信息都不同，不相加、不给模型排总名次。进阶任务同样允许强规则解题，目标在于暴露缺证、错算和决策时机的差别。

两套 SDK 对同样 96 个回合各完成 804 次决策。原 OpenEnv 和实验版在本机 WebSocket 分别复验了这批回合。重复运行不增加样本量。原包静态检查为 `warn`，3 项通过，7 项没有可执行判定器。尚未进行容器、远端安装或真实客户验证。

**选择源码**　两个 Prime 候选位于 `hub/prime-timing` 和 `hub/prime-evidence`。OpenEnv 的会话测试请选 [openenv-ws](openenv-ws/README.md) 目录。`hub/openenv-lab` 仅用于重现 0.1.0 的单会话行为。两版 OpenEnv 使用相同导入名，分别安装。若希望完全复现 wheel 字节，请使用顶层 `verify.py --sdk`，它只在专用临时目录内固定编译文件权限，避免继承本机不同的文件掩码。

[发布步骤](hub/README.md) · [测试边界](transport/README.md) · [Apache-2.0](LICENSE)
