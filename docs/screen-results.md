# 固定抽查次数，能找回多少漏报？

[English](#findings) · [离线审计页](../report/screen.html) · [完整数值表](screen-tables.md) · [逐例遗漏清单](screen-omissions.md) · [事前协议](screen-protocol.md) · [公开复算](screen-reproduction.md)

**每百次审计比同块均匀随机多查到 9.81 个真漏报，整块配对重抽的 95% 区间为 [8.91, 10.70]。** 主规则查到 390 个，最强廉价规则查到 392 个。按场景分配名额、判断动作是否可能分开，已经解释了几乎全部增量。现有证据不足以推荐为这个预算额外精算每一步的条件概率。

![固定抽查预算下的发现数与廉价对照](../report/screen.svg)

## 先排队，再运行另一条分支

同一颗训练种子在三张地图各取三处写入。首笔查询已经付费。M 写入模拟回答，R 丢弃回答，回放同一来源的真实经验。两臂都在 128 个后续真实步后冻结，从地图起点以 ε = 0.02 精确计算成功率。

- **筛查时**已有 M 的 128 步记录。沿这条记录更新两张表，得到单流差 Fₘ = MM − RM。只有 |Fₘ| 严格小于 1 个百分点的位置进入候选池，包括零。
- **核验时**让 R 自行选动作、收集经验并更新，得到在线差 D = MM − RR。池内 |D| 至少 5 个百分点才计为真漏报。正负两个方向都计入。显示可以舍入，阈值用整数交叉相乘。
- **排队时**每个位置的输入截止于自己的第 128 步。等一个块的 8 颗训练种子、72 个位置都交齐后再分配名额。这种批量审计有等待时间。遇到一个位置就必须立刻决定的场景还需要另做研究。

[022 的对称估计](replication-results.md)在 4,608 个位置上的平均绝对误差为 0.669 点，62 个大差异中漏报 35 个。它已经用到 R 的在线记录。换成只看 M，旧样本有 4,569 个候选，38 个真漏报来自 37 颗种子，其中 33 个 Fₘ 恰为零。021、022 仅用于[开发](../config/screen-development.json)，没有并入本次估计。

## 用了多少名额

4,096 颗新种子共 36,864 个位置，在线差绝对值达 5 点的有 510 个。36,608 个候选里有 **406** 个目标，正向 204 个，负向 202 个。每块按池的 10% 向下取整，501 块各查 7 次，11 块各查 6 次，合计覆盖候选的 9.76%。不同规则抽到同一个位置也要各自运行一次 R。

|选择方式|3,573 次查到的目标|解释|
|---|---:|---|
|主规则，分歧概率 × 历史权重|390|每百次 10.915 个，覆盖 96.06%，还漏 16 个|
|同块均匀随机|39.641|精确期望，每百次 1.109 个。一次固定抽签查到 38 个|
|只按地图和时点的历史漏报率|167|只用场景|
|只看动作是否可能分歧|257|无需连乘|
|只按条件分歧概率|304|不使用历史权重|
|只按单流差的绝对值|63|Fₘ 精确为零的 32,734 处中仍有 344 个目标|
|分歧标记 × 相同的历史权重|391|保留平滑权重，只看分歧是否可能|
|分歧标记 × 同层历史漏报率|392|五种预定廉价比较中命中数最多|

唯一主比较用每块的名额乘以该块目标比例，合计期望为 23,304,061 / 587,880 个。把主规则实际命中数减去该期望，除以 3,573，再乘 100。20,000 次重抽每次抽取 512 个整块，重算分子、分母和各规则合计。主区间下端大于零。重抽反映这一训练过程的块间波动，固定了地图、学习器、历史权重和抽签设计。

五条廉价规则在每次重抽中重新比较合计命中数。主规则相对其中最高值，每百次差 **−0.056**，描述性区间 [−0.252, 0.112]。相对相同权重的分歧标记，差为 −0.028，区间 [−0.196, 0.140]。两个区间都包含零，不能据此断言两种算法等效。

相近的总数掩盖了[具体查到谁的差异](screen-omissions.md)。把分歧概率换成标记、保留相同权重，要换掉 158 个名额。两条队列共同查到 385 个目标，主规则独有 5 个，标记独有 6 个。若再改用历史漏报率，和主规则相比要换掉 1,032 个名额，共同查到 386 个，主规则独有 4 个，历史率乘标记独有 6 个。两次比较各有 10 个目标双方都漏掉。

## 从场景到个例

给每块每层保留主规则原本分配的名额，只在层内均匀抽取。从粗到细增加条件，就能把主增量分成三项。每行都用同一个 3,573 作分母。

|保留的信息|发现数或精确期望|相对上一行每百次增加|
|---|---:|---:|
|只保留每块名额|39.641|—|
|再保留地图和时点|122.946|2.332|
|再保留动作能否分开的标记|388.483|7.432|
|使用主队列实际次序|390|0.042|

固定场景名额仍能从层内选择多找到 7.474 个，区间 [6.791, 8.165]。再固定分歧标记后只剩 0.042 个，区间 [−0.055, 0.144]。这是对已选名额的算术分解，改变条件顺序可能改变各项大小。

固定主队列的场景名额后，按事前封存的签号在各层内抽查，实际查到 140 个。再固定分歧标记，实际查到 390 个。两组都各自运行了 3,573 条完整 R 分支。上表给出的是所有合规抽签的精确期望，因此不受这一次抽签运气影响。

目标有明显的场景集中。短图 1,500 步有 188 个，查到 186 个。中图 3,000 步有 101 个，查到 90 个。中图 4,500 步的 114 个全部查到。中图 1,500 步出现了旧样本未见的 3 个目标，主队列全漏。长图三层共占用 903 个名额，这批没有真例。

目标分布在 394 颗种子、285 个块中，每块最多 4 个。目标最多的五块合计只占 3.94%。逐块各删一次，每百次额外发现数仍在 9.749 至 9.830 之间。删除只用于诊断，主估计保留全部块，包括 227 个无目标块。

**并列会改变个别规则的名次。** 主规则在 36 块遇到跨越入选线的并列，改变同分顺序时这些块的主命中数都不变。“标记 × 历史漏报率”在封存名单上查到 392 个。固定这批样本，重新均匀打破边界并列，它的期望为 389.896 个。主规则与它的平均差仅 0.104 个目标。详见[共用抽签的探索](screen-ties.md)和[精确分布](../config/screen-ties.json)。它只改变并列次序，与重抽训练块回答的问题不同。

### 同一场景里，精确的分数能帮多少忙

[事后核对](screen-resolution.md)把名额限制和分数次序分开。假设已知所有标签，只保留各块的名额，406 个目标都放得下。再保留每块分给各地图和时点的名额，最多能找到 **397** 个。中图 1,500 步少 3 个名额，3,000 步少 6 个。名额不能跨块调剂。再按动作有无分歧可能固定名额，上限仍为 397 个。因此 16 个遗漏中，至少 9 个需要调整场景名额才能挽回。即使场景内排序完美，最多也只能多找 7 个。

只在同一块、同一场景、p > 0 的候选里，取一个真例和一个非真例，共有 509 对。真例的分歧概率在 320 对里更高（62.87%），另 189 对更低。406 个真例中只有 308 个在组内找得到对手。若比较的是动作实际分开与否，分开一方的 p 在 361 对中有 273 对更高（75.62%）。只看已经分开的记录，真例在 482 对中有 300 对更高（62.24%）。这些配对可以共用同一个位置，不能当作独立试验。许多次序变化都不跨过抽查线，按对的胜率无法直接换算成额外发现数。

## 从入选或落选追到动作

打开解压后的离线页。每个链接默认隐藏结果。先看名次、同分范围和本块名额，再点“揭示线上真值”，到案例区点击首次动作分歧。文件本身含有结果。真正的盲排由独立进程和事前封存保证。

|个例|M 侧可见的决定|揭示后看到的路径|
|---|---|---|
|[查到 162/27](../report/screen.html#b=162&rule=weighted&k=10&s=27&lang=zh)|短图 1,500 步，Fₘ = 0，约 95.52% 的分歧概率，第 2 名，7 席|第 44 步在 (1,3) 分别向南和等待。最终 MM 为 0.995%，RR 为 98.730%，D = −97.735 点|
|[漏掉 263/31](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=zh)|中图 3,000 步，Fₘ = 0，分歧概率约 94.15%，第 9 名，7 席|第 69 步在 (0,3) 分别等待和向东。最终 MM 为 88.236%，RR 为 1.300%，D = +86.936 点|
|[高分误报 233/59](../report/screen.html#b=233&rule=weighted&k=10&s=59&lang=zh)|中图 4,500 步，分歧概率超过 99.99%，第 1 名|第 32 步即分开，96 笔后续真实经验有差异，D 只有 −0.023 点|

- [6/0](../report/screen.html#b=6&rule=weighted&k=10&s=0&lang=zh) 和 [431/27](../report/screen.html#b=431&rule=weighted&k=10&s=27&lang=zh) 的分数完全相同，都在第 48 步分开，D 分别为 +93.718 和 −0.002 点。动作分歧本身不决定最终成功率。
- [405/67](../report/screen.html#b=405&rule=weighted&k=10&s=67&lang=zh) 与 [30/40](../report/screen.html#b=30&rule=weighted&k=10&s=40&lang=zh) 同分且都是真例，各自所在块有 7 席。前者第 7 名，后者第 8 名。两者分属不同块，各自都没有同分对手，差异来自竞争者。
- 这些案例按[事前准则](screen-cases.md)选取。完整的[逐步证据](../config/screen-examples.json)给出了两臂的写入、每一步的动作与冻结评分。极端个例不能代表一般频率。

### 同样的分数，为什么出现不同结果

在 6/0 和 431/27 上，精确的动作分歧概率都约为 95.52%。保持 M 的每个动作、槽位、提议字和溢出流不变，独立重抽能够产生这些动作的行为随机数。两例在 4,096 次重抽中都频繁分开，但最终差达到 5 点的比例分别为 **87.84% 和 0.98%**。即使已经知道两张表很可能在第 48 步选出不同动作，仍要看后续经历是否改变起点成功率。

|案例|精确分歧概率 p|发生分歧次数|差达 5 点次数|达标比例|Wilson 95% 区间|
|---|---:|---:|---:|---:|---:|
|6/0|95.52%|3,948|3,598|87.84%|86.81%–88.81%|
|431/27|95.52%|3,913|40|0.98%|0.72%–1.33%|
|162/27|95.52%|3,918|2,020|49.32%|47.79%–50.85%|
|263/31|94.15%|3,846|3,843|93.82%|93.04%–94.52%|
|233/59|&gt;99.99%|4,096|94|2.29%|1.88%–2.80%|
|405/67|94.07%|3,860|3,615|88.26%|87.23%–89.21%|
|30/40|94.07%|3,857|2,769|67.60%|66.15%–69.02%|
|0/35|0|0|0|0.00%|0.00%–0.09%|

[逐例重抽](../config/screen-conditional.json)各有 4,096 次完整 R，合计另付 32,768 次。Wilson 区间只描述给定记录的蒙特卡罗精度。零分哨兵 0/35 在原生配对下还能由计数直接证明不可能出现大差。案例按原结果挑选，表中比例不能外推到其他位置，也不计入正式发现数。

**如果只替换一步呢？** 固定其余 127 对行为随机数，逐步[穷举单步替换](screen-witness.md)。在遗漏 263/31 上，只有第 69 步能改变达标与否。令 R 也选等待，D 就从 +86.936 点降到零。等概率选一步再抽一对相容随机数，改变标签的精确概率约为 0.0457%。对照命中 162/27，有 9 步能改变标签，概率约 0.675%。在 431/27 上，单独换任何一步都无法把差距推到 5 点，但同时重抽全窗口时有 40 次达到。原训练器和独立实现各运行了 1,447 条完整 R 路径来核对[枚举结果](../config/screen-witness.json)。

## 零分、时距与配对边界

[条件计数](screen-counts.md)固定可见的 M 动作，在与这些动作相容的随机数对中逐步均匀重抽。p 是两张表至少一次选择不同动作的概率。原生配对下，p = 0 保证在线差等于单流差。池内 31,041 个零分位置均未分开，全池普查也未见其中有目标。每块额外抽查一个零分位置，512 次均与普查一致。Fₘ = 0 只表示冻结评分相等，仍然可以分开。两种零有不同的解释。

- **预算**。每块只抽 2% 时，512 次查到 93 个。抽 5% 时，1,536 次查到 250 个。抽 15% 时，5,120 次查到 405 个。抽 20% 时，7,157 次覆盖本样本全部 406 个目标。除 10% 外都是用封存的次序和普查真值计算的敏感性分析。没有审计名额时每百次的量未定义。
- **时距**。从主样本预先指定的 64 块上，每个时距都重算候选、风险和预算。16、64、128、256、512 步分别查到 10/10、31/31、53/56、62/72 和 90/146 个。窗口越长，本样本中查到的个数越多，但到 512 步只覆盖 61.64%。这些位置在多个窗口重复出现。
- **反转**。在相同子集、128 步处，原生队列查到 53/56 个，反转规则查到 51/55 个。两种目标集合只共有 42 个位置。登记文本对首次分开后的探索和模拟提议有两种读法，已在正式采集前[另行澄清](screen-coupling.md)。
- **独立未来**。保留原 M，给 R 独立的未来随机流，出现 601 个目标，其中原生 p = 0 的有 465 个。把 R 换成同样写入模拟答案、只更换未来随机流的 M，也出现了 600 个。原队列分别查到 133 和 131 个。只换未来就足以产生大量大差异，这时不能把差异全部归因于首次写入。

### 分开以后的随机数会改变哪一个是真例

两种反转共用同一份 445 席名单，首次动作分歧的时点逐处相同。不同之处出现在分开以后。若两侧有序列表不同，原有实现还会反转 R 的探索次序和模拟提议次序。只反转利用次序时，4,569 个候选中有 414 处的后续经验改变，249 处的最终在线差改变。这里的候选数恰好与 022 相同，样本来自新一轮预定的 64 个块。

|反转范围|目标|查到|遗漏|每百次比同块均匀随机多查到|
|---|---:|---:|---:|---:|
|不同的利用、探索和模拟候选列表|55|51|4|10.256|
|只有不同的利用列表|60|56|4|11.272|

两种反转只共享 44 个目标。改成仅利用反转，11 处不再达线，16 处新达线，全部位于同一份已选名单中。变化最大的是 162/27。前一种反转下 D 为 +0.479 点，后一种为 −97.735 点，相差 98.213 点。这个例子在原生配对下也达到 −97.735 点。[配对证据](../config/screen-pairs.json)说明，即使入选名单和首次分开时点都相同，如何配对后续随机数仍可改变标签。

## 时间账单

主比较固定 R 分支次数。以下是本机实测的部分计时，含重叠项。不同阶段受机器负载影响，不能把分项直接相加当成部署用时。

|范围|秒|含义|
|---|---:|---|
|生成主样本 M|1,664.78|已有 M 记录时可以省去这一步|
|投影 M 带|4.72|裁到观测时点，去除不允许的字段|
|沿 M 回放与冻结评分|198.99|其中 MM 77.14，RM 71.22，比较动作菜单 28.52|
|主规则的精算和排序|0.539|同权重的分歧标记和排序用 0.304 秒|
|整个隔离排队环节|55.88|含多条规则、进程启动、传输和主排序|
|重建审计起点|1,397.37|本机为全部队列重建 10,247 份地图训练记录，有可复用快照时成本会不同|
|实际审计|22.59|主规则的 3,573 条完整 R。随机对照用 22.75 秒，历史漏报率乘标记用 20.91 秒|
|全量普查|3,015.98|全部 36,864 处，包括池外|
|两套冷复算|19,962.94 与 2,579.81|分别使用原学习器与扁平数组实现，按成功批次计一次|

每条规则都按 3,573 处付费，每处丢弃模拟回答并回放来源经验。随后各自续跑 457,344 个真实步，使用同样多的模拟查询，完成 914,688 次更新。十条队列加 512 个零分哨兵共跑 36,242 条分支。各队列选中的时点分布不同，若每次都要从训练起点重建前缀，所需工作量也会不同。

用实测随机分支平均 6.368 毫秒作共同单价。假定双方都有 M、都要产生相同的候选池，把 29.06 秒的菜单比较、概率和排序时间全部给随机方补查，它可再抽 4,563 处，期望共查到 90.24 个。若连其他规则、传输和进程开销也给它，总共 84.40 秒可补 13,252 处，期望 186.61 个。在这个[计价模型](screen-time.md)中，随机方期望追平需要多抽 31,593 处。这两种情景共用同一份普查，未经额外计时竞赛。

[批次账单](../config/screen-costs.json)覆盖九阶段、4,800 份有效回执。原学习器重建遇到两次 150 秒保护。三次尝试总计 21,166.31 秒，包含未完成的尝试、初始化和重复核验。只保留每个成功单元一次。发生中断的两个八种子块均从头连续重训过，[科学摘要吻合](../config/screen-continuity.json)。

反转复核的费用另计。第 68、70、72 批触发时间保护。前 71 个成功批次保持原样。独立重放第 68 批确认一致后，在[补充执行方案](../config/screen-memo-plan.json)中固定了后 185 批的评分复用条件。159,840 次浮点评分中有 123,797 次输入完全相同而复用结果。每次训练和整数评分仍独立计算。第 72 批又以不复用的原始方式重训，完整轨迹摘要和科学摘要均相同。[256 批账单](../config/screen-memo.json)合计有效用时 19,664.09 秒，四次采集进程总计 20,336.68 秒，包含超时和恢复核对。

### 二元标记可以省下多少次菜单比较

看到结果后，我们用[封存的 M 记录](../config/screen-queues.json)做了一次[工作量核对](../tools/check_screen_work.py)。计算分歧概率要在每个位置比较 128 对最佳动作列表。一旦发现某一步的相容随机数中存在让动作分开的取值，二元标记就已确定。若该层历史漏报率恰为零，乘积也已确定，连第一对都可以略过。平滑权重处处为正，无法跳过整层。

回放时就开始比较菜单，完成冻结评分后才能判断位置是否入池，所以 36,864 处全计。原先共比较 4,718,592 对，其中 8,972 对列表不同。使用相同权重乘标记可降到 4,307,654 对，省 8.71%。使用历史漏报率乘标记可降到 1,381,245 对，省 70.73%，其中六个历史零漏报层的 24,576 处全部跳过菜单检查。两种做法都逐块复现了各自的封存分数和完整名次。两张表仍须更新到窗口末尾，并做精确冻结评分。省去的比较次数不能按比例折算成总用时。

### 同一批记录上实测能省多少时间

我们在看到主结果后另行[固定计时方案](../config/screen-work-plan.json)。四种规则在同样的 64 个诊断块上各跑一次，每条规则在每个执行次序上各出现 16 次。[逐块计时](../config/screen-menus.json)包括复制表、首笔写入、两表回放、菜单检查、冻结评分、判定入池和排序。每条队列都和封存次序一致。

|规则|墙钟合计（秒）|进程 CPU 合计（秒）|每块节省墙钟的中位数（毫秒）|快于主规则的块数|
|---|---:|---:|---:|---:|
|主规则|82.002|26.172|—|—|
|同权重乘标记|74.575|24.625|31.565|35 / 64|
|历史漏报率乘标记|62.013|22.406|164.557|50 / 64|
|只用历史漏报率|62.307|21.109|145.037|52 / 64|

节省量按同一块的主规则用时减去对照用时。计时从内存中的可见记录开始，排除 M 生成与投影、抽签、校验、进程启动、序列化和所有在线 R 分支。共享处理器上的墙钟受其他负载影响。即使只用历史率也要回放和评分才能确定候选池，其墙钟总和与历史率乘标记相近。

## 可以查证的边界

[登记](../config/screen-lock.json)、[全部队列](../config/screen-queues.json)与[读者页初始数据](../config/screen-reader-lock.json)分别在提交 `36a4e31`、`fce735e`、`88c4875` 留下记录。排序进程只接受匿名列、公开条件与预先独立抽签。即使旧记录标作第 0 步，首个分歧字段也可能来自未来。

在测试控制器侧把实际未来结果放回待投影的记录，其中 5,425 个第 0 步字段带有未来首次动作分歧。512 块各做遮盖、错位和禁读测试，共 1,536 个独立进程。输入和决定都与 R 开始前的封存结果相同。用 `python tools/check_screen_mask.py --all` 可从头重建这项核验，结果摘要为 `5fe24b75b6ec5b032216f8a436b4ef03601a02456cf3f4248dc0b7cadb11ca8a`。

真值普查与两次重建覆盖相同位置，整数逐项相符，原学习器浮点评分与精确比值的最大绝对差为 9.99 × 10⁻¹⁶。结果限于 keys/1 三张固定地图、C1、这项已付费干预和给定的配对方式。它无法回答是否值得购买一次模拟。

## Findings

**The screen found 9.81 additional missed effects per 100 audits relative to uniform sampling within blocks.** The paired 95% block interval was [8.91, 10.70]. With 3,573 audits it found 390 of 406 targets. A cheaper rule found 392. The evidence supports screening relative to uniform sampling and leaves the value of fine probability ranking uncertain.

![Discoveries at each audit budget with the uniform and weighted flag benchmarks](../report/screen.en.svg)

### What could be seen

One simulation was already paid for. M used its answer and R replayed the source experience. Each position contributed a first-write snapshot and the next 128 real steps on M. Replaying these observations with the two different writes yields Fₘ = MM − RM. We kept positions with |Fₘ| strictly below one percentage point, including zero. Each block waited for all nine windows of each of its eight seeds. This batch design assumes that an immediate decision at the first position is unnecessary.

Only after all orders were sealed did R choose its own actions and continue learning. The online gap D = MM − RR was a target in the pool if its magnitude reached five points. Frozen success from the start used ε = 0.02 and integer comparisons before rounding. The [older symmetric estimate](replication-results.md) used an online R record. It missed 35 of 62 large effects at a mean absolute error of 0.669 points. The M-only definition gave 4,569 candidates and 38 targets on 37 older seeds, with 33 estimates exactly zero. The 021 and 022 seeds served only for development.

[Registration](../config/screen-lock.json), [queues](../config/screen-queues.json) and the [initial reader packet](../config/screen-reader-lock.json) were committed in that order. Each isolated ranking process saw only the permitted anonymous projection and independent lotteries. The historical lag-zero records could contain future first-action fields. In 1,536 isolated process checks, removing hidden outcomes, rotating them and forbidding access all reproduced the original inputs and decisions. The challenge included 5,425 nonempty future fields even at lag zero. The full command and comparison digest appear just above this section.

### What the budget bought

The 4,096 new seeds contributed 36,864 positions, of which 510 had a large online effect. Inside the pool of 36,608, there were 204 positive and 202 negative targets. Rounding 10% down in each block gave seven seats in 501 blocks and six in eleven blocks, or 9.76% of candidates overall. Each of ten rules received a separate run of every selected branch, including overlaps.

Uniform sampling would find 39.641 targets in expectation, or 1.109 per 100 audits. The single fixed draw found 38. The main rule found 10.915 per 100, covering 96.06% and leaving 16 omissions. The primary estimate sums actual hits minus the exact uniform mean within each block, then divides by total seats and multiplies by 100. All 20,000 paired draws resampled 512 complete blocks, recomputing every denominator. The result concerns variation across training blocks with these maps, learner, historical coefficients and lottery design held fixed.

|What was retained for each comparison|Finds or expected finds|Increment per 100 audits|
|---|---:|---:|
|The number of seats per block|39.641|—|
|Also the map and real step of each seat|122.946|2.332|
|Also whether actions could differ|388.483|7.432|
|The actual primary ranking|390|0.042|

For the last step the descriptive interval was [−0.055, 0.144]. The decomposition depends on the ordering of the conditions. Using the gap magnitude alone found 63 targets, history alone 167, possible disagreement alone 257 and its probability alone 304. A binary flag times the same weights found 391. A flag times the unsmoothed historical rate found 392. Against the best of five inexpensive rules, reselected by total hits in each draw, the difference was −0.056 per 100 [−0.252, 0.112]. This interval does not establish equivalence.

The [omission list](screen-omissions.md) shows how similar totals can hide different decisions. Replacing the probability with a flag under the same weights exchanged 158 seats. The two queues shared 385 discoveries, with five unique to the primary rule and six to the flag. The historical-rate flag exchanged 1,032 seats relative to the primary rule. They shared 386 discoveries, with four unique to the primary rule and six to the historical-rate flag. In each comparison both methods missed ten targets.

Holding the primary seat allocation by map and clock fixed, the sealed within-stratum lottery found 140 targets. Matching the split flag as well gave 390. Both realized lotteries ran all 3,573 R branches separately. The decomposition uses their exact expectations over valid draws, so a single realization cannot drive it.

The 36 partial cutoff ties of the primary rule cannot change its 390 discoveries on this sample. When we average over shared tie permutations, the historical-rate flag has an expectation of 389.896. The [tie analysis](screen-ties.md) holds these labels fixed and varies only the order within ties. It is separate from resampling training blocks.

The short map at step 1,500 contributed 188 targets and 186 hits. The medium map at steps 3,000 and 4,500 contributed 101 and 114 targets, with 90 and 114 hits. Earlier medium-map training produced three targets in a stratum with no historical targets. The main rule missed all three. The long map used 903 seats and produced no targets in this sample. Overall, 394 seeds across 285 blocks contributed targets. The five largest blocks accounted for 3.94%. Leaving out any one block gave 9.749 to 9.830 additional finds per 100. All 512 blocks, including the 227 with no targets, remained in the primary estimate.

### How much can ordering within a scene achieve?

A [post-hoc check](screen-resolution.md) separates the limits of the seat allocation from the ordering of cases. Given perfect knowledge of outcomes, all 406 targets could fit within the block budgets. Holding the original seat count for each map and clock within each block lowers that ceiling to **397**. The medium map accounts for the shortfall of three at step 1,500 and six at step 3,000. Seats cannot move between blocks. Preserving the split flag as well leaves the ceiling at 397. At least nine of the 16 misses would require reallocating seats across scenes. Perfect ranking within scenes could recover at most seven.

Among candidates with p > 0, compare a target and a non-target in the same block, map and step. The target had higher p in 320 of 509 pairs (62.87%) and lower p in 189. Only 308 of the 406 targets had a comparison partner. When comparing an actual action split with no split, the split had higher p in 273 of 361 pairs (75.62%). Among actual splits alone, the target had higher p in 300 of 482 pairs (62.24%). Pairs may share a position and are dependent. A rank change can leave both positions on the same side of the cutoff, so these fractions do not quantify additional discoveries.

### Inspect the successes and failures

Open a local copy of a link, read its rank and budget, then choose **Reveal online outcomes**. The HTML contains the outcomes so that the examples work offline. The experiment used a separate sealed decision process. The [example rules](screen-cases.md) favor informative extremes. These examples cannot estimate prevalence.

|Position|Before reveal|After reveal|
|---|---|---|
|[Found 162/27](../report/screen.html#b=162&rule=weighted&k=10&s=27&lang=en)|Short map, step 1,500. Fₘ = 0. Split probability 95.52%. Rank 2 for seven seats.|At lag 44, M went south and R waited at (1,3). Final success was 0.995% versus 98.730%. D = −97.735 points.|
|[Missed 263/31](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=en)|Medium map, step 3,000. Fₘ = 0. Split probability 94.15%. Rank 9 for seven seats.|At lag 69, M waited and R went east at (0,3). Final success was 88.236% versus 1.300%. D = +86.936 points.|
|[False positive 233/59](../report/screen.html#b=233&rule=weighted&k=10&s=59&lang=en)|Medium map, step 4,500. The split probability exceeded 99.99%. Rank 1.|A split at lag 32 led to 96 different real transitions. D was only −0.023 points.|

- [6/0](../report/screen.html#b=6&rule=weighted&k=10&s=0&lang=en) and [431/27](../report/screen.html#b=431&rule=weighted&k=10&s=27&lang=en) had exactly the same score and both split at lag 48. Their online gaps were +93.718 and −0.002 points.
- [405/67](../report/screen.html#b=405&rule=weighted&k=10&s=67&lang=en) and [30/40](../report/screen.html#b=30&rule=weighted&k=10&s=40&lang=en) also scored identically. Both were targets. Different competitors placed one seventh and the other eighth in separate seven-seat blocks. Neither position faced a tie within its own block.

### Why the same score can lead to different outcomes

The exact split probability is the same for 6/0 and 431/27, about 95.52%. Keep M's actions, replay slots, proposal words and overflow stream fixed. Redraw only the behavior ranks compatible with each recorded action. In both cases the actions frequently split at lag 48. The final difference reaches five points in **87.84% versus 0.98%** of the redraws. The score captures the first split. What happens to the learned policy after that split matters for success.

|Case|Exact p|Action splits|At least 5 points|Fraction|Wilson 95% interval|
|---|---:|---:|---:|---:|---:|
|6/0|95.52%|3,948|3,598|87.84%|86.81%–88.81%|
|431/27|95.52%|3,913|40|0.98%|0.72%–1.33%|
|162/27|95.52%|3,918|2,020|49.32%|47.79%–50.85%|
|263/31|94.15%|3,846|3,843|93.82%|93.04%–94.52%|
|233/59|&gt;99.99%|4,096|94|2.29%|1.88%–2.80%|
|405/67|94.07%|3,860|3,615|88.26%|87.23%–89.21%|
|30/40|94.07%|3,857|2,769|67.60%|66.15%–69.02%|
|0/35|0|0|0|0.00%|0.00%–0.09%|

The [conditional experiment](../config/screen-conditional.json) used 4,096 complete R continuations per case, another 32,768 in total. The Wilson limits describe Monte Carlo precision conditional on each record. For sentinel 0/35, the native coupling also rules out a large effect by construction. The cases were selected by observed outcome. These fractions cannot estimate the pool prevalence and contribute no additional primary discoveries.

**Changing only one step.** Hold the other 127 pairs fixed and [enumerate every action region](screen-witness.md). For miss 263/31, only lag 69 can change the label. If R also waits, D falls from +86.936 points to zero. Choose a step uniformly, then redraw a compatible pair there. The exact flip probability is about 0.0457% for this miss and 0.675% for hit 162/27, which has nine sensitive steps. For 431/27, no single change reaches five points, yet 40 joint redraws do. The original learner and a separate implementation each ran 1,447 complete R paths to check the [enumeration](../config/screen-witness.json).

### When the result changes

A [conditional redraw](screen-counts.md) holds the recorded M actions fixed and draws uniformly from compatible pairs of behavior ranks at each step. The score p measures the chance of at least one different action under this procedure. With the native coupling, p = 0 implies D = Fₘ. None of the 31,041 candidates with p = 0 split or qualified as a target. One extra zero-score audit per block agreed with the census. A zero Fₘ is different. There were 344 targets among 32,734 candidates with that exact value, of which 329 were found.

- **Budgets.** At 2%, 512 audits would find 93 targets. At 5%, 1,536 would find 250. At 15%, 5,120 would find 405. At 20%, 7,157 would find all 406 on this sample. These are census calculations using sealed queues. Only the 10% selections received separate runs. Yield per 100 is undefined with no seats.
- **Horizons.** In the 64 nested diagnostic blocks we rebuilt each pool, score and budget at 16, 64, 128, 256 and 512 steps. Discoveries were 10/10, 31/31, 53/56, 62/72 and 90/146. More were found at longer horizons, yet coverage fell to 61.64% by step 512. The same positions appear at several horizons.
- **Reversal.** At 128 steps on that subset, the native queue found 53/56 and the reversed queue found 51/55. Only 42 targets were shared. We [clarified two readings](screen-coupling.md) of post-split exploration and simulated actions before collecting these observations.
- **Independent futures.** With an independent R future, the original M record gave 601 targets, 465 at native p = 0. An independent M future with the same initial write gave 600 targets, and the queue found 133 and 131, respectively. A new future alone can induce large differences. The full gap cannot be attributed to the first write in this comparison.

### The same first split can lead to a different label

Both reversal readings used the same 445 seats. The timing of the first split agreed at every position. After a split the existing implementation also reverses R's exploration and proposal menus whenever the lists differ. Reversing only unequal exploitation menus instead changed later samples for 414 of the 4,569 eligible positions and changed the final effect at 249. The pool size happens to match 022. This subset comes from the new 64 diagnostic blocks.

|Unequal lists reversed|Targets|Found|Missed|Extra per 100 over uniform|
|---|---:|---:|---:|---:|
|Exploitation, exploration and proposals|55|51|4|10.256|
|Exploitation alone|60|56|4|11.272|

The two reversed couplings shared 44 targets. Restricting reversal to exploitation lost 11 and gained 16, all within the fixed selection. Case 162/27 had the largest shift, from +0.479 to −97.735 points, a gap of 98.213 points before rounding. The native effect was also −97.735. The [paired reconstruction](../config/screen-pairs.json) shows how the choice of post-split coupling can alter a case even when neither the queue nor the first split changes.

### Costs and limits

Generating M took 1,664.78 seconds and projecting the observed windows took 4.72 seconds. Replay and scoring took 198.99 seconds, including 77.14 for MM, 71.22 for RM and 28.52 for comparing menus. Exact counting and ordering took 0.539 seconds versus 0.304 for the weighted flag. The inclusive multi-rule queue process took 55.88 seconds with startup and communication. These clocks overlap.

A [post-study workload check](../tools/check_screen_work.py) counted comparisons while replaying M, before eligibility is known. Across 36,864 windows the probability rule compares 4,718,592 pairs of greedy menus, 8,972 of them unequal. A flag can stop at the first step where a compatible draw could split the actions. With the same positive weights this takes 4,307,654 comparisons, saving 8.71%. With the historical rate, six strata have zero weight, so 24,576 windows need no menu checks. This leaves 1,381,245 comparisons, saving 70.73%. Both shortcuts reproduce their respective sealed scores and full orders. Every window still needs both replays and exact frozen scores. The percentage reductions apply only to dedicated menu comparisons.

We fixed a [timing plan](../config/screen-work-plan.json) after the main results. Each rule ran once on each of the same 64 diagnostic blocks and occupied each run position 16 times. [Block timings](../config/screen-menus.json) include copying tables, applying the first writes, replaying both tables, checking menus, frozen scoring, eligibility and sorting. Every order matched its sealed counterpart.

|Rule|Total wall seconds|Total process CPU seconds|Median wall milliseconds saved per block|Blocks faster than primary|
|---|---:|---:|---:|---:|
|Primary|82.002|26.172|—|—|
|Same weights times flag|74.575|24.625|31.565|35 / 64|
|Historical rate times flag|62.013|22.406|164.557|50 / 64|
|Historical rate alone|62.307|21.109|145.037|52 / 64|

Savings subtract the alternative's time from the primary time in the same block. Starting with visible records in memory excludes M generation and projection, shuffling, validation, process launch, serialization and every online R branch. Other work on the shared CPU affects elapsed times. History alone still needs replays and scoring for eligibility. Its total wall time was close to that of the historical-rate flag.

The 3,573 primary R continuations took 22.59 seconds versus 22.75 for the fixed uniform queue. Reconstructing audit starting points was timed separately. The independent census took 3,015.98 seconds. The original learner and flat-array checks took 19,962.94 and 2,579.81 seconds in completed batches. Two interrupted pairs were rerun. All attempts of the original learner together took 21,166.31 seconds, including initialization and checking existing receipts. Both affected blocks also matched when rerun uninterrupted. See the [restart record](../config/screen-continuity.json) and [cost ledger](../config/screen-costs.json).

The reversal supplement has a [separate ledger](../config/screen-memo.json). After timeouts at units 68, 70 and 72, the first 71 completed units were preserved. We checked unit 68 before fixing the [execution change](../config/screen-memo-plan.json) for the remaining 185 units. Identical inputs allowed reuse of 123,797 of 159,840 floating forecasts. Training and integer scoring were always repeated. A fresh run of unit 72 without this reuse matched both the trajectory and scientific digests. Retained units took 19,664.09 seconds. The four collection processes spent 20,336.68 seconds in total, including interruptions and validation of prior work.

Rebuilding the starting points for all audit queues took 1,397.37 seconds across 10,247 map runs. Each rule paid for 3,573 discards and source replays, followed by 457,344 real steps, 457,344 queries and 914,688 updates. The ten queues and 512 zero-score sentinels together used 36,242 continuations. A fresh start from training step zero would have different costs across rules because they sample different clocks. The historical-rate flag's 3,573 continuations took 20.91 seconds.

At a common 6.368 milliseconds per branch, let uniform sampling spend the 29.06 seconds for comparing menus, counting and ordering on 4,563 extra audits. Its expected count rises to 90.24. Charging all isolated queue work and menu time instead gives 84.40 seconds for 13,252 extra audits and 186.61 expected finds. Under this [pricing model](screen-time.md), matching the primary count in expectation requires 31,593 extra seats. These calculations use observed timings and the census. They do not measure a deployment under a fixed time limit.

The two reconstructions and the census agreed on the exact integer checks. Maximum absolute disagreement with the original floating-point probability was 9.99 × 10⁻¹⁶. All results concern C1 on these three keys/1 maps under the stated intervention and coupling. Both arms had already paid for the first query. The experiment cannot establish the value of buying a simulation.

[Tables](screen-tables.md) · [Which targets were missed](screen-omissions.md) · [Reproduction steps](screen-reproduction.md#checking-the-public-copy) · [Prespecified rules](screen-protocol.md#registered-audit-design)
