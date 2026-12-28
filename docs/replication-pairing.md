# 同一批经验流换个配对，会得到什么？

这项检查解释为什么有符号误差的平均值不能代表一次分叉的典型误差。唯一主终点仍用原耦合和全部 512 颗新训练种子。以下范围属于锁定后的补充分析，只对原方案抽出的 32 颗种子、288 个位置、每处 8 对未来成立。

## 先区分两类改变

- 交换随机锚点会改变谁先决定抽多少个共同随机字。异序抽样则只在候选表不同时改变索引方向。两者都实际重跑后续训练，所得有限样本中的经验流本身可能改变。
- 这里保留原来观测到的流，只让同一位置的两列重新配对。首笔写入和被模拟的经验都不变。每条流只用一次，不允许在地图、种子或时点之间配对。这个检查不增加训练或模拟。

记 Xᵢ = (MMᵢ + RMᵢ) / 2，Yⱼ = (MRⱼ + RRⱼ) / 2。一个编号提供一条 M 后续记录和一条 R 后续记录。交叉回放让两套首写入表都能在同一列经验上续训。用第 i 条 M 记录和第 j 条 R 记录组合时，D = MMᵢ − RRⱼ，F = (MMᵢ − RMᵢ + MRⱼ − RRⱼ) / 2，所以 E = Xᵢ − Yⱼ。

在任何一一配对下，E 的平均值等于 X 的平均值减去 Y 的平均值。这个等式只涉及列和，不能推出 |E| 的均值也保持不变。先平均 E 再取绝对值，对所有这些配对都给出一个下界。

## 错配不同编号

原始配对是 i = j。把 i ≠ j 的 56 对取平均，可以在不借用同一个未来编号的条件下比较打破共同随机性后的差异。如果不同编号的随机流相互独立，这对独立抽取两列时的条件均值提供了一个估计。56 对共享 8 条行记录、8 条列记录和同一训练前缀。汇总先在每个位置内计算，再对每颗种子的九个位置平均，区间只重采样训练种子。

## 已观察到的绝对误差范围

对任意 x₁ ≤ x₂ 和 y₁ ≤ y₂，同时满足

~~~
|x₁ − y₁| + |x₂ − y₂| ≤ |x₁ − y₂| + |x₂ − y₁|
~~~

左、右之差的绝对值恰为两个区间交叠长度的两倍。不断交换错位配对可知，两列同向排序给出最小绝对误差和，反向排序给出最大和。对每个位置独立配对，因而可以分别把所有位置的最小值和最大值相加，再除以总对数。

[独立核算器](../tools/audit_replication.py) 用另一种算法核对。沿数轴相邻取值切分出一系列小区间。每一对的距离等于它横跨的区间长度之和。对某一切口，两侧列中分别有 m 和 k 个值不大于切口，最少有 |m − k| 对跨过它，最多有 min(m + k, 2n − m − k) 对跨过它。同向和反向排序分别同时达到所有切口的界。把每段长度乘相应个数再加总，就能独立得到最小和与最大和。

## 为什么还要单算达到 5 点的次数

设两列各有两条记录，X 为 0、5 点，Y 为 5、10 点。同向配对的两个差距都是 5 点，反向配对是 10 点和 0 点。两种配对的平均绝对误差都是 5 点，达线次数却分别是 2 和 1。

将达线的配对连成二分图。最多达线次数就是该图中的最大匹配数。对线下配对另做一次最大匹配，用总数减去它得到最少达线次数。任何这样的部分匹配都能用剩余的行列补成一一配对。计算使用整数分子和精确的 5 点门槛。[汇总器](../lab/replication_tables.py) 寻找增广路径，独立核算器逐一检查全部 256 个行子集与它们相邻列数量的缺口。[小例测试](../tests/test_replication_tables.py) 还穷举一个八对案例的 40,320 个排列。

表中每一项单独取极值。同一个配对不一定同时达到两行的极值。这里允许根据观测后的数值配对，得到的范围只描述这两组有限经验流。没有据此提出可在线实施的策略，没有对全部可能未来给出概率界，也没有用这个范围代替主指标的抽样区间。

## Reading the finite pairing ranges

At each of 288 preselected interventions, keep the eight observed M streams and the eight observed R streams. Match each stream once within that intervention. The paired error is a difference of column means, Eᵢⱼ = Xᵢ − Yⱼ. Mean signed error is invariant to a permutation. Mean absolute error can change. Pairing equal ranks minimizes the sum of absolute gaps, while pairing opposite ranks maximizes it. A second calculation integrates the minimum and maximum numbers of pairs crossing each interval between distinct values.

For the five-point indicator, solve separate maximum matchings for hits and misses. An independent check compares all subsets of rows with the columns they can reach. The extremes for mean absolute error and for hit counts are computed separately. These are attainable endpoints conditional on the observed columns. They have no confidence level. They need not correspond to a coupling chosen before training.

The off-diagonal calculation uses 56 different-ID pairs per position. It omits same-ID dependence while reusing the same eight futures in each arm. Each prefix and its nine positions stay with the training seed for resampling. Changing a sampling rule and retraining may produce a different set of observed streams. Its results need not lie inside the finite permutation range.
