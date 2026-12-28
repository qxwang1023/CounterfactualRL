# 127 到 129 步之间发生了什么

这是看过 017 结果后增加的个例检查。第 128 和 129 步同样都有 12 个大偏差，平均绝对误差却由约 1.010 降到 0.877 个百分点。短图 610015 的 1500 步干预是一个值得核验的线索。沿用离线页原有的四个例子，全部核对两次写入。第 128 步仍是唯一主时距。

1. 读取完整 576 个位置在 127、128、129 步的有符号 E。对相邻时刻逐位置算 |E(h+1)| − |E(h)|，不先求有符号差的平均。将短图个例和其余 575 个位置对全体均值变化的贡献拆开。均以 576 为分母。保留所有零值。用总和与两次均值相减互相核对。
2. 对四个例子从原项目的地图、空表和原始 C1 开始。重建未受干预的前缀，逐臂收集真实与模拟经验。使用首行的写入和所属列的后续训练记录，分别重算四张表。先核对首步位置、所有首次分歧、账单、四个主时距的概率、有序训练记录和末表。
3. 与 017 的独立离散图分开，这次只调用原生环境的合法动作与单步转移。由起点按剩余时间展开每个可达状态。对给定表按每层先计算所有合法动作的后继值之和，再计算并列最优动作的后继值之和。两者分别乘 12 和 588，除以各自动作数再相加。终局成功的分子为 600 的剩余步次幂，其他终局为零。每次只读当前 Q 表。所有动作权重必须整除。四个例子每处重建 1025 次读数，每次四格。整个整数序列摘要必须与 017 一致。另以原生浮点前推、反推抽查相邻时刻和首次分开。
4. 仅保留相邻步及首次动作差的短记录，包括写入的状态、动作、目标、更新前后 Q、贪心集合及四格概率。通过同一时钟先看真实写入，再看模拟写入。比较每一格变化怎样叠加为 E 的变化。同一经验写进不同表也可能只改变其中一张表的贪心集合。只能据此定位具体路径上读数跳变的原因，无法推断删去某一次更新后的整段训练。

运行 `python tools/check_write_windows.py`。核验报告和四例短记录在 `.local/write-windows/`。可按例续跑。加 `--verify` 只重新核对已保存的收据和原记录。

## Reading note

We examine the local change from 127 through 129 after seeing the dense series. Every original position contributes equally to the change in average absolute gap. For the same four illustrations we rebuild the entire integer path using the original environment and independently summed action groups. Each real update and subsequent model update is checked in order. A jump can be localized in time without claiming an effect of deleting the update.
