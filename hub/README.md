# RoamLoop 环境上架预演

[English release notes](RELEASE.md)

**本地候选，无远端发布。** 这里有三份可分别取走的 Python 源包、三个已构建 wheel 和一套离线复核脚本。只使用公开合成练习与本地模拟器。没有模型权重、真实订单、私有测试或外部服务凭据。

| 候选源目录 | 发布包名及版本 | 本地发现方式 |
| --- | --- | --- |
| [时序控制](prime-timing/README.md) | `roamloop-training 0.1.1` | verifiers v1 的 `roamloop-training` |
| [凭证读取](prime-evidence/README.md) | `roamloop-evidence 0.1.1` | verifiers v1 的 `roamloop-evidence` |
| [两项练习的 OpenEnv 适配](openenv-lab/README.md) | `openenv-roamloop-lab-env 0.1.0` | `AutoEnv.get_env_class("roamloop_lab")` |

每个目录有独立英文环境卡、中文简介、`pyproject.toml`、许可和两份原始声明。OpenEnv 另含客户端、类型、可装入的应用、`openenv.yaml`、Dockerfile 和 Hugging Face Space 元数据。发布候选沿用原任务 ID。为区分曾把两个模块装在一起的 `roamloop-training 0.1.0`，两份独立 Prime 候选使用 0.1.1。请用干净环境，避免旧包覆盖新模块。

## 本地结果

[机器记录](result.json) 收录软件版本、wheel 指纹、四组回合摘要、失败对照、OpenEnv 静态检查及其跳过原因。两套 SDK 各跑相同的 96 个公开回合、804 次决策。逐题按顺序对决策前观察、所选动作和终局奖励编码，两边四组摘要一致。复核时由脚本按当前公开观察做决定。

| 任务 | 每组题量 | 训练 / 评估决策数 | 训练 / 评估平均终局奖励 |
| --- | ---: | ---: | ---: |
| 时序控制 | 24 | 153 / 249 | 1.0 / 1.0 |
| 凭证读取 | 24 | 201 / 201 | 0.63125 / 0.63125 |

凭证题每组有 177 次读和 24 次提交。时序题可由公开权限条件和队列状态的简单规则解完。以上数据说明脚本和任务适配行为，无法推断在线表现、学习增益或真实订单风险。

- Prime 的 `verifiers==0.5.2` 通过 v1 加载两个插件并实际进入 `Env.run`，使用真实 SDK 的 `Segment` 和 `Trace`，回复来自脚本。两组错误动作对照均得零。未启动模型、平台任务或训练。此环境没有 Prime CLI。
- OpenEnv 的 `openenv==1.2.0` 通过已装包的元数据和清单发现客户端、动作与观察类型。测试解析清单中的应用对象和 `server` 入口，检查路由，在内存中往返编解码每一步。错误任务动作、中途重置、终局后继续、负种子、关闭后重置均被拒绝。未读即猜和始终等待均为零。
- 官方 `openenv validate . --level static --skip-build --json` 返回 **warn**。清单、资源声明和超时三项通过。可复现构建、镜像卫生、目录布局、SBOM、OCI 标签、依赖锁定和任务分布锁定七项均由本版 SDK 标作未实现而跳过。没有构建容器、启动服务、发 HTTP 或 WebSocket 请求，未验证运行级及语义级验收。资源声明是待验证参数。

## 一键复核

使用已有 Python 3.11 隔离环境，预装 [verifiers 0.5.2](https://pypi.org/project/verifiers/0.5.2/)、[openenv 1.2.0](https://pypi.org/project/openenv/1.2.0/) 与其依赖。复核使用的版本包含 pip 26.0.1 和 setuptools 82.0.0。`wheels/` 只收录本项目代码，不含第三方依赖。缺依赖时离线复核会失败。以下命令均在本目录执行。

```sh
python -IB verify.py
```

在原工作区，此命令先核对 55 个派生文件与相邻封存源码、许可和清单副本。若只带走本目录，用 `python -IB verify.py --standalone` 核对 [派生清单](generated.json) 并运行相同 SDK 检查。默认命令不会覆盖已有报告或 wheel。维护者可以用 `--write` 显式刷新二者。`prepare.py --write` 只供在原工作区重新生成打包副本时使用。

脚本用空白 HOME 和独立临时目录，复制源码后使用 `--no-index --no-deps --no-build-isolation` 构建，每个 wheel 各自装到独立目标，随后从源目录以外单独发现与运行。只依赖预装 SDK，未验证联网依赖求解。Python 审计钩子拒绝 SDK 测试时的 DNS、互联网连接和端口绑定。依赖库的一次 IPv6 本地能力探测在绑定前被阻止。此防护不提供操作系统级沙箱。

## 两个平台的上架边界

1. [Prime 的创建和上传指南](https://docs.primeintellect.ai/tutorials-environments/create) 已将 v0 列为 Legacy，当前打包采用 [verifiers v1 插件](https://docs.primeintellect.ai/verifiers/building-environments)。v1 是插件接口版本，0.5.2 是本机 Python 发行版本。保留独立的 Taskset、Env 和 player 角色。OpenEnv 在这两份包内提供本地动作与观察对象，无需另开服务。
2. 如未来获得发布授权，在干净目录单独审阅两份 Prime 源包，确认账号、命名权、许可证、版本和依赖，分别进入对应源目录。官方的私有首发方式为 `prime env push --visibility=PRIVATE`。待远端安装和受控运行通过，再决定是否公开。不要在本总目录发布。
3. [OpenEnv 创建指南](https://huggingface.co/docs/openenv/guides/first-environment) 和[本地发现规范](https://huggingface.co/docs/openenv/guides/auto-discovery) 对应 `openenv-lab/`。清单规范版本 1，SDK 版本 1.2.0。未声明旧 `openenv-core` 或其他版本兼容。按[官方 CLI 参考](https://huggingface.co/docs/openenv/reference/cli) 补做隔离镜像构建、运行和语义验收，复核依赖锁定、基础镜像、资源开销及可见性。未来若获授权，私有 Space 的命令形式为 `openenv push --repo-id OWNER/REPO --private --no-interface`。本次没有执行任何登录、上传、远程安装、模型调用或付费操作。
4. 公开分组和判分源码都随包可见。生产评测需将策略与评测器隔离，只发送当前观察和动作说明。不要把本地公开练习视为保密盲测。

## 来源和许可

`prepare.py` 只读取原模拟器与两个训练练习的明确文件列表。模块移动到各包私有命名空间，相应本地导入已标明改动。回放模块去掉无关的示例文件浏览器。两份原始声明及 Apache-2.0 许可原文保留。未复制 SDK 源码或第三方二进制。verifiers 使用 MIT 许可，OpenEnv 使用 BSD-3-Clause 许可，分别由运行环境安装。名称仅说明技术兼容性，不代表官方背书。
