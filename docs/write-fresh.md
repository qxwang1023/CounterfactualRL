# 换一条未来后，原记录能说明多少？

**事后补充，独立于主对比。** 主表和预选重复结果可见，016 全位置采集中。本页固定另一种问题，以免在结果出来后挑选预测对象。主问题仍是在原来同一对路径内，锁定后续数据对在线效果的误判。以下比较故意把给定记录与要解释的路径分开，专门衡量把一次记录上的结果带到其他随机路径时的误差。

## 固定输入和比较对象

仅看 128 步。对每个原来位置，取 012 的 F_M、F_R 和 F，固定这三个数不再重估。另列原来的在线差 D 和常数零。前者表示直接沿用一次真实在线分叉的差，后者帮助判断绝对误差是否主要由许多零值决定。它们都不用于在线选动作或承诺收益。对次配对同理，用 013 的单次结果与 016 中对应的次配对比较。

在原位置的同一首笔干预后重抽 K = 128 对未来。只从重抽得到的四格取在线差 Dᵢ。每个固定的原记录数值 x 对照以下三种量。

|比较|每个位置的量|可以回答|
|---|---|---|
|原路径|\|D − x\||原结果能否解释配对的那一条在线实际路径|
|新路径逐条|平均ᵢ \|Dᵢ − x\||把同一个数用于别的路径会偏多少|
|新路径平均|\|平均ᵢ Dᵢ − x\||与这 128 对未来的均值相距多少|

这里所有 x 都固定在原记录上，**不随 i 改变**。在另一份[重复未来报告](write-futures.md)中，每次 i 都用自己的 Fᵢ 去对照自己的 Dᵢ。两者含义不同。新路径均值仍有有限次抽样误差。新路径逐条误差也包含未来本身波动，不能全归给锁流。

## 核验和统计

- 从 014 核对原输入整数分子，读取 016 的原始整数、原前缀和路径编号。两种配对的固定 F_M 必须相同。原配对 x = F 的原路径绝对误差必须复现主指标。新路径平均的绝对误差不可大于新路径逐条的绝对误差。
- 两个原配对分别列出全 64 颗训练种子和其中预先选过的 16 颗，三图三位置不变。分开统计新路径的实质在线差数量、双边均达 1 点的机会数、异号次数、实质在线差而 x 小于 1 点，以及逐条误差达到 5 点的次数。机会为零时不计算条件比例。
- 误差按位置再按训练种子等权。描述性 95% 区间重用原设定的 20,000 次整颗种子重采样。与常数零和原 D 的差采用同一组抽样下的成对差。即使读数明显，该补充也不重定主阈值、不增加新样本或选择新的训练方法。
- 运行 `python tools/check_write_fresh.py`。核对凭据放在 `.local/write-fresh/summary.json`，重复核对用 `--verify`。

## Reading note

We freeze one value from the original continuation and assess it on new online effects from the same intervention. This differs from recomputing a fixed-record contrast separately for each new continuation. A single online contrast and a constant zero provide two descriptive comparisons. Absolute error against individual new outcomes includes their variation. Error against their finite mean retains Monte Carlo uncertainty. These results do not change the primary decision rule.
