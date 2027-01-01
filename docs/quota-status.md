# 024 · 5% 复核研究进度

[English](#study-024-status) · [预登记](quota-protocol.md) · [封存复核](quota-replay.md) · [023 开发记录](quota-development.md)

**版本 025 已完成名额、队列和实审三道封存。** 原始单元已核验 6,981 / 9,728，尚缺 2,747。研究提前停止时，隔离普查完成了编号 0000 至 0580 的 581 块。每块 72 个位置，合计 41,832 个位置。没有从这部分数据估计任何规则的收益。

|登记阶段|已核验|缺少|
|---|---:|---:|
|M 记录、稀疏重放、名额、精排、分规则实审|各 1,280 / 1,280|0|
|全池普查|581 / 1,280|699|
|扁平数组独立复算|0 / 1,280|1,280|
|原学习器抽核|0 / 512|512|
|交叉计时、逐项定价|各 0 / 128|256|

主比较仍是 `quota_p` 相对原 `history_flag` 每百次实审多找到的真漏报数。按整块配对重抽 20,000 次，95% 区间下界须严格大于零才支持优势。精排贡献要在相同名额下另行检验。当前无法判断跨场景分配和层内精排分别有多少收益，也无法比较等时成本。现有[离线实证页](../report/screen.html)对应 023。

### 采集机断点

本次核对了普查回执的顺序、上游摘要、记录校验值与计时范围。已写入的 581 块有序科学摘要为 `0c1c5572088bece35d2c293d618bda0dfc6a3a9aeb019902313c9e5f87c67d80`。原始文件共 32,314,190 字节，上限 55,093,303 字节。下一块为 0581。恢复时先核对同一实现和库存，收齐普查后再按[登记顺序](quota-replay.md)进入独立复算。以下命令适用于保有原始记录的采集机。

```sh
python -B tools/quota_ready.py --train
python -B tools/quota_study.py status
python -B tools/quota_study.py collect census
```

## 每条规则实际复核多少次

M 在干预点写入模拟答案，R 在同一时点回放原经验。两臂都已支付模拟费。先沿 M 的经验走 128 步。此时两张冻结表的成功率之差满足 `|MM − RM| < 1` 个百分点才入池。真漏报还要求在线分支的差距 `|MM − RR| ≥ 5` 个百分点。

1,280 块各含 8 颗新种子。每颗种子在三张地图、三个干预时点各有一个位置。92,160 个位置中有 **91,441 个候选**，其中 14,040 个有动作分歧标记。标记只表示两条路径的动作有可能不同。

|预算|每块向下取整后的席数|逐块相加|全池只取整一次|差额|
|---|---|---:|---:|---:|
|2%|全部 1 席|1,280|1,828|548|
|**5%**|**全部 3 席**|**3,840**|**4,572**|**732**|
|10%|28 块各 6 席，1,252 块各 7 席|8,932|9,144|212|

每块独立取整，席位不能跨块转让。5% 档实际覆盖 4.20% 的候选。表中 732 席是两种取整办法的差额，不能推算由此少找到多少真例。只有 5% 档逐规则实付，2% 和 10% 保留了名单。

### 三道封存

|顺序|首次提交|可复核的记录|
|---|---|---|
|分配|`9925bd8`|[名额](../config/quota-seats.json)绑定全部 M 回执、独立稀疏重放与廉价分配。先固定名额，再计算层内精确分数。|
|排序|`4e370d5`|[队列](../config/quota-queues.json)和[阅读器](../config/quota-reader-lock.json)固定 16,640 条完整排序和 49,920 份分档名单。|
|实审|`1c2c3eb`|[实付回执](../config/quota-paid.json)覆盖 13 条规则，每条 3,840 次，全部完成后才开放隔离普查。|

每块有 13 条队列，每条有三档名单。另一方面，每块恰好为每条规则实付 3 次。两种计数因此恰好都是 49,920。实际复核覆盖 12,147 个不同位置，另外 37,773 次为规则间重合的调用，仍逐次执行和计费。

[屏蔽检查](../tools/check_quota_mask.py)反转块顺序，替换全部单流差值但保留入池与否。分名额时只保留场景和分歧标记等廉价信息。精排时从 22,745 条菜单中保留 19,774 条对候选分数有用的记录。所有排序与名单均与封存一致。这个检查针对指定的替换和屏蔽操作。

### 全新克隆

依次执行。希望先检查决策的读者可以在 `--through queues` 和阅读器检查之后停下。最后一条历史检查需要有完整祖先的 Git 克隆。表格与名单的数值复核无需联网。跨语言检查需要 Node.js。

```sh
python -I -S -B tools/check_quota_registration.py
python -I -S -B tools/check_quota_development.py
python -B tools/quota_ready.py
python -I -S -B tools/check_quota_queues.py --through seats
python -I -S -B tools/check_quota_queues.py --through queues
python -B tools/quota_sheet.py --node
python -I -S -B tools/check_quota_mask.py
python -I -S -B tools/check_quota_queues.py --through paid
python -I -S -B tools/check_quota_history.py --through paid
```

### 核对已采集记录

原始回执留在采集机。旧断点的 1,167 块全部复读通过，续写 113 块。下列命令在独立空目录重建前后两种覆盖，需登记的 CPython 3.14.6，重新训练可能需要数小时。`--limit` 计算当次新增块数。复现旧断点时若中途停止，须扣除已写块。最终样本仍固定为 1,280 块。

```sh
python -B tools/quota_ready.py --train
python -B tools/quota_study.py collect visible --scratch .local/quota-m-copy --limit 1167
python -I -S -B tools/check_quota_visible.py --scratch .local/quota-m-copy --expect 3c825ea688023a6c379534c102c4bdc29b7855f6e2b4c2a264f382a547235c2d
python -B tools/quota_study.py collect visible --scratch .local/quota-m-copy
python -I -S -B tools/check_quota_visible.py --scratch .local/quota-m-copy --expect d65aff66cea355b0fe9fcc88cfade5aab48bd9ab8aae39446373fb1261a506c8
```

采集机直接去掉最后一条命令的 `--scratch .local/quota-m-copy`。有序科学摘要不含机器时间。[独立读取器](../tools/check_quota_visible.py)检查块身份、窗口、菜单、时钟和校验值。重建底层学习过程另见[分步操作](quota-replay.md)。公开材料可以核验名单和答案之间的对应关系。原机每次调用的实际耗时仍需本机回执。

## Study 024 status

**Checkpoint 025 covers 6,981 of 9,728 raw units.** All 1,280 blocks have signed allocations, queues and paid receipts. The separate census stopped after blocks 0000–0580, covering 41,832 positions. The remaining 2,747 units comprise 699 census blocks, 1,280 independent array checks, 512 original-learner checks, 128 crossover timings and 128 pricing blocks. The collection machine can resume at 0581 using the first command block above. Its 581-block digest covers the ordered scientific receipts.

The primary measure is the extra targets found per 100 paid audits by `quota_p` over the original `history_flag`. The lower 95% limit from 20,000 paired block draws must exceed zero for support. Ranking also requires a comparison with the allocation held fixed. No effect, interval, recall or equal-time conclusion is available for 024. The [offline report](../report/screen.html#lang=en) covers 023.

### Counting the budget

M writes a simulated answer. R replays the original experience at the same intervention. Both pay for the simulation. When both tables follow M for 128 further steps, a candidate must have an absolute success gap below one percentage point. A target also needs an absolute gap of at least five points between the two online branches.

Each block holds eight new seeds and nine positions per seed. Of 92,160 positions, **91,441** qualify. Possible action disagreement flags 14,040 candidates. Each block gets exactly three seats at 5%, giving **3,840 audits per rule** and 4.20% effective coverage. Rounding only once across all candidates would give 4,572 seats. The 732-seat difference describes capacity. Its consequences for discovery depend on which positions would enter the queues.

The table above shows all three budgets. Only the middle budget incurred separate R calls. Thirteen rules produced 16,640 complete orders and 49,920 prefixes across the three budgets. The paid call count also happens to be 49,920 because each 5% prefix contains three positions. Calls covered 12,147 distinct positions and 37,773 repetitions. Each rule ran and paid for its own continuations.

### Reproducing the M checkpoint

The commands under the fresh-clone heading check the design, implementation, allocations, queues and purchases in order. Stop before `--through paid` to inspect the decisions without opening paid answers. The reader check with `--node` reconstructs the same anonymous decisions in JavaScript. The mask test reverses block order, changes all single-stream gaps without changing eligibility and retains 19,774 of 22,745 menu entries for ranking. All orders and prefixes agree. The history check needs a full Git clone.

A fresh clone has no original training receipts. The final command block recreates the 1,167-block checkpoint, verifies it, adds the remaining 113 blocks and verifies all 1,280. Use registered CPython 3.14.6 and start from an empty directory. Training may take hours. The limit counts new blocks, so subtract existing blocks if interrupted while recreating the earlier checkpoint. On the collection machine omit the scratch option in the last check to read the originals. Scientific digests exclude timings.

See the [replay steps](quota-replay.md#checking-the-checkpoints) for training in a separate directory. Portable files let readers reconstruct the decisions, recover each purchased answer and check the order of the commits. Confirming the actual time for each call requires private receipts from the collection machine.
