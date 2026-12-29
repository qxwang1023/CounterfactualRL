# 共用并列抽签会改变胜负吗？

[English](#one-shuffle-for-both-rules) · [补充方案](../config/screen-tie-plan.json) · [整数核算](../tools/check_screen_ties.py) · [小集合穷举](../tests/test_screen_ties.py)

[主协议](screen-protocol.md)固定了并列顺序。主比较针对随机期望，区间按整个训练块重抽。这里另问一个较窄的问题。保持训练种子、位置、分数、在线真值和每块预算不动，若每块重新均匀打乱一次并列次序，主规则相对廉价对照还能多找几个？

这项探索在实际抽查后、打开汇总前加入。只覆盖原生配对和 128 步，预算取 2%、5%、10%。按全部 512 块的合计命中数作差。每块用**同一次**打乱给所有按分数稳定排序的规则裁决并列。不同块各自独立。比较对象是五个已登记的廉价规则，实际付费名单保持封存时的版本。

## 为什么不能各抽一次

两条规则若让同一批位置并列，且各剩一个名额，同一个顺序总让它们选中同一处。设这批只有两个位置，其中一个是真例。两次打乱相互独立会给出各四分之一的胜率和负率。共用顺序时差恒为零。各自的期望命中数在两种做法下都是二分之一，仅比期望无法发现这个问题。

## 精确核算两条规则的差

1. 对各规则，固定高于截点的入选者。截点上的并列组若整组入选、全是真例或全无真例，命中数也固定。剩下两个可能改变结果的组记作 A、B，各要抽 a、b 个。
2. 将两组并集分成 X（只在 A）、Y（只在 B）、Z（同时在两组）。同一个均匀排列等价于先随机交错三类，再在每类内部独立均匀排列。其余候选在这三类中的相对次序无关。
3. 用已出现的 X、Y、Z 个数递推，计数 A、B 最终分别拿到 i、j 个 Z 的交错方式。任一组名额用完后，只要数出另一组从剩余类别中能取几项，另用组合数补齐所有未观察到的后缀。总数必须等于多项式系数 (|X|+|Y|+|Z|)!/(|X|! |Y|! |Z|!)。
4. 给定 i 和 j，A 从 X 取 a−i 个，B 从 Y 取 b−j 个。两边取到的 Z 都是同一顺序的前缀，前 min(i,j) 个完全抵消。剩下的是长度 |i−j| 的一段，符号由取到较多的一方决定。三段各自的真例数服从超几何分布，条件下相互独立。
5. 按各交错方式的概率混合，将固定命中差加回。每块的实际差必须在支持集内。用整数卷积合并独立块，检查精确均值等于两条规则分别对边界并列积分得到的期望之差。报告总差的最小和最大可能值、2.5% 和 97.5% 分位数及正、零、负概率。分位数取累积概率首次达到门槛的整数。展示概率会舍入，`coefficients` 是有序整数系数除以其最大公因数后的摘要。

**同时胜过五条规则**要求五个差都为正。若各自的胜率为 pᵢ，则同时胜出的概率至少为 max(0, 1−Σ(1−pᵢ))，至多为 min(pᵢ)。至少输给一条的概率介于各自负率的最大值与负率之和之间，上限为一。与最强者打平的界来自剩余概率和各自平率之和。这里给的是界，不假设比较相互独立，也不在每个块分别挑赢家。

```sh
python -m unittest tests.test_screen_ties
python tools/check_screen_ties.py
```

## One shuffle for both rules

This exploratory question was added after the paid audits and before opening the totals. Hold all 512 native blocks, their scores, labels and integer budgets fixed at 128 steps. At nominal rates of 2%, 5% and 10%, how often would changing only the tie order change the sign of the total hit difference between the primary rule and each registered cheap comparator?

Use independent uniform permutations across blocks and a common permutation for all stable sorts in the same block. If two rules draw one slot each from the same tied pair with one target, their gap must be zero. Independent permutations would give each rule a spurious one-in-four chance of winning.

Remove all fixed hit counts. Split the two remaining cutoff groups into X and Y exclusive to the two rules, and their intersection Z. Count equally likely interleavings by the three prefix lengths until one quota fills. Complete the suffix by counting the possibilities for the remaining quota. Conditional on the two selected Z counts i and j, the first min(i,j) shared slots cancel. Only a signed segment of length |i−j| remains. Its target count and the target counts of both exclusive prefixes are independent hypergeometric variables conditional on i and j.

Mix these laws by the interleaving counts, add back fixed differences and convolve across blocks with integer weights. The observed gap must be attainable and the exact mean must agree with the separate cutoff expectations. The central quantiles describe the lottery on this fixed panel. Sampling uncertainty still uses the registered paired block bootstrap.

The probability of beating the best **aggregate** cheap score is bounded by the intersection inequalities for five positive differences. Losing to at least one comparator is a union. The remaining probability bounds the chance of tying the best. The comparisons share a shuffle and can be dependent.
