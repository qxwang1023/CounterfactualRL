# 固定次数与固定用时

[English](#when-branch-count-and-wall-time-disagree) · [主协议](screen-protocol.md) · [算法](../tools/check_screen_time.py) · [枚举测试](../tests/test_screen_time.py)

## 同样的 R 次数，额外计算值多少

主结论只比较每块名额相同的规则。即使都跑满 128 步，选择名单不同，复制、训练和冻结评价用时也会变。筛查还要提取菜单、计数、排序，实验中专用进程的启动时间也可能可观。这里做两种定价的敏感性分析，用普查结果计算额外席位可带来的发现数。保持主名单、主抽查账单与主区间不变。

假设已有 M，且双方都要确定同一个严格候选池。重放双表计算 Fₘ 是共同开销。比较省下的时间时，将一次完整 R 的价格统一设为随机对照实际分支的平均用时，包含恢复、续跑、冻结和指纹。该价格用于估算，实际部署可以代入自己的价格。

- **按分项计时**。算入比较菜单、精确分歧计数和加权排序。省略进程与通信、联合实验的其他规则和交叉核验。随机抽签的增量用时按零处理。
- **按整次排队计时**。算入比较菜单和整次多规则排队，包括隔离启动、传输和其他规则。这是对主规则格外不利的费用假设。前一种计时已包含在这里面，不重复相加。

另把精确计数和有无分歧标记按相同历史权重对比。两者共用的菜单提取不再算入差价。只在标记更省时时才给它补席，每轮按块号从小到大给每个没用完的队列下一席，直到余款用尽。顺序和上限均不依赖标签。

## 随机对照补几席能追平

记 N 为全部候选数、T 为其中的真漏报、K 为全部 10% 名额、A 为主规则命中数，B 为逐块随机期望之和。每块先按原预算均匀抽取。再把所有剩余候选合并，从中均匀无放回补 x 个。给定第一次抽查命中数 H，第二次的期望是 x(T − H)/(N − K)。对 H 再取期望，得到

```text
随机合计期望 = B + x (T − B)/(N − K)
x = min(N − K, floor(省下的秒数 / 每条 R 秒数))
```

当 A > B 且有真例时，期望追平所需的最少额外席位是 ⌈(A − B)(N − K)/(T − B)⌉。用省下的秒数除以这一整数，得到临界单价。采用共同单价时，分支越便宜，越有机会补到足够名额。若 A ≤ B，原随机期望已追平。剩余池为空就不再补，零真例不报追平阈值，零预算不估算单价。

例子。两个块分别有三处、两处候选，各含一处真例且各抽一次。主规则两次都命中，随机期望为 1/3 + 1/2 = 5/6。多抽一席后期望为 11/9。要把期望提高到两例，需要补完余下三席。

这项计算不把后续抽查真的再跑一遍，不能作为新的固定用时实测或置信区间。时间差并非跨机器常数，缓存、并发限制与部署时可复用的中间数据都会影响单价。两臂在首次写入前都已支付模拟查询费用，计算范围止于审计。

## When branch count and wall time disagree

The registered comparison fixes the number of full R continuations per block. This sensitivity prices extra seats hypothetically using the observed mean cost of a uniform continuation, including restoration, 128 steps, frozen evaluation and fingerprinting. Both sides still need the same candidate pool. Shared M replay costs cancel. Give the uniform baseline either the menu, count and weighted-sort time, or the menu time plus the entire multi-method queue process. The second scenario charges the primary rule for other rules, startup and communication. The two charges are alternatives.

Start with the original uniform draws in every block, then draw x more seats uniformly without replacement from the combined remaining pool. Conditional on H initial hits, these seats have expected yield x(T − H)/(N − K). The combined mean is B + x(T − B)/(N − K), where B is the sum of the exact block expectations. If the primary count A exceeds B, at least ceil((A − B)(N − K)/(T − B)) extra seats are needed to match it in expectation. Stop at exhaustion. Report no price at zero budget and no catch-up threshold with no targets.

For the weighted binary flag, use only the positive difference between exact and binary scoring times. Extend the already fixed cheap order by one seat per nonempty block in ascending block order, repeating until funds run out. These scenarios reuse census labels. They do not change the primary comparison, prove a wall-time advantage or price the original model query.

```text
python -B tools/check_screen_time.py
```
