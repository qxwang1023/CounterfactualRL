# 一次分歧，何时会改变最终成功率？

[English](#following-a-missed-effect) · [主问题与例子准则](screen-protocol.md) · [手算条件分数](screen-counts.md) · [两种反转读法](screen-coupling.md)

## 先看选择，再查路径

主名单封存时尚无在线 R 的结果。下面的解释全部在揭示真值之后进行。它们用于解释成功与失败，不能回到排序器去调分数。

按原登记，取入选真例和未选真例中各自在线差绝对值最大的一个、入选误报中分数最高的一个、正分相同但目标标签相反的一对。标签相反的一对先取最早符合条件的目标，再取最早同分的非目标。若一类为空就报告为空。同一个位置可承担多个角色。

另取首个有零分哨兵的块的哨兵。若 10% 档没有遗漏，则在 5%、2% 中依次查看是否有遗漏，并在首个有遗漏的档位按同一绝对值准则展示一个。另在 10%、5%、2% 依次寻找同分真例中一个入选、一个未选的情形，优先取同一块的并列，其次为竞争对手不同的两个块。补充案例都标明实际档位。示例只来自预定主样本，去重后最多八处。

[逐步重建](../tools/screen_examples.py)从原始训练起点再现每个位置。每条案例保存共同查询、两张表在 M 带上的不等菜单、128 对每步真实和模拟动作、缓存槽与插入步、重置、首次分歧、收费、四格逐步冻结整数和最终策略的局部解释。训练步骤与冻结评价的回合内步数是两个不同的时钟。

## 从有符号差追到状态

D = (MM − RM) + (RM − RR)。第一项沿同一条 M 经验带比较两次首次写入。第二项固定首次回放 R，比较接下来的两条经验带。同一次在线差也可以直接比较 MM 和 RR。这里把三个差分别拆到评价策略访问的状态，保留符号。

取任意一对冻结策略 A、B，成功率从地图起点算。令 Vᵦ(s) 为从状态 s 继续按 B 行动的成功概率，成功终局取 1，其他终局取 0。令 μₐ(s) 为按 A 走到带精确剩余时间的 s 的概率。每个这样的状态至多访问一次。状态贡献为

$$
\mu_A(s)\left[\sum_a \pi_A(a\mid s) V_B(f(s,a)) - V_B(s)\right]
$$

其中 f(s,a) 是动作 a 的后继状态，π_A 是冻结后仍以 0.02 探索的行为分布。

对所有非终局状态相加得到 A 的成功率减 B 的成功率。每个中间状态作为上一步后继得到的项，恰好抵消它自己被访问时减掉的项。于是只剩终局成功质量和起点 Vᵦ。交换两边可能改变各状态的分摊，总差始终反号。这个恒等式解释最终冻结策略在哪些状态产生差异。它没有将某次训练更新单独识别为原因。

[精确分解](../tools/screen_path.py)在每个状态把前缀路径数乘以后缀成功计数差。前者的分母为 600 的已走步数次方，后者为 600 的剩余步数次方，乘积共享完整地图分母。逐例要求贡献总和与对应的四格整数差完全一致。另记录正负项总和、最佳动作列表不同的状态数、贡献非零的状态数和绝对贡献最大的一项。同幅度按图的确定性展开次序。对 RM − RR 的代表状态再逐笔重放真实与模拟写入，查询它的 Q 值和最佳动作如何改变。若末步所有动作都已无法抵达目标，改变最佳动作也可能贡献恰为零。

## 固定 M，重赋兼容行为数对

一次观察到的 M 动作可以由多组行为随机数产生。每例补做 4,096 次重赋，分八批，每批 512 次。保持原有 M 的全部动作、经验、物理槽位、提议字和溢出流不变。仅在首写入后的 128 个真实步上，独立等概率地抽取能重现该步 M 动作的两个行为格点。每次沿新数对完整运行 R。这是对**条件重赋机制**的探索，原始在线真值仍由实际使用的随机数决定。

以 N = 2⁵³，x 为探索区大小，J 和 U 为已见动作在合法列表和 M 的最佳动作列表中对应的第二个格点区间。全部兼容点来自两个不相交的矩形。

|部分|第一坐标|第二坐标|点数|
|---|---|---|---:|
|探索|[0, x)|J|x × 长度(J)|
|利用|[x, N)|U|(N − x) × 长度(U)|

按行连接两个矩形，对总点数用整数无偏抽样，再用商和余数恢复两坐标。利用区为空时只能来自探索。重赋编号从 0 到 4,095，用 ASCII 文本 `compatible-behavior-023|块号/位置号|重赋编号` 的 SHA-256 作为大端整数交给 CPython Random，逐时刻调用 randrange。这个流同训练、排序、重抽和早期实验分开。每步都断言重赋后仍会选到原 M 动作，首次分歧必须落在兼容支持内，未分开时 RR 必须等于 RM。每批第一条另用原训练器喂入相同数对，检查首次分歧、两张在线表和 RR 精确概率。零分哨兵也跑满。

[实现](../tools/screen_assign.py)分开统计发生过动作分歧与最终差达到 5 点的次数。公开有符号差分布、首次分歧分布和各批科学摘要。逐例 Wilson 95% 区间只表示给定这一条记录和指定重赋机制的蒙特卡罗误差。案例经过按标签挑选，不能用于估计全池发生率、替代整块主区间或声称可部署的个体风险。费用另列。错误或缺失时保留案例和原名单，暂停相关解释。

## Following a missed effect

After the main queues and truth census have been fixed, replay the prespecified examples and record each paid query, reset, cache insertion, action and frozen four-cell score. If there is no omission at 10%, also look at 5% and then 2%, marking the actual budget. A separate check looks for two equal-score targets with different admission decisions and includes the first zero-score sentinel. All are illustrative and selected after seeing outcomes.

For frozen policies A and B, sum the probability of reaching each time-stamped state under A times the difference between taking one A step then following B and following B throughout. Intermediate terms cancel. The remaining success difference equals the signed endpoint exactly. Each prefix count times its suffix difference has denominator 600 raised to the full map horizon. Trace the actual writes in the state with the largest absolute contribution to RM − RR. The accounting identity does not assign causal responsibility to an individual training update.

For each deduplicated case, make 4,096 independent behavior reassignments in eight batches. At every step uniformly sample a compatible pair of 53-bit ranks from two disjoint rectangles for exploration and exploitation. Fix the observed M actions, replay slots, proposal words and overflow stream. Rerun R in full. A second implementation consumes the sampled pairs for the first run of each batch. Compare the empirical split rate to the exact conditional score and separately count final discrepancies of at least five points. A per-case Wilson interval describes Monte Carlo precision under this reassignment alone. These draws add no training seeds or primary discoveries.
