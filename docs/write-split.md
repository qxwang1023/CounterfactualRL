# 用一组未来定误差方向，换一组计分

**仅作事后诊断。** 已看到 012 至 020 的汇总和四个图示位置。仍沿用 016 的 64 颗训练种子、576 个位置、两种配对、三个时距和每处 128 个编号。另对四例使用 018 的完整 8,192 对，单独列出。没有新增训练、独立种子或决策阈值。这个问题针对重复未来下的带符号误差，和[按单一路径取绝对值的主问题](write-protocol.md)分开。

## 为什么换组

令 eᵢ 为固定一处首写入后第 i 条路径的 D − F，μ 是在该处对未来取期望的有符号误差。逐条取绝对值再平均反映单条路径的误差。若先在位置内求平均再取绝对值，有限样本仍可能放大波动。例如 μ 为零，但抽到的路径均值恰好非零。

若用与 eᵢ 独立的另一组路径估计符号 s，则 s 取 −1、0 或 +1，给定前缀，s eᵢ 的期望为 E[s] μ，至多为 |μ|。用同一组未来估计方向和计分时，得到 |平均 e|，它的期望至少为 |μ|。两个不等式是在假设不同编号为独立同分布抽样的条件下，对重做抽样的期望而言。不能把一次计算的两个数当成 |μ| 的确定界、置信区间或精确估计。符号碰巧判错会给出负分，保留负分。若 μ 很小，有限样本可能很难判断方向。

## 核算约定

- 每处对奇数编号和偶数编号分别加总得 A、B。用奇组的符号计偶组得分，换边后再平均，即 (sgn(A) B + sgn(B) A) / n。再做逐条留一。记 S 为全体之和，每一条计 sgn(S − eᵢ) eᵢ，再取均值。只有精确整数和为零时符号才取零，所有编号都在分母里。这里的符号用于计算，报告实质反向仍用原 1 点门槛。
- 分开核对各位置的单条绝对值均值、均值的绝对值、奇偶交换得分和逐条留一得分。后两者都不会大于 |S| / n。奇、偶方向一致时奇偶得分等于 |S| / n，若方向相反则得分为负。另用符号变化处损失的绝对值重新累加，验证逐条留一的等式。按完整训练种子汇总和做 20,000 次配对百分位重采样，各位置分子与 016 对齐，前两项还必须复现原均值和区间，容差 10⁻¹²。
- 四个图示位置在 h=128 分开报告。对每个位置全部 8,192 条重复上述计算。另用最初 128 条的方向只给新增 8,064 条打分。每个位置的前 128 条须复现该位置在 016 的四项，合并值须对齐 018。所有比较都保留两种配对。
- 执行 `python tools/check_write_split.py`，结果写入本地 `.local/write-split/summary.json`。重算核对用 `--verify`。任何输入缺损或交叉核验不一致都中止这一项，不改变主分析。

## Reading note

When we compute |mean E| over future draws at a position, we use the same values to estimate the sign and to score its magnitude. Here each draw is scored with a sign learned from other IDs, by odd/even splitting and by leaving out the draw itself. Negative scores are retained. Conditional on the prefix and independent future draws, this signed score has expectation at most |expected E|. The plug-in absolute mean has expectation at least that quantity. A particular pair of observed scores is **not** an interval for the true magnitude. The full training seed remains the resampling unit.
