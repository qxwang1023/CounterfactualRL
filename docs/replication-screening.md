# 漏报比例的分母也会变 · Uncertainty in screening rates

这项补充检查只使用 022 的新训练种子和第 128 步的四格整数分子。它在[事前方案](replication-protocol.md)锁定后加入。主分析仍只用每位置先取绝对值的平均误差和原先的整种子区间判断是否低于 1 点。

## 比例如何计算

设某颗种子的九个位置中有 b 个符合观察条件，有 a 个同时出现关注的现象。表中比例为所有种子的 a 之和除以所有种子的 b 之和。一颗种子可提供不止一个位置，也可能没有符合条件的位置。比如甲贡献 1 / 1，乙贡献 0 / 4，丙贡献 0 / 0，合计为 1 / 5。直接平均有分母的两颗种子会得到 1 / 2，这回答了另一个问题。

|字段|分母 b 的条件|分子 a 的附加条件|
|---|---|---|
| `miss` |在线差绝对值至少 1 点|对称锁流差绝对值不到 1 点|
| `large_miss` |在线差绝对值至少 5 点|对称锁流差绝对值不到 1 点|
| `both_zero` |在线差绝对值至少 5 点|两种单流差都在数值零的范围内|
| `reversal` |在线与对称锁流的绝对值都至少 1 点|符号相反|

按绝对概率差不超过 10⁻¹² 判断数值零。两个单流差可以互相抵消，所以对称锁流差为零不能代替双流均为零。四个比例的分母都是符合条件的位置。只有整颗训练种子参与重抽。一次抽取从 512 颗种子中有放回取 512 次，带上每颗种子的 a 和 b。按原有次序和同一随机种子抽取 20,000 组，先求总数之比，再按原百分位插值规则汇总。若某组分母为零，只跳过该组的这个比例。单独记录有效组数。

## 有限经验分布上的精确检查

可以不依靠随机数，直接数清有多少个有序的整种子重抽结果落在某个比值上。对于 n 颗种子，令 f(i,j) 为贡献 i 次命中和 j 个符合条件位置的种子数。用二元多项式 F 表示这个直方图，其中 x 的指数代表命中数，y 的指数代表分母。H = Fⁿ 的系数 H(a,b) 正是总数为 a 和 b 的有序抽取次数。全部 nⁿ 种有序抽取等权，包括重复的种子编号。

这里每种筛查条件都存在分母为零的训练种子，所以 f(0,0) 为正。先令 H(0,0) = f(0,0)ⁿ，这部分抽取没有定义比值。对 H 求 y 的导数，乘以 F 和 y，得到 F · y H′ = n H · y F′。比较 xᵃyᵇ 的系数，得到 b 大于零时的递推式。

~~~
b f(0,0) H(a,b) = Σ [(n+1) j − b] f(i,j) H(a−i,b−j)
~~~

只对 j 大于零的种子类型求和。越界项为零。按 b 从小到大计算，逐项要求整除且结果非负。把同一个分数 a / b 的次数加总，用 nⁿ − H(0,0) 做条件分母。小例见[穷举测试](../tests/test_replication_screening.py)。

核验器可以在全部次数算完前得到精确的分位数。将还没计算的抽取质量分别全部放在 0 和 1，二者给出分位数的上下界。只有当两端分位数各自的界都相等时，才报告精确值。超过预设计算范围仍不能确定时直接报错。结果中的 `through` 是已经累加到的分母，`remaining` 是尚未枚举的条件概率质量。分位数按累积概率首次不低于 2.5% 和 97.5% 的比值定义。

这项检查针对给定数据的经验分布。有限的 20,000 次重抽使用插值，理想分布的分位数可恰好落在一个跳点，两者的端点可以不同。它们共享训练样本，也都无法生成未曾观测的异常类型。仅用作漏报和反向比例的描述，没有额外的通过门槛。

## Reproduce the rates

Run `python tools/replication_screening.py --json` in a public copy. The [compact result](../config/replication-screening.json) includes four ratios, their distinct contributing seed counts, the number of eligible positions per seed, leave-one-seed limits and the paired percentile intervals. The histogram rows are [hits, eligible positions, number of seeds]. Each draw totals counts from whole seeds before division. Empty-denominator draws contribute no estimate for that rate.

For each rate, an integer recurrence counts the ordered seed samples for each numerator and denominator. The program checks both empirical quantiles by putting all unresolved probability first at zero and then at one. It stops only if both endpoints are identical under those extremes. These exact inverse-CDF quantiles refer to the observed seed distribution, conditional on a positive denominator. A finite 20,000-draw percentile interval uses interpolation and can have different endpoints.

The additional check concerns missed online effects, missed large online effects, two numerically zero locks on a large online effect, and opposite signs when both estimates reach 1 point. It leaves the primary endpoint, its resampling procedure and the 1-point decision unchanged. See [findings](replication-results.md) and [numerical tables](replication-tables.md).
