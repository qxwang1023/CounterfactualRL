# 一条 M 记录能告诉审计员什么？

[English](#what-can-be-screened) · [早期计数定义](write-match.md) · [手算与回放测试](../tests/test_screen_visible.py) · [独立计数测试](../tests/test_screen_rank.py)

## 截止时刻

在真实步 t 已写入真实转移、尚未写入该步模拟答案时复制表。原训练支付了这次查询，M 使用答案，另一张离线表改写该查询所用的真实来源经验。随后只沿 M 实际记录的 128 个完整步更新，每步先写真实转移，再写模拟转移。两张表各自重算 TD 目标。若第 t 步刚好结束一局，第一次后续决策发生在重置后的起点。

离线表全程接收 M 的经验，记为 RM。它一旦可能采取不同动作，就不能直接当成在线 R 表。筛查时没有 R 的实际行动、后续经验或成功率。旧表中即便标成第 0 步的一行也可能包含未来的首次分歧时刻。这里从 M 原记录重新投影，连探索标记、原行为随机数和模拟提议字一起丢弃。

## 一次选择

在每一步作出真实决定**以前**，列出该状态的合法动作和两张表各自的最佳动作。动作次序沿用原策略。保留 M 实际选择的动作 a。给定这条记录，把行为使用的两个均匀数替换成所有能重现 a 的数对，并在每步独立、等概率地选一对。用同一对数解释两张表。

举例设两个合法动作分别为向北、向南。M 只偏好向北，另一张表只偏好向南。把两个数各限制在 8 个格点，探索率取四分之一。

|已见动作|兼容的探索数对|兼容的利用数对|两侧都重现的数对|分开的条件概率|
|---|---:|---:|---:|---:|
|向北|8|48|8|6/7|
|向南|8|0|8|0|

若两个这样的决定都记录向北，至少一次分开的概率为 1 − (1/7)² = 48/49。记录向南只能来自共同探索，即便两张表偏好的方向完全相反，仍然无法在这一步分开。这是手算例子。正式计算使用实际探索率和完整格点。

## 完整格点与连乘

每个行为均匀数来自 N = 2⁵³ 个格点。第一个数控制探索，记落在探索区的格点数为 x。第二个数经过原浮点乘法和向下取整，决定动作在有序列表中的位置。用 J、U、V 表示在合法动作、M 最佳动作和 RM 最佳动作中选中 a 的第二个数区间。未出现在列表中，区间为空。

- 能重现 M 动作的数对共 m = x |J| + (N − x) |U|。
- 同时重现两侧动作的数对共 c = x |J| + (N − x) |U ∩ V|。
- 至少一次分开的分数为 p = 1 − ∏(c/m)。相同的最佳动作列表贡献因子 1。比较大小时保留精确分数。

二分查找复用 [write-match](../tools/check_write_match.py) 的条件动作计数。[独立排序进程](../tools/screen_rank.py)直接计算区间端点。三个候选时，第二个分界格点为 ⌊2N/3⌋，在该点原乘法已经舍入到 2。用连续均匀分布或直接把两个端点都向上取整会漏掉这个细节。

## 能保证到哪一步

只要还没分开，两臂就有同样的决策状态、真实转移、物理槽和来源经验。C1 均匀抽取来源，不用插入时的优先级。替代动作列表相同，使共享的提议字也产生相同的模拟经验。终局和重置同步。于是下一步仍能用两张沿 M 更新的表来判断首次分歧。若分开，计算只继续跟踪尚未分开的兼容赋值。

在这个配对下，p 严格为零就保证 RR = RM，在线差 D 等于单流估计 Fₘ。单流差严格为零本身没有这个保证。p 很大也可能只引起无关动作变化，最终两张冻结策略仍然给出相同的成功率。p 不能解释为大漏报概率，也不表示给定训练种子以后还存在未决随机性。独立打乱两臂未来随机流会破坏上述保证。

## What can be screened?

Start immediately after the real update at the paid query. Write the model answer in one table and the original source transition in the other. Apply **only** the next 128 observed M steps to both tables, recomputing each TD target. At each pre-action state, condition the two 53-bit behavior ranks on reproducing the recorded M action. Count how many compatible rank pairs would also give the same action under the second table. The product of these conditional match fractions is the probability of staying together under independent compatible reassignments.

With two actions and eight ranks per variate, let the two tables favor opposite single actions. At exploration probability 1/4, observing M's favorite leaves 56 possible pairs, eight shared. The split probability is 6/7. Observing the other action leaves only the eight shared exploration pairs, so the split probability is zero. The actual experiment uses the original exploration schedule and binary64 rank boundaries.

Until the first split, the two branches see the same environment, insert the same experience, draw the same physical slot and simulate the same alternative. Priorities do not affect uniform C1 sampling. Hence zero split probability implies equal future records and D = Fₘ under this coupling. **Zero Fₘ alone gives no such guarantee.** A possible split need not change final success. The score describes a conditional reassignment experiment. It does not identify the realized R actions or give the probability of a large missed effect.
