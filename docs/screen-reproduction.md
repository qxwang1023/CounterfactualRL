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
python tools/check_screen_work.py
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
python tools/check_screen_memo.py
python tools/check_screen_ties.py
python tools/screen_tables.py
python tools/screen_omissions.py
python tools/screen_resolution.py
python -I -S tools/check_screen_resolution.py
node --single-threaded tests/check_screen_review.js --links
```

[独立算术](../tools/check_screen_math.py)现在会读取在线差，与排序结合，重算每块的入选、命中、随机期望、主区间与固定样本下的抽签分布。[研究汇总](../tools/screen_results.py)另从公开证据重建，`--full` 包括描述性区间。[补充核对](../tools/screen_checks.py)检查更换的名额、两种计时情景、配对、兼容重赋与单步替换。Node 核对揭示后的页面、整数阈值与案例路径。这里都不需要旧机器的训练目录。

另见[共用并列抽签的推导](screen-ties.md)。这项探索固定所有训练块，只改变同一块内各规则共用的并列顺序。

[数值表](screen-tables.md)和两个 README 的主要结果由同一份证据生成。[逐例遗漏清单](screen-omissions.md)还核对三条队列的名次、交换名额和各自漏掉的目标。两项脚本默认只核验。完整的隐藏字段挑战用 `python tools/check_screen_mask.py --all`，会重建 512 块的 M 与在线记录，逐块核对三次独立进程的输入和决定。对应摘要见[研究结果](screen-results.md)。

[名额与排序](screen-resolution.md)是事后描述。第一个 `screen_resolution.py` 命令把每组的名额和真例数取较小值，逐对核算分数。第二个命令直接从稀疏数据重排原队列，逐组数出可交换的错误位置，按负例分数排序后用二分查找核对全部 44 行。不读本机训练批次。

加 `--links` 后，页面检查还用实际路由读取说明中的案例链接，核对中英文入口、各队列名次、首次动作分歧和有符号差值。只带网页的离线 ZIP 中没有这些测试文件。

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

直接复查[命中 162/27](../report/screen.html#b=162&rule=weighted&k=10&s=27&lang=zh)和[遗漏 263/31](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=zh)。在网页上先看主排序第 2 名和第 9 名，再揭示真值。第 44 和 69 步分别是两例的首次动作分歧。

```sh
python tools/screen_reassign.py --replay 162/27 --part 0
python tools/screen_reassign.py --replay 263/31 --part 0
python tools/screen_witness_run.py --replay 162/27 --part 2
python tools/screen_witness_run.py --replay 263/31 --part 4
```

两种工具都接受 `config/screen-examples.json` 中 `body.cases` 的任一键和 0 至 7 的分组编号。前者每组重算 512 次全窗口兼容重赋。后者每组穷举连续 16 步各自的[单步替换](screen-witness.md)，第 2 组覆盖第 33–48 步，第 4 组覆盖第 65–80 步。

### 复核菜单比较与计时

上面的 `check_screen_work.py` 只读封存的 M 侧数据，计数时包含最终未入池的位置。[补充计时](../config/screen-work-plan.json)只比较内存中的处理步骤。第一条命令核对全部 64 块的记录身份并汇总原机纳秒数，第二条在本机重做一块，对照相同的冻结得分和封存队列。时钟读数按本机实际值返回。

```sh
python tools/screen_menus.py
python tools/screen_menus.py --block 271
```

### 只给反转补充实验加速

在 040 的前 71 个两种子单元中，第 68、70 单元先后超时并重试。第 72 单元也触发 150 秒保护。完成第 68 单元的独立对照后，单独提交[执行补充说明](../config/screen-memo-plan.json)。第 72 至 256 单元在进程内复用相同的浮点策略评分。主试验、独立整数核对和其他补充实验沿用原实现。

复用键包含完整起点、策略时钟、每个状态的有序偏好、是否反向核验和探索率。在概率递推中，确定性转移按完整状态和动作复用。每单元清空这两个缓存。学习器、随机数、训练更新与每次整数评分照常运行。上面的 `check_screen_memo.py` 对照[两种执行方式的账单](../config/screen-memo.json)、原批次和科学摘要。

```sh
python tools/check_screen_memo.py --unit 72
python tools/check_screen_memo.py --unit 72 --reuse
```

两条命令都重训第 72 单元的种子 8423527 和 8423528。先分别重建两颗种子的全部轨迹，再打开已发布的结果。第一条以原方式逐次浮点评分，第二条启用复用。两者的 `science` 与 `cold` 必须分别相同。这里的单元从 1 编号，块号仍从 0 编号。若本机一次重跑两颗种子会超过 150 秒，可按此方式分开验证。例子中的块 271 对应单元 1 至 4。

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
3. **Cold replay** starts at block 271 in the third group. It belongs to the diagnostic subset. Zero-based block b contains eight seeds from 8420001 + 8b through 8420008 + 8b. Slots run from 0 to 71 in seed, map and intervention order. The evidence replay reconstructs training, ordering, paid audits, the census and both independent checks in a temporary directory before reading the published outcomes. The remaining commands challenge the input boundary, repeat the coupling check and reconstruct all selected cases.
4. **Example paths** use the keys from `body.cases` in `config/screen-examples.json`. Inspect [a hit](../report/screen.html#b=162&rule=weighted&k=10&s=27&lang=en) and [a miss](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=en) before revealing outcomes. The commands above use the first batch of 512 joint redraws, then check single-step substitutions at lags 33–48 and 65–80. These ranges include the first divergent actions at lags 44 and 69 respectively.
5. **Menu work** covers all positions before eligibility is known. `check_screen_work.py` counts inspections using only the sealed M packet. `screen_menus.py` checks the 64 paired timing records and reports nanoseconds. Adding `--block 271` repeats the four in-memory passes and checks the frozen scores and sealed orders. Wall and process times will vary.
6. **Full retraining** takes hours. The last command group writes resumable batches to `runs/031` through `runs/039`. A fresh clone has no such batches. Each `collect` accepts `--limit 1` to complete just one new unit. Repeat the same command after an interruption. The root stop marker prevents continued training. The seal checks every decision against the published queues. The final command compares the scientific records, ordered stage digests and work counts while allowing new timings.

`python tools/check_screen_continuity.py --replay` checks every interruption prefix and retrains all eight seeds in each affected block without a restart. It binds all four pairs in that block to the same registration, M inputs, census and queues. Attempt durations include startup, checking previous receipts and unfinished computation. Retained batch time counts each successful receipt once. Their difference includes more than the failed computations.

The stricter `python tools/screen_evidence.py --verify` checks the original timing ledger and the byte index of the original receipts. Only the host that retained those files can perform this check. The pilot and supplementary raw batches are also local. None are needed to reconstruct a selected block or case.

The table checks regenerate both README summaries and the [target-level comparison](screen-omissions.md) in memory. Run `python tools/check_screen_mask.py --all` to rebuild the factual and online records for every block and compare three fresh workers per block. The [findings](screen-results.md) include the expected digest.

For the exploratory [seat and ranking tables](screen-resolution.md), `python tools/screen_resolution.py` sums the smaller of each cell's seat and target counts and compares scores pair by pair. The independent `python -I -S tools/check_screen_resolution.py` reconstructs the primary selections from sparse data, counts possible exchanges and searches sorted negative scores. It checks all 44 rows without training records.

Use `--links` on the Node review command above to follow the documented case links with the page's own router. This checks both languages, the ranks in the omission list, first action splits and signed differences. The offline-only ZIP omits the test files.

### An execution change confined to the reversal supplement

The two-seed time guard tripped at units 68, 70 and 72. After checking an already completed pair, we recorded [a separate execution plan](../config/screen-memo-plan.json) before retaining unit 72. The last 185 units reuse floating policy evaluations only when the complete starting state, policy clock, ordered preferences, evaluation direction and exploration rate match. Probability recursion reuses deterministic transitions by state and action. Both new caches are cleared between units. Training, random draws and every integer score are computed afresh. This change leaves the primary experiment untouched.

Run the two `check_screen_memo.py --unit 72` commands above for seeds 8423527 and 8423528. The first uses the original floating evaluator throughout and the second opts into reuse. Compare both `science` and `cold`. Each seed gets a separate time allowance on replay. The published two-seed receipts keep the original 150-second limit. Unit numbers are one-based. The four units for diagnostic block 271 are 1 through 4.

## Browser checks

离线阅读只需解压后用浏览器打开 [screen.html](../report/screen.html)。页面链接默认只显示 M 决策。可以在揭示前后分别下载决策 JSON，两份决策应相同。点“揭示线上真值”后才能下载本块含真值的数据、预算 CSV 和完整案例。分享位置只记录块号、排序、预算、位置与语言。收起结果、重置或重开链接时，页面会清除结果和案例。文件本身含有真值，盲排实验在独立的 Python 进程中完成。

For offline reading, open [screen.html in English](../report/screen.html#lang=en) from disk. Export decisions before and after revealing the outcomes. They should agree. After reveal you can also export a block with outcomes, a budget CSV and a case record. A shared link retains only the block, rule, budget, slot and language. The file contains all results. The experimental separation comes from the isolated Python ranking process.

以下是可选的本机浏览器测试。需要已安装的 Chrome 或 Edge、Node.js，以及能从项目的 `.local/lab-browser` 或项目根目录解析到的 `playwright-core`。常规 Python 与 Node 核对无需该包。逐条执行，可把 `chrome` 换为 `msedge`。每次创建独立的临时浏览器目录，页面网络禁用，记录保存在 `.local` 下。

These optional native checks require a local browser and `playwright-core` resolvable by Node.js from `.local/lab-browser` or the project root. The regular Python and Node.js checks need no Playwright dependency. Run one command at a time. Use `msedge` in place of `chrome` for Edge. Each run uses a separate browser profile, disables page networking and records its observations under `.local`.

```sh
node --single-threaded tests/browser_screen.js chrome controls
node --single-threaded tests/browser_screen.js chrome layout
node --single-threaded tests/browser_screen.js chrome paths
node --single-threaded tests/browser_screen.js chrome links
node --single-threaded tests/browser_screen.js chrome faults
node --single-threaded tests/browser_screen.js chrome transitions
```

The suites exercise all 90 rule and budget combinations on the first block, 320–1,440 pixel layouts in both languages, individual cases, local navigation, invalid packets, reset and cancellation, accessible announcements and a failed export. Separate Node.js checks cover every block with the same reader arithmetic.
