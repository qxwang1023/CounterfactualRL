# 024 · 低预算复核的预登记

[English](#registered-design) · [机器方案](../config/quota-plan.json) · [历史开发](quota-development.md) · [计数推导](screen-counts.md) · [选档规则](../config/quota-sizing.json) · [样本登记](../config/quota-lock.json)

### 唯一主问题

当每块只有 5% 候选可补跑在线 R 时，预先分配场景名额、再按精确概率确定复核位置的 `quota_p`，相对原版 `history_flag` 每百次能多找到多少个真漏报？每处位置只计一次，同一规则不能重复抽查。同一位置被多条规则选中时，每条规则各自实际执行一次 R。两臂都已支付模拟查询费。

每颗种子在 keys/1 的 short、medium、long 三张图上各从空表运行 C1，保留 6,000 个真实步和 2,048 容量。沿用[原干预](screen-protocol.md)的时钟、更新与耦合。对每图 t = 1,500、3,000、4,500 的未改动轨迹，在真实更新和查询后、结算前分叉。M 写模拟答案，R 回放该次查询的真实来源。后 128 个真实步各伴一次模拟更新。使用相同的原生行为随机数对、物理槽和提议前缀，R 额外需要的提议从独立溢出流取。由起点以 ε = 0.02 冻结评估。

首字母表示写入，第二字母表示后续经验来源。MM 和 RM 只用 M。分母 d = 600 的地图时限次方。单流差的整数分子满足 100 |MM − RM| < d 才入池。池内满足 20 |MM − RR| ≥ d 才算真漏报。展示时才转为百分点。等于 1 点的排除，等于 5 点的纳入。

### 样本与排序签

021 至 023 只用于开发和核对。含 023 全部 4,096 颗在内，核对历史训练、预留编号、未来重抽编号及具名随机流。32 颗独立计时种子组成四个整块，另留 64 颗供恢复及工程测试。选档器只接收时间、空间和回执标识，每阶段取四块最大值。候选规模自 16,384 起每次降 512，取第一档同时满足两项约束的规模。时间预留 20%，固定开销 900 秒。记录量再加 15% 和 1,500,000 字节，留出导出、重建、归档、Git 和临时副本所需空间。按计时结果，10,752 颗的估计记录量 56,917,562 字节超过 53,589,303 的可用额。**选定 10,240 颗，9,630,001 至 9,640,240，1,280 块**。预计 20,887.73 秒和 54,336,557 字节，对应上限为 25,920 秒和 55,093,303 字节。按历史留出差异，约有 80% 功效可分辨的量级是每百次 1.17 例。此估计只供规划。

种子升序，每八颗成块，每颗九处按图、时点排序。以 `quota-lottery-024-v1|块号|标签` 的 ASCII 字节做 SHA256，大端转整数后用 CPython Random 洗牌升序下标。块号、下标从 0 起。`blind` 给出 72 个物理位置的匿名次序，也是所有分数并列的共用签。`scene` 给九个场景的次序。`within` 和 `random` 分别洗牌匿名下标，供两个随机对照。登记包含逐块匿名排列和四类排列的摘要。

每块候选数 N，主名额 K = ⌊N/20⌋。不得借席、换种子、因结果续样或省略困难块。2% 和 10% 只取同一封存队列前缀，按各块向下取整，在普查后计数。保留 K = 0 及无目标的块。总分母为零的指标未定义。任何计划批次缺失、损坏、冲突或未核验均停止主推断。中断时只恢复相同配置、种子、依赖与代码的原单元。

### 三次封存

1. M 记录只取到 t + 128，先输出观测，再取下一次行为随机数。另用稀疏表从头复算各段。两表都重放 M，按每次动作前的最佳动作集合计算分歧可能性。隔离进程只看匿名的图、时点、单流差分子以及有变化的菜单。每项菜单只含相对步、合法宽度、两张表的最佳动作掩码、M 已选动作下标。禁止种子、标签文件名、行为随机数、探索标记、未来、R 轨迹、MR、RR、对称估计及 `first_*`。**先锁全部块廉价队列及名额**。分配函数只接收池外标记或场景和分歧标记、独立场景签、冻结系数。
2. 按已见 M 动作条件化，令 m 为兼容的 53 位随机数对个数，c 为另一张表也选该动作的个数。精确分数 p = 1 − ∏(c/m) 只估计动作分歧。廉价标记只判任一步 c < m 的可能性。精排按 p 递减、再按共用签，在每个场景和标记单元内替换人选，逐席标签必须相同。**全块完整队列和三个档位的入选集全部封存**，复算原版和新规则后才允许 R。
3. 13 条规则在 5% 档分别实跑所有入选分支，记录恢复、续跑、冻结评估和一致性证据。**全部付费回执封存**后，独立新进程仅接收每块八颗训练编号，普查全部 72 处。再以独立平表冷复算所有位置的四个整数、路径和表。先验诊断次序为按 `quota-cost-024|块号` 的 SHA256 升序，前 64 块额外用原学习器和前向整数算法检查。

### 名额与精排的交叉对照

|分配|同单元按匿名签|同单元按 p|
|---|---|---|
|原 023 的 T/E 乘标记|`history_flag`|`history_p`|
|新递减名额|`quota_flag`|`quota_p`|
|用 021 至 023 更新的 T/E 乘标记|`updated_flag`|`updated_p`|
|用 021 至 023 平滑的 w 乘标记|`smooth_flag`|`smooth_p`|

E 是历史候选数，P 是分歧标记为真的历史候选数，T 是历史真例数。原 023 系数只用 021、022。旧规则零分层按整池同分排序，包括权重为零的有标记位置。新分配对每场景当块的 m 个正标记提供 j = 1 至 m 的席位，优先级为 w [1 + λ(m + 1 − 2j)/(m + 1)]，w = (T + 1)/(P + 16)，λ 取[历史登记](../config/quota-development.json)中的精确分数，约 0.635422。优先级相同按场景签及 j 递增。某场景正标记用尽后，继续分配其他场景的正标记。所有正标记用尽后按匿名次序补齐。

另设仅固定原场景的 `history_scene_p`、旧 w 乘标记 `weighted_flag`、旧 w 乘 p 的 `weighted`、按新场景名额在该场景全池抽签的 `within`，以及全池均匀的 `random`。同一场景有标记与无标记之间的席位交换只允许在专门对照中发生。

### 推断和成本

主量为 100 × Σ(`quota_p` 命中 − `history_flag` 命中) / ΣK。按登记顺序以 CPython Random(60502431) 重抽 20,000 次。每次用 B 次 randrange(B) 成对有放回整块抽取，九位置随种子、八种子随块。每次重算分子和分母，仅略去该指标分母为零的重复并报告有效次数。按 q(n − 1) 线性插值求双侧 95% 百分位区间。全部核验通过且总席位和目标为正时，下端严格大于零才支持主优势，上端严格小于零才支持反向。其余均未能区分，不能推断等效。

在表中前两行分别报告两种排序下换名额、两种固定名额下换排序，以及两行的精排增益之差。五项均为次要，给出配对 95% 区间及 99% 多重比较敏感性。只在对应固定分配下的精排下端严格为正时支持该项贡献。廉价规则命中相同或反超时直接列出。列出新增、丢失、召回、各场景上限、无目标块、舍去一块和逐图剔除统计。另算整数余量乘下一席命中，不改变实际预算。

按均匀并列签对截断点做精确期望。全局分数以全局边界积分，固定单元精排只对各单元内部边界积分。对新分配使用已锁场景签。另做 512 次共用签重抽、512 次整种子打散重组，各按机器方案的不同键。仅作条件敏感性。先按在线差绝对值最大、再按块和位置最早，找出名额不足且已选全中的遗漏，以及正标记单元席位充足仍遗漏的例子。找不到的类型明确写无。

前 128 个诊断块各轮换八种内存实现的执行顺序。分开记录公共 M 与投影、重放及判标、名额、精算、排序、实际 R 及普查。部署计时只需确定 5% 集合，精算可只做部分入选的正标记单元。公共生成与投影只记一次，审计加上各自 R 恢复、续跑和评估，排除核验、哈希、封存、重复构造输入及普查。

同耗时比较另用普查后的逐位置 R 计时。每块、每对规则给双方同一上限，取两者按该表执行到 K 所需时间的较大者。扣除各自前置成本，沿已封存前缀逐席购买，到下一席余额不足就停。另按余款占该席价格的比例插值，并将 R 价格乘 0.5、1、2 重算。这里将 5% 决策费固定到延长的队列，未包含额外精排的可能开销。只解释为离线计价。主结果始终按实际等额分支。

## Registered design

### Question and cohort

The sole primary quantity is the gain in true misses per 100 online R audits of `quota_p` over the original 023 `history_flag` at a nominal 5% budget. Both arms already paid for simulation. Under [the original design](screen-protocol.md), start C1 from scratch on each of the three keys/1 maps. At 1,500, 3,000 and 4,500 of 6,000 real steps, intervene on the unmodified trajectory after the real update and paid proposal, before settlement. M writes the simulated answer. R replays the original source experience. Keep the native paired action draws, physical slot, proposal prefix and separate R overflow. Continue for 128 real steps with a simulation update after each. Evaluate from the start with frozen ε = 0.02.

The first letter denotes the write and the second the subsequent experience stream. Use the integer numerators with denominator d equal to 600 raised to the map horizon. Include 100 |MM − RM| < d and count a target when 20 |MM − RR| ≥ d. The strict and inclusive endpoints apply before rounding.

Use 021–023 for development and checks only. The chooser sees resource measurements and receipt identifiers for four disjoint eight-seed timing blocks. Reserve 64 more seeds for testing. Check old runs, unused and future IDs, and named streams. Try 16,384 seeds downwards in steps of 512. Use the maximum measured time and bytes for each phase, plus 900 seconds and 20% scheduling headroom, and a 15% storage addition plus 1.5 MB. Allow space for publication, archive, Git and verification copies. The 10,752 tier needs 56,917,562 raw bytes against 53,589,303 available. The first feasible tier is **10,240 seeds from 9,630,001 to 9,640,240, or 1,280 blocks**. Estimated 20,887.73 seconds and 54,336,557 bytes fit the limits of 25,920 seconds and 55,093,303 bytes. Historical paired differences suggest roughly 80% power for 1.17 extra hits per 100 audits. This estimate is for planning only.

Take eight consecutive ascending seeds per block, nine positions each in map then clock order. Use the big-endian SHA256 integer of ASCII `quota-lottery-024-v1|block|tag` with CPython Random.shuffle on zero-based ascending indices. The `blind` permutation of 72 physical slots supplies the common tie order. The `scene` permutation orders nine scenes. The `within` and `random` lotteries separately shuffle anonymous indices. Register all blind orders and all four ticket hashes.

For N eligible positions per block, K = ⌊N/20⌋ for every rule. No borrowing, replacement, selective dropping or effect-dependent extension. Keep empty and target-free blocks. Rates with zero total denominator are undefined. At 2% and 10%, score floored prefixes of the same queues using the census. Missing, corrupt, conflicting or unverified planned observations stop primary inference. Resume identical registered units.

### Seals and comparisons

1. Emit each M window before its next behavior draw. Cross-check all prefixes by a separate sparse replay. The isolated worker sees only anonymous map, clock, signed M-column numerator and changed action menus. The latter contain lag, legal width, both ordered best-action masks and the observed action index. Exclude seeds, filenames, behavior uniforms, exploration bits, future draws, R trajectories, MR, RR, symmetric estimates and `first_*`. Seat allocation sees only eligibility, scene, a split flag, fixed coefficients and scene tickets. Seal all cheap orders and capacities across all blocks.
2. For every logged action, count the m compatible pairs of 53-bit draws and the c pairs also selecting it under RM. The cheap flag asks whether c < m is possible at any step. Exact p = 1 − ∏(c/m) describes an action split. Refill each seat within its scene and flag using decreasing p and then the common ticket. Check each seat label. Seal all full orders and selected sets at all rates before any R audit.
3. Run each of the 13 rules separately at 5%, including every overlap. Seal all paid receipts. Only then run the census in a fresh interpreter given just the eight seeds per block. Cold-check all four numerators, paths and tables with a separate flat-array implementation. Sort blocks by SHA256 of ASCII `quota-cost-024|block`. Also use the original learner and forward integer evaluation on the first 64.

The first two rows of the table cross the original and new allocation with shared within-cell tickets and exact p. The original rule uses the target rate T/E among all historical candidates times the flag, preserving the pooled zero-score tier. For m flagged candidates in a scene, offer seat j from 1 to m at w [1 + λ(m + 1 − 2j)/(m + 1)]. Here w = (T + 1)/(P + 16) with P historical flags, and λ ≈ 0.635422 from the [historical fit](quota-development.md). Break ties by scene ticket then j. Fill any remainder in anonymous order. The original weights use 021 and 022. Refreshed controls use 021 through 023 with both T/E and w. Additional checks cover a scene-only refill, the old w times the flag or p, uniform draws within the new scene quotas and a full-pool lottery.

### Inference and cost

Estimate 100 × Σ(hits of `quota_p` − hits of `history_flag`) / ΣK. For each of 20,000 paired resamples use B successive randrange(B) calls from CPython Random(60502431) on B registered blocks. Keep all positions and seeds together. Sum both numerator and denominator anew. Omit undefined ratios only for the affected measure and report the valid count. Interpolate linearly at q(n − 1) for two-sided 95% percentile limits. Require complete checks, positive total seats and targets, and a strictly positive lower endpoint to support superiority. A strictly negative upper endpoint supports the reverse. Otherwise evidence is inconclusive.

The five secondary contrasts measure changing seats under either order, changing order under either fixed allocation, and the difference of the two ordering effects. Give paired 95% intervals and 99% intervals for multiplicity sensitivity. Attribute a gain to exact ordering only under a fixed allocation with a strictly positive 95% lower limit. Highlight observed matches or reversals for cheaper rules without claiming equivalence. Report gains, losses, recall, scene ceilings, zero-target blocks, deletion of one block, omission of each map from accounting, and fractional seat remainder times next hit.

Integrate exact uniform expectations at cutoff ties globally for pooled scores and within cells for fixed quotas. Keep the registered scene ticket. Separately repeat 512 common ticket draws and 512 whole-seed regroupings with distinct registered keys as conditional diagnostics. Pick the largest absolute missed target with too few scene seats and no false positives there. Separately pick the largest missed target in a positive cell with enough seats. Break ties by block then slot. Report absent categories.

Rotate eight in-memory implementations across the first 128 diagnostic blocks. Separate M generation and projection, replay and flagging, allocation, exact counts, sorting, R work and census. A deployed rule needs only its 5% set. Exact counts can be limited to partially selected positive cells. At equal branches include common generation and projection once, the decision and each rule's own R restoration, continuation and evaluation. Exclude validation, hashing, storage, reconstruction for measurement and the census.

For equal-time accounting use common per-position R prices measured after the census. In each paired block take the higher estimated cost at K as the shared limit. Pay each rule's upfront cost, then buy consecutive sealed seats until the next exceeds the balance. Also interpolate the remaining fraction and repeat at 0.5, 1 and 2 times the R prices. Holding the 5% decision cost fixed for longer prefixes can omit extra ranking work. This is offline accounting. The primary comparison uses actual equal branch counts.

```sh
python tools/quota_registration.py
python -I -S tools/check_quota_registration.py
```
