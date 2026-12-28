# 同一前缀重复续训的区间如何复核

主研究和预选重复的点估计已有独立核算。补充复核针对另一处可能出错的环节，即重复路径是否意外充当了独立训练样本。此项在看过预选结果、全位置重复仍在采集时制定。完整的 64 颗种子包括预选的 16 颗，两者分别验算。

1. 从 016 的整数记录读取每个位置、每个未来编号的六个不同成功分子，核对前缀和重叠编号。将三张图通分，再按原三个时距、两种配对和配对之间的逐编号差分别求和。预选子集取原步长每四颗中的第一颗，只比对原来的 128 步和首选配对。每个位置有 128 条未来，每颗种子有九个位置。
2. 用直线上每个切分点的两侧计数重新求配对界。固定切分点后，设左右两列各有 n 个观测，其中落在切分点及其左侧的分别有 a、b 个。同序排列有 |a−b| 对跨越切分点，反序有 min(a+b, 2n−a−b) 对跨越。所有跨列的两两组合有 a(n−b)+b(n−a) 对跨越。将每个相邻取值区间的长度乘以跨越数再累加，得到三种距离和。
3. 对同一位置带符号的逐路径误差 e，逐条加入新值并累加它与所有旧值的乘积和、差的平方和。前者除以无序对数，后者除以两倍无序对数。分别核对不同编号的平均乘积与样本方差。保留有限样本中负的乘积均值。
4. 用与原统计相同的起始种子和独立书写的拒绝采样代码，生成 20,000 组种子索引。每一组抽满 16 或 64 个索引，三图、三个位置、全部未来和两套配对一起移动。点估计与重采样先保留整数和，最后按 1/40 和 39/40 的有理秩做线性插值。核对所有已报区间的两个端点、总体与逐图均值、每个位置的值。容差 10⁻¹²。
5. 任何一处不合均保留原记录，标明对象并暂停解释。不因二次核算而改变 1 个百分点关注线、主区间或样本。工具只读已有观察并打印核对凭据。运行 `python tools/check_write_repeat_intervals.py`。

## Reading note

The independent check uses the six integer numerators per paired continuation. A cumulative-count identity verifies the rearrangement bounds. Pairwise products and squared differences check the two moment estimates. A separate implementation resamples whole training seeds with exact integer sums and rational percentile ranks. Repeated paths stay together with their map and intervention. The planned subset is already part of the full exploratory grid.
