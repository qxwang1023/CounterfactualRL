# 从锁流误差追溯到训练经验与冻结决策

这是[主方案](replication-protocol.md)之后单列的复核。使用相同的训练编号、首笔模拟和后续随机流，不改变主分析，也不增加样本。诊断先在独立状态图上重建前缀和两条在线轨迹，再与紧凑四格和记录摘要核对。演示个例按已观察到的误差或漏报选取。图上概率用整数计算，学习器仍使用原浮点 Q 更新。

## 重建未打包的明细

同一训练种子的三个干预来自一条 6000 真实步的原生 C1。给定种子、地图和配置，重建分叉时缓存物理槽位、插入时刻、首笔原经验与替代经验、未结算终局、首写入前后的 Q 值。之后按每次实际写入的先后顺序重算四张表。主概率由独立整数图验证，原引擎的浮点末位仍以紧凑四格为准，允许的绝对差为 10⁻¹²。

用重算的轨迹、账单、各表摘要、计数以及这四个已核实的浮点值重组原实验的科学记录。与公开的每个地图单元摘要比较。这样可以在没有本机原始文件时核实未打包的字段。耗时和机器状态不进入科学摘要。

## 行为随机数和拒绝抽样

真实步先取探索与行为选取的两个均匀数。两臂用同一对数，候选列表可能不同。另逐步查环形缓存槽、插入身份及替代动作候选列表。按本步 M 消耗的 32 位随机字向 R 提供高位，R 先接受时丢开多余字，仍在拒绝时改用独立溢出流。每步检查 M、R 各自足以决定动作的最短前缀。一个位置曾使用不等长前缀，并不直接说明误差来自这次抽样。

## 分开替换真实经验和模拟经验

两列后续记录中的真实经验和模拟经验可能同时发生变化。固定首写入后，另做两种交叉重放。一种按 M 的真实经验和 R 的模拟经验更新，另一种按 R 的真实经验和 M 的模拟经验更新。每个真实步先写真实经验，再写模拟经验。接收表重算目标值。这些拼接记录只用于离线代数检查，通常无法按原策略在线生成。

令 V(X,Y) 为两种首写入的平均冻结成功概率，X 和 Y 分别指定后续真实、模拟经验来自哪一列。于是 E = V(M,M) − V(R,R)。

- 真实部分为 [V(M,M) − V(R,M) + V(M,R) − V(R,R)] / 2。
- 模拟部分为 [V(M,M) − V(M,R) + V(R,M) − V(R,R)] / 2。

两项相加逐位置严格等于 E。若两条模拟经验流一致，模拟项必须为零。比较两种替换顺序是为了对称记账，两项的绝对值未必加总为 |E|。模拟项为零也不能推出训练时可以删掉模拟。

## 哪一行冻结决策对读数影响大

在一个首写入下，记两列的冻结策略为 P、Q。令 d_P(s) 为策略 P 从起点到达状态 s 的概率，V_Q(s′) 为从后继状态 s′ 按策略 Q 续行的成功率。状态含剩余时间，所以一局只可能在一个时刻访问这个状态。对所有非终局状态 s 累加

~~~
d_P(s) × Σ_a [P(a|s) − Q(a|s)] V_Q(s′)
~~~

正好得到 P 与 Q 的整局成功概率差。理由是把方括号展开，第二项对动作求和得到 V_Q(s)，而第一项沿 P 的转移汇入下一层。逐层相减，只剩 P 的终局成功质量和起点 V_Q 的差。交换占用与续行策略也得到同一个总差。取两个方向的平均，再对两种首写入平均，就得到按状态分解的 E。逐个状态权重可以正负抵消，最大的一个有时超过总差。

每个示例报告绝对贡献最大的一行、四张表的最优动作集和各自到达概率。此计算描述终点冻结策略之差。哪一次历史训练更新若被删除会改进学习，仍需另做在线干预。

## English summary

This supplemental audit reconstructs the C1 trajectory and both online arms. Per-map science digests cover the source record, random-stream consequences, first divergences, ledgers, and final Q tables. The archived floating-point probability fields participate only after comparison against independent integer counts.

The two crossed continuations can differ in real experience, simulated experience, or both. Holding each type fixed in turn partitions the signed column gap exactly. The hybrid streams need not be runnable online. A separate finite-horizon calculation telescopes each frozen success difference over states, using the reach probability under one policy and continuation values under the other. Averaging both orientations and both first writes gives an additive decomposition of E. Neither identity identifies what would happen if a training update were removed.
