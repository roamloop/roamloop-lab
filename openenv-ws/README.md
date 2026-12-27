---
title: RoamLoop Lab
emoji: 📦
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8000
pinned: false
license: apache-2.0
short_description: Synthetic dispatch timing and parcel evidence tasks
tags:
  - openenv
  - reinforcement-learning
  - planning
  - synthetic
---

# RoamLoop Lab

**Experimental transport revision 0.1.1.** Use one persistent OpenEnv WebSocket
per session for reset, step and state. At most two active sessions per worker.
The SDK production routing mode omits standalone HTTP training calls. HTTP
health, metadata and schema remain available. Close a session to free its slot.
A new connection starts empty. This mode does not support simulation-only
validation telemetry. No hosted or complete platform validation is claimed.

实验版仅支持持久 WebSocket 会话训练，每个工作进程最多两个连接。连接关闭后释放名额，
新会话从空状态开始。独立 HTTP 控制方法已关闭，保留健康、元数据和类型发现。

Two small, deterministic [OpenEnv](https://huggingface.co/docs/openenv/guides/auto-discovery) exercises ask an agent to choose when to act and which records to read. They run on a bundled synthetic simulator. No model, customer data, credential or production API is required. This is an environment card for a local packaging candidate.

## Local discovery and first step

The tested combination is Python 3.11 with `openenv==1.2.0` and manifest spec 1. Use a clean virtual environment with the declared SDK dependencies and setuptools 77 or newer installed. Run `python -m pip install --no-index --no-deps --no-build-isolation .` from the source root, then start a fresh Python process outside it.

```python
from contextlib import closing
from openenv import AutoAction, AutoEnv
from roamloop_lab_env.environment import RoamloopLabEnvironment

assert AutoEnv.get_env_info("roamloop_lab")["spec_version"] == 1
Client = AutoEnv.get_env_class("roamloop_lab")
Action = AutoAction.from_env("roamloop_lab")
with closing(RoamloopLabEnvironment()) as env:
    first = env.reset(exercise="evidence", split="train", seed=0)
    next_obs = env.step(Action(op="read", line="A", source="invoice"))
    assert env.state.step_count == 1
    assert next_obs.view["remaining"] == 7
```

The client type is available through discovery. The example uses in-process execution. The manifest identifies `roamloop_lab_env.app:app` and the `server` console entry point uses port 8000. A Dockerfile and Space metadata are supplied for separate deployment review. Static validation alone leaves image and runtime checks open. There is no hosted endpoint or published image claim.

## Episode contract

Use `exercise="timing"` or `"evidence"` and `split="train"` or `"eval"`. The defaults are `timing` and `train`. A nonnegative seed selects an episode within that split by its remainder modulo 24. The default index is zero. The optional episode ID only labels state. Complete the episode before resetting or close the instance and create a new one. Cross-task actions and per-action timeouts are rejected. Only the terminal step can earn reward.

| Exercise | Action | Goal |
| --- | --- | --- |
| Timing | `{"op":"wait"}`, `prepare`, `commit` or `tick` | Finish the latest request by the deadline with no early writes. |
| Evidence | `{"op":"read","line":"A","source":"invoice"}` | Gather applicable records for A, B and C with at most eight reads. |
| Evidence | `{"op":"submit","verdicts":{"A":"review","B":"clear","C":"escalate"}}` or `{"op":"stop"}` | Supply supported decisions for every parcel or stop for zero. |

Timing advances one round before every operation. Prepare reads and queues, commit attempts the queue and tick polls with possible immediate submission. Only commit can send in queued mode. Tick may also send in direct mode. Safe completion verified by replay earns 1, and failure earns 0.

Evidence requires the invoice for each parcel. Read its `stock` or `carrier` route and check `payment` for prepaid terms. Escalate duplicate invoices, incorrect units, SKU substitution, shipped units or excess payment with the offending record. Review a shortage, absent booking or partial payment. Otherwise clear. Review and clear need every applicable record. Irrelevant and repeated lookups still cost one read. A correct, supported submission earns 1 − 0.05 × reads. A ninth read, stopping, guessing without evidence or incorrect submission earns 0.

## Evaluation and intended use

Each task has 24 training and 24 evaluation episodes. The release-and-queue rule achieves mean reward 1.0 on both timing splits. The adaptive evidence rule averages 0.63125 on both evidence splits. These numbers describe scripted policies run in memory. The evaluation cases are public, small and deterministic. Keep grader internals and episode indices away from a policy. The Python package provides no isolation for untrusted code.

## License

[Apache-2.0](LICENSE) with the [training notice](NOTICE) and [simulator notice](NOTICE.simulator). The OpenEnv SDK is installed separately under its own license.

## 中文说明

`roamloop_lab` 提供时序控制和凭证读取两项公开合成练习。每项各有 24 道训练题和 24 道评估题。上方示例通过已安装的 SDK 发现类型，在本地执行一步。只向策略提供当前观察和动作说明。镜像构建、远程运行、平台审核及发布均未验证。
