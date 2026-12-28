# 同一编号的两个在线差怎么比较

**事后精度复查。** 选例及扩展档位仍依照[个例方案](write-inspection.md)。016 完整汇总后看到，短图 610015、真实步 1500 在最初 128 对未来里，主配对和次配对的平均 D 分别为 −1.258 和 +2.295 个百分点。这是这批位置中唯一满足两边均至少 1 点且异号的均值。补充问题是这次反向在尚未计算的后续编号中是否稳定。所有四个原定个例接受同样检查。不得根据方向提前停止、加抽或更换例子。

## 理论对照

首选和次选配对保持每个在线臂的边际训练规律。M 列在相同编号下完全共用。R 只在候选元组不同时反转索引。均匀拒绝抽取的索引在反转后仍均匀，行为抽取的 53 位格点数在 1 至 4 个候选下也逐索引对称。给定先前的两臂历史，两种映射都保留 R 这一步的边际分布。因此在理想的独立随机输入下，每一列单独计算的期望相同。这一性质也适用于各列的线性组合 D、F 和 E。它不保证同编号的值相等，不保证取绝对值后的期望相等，也不保证有限次估计的符号相同。固定种子生成的伪随机序列不能替代数学上的独立性假设。

## 复算口径

- 先把原 1 至 128 号、仅新增的 129 至 K 号和合并的 1 至 K 号分开。K 来自 018 的资源定档。跟踪同一编号下两个配对的 D、F、E、|E|，使用原来的 128 步。以次配对减主配对。核对每条路径上 ΔD 等于原 RR 减换配对后的 RR，且 ΔD − ΔF 等于 ΔE。
- 标准误直接按同一编号的差值计算。对每组 n 个编号的 zᵢ = Dᵢ(次) − Dᵢ(主)，使用样本标准差除以 √n。另用两边的样本方差与协方差复算。两种方式的分子须在整数下完全一致。不能把两边当作独立实验。单独核对原 128 条与 016 的均值、合并后各量与 018 报告的均值和标准误，容差为 10⁻¹²。
- 所有新增编号每 128 条划为一个互不重叠的小组。分别统计小组内两个平均 D 都达到 1 点且方向相反的组数。只描述在同一前缀下每组取有限次平均时的波动。若没有符合条件的小组，也不推出概率为零。
- 这组精度检查没有新的训练种子。原位置是事后选例。后续编号和合并结果都不能当成独立的确认结论。运行 `python tools/check_write_case_pairs.py`，结果保存在 `.local/write-case-pairs/summary.json`。

## Reading note

Expected signed contrasts depend on the marginal distributions of the two columns. Absolute gaps can depend on the coupling. We pair each alternative result with its original result at the same future ID, then estimate the standard error of their difference. Covariance is retained. Separate reports cover IDs 1–128, later IDs alone, and all IDs together for the four previously selected illustrations. Groups of 128 later IDs show the variability of a finite sample at a given prefix.
