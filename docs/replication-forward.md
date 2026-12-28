# 补充核验　把三种终局重新加起来

这是[主协议](replication-protocol.md)锁定后新增的数值核验。主样本仍是 022 已锁定的训练种子，唯一主终点仍是第 128 个完整步的平均绝对误差。下面的时序与失败类型均作描述。它们不产生新的独立样本。

## 从冻结策略向前走

独立离散图重建 C1 事实轨迹和两条在线分支。另用 keys/1 的公开转移接口从入口枚举可达状态，逐个核对动作、坐标、剩余步数、钥匙、门、锁存与终局。按剩余时间从大到小排列所有非终态。以剩余步数和状态共同作为索引。所有检查止于首次终局，不把重开的一局连进冻结评估。

从首笔写入前的表开始，另行应用首笔模拟或来源经验。对照回放每一步先写真实转移，再写模拟转移，对四格各自重算目标与贪心动作集合。遇到新的完整策略，从入口向前重算整数概率。只有每一行的最优动作掩码完全相同时才能复用同张图上的结果。缓存键包含所有可达非终态，包括没有在训练中访问过的行。在同一张图上用两条不同的策略获得相同成功概率，也不能据此合并计算。

每一步在合法动作之间均分 12 份，再在最优动作之间均分 588 份，总计 600。到达终局时乘上剩余步数对应的 600 的幂，把所有终局写在同一分母上。成功、用错钥匙卡死和超时三类非负概率的分子之和必须逐格恰好等于分母。该核算不使用密集轨迹引擎的反向递推值、父节点列表和增量传播。

## 覆盖和重复核算

所有新样本核验原四个完整步。额外逐帧核验沿用密集子集原来的盲选顺序。先只用开发种子 7309904 和 7309905 各跑三张图，记录稀疏与逐帧的成本。取两颗中每种情况三图总用时较大者。按可用核验时间，选 256、128、64、32、16、8、4、0 中可覆盖的最大前缀。选档不读取任何误差。只允许一次选择，不能按结果扩大范围或更换种子。剩余时间先扣除待完成的主任务和交付准备，额外核验最多使用余量的四分之三。如果连全部四点也无法承担，不启动补充研究。这不改变原协议四颗种子的无缓存逐帧前向检查。

选档在主任务与逐词核验完成后进行。把留给核验的时间记为 B。B 取候选验收前的剩余整秒数减 3,600 秒文档与检查余量。设稀疏与逐帧每颗成本分别为 s、d，筛选下式成立的最大预定 k，总数 N 固定。

~~~
(N − k) s + k d ≤ 0.75 B
~~~

逐帧部分按每个位置各 1,025 个时刻核算。初始、真实更新后、模拟更新后，依次与密集路径的完整序列摘要核对。513 个完整时刻同时逐格直接与公开整数序列比对。原四点核验分子与独立图反向递推完全一致，和原浮点数之差至多 10⁻¹²。额外确认观察到的每次中间态与计费时序相符。中间态不是原方案的观测步。若一次真实更新后的大误差在该步之前、之后的完整时刻均未达线，记作一个步内短暂越线。另报只在中间态达到 5 点的位置数。

## 失败类型

对成功、卡死、超时分别计算同一组四格对比，记作 Eₛ、Eⱼ 和 Eₜ。三类终局互斥且覆盖全部概率，故逐位置有

~~~
Eₛ + Eⱼ + Eₜ = 0
|Eₛ| = −sign(Eₛ) Eⱼ − sign(Eₛ) Eₜ
~~~

约定 sign(0) = 0。后一式在同一组位置上直接平均，可以看出成功率误差中多少对应卡死与超时概率的变化。任一项可以为负，两项也可能相互抵消。这是概率恒等式，不是对某条经验做中介归因。另列在线差至少 5 点但锁流均值不到 1 点的个例，以及成功率误差不到 1 点但卡死率误差达到 5 点的例数。所有位置的分母均按训练样本的原九位置计算。时序检查子集不影响第 128 步失败类型的样本。

## English scope

This supplementary audit starts new forward probability calculations at the entrance for every distinct frozen policy on a map. It checks all legal transitions against the public environment. Exact counts of wins, wrong-key jams and timeouts must sum to the denominator in every cell. A cache uses the complete vector of greedy action masks. A different policy with the same success probability is a different cache key.

The three signed errors sum to zero. Multiplying the jam and timeout errors by the negative sign of the success error gives two signed terms that add to its absolute value. This identity describes changes in terminal probabilities. It cannot identify causal pathways. Real-write intermediate frames are diagnostic. Only completed steps enter the registered timing comparison.
