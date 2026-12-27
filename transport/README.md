# OpenEnv 本机传输验收 · Local transport check

保留 `transport/` 与 `hub/` 为相邻目录。在本目录使用已预装依赖的 POSIX Python 3.11 环境。只需第一条命令，第二条可选，另行核验实验补丁和 wheel 能否逐字节重建。

Keep `transport/` and `hub/` side by side. Run the first command here in a preconfigured POSIX Python 3.11 environment. The second optionally checks reproducibility of the experimental patch and wheel.

```sh
python -IB verify.py
python -IB experimental/prepare.py
```

实测版本为 openenv 1.2.0、uvicorn 0.58.0、websockets 17.4。可选重建使用 pip 26.0.1 和 setuptools 82.0.0。脚本分别在临时路径离线安装两个 wheel，启动单工作进程 Uvicorn，绑定 `127.0.0.1` 随机端口。用 SDK 自动发现客户端和动作类型，通过真实 WebSocket 做 `reset/step/state`。独立脚本只按当前观察决策。默认不改报告或原包。

| 实测 / Observed | 原包 / Original 0.1.0 | 实验版 / Experimental 0.1.1 |
| --- | --- | --- |
| 同时在线 / Active WS sessions | 1 | 2 |
| 额外连接 / Extra connection | `CAPACITY_REACHED` | `CAPACITY_REACHED` |
| HTTP health / schema / metadata | 200 / 200 / 200 | 200 / 200 / 200 |
| HTTP reset / state / valid step | 200 / 200 空状态 / **500** | 404 / 404 / 404 |
| HTTP invalid step | 422 | 404 |
| WS episodes / decisions | 96 / 804 | 96 / 804 |

**只用持久 WebSocket 训练。** 原包每次 HTTP 调用都会重新创建环境，元数据还返回 SDK 默认版本 1.0.0。实验版通过 SDK 的 `production` 路由模式关闭独立 HTTP 训练接口，修正元数据并声明两会话容量。此模式不提供模拟模式专用的验证遥测。两条通道同一任务、相同种子和相同回合 ID 仍各自持有 SQLite。强制中断一条后对应库被清理，新连接从空状态开始，另一会话保持原样。错误任务动作返回 `VALIDATION_ERROR`，缺参数读取、中途重置、终局后动作返回 `EXECUTION_ERROR`，状态均未前进。

**Use a persistent WebSocket for training.** The original HTTP controls create independent instances. A valid standalone step fails and metadata reports the SDK default 1.0.0. The experimental package uses SDK production routing to omit those controls, corrects metadata and allows two sessions per worker. Simulation-only validation telemetry is unavailable. Two simultaneous clients with identical task, seed and episode ID retained distinct databases. Dropping one socket released its database and slot. The next connection started empty while the surviving client's state stayed intact. Invalid actions produced SDK errors without advancing state.

[结果 / Results](result.json) · [实验补丁 / Patch](experimental/openenv-0.1.1.diff) · [实验 wheel / Wheel](experimental/openenv_roamloop_lab_env-0.1.1-py3-none-any.whl)

Each wheel is installed offline into a separate temporary target. A Uvicorn subprocess serves its actual application on IPv4 loopback. SDK clients play both public exercises, with two asynchronous lanes on 0.1.1. All four hashes of pre-action views, actions and terminal rewards match the in-memory reference for each wheel. The test forces one socket drop using the SDK client's underlying transport. This is a local integration check only. No Docker, external network, model, publication, full platform validation or load test was performed.
