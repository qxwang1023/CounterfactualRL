# 023 复算与追踪 · Reproduction guide

[English guide](#checking-the-public-copy) · [事前方案](screen-protocol.md) · [条件计数](screen-counts.md) · [研究清单](../config/screen-lock.json) · [封存队列](../config/screen-queues.json)

## 从没有原始训练文件的副本开始

在可写的项目根目录逐条运行命令。使用 Python 标准库，重新训练固定为 CPython 3.14.6。JavaScript 核验另需 Node.js。离线读者页可以直接在浏览器里打开。不要启用 Python 的 `-O`。保持文件原有的 LF 换行，否则锁定源文件的字节摘要会变化。

### 先核对决定

```sh
python tools/check_screen_registration.py
python -I -S tools/check_screen_math.py --blind
python tools/check_screen_prefix.py
python tools/check_screen_browser.py
node --single-threaded tests/check_screen_sheet.js
```

- [注册核算](../tools/check_screen_registration.py)检查旧数据统计、隔离计时、候选样本档、排重、批次和文件指纹。
- [独立算术](../tools/check_screen_math.py)在隔离的 Python 中只用标准库。加上 `--blind` 就停在已见的 M 记录和排队决定。它重算条件动作计数、并列顺序和 832 组设置的全部名额。主时距有 512 组，另 64 块各有五组诊断，不能相加当作 832 个独立块。
- [前缀核对](../tools/check_screen_prefix.py)默认核对公开记录的身份和合计。加上 `--block` 或 `--all` 才会从头生成训练前缀。[浏览器核对](../tools/check_screen_browser.py)逐批将各种输入交给 JavaScript，核对十条队列和九个档位。Node 命令单独检查页面的揭示前数据。

### 再核对发现数

```sh
python -I -S tools/check_screen_math.py
python tools/check_screen_continuity.py
python tools/screen_results.py --full
python tools/screen_checks.py
python tools/check_screen_ties.py
node --single-threaded tests/check_screen_review.js
```

[独立算术](../tools/check_screen_math.py)现在会读取在线差，与排序结合，重算每块的入选、命中、随机期望、主区间与固定样本下的抽签分布。[研究汇总](../tools/screen_results.py)另从公开证据重建，`--full` 包括描述性区间。[补充核对](../tools/screen_checks.py)检查更换的名额、两种计时情景、配对、兼容重赋与单步替换。Node 核对揭示后的页面、整数阈值与案例路径。这里都不需要旧机器的训练目录。

另见[共用并列抽签的推导](screen-ties.md)。这项探索固定所有训练块，只改变同一块内各规则共用的并列顺序。

### 检查实际中断与恢复

[中断核对](../tools/check_screen_continuity.py)按块号和块内的两颗种子单元，从公开证据重建原学习器全部 2,048 份摘要的顺序。它比较每次中断之前的完整前缀、后来补齐的单元数与最终清单，再把连续复算的结果逐项绑定回同一个样本、M 记录、普查和封存队列。加上 `--replay` 时，程序还会在每个中断所在块一次连续训练八颗种子，无需保留的原始文件。

每次尝试的耗时涵盖初始化、重验旧单元及没有完成的计算。公开的批次账单只加总成功回执上的时间，每个单元一次。两者相差的时间不能全部算到失败的两颗种子上。局部复查能证明和原始科学摘要相符，无法独立证明原机器的墙钟读数。

### 从种子重建一块

```sh
python tools/check_screen_prefix.py --block 271
python tools/screen_evidence.py --replay 271
python tools/check_screen_mask.py --block 271
python tools/screen_pairs.py --replay 271
python tools/screen_examples.py
```

块号从 0 起。第 b 块的八颗种子为 8420001 + 8b 至 8420008 + 8b。位置号 0 至 71 依次排种子、地图短中长和干预步 1500、3000、4500。271 属于锁定的 64 个诊断块。

[前缀生成](screen-prefix.md)到观察时点立即交出分数。第二条命令在临时目录中从头训练整个块，检查 M 与决策、实际抽查、普查、两套复算和指定的诊断。最后才打开公布的在线结果，逐块比对科学摘要。第三条命令对输入作隐藏和置换对照。第四条重建[反转范围对照](screen-coupling.md)。最后一条重建全部[解释案例](screen-cases.md)。

对一个已收录的案例，将下面的 `B/S` 换成 `config/screen-examples.json` 中 `body.cases` 的一个键。两条命令的 `--part` 均为 0 至 7。第一条重建 512 次兼容重赋，第二条穷举连续 16 个相对步各自的[单步替换](screen-witness.md)。

```text
python tools/screen_reassign.py --replay B/S --part 0
python tools/screen_witness_run.py --replay B/S --part 0
```

## 重新生成全部主样本

这条路径需要数小时 CPU 时间。每次仅执行一条，留出可写空间。仅想核算统计量时可跳过本节。新副本中 `status` 显示原始批次缺失是预期结果。每个 `collect` 都可加 `--limit 1` 只做一个新单元。中断后重跑同一命令，程序核对已完成单元，再接续缺项。保留根目录 `STOP_REQUESTED` 会阻止继续训练。

```sh
python tools/screen_study.py status
python tools/screen_study.py collect visible
python tools/screen_study.py collect order
python tools/screen_study.py collect secondary_visible
python tools/screen_study.py collect secondary_order
python tools/screen_study.py seal
python tools/screen_study.py collect audit
python tools/screen_study.py collect census
python tools/screen_study.py collect original
python tools/screen_study.py collect replica
python tools/screen_study.py collect stress
python tools/check_screen_rebuild.py
```

从 GitHub 克隆时，`seal` 会对照已经公布的队列。原始文件在 `runs/031` 至 `runs/039`，其中 037 和 038 是揭示前的诊断输入和排序。[最终核对](../tools/check_screen_rebuild.py)逐项比对科学输出、各阶段有序摘要、批次数和工作量，另报本次运行的耗时与内存。它不会替换公开记录。表中用于计时的原始字节、时间戳、压缩长度和机器峰值可以不同。

**仅限原始记录所在机器**。用 `python tools/screen_evidence.py --verify` 还会检查原始计时与回执字节索引。在另一台机器重新训练，不能重现该机器的原始时间戳。原始隔离计时 030 和补充验证 040 至 042 也不随仓库分发。公开的单块和案例重建是独立入口，无需复制这些目录。

## Checking the public copy

Use a writable checkout with LF line endings. The reader opens from disk. Run the command groups above in order, one process at a time. Python uses the standard library. Fresh training requires CPython 3.14.6 and page checks need Node.js. Leave Python assertions enabled.

1. **Before reveal**, the first group checks the registration, the pilot-based sample choice, the exact queue arithmetic and the M-prefix ledger. The isolated `--blind` program stops before reading online outcomes. JavaScript separately recovers all ten orders and nine budgets. The 832 settings include repeated measurements on 64 of the 512 blocks.
2. **After reveal**, the second group recounts hits, the exact uniform benchmark and the primary paired interval. The research implementation also regenerates the descriptive intervals under `--full`. Other checks cover queue substitutions, price scenarios, coupling, conditional draws and the example paths. None of these commands requires retained training runs.
3. **Cold replay** starts at block 271 in the third group. It belongs to the diagnostic subset. Zero-based block b contains eight seeds from 8420001 + 8b through 8420008 + 8b. Slots run from 0 to 71 in seed, map and intervention order. The evidence replay reconstructs training, ordering, paid audits, the census and both independent checks in a temporary directory before reading the published outcomes. The remaining commands challenge the input boundary, repeat the coupling check and reconstruct all selected cases. Replace `B/S` with a key from `body.cases` in `config/screen-examples.json`. Parts 0 through 7 each cover 512 joint redraws or 16 separate single-step interventions.
4. **Full retraining** takes hours. The last command group writes resumable batches to `runs/031` through `runs/039`. A fresh clone has no such batches. Each `collect` accepts `--limit 1` to complete just one new unit. Repeat the same command after an interruption. The root stop marker prevents continued training. The seal checks every decision against the published queues. The final command compares the scientific records, ordered stage digests and work counts while allowing new timings.

`python tools/check_screen_continuity.py --replay` checks every interruption prefix and retrains all eight seeds in each affected block without a restart. It binds all four pairs in that block to the same registration, M inputs, census and queues. Attempt durations include startup, checking previous receipts and unfinished computation. Retained batch time counts each successful receipt once. Their difference includes more than the failed computations.

The stricter `python tools/screen_evidence.py --verify` checks the original timing ledger and the byte index of the original receipts. Only the host that retained those files can perform this check. The pilot and supplementary raw batches are also local. None are needed to reconstruct a selected block or case.
