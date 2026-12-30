# 024 · 共用抽签会改变判断吗

[English](#shared-lotteries) · [主登记](quota-protocol.md) · [补充计算清单](../config/quota-supplement.json)

主登记已经要求在同分边界计算精确期望，并在相同候选上反复换签。这里补充每个净命中数出现的精确概率。该计算写在样本登记之后、新队列生成之前，固定旧资料、预算、场景签、每个候选的分数和真值。每块重新洗一份匿名签，两个方法共用。它描述已观测位置对抽签的敏感性。新训练样本的不确定性仍由整块配对重抽衡量。

### 举一个有重叠的例子

候选 a、b、c 的历史分数相同，只有 a 是目标。原规则抽两个。精排规则在 a 和 b 的同分组抽一个，另一个名额给组外一个确定的非目标。按同一张票的最先位置取人。

|匿名顺序|历史命中|精排命中|净增量|
|---|---:|---:|---:|
|abc|1|1|0|
|acb|1|1|0|
|bac|1|0|−1|
|bca|0|0|0|
|cab|1|1|0|
|cba|0|0|0|

精排期望为 1/2，历史为 2/3，差 −1/6。共用抽签时净增 1 的概率为零。若误作两次独立抽签，净增 1 的概率会变成 1/6。两种算法给出的均值相同，方向概率却不同。

### 逐块计算

记旧全局分数的截断同分组为 A，原规则从中取 k 个。旧规则严格高于边界的命中已固定。新分配的各个正标记单元有确定名额，其内部 p 的截断同分组记作 B，各取 l 个。未标记位置不会成为目标，若需补位也不改变新规则命中。每个 B 只有一个场景和标记，因而和 A 要么不交，要么整个包含在 A 中。不同的 B 互不相交。

- 不相交的 B 在均匀顺序下抽 l 个，命中数服从超几何分布。
- 若 B 包含于 A，设原规则从 B 取 j 个。给定 j，这 j 个和新规则的 l 个是同一顺序的两个前缀。共同部分正好抵消。剩余 |l − j| 个在 B 中等概率取样，对净值的符号由 l − j 决定。
- 对 A 在所有这些 B 之外的剩余部分，只有旧规则的同分抽签产生随机项。新规则在其中的确定命中已计入常数。
- 用各组组合数的乘积除以 C(|A|, k) 给各个 j 组合加权，保留总数为 k 的项。加回双方确定命中差。若旧边界整组入选，取 A 为空并将命中全部计入常数。

按独立块做离散卷积。保留有理数直至最终展示，每块要求总概率为一、期望等于两条规则单独积分之差，实抽落在支持集内。所有概率均条件于现有样本。分位数取累计概率首次达到指定比例的整数。这里的区间只反映抽签。

另给原分配精排两种期望。第一种固定实际场景及标记名额，只在同一单元内对 p 的截断同分组积分。第二种允许全局零分档重抽，先按超几何分布平均各单元可能分到的名额，再对给定名额的精排期望加权。主四格仍报告同一份预定抽签产生的实际结果。

### 如何拆解交互

按原分配抽签、原分配精排、新分配抽签、新分配精排的顺序，记命中为 a、b、c、d。主差为 d − a，交互为 d − c − b + a。把换名额在两种排序下的效果平均，得 [(c − a) + (d − b)]/2。把精排在两种分配下的效果平均，得 [(b − a) + (d − c)]/2。二者和为主差，后者减前者为 b − c。平均只是一种描述。若一项增益依赖另一项，应以两条路径和交互呈现这种依赖，避免把总增益全部归于单独一步。是否支持精排贡献仍须看对应固定分配的预定区间。

另外保留块内分数余量、极端遗漏复核和计时压力测试。计时压力测试将同块旧乘积法全量精算和最后排序的实测时间作为一次额外费用，只在精排法尝试超过原 K 时计费。这是对延长精排队列开销的敏感性假设。它不是理论上限。所有辅助计算均不改变正式抽查和主判据。

## Shared lotteries

The [primary registration](quota-protocol.md) already specifies exact expectations at cutoff ties and common ticket redraws. This supplement specifies the conditional distribution of the signed hit difference, after the cohort lock and before any prospective queue. Fix the candidates, outcomes, scores and scene tickets. Shuffle one common anonymous order independently per block. This measures sensitivity to tickets on these positions. Paired block resampling still quantifies training uncertainty.

In the table, a, b and c have the same historical score and only a is a target. The control takes two. The refined rule chooses between a and b by ticket and has another seat committed to a non-target elsewhere. With a shared ticket its net gain is −1 with probability 1/6, otherwise zero. Independent draws would assign probability 1/6 to a gain of +1. Both constructions have the same expected difference of −1/6.

Let A be the control cutoff group, from which k are taken. The new schedule fixes the positive cell quotas. Each refined cutoff group B contributes l seats. Unflagged fillers cannot be targets. Each B has a constant control score, so it either lies wholly in A or is disjoint. The refined groups are mutually disjoint.

- A disjoint group contributes a hypergeometric count for l seats.
- Inside A, condition on the number j the control takes from B. Both rules take prefixes of the same order. Common seats cancel. The remaining |l − j| positions form a uniform sample of B and have the sign of l − j.
- The rest of A contributes only the variable control term. Any fixed refined hits there are included in the constant.
- Weight the group allocations to A by the product of their binomial coefficients divided by C(|A|, k), retaining only allocations summing to k. Add the difference of fixed hits. If the whole control cutoff is selected, include it in the constant and take A empty.

Convolve independent block distributions using rational probabilities. Check unit mass, the mean against the difference of the marginal expectations, and membership of the observed difference in the support. The integer quantile is the first value where cumulative probability reaches the requested fraction. Its interval describes only ticket variation.

For precision under the original allocation, first average over p ties holding the actual scene and flag counts fixed. Then separately allow the historical pooled zero tier to redistribute seats. Use hypergeometric marginal counts for each cell and average its conditional expected hits. The registered four-way comparison keeps the realized shared tickets.

Let a, b, c and d denote control lottery, control precision, new lottery and new precision hits. The primary difference is d − a. Interaction equals d − c − b + a. Averaging the allocation contrasts gives [(c − a) + (d − b)]/2. Averaging the ordering contrasts gives [(b − a) + (d − c)]/2. Their sum is the primary difference. The second minus the first is b − c. These averages describe the two paths. The registered fixed-allocation intervals decide whether the evidence supports an ordering contribution.

Also check the fractional remainder of each block, extreme misses and a timing sensitivity. Before extending a refined prefix beyond K, charge once the measured full exact calculation and final sort of the original product rule in that block. The charge is a proxy for extra work and carries no upper-bound guarantee. None of these diagnostics changes the actual audit counts or decision rule.
