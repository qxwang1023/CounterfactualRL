# 两种锁流误差为什么可能抵消

本页是主表和预抽复验汇总可见之后的核账计划。沿用原有四个时距、种子、实质方向线和数值零。计算只用于检验解释和实现，不增加主指标或样本，也不对后验子组作确认性检验。

## 只看误差的符号

令 e_M = D − F_M = RM − RR，e_R = D − F_R = MM − MR。原来的 E 是两者平均。若各看一条后续记录，则两个绝对误差的均值为 A = (|e_M| + |e_R|) / 2。A − |E| 是两种误差平均时抵消的量。

- 两项同号，或至少一项为零，抵消量是零。
- 两项异号，抵消量是两项绝对值中较小的一个。逐位置用整数分子检查这条恒等式，再等权汇总。
- F_M 与 F_R 异号和 e_M 与 e_R 异号是两个问题。例如在线差 +10 点，锁 M 为 +9 点，锁 R 为 +11 点，两种锁流结果都为正，而两种误差方向相反。
- 两条固定记录均给零、在线差很大时，两种误差同号。即使两条锁流之间完全没有抵消，逐条锁定也可能都漏掉了同一个差异。

用 `python tools/check_write_cancellation.py --compact` 在归档中核对数字。完整本机记录可另加 `--integer`，用独立程序重建的 014 整数分子重新分类，逐位置检查浮点与整数结果。省略 `--compact` 可查看分图统计和抵消幅度较大的位置。

## 日后随机数从哪里开始不同

只比较给定分支、给定用途内的随机字。原行为决策每个真实步取两个均匀数，分别用于选择探索或利用、再在相应候选集中选动作。候选数不同不会增加这两次抽取的次数。次配对只在两个候选元组不同时反向索引。测试用单调边界二分法计算 CPython 的 53 位均匀数在每个索引所占的格点数，检查 1 至 4 种候选反序以后每个动作的概率保持不变。替代动作则采用拒绝采样。

对原 576 个位置，在新生成的 M 事实轨迹上记录每次替代抽取用到的完整 32 位随机字。按 M 的实际消耗切段。只将本段的高位字提供给 R，R 提前接受则不使用本段剩余字，用尽仍拒绝则从独立溢出流取字。另用第三段代码直接检查每个词的高位接受门槛和每次实际选择，检查插入身份、计数、动作顺序与全部经验摘要。记录候选长度不同、R 提前接受、R 需要额外取字的首次时刻和累计次数。特别核对大误差出现之前两侧是否已发生随机数消耗差异。

交换先取字的臂时，按 R 的原生消耗切段。任何一次配对若本来就没出现提前接受或额外取字，交换锚点理应得到相同的后续记录。对于出现过消耗差异的轨迹，这种差异是以后两种配对产生不同结果的可能条件，无法单独识别偏差来源。对 019 实际覆盖的每条路径检查这条必要条件。不得按消耗或结果筛掉任何原位置。

## Reading note

The absolute error of the mean fixed-record contrast can be smaller than the mean of the two separate absolute errors. Only errors of opposite sign can contribute to that reduction. The signs of the two fixed-record contrasts answer a different question. Checking random-word consumption also distinguishes a different action drawn from the same random input from a shift in the number of inputs consumed. All checks here reuse original positions after the main results became visible.
