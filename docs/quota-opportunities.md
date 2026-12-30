# 024 · 精算多少次，有几次能改变命中

[English](#where-can-exact-ranking-change-the-count) · [登记](../config/quota-opportunity-plan.json) · [四格对照](quota-protocol.md) · [同分边界](quota-sensitivity.md)

同一块中，同一张图、同一干预时点的有标记候选构成一组。固定每组实际名额，分开核对原分配和新分配。筛查时只需用池内标记数 m 和名额 k 判断是否值得计算分数。下面对真例组成的分类在普查后才有意义，不能用来省下在线计算。

|组内情况，按行从上至下判定|精算可能改变什么|
|---|---|
|k = 0|无人入选|
|k = m|全组入选，完整排名可能变化|
|0 < k < m，真例数为 0|名单可以换人，命中总数仍为 0|
|0 < k < m，真例数为 m|名单可以换人，命中总数仍为 k|
|真例和其余候选都有，p 全相同|同分沿用共用签，名单不变|
|真例和其余候选都有，p 有差异|对照实际进出、期望增量及同分不确定性|

池内无标记时，两张表在已观察到的 M 前缀上不可能选出不同动作。协议要求复查其在线差等于单流差，因此没有真例。无标记名额另计，核对全部座位。部署实现只需在 0 < k < m 的有标记组里算出 m 个精确概率，即使该组没有真例也要付这笔费用。预先封存的全队列需要更多计算。

### 把名额和同分分开

固定每个组的 k。即使旧规则在多个场景间有相同权重，也固定已经抽出的名额。每组内用同一张均匀随机签破同分，各组独立。若有 T 个真例，纯抽签期望命中 kT/m。精排则先取分数严格高于边界的人，再按边界同分组的真例比例计算剩余名额的期望。

例如 m = 3、k = 1，a 是唯一真例，p(a) = p(b) > p(c)。纯抽签期望 1/3，精排期望 1/2。六种等可能的签中，只有 cab 能使精排比纯抽签多抓一例。若误将两个抽签当作独立，就会算出本来不可能的净损失。

[共用签的算法](quota-sensitivity.md)在这里逐组求净命中的整数分布，再作卷积。独立核对可以枚举每组最多八人的排列。此处的方向概率描述抽签敏感性，样本不确定性仍看登记的整块重抽。旧全局同分重新分配名额的期望另见主方案。

在每个 0 < k < m 的组里，把每一个真例与每一个非真例配对。真例的 p 更大计 1，相等计 1/2，更小计 0。跨组相加再除以总对数。无配对时留空。这个数只衡量组内相对顺序，多人组贡献可能更大，配对并不独立。高分表示在已见动作的条件下可能分岔，分岔并不必然制造五个百分点的在线差。

### 计算的代价

正式计时块单列。分别比较旧规则、新规则和新规则的延迟重放实现与各自的标记算法。精算次数必须和上面的候选数吻合。按有没有可换人的组分开列出各段实测值、配对时差的中位数和方向计数。每种情形只计自己的 R，延迟重放使用相同精排名单的那次 R。公共 M 的生成和投影计一次，另给已有 M 时的结果。报告只描述同一台机器上这批数据的吞吐。没有足够时间分辨率时，进程钟可能为零。该分解不增购分支，等时间前缀另按[主协议](quota-protocol.md)计价。

## Where can exact ranking change the count?

This is a descriptive supplement at 5%, registered before prospective observation. Within each block and each map and clock, keep the realized seats of the flagged candidates. Analyze the historical and new allocations separately. Let m be the size of a nonempty flagged group and k its seats.

1. A group with no seat or all seats cannot change membership. The timed implementation needs exact probabilities for all m candidates only if 0 < k < m.
2. Of those partial groups, the ones with no targets or only targets cannot change the total number found. If both kinds are present and all scores are equal, the shared ticket preserves the selection. The remaining mixed groups can change the count. Only the census reveals these distinctions. All partial groups incur work.
3. Account separately for unflagged seats. The verified equality of the two gaps on those positions rules out targets there. Check the seat and hit sums against all four original decisions.

Fix every realized group size and seat count, including allocations from ties across scenes. Draw one uniform order per group, common to both methods. For T targets, lottery expectation is kT/m. Exact ranking takes all positions above its cutoff and an exchangeable sample from the tied boundary. Apply the [nested-prefix calculation](quota-sensitivity.md) within each group and convolve the signed differences. At most eight positions per group also permit an independent permutation check. This conditional lottery differs from resampling the training blocks and from letting old global ties reallocate seats.

For example, with three candidates a, b and c, one seat, only a positive, and p(a) = p(b) > p(c), the expectations are 1/3 and 1/2. Of the six ticket orders, only cab improves the count. There is no order with a negative difference.

Within partial groups compare every target with every non-target. Count one if the target has higher p, half for a tie and zero otherwise. Divide the pooled sum by the number of pairs, leaving it undefined without pairs. Pairs share observations. Large groups can contribute more. Action disagreement does not guarantee a large online gap.

On the designated timing panel, compare each refinement with its corresponding flag method. Reconcile exact work with partial-group sizes. Tabulate paired durations separately for blocks with and without such groups. Include the delayed replay using its matching exact audit once. Report throughput both including and excluding the shared M cost. The process clock may have limited resolution. No extra seats are purchased. The [registered analysis](quota-protocol.md) covers the separate equal-cost replay.
