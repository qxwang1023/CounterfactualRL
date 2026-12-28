# 如何区别种子不确定性与数值精度

[主分析](replication-protocol.md)使用 20,000 次整种子配对重采样。独立程序用整数分子重算所有抽取的均值，再按原始的线性插值方法给出上下限。下面的计算只检查固定 20,000 次抽取给端点带来的数值波动，不会改变主区间和判据。

## 端点的有限抽取误差

设定观测到的训练种子后，对它们有放回抽样，得到一个条件分布。其真正的 2.5% 分位数是条件分布累计概率首次达到 0.025 的值。若重复次数 B 有限，排序样本只能近似给出这个分位数。

令 X 服从 B 次、概率 1/40 的二项分布。使用一开始计数的排序位置，取最大的 L 使 P(X < L) ≤ 1/80，并取最小的 U 使 P(X ≥ U) ≤ 1/80。将已排序的第 L 项和第 U 项作为下端点的数值范围。上端点使用镜像排序位置 B+1−U 和 B+1−L。独立程序以 40 的 B 次幂为共同分母，逐个累加二项权重。遇到离散分布的并列值，分位数及以下的概率至少是目标概率，严格低于分位数的概率至多是目标概率，界仍然成立。

在独立重抽的假设下，四侧出界概率相加至多 5%。这两个范围针对给定数据下、无限重抽时的两个百分位数，不反映重新训练一批种子的波动。不能据此缩窄报告的整种子区间。此诊断复用同一批抽取，不另选随机数或改变抽取次数。

## 不抽随机数的额外校验

另有[整数格点核验](../tools/replication_lattice.py)，用于约束给定 512 颗训练种子后、无限次有放回抽取时的两个百分位数。它从第 128 步的精确四格分子出发，以整颗种子的平均绝对误差 X 为单位。X 仍用概率表示。以下是计算细节，读者可以独立复算。

### 离散化和求和

写 10000 X = K + R，K 是向下取整得到的非负整数，0 ≤ R < 1。对当前 512 个 K 组成的经验分布写概率多项式，每个指数的系数为该格的样本比例。连续九次平方后，各项系数给出有放回抽取 512 颗种子时 K 之和的分布。每次平方都可以截掉指数高于 153600 的部分。由于指数非负，被截掉的项不会对更低指数产生贡献。这个上限对应均值 3 个百分点。若分位数落在截断处之外，上界会退回理论支持范围，不能将截断处当成分位数。

每项概率用 2⁴⁸ 为分母，首轮 512 个等权样本可精确表示。每次平方都将乘积系数向下舍入。系数均为非负整数，平方前分子总和至多 2⁴⁸，所以平方后每个系数至多 2⁹⁶。用 104 位一组连接整数，每一组都能保留完整乘积系数。把低 48 位去掉即得到向下舍入后的分子。

设任一被保留前缀的累计概率缺口至多 e / 2⁴⁸。两个独立输入各自的误差在卷积后合计至多 2e / 2⁴⁸，原因是另一输入的概率总和不超过 1。若保留 d 项，向下舍入合计损失小于 d / 2⁴⁸。由 e = 0 出发，逐轮取 2e + d 即可得到保守误差界。逐个前缀检查累计质量加上误差界何时可能越过 q，以及累计质量本身何时必然越过 q。这两个格点分别约束目标分位数的下界与上界。

每一轮只省去向下取整后系数恰为零的高次项，不动低次项的指数。省去零项不会改变下一轮整数乘积，已经计入累计界的误差仍保留。测试把 128 颗取值稀疏的例子与保留全部系数的结果逐项核对。

### 处理每颗种子被截下的小数

直接使用 0 ≤ R < 1，就可把 K 的均值分位数区间向上再扩一格。为缩小这个数值范围，另计算有限经验分布上 R 的精确均值 μ。对独立抽取的每一颗种子，R 仍在长度为 1 的区间内。任一指数加权后，R 的方差至多 1/4。中心化对数矩母函数在零处的值和一阶导数均为零，二阶导数就是这个加权方差。积分两次可知它至多是参数平方的 1/8。把 512 次抽取的对数矩母函数相加并取指数尾界，得到任一方向上均值偏离 μ 超过 r 的概率至多 exp(−2 × 512 × r²)。

取 r = 7/64，上界小于 exp(−12)，进而小于 (3/8)¹² < 1/100000。设 δ = 1/100000。以 K 的样本均值在 q−δ 处的分位数下界加 μ−r，得到 10000 X 的样本均值在 q 处的分位数下界。以 q+δ 处的上界加 μ+r，可得上界。论证只用尾概率相加，允许同一颗种子的 K 和 R 相关。最后与直接扩一格的区间求交，换算为百分点并向外取整到百万分之一点。

这是关于当前经验分布的确定性范围。它没有新增训练记录，也不会把 20,000 次抽取的主区间替换为另一组结果。格点核验的测试包括四颗种子的全部 256 种有序抽取、64 颗种子下逐项精确二项概率及 512 颗种子的非整数两值案例。

## 贡献集中度

第 128 步先计算每个位置的 |E|。用所有位置绝对误差之和作分母，分别查看最大单个位置、达到 5 点的所有位置、贡献最高的 1、5、10、25、50 颗种子的份额。种子贡献为该种子九位置的和。总量为零时不计算份额。所有位置均保留在主分析中。留一范围则是分别去掉每一颗种子后重新平均所得的最小和最大值。

## Reading the independent audit

The supplemental polynomial calculation squares the empirical mass function of rounded seed scores nine times. Downward rounding gives lower probabilities with a bounded cumulative deficit. Nonnegative exponents let the calculation discard the upper tail without contaminating smaller sums. An explicit bounded-variable tail inequality controls the dropped fractions of a grid cell. These are deterministic bounds for the ideal conditional bootstrap quantiles, with no additional draws or training.

Run `python tools/audit_replication.py --json` to see the exact integer checks and both diagnostics. The Monte Carlo brackets bound numerical uncertainty in the two conditional bootstrap quantiles, given the observed training seeds. They reuse the registered 20,000 resamples. Only the original paired seed interval governs the decision. The share from positions with errors of at least five points and the cumulative shares from the top training seeds describe concentration without trimming the sample.
