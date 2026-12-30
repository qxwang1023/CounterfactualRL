# 024 · 名额瓶颈与重抽误差

[English](#capacity-and-resampling) · [补充登记](../config/quota-robustness.json) · [主方案](quota-protocol.md) · [手算分歧](quota-example.md)

这三项描述性复核登记在正式观察前。只用原来的八种子整块和 5% 档，不新开训练、追加实审或改动主问题。主判断由预先指定的 20,000 次配对重抽给出。

在项目根运行下列命令，核对公开的 `config/quota-diagnostics.json`。首条从普查表复算，第二条独立重排所有地图子集并按末次抽中的块计算分布，第三条可选，用直接卷积再核一次，约需数分钟。每一项净增量都保留块间差值频数、全部有效总差频数的摘要和非零尾部的 12 位有效数字。百分位区间与主登记区间之差按精确分数保存。

```sh
python tools/quota_robustness.py
python -I -S tools/check_quota_robustness.py
python -I -S tools/check_quota_robustness.py --convolve
```

### 地图和时点各自卡住多少名额

给定已买的 K 席，用完整普查回答一个事后问题。如果只知道每组的席位数，哪怕能在组内直接挑中真例，最多能找到多少？在每个块、每个组分别取真例数和席位数的较小值，最后相加。整块、同地图、同时点、同场景、同场景同标记的上限分别记为 B、M、T、S、C。实际命中为 H。必有 B ≥ M ≥ S ≥ C ≥ H，且 B ≥ T ≥ S。

- 先固定地图，再固定时点，代价依次为 B − M 和 M − S。
- 先固定时点，再固定地图，代价依次为 B − T 和 T − S。
- 地图的平均增量是 (B − M + T − S)/2，时点是 (B − T + M − S)/2。两者正好合计 B − S。之后还有固定标记损失 S − C 和层内排序损失 C − H。

比如只有两席，分别在短图早期和中图晚期。真例恰好在短图晚期和中图早期。分别只锁地图或只锁时点都能找到两个，两者一起锁却一个也找不到。这里两个顺序揭示了联合约束，平均增量各一。它是损失的对称分账，不能据此声称哪种策略一定能把这些名额换回来。

### 地图变化时重新分配

原计划的逐图剔除只调整统计范围，已占的席位照旧。另将三张图分别保留一张、两张或三张，共七种非空组合。每个块只用保留地图上的候选重新算 ⌊N/20⌋，然后重新分配。块、场景签和候选相对顺序保持不动，历史权重不重训。删掉整张图不会改变其他场景内的标记数和逐席优先级。故在每条完整队列中只保留相应地图，再取新前缀，必须和从零重算一致。这条恒等式一般不适用于删掉场景内的一部分人选。

### 准确计算重抽分布

这里用 n 表示块数，每块观测到的成对净命中为 dᵢ。把最小值 m 平移到零，构造 F(x) = Σᵢ x^(dᵢ−m)。有放回抽取 n 块的有序结果共 nⁿ 种。G(x) = F(x)ⁿ 中第 j 项系数是总净命中等于 j + nm 的次数。全程用整数。记 F、G 的系数分别为 a、g。由 F G′ = n F′ G，可逐项计算

`g₀ = a₀ⁿ`

`j a₀ gⱼ = Σᵢ ((n + 1)i − j) aᵢ gⱼ₋ᵢ`，其中 1 ≤ i ≤ min(j, deg F)。

总额为零的重抽全由零预算块构成。若存在 z 个这样的块，从总净命中为零的次数中扣除 zⁿ。只要总席位为正，净命中和每百次增量必定同号。若各块同为正 K，再按 100/(nK) 缩放，用主方案的线性插值规则在完整有序结果中取百分位。若 K 不齐，就只报告符号概率。比如两块 d 为 −1、1，四种总差为 −2、0、0、2。两块席位不同也不影响这三个符号的概率，但不能给整数总差套一个固定分母。

额外看更新历史、换为标记条件平滑率和递减名额各步的命中变化，以及新精排与两种廉价对照的差。把两条顺序的分配增量和排序增量各自平均，两者之差“排序减分配”正好等于 `history_p − quota_flag`。这些比较均为补充诊断。精确计数仅消除重抽次数有限造成的数值波动。它无法消除训练样本的不确定性。各方向的比例没有原假设检验或后验概率的含义。

## Capacity and resampling

The [supplement](../config/quota-robustness.json) fixes these descriptive checks before prospective observation. Keep the same eight-seed blocks and the 5% rate. The registered 20,000 paired draws still determine the conclusion.

The commands above check `config/quota-diagnostics.json` from the portable census, then independently rebuild map allocations and count resamples by conditioning on the last draw. The optional direct convolution can take several minutes. Each contrast retains the block histogram, a digest of every nonzero valid coefficient, sign shares to 12 significant digits and exact rational differences from the registered intervals where applicable.

**Constraint order.** For each block and group, count the smaller of the selected seats and true targets. Sum these counts over groups and blocks. Let B, M, T, S and C refer to grouping by block alone, map, intervention time, scene and scene with flag. Observed hits are H. Map-first losses are B − M then M − S. Time-first losses are B − T then T − S. The averages (B − M + T − S)/2 for map and (B − T + M − S)/2 for time add to B − S. S − C measures the extra flag constraint and C − H the final ordering loss. These are oracle ceilings.

For example, put two seats on early short and late medium. Put targets on late short and early medium. Either map or time counts alone permit two hits. Fixing both permits none. Each constraint accounts for one loss on average over the two orders. A particular alternative policy might recover neither.

**Map subsets.** The registered omission accounting leaves spent seats in place. Separately, retain each nonempty subset of maps, recompute ⌊N/20⌋ per block, and replay all decisions with fixed scores, priorities and tickets. Removing entire maps leaves every surviving scene's flagged count and seat priorities unchanged. Filtering the full orders and then taking the new prefix must agree with fresh allocation. Removing arbitrary candidates inside a scene need not have this property. These seven comparisons use census outcomes offline.

**Complete bootstrap counts.** For n blocks with signed paired differences dᵢ, set m to their minimum. F(x) = Σᵢ x^(dᵢ−m) represents one draw. In G = Fⁿ the coefficient gⱼ counts ordered draws with total j + nm. The identity F G′ = n F′ G gives the integer recurrence above. If z blocks have zero seats, exclude zⁿ draws from the zero-difference bin. Report sign probabilities among valid draws. If every block has the same positive K, convert each sum at scale 100/(nK) and apply the registered interpolation at the full multiplicities. With unequal K the signs remain meaningful but the fixed scale fails. For instance, two blocks with differences −1 and 1 have sums −2, 0, 0 and 2.

The ancillary contrasts trace updated history, conditional smoothing and marginal priorities, then compare the new precision rule with two cheap alternatives. Mean ordering gain minus mean allocation gain equals `history_p − quota_flag`. These checks isolate Monte Carlo error in the empirical bootstrap. Training sample uncertainty remains. The sign shares do not represent null p-values or posterior probabilities.
