# 只换一步行为随机数，漏报还在吗？

[English](#change-one-pair-of-behavior-ranks) · [单步方案](../config/screen-witness-plan.json) · [案例抽取](screen-cases.md) · [枚举](../tools/screen_witness.py) · [公开核算](../tools/check_screen_witness.py)

这项探索在正式抽查完成、独立普查进行时加入。只对原有个例清单去重后的全部位置做计算，不增补训练种子、修改抽查名单或改变预登记检验。案例依照结果选出，下面的条件概率只解释各例。

## 一个动作能代表哪些数对

固定已经看见的 M 动作、首写快照和非行为随机流。在后续第 h 步，将决定探索与否和菜单下标的两个随机数一起替换。其余 127 步用原数对。保留替换后仍然产生原 M 动作的所有格点。

同一个数对也决定 R 的真实动作。第 h 步之前没有变化，因此可以从原在线 R 轨迹取得**当步决策前**的状态、合法动作和最佳动作。若早已分开，R 的合法动作甚至可能与 M 不同。这项分析需要真实 R，不能参与事前排序。

1. M 的兼容区域分为探索和利用两个矩形。每个坐标有 2⁵³ 个格点。按 R 的对应菜单把每个矩形进一步切开。
2. 同一 R 动作的各块面积相加。每种正面积动作取第一块的左下角作为代表，探索在前。保留原动作作为自检。
3. 每个代表从首写开始重新运行 128 步。两套实现都要得到同样的首个分歧、最终表和整数成功率。原训练器还核对 M 的每步真实与模拟经验、缓存槽、插入时点和账单。
4. 同一 R 动作一旦选定，当前真实转移随之确定。后续行为数、槽位流、模拟提议字和溢出流固定，当前数对的具体值再无作用。因此每个代表都覆盖一组完全相同的线上结果。

用某一步会改变标签的面积除以该步全部兼容面积，再等权平均 128 步，得到“均匀挑一步、在该步均匀重抽”的精确翻转概率。各步的兼容数目不等，不能把所有分子相加再除以所有分母之和。输出保留精确分数的十六进制分子和分母。翻转以 |D| ≥ 5 点判定，方向相反但仍超过阈值的情形不算翻转。

## 一条完全不分开的路径

沿 M 记录分别更新 MM 和 RM。在每步决策前，检查原数对会不会让两张表选出不同的动作。只在这一类步骤用双方都兼容的探索数对替换原数对。由于探索率始终为正、两臂处在同一状态，总能选出一对。

如果要求每一步都选相同动作，每个上述冲突都必须消除。在原配对下，共同动作还意味着真实经验、C1 槽位来源和模拟答案相同，重置同步。下一步仍在这两张表上比较即可。于是冲突数是**使整条动作序列相同所需的最少替换步数**。再次在线运行这条路径，必须得到 D = Fₘ。

这个最少步数针对动作完全相同。若一个真实目标只替换一步就不再达线，改变标签只需一步，即使仍有很多动作不同。若枚举中没有单步翻转，也不能排除多步联合作用。原训练种子和实际数对决定的结果没有歧义，替换实验只说明删去行为随机数后，相同可见 M 记录允许怎样的反事实路径。

## Change one pair of behavior ranks

This exploratory check was added during the independent census, after the paid audits. It uses exactly the deduplicated illustration roster. It does not change the registered test, sample, queues or budget.

Hold every M action fixed. At exactly one of the next 128 steps, replace the two behavior ranks with another pair that produces the same M action. Retain all other behavior draws and all non-behavior streams. The R path up to this step is unchanged. Its actual pre-action menu can therefore be used in this **post-reveal** analysis, including when its legal list differs from M’s after a previous split.

Partition the compatible M rectangles for exploration and exploitation by the R action. Group pieces giving the same R action and count their integer area. Run a representative lower corner for every positive-mass action, including the original one. Once this step’s R action is fixed, all later states and updates are determined by the unchanged streams. Run both learners through the entire horizon and check the M tape, physical slots, insertion clocks, bills, end tables, first split and exact frozen scores.

For each step, divide the area changing the label by the compatible area. Average these 128 ratios with equal weights. That is the exact probability of crossing the absolute five-point threshold when choosing a uniform step and a compatible pair at that step. Pooling rank counts across steps would give a different law. The exact numerator and denominator are stored in hexadecimal.

Finally, follow both tables on M. Whenever the original pair would produce different actions, substitute a shared exploration pair. Positive exploration guarantees such a pair. Each substitution is necessary for *identical actions throughout*, and together they suffice because C1 shares the insertion, replay source, simulator proposals and reset until a split. The resulting online gap must equal Fₘ. Changing the target label alone may take fewer substitutions. All cases are selected illustrations, so these laws describe their own sensitivity only.
