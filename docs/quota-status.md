# 024 · 5% 复核预算的盲态采集

[English](#study-024-status) · [预登记](quota-protocol.md) · [开发记录](quota-development.md) · [上一项实证研究](screen-results.md)

**M 记录已核验 1,167 / 1,280 块，覆盖 9,336 / 10,240 颗新种子。** 每颗种子对应三张地图和三个干预时点，已写入 84,024 个筛查前的位置。全量样本、预算和判据均保持登记时的取值。

M 将模拟答案写入学习记录，R 在同一时点改为回放原经验。两臂都已支付模拟成本。当前只有 M 的可见记录，尚未运行 R 分支，无法识别真漏报，也无法判断分配、精排或二者合用能否提高发现率。

|已登记阶段|已核验单元|尚缺单元|
|---|---:|---:|
|M 单流窗口|1,167 / 1,280|113|
|从头稀疏重放|0 / 1,280|1,280|
|名额分配、精排、逐规则实审|各 0 / 1,280|3,840|
|普查、独立平表复算|各 0 / 1,280|2,560|
|原实现抽核、交叉计时、定价|0 / 512，0 / 128，0 / 128|768|
|全部原始单元|1,167 / 9,728|8,561|

本次采集窗口结束时仍有未完成单元。下游阶段须等前置记录齐全。三个封存点均未到达，未用现有部分样本估算任何规则的收益。已写 M 块的回执耗时中位数为 20.34 秒，第 95 百分位为 31.73 秒，最长 88.36 秒，采集进程记录的内存峰值为 62.49 MiB。这些时间只描述本次 M 采集，尚缺等时比较所需的筛查与分支计时。

### 历史数据与工程验证

|证据|已知范围|
|---|---|
|023 开发基线|4,096 颗种子，36,864 个位置，36,608 个候选，406 个真例。10% 的 3,573 席中，旧 p×w 命中 390，原 history_flag 命中 392。|
|023 的 5% 前缀|1,536 席，旧 p×w 命中 250，原 history_flag 命中 249。前者独有 64 例，后者独有 63 例。两条旧队列只用于开发。|
|隔离验证|32 颗计时种子用于选档。另 64 颗工程种子用于停止恢复、多块联调及分阶段演练。四块演练的 288 个位置和 1,152 个整数终点经过交叉核验。|
|024 新样本|新名额、队列、R 分支、普查、命中、区间和等时成本全部缺测。未生成正式结果表、案例或 024 离线结果页。|

023 的 p×w 漏掉 16 例。即便能把各场景名额内的真例全部挑对，最多也只能找到 397 例，至少 9 例需要调整名额。这个上限说明[为何要研究名额](screen-omissions.md)，不预测 024 的效果。当前[离线报告](../report/screen.html)对应 023。

## 已冻结的设计

每块八颗新种子，每颗在三张地图和三个干预时点各产生一处位置。只沿已发生的 M 记录计算候选与分歧标记。每块取候选数的 5% 向下取整。先按场景和标记锁住名额，随后允许精算分歧概率 p 并在原单元内替换人选。名额不跨块调剂。

|分配依据|层内按匿名签|层内按 p|
|---|---|---|
|原历史比率|`history_flag`|`history_p`|
|新递减名额|`quota_flag`|`quota_p`|

唯一主量为 `quota_p` 相对 `history_flag` 每百次实审增加的真例数。两种分配各自固定名额后再看精排贡献。另有用相同开发材料更新权重的廉价对照，避免混淆数据更新和排序效果。计划按整块配对重抽 20,000 次，主区间 95% 下界须严格高于零才支持主优势。详见[机器方案](../config/quota-plan.json)、[样本锁](../config/quota-lock.json)和[实现锁](../config/quota-ready.json)。

## 现在可以运行的检查

在项目根目录顺序执行。前三项核对登记、开发和实现，第四项检查本机正式记录数量。后续命令复核旧队列、跨语言算术及 023 的第一个完整块。`--all` 可完整重建 023 的 512 块。

```sh
python -I -S -B tools/check_quota_registration.py
python -I -S -B tools/check_quota_development.py
python -B tools/quota_ready.py
python -B tools/quota_study.py status
python -B tools/check_quota_blind.py --all-history
python -I -S -B tools/check_quota_runtime.py
python -I -S -B tools/check_screen_mirror.py --block 0
```

完整 Git 克隆还可用 `python -I -S -B tools/check_quota_history.py --through ready` 核验提交顺序。完整工程检查使用 `python tools/verify.py --full`。最后两项跨语言检查需要 Node.js。原始计时与工程轨迹留在采集机。公开的[重建说明](quota-mirror.md)列出了两种独立实现和可核对的范围。

### 核对已采集记录

[独立读取器](../tools/check_quota_visible.py)根据样本锁和实现锁重新推导任务顺序，检查每份 M 回执的绑定、校验值、72 行窗口、动作菜单和计时范围。它拒绝空目录、中间缺块、额外文件和核验期间的变动。按块顺序对科学摘要列表计算 SHA-256，排除机器计时。与采集程序复读所得摘要一致。该核对只检查记录内容，独立重放仍须单独完成。

`3c825ea688023a6c379534c102c4bdc29b7855f6e2b4c2a264f382a547235c2d`

原始回执保留在采集机。全新克隆的本地计数为零。上面的检查可用于核对公开材料。若要从头重建这一进度，使用 CPython 3.14.6 和空的独立目录，依次执行下列命令。重新训练耗时较长。这里的 `--limit` 只控制本次新增回执数。断点续算时应扣除已有块数，不能把这个数量用于缩减正式样本。

```sh
python -B tools/quota_ready.py --train
python -B tools/quota_study.py collect visible --scratch .local/quota-m-copy --limit 1167
python -I -S -B tools/check_quota_visible.py --scratch .local/quota-m-copy --expect 3c825ea688023a6c379534c102c4bdc29b7855f6e2b4c2a264f382a547235c2d
```

采集机上可直接运行 `python -I -S -B tools/check_quota_visible.py` 复核当前记录。正式续算使用 `python -B tools/quota_study.py collect visible`，先验证已存单元。按[协议](quota-replay.md)依次封存全部名额、完整队列与实审记录，之后才能普查。[重建指南](quota-reconstruction.md)中依赖正式封存数据的步骤尚不可用。

## Study 024 status

**M records have been verified for 1,167 of 1,280 blocks (9,336 of 10,240 seeds).** These cover 84,024 map and intervention positions before screening. The registered schedule is unchanged. Sparse replay covers 0 of 1,280 blocks. The collection window closed with 1,167 of 9,728 raw units verified. Allocation, ranking, paid audits, the census and independent full recomputation are pending. None of the three seals has been created.

The M receipts have a median duration of 20.34 seconds per block, a 95th percentile of 31.73 seconds and a maximum of 88.36 seconds. The recorded peak was 62.49 MiB. These times cover M capture only. Without R outcomes, the yield of each policy and the tradeoff at a common time budget remain unknown.

The [development baseline](quota-development.md) has 36,608 candidates and 406 targets from 4,096 seeds in 023. At 10%, weighted p and the historical flag respectively found 390 and 392 in 3,573 audits. Even perfect selection inside the weighted queue’s scene quotas would find at most 397. At least nine of its sixteen misses would require moving seats. At the old 5% prefixes the counts were 250 and 249 in 1,536 slots. These are historical comparisons. The [offline report](../report/screen.html#lang=en) still covers 023.

The [registered design](quota-protocol.md#registered-design) fixes the number of audits separately in each block and crosses two allocations with a common lottery or precise ranking inside each cell. The primary contrast is additional hits per 100 audits for `quota_p` over `history_flag`. The lower 95% limit from 20,000 paired block draws must exceed zero for support. Updated inexpensive controls use the same development data. All prospective queues, purchases, outcomes, timing comparisons and examples are pending.

The 32 sizing seeds and 64 engineering seeds are separate from confirmation. Four rehearsal blocks cover 288 positions and 1,152 integer endpoints. The commands above check the registration, development data, implementation, local inventory, historical decisions and cross-runtime calculations. The last two use Node.js. Add `--all` in place of `--block 0` to rebuild the entire 023 cohort. Original engineering traces and timings remain local.

### Reproducing the M checkpoint

M learns from the simulated answer. R would replay the original experience at the same intervention, with the simulation cost already paid in either case. The 84,024 positions are counted before screening. Another 113 M blocks are needed before sparse replay can start.

The [independent reader](../tools/check_quota_visible.py) derives the order from the two locks and verifies the entire available sequence of M receipts. It checks the block identity, checksums, 72 windows, action menus and timer ranges. It rejects empty, gapped or changing inventories. The SHA-256 of the ordered scientific digests matches the collector's reread and excludes machine timings. Replaying the underlying trajectories is a separate step.

`3c825ea688023a6c379534c102c4bdc29b7855f6e2b4c2a264f382a547235c2d`

A fresh clone contains the public checks and zero private M receipts. To regenerate the exact M coverage, use CPython 3.14.6 and the three commands above with an empty `.local/quota-m-copy` directory. Training can take hours. The limit counts new receipts in this invocation. After an interruption subtract the number already present. Keep the full registered cohort for inference.

On the collection machine, use `python -I -S -B tools/check_quota_visible.py` to read the receipts in place and `python -B tools/quota_study.py collect visible` to resume. A full Git clone supports `python -I -S -B tools/check_quota_history.py --through ready`. Use `python tools/verify.py --full` for the engineering checks. Follow the [collection sequence](quota-replay.md#checking-the-checkpoints) before using any step in the [reconstruction guide](quota-reconstruction.md) that needs sealed decisions or outcomes.
