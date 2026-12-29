# 只把 M 跑到筛查时点

[English](#stopping-m-at-the-screening-clock) · [主协议](screen-protocol.md) · [条件计数](screen-counts.md)

## 为什么还要一种实现

生成正式样本时，M 训练到 6,000 步，便于用原训练锚点核对整条记录。主筛查只取指定的 128 步。还可以倒过来检验信息边界。在训练尚未产生下一步随机数时，能否已经算出完全相同的筛查输入？

这项工程核验沿用注册的 512 块、其中 64 个诊断块、同一组名额与已经封存的队列。它不增加训练样本、修改排序或参与主区间。所有比较只涉及 M 侧。实现见[流式生成](../tools/screen_prefix.py)、[逐块校验](../tools/check_screen_prefix.py)和[边界测试](../tests/test_screen_prefix.py)。

## 保留有差异的行

只让 M 选择动作。真实步、重置、2,048 槽环形缓存和每次已付查询都按原次序推进。在干预步的真实更新之后，先取两张表共同的来源经验。M 用模拟答案更新，另一列用该来源真实经验更新。首次写入之后，这两列收到完全相同的 M 经验。

用一个字典保存另一列与 M 数值不同的行。每次更新前，字典中缺少的行表示数值逐项等于 M。对于相同的经验，若当前行和后继行均相同，则目标、误差和写回值也相同。只做一遍更新即可。否则用各自更新前的值独立计算，写回后整行相同就移除。这个归纳保持了两张表的全部数值，包括分数为零的行。没有按容差合并近似相等的值。实际行为动作之前的两个最佳列表仍须逐项比较。

在每个 t + h 立即交出不可变的概率整数和可见菜单。主块只需 h = 128。诊断块还在 16、64、256、512 步交出结果，每次都在继续训练之前交出。最后一个窗口结束就停。一个单元测试在每个交付点限制三个随机流的调用次数。若提前读取下一步，即使丢弃了读取结果，也会触发失败。

## 只重算可能受影响的冻结状态

按离起点的步数从小到大给地图状态编号。同一格子、不同剩余时间是不同状态。每条边的终点编号更大。先从末端精确得到 M 的各状态后缀成功计数。另一列的重算从最佳列表不同的状态开始，按编号从大到小进行。

1. 用该状态的新动作分布和已定案的后继计数计算新值。每步 600 份，探索分 12 份，利用分 588 份。
2. 计数有变才通知直接前驱。未变化的值传给任何前驱都没有区别。
3. 多个后继可以共享一个前驱。只入队一次，编号次序保证出队前所有后继都已定案。

这个方法也覆盖两个后继的变化在起点恰好抵消、或最佳动作变化但成功率不变的情形。工作量记录中的写入次数和重算状态数描述运算范围。字典、队列、菜单比较、构图和进程启动仍耗时，不能从少算的行数直接推出墙钟加速比。

## 如何复核

使用项目根目录与登记的 CPython 3.14.6。省略可选参数只检查证据的输入散列、块覆盖和计数自洽。重放时先独立生成前缀，再比对封存的差值和动作菜单。接着把四列送入相同的隔离排序器，逐组比对完整决策摘要。另一个[独立计数器](../tools/check_screen_math.py)可不使用排序器重建所有队列。

```text
python -B tools/check_screen_prefix.py
python -B tools/check_screen_prefix.py --block 0
python -B tools/check_screen_prefix.py --block 271
python -B tools/check_screen_prefix.py --all
python -I -S -B tools/check_screen_math.py --blind
```

公开复算会检查每块前缀摘要，包含两列的整数概率、重置数和菜单。只在保留原始 031、037 记录的本机才能加 `--local`，直接比对这些原始列。重放不读取任何 R 在线真值。

## Stopping M at the screening clock

The registered generator also produces a full M training anchor. An independent implementation tests whether the observed features can already be emitted at the designated clock, before the next behavior, address or proposal draw. It reuses the same 512 blocks, including the 64 diagnostic blocks, and checks the sealed queues. It introduces no new observations or ranking choices.

Only M acts. After the common ticket, store only the rows on which the other table differs. When both the current and next rows agree, applying the same observation must produce the same update. Otherwise compute both writes using the respective old rows. Drop an entry only after exact equality. At each requested horizon the generator yields an immutable frame before advancing. A test caps each stream at that precise point.

Compute the M suffix success counts on the time-expanded graph. For the replay column, start at changed greedy lists and work in descending topological order. Notify parents only if the integer value has changed. All affected children finish before a shared parent is processed. State and write counts measure work avoided in the second column. They do not establish a wall-clock speedup.

The commands above verify the ledger, regenerate a main block and a diagnostic block, or replay all blocks using CPython 3.14.6. The public checks bind the signed gap, menu order, frame fingerprints and every decision to the sealed commitments. Adding `--local` requires retained M receipts for a direct comparison of both numerators and reset counts. No online R outcome is needed.
