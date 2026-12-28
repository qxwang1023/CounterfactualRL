# 同一个前缀，哪一颗种子会主导平均误差

这是一项事后核算。制定时已知道主表、原次配对、原预抽 16 颗的复验值、单流抵消与随机字诊断。扩展到 64 颗种子的 016 已定档并开始采集，尚未读取扩展结果的统计量。推断和建议仍只使用[事前协议](write-protocol.md)的主结果。

## 两个观察尺度

当前主表中，610015 对平均绝对误差的贡献占 23.49%。这一数值是对一个特定未来的描述。原先按顺序每四颗取第一颗的复验并未抽到它。扩展后可以核对以下问题。

1. 先在每个位置按未来编号平均逐路径绝对误差。再在每颗种子内等权平均九个位置。计算 610015 的贡献份额、排名、留一及全部种子中最大贡献，检查原来显眼的种子在条件平均后是否仍突出。原来九个位置分别列出。并列排名取并列者的最小名次，展示最高者时按种子升序。
2. 将每个未来编号下所有位置的单条结果汇成一张平衡表。每张表仍是 64 颗种子。报告每张表的平均绝对误差、超过 1 点的表数、最大贡献、610015 的最高贡献次数和大误差数分布。所有位置都沿用各自的同一训练前缀。同一个编号在不同位置使用不同的具名随机流。只描述 128 张表之间的条件波动。这些表不能当成新的训练种子，也不是主区间的重采样。各位置重抽未来不保留主轨迹中前一处续训与后一处前缀的嵌套关系。
3. 分开计算两种实际随机耦合下的 D、F_M、F_R、F、逐路径 |D − F|、两种单流绝对误差、相互抵消、数值零、大误差、两条锁流都为零却有在线差的频率。按[同一套门槛](write-pairing-audit.md)判断方向与漏掉的在线差异。三个时距分开，不合并重复路径。按相同的地图、种子、干预和未来编号两两比较。另列只属于扩展的 48 颗种子与预选的 16 颗，避免把重叠者重复计算。

## 怎样独立核算

使用 016 原始记录的六个整数分子。按明确的字节宽度逐字段解码，检查摘要、位置、编号、前缀和重复数。两种配对共用 MM、RM。跨地图以 600 的最大时限次幂做共同分母，先累加整数再转概率。逐个位置核对两种取绝对值的先后顺序、误差方向与大偏差计数。全体和预抽子集分别与已有实现交叉比对，包括所有原时距中存在的量。额外核对两种配对的 M 列效应和大偏差的身份迁移。单个记账错误触发停止复查。即使扩展的均值或描述性区间位于关注线一侧，也不会修改主判断。

## English note

We compare the contribution of the originally most influential seed with its contribution averaged over fresh paired continuations. We also form one descriptive grid per future label. Each grid shares every training prefix with every other grid. Future labels use distinct streams at different positions and do not reproduce dependencies between nested prefixes on the original factual trajectory. Their dispersion is conditional on the prefixes. It is not a confidence interval over new training seeds. The expanded 64-seed grid already contains the planned 16-seed subset.
