# 024 · 断网重做配对区间

[English](#offline-paired-intervals) · [登记](quota-protocol.md) · [决策输入](quota-reader.md) · [独立重抽代码](../web/quota_bootstrap.js)

在读者中选择揭示后，浏览器先逐块还原 13 条名单，核对付费位置、普查和候选资格。它只从已核对的名单和真值中取出每块的六个整数。依次是 5% 的实际席位、真例数、原名额抽签命中、原名额精排命中、新名额抽签命中和新名额精排命中。每一行包含八颗种子的全部位置。没有目标或席位的行也保留。

### 用三个小块看为什么要重算分母

|示例块|席位|真例|原抽签|原精排|新抽签|新精排|
|---|---:|---:|---:|---:|---:|---:|
|A|1|1|0|0|1|1|
|B|3|1|1|1|0|0|
|C|0|0|0|0|0|0|

原表每百次的主差是 0。若一次抽中 A、A、B，则净命中为 1，总席位为 5，主差为 20。若仍除以原来的 4 席则会得到 25。若抽中 C、C、C，分母为零，这次抽样保留在摘要中，但不进入分位数。

### 浏览器如何核对

- 用单个 32 位整数 60502431 初始化 MT19937。按登记的 CPython 取样方式，抽 B 块时每次取一个随机字的高 `bit_length(B)` 位，若结果不小于 B 就重取。B = 1,280 时使用 11 位。每轮共接受 B 个下标，执行 20,000 轮。网页不需要 Python。
- 逐列累加六个整数，逐轮重新计算每百次差值。核对原始整数行和重抽总量频数表的两个摘要。即使抽样均值碰巧一致，频数表不符也会中止。
- 对每种比较，用整数交叉相乘给分数排序。每块至多 3 席，包括交互项在内，交叉积绝对值至多为 `100 × 6 × 1,280 × 3 × 1,280`，小于 JavaScript 精确整数范围上限。端点取第 `q(n−1)` 位相邻值，用大整数分数线性插值。对照精确分数、显示值和方向。
- 一项主比较给 95% 区间。五项次要比较各给 95% 与 99% 区间。合计 11 个。每 400 次更新一次进度。若重算失败，隐藏结论和案例并提供重试。

以下命令用人工构造的块比较 Python 和 JavaScript，覆盖空分母、不同容量、相同分数、正负方向、被改动的端点等。加 `--full` 还会模拟 1,280 个分母不齐的块。只检查重抽，不训练策略。

```text
python tools/check_quota_bootstrap.py --full
```

这一复核共用已观察到的终点和匿名队列规则。它可查出计算或转录差异。抽样的统计假设、样本能否外推、原始学习器是否正确，还需分开判断。

## Offline paired intervals

After the reader requests a reveal, it reconstructs all 13 queues per block, checks purchases, census and eligibility, then derives six integers per block. They are 5% seats, targets and the four hit counts in order of old tickets, old exact, new tickets and new exact. Each row retains all positions of eight seeds. Empty and target-free blocks remain in the data.

The three example rows above have primary net hits +1, −1 and 0, with budgets 1, 3 and 0. A draw of A, A, B yields 100 × 1 / 5 = 20 additional hits per 100. Reusing the original denominator gives 25. A draw of C, C, C stays in the resampling digest but has no defined rate.

- The browser initializes MT19937 from the single 32-bit integer 60502431. For each index it keeps the high `bit_length(B)` bits of one word, retrying values at least B. With 1,280 blocks this takes 11 bits. Each of 20,000 draws accepts B indices, following the registered CPython sequence.
- Sum six integer columns independently. Check the fingerprints of both the ordered rows and the entire frequency table of resampled totals. Recompute ratios from the totals of each draw.
- Compare ratios by integer cross-products. Even the interaction needs at most `100 × 6 × 1,280 × 3 × 1,280` in absolute value, within the exact integer range. Interpolate between neighboring order statistics at `q(n−1)` using big integers. Check rational endpoints, displayed values and signs.
- The primary contrast has one 95% interval. The five secondary contrasts each have 95% and 99% intervals. All 11 must agree. Progress updates every 400 draws. A discrepancy hides the results and examples and allows a retry.

The command above compares Python and JavaScript on synthetic fixtures, including variable and empty budgets, ties, opposite signs and altered endpoints. The full option includes a 1,280-block changing-denominator example. No training is involved.

This check uses the same observed endpoints and anonymous queue rules. Agreement tests arithmetic and transcription. It cannot establish the statistical assumptions, generalizability or correctness of the original learner.
