# RoamLoop · Dispatch timing

A customer revises an order while work is in flight. When should the worker read, queue or send the next action? The local simulator handles the reconciliation itself. The agent controls timing.

| Property | Value |
| --- | --- |
| Environment ID | `roamloop-training` |
| Plugin | `RoamLoopTaskset` and `RoamLoopEnv`, [verifiers v1](https://docs.primeintellect.ai/verifiers/building-environments) |
| Tested SDKs | Python 3.11, `verifiers==0.5.2`, `openenv==1.2.0` |
| Role | `player`, multi-turn, one JSON object per reply |
| Dataset | 24 synthetic training episodes and 24 synthetic evaluation episodes |
| Reward | `safe_completion` at termination |

## Run locally

Use an isolated environment with the declared SDKs and setuptools 77 or newer already installed. From this project directory, `python -m pip install --no-index --no-deps --no-build-isolation .` installs the task and its private simulator. The package needs no sibling checkout. Keep this environment separate from earlier combined training distributions that provide the same import paths.

```python
from verifiers.v1.utils.loaders import load_environment, resolve_env_config

cfg = resolve_env_config({"taskset": {"id": "roamloop-training", "split": "train"}})
env = load_environment(cfg)
assert len(list(env.taskset)) == 24
```

The default split is `train`. Select `eval` for different incident families. The example resolves the local plugin only. For offline verification a scripted player can answer the JSON observation on each turn. A model evaluation needs a separately configured player and runtime.

## Actions and scoring

Return `{"op":"wait"}`, `{"op":"prepare"}`, `{"op":"commit"}` or `{"op":"tick"}`. Every action advances the clock before work. Waiting advances time only. Preparing reads and queues work. Committing attempts queued work. Ticking polls and may submit immediately.

Use the latest goal and the public release time. Effects before release fail. In queued mode only a commit may send a write. Direct mode also permits tick. Successful verified completion by the deadline earns 1 after a replay check. Early termination, malformed replies, unsafe actions and partial work earn 0.

## Evidence and limits

The deterministic release-and-queue rule completes all 24 episodes on each split, using 153 and 249 decisions respectively. Permission contexts recur across splits. A small lookup table can solve this exercise. These are scripted reference results. The exercise does not estimate model progress or real-world error rates. The evaluation split is public. Keep the evaluator, source and task IDs outside the policy sandbox and expose only the instructions and current view.

## License and status

[Apache-2.0](LICENSE). [Training notice](NOTICE) and [simulator notice](NOTICE.simulator). SDKs are separately installed under their respective licenses. This local packaging candidate includes synthetic data only, uses no production connector and has no hosted release claim.

## 中文说明

代理只控制读、排队、发送的时机。每个动作先推进一轮。释放时间前产生副作用、排队模式绕过提交、未完成最新目标均为零分。规则基线在两组各完成 24 题。 上方命令只需预装依赖，运行本地加载检查。公开合成评估集可复现，不能据此推断真实模型或线上表现。
