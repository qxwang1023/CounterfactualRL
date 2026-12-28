# 同一前缀下重新抽取未来

本页补充[原定复验](write-protocol.md)和[全样本探索](write-stress.md)的核算方法。写下这些细节时，主表和次配对的单路径结果已知，预定重复未来仍在逐批生成。所有新增切片和方差分解都标作探索性。训练种子、写入位置、未来编号、主要判据和主结果不作改动。

## 四种容易混淆的平均

设 i 是一个固定前缀及已经付费的写入位置，k 是这一位置的后续随机路径编号。Eᵢₖ 是该次在线差 D 减去两种锁流差的平均 F。每个位置有 K 条路径。

|计算|解读|
|---|---|
|每条取绝对值，再在 k 和 i 上平均|在指定随机配对下，单条训练路径上的平均绝对误差|
|每个 i 先在 k 上求有符号均值，再取绝对值并平均 i|每个位置在有限次重复下的平均有符号偏差有多大|
|每个 i 按 k 取平均，再等权平均 i|有符号误差，可以跨位置抵消|
|两列来自独立编号时的绝对差均值|对实测列做笛卡尔积的离线参照，会打破原先的随机配对|

第二项对有限 K 的取绝对值操作仍可能受噪声抬高。前三项绝对大小依序非增。每次都先算原位置内统计量，再对同一训练种子的九个相关位置等权，最终等权平均种子。区间按原设定整颗训练种子移动，固定该位置的全部重复结果。16 颗预选子集与 64 颗探索样本有重叠，不能拼成 80 颗种子。

## 条件波动的代数检查

在固定位置令 S 是所有 E 的和，Q 是平方和。如果不同编号的后续随机流相互独立，则可以用不同路径的乘积估计条件平均偏差的平方。

- 不同编号的交叉乘积均值为 (S² − Q) / (K(K − 1))。允许估计值为负，不裁零。
- 无偏样本方差为 (KQ − S²) / (K(K − 1))。
- 两者相加严格等于 Q / K。两种估计同时保留，单位为概率平方。报告换算成百分点平方时乘 10000。
- 对单数和双数编号分别计算两种绝对值次序，检查有限重复的波动。这项检查不改变 K。

这项分解只用于判断多次续训的离散程度。重复模拟无法补充未见过的训练前缀，第二种配对也不能代表所有可能的配对。先取绝对值的主结果仍是原定 64 颗种子的单次事实路径估计。

## 完整性检查

从 013 每个批次的原始四格、014 的独立整数递推和原始汇总三处核对。检查每个位置 1 到 K 无缺失或重复，核对两种平均次序、分类、方向与首次不同行为。016 的全部位置另查首写入签名、相同 M 列、原有 144 个重叠位置逐路径结果、两种实际耦合及每条重排界。重复数相同的事件可按精确分子聚合。已计算的旧单元从不覆盖，额外验证可用现有实现独立重算对应编号。

## English reading note

Each repeated future starts from exactly the same paid write. A pathwise absolute gap can remain large even when signed gaps cancel across future draws. Taking an absolute value after averaging K draws can still overstate the magnitude of a conditional expectation. Cross-products of distinct draws and the unbiased within-position variance add to the empirical second moment. The extended grid reuses the planned subset and contributes no independent training seeds. The primary confidence interval and decision always use the original single-path grid.
