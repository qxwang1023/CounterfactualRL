# 反转配对的范围

[English](#which-lists-are-reversed) · [原登记](screen-protocol.md) · [既有配对定义](write-protocol.md) · [主方案](../config/screen-plan.json)

## 事前澄清

核对旧训练器时发现，[登记文本](screen-protocol.md)中“只反转两侧最佳动作列表不同时 R 的利用次序”准确描述了**首次动作分歧前**的计数。分歧后，既有 `reverse-unlike` 算法还会作用于不同的探索列表和模拟候选列表。此处保留原登记及其指纹，单独记录两种读法。澄清时尚未采集正式样本。

原生主配对、主规则、整块分配、候选、阈值、抽签和唯一主区间完全不变。两种读法共用原有的 64 个诊断块、4,608 个位置和同一份预先封存的反转队列。所有比较均属诊断。

## 两种读法

|对 R 的改变|既有 reverse-unlike|补充的仅利用反转|
|---|---|---|
|真实决策选择利用，两臂有序最佳列表不同|反转|反转|
|真实决策选择探索，两臂有序合法列表不同|反转|保留|
|模拟提议的有序替代动作列表不同|反转|保留|
|相应列表相同|保留|保留|
|首次已付费查询、M、缓存抽取、行为数对、溢出流|保留|保留|

“反转”指在相应的 R 列表中把已经抽到的下标 i 改为 长度 − 1 − i。动作标签按有序列表逐个判断，不能只比较列表长度。原算法见 [paired_tick](../lab/write_fork.py) 和[独立引擎](../tools/write_reference.py)。补充路径见 [greedy_only](../tools/screen_pair_engine.py)。

只要还没发生第一次真实动作分歧，两臂状态相同，探索的合法列表相同。此前插入的真实经验相同，物理槽和模拟替代列表也相同。C1 对槽均匀抽取，不受优先级差异影响。因而两种反转对**是否分开和第一次分开的时刻**给出同一答案。第一次分歧所在步若恰好抽到刚插入的经验，两条 R 的模拟答案当步就可能不同。两条 R 的真实经验最早只能在下一步不同。以后是否回到同一状态、是否改动冻结策略以及是否跨过 5 点线都需要实测。

## 复核和失败判据

在主证据封存之后，使用原训练器逐位置从共同快照另建四对路径，包括原生 16、64、128、256、512 步，既有反转 128 步，仅利用反转 128 步，以及固定的独立未来 12001。逐项核对每次查询、写入顺序、缓存身份、终局重置和四格整数。冻结成功率的前向整数、浮点及反向计算须一致到 10⁻¹²。

- 既有反转仍按已登记的程序和原始随机流执行。独立复算须逐位置重现全部诊断单流差、菜单、首次分歧、在线差、独立配对差和同写入安慰剂差。
- 两种反转必须共享 M 轨迹和首次分歧时刻。若两条 R 收到完全相同的有序经验，其终点评分必须一致。违反这些条件即报告复算失败，不据此解释配对敏感性。
- 记录两条 R 的经验是否不同、何时开始不同、在线差是否改变、跨过阈值的位置和相同入选集合的命中变化。未改变的差用既有反转值重建。每两个完整训练种子作一小批，统计单位仍是原来的八颗种子。
- 所有额外运行工作单独记账，不能用它们重新排序、增加主预算或选择有利的配对。

## Which lists are reversed?

The registered text describes behavior **before the first action split**. The inherited `reverse-unlike` implementation also reverses the index of R's exploration menu and alternative simulation menu when the corresponding ordered lists differ. An additional reconstruction implements a literal exploitation-only reversal, retaining native order for exploration and proposals. This clarification precedes prospective collection. The original registration, native endpoint and sample are unchanged.

Before the first differing real action, exploration lists and proposal menus agree under both interpretations. The first split and the M-based reverse queue must therefore be identical. Different proposals can arise on the split step if the new insertion is drawn. The two R paths can first have different real samples on the following step. Compare exact online margins, threshold crossings and discoveries on the same 64 diagnostic blocks. The extra original-learner reconstruction also checks the native horizons, inherited reversal, independent future and same-write placebo. The check fails on any mismatch in the published integer differences, initial split or M-side menus. All added comparisons are descriptive and billed separately.
