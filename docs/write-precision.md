# 精确评估与学习计算的舍入是两件事

在主结果可见后增加这项实现敏感性核验。原 014 针对同一套浮点训练规则，独立重建学得的表，再算给定策略的精确成功分子。这里问另一个窄问题。在完全相同的经验及更新顺序下，若把训练超参数和奖励的十进制数值视为准确有理数，贪心偏好、原随机数选出的动作和冻结概率何时会改变？

## 受控比较

- 原训练保留浮点语义。另用标准库分数从空表开始更新，学习率为 9/20，折扣为 97/100。奖励只有 −1/100、99/100、−101/100。若当前经验终止，最大后继值为零。对原经验序列的每一次更新，将原 Q 乘 1100，加上奖励百分数与后继最大值的 97 倍之和再乘 9 这一项，最后全部除以 2000。即 Q' = [1100 Q + 9(100 r + 97 V)] / 2000。始终精确比较最大值和全部平局，无近似相等阈值。
- 分开检查完整的 6000 步事实前缀、三个位置的额外写入及其后 512 步的四格记录。先用 014 的图和原随机数重建原来的浮点经验。输入分数复算器的是有序经验和原行为抽样，分数结果永远不会送回原训练器。对照原始科学身份、首写入、末表、轨迹与核验过的整数分子。
- 每次写入后核对该行最大动作集合。每个在线决策前，用相同探索分支和同一个选取数检查分数表是否会选择另一动作。探索率、探索随机数和候选顺序一律保持原来语义。这只改变 TD 的数值表示。首次候选集合不同、首次动作不同与冻结概率改变是三个不同的观测。
- 若任一臂或其事实前缀已经会选择不同动作，仍按原有训练经验继续做影子回放。首次选取不同动作后，对原记录上的分数计算只解释为数值压力测试。不能把这份离线结果声称为分数算法会实际生成的在线轨迹。对每个观察点明确标识到此时所有在线选择是否仍可复现。
- 各时距另以相同 600 进制分母计算分数表贪心策略的冻结成功率。核对每格整数分子、实质方向、数值零和大偏差分类。记录概率差的最大值、平均 |E| 及其变化。在相同训练记录上的算术检验既不增加样本也不修改原算法。若没有差异，也不外推到其他地图、超参数、精度或更长轨迹。

## 资源与版本

只用原开发计时种子 609991 和 609992 在三图测试完整链路。取较慢一颗及较大字节数，加上额外检查余量，按可用时间和容量 75% 以内选主清单前 64、32、16、8、4 颗中的最大档。无一档可行就单列本项未覆盖。每个单元一张地图、一颗种子、三次干预。各批可恢复。首次写入的工作量、6000 步锚点和后续影子更新分开列账。只保存紧凑记录和首个差异。使用本机运行编号 020，与原来的版本档案 020 相互独立。

## Reading note

This post hoc check treats the decimal learning parameters and rewards as exact rational numbers. It preserves the original experience tapes, exploration draws, candidate order and both update slots per step. We record any discrepancy in greedy sets, chosen actions and conditional frozen probabilities. After a first incompatible online choice, a rational table replayed on the original data only describes a numerical sensitivity test. This check never replaces the primary floating-point algorithm or the registered analysis.
