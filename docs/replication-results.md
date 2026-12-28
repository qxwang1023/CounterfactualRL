# 固定后续经验，估计一次写入会差多少？

**平均误差低于 1 个百分点，个别位置却会漏掉几乎全部差异。** 在 512 颗新训练种子上，继续学习 128 个真实步后，在线差 D 与对称锁流估计 F 的平均绝对差为 **0.669 个百分点**。按整颗训练种子重采样的 95% 配对区间为 **[0.485, 0.868]**，上界低于事先确定的 1 点线。在线差异达到 5 点的 62 个位置中，35 个被 F 报为不到 1 点，其中 26 个位置两种单流都报零。

[English findings](#english-findings) · [离线对照](../report/replication.html) · [双语数值表](replication-tables.md) · [锁定方案](replication-protocol.md) · [复算指南](replication-reproduction.md)

## 问题和口径

模拟已经付费。M 把这次模拟的答案写进表，R 丢弃答案，回放同一条来源经验。每臂的真实步、模拟调用和更新次数相同。原 C1 的三张地图各在 1,500、3,000、4,500 个真实步时做一次独立分叉。后一个位置继承原训练前缀，避免把早先分叉的影响带入下一次比较。

每个首写入表都接受两套后续经验，按各自的当前表重算学习目标。字母的第一位表示首写入，第二位表示经验流。MM 和 RR 来自在线学习，MR 和 RM 通过交叉回放得到。各值都是在指定时距冻结策略、以 ε = 0.02 从地图入口出发的成功概率。

- 在线差 D = MM − RR。
- 固定 M 经验估计 Fₘ = MM − RM，固定 R 经验估计 Fᵣ = MR − RR。对称估计 F = (Fₘ + Fᵣ) / 2。
- E = D − F。先在每个位置取 |E|，再平均每颗种子的九个位置，最后对 512 颗种子等权平均。

|第 128 步，百分点|均值|95% 整种子配对区间|
|---|---:|---:|
|在线 D|−0.076|[−0.304, +0.151]|
|固定 M 流 Fₘ|+0.137|[−0.012, +0.294]|
|固定 R 流 Fᵣ|+0.064|[−0.088, +0.223]|
|对称 F|+0.100|[−0.034, +0.243]|
|有符号误差 E|−0.176|[−0.372, +0.014]|
|固定 M 流绝对误差|0.684|[0.487, 0.898]|
|固定 R 流绝对误差|0.663|[0.472, 0.869]|
|**对称绝对误差，唯一主指标**|**0.669**|**[0.485, 0.868]**|

有符号误差允许正负抵消，它的区间跨过零。两种单流的数值接近，不能仅凭两个均值的次序推荐其中一个。表中区间来自相同的 20,000 次整颗种子重采样，保留地图、位置和四格之间的依赖。只用最后一行作预定判断。精确整数分子和原始双精度概率给出的主结果一致。进一步检查[重抽数值精度](replication-precision.md)，条件经验分布的 97.5% 分位数在 [0.866589, 0.868816] 点之间。这个范围只反映固定样本下的数值核对。

## 平均数由哪些位置贡献

4,608 个位置中，4,156 个位置的误差分子严格为零。按 10⁻¹² 的概率容差，数值零共 4,185 个。**56 个位置的 |E| 至少为 5 点，合计贡献总绝对误差的 97.16%。** 这些位置分布在 54 颗种子上。贡献最高的是种子 7310333，占 4.34%。依次去掉任意一颗种子，均值落在 0.641 至 0.670 点。所有种子都保留在主分析中。

筛查时对 D 和 F 的绝对值分别使用 1 点门槛。在线达线的 96 个位置中，60 个被锁流漏报。在双方都达线的 36 个位置中，32 个同向、4 个反向。另有 10 个位置只有锁流达线。其余 4,502 个双方均未达线。这些分母回答不同的问题。|E| 达到 5 点的 56 个位置与 |D| 达到 5 点的 62 个位置也不能互换。

下面是补充的[条件比例区间](replication-screening.md)。每次有放回地重抽整颗训练种子，把命中数和符合条件的位置数分别相加再相除。分母也随抽样变化。所有四个比例各有 20,000 次有效抽取。最后一列只核对给定样本的经验重抽分布，给出精确分位数的分数形式。

|第 128 步，均按绝对值判定达线|位置|有分母的训练种子|比例|95% 整种子区间|经验分布两端|
|---|---:|---:|---:|---:|---:|
|在线达 1 点，锁流未达 1 点|60 / 96|89|62.50%|[52.56%, 72.34%]|52/99，60/83|
|在线达 5 点，锁流未达 1 点|35 / 62|59|56.45%|[43.75%, 68.85%]|7/16，49/71|
|在线达 5 点，两种单流均报数值零|26 / 62|59|41.94%|[29.23%, 54.93%]|19/65，11/20|
|双方均达 1 点但方向相反|4 / 36|34|11.11%|[2.44%, 22.86%]|1/41，5/22|

只有 34 颗种子贡献了双方都达线的位置，反向比例仍不精确。大在线差的漏报比例区间跨过一半。这里的 35 / 62 描述本次样本，不能断言漏报总会占多数。

九个地图与时点的组合中，56 个大误差集中在三个组合。短图第 1,500 步有 30 个，该组 512 个位置的平均 |E| 是 2.996 点。中图第 3,000 步和第 4,500 步分别有 8 个和 18 个，组内平均为 0.330 点和 2.647 点。长图在第 128 步没有观测到 5 点误差。主指标仍给九个组合相同权重。[分组表](replication-tables.md)列出了每组漏报与反向的分母。

## 最大反例 · 中图 7310502，干预步 4500

[在离线页追溯](../report/replication.html#zh/022/medium/7310502/4500/128)。该例按第 128 步的绝对误差事后选出。原经验在真实步 4259 插入缓存，本次抽中物理槽 162。来源状态位于 (1, 3)，未持钥匙，还剩 19 步。原动作向北，模拟替代动作向南。

写入模拟答案使向南的 Q 值降低，M 仍偏好向北。回放来源经验使向北的 Q 值降低，R 改为偏好向西。经过 18 步，两臂在同一状态准备决策。第 19 步，也就是真实步 4519，M 向北而 R 向西。这是第一次行为分歧。模型抽中的来源经验直到第 89 步才第一次不同。

|第 128 步冻结成功率|M 后续经验|R 后续经验|
|---|---:|---:|
|M 首写入|96.364485%|0.514726%|
|R 首写入|96.364485%|0.514726%|

固定任何一列，两个首写入表的成功率相同。两种单流估计都为零。取两格在线结果之差却有 **+95.850 点**。第 128 步冻结时，来源状态上的贪心动作在 M 记录列均为向南，在 R 记录列均为向北。这个时刻的冻结策略和第 19 步实际执行的动作要分开看。到第 512 步，在线差缩至 +0.502 点，两种单流仍为零。一次大误差不能推断该位置会长期保持大误差。

```sh
python tools/trace_replication.py --case medium/7310502/4500 --h 128
```

## 保留 021 的相反方向反例

旧样本有 64 颗训练种子，576 个位置。第 128 步 D 为 −0.535 点，F 为 +0.149 点。平均 |E| 为 1.010 点，95% 区间 [0.408, 1.720] 跨过 1 点线。12 个位置达到 5 点。[短图 610015，干预步 1500](../report/replication.html#zh/021/short/610015/1500/128) 的在线差为 −90.858 点，两种单流为零。在线差的绝对值至少为 1 点时，F 漏报 9 / 17。以 5 点为条件时漏报 6 / 13。整颗种子 610015 占旧总绝对误差的 23.49%。这些历史数据只作参照。两次研究采用相同的估计方法，两个样本均值的差异不能解读为算法改进。

## 原四个时距漏掉了什么

预选 256 颗训练种子的 2,304 个位置，逐一观察首笔写入后的第 0 至 512 个完整步。每个位置有 513 次读数，位置总数保持不变。检出要求至少看到一次 |E| 达到 5 点。这里研究的是**检查时距漏检大误差**。前文的**锁流漏报在线差异**发生在同一时刻，使用另一套定义。

218 个位置在窗口内至少一次达到 5 点。第 0、16、128、512 步四次检查共检出 **119 / 218，54.59%**。整颗种子配对重抽的 95% 区间为 [48.00%, 60.95%]。漏掉的 99 个位置中，20 个在第 16 步到第 128 步之间首次达线，79 个更晚。即使检出一个位置，也可能没看到它最大的误差。四点峰值比窗口峰值平均低 3.892 点，分母是全部 2,304 个位置。只看曾达线的 218 个位置，平均低 40.482 点。只看完全漏掉的 99 个位置，平均低 63.390 点。

**四次检查也会漏掉长时间和反复出现的误差。** 99 个漏检位置有 81 个出现了多个达线区段。每个漏检位置累计达线步数的中位数为 68，最长连续区段的中位数为 26 步。单看每次超线的持续时间，在全部 218 个位置共有 1,410 段，观察到的区段长度中位数为 15 步。四点只碰到其中 135 段。96 段在第 512 步仍然达线，属于右删失，已观测长度仅为下限。首段在窗口内已回落的有 213 个位置，仍持续的有 5 个。这和最后一段被截断的 96 个位置并不矛盾，回落后还会再越线。

### 两个漏检反例

- [中图 7310082，干预步 4500](../report/replication.html#zh/022/medium/7310082/4500/497) 是四次均漏检中绝对峰值最高的位置。行动在第 150 步首次不同。第 278 步首次达线，第 289 步首次回落。共 8 段、115 个达线步。下次决策状态在第 496 步重新相同，第 497 步的误差却达到 **+97.692 点**。四次检查最大只有 1.389 点。
- [短图 7310067，干预步 1500](../report/replication.html#zh/022/short/7310067/1500/482) 的峰值低估最多。第 482 步 |E| 为 97.404 点，四次检查最大仅 0.118 点，少看了 **97.286 点**。最后一个达线区段为 496 至 511 步，第 512 步刚好回落。

### 状态重合、误差回落与再次分歧

在 2,304 个位置中，845 个曾经采取不同动作，814 个在一次完整步后有不同的下一决策状态。后者有 785 个曾重新重合，29 个在窗口内没有观察到重合。重合只比较环境的下一决策状态，两边的缓存内容、Q 表和后续贪心动作仍可能不同。218 个曾达线的位置中有 134 个首次达线发生在第一次状态重合时或之后。18 个在达线后曾回到数值零，其中 15 个后来再次达线。不能把第一次重合作为提前停止核验的依据。

### 同样只看四次，换个时距呢

补充的[时距检查](replication-inspection.md)固定两端。把两个中间时距改成 171 和 341 步，能检出 148 个位置。与原方案共同发现 111 个，新增 37 个，也漏掉了原来能看到的 8 个。若对全部 130,305 种不同的内部时距组合等权平均，预期检出 138.83 个。每隔 16 步检查一次，共 33 个时距，可检出 209 个，仍有 9 个位置遗漏。这里是在同一批轨迹上比较观察方法，未选择最优时距，也没有多出独立样本。

在全部 512 颗训练种子中，第 512 步的平均绝对误差为 2.351 点，176 / 4,608 个位置达到 5 点。这个次要结果提醒我们，主结论只适用于预先规定的第 128 步，不能套用到任意时刻。

## 随机数如何配对

### 交换决定抽样长度的一侧

预选 64 颗种子，共 576 个位置。保持物理标签不变，让 R 决定每次拒绝抽样使用多少个共享随机字。576 个位置中有 89 个在 512 步内记录了不同的后续经验流。在第 128 步，平均 |E| 从 0.4458228 点变为 0.4458222 点，只有 2 个位置的 E 变化超过数值容差，未改变 5 点的分类。到第 512 步，68 个位置的 E 改变，4 个由线下转到线上，8 个由线上转到线下，两套在线差有 2 处都达到 1 点且方向相反。把同一种写入复制到两臂的 M/M、R/R 对照都通过了逐步零差检查。

### 同一首写入，改变后续随机数

取预选的 32 颗训练种子、288 个位置。每个位置保留首笔模拟及两种写入，重抽 8 对后续流。分叉后有随机性，所以一次具体配对的绝对差，和先在未来上取平均后剩余的差，回答的是不同问题。

|同一组位置的第 128 步|平均值，点|整种子 95% 区间，点|
|---|---:|---:|
|原耦合，逐对取绝对值|0.721|[0.330, 1.202]|
|同一位置先平均 8 个 E，再取绝对值|0.371|[0.175, 0.592]|
|仅在候选表不同时反向索引，逐对取绝对值|0.808|[0.381, 1.310]|
|异序减原耦合|+0.087|[−0.092, +0.315]|
|同一位置的两个不同未来编号，逐对取绝对值|7.080|[6.036, 8.090]|
|异编号减原耦合|+6.359|[+5.266, +7.439]|

原耦合与异序抽样的 2,304 对对照中，137 对的 E 发生变化，14 对只有一侧达到 5 点。两套抽样得到的在线差绝对值都至少为 1 点且方向相反的有 4 对。平均绝对误差差值的区间跨过零。每个位置只有八次重抽，先平均所得的数值仍有噪声。

再固定观测到的两列经验流，用 M 的第 i 个编号和 R 的第 j 个编号配对。每列都保持相同的权重，因此平均 E 始终为 −0.233 点。将编号错开后，分叉以后的共同随机性被打破，逐对取绝对值的均值从 0.721 点增至 7.080 点。每处可形成 56 个不同编号的组合，均共享这 8 对观测。区间仍然只重采样 32 颗训练种子。

作为补充，把每一列的 8 条流各用一次，允许每个位置自行配对。平均绝对误差可在 0.375 至 9.295 点间变化。达到 5 点的次数最少为 16，最多为 341，原配对为 29，分母都是 2,304。两项各自取极值。绝对误差均值可随配对变化的位置有 280 / 288 个，达线次数可变的位置有 74 / 288 个。[配对范围](replication-pairing.md)使用已观测的数值，不能外推到全部未来，也没有给出可直接用于训练的规则。

## 差异出现在后续经验的哪一部分

补充复核重建了 1,536 个地图单元的完整科学摘要。把两条续训记录中的真实经验和模拟经验分开，轮流固定一种、替换另一种，平均两种替换顺序。得到的两个**有符号**分项逐位置相加恰好等于 E。跨列拼接后的记录未必能由在线策略生成。见[计算方法](replication-diagnostics.md)和[逐位置数据](../config/replication-components.json)。

|第 128 步，百分点|位置数|平均绝对误差|真实经验分项的平均绝对值|模拟经验分项的平均绝对值|两项异号|
|---|---:|---:|---:|---:|---:|
|全部位置|4,608|0.669|0.656|0.056|48|
|误差至少 5 点|56|53.473|50.943|3.012|8|
|在线至少 5 点而锁流不足 1 点|35|61.518|57.788|3.833|6|

两个分项有时抵消，表中的绝对值不能直接相加。56 个大误差位置都在前 128 步发生了行动分歧。53 个位置的真实经验分项绝对值更大，15 个位置的两列后续模拟经验完全一致。44 个位置在这段时间里每步拒绝抽样消耗的随机字数都相同。因此，大误差也会出现在随机字消耗一致的时候。核对全窗口的 2,359,296 个配对步，R 共略过 1,930 个字，独立补取 1,963 个字。两臂每步的动作候选与抽样长度均按原规则核对。

再从冻结决策看，在上述 56 处中，只有 13 处贡献最大的状态恰好是首笔写入的来源状态。中图 7310502 的个例就在其中。该行对误差贡献 +95.848 点。这个分解描述了冻结时如何读出差异，不能据此删除某种经验或推断哪个训练更新应该取消。

## 采集与复核

计时用的两颗种子、演练用的一颗种子和两颗开发种子都未入组。先核对已有的 91 个训练编号、历史重抽范围和新实验的随机流标识，再用隔离计时决定固定档位。1,024 颗超出预算。512 颗档预计用时 25,629 秒，额度为 25,764 秒，预计原始记录为 33,659,532 字节。这个时间预测包含分析预留量。正式结果出现前，已锁定 7310001 至 7310512、指定子集顺序、主程序和方法。原登记文件可通过提交 `e8b8c4068af4520100b06ae2891760b93b2a04e9` 定位。

正式采集前用独立编号 7309903 演练过真实中断。在中图的第 1,500 步干预后继续 157 步，进程退出。此时已进行 1,657 次真实交互、同量模拟和 3,314 次更新。恢复时核验第一张完整图，再算两张未完成的图。三个单元的科学摘要与连续训练一致。

按[事前锁定的输入与顺序](../config/replication-lock.json)，对所有新种子的主轨迹做 73,728 次前向和同量反向概率比较。独立离散图从空表重训，与主轨迹的四格逐一对应。整数成功分子与浮点概率最大绝对差小于 10⁻¹⁵。每步检查等费、自回放与交叉回放。4,128 个预定地图单元全部齐备，无补种、插值或替换。主表的 18,432 行和检出率区间都另按原始明细复核。可按[复算指南](replication-reproduction.md)仅用公开材料核算，或独立复训后核对原始文件。

|本机运行|任务|完成单元数|单元内计时合计，秒|最长成功批，秒|
|---|---|---:|---:|---:|
|022|主轨迹、两条在线分支和交叉回放|1,536|3,589.70|32.66|
|023|独立图与整数成功分子|1,536|2,710.30|12.44|
|024|密集轨迹整图|768|3,194.80|92.01|
|024 分批|其中 10 张图额外分批的逐帧前向核验|30 批|997.15|86.41|
|025|换锚点与同写入对照|192|10,608.57|116.45|
|026|两种耦合的未来重抽|96|466.60|13.24|

这些计时受本机负载影响，只累计成功批次。另有两次中断。独立图任务在 328 份结果落盘后写入进度失败，恢复时逐件核对后沿用。密集轨迹首颗长图达到 150 秒保护线，未产生可用单元。保留先前完成的两张图，后续十张全帧图按干预位置拆分计算。合并前同时检查完整训练前缀、逐帧摘要、每个完整步和末表。30 批合计 123,000 个概率，整图核验另重复核对 480 个概率。这些重复计算不进入采样分母。

另拟的[三类终局补充核验](replication-forward.md)仅在两颗开发种子上计时。可用额度 255 秒，最小档预计 3,248 秒，按规则未启动正式采集。这里不报告卡死和超时对误差的贡献。原协议的四颗全帧前向核验均已完成。

## 适用范围

这里只回答 keys/1 三张固定地图、C1、指定训练位置、时距和随机配对下的问题。区间描述训练种子的变化。它不覆盖换地图、换算法或改变后续流配对带来的变化。两次估计都用同一版学习规则。旧研究个例的方向、新研究均值的高低、两种单流的排序均不足以说明算法改进。

逐位置评估首先要明确目标。若关心原配对下一次分叉的大小，可同时看平均绝对误差与漏报表。若关心多个未来的平均效应，应在每个位置重复独立抽取后续流，估计位置内均值和它的精度。单次锁流得零，仍可能漏掉后续行为分歧。若大差异漏报代价高，可把锁流为零的位置也纳入在线复核，保留随机抽查，避免只检查离线判为重要的位置。

没有训练门控网络，没有优化触发策略，也没有比较购买与放弃模拟。向后多查几个时距可以在同一窗口内发现遗漏，不能借此证明超出 512 步的影响。主判据只用于第 128 步的平均绝对误差。所有其他分组、检查策略、路径和个例均作诊断。

## English findings

The largest feasible registered tier had 512 new training seeds, numbered 7310001 through 7310512. The 1,024-seed tier exceeded the timing budget. A separate seed was used for an interruption at real step 1,657. The resumed run matched all three continuous map digests. See the [registered inputs](../config/replication-lock.json) and [design](replication-protocol.md).

**A small average gap can conceal a large missed effect.** At 128 more real steps, the mean absolute difference between online learning and the symmetric fixed-record estimate was **0.669 percentage points** across 512 fresh training seeds. The paired 95% interval was **[0.485, 0.868]**, below the prespecified 1-point line. A fixed-record screen reported less than 1 point in 35 of 62 positions with an absolute online effect of at least 5 points. In 26 of those 35, both single-record contrasts were numerically zero.

The simulator has already returned a paid answer. M writes it into Q. R discards it and replays the source experience. Both arms pay for the same number of real steps, simulated steps and updates. Each arm then generates its own online experience. A crossed replay applies those same observations to the other starting table and recalculates every target. The first letter indicates the initial write. The second indicates the subsequent record. Freeze the policy and evaluate exact start-state success with ε = 0.02.

The online contrast is D = MM − RR. The two fixed-record estimates are MM − RM and MR − RR. Their mean is F. For E = D − F, the primary statistic takes the absolute value separately at each position, averages the nine positions per seed and gives all training seeds equal weight. The signed difference averaged −0.176 points with a 95% interval of [−0.372, +0.014]. The interval includes zero. The intervals in the [tables](replication-tables.md) resample whole training seeds 20,000 times. Only the primary interval is judged against 1 point.

At 128 steps, 56 of 4,608 positions reached an absolute error of 5 points. These accounted for 97.16% of the total absolute error and occurred in 54 seeds. Removing any one seed gives a mean between 0.641 and 0.670 points. For a screen with a 1-point threshold, the online effect crossed the threshold at 96 positions. F missed 60 of them and reversed the sign at 4 of the 36 where both contrasts reached the threshold.

The [conditional rates](replication-screening.md) resample all nine positions of each seed together and recompute the denominator in every draw. The miss rate was 62.50% [52.56%, 72.34%] for online contrasts of at least 1 point and 56.45% [43.75%, 68.85%] for those reaching 5 points. Both fixed records were numerically zero for 41.94% [29.23%, 54.93%] of the latter group. Only 34 seeds contributed the 36 jointly detected positions. The opposite-sign rate of 11.11% [2.44%, 22.86%] has considerable uncertainty.

[The largest discrepancy](../report/replication.html#en/022/medium/7310502/4500/128) occurred on the medium map with seed 7310502 and the intervention at step 4500. The first differing action came 19 steps later. At the 128-step check both writes scored 96.364485% with M's record and 0.514726% with R's. Each fixed-record estimate was zero. The online gap was +95.850 points. By step 512 it was +0.502 points. This case was selected after seeing the results.

The earlier 64 seeds remain separate. Their 128-step estimate was 1.010 points [0.408, 1.720]. There were 12 large errors among 576 positions. [The earlier short-map case](../report/replication.html#en/021/short/610015/1500/128) had an online effect of −90.858 points and two zero fixed-record contrasts. Its entire training seed accounted for 23.49% of the earlier absolute error. The learning rule is unchanged across cohorts.

### Observations between the four checks

The outcome-blind subset contains 256 seeds and 2,304 positions. Of the 218 positions with an absolute error reaching 5 points at any complete step from 0 to 512, **119 were detected** at 0, 16, 128 or 512. The capture rate was 54.59% [48.00%, 60.95%]. The 99 misses included 81 recurring cases and a median of 68 high-error steps. Across all 218 positions, the four checks touched only 135 of 1,410 distinct spells. The median observed spell length was 15 steps. The final 96 spells still active at step 512 were right-censored. Peak loss averaged 3.892 points across all 2,304 positions and 63.390 points across the 99 misses.

In [the largest missed peak](../report/replication.html#en/022/medium/7310082/4500/497), the next decision states first rejoined at step 496. The gap then reached 97.692 points at step 497. The four checks saw at most 1.389 points. The [greatest peak loss](../report/replication.html#en/022/short/7310067/1500/482) was a separate case, with a loss of 97.286 points. At the same four-check cost, the near-even schedule caught 148 of 218 positions. It found 37 new cases and missed 8 previously detected ones. A 16-step grid caught 209 of 218. These are descriptive checks of the same trajectories.

### What changed in the subsequent records

An [additional reconstruction](replication-diagnostics.md) matched all 1,536 main map digests. Exchanging real and simulated experience separately gives two signed components that sum to E. Their mean absolute sizes were 0.656 and 0.056 points, respectively. The components had opposite signs in 48 positions. The crossed records can be impossible to obtain online.

All 56 large gaps followed an action split. In 53 of them, the real-experience component was larger in absolute value. In 15, the subsequent simulated records were identical. In 44, rejection sampling used equal numbers of random words at every step through 128. A separate decomposition over the final frozen decisions found that the initial source state had the largest absolute contribution in 13 of 56 cases, including the highlighted medium-map example. These identities do not measure the effect of removing a training update.

### Scope and sensitivity

Switching the native sampling stream from M to R on 64 seeds scarcely changed the 128-step mean. The signed error changed beyond numerical tolerance at 2 of 576 positions at 128 steps and 68 at 512. In a separate test, eight matched futures per position on 32 seeds gave a mean absolute error of 0.721 points. Reversing the order of unequal candidate lists gave 0.808 points. The paired difference was +0.087 [−0.092, +0.315]. Pairing different future identifiers within a position instead gave 7.080 points. Re-pairing the observed columns can change absolute errors without changing their signed average. The future draws reuse the training seeds and do not increase the independent sample size.

The primary result concerns one horizon, one coupling, the C1 learner and the three keys/1 maps. The 512-step mean across the same 512 training seeds was 2.351 points. There was no gate training, cost-benefit comparison or attempt to generalize to other maps. All 4,128 planned map units were recovered, including 328 files checked after a progress-write interruption. After one time limit, ten exhaustive maps used separate intervention batches with identical numerical checks. See the [reproduction guide](replication-reproduction.md) for the public and full local checks.

The separate [terminal breakdown](replication-forward.md) stopped after timing two development seeds. The smallest tier would have taken about 3,248 seconds against a 255-second allowance. No full-sample jam or timeout breakdown was collected. The original exhaustive forward checks on four training seeds were completed.
