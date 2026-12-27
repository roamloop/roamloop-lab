# RoamLoop · Receipt routing

**Research candidate.** A synthetic audit with three parcel IDs, two interchangeable evidence sources, three calls and a four-tick deadline. No model, merchant integration, network endpoint or external dataset is used. [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0)

在此目录运行，Python 3.11 只需标准库。若已另装 `openenv==1.2.0`，第二条验证命令要求真实 SDK 测试通过。

```sh
python3.11 -I -B verify.py
python3.11 -I -B verify.py --sdk
python3.11 -B study.py
```

[证书](certificate.json)包含全部脚本的覆盖直方图、最优脚本、费用与延迟总和。验证器逐脚本、逐世界比对直接覆盖公式与交互模拟，并逐字段检查每对场景在取得有效证据前的观察。另对原单号和一套全新单号各做 6 种排列，核对各获胜脚本和反馈策略的逐世界结果。

## 任务和时钟

初见仅给出三个单号和应收 10 件。索引返回待查单号。账本或扫码回执均可独立证明对应单号是否收齐。只有 `ticket=selected` 且带 `units` 的回执才能作证，其他单号的数量固定为 10。真实数量在一局内不变。最终须一次提交 `exact` 或 `short`，有证据且判断正确才得 1 分。未查即猜、缺数量或逾期均为 0。

| 操作 | 延迟 | 模拟费用 |
| --- | ---: | ---: |
| 索引 I | 1 | 2 |
| 账本 L | 1 | 1 |
| 扫码 S | 2 | 3 |
| 等待 - | 1 | 0 |

从时刻 0 开始，每拍最多发出一个调用或等待，共可发出 3 个调用。按发出时刻计费并确定响应，即使返回 429、缺字段或逾期也计费。可在等待慢读时并发其他请求。时钟走到下一拍时，所有到期响应同时可见。时刻 4 的回执仍可使用，之后只能提交。表中延迟指标为首份有效证据到达时刻，失败按 4 计。提交无需调用。

下表每格的四个字符分别对应发出时刻 0、1、2、3。`+` 为完整记录，`.` 为缺少数量，数字为 429 返回的绝对重试时刻。故障行在一局中固定，策略看不到行号。所有行与目标单号、数量独立，面板内每种组合等权。按完整时序行分组，训练和评估无重复行。这是公开设计的规则实验，没有训练模型，也没有私有测试集。

| 面板 | 账本 | 扫码 |
| --- | --- | --- |
| 训练 1 | `++++` | `333+` |
| 训练 2 | `333+` | `++++` |
| 训练 3 | `....` | `++++` |
| 评估 1 | `++55` | `....` |
| 评估 2 | `22++` | `....` |
| 评估 3 | `5555` | `++++` |
| 评估 4 | `....` | `22++` |
| 健康对照 | `++++` | `++++` |

## 上界与可达性

**不可区分前缀。** 固定故障行和目标单号后构造两个世界，唯一差别为目标实收 9 或 10。在完整目标回执到达前，任何相同动作序列产生的待处理请求、响应内容、费用和时钟完全相同。固定随机种子后，依赖这些观察的策略也会作相同选择。因此一个未覆盖对至多猜中一侧，无法取得持证分。若世界总数为 N，脚本能覆盖 C 个世界，允许无证猜测时正确数至多为 `(N+C)/2`，在不能作证时一律猜 `exact` 即可达到。初见查表最多猜中一半。随机混合不能提高等权期望上界。

**固定单号。** 穷举时刻、来源和单号预先写死的 1,695 种脚本，包含少查、重查、等待、并发和无用索引调用。每拍 8 种选择，扣除四拍都调用的脚本，得 `8⁴ − 7⁴`。评估面板共有 4 行 × 3 单号，共 12 个标签对。查一个固定单号时，时刻 0、1、3 的任一调用各至多覆盖一个标签对，只有时刻 2 的扫码能覆盖两个。三次调用至多覆盖 4 对，持证上界 8/24。脚本 `L0 L1 S0 -` 达到上界，数字是输入单号的位置。

**固定模板。** 更强的比较允许 `L*`、`S*` 自动填入已返回的索引单号。共 1,883 个合法脚本，含上述 1,695 个。时刻和来源仍须预定。使用索引后最多剩两查，即使后续单号始终正确，每个目标最多覆盖 3 行，所以持证上界为 18/24。脚本 `I L* S* -` 达到上界。两类脚本均允许在证据到达时立即停止，最终答案可任意利用回执。穷举分别为每个面板选择全知最优固定脚本，先最大化持证数，同分按总费用、调用数、延迟、脚本顺序选取。

**反馈策略。** 先查索引，再查该单账本。若返回的重试时刻仍能在截止前取到账本回执，则等到该时刻重试。若不能或缺数量，则立即改查扫码。这个策略只读取当前公开观察，三个面板使用同一函数。

## 结果

| 面板与策略 | 持证成功 | 含猜测正确 | 总调用 | 总费用 | 总延迟 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 训练 · 固定单号 | 12/18 | 15/18 | 46 | 110 | 64 |
| 训练 · 固定模板 | 18/18 | 18/18 | 48 | 90 | 60 |
| 训练 · 反馈 | 18/18 | 18/18 | 48 | 78 | 60 |
| 评估 · 不读 | 0/24 | 12/24 | 0 | 0 | 96 |
| 评估 · 固定单号 | 8/24 | 16/24 | 66 | 106 | 86 |
| 评估 · 固定模板 | 18/24 | 21/24 | 66 | 126 | 84 |
| 评估 · 反馈 | 24/24 | 24/24 | 66 | 114 | 78 |
| 健康 · 固定直查 | 6/6 | 6/6 | 12 | 12 | 12 |
| 健康 · 反馈 | 6/6 | 6/6 | 12 | 18 | 12 |

健康对照下，顺序直查三单并在取证后停，平均 2 次账本读取。反馈策略每局用一次索引加一次账本，平均费用 3，高于固定直查的 2。若索引价格降至 1 则两者打平。这个负对照针对指定的先查索引策略。允许任意自适应策略时，策略也可以选择直查。评估中固定单号的总费用仍低于反馈策略。结论仅限上述时窗、计价和调用语言，无法估计真实服务故障率。

## Local Python API

```python
from routing import ReceiptEnv, choose, worlds
env = ReceiptEnv(worlds("eval")[0])
view = env.reset()
while not view["done"]:
    view = env.step(choose(view))
print(env.state()["reward"])
```

For OpenEnv, use `RoutingEnvironment(world)` and `RoutingAction(**choose(obs.view))` from `openenv_adapter`. SDK state is a property. The evaluator owns the scenario and passes only serialized views to the policy. The Python API provides no process isolation.

**Scope.** On 24 equally weighted evaluation worlds, the strongest precommitted source-and-time template with an index placeholder certifies 18. The feedback rule certifies 24 with the same 66 calls. On six healthy worlds the fixed direct scan ties completion and costs less. These are exact results for a finite construction with known rules.
