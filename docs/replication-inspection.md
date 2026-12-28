# 四次检查的时间安排

这是[锁定方案](replication-protocol.md)之外的描述性诊断。只使用预选的密集子集，不改变主终点、训练样本、观察窗或 5 个百分点的大误差门槛。一个位置只要在任意完整步达线，就进入检出比例的分母。每种安排使用相同的位置。完整步指这一步的真实更新、模拟更新和回合结算都已完成。

## 固定两端，再看两个中间时距

旧方案观察 0、16、128、512 步。把相同的四次机会近似等距放在 0、171、341、512 步，是一个固定对照。另一个对照从 1 至 511 中均匀、不放回取两个不同的时距，保留 0 和 512。只计算全部 130,305 种选择的平均表现，不按结果寻找最有利的两个时距。

任一端点达线就必然检出。两个端点都未达线的情况下，设 511 个内部完整步中有 m 步达线。两次内部检查都落在线下的比例为

~~~
(511 − m) × (510 − m) / (511 × 510)
~~~

当 m 等于 510 或 511 时，漏检比例为零。如果只有一个内部步达线，两个随机检查点碰到它的概率只有 2 / 511，约 0.39%。这个比例只取决于达线步数，固定时距的检出还会受区段位置影响。比较同一组位置的实际检出数与平均检出数，后者允许小数。没有重新训练或增加独立样本数。

检出率的估计先把所有种子的检出位置数相加，再除以窗口内曾经达线的位置总数。每次重抽整颗训练种子时重新计算这个比值。若重抽样本没有任何位置达线，这一次只有检出率无定义，仍保留对误差峰值低估量等其他指标的贡献。[独立核算器](../tools/audit_replication.py)直接从 513 行整数分子复算，用整数累计每颗种子的检出数、达线位置数和峰值差。重抽时以精确分数对检出率排序。

## 检查次数增加时会怎样

分别从 0 起每隔 128、64、32、16、8、4、2、1 个完整步检查一次，均包括 512。每次加密保留上一个网格的全部观察时距。应当有两个确定的不等式。检出位置数不能减少，逐位置低估绝对峰值的幅度不能增加。任意一个连续达线区段只要包含至少一个完整间隔那么多的步数，就保证碰到一个网格点。短区段也可能被发现。

同时按原四点方案分开检查完全漏掉的位置。报告这些位置的最长连续达线区段、单步尖峰、重复达线、第一次越线晚于 128 步的数量，及四点中最大的 |E| 距窗口内真实最高 |E| 多远。这里的峰值只覆盖至 512 步，无法回答更远时距上的恢复或再次分歧。不同检查点看的是同一次分叉，不能当作新的训练种子。

## 检出时刻和恢复

对每个位置记录原四时距中第一次检出的位置，并统计只有一个检查点能检出的数量。在四点完全漏检的位置中，按首次达线出现在 0–16、16–128、128–512 中的哪个开区间分组。这样即使反复越线，首次越线也只算一次。用第 127、128、129 步的三个 0/1 指标记录局部变化，三位都是零的情形仍保留在全窗曾达线的分母中。

物理状态重合、绝对误差降到 5 点以下以及误差回到数值零是三件不同的事。记录首次达线后第一次回到零（容差 10⁻¹²）的时刻，以及其后是否再次达到 5 点。没有观察到恢复不表示永不恢复。

一个连续区段的已观察长度为终点减起点再加一。对 2、16、128、512 步四个长度，逐项统计已经明确达到这一长度的区段数。如果在窗口末仍未回落，且已见长度尚未达到对应要求，就把该段再计入上界。下界和上界均以全部已观察区段为分母。上界允许所有未决区段继续，不能当成外推预测。区段总数不作为推断的独立样本数。

## Same inspection count, different timing

The capture rate divides the total number of detected positions by the total number ever above or at the threshold. Each resample draws whole training seeds and computes a new ratio of totals. If the denominator is zero, this one ratio is undefined. That draw still contributes to the unconditional summaries. The independent audit accumulates integer counts and peak losses for each seed and sorts exact fractions for the capture interval.

This is a descriptive extension on the registered dense subset. For a pair of interior checks chosen uniformly without replacement, the chance of missing a position with m high interior steps and two low endpoints is (511 − m)(510 − m) / (511 × 510). This averages over all pairs. It gives no weight to a hand-picked best schedule. The fixed near-even alternative uses steps 0, 171, 341 and 512. Additional dyadic grids vary cost and include both endpoints. A denser nested grid cannot lower the catch count or increase any position's missed peak. All proportions use the same denominator of positions ever reaching five percentage points.

The profile also counts first and unique hits, neighbouring steps 127–129, returns to numerical zero after a large gap, and later recurrences. For each duration threshold, the lower count includes spells already observed for that long. The upper count also allows every shorter spell still active at step 512 to reach the threshold later. Neither count treats spells as independent training seeds.
