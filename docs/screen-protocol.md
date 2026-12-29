# 023 · 有限预算下发现漏报

[English](#registered-audit-design) · [机器可读方案](../config/screen-plan.json) · [沿用的干预](replication-protocol.md) · [条件计数推导](screen-counts.md)

## 审计决定

已有一份实际训练 M 的记录。审计员要决定，哪些位置值得补跑另一条 R 在线分支？本研究只比较在相同的分支次数下，能额外找到多少次大的在线差异。两臂都已支付首次查询的费用，不据此估计是否值得购买模拟。

在三张固定的 keys/1 地图上分别从空表训练原 C1，学习率 0.45，折扣 0.97，容量 2,048，每图 6,000 个真实步。行为探索率按已完成真实步数 n 取 max(0.04, 0.28 / (1 + n / 2000))。每颗训练种子在每图的 t = 1,500、3,000、4,500 都有一处干预。所有位置从未被改动的 M 训练进入，保留终局、剩余时间、动作次序和重置机制。

真实更新及入缓存已完成，尚未结算终局。首次查询在两臂取同一来源经验、排除原动作，支付相同费用。M 写入模拟答案。R 丢弃答案，回放该来源的真实经验。此后每步先写真实经验，再写一次模拟经验。到 t + h，两臂真实步和已付费查询各为 t + h，更新各为 2(t + h)。R 少用一个答案，恰好多一次丢弃和一次回放。

**筛查截止点是 M 首写入后完成的第 128 个真实步，在线 R 尚未开始。** 固定 ε = 0.02，从地图起点精确计算冻结策略成功率。首字母表示首次写入，第二字母表示后续经验来自哪条路径。MM 和 RM 只需 M 记录。RR 和 MR 必须等锁定后才能算。各表各自重算 TD 目标。

|量|概率差，展示时乘 100 得百分点|判定|
|---|---|---|
|单流估计 Fₘ|MM − RM|绝对值严格小于 0.01 的位置进入候选池，含零|
|在线差 D|MM − RR|池内绝对值至少 0.05 才是真漏报|
|旧对称估计|((MM − RM) + (MR − RR)) / 2|依赖另一条在线轨迹，仅作背景|

整数分母为 600 的地图时限次方。两条判定分别对分子绝对值乘 100、20 后和分母比较，全程不先舍入。022 的 512 颗旧种子、4,608 个位置中，62 处在线差达到 5 点，对称估计漏报 35 处，平均绝对误差 0.668835 点。单流池为 4,569 处，有 38 处目标来自 37 颗训练种子，其中 33 处的 Fₘ 精确为零。021 的 64 颗种子、576 个位置中，单流池为 571 处，有 9 处目标。这两批只用于开发。

## 从可见记录到队列

只取首次写入快照、该次查询的答案和来源、公开地图与时点，以及接下来的 M 经验。按已见顺序重放两张表。在每次真实动作**之前**，若两个最佳动作列表不同，就保留相对步数、合法动作个数、两张表的有序最佳动作掩码、M 实际动作的列表下标。其他步共同动作条件概率为一。另取冻结差的有符号整数分子。

[独立进程](../tools/screen_rank.py)只读匿名行、公共时距、耦合设定和预定抽签排列。它不读种子编号、块号、随机数或探索标记、轨迹文件、首个分歧字段、R 实际动作、MR、RR、密集轨迹或结果汇总。第 0 步的旧表也含未来字段，一律不作输入。完整原始记录只供生成、完整性核验和锁后复算使用。主窗口和延长窗口分别生成，128 步的公开输入须逐项相同。

给定每一步记录的 M 动作，将原行为的两个均匀数重赋为所有兼容的 53 位格点对，每步独立等概率抽取。令 m 为兼容对数，c 为同时使另一张表选择该动作的对数，取 p = 1 − ∏(c/m)。[原条件计数](../tools/check_write_match.py)用二分查找，排序器独立计算边界，保留精确分数。主耦合沿用 M 原生行为数对、物理槽、替代动作的拒绝抽样前缀以及独立的 R 溢出流。

在分开之前，共享选择、相同经验和同步重置使两张沿 M 重放的表足以判断首次分歧。p = 0 在本配对下保证 D = Fₘ。p > 0 只说明存在分开的兼容行为数对。它既不能确定实际动作会不会分开，也不等于大漏报的概率。用另一种方式配对随机流，需要重新检查这个保证。

### 主规则与旧样本选择

在地图 × 干预步的每一层 s，令 Eₛ、Pₛ 和 Tₛ 分别为旧候选、其中 p > 0 和其中真漏报的个数。固定历史权重 wₛ = (Tₛ + 1)/(Pₛ + 16)，历史风险 rₛ = Tₛ/Eₛ。主分数为 **p × wₛ**。平滑用于小样本层，分数不作概率校准。

只在两批旧数据上做跨批比较，八颗种子一块，10% 预算，并列边界取等概率期望。用 021 的权重筛 022，单用 p 找到 31/38，加权找到 38/38。反向由 6/9 提升到 9/9。由此选定加权规则。**只用分歧可能标记乘历史权重，在两批旧样本上也都找全。** 因此须分开回答相对随机能否多找到，以及精细排序相对廉价标记有没有增量。计算新队列只使用已经冻结的九组系数。

|地图|步|Eₛ|Pₛ|Tₛ|wₛ|
|---|---:|---:|---:|---:|---:|
|短|1500|557|139|22|23/155|
|短|3000|576|13|0|1/29|
|短|4500|576|1|0|1/17|
|中|1500|575|126|0|1/142|
|中|3000|564|113|7|8/129|
|中|4500|565|107|18|19/123|
|长|1500|576|114|0|1/130|
|长|3000|576|108|0|1/124|
|长|4500|575|96|0|1/112|

[开发证据](../config/screen-development.json)可由[历史复算工具](../tools/screen_development.py)重建。

## 样本量与分块

对照旧训练、计时、验证、原候选档和未来重抽编号排重。先固定[选档算法](../tools/screen_protocol.py)，再用两块隔离训练种子 8419901–8419916 计时。8419917–8419924 仅作恢复演练，8419925–8419932 仅作集成调试。计时指标中没有命中数。决定正式样本量时取两块中每一步较大的墙钟时间与较多的字节数，另计 1,200 秒、10% 文件余量和 1,500,000 字节固定开销。

主样本优先尝试 4,096、2,048、1,024、512、256 颗种子，各自按顺序尝试最多四分之一的诊断样本。计时结果允许采用最大组合。预算上限为 9 小时的 75% 即 24,300 秒，原始结果上限为剩余空间额度的四分之一与 58,000,000 字节的较小值。预计采集与两次复算共 23,480 秒，原始数据 27,900,916 字节。这些是预估值，实际成本另报。

|样本|确定方法|训练种子|整块|位置|
|---|---|---:|---:|---:|
|主样本|8420001 到 8424096 升序，每连续八颗一块|4,096|512|36,864|
|诊断子集|块号从 0 起，按 ASCII 字符串 `audit-secondary-023\|块号` 的 SHA-256 升序取前 64 个|512|64|4,608|

每颗种子的三图和三个时点始终留在同一块。同一块内按种子、地图短中长、时点递增编号 0–71。诊断子集是嵌套样本，不作为新的独立证据。按 022 各训练种子的真例数估计，主样本期望约有 304 例，标准差约 17.3 例。这只衡量规划时的稀有事件精度，不能当成新样本的观测结果或区间。锁定后禁止按命中数、运行速度或显著性增减样本、换种子或调整阈值。缺失和校验失败均中止主判断。

按费用选档之后单独核算计时组的事件精度。16 颗种子共 144 个候选，未见真例。即使把每颗种子“是否至少有一个真例”看作独立同分布的伯努利变量，零次观察对应的双侧 95% 精确区间上界仍为 1 − 0.025^(1/16) ≈ 20.59%。这只约束**种子层**的发生概率，不能把 144 个位置当成独立重复。先导数据不进入主统计量。

## 平等预算与抽签

每块 b 设候选数 Nᵦ。各方法在相同候选池中无放回选前 Kᵦ = floor(Nᵦ × 10 / 100) 处。0%、2%、5%、15%、20%、25%、50%、100% 用同一顺序的相应前缀，只作敏感性分析。Nᵦ = 0 时不选，主预算下 Nᵦ < 10 也不补选。块间不转移名额。例子中若一块有 72 个候选、2 个真例，主规则 7 次审计命中 1 个，均匀随机期望为 14/72。若下一块 69 个候选、无真例，仍须计入它的 6 次审计，两块合计每百次多找到 100 × (1 − 14/72) / 13 ≈ 6.20 个。

每块产生四套互相分开的排列。取 ASCII 文本 `audit-lottery-023-v1|块号|用途` 的 SHA-256，按大端无符号整数转成 CPython Random 的种子，对 0–71 作 shuffle。用途为 blind、random、within、within_possible。先按 blind 匿名打乱，分数从高到低稳定排序，精确相同保留打乱次序。其余三套抽签在匿名坐标中分别用于全池随机、同层随机和同层同标记随机。各规则共享同一份匿名输入，不用原始训练序号作并列裁决。

|标识|按什么分配名额|回答的问题|
|---|---|---|
|weighted|p × wₛ|预定主规则|
|random|全池随机排列|保留一次实际抽查，另算精确期望|
|history|rₛ|只看地图和时点|
|within|依次匹配主顺序的地图和时点，在对应层内随机|在相同层名额下能否找到更多个例|
|possible|p > 0 的布尔标记|只查有无分歧可能|
|absolute|单流差绝对值|只按离线差大小排|
|split|p|去掉历史权重|
|weighted_flag|标记 × wₛ|保留主权重，去掉精细分数|
|history_flag|标记 × rₛ|历史风险叠加分歧标记|
|within_possible|匹配主顺序的层与标记，在对应单元内随机|评估标记以外的个例排序|

标记可直接检查兼容动作区间是否存在未共同覆盖的格点，遇到第一个成立的动作即可停止，无需连乘。所有规则都先支付相同的单流候选池构建成本。层内抽签无放回，固定的两组同层抽查另各有一个条件期望，对层内所有可能入选身份积分。

## 唯一主比较

每块有 Tᵦ 个真漏报，主队列实际命中 Aᵦ。同块均匀随机的期望命中为 Uᵦ = Kᵦ Tᵦ / Nᵦ，空池时为 0。唯一主量是

**每百次审计额外发现数 = 100 × Σ(Aᵦ − Uᵦ) / ΣKᵦ。**

先按分数精确相加，再除本次审计总数。随机对照的一次实现只作核对。另报审计命中率 100 ΣAᵦ / ΣKᵦ、覆盖率 100 ΣAᵦ / ΣTᵦ、遗漏数 Σ(Tᵦ − Aᵦ)。无预算时每百次的量未定义，无真例时覆盖率未定义。有审计但无真例时观察差为零，不下功效结论。每个块都保留，包括没有真例、没有审计和没有候选的块。

[统计程序](../lab/screen_stats.py)按原始块号升序，用 CPython Random(29012027) 连续调用 randrange(B)，每次有放回抽 B 个整块，重复 20,000 次。每个抽中的块携带所有种子、位置、方法、时距和预算。每次重新求和分子与分母，只有该统计量分母为零的抽样才从该项区间中排除，记录有效次数。95% 区间取排序后 2.5% 和 97.5% 分位数，在 p × (有效次数 − 1) 处线性插值。

- 只有全数复核通过、存在预算与真例且主区间下端严格大于零，才支持在这个配对下比随机多发现。
- 上端严格小于零，支持比随机少发现。区间触零或跨零则证据不足。
- 其他区间均为描述性诊断。重抽所反映的是相同训练过程下整块的波动，固定地图与抽签机制，不包含未观测的尾部、地图变化或学习器变化。

### 归因和廉价替代

层 s 内按主队列分配 kᵦₛ 个名额，固定这些名额的条件随机期望为 Wᵦ = Σₛ kᵦₛ Tᵦₛ / Nᵦₛ，空层贡献零。将主增量逐层拆为 Wᵦ − Uᵦ 的场景配置和 Aᵦ − Wᵦ 的层内选择。再将层细分到是否 p > 0，测量标记之后还剩多少增益。逐层给出人群大小、进入队列的次数、目标、命中和遗漏。

固定关注 weighted_flag，同时在 history、possible、absolute、weighted_flag、history_flag 五个廉价规则中按**合计命中数**与最强者比较。每次整块重抽后在这五个合计数上重新取最大值，不允许在各块分别挑赢家。并列诊断固定边界以上的入选者，对边界并列组内剩余名额取均匀抽取的精确期望。如主规则和简单标记几乎相同，应明确说明未证明精细计数值得额外计算。

## 封存、普查与费用

1. 保存计时摘要、种子和区块、代码与配置散列、解释器版本和排重摘要。完成全部 M 记录、主窗口排序、单独的长窗口与反向配对排序。为每块保存分数、完整顺序、并列区间、抽签和所有预算的入选集。
2. [全局封存](../tools/screen_seal.py)包含稀疏单流差和动作掩码、主预算名单、输入与完整决策摘要。所有队列必须能从这份公开证据重建。初次封存前如果已有正式 R 目录即拒绝操作。将封存作为独立提交保存，再开放正式 R。输出按块绑定登记、上游科学摘要和全局队列标识。计时与科学摘要分开。
3. [实际审计](../tools/screen_online.py)按 10% 名单为每种规则运行 Kᵦ 条 R 分支，到 128 个真实步后才评分。不同规则抽到相同位置时分别执行并计费。另在随机顺序中选首个候选 p = 0 的位置作哨兵，单独记账。其他预算按完整普查结果计算。
4. 普查独立重新生成每个位置的四格结果，连池外位置也保留以核对门槛。核对已付费审计的 RR 整数值、首次动作分歧、溢出字、重置和最终 Q 表。两次冷复算均覆盖全部主位置。[原学习器](../tools/screen_original.py)用原始训练器、双臂轨迹、前向整数质量与浮点评分复核。[扁平数组实现](../tools/screen_replica.py)另行还原行为字、缓存和轨迹。两条路径在各自运算后才同普查对照。
5. 分别报告生成或复建 M、MM/RM 更新和冻结评分、动作菜单、隔离进程和排序、各实际 R 及冻结评分、全量普查、两次复算和诊断。分项计时若是外层时间的组成部分，不再重复加总。每种规则需要的 R 条数相同，CPU 时间、进程开销和端到端用时仍可能不同。实际部署已有 M 时不必重做整个实验。普查、重复核验和哨兵成本不算进主预算。

### 计划内的失败边界

- 在诊断子集分别截到 16、64、128、256、512 步，每次从该窗口重新生成候选、p 和名额。另在 128 步只反转两侧最佳动作列表不同时 R 的利用次序，重新计数排序。再把原 M 与独立未来的 R 配对，后者使用保留的未来编号 12001，仍按原生 M 队列抽查。
- 对同一首次 M 写入也作独立未来的安慰剂比较。检查原 M 减独立 R 的差恰等于原 M 减独立 M 的差加上独立配对内部的 M 减 R。由此区分配对噪声和首次写入的变化。
- 对原生 p = 0 查是否真无分歧。单看 Fₘ 精确为零的位置，另报绝对值不超过 10⁻¹² 概率的结果。按训练种子、块、地图、时点分解，逐块删除检查极端个例的影响。删除仅作敏感性分析，不改主样本。
- 按绝对在线差选最大的命中和最大的遗漏。若没有遗漏则报告没有。另查最高分的误报、相同正分但标签相反的路径。相同时按块号、训练偏移、地图和时点的既定次序选择。实例解释机制，不参与拟合。
- 验证输入白名单、旧的第 0 步记录、遮盖和错位隐藏值、M 自回放、环形槽回绕、终局重置、同费、恢复和拒绝异源缓存。对两次在线复核要求集合与全部精确整数逐项一致，浮点评分与整数比最大绝对误差不超过 10⁻¹²。缺失、可见性越界、分母或配对出错时报告范围并停止推断。

## Registered audit design

**Question.** Given the factual M training record, how many additional large online discrepancies can be found per 100 paid R continuations? Both learners already paid for the original query. The study does not estimate the value of buying that query.

At the original C1 intervention, M writes the paid model answer. R would discard it and replay the source transition. Keep keys/1, the three fixed maps, clocks 1,500, 3,000 and 4,500, the original learner and the shared random streams. Observe 128 complete M steps. Before opening R, apply the same recorded updates to the two tables with separate TD targets. Freeze at ε = 0.02. The eligibility test is |MM − RM| < 0.01, including zero. The target in that pool is |MM − RR| ≥ 0.05. Both comparisons use unrounded integer numerators over 600 raised to the map horizon. The symmetric estimator needs a real R trajectory.

**Rule.** Independently reassign each pair of behavior ranks uniformly among pairs reproducing the observed M action. At every pre-action state count compatible pairs m and pairs c also reproducing the action under the other table. The first-split score p is 1 − ∏(c/m). Under the native pairing p = 0 implies D = Fₘ. A large p does not guarantee a large discrepancy. The ranker receives only permuted map, clock, integer M-column difference and unequal ordered menus with the observed action. Neither training identifiers nor uniform draws, exploration bits, first-event columns or online outcomes are admitted.

Multiply p by the fixed historical stratum weight (old misses + 1)/(old eligible positive scores + 16). Development on 021 and 022 favored this score over p alone in both transfer directions. A binary support flag times the same weights also found all historical targets at this budget. Retain that inexpensive benchmark, history alone, absolute gap, support alone, history times support, p alone and fixed lotteries for the entire pool and within matched allocations.

**Sampling.** Measured costs and file sizes from two disjoint pilot blocks determine the largest feasible tier. Lock 4,096 new training seeds 8420001–8424096 in 512 consecutive blocks of eight. Keep all nine positions per seed together. Select 64 diagnostic blocks by a precomputed hash ordering independent of results. No replacements or outcome-dependent extensions. Within a block of N eligible positions, allocate K = floor(N/10) seats to each method without replacement. Break ties by one predeclared anonymous shuffle. Save every score, rank, tie, lottery and selection across all settings and blocks before opening any prospective R. Run each selected continuation to completion, charging repeated selections separately. Independently census all positions and use two further cold implementations for verification.

**Primary endpoint.** If A discoveries occur among K audits and the block has T targets, uniform selection has exact mean KT/N, zero for an empty pool. Report 100 Σ(A − KT/N) / ΣK. Use the same independent blocks in every paired comparison. Generate 20,000 resamples of B whole blocks using CPython Random(29012027).randrange(B). Recompute each numerator and denominator within every resample. Report percentile limits by linear interpolation at 0.025 and 0.975 times one less than the valid count. A zero denominator leaves that statistic undefined. Report valid counts. No inferential claim without audits, targets and completed verification. Only a strictly positive lower primary bound supports higher discovery yield. A strictly negative upper bound supports lower yield. Otherwise the comparison is inconclusive.

**Diagnostics.** Decompose the difference using the conditional expected yield at the primary allocation across map and clock, then also condition on support. Compare to the strongest of the five fixed cheap rules by pooled hits, reselecting it within each bootstrap draw. Inspect cutoff ties, exact zeros, extreme cases, omitted targets, same-score disagreements, concentration and leave-one-block-out changes. Recompute at the stated budgets and horizons. At 128 steps, reverse only unequal greedy lists on R, then separately pair original M with an independent R future and an independent same-write placebo. All secondary comparisons are descriptive. The study concerns these fixed maps, learning dynamics and random coupling. Equal branch counts need not entail equal wall time. Report generation, offline screening, paid continuations, census and cold checks separately.
