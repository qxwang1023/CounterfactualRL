# 024 · 5% 复核预算的预登记与工程验证

[English](#study-024-status) · [预登记](quota-protocol.md) · [开发记录](quota-development.md) · [上一项实证研究](screen-results.md)

**024 停在正式采集前。** 观察进度为 **0 / 1,280 块，0 / 10,240 颗新种子**。可用工作窗口在登记后缩短，已无法完整执行既定样本、逐规则实审和全池普查。保留原样本与判据，未抽取较小子集。当前证据无法判定在 5% 预算下跨场景分配和层内精排谁贡献更大，也无法判断额外计算是否划算。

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

**恢复点为首次生成 M 记录之前。** 在具备完整运行条件时，先用登记的 CPython 3.14.6 和 `python tools/quota_ready.py --train` 检查环境。首次采集命令为 `python tools/quota_study.py collect visible`。后续按[协议](quota-replay.md)依次封存全部名额、完整名单与实审记录，之后才能开始普查。[重建指南](quota-reconstruction.md)中需要正式封存数据的步骤在此版本尚不可用。

## Study 024 status

**No confirmation observations have been collected.** All 1,280 eight-seed blocks remain pending. The work window was shortened after registration. The complete 10,240-seed protocol and decision criteria remain fixed. No smaller subset was analyzed. There is no 024 estimate of yield, uncertainty, ranking benefit or cost at a common time budget.

The [development baseline](quota-development.md) has 36,608 candidates and 406 targets from 4,096 seeds in 023. At 10%, weighted p and the historical flag respectively found 390 and 392 in 3,573 audits. Even perfect selection inside the weighted queue’s scene quotas would find at most 397. At least nine of its sixteen misses would require moving seats. At the old 5% prefixes the counts were 250 and 249 in 1,536 slots. These are historical comparisons. The [offline report](../report/screen.html#lang=en) still covers 023.

The [registered design](quota-protocol.md#registered-design) fixes the number of audits separately in each block and crosses two allocations with a common lottery or precise ranking inside each cell. The primary contrast is additional hits per 100 audits for `quota_p` over `history_flag`. The lower 95% limit from 20,000 paired block draws must exceed zero for support. Updated inexpensive controls use the same development data. All prospective queues, purchases, outcomes, timing comparisons and examples are pending.

The 32 sizing seeds and 64 engineering seeds are separate from confirmation. Four rehearsal blocks cover 288 positions and 1,152 integer endpoints. The commands above check the registration, development data, implementation, local inventory, historical decisions and cross-runtime calculations. The last two use Node.js. Add `--all` in place of `--block 0` to rebuild the entire 023 cohort. Original engineering traces and timings remain local.

The checkpoint is before the first M observation. A full Git clone supports `python -I -S -B tools/check_quota_history.py --through ready`. Use `python tools/verify.py --full` for the current engineering checks. The [collection sequence](quota-replay.md#checking-the-checkpoints) begins with a CPython 3.14.6 environment check. All commands that require sealed 024 decisions or outcomes in the [reconstruction guide](quota-reconstruction.md) are for a later stage.
