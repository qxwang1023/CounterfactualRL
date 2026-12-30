# 为什么能精算动作分歧，仍会漏报？

[English](#a-two-step-counterexample) · [024 方案](quota-protocol.md) · [可执行算例](../tests/test_quota_micro.py)

这是一个可枚举的教学环境。它不参加三张研究地图上的训练、名额估计或统计检验。用 `python -m unittest tests.test_quota_micro` 核对下文。这里的 t = 1、h = 2 只为手算。

## 同一段可见记录

走廊 `S.G` 每局限两步。从左端 S 向东两次就到 G。每走一步扣 0.01，到达目标另加 1。两臂从零表开始，学习率 0.45，折扣 0.97。每个真实步之后查询一次模拟器。写入时用对应表中下一状态的最大值，自然终止和时限耗尽都不延续价值。

|真实步|真实动作|本次查询的来源及模拟答案|结算|
|---|---|---|---|
|1|从 S 向东|第一步，改为在 S 等待|M 写入等待，R 再写一次真实的向东。两臂都已付费|
|2|从中间向东获胜|第二步，改为在中间等待|两臂写入等待，下一步回到 S|
|3|M 从 S 向东，R 取决于抽签|仍是第二步，仍改为在中间等待|每张表先写各自指定的真实经验，再写模拟答案|

第一步结算后，S 还剩两步时，M 表的向东和等待同为 −0.0045。R 表的向东是 −0.006975，等待为 0。第二步的真实写入让中间格的向东值变为 0.4455。此时中间格仅剩一步，等待超时。第二步的两次写入都不改变 S 那一行。

第三步共用的动作下标抽签取 0.1。M 的贪心集和所有合法动作都是 [向东，等待]，无论是否探索，M 都向东。R 的贪心集只有等待。若探索，两臂都向东。若利用，R 等待。抽查员只能看到 M 向东，不能查看这次是否探索。

## 两个可能的答案

`MM` 和 `RM` 都用 M 产生的经验。两张表在第三步都更新向东，目标是 −0.01 + 0.97 × 0.4455 = 0.422135，最后都偏好向东。`RR` 在利用时更新等待为 −0.0045，高于向东的 −0.006975。第三次模拟答案写在中间格，不影响这个选择。

冻结评估从 S 重新开始，探索率为 0.02。偏好向东时，第一步向东的概率为 594/600。偏好等待时，向东的概率为 6/600。到了中间格有三个动作，偏好向东时正确动作的概率为 592/600。两步都要向东才赢。

|第三步隐藏抽签|MM|MR|RM|RR|单流差|在线差|
|---|---:|---:|---:|---:|---:|---:|
|探索|97.68%|97.68%|97.68%|97.68%|0|0|
|利用|97.68%|97.68%|97.68%|0.9867%|0|96.6933 点|

M 的动作、菜单和单流两张表逐项相同。两次都只有一条菜单差 `[2, 2, 3, 2, 0]`。给定 M 向东，探索与利用时选中这个动作的概率都是 1/2。条件分歧概率 p 因而等于不探索的概率。令 L = 2⁵³，按实际浮点阈值和格点数，

`p = 1 − ceil(L × (0.28 / (1 + 2 / 2000))) / L = 3243851479854273 / 4503599627370496 ≈ 0.72028`。

这个 p 完全一致，漏报标签却不同。它可以用于排序，不能直接告诉我们某一次是否超过在线差阈值。精排有没有增益，仍要在名额相同的条件下比较实际命中。

## A two-step counterexample

Run `python -m unittest tests.test_quota_micro`. This teaching corridor is separate from the three study maps. It uses t = 1 and h = 2 to keep every update visible. Each episode in `S.G` lasts two steps. Winning requires going east twice. Each move costs 0.01, reaching the goal earns an extra 1, the learning rate is 0.45 and the discount is 0.97. Terminal and timed-out transitions have no bootstrap.

1. Start with zero values. Move east from S. Query a different action for that transition. Both arms pay. M writes WAIT and R replays the original move east. At S with two steps left, M values both actions at −0.0045. R values east at −0.006975 and WAIT at zero.
2. Both arms move east from the middle and win. The new value of east there is 0.4455. Query the second transition and write WAIT in the middle, where it times out. Reset to S.
3. A shared action draw of 0.1 selects east under either exploration or exploitation for M. R exploits by waiting and explores by going east. The third query again uses the second transition and writes WAIT in the middle. Each table has received six updates.

Replaying the M stream puts east first at S in both MM and RM. The target for that last east update is −0.01 + 0.97 × 0.4455 = 0.422135. If R exploits, RR writes WAIT to −0.0045, above the unchanged east value of −0.006975. MR still prefers east.

With frozen ε = 0.02, the probability of east at the start is 594/600 if preferred and 6/600 otherwise. East in the middle has probability 592/600. For both hidden draws, MM, MR and RM win with probability 351648/360000. RR wins with that same probability after exploration and with probability 3552/360000 after exploitation. The online gap is either zero or 96.6933 percentage points.

Both M-only records have zero gap and the same single menu change `[2, 2, 3, 2, 0]`. East has likelihood 1/2 under either branch of the M behavior policy. Conditional on that action, a split occurs with the exploitation probability 3243851479854273/4503599627370496, about 0.72028 on the actual 53-bit grid. The same score permits opposite omission labels. Its value for ordering therefore needs an empirical comparison at fixed quotas.
