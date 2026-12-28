# 剩余位置的同写入回归验收

019 按已有开发计时和预算选择了前 32 颗训练种子，覆盖 288 个位置。换用 R 决定随机字消耗的影响只在这组位置统计。最后两小时的补充回归验收使用其余 32 颗训练种子，每颗的三图和三个干预位置全部保留。此项只问两个相同程序能否在相同输入下保持相同。它不运行交换锚点的 M 与 R 对照，也不拓宽该项统计范围。

- 从未干预的 C1 重建每个前缀，在分叉处给双方同时选择 M 写入，再重建两边都选择 R 写入的控制。检查后续 512 个真实步，包含不同的待结算回合边界和缓存回绕。每步均比较全部 Q 行、偏好、随机状态、缓存、覆盖、计费和环境。
- 两种控制均须全程没有首次差异，各自两条训练记录相同，四个末表相同。任一时距四个概率严格相同。M 控制还要对照原 M 实际序列、末表与各时距概率。
- 对 R 控制单独写一个原生抽样的单臂复算。用独立整数状态图和原生随机数索引，从头还原行为、来源和替代提议的消耗。在事件时丢掉已支付答案，写入原样本。续训后不借用任何其他臂的随机字。用完整的有序训练记录、末表和四个成功分子核验 R 控制。只有概率换算允许 10⁻¹² 误差。
- 每个单元为一颗种子和一张图，单写锁、时间、内存和停止规则不变。单元缺失时不得报告全覆盖，单元不一致时先保存恢复位置。运行 `python tools/check_write_identical.py collect`，再用 `verify` 检查本机 `.local/write-identical/` 的收据。此项不修改原始训练记录。

## Reading note

The swapped-anchor study covers the first 32 seeds under its fixed budget rule. The separate acceptance pass checks only identical first writes on the other 32 seeds. A standalone learner with its own native random stream verifies the R/R control. These engineering checks are outside the swapped-anchor estimates and add no training seeds.
