# RoamLoop · Parcel evidence

Three parcels have twelve possible records. The agent gets eight reads to decide which parcels to clear, review or escalate. A correct guess without supporting records earns zero.

| Property | Value |
| --- | --- |
| Environment ID | `roamloop-evidence` |
| Plugin | `EvidenceTaskset` and `EvidenceEnv`, [verifiers v1](https://docs.primeintellect.ai/verifiers/building-environments) |
| Tested SDKs | Python 3.11, `verifiers==0.5.2`, `openenv==1.2.0` |
| Role | `player`, multi-turn, one JSON object per reply |
| Dataset | 24 synthetic training episodes and 24 synthetic evaluation episodes |
| Reward | `evidence` at termination |

## Run locally

Use an isolated environment with the declared SDKs and setuptools 77 or newer already installed. From this project directory, `python -m pip install --no-index --no-deps --no-build-isolation .` installs the task and its private simulator. The package needs no sibling checkout. Keep this environment separate from earlier combined training distributions that provide the same import paths.

```python
from verifiers.v1.utils.loaders import load_environment, resolve_env_config

cfg = resolve_env_config({"taskset": {"id": "roamloop-evidence", "split": "train"}})
env = load_environment(cfg)
assert len(list(env.taskset)) == 24
```

The default split is `train`. Select `eval` for different incident families. The example resolves the local plugin only. For offline verification a scripted player can answer the JSON observation on each turn. A model evaluation needs a separately configured player and runtime.

## Actions and scoring

Start with `{"op":"read","line":"A","source":"invoice"}`. Repeat for B and C. Each invoice routes the next lookup to `stock` or `carrier`. Check `payment` for prepaid terms. Duplicate and irrelevant lookups each consume a read. A ninth lookup or `{"op":"stop"}` ends the episode with zero.

Escalate duplicate invoices, wrong invoice units, SKU substitution, shipped units or excess payment. Include the invoice and offending record. Review shortages, absent bookings or partial payment. Otherwise clear. Review and clear require all applicable records. Submit exactly once, for example `{"op":"submit","verdicts":{"A":"review","B":"clear","C":"escalate"}}`. A supported and correct submission earns 1 − 0.05 × reads. Other outcomes earn zero.

## Evidence and limits

Each split has twelve paired scenarios. Each pair shares an initial view and differs in one record. The adaptive rule succeeds on all 24 episodes per split, with 177 reads plus 24 submissions, averaging 0.63125 per episode. The incident families differ across splits. These are scripted reference results. The exercise does not estimate model progress or real-world error rates. The evaluation split is public. Keep the evaluator, source and task IDs outside the policy sandbox and expose only the instructions and current view.

## License and status

[Apache-2.0](LICENSE). [Training notice](NOTICE) and [simulator notice](NOTICE.simulator). SDKs are separately installed under their respective licenses. This local packaging candidate includes synthetic data only, uses no production connector and has no hosted release claim.

## 中文说明

三件包裹共用八次读取机会。正确结论须有对应凭证，成功得分为 1 减去每次读取的 0.05。每组 24 题，规则基线平均 0.63125 分。 上方命令只需预装依赖，运行本地加载检查。公开合成评估集可复现，不能据此推断真实模型或线上表现。
