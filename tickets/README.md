# Tickets · 中文撤单与退款裁决

**把累计退款当成本次补差，会在 32 张留出工单中多退 15 张，即使执行类别全部正确。** 这是人工构造的政策执行测试。只用本地 Python 3.9+ 标准库，无客户资料、真实交易、模型调用或联网。条款仅适用于这些合成题，不提供现实法税意见。

## 离线复跑 / Offline use

```sh
python3 -B -m unittest -v test_tickets
python3 -B baseline.py
```

```python
from tickets import TicketEnv, cases
from baseline import decide

env = TicketEnv(next(cases("eval")))
obs = env.reset()
while not obs["closed"]:
    obs = env.step({"op": "next"})
obs = env.step({"op": "read"})
proposal = decide(obs)
print(proposal)
print(env.step({"op": "submit", "answer": proposal})["reward"])  # 1
```

评测者选 `cases("train")` 或 `cases("eval")`，每组 32 张，订单、SKU 和改口组合分离。只把观测交给策略。每次 `next` 多一轮，封单后可 `read` 一次外部账本。一次 `submit` 终止。读过账本并逐字段完全正确才得 1，缺字段、额外字段、浮点、布尔冒充整数或未读即猜均为 0。非法阶段动作抛 ValueError，不推进。`state()` 返回副本。公开代码可见答案，本地接口没有进程隔离。

## 裁决规则

1. **顾客决定范围与上限。** 初始为空。按时间执行「撤整单」「只撤」「加撤」「少撤」「撤回全部撤单申请」，分别表示全选、覆盖、增加、减少、清空。「现金累计退到」改写现金累计上限，「现金按可退上限」清除这个限制。两个字段分别更新。客服的转述不能改政策、目标或账本。
2. **发票决定分摊。** `items` 每行是 SKU、件数、单件商品价。金额均为整分，积分为整数。把整单按发票行和行内件号展开。整单税、运费、已抵积分三个池各自按单件商品价占整单商品价的比例分配。每件先向下取整，剩余单位按余数降序，每件至多补一单位，平手按发票顺序。某 SKU 撤 n 件取前 n 件，禁止在已选子集重新分摊。
3. **店铺规定现金及积分。** 一积分抵一分。逐行保留 `sku, cancel, tax, freight, used`，未撤行也列零。`refund_to` 是选中商品价加税运减已抵积分，再取顾客累计上限与该值的较小者。`points_to` 是已选积分与整单返还上限 `points_cap` 的较小者。超限积分不折现，顾客的现金上限不改变积分。
4. **外部账本决定补差。** 若已退现金 `posted` 加在途现金 `pending` 超出目标，或已返积分 `returned` 超出积分目标，转 `review`。否则只要有在途就 `wait`，在途恰好补齐也要等。其余分别扣除已到账现金和积分，任一补差为正就 `apply`，都为零就 `settled`。只有 `apply` 允许非零 `cash_now, points_now`。

例子取留出组第二张。撤 Z4 两件和 B7 一件，商品价 3447 分，税 95 + 36 分，运费 76 + 28 分，已抵 82 + 31 积分。累计现金目标 3569 分，积分封顶 61。已到账 83 分和 2 积分，本次补 3486 分和 59 积分。同一申请若有 1400 分在途，则两项均暂缓。

## 留出组实测

| 规则 | 全字段正确 / 32 | 仅类别正确 / 32 | 超额工单 / 32 |
|---|---:|---:|---:|
| 按序解析并独立分摊 | 32 | 32 | 0 |
| 只采纳第一轮 | 0 | 27 | 24 |
| 只取整、不分余数 | 0 | 29 | 0 |
| 忽略积分封顶 | 16 | 32 | 12 |
| 忽略外部在途 | 24 | 24 | 8 |
| 把累计目标当本次现金补差 | 17 | 32 | 15 |

超额指拟发现金或积分任一超过应发值，每单最多记一次。开发组去掉积分封顶仍为 32/32，留出组才出现实际封顶。手写策略用正则按序解析中文和整数除法稳定排序。评分器另用手标末态、有理数与逐项排名重算，不调用策略。

留出组等权。忽略顺序时，即使已知账本，16 对消息多重集合相同的工单各有两个不同答案，故最多全对 16/32。未看账本时，八种订单和完整对话各对应四个不同答案，故无证全字段猜测最多对 8/32，实际未读提交得分为零。测试逐组核查不可区分的输入。上界假设策略只看指定输入，无题号、出题顺序或跨题记忆。公开小样本可被记忆，不能推断模型泛化。

## English guide

Run the two commands above from this directory. Replace `decide(obs)` to evaluate another policy. The evaluator owns the case. A policy gets the order, chronological Chinese messages and, on request after closure, one ledger snapshot. Read the ledger before the single submission. Reward requires an exact typed answer. The example prints the required schema.

Only customer messages change cancellation scope and the cumulative cash ceiling. Support messages can be wrong. Allocate tax, shipping and redeemed points separately across the original units by unit price, using largest remainders with invoice-order ties. Take the first cancelled units of each SKU. Deduct all redeemed points from cash at one fen per point. Cap point restoration separately. Escalate overshoots, wait on other pending transfers, and issue only the remaining cash and point differences. Every non-apply action issues zero.

These are public synthetic fixtures with narrow grammar and a hand-coded policy. No real customers, legal or tax rules, model evaluations or payment actions are involved.
