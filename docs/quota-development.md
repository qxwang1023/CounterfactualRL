# 024 · 旧样本怎样决定场景名额

[English](#learning-a-seat-schedule-from-previous-panels) · [选择标准](../config/quota-development-plan.json) · [逐折记录](../config/quota-development.json) · [023 名额上限](screen-resolution.md)

**这里全部是开发数据。** 021、022、023 共 4,672 颗训练种子、584 个八种子块。在 023 的 36,608 个候选中，有 406 处真漏报。沿用当时的并列签，10% 档抽查 3,573 次，精确概率乘旧权重查到 390 处，历史率乘分歧标记查到 392 处。前者的 16 个遗漏中至少 9 个需要改变场景名额。把原队列截到 5% 后是 250 对 249，二者各自独有 64 和 63 处真例。对边界并列取平均的净差为 37/30 处。这些是[旧名单回算](screen-omissions.md)，不计入新样本。

## 为下一席定优先级

每个场景固定地图和首次写入的时点。只在单流候选中，记旧样本的候选数为 E，有分歧可能的数量为 P，真例数为 T。沿用 [023 的正值标记](screen-counts.md)，在本配对下无分歧可能的位置不可能成为真例。用 w = (T + 1)/(P + 16) 收缩历史率。加一和加十六沿用 023，避免将小样本中未见真例的场景判为绝对安全。另保留更新后的 T/E 乘标记作廉价对照。

每个块的当前场景有 m 个候选带标记。两种办法都提供 m 席，按下式给第 j 席定优先级，j 从 1 数到 m。

**u(j, m) = w × [1 + λ × (m + 1 − 2j)/(m + 1)]**

- 固定办法取 λ = 0。递减办法让早先的席位更有价值，一层内 m 席的总优先级仍为 mw，所有优先级严格为正。
- 先只看标记个数和定好的系数，再在买到的名额里挑具体对象。某层有三个标记时，只需要知道有三处，分配时不需要知道它们的精确概率 p。
- 直觉来自旧样本内的次序。如果高 p 名次经常对应真例，给另一个场景的第一席，可能比再给同一场景第三席更有用。这里的 p 是给定 M 动作后出现行为分歧的概率，不能直接解读为真漏报概率。

## 训练侧的系数

在同块同场景的标记内枚举无序对。恰有一个真例且其 p 更大记 +1，更小记 −1。标签相同或 p 相等记 0。令 D 为总分，V 为所有这些对各自的 w 之和，含同标签或同分的对。此处 D 只指配对总分，在线成功率差始终写为 MM − RR。

若把 u 当作按名次变化的平均收益模型，i < j 的两席预测差为 2wλ(j − i)/(m + 1)。在 m 个位置的所有无序对中，平均名次差为 (m + 1)/3，因此模型给出的平均每对差为 2wλ/3。用历史配对总分反推，给 V 增加 16 的收缩项，再截到 [0, 1]。

**λ = clip{3D / [2(V + 16)], 0, 1}**

这是冻结优先级的一种估算方法。一个候选可出现在许多对中，不按对推断独立误差。拟合可使用旧 p，部署的名额计算只用冻结后的 w、λ 和当前各层标记数。系数的分数形式保存在[训练记录](../config/quota-development.json)中。

## 八折选择

在试算这两种分配前先记录[选择标准](../config/quota-development-plan.json)。023 每连续 64 个完整块为一折。用其余七折加 021 与 022 训练，留出折内按各块候选数向下取 5%，两种分配均在场景内按 p 选人。仅对截点同分取均匀随机期望。递减办法须同时满足总期望更高和至少四折严格获胜。

|留出折|0|1|2|3|4|5|6|7|合计|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|固定优先级与精排|35|34|41|27|39|29|21|33|259|
|递减优先级与精排|40|37|41|22|41|27|24|35|267|
|净差|+5|+3|0|−5|+2|−2|+3|+2|+8|

递减办法五折胜出，一折持平，两折较差。单独留出 021 时为 4 对 3，留出 022 时为 30 对 30。按规则选择递减办法，在全部旧样本上重拟合得到 D = 146、λ 约 0.635422。保留固定办法作为辅助对照。

用 023 的旧匿名签替代精排，递减办法只有 234 个，固定办法为 249 个。旧 history_flag 也是 249 个。精排和名额可能相互影响，需要在新数据上交叉比较。这些折已参与选择，不能把 267 对 249 当成独立检验。

|场景|E|P|T|w|更新后 T/E|
|---|---:|---:|---:|---:|---:|
|short 1500|4557|1148|210|211/1164|10/217|
|short 3000|4670|92|0|1/108|0|
|short 4500|4672|6|0|1/22|0|
|medium 1500|4642|925|3|4/941|3/4642|
|medium 3000|4611|879|108|109/895|36/1537|
|medium 4500|4592|879|132|133/895|33/1148|
|long 1500|4672|865|0|1/881|0|
|long 3000|4672|803|0|1/819|0|
|long 4500|4660|787|0|1/803|0|

### 手算一块

这是一个构造例子。40 个候选有两席。A 与 B 各有两个带标记的位置，其余 36 处无标记。两层都先抽到非真例，再抽到真例，每层真例的 p 更大。设 w 分别为 1/5、3/20，λ = 3/5。A 的两席优先级为 0.24 和 0.16，B 的为 0.18 和 0.12。原来两席都给 A，无论怎样排序都命中一个。改成各一席，沿用签序会降到零个，按 p 选则查到两个。因此名额单独贡献 −1，旧名额下精排贡献 0，两者交互 +2，合计 +1。对每层的签序取平均后，各一席的期望命中为一个。可以在[小例子](../tests/test_quota_development.py)逐项验算。

### 规划精度

023 留出折中，以递减办法加精排与原 history_flag 的实际命中差 d、席位数 k 计算 r = Σd/Σk。用 512 个整块的 d − rk 样本标准差 s 估计目标规模 B 块的标准误 100s / (平均 k × √B)。用 2.802 倍作为双侧 95% 区间、约 80% 功效的正态近似。4,096 颗种子时约为每百次 1.86 个，8,192 颗时约为 1.31 个。它们只用于规划。稀疏事件、训练样本复用和抽签都会影响估计。实际规模由隔离计时和空间决定。确认时按整块配对重抽，重新计算每次抽样的分子和分母。

## Learning a seat schedule from previous panels

This page uses development data only. Panels 021–023 supply 584 whole blocks, each with eight training seeds. In 023, 406 of 36,608 candidates were targets. At 3,573 audits the weighted probability rule found 390 and the historical rate times a split flag found 392. At least nine of the 16 weighted misses required a different scene allocation. Truncating those queues to 5% found 250 and 249. The weighted rule gained 64 targets and lost 63. Its mean difference over cutoff ties was 37/30 targets. No new audits took place for that historical prefix.

A scene fixes the map and intervention clock. Among eligible positions, E counts all candidates, P counts positive split flags and T counts targets. Under the native coupling every target must have a flag. Use w = (T + 1)/(P + 16) as in 023. Keep T/E times the flag as a separate refreshed, inexpensive control. The table above lists both sets of coefficients.

For m flags in a scene, offer seats j = 1 through m at **w × [1 + λ × (m + 1 − 2j)/(m + 1)]**. When λ is zero each seat has the same priority. A positive λ gives earlier seats more priority while preserving the total mw. The allocator only needs flag counts and frozen coefficients. It cannot see individual probabilities for this block. The score p measures a possible action split given the observed M actions. A split need not produce a large change in success.

Fit λ from unordered pairs of flagged candidates in the same historical block and scene. Award +1 when the only target has higher p, −1 when lower and zero for equal outcomes or scores. Let D denote the sum of these contrasts and V the sum of w over **all** such pairs. Here D denotes only this training statistic. The model predicts a difference of 2wλ(j − i)/(m + 1) for ranks i < j. The mean rank separation is (m + 1)/3, giving a mean difference of 2wλ/3. Estimate λ by 3D/[2(V + 16)] clipped to [0, 1]. The extra 16 shrinks the slope. Pairs share observations. They do not supply independent sampling units.

The [historical rule](../config/quota-development-plan.json) was committed before fitting. Split 023 into eight consecutive folds of 64 complete blocks. Train on the other seven plus 021 and 022. On the held-out blocks, assign 5% floored seats under each schedule, rank by exact p within scenes, and average over cutoff ties. Choose diminishing priorities only with a positive total difference and at least four strict fold wins. The fold table gives five wins, one tie and two losses. The total difference was +8, with a decline of five in fold 3. Leaving 021 out separately gave 4 versus 3 and leaving 022 out gave 30 each. Refitting on all prior blocks gave D = 146 and λ ≈ 0.635422. The constant-priority schedule remains a control.

The held-out 023 totals were 267 for the chosen schedule with precision ordering and 259 for constant priorities with the same ordering. Replacing precision with the original anonymous lottery produced 234 and 249. The original history_flag also found 249. These outcomes informed development. The new study needs a crossed comparison because the value of ordering may depend on the seats.

**Hand example.** Among 40 candidates with two seats, let scenes A and B have two flags each. The other 36 lack flags. In each scene a non-target precedes a higher-p target in ticket order. With base weights 1/5 and 3/20 and slope 3/5, priorities are 0.24 and 0.16 for A, 0.18 and 0.12 for B. Giving both seats to A finds one target either way. Giving one to each finds zero by the fixed tickets and two by p. Allocation alone costs one, ordering alone adds zero at the original seats, and the interaction adds two. The net gain is one. Averaging over tickets gives one expected target at the split allocation.

**Planning precision.** Across the 512 held-out training blocks let d be the realized hit difference from history_flag, k the seat count and r = Σd/Σk. Estimate the standard error for B prospective blocks as 100 times the sample standard deviation of d − rk divided by mean k and √B. Multiplying by 2.802 approximates a detectable positive gain for 80% power with a two-sided 95% interval. This gives 1.86 per 100 audits at 4,096 seeds and 1.31 at 8,192. These estimates are uncertain because events are sparse and the same historical data informed the design. Measured resource limits determine the sample. The primary interval uses new paired whole-block draws.

```sh
python -m unittest tests.test_quota_development
python tools/quota_development.py
python -I -S tools/check_quota_development.py
```
