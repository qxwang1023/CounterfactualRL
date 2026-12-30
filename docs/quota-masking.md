# 024 · 删去无关信息后能否还原队列

[English](#replaying-with-masked-inputs) · [盲评顺序](quota-reader.md) · [隔离核验程序](../tools/check_quota_mask.py)

在初始读者输入封存后即可执行。只读前两次封存、读者摘要和历史系数。复核不必等到第一次 R 分支，也不读取普查或实付结果。

```text
python -I -S tools/check_quota_mask.py
```

### 先换掉数值，再重建决定

对于给定场景，记 D 为冻结概率分母，L = D/100。候选资格只取决于单流差分子的绝对值是否小于 L。把池内分子的绝对值一律改成 L − 1，池外改成 L。原值为正时改用负号，其余用正号。这样连原本恰在边界的数值也发生变化。

按反向块序，每次处理至多 64 块。各块保留各自的匿名同分签。父进程保存待比对的摘要，另起隔离的 Python 解释器，子进程看不到原始块号、训练编号、摘要、期望名单或输出路径。输入中也没有任何在线结果或随机流。

1. **名额。** 用小整数判断有无可能分歧。把每个位置的全部菜单换成一个合成事件。在 M 只偏好动作 0、另一表只偏好动作 1 时，已见动作 0 表示可能分歧，已见动作 1 只可能来自共同探索。池外一律用后者。禁用精确计数和乘积函数，只传入这些记录、场景与场景签。核对五种廉价规则的完整顺序和每种预算的分层名额。
2. **精排。** 只在名额摘要一致后启动新的进程。删去池外菜单和池内所有不可能分歧的菜单，保留其余事件原有的相对步号。前者不参与排名，后者对应的条件一致概率为 1。保留真正有用的时间信息，避免重新编号改变探索率。另给出重建的名额、同层签和全池签。
3. **核对。** 训练器未被导入。子进程安装读取限制并确认文件访问会被拒绝。原登记实现产生的全部精确分数、13 条完整队列和三档入选集合须与原摘要一致。一次不符即终止。另有[浏览器实现](../web/quota_queue.js)独立核对算法。

这是对程序依赖的扰动检验。它能查出这些删改对结果的影响。它无法仅凭公开材料证明私有机器上所有程序的执行顺序，也不增加有效样本量。

## Replaying with masked inputs

Run the command above once the initial reader packet is committed. Only the first two seals, reader commitment and historical coefficients are needed. No purchase or census is read.

For a scene with frozen denominator D, let L = D/100. Replace the absolute single-stream numerator with L − 1 for candidates and L for other sites. Make positive inputs negative and all other inputs positive. Every numerator changes, including exact boundary values. Pool membership stays fixed.

Process blocks in reverse order in groups of at most 64. Retain each block's anonymous ticket. The parent keeps the reference hashes. An isolated Python worker receives no original block or seed identifiers, receipt hashes, expected decisions, output paths, online outcomes or random streams.

1. **Allocation.** Test greedy-interval containment with small integers. Replace every menu history with a single artificial event. If M prefers only action 0 and the other table prefers only action 1, observing 0 permits a split, while observing 1 implies shared exploration. Use the latter for excluded sites. Disable the exact count and product routines. Send these rows, their scene information and the scene ticket. Compare the five cheap orderings and the quotas at every budget.
2. **Ranking.** Only after the allocation hashes match, start a fresh process with the reconstructed seats and both extra tickets. Drop all excluded menus and every in-pool menu that cannot split. Excluded sites never enter the order. Inert menus have conditional agreement factor one. Preserve the lag of each remaining event so the exploration rates remain unchanged.
3. **Comparison.** Neither worker imports the learner. Each installs a file access guard and checks that an attempted read fails. Compare the original registered implementation's scores, 13 complete orders and three sets of prefixes with their recorded hashes. A single discrepancy stops the check. The [browser implementation](../web/quota_queue.js) supplies a separate algorithmic cross-check.

This perturbation test checks dependence on the removed information. Public receipts alone cannot establish the complete execution history of a private machine. Replays do not add observations.
