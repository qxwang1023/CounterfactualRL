# 022 复算与追溯 · Reproduction guide

[研究说明](replication-results.md) · [数值表](replication-tables.md) · [Study design](replication-protocol.md) · [Offline reader](../report/replication.html)

## 从公开副本开始

在项目根目录依次执行下列命令。数值研究使用 Python 标准库。复训固定为 CPython 3.14.6。完整版本检查需要 Python 3.14 和 Node.js，浏览报告无需安装依赖。数值复算无需外部服务、账号或 GPU。

```sh
python tools/audit_replication.py
python tools/replication_summary.py
python tools/replication_lattice.py
python tools/replicate.py status
```

1. [独立核算器](../tools/audit_replication.py)不导入研究或报告模块。它检查锁定输入、入组顺序、四格整数分子、20,000 次整种子抽取、极端误差、留一范围和密集轨迹，也核对交换锚点与重抽未来。传入 `--json` 可以读取机器输出，包括端点的[有限抽取误差](replication-precision.md)。`--quick` 显式跳过重采样。
2. [主汇总器](../tools/replication_summary.py)从公开数据重新生成所有主要数值表，与[已发布汇总](../config/replication-summary.json)逐项比较。模型不会更新。该命令在核验时临时持有写入锁，目录须可写。
3. [分位数核验器](../tools/replication_lattice.py)把独立整数分子还原为逐种子分数。用离散卷积和显式舍入界核对经验重抽分布的[理想分位数范围](replication-precision.md)。它不产生新的重抽序列，也不改变主判定。
4. `status` 显示本地原始实验是否齐全。全新副本没有 022 到 026 的原始批次，显示缺失是预期行为。公开图表与复算不依赖这些批次。

附加的漏报比例区间可单独运行 `python tools/replication_screening.py --json`。程序先从四格整数恢复每颗种子的筛查计数，再重算 20,000 次配对抽样和条件经验分布上的精确分位数。见[分母变化和分位数定义](replication-screening.md)。

## 追踪一个案例

```sh
python tools/trace_replication.py --case short/7310001/1500 --h 128
python tools/trace_replication.py --case short/7310001/1500 --h 127 --json
```

示例选择新样本首颗种子的首个位置。可把 `short/7310001/1500` 换为页面的地图、训练种子和干预步，把 `--h` 换为 0 至 512 的任意整数。该命令重建该图的三次干预，将原四个时距还原成原记录并核对其摘要。额外时距只用于追踪。逐个随机字的检查、交叉混合与状态贡献见[解释方法](replication-diagnostics.md)。

[离线页](../report/replication.html)的地址格式为 `#zh/022/短图英文标识/训练编号/干预步/时距`，例如 [short/7310001/1500](../report/replication.html#zh/022/short/7310001/1500/128)。英语链接用 `#en`。021 和 022 的编号不可互换。仅四个时距的位置不接受中间时间链接。稀疏轨迹导出四行，密集轨迹导出 513 行。两种 CSV 的单位均为概率，乘 100 得百分点。筛选结果 CSV 保持第 128 步的口径。个例 JSON 中的 `scope` 区分预选 `planned`、历史 `archive`、补图 `illustration` 和稀疏 `sparse`。

新时间轴的个例文件使用 `paid-write-timeline/1`。即使在这个页面选择 021，格式也保持不变。用 `sample` 区分训练批次，`address` 保存可重开的页面片段，`design_sha256` 和 `observations_sha256` 指向该批次自己的协议和四格表。仅 022 的第 128 步提供 `diagnostic` 经验分项。旧页 [write.html](../report/write.html) 继续使用原有的 `paid-write-case/1`。两种格式均使用未按显示精度舍入的概率。

时距表 `C1-022-timing.csv` 始终使用预选的 2,304 个新位置。每个位置一行，包括首次行动分歧和决策状态重合、是否被四点检出、首段回落时刻、完整步达线数、区段数、已观察到的最长区段、右删失标记、两个峰值及其时刻。空白表示未观察到。达线判定与峰值时刻以整数为准，显示的概率差以双精度表示。对照[时距定义](replication-inspection.md)和[配对分析](replication-pairing.md)。

## 核验交换锚点和未来重抽

```sh
python tools/replay_couplings.py anchor --seed 7310057
python tools/replay_couplings.py future --seed 7310057
```

两条命令都从空表重建训练前缀，只需公开副本。删除 `--seed 7310057` 可按登记顺序分别检查 64 颗换锚点种子或 32 颗未来重抽种子。程序使用独立参考图的状态转移和 Q 更新。分叉以后另写一个长 2,048 的环形数组，逐步检查写入时刻和所抽物理槽，分别实现候选表索引与拒绝抽样。原生臂先耗完一次抽样所需的随机字，另一臂从头读取这组字。仍然无法接受时才访问独立溢出流。

换锚点时恢复 M、R 的原标签。用先前原生 M 的记录和换锚点后原生 R 的记录，分别推算两套同写入对照的完整摘要，和实际双臂采集结果比较。未来重抽逐一复算两种配对的四格和第一次行动分歧。两次的 MM 和 RM 必须完全相同，每次重抽只需公开六个整数。整图摘要按解压后的整数和身份信息比较。原始压缩数据与执行成本另有本地校验。

## 独立复训一颗种子

在新的项目副本中运行。每个计算命令只处理一张图的一个单元后再处理下一单元。可用 `--limit 1` 先完成一张图。再次执行相同指令时先检查已完成记录及其摘要。中断发生在写入之前时，该单元会重新计算。

```sh
python tools/replicate.py collect main --seed 7310001 --limit 1
python tools/replicate.py collect main --seed 7310001
python tools/replicate.py verify main --seed 7310001
python tools/replication_extract.py main --seed 7310001
python tools/replicate.py collect reference --seed 7310001
python tools/replication_extract.py reference --seed 7310001
```

主引擎从空表生成训练记录。独立离散图也从空表开始，重建完成后才比较主记录。已付模拟的来源槽与首笔动作、终局重置、分叉轨迹、末表、费用和全部四格均须一致，原始浮点成功概率允许 10⁻¹² 的误差。运行用时和内存不进入科学摘要。压缩格式可因平台而异，密集序列和未来重抽按解码后的整数比较。

## 复建全部五类原始记录

这一步需要较长的本机 CPU 时间。只运行一个串行研究命令。每个角色完成后先比对已发布数据。可在两张图之间暂停，随后重复同一命令。根目录存在 `STOP_REQUESTED` 时停止，程序不删除该标记。摘要不符、错用编号和缺测均阻止完整验收，程序不补种。请勿覆盖旧实验目录。

```sh
python tools/replicate.py collect main
python tools/replication_extract.py main
python tools/replicate.py collect reference
python tools/replication_extract.py reference
python tools/replicate.py collect dense
python tools/replication_extract.py dense
python tools/replicate.py collect anchor
python tools/replication_extract.py anchor
python tools/replicate.py collect future
python tools/replication_extract.py future
python tools/replication_summary.py --local
python tools/audit_replication.py --raw
```

`--local` 写出 `runs/022/analysis/main.csv` 的 18,432 行以及逐种子、逐轨迹和未来配对明细。已存在时只接受字节一致的输出。`--raw` 直接读取本机原始批次和 CSV，同时复核以下五组来源。

|原始编号|公开文件|核算范围|
|---|---|---|
|022|[四格与首笔写入](../config/replication-main.json)|512 颗种子，每颗 9 个位置，各 4 个时距|
|023|[第 128 步整数分子](../config/replication-reference.json)|全部新样本，四时距完整复算保存在本机|
|024|[完整步序列](../config/replication-dense.json)|256 颗预选种子，每位置 513 步|
|025|[换锚点](../config/replication-anchor.json)|64 颗，另做 M/M 与 R/R 同写入对照|
|026|[新未来](../config/replication-future.json)|32 颗，每位置 8 对，首笔模拟不变|

### 共机负载较高时分批复核 024

在四颗需逐帧前向核验的种子上，直跑一张图会核对三个干预位置各 1,025 个时刻、每刻四个概率。若一批超过 150 秒，可用下面的命令替换上面的 `collect dense`。它保留已完成的地图单元。第二条只核对分批收据，第三条核对完整的地图清单。仍需运行 `python tools/replication_extract.py dense` 对照公开结果。

```sh
python tools/replication_frames.py
python tools/replication_frames.py --verify
python tools/replicate.py verify dense
```

这是锁定后的运行调度调整。[分批程序](../tools/replication_frames.py)调用同一个离散图与原始逐帧前向算法。每次从空表再生成 6,000 步训练记录，只保留一个分叉点的快照，再完成该处的全部核验。每个位置单独保存结果、生命周期内各步骤的摘要、当前代码指纹和运行成本。中断后逐一验证已完成位置和身份。任何缺测、过期或不一致的分批记录都不能用于拼出整张图。

三个位置齐备后，再用原来的整图计算器重建三次分叉。要求原始训练前缀、经验流、账单、末表、1,025 帧的摘要、每个完整步的分子和决策状态轨迹摘要全部吻合。写入地图单元的路径取自原逐帧计算。每个位置 4,100 个逐帧概率都实际核验，整图核对时额外重复检查四个完整时距。分批前向检查的时间记录在 `runs/024/frames`，整图重建与提交的时间另记在 `runs/024/cells`。核对投入须把两者分别统计。三个位置仍合成原有的一个单元。

021 是本次计时运行编号，和此前报告版本 021 的含义不同。027 的随机字复核与 028 的历史轨迹和补图均属辅助。重新运行 `python tools/trace_replication.py --all` 与 `python tools/replication_illustrations.py` 会重建这些辅助记录并对照公开证据。它们不改变密集子集的分母。

## 检查真实经验、模拟经验与随机数消耗

```sh
python tools/replication_components.py
python tools/replication_components.py --case medium/7310502/4500
```

两条命令都只需公开副本。它们从[逐位置分项](../config/replication-components.json)、四格整数和首笔经验还原 4,608 个位置的诊断，按原顺序重建 1,536 个地图单元的科学摘要。第二条显示指定位置的完整第 128 步诊断。若已经运行过 `python tools/trace_replication.py --all`，再执行 `python tools/replication_components.py --raw` 可逐一对照本机 027 的原记录。

- 表内 `fields` 给出每个位置的列顺序。`real` 和 `model` 是对称替换两种经验的有符号分子。设地图步数上限为 T，分母为 `4 × (600 ^ T)`。两个分子相加等于第 128 步的误差分子。程序还检查两种替换顺序对应的概率和是否在合法范围内。`absolute` 是所有状态贡献绝对值之和的分子，抵消时可大于误差分子的绝对值。
- `word_counts` 和 `full_words` 分别描述首笔写入后前 128、512 个完整步。它们的子列按 `words` 排列。末九列记录 M、R 候选数分别为一至三个的组合。两边候选数不同时，完成拒绝抽样所需的随机字可能不同。R 消耗量 = M 消耗量 − R 略过的字数 + R 独立补取的字数。
- [总体诊断](../config/replication-traces.json)记录原始科学摘要的汇总值、筛查分组和例子。核对紧凑表可以重建这些数字。要独立重算一张图的训练轨迹和策略到达概率，用上面的 `trace_replication.py --case`。分解含义与限制见[方法说明](replication-diagnostics.md)。

## 可选终局核验的范围

[029 终局拆分](replication-forward.md)仅完成开发计时。三张图每颗种子的四点用时取两次试跑的较大值，为 6.345 秒。逐帧为 24.474 秒。按预定规则用时上限为 255 秒，连只看四点也预计需要 3,248 秒。因此未生成 029 全样本清单和结果，所有公开检查均无需它们。024 原定的四颗种子逐帧前向检查已完成。

若另做研究，可在单独副本运行 `python tools/check_replication_forward.py --pilot`。事先选好可用秒数 B，以整数替换 `--plan B` 中的 B。若计时支持全体四点检查，用同一脚本的 `--plan B` 锁定本机方案，再用 `--all --create` 采集并生成独立结果。只有此时才可以无参数核对该结果或用 `--case` 复算个例。新产生的 `config/replication-forward.json` 属于这次独立运行。

## 数据字典

- [锁文件](../config/replication-lock.json)保存研究输入、成本和预定顺序。每个公开数据包均以 `body` 和 `sha256` 包装，摘要针对键排序、无多余空白、UTF-8 编码的 JSON 正文。每个位置用 `map/seed/t` 标识。
- `y` 的外层顺序为 0、16、128、512，内层为 MM、MR、RM、RR。首字母给出首笔写入，后一个字母给出之后经验的来源。首笔缓存来源和 Q 更新的列名保存在 `fields`。分歧时间为空表示窗口内未观察到。
- `reference`、`dense` 和 `future` 的分母为 600 的地图步数上限次幂。短、中、长图的上限分别是 16、20、25。密集记录的 `whole` 先 Base64 解码，再 zlib 解压。每个分子占能容纳分母的最小整字节数，按大端、时距优先、每步四格排列。每条序列保留解码后的整数摘要。
- `future` 的每行是原配对 MM、MR、RM、RR 和改变配对后的 MR、RR。MM 和 RM 沿用同一列。只在同一位置内错配不同未来编号。重抽和时距不会增加独立训练样本。

## English instructions

To check the two coupling experiments from a public checkout, run `python tools/replay_couplings.py anchor --seed 7310057` and `python tools/replay_couplings.py future --seed 7310057`. Omit the seed for all scheduled maps of either kind. This verifier shares the integer reference graph and factual training routine. It reconstructs the physical circular buffer and implements candidate selection and rejection sampling separately. For the two equal-write controls it predicts the recorded checksums from the native paths. For each future it verifies all eight cells, including the two repeated entries of the M column, and both first action splits. The public map digests use decoded values, so the choice of compressor does not affect the comparison.

Run the first four commands in a fresh checkout. The stand-alone audit reconstructs the primary mean, seed intervals, classification counts, timing misses and coupling contrasts using only public files. Pass `--json` for machine-readable diagnostics. The second command checks every main summary. The third computes deterministic bounds on the empirical bootstrap quantiles. The last command inventories local receipts. An empty private run inventory is normal in a clone.

On a busy host, `python tools/replication_frames.py` can replace the dense collection command. This post-registration scheduling option evaluates each of the three exhaustive interventions in its own batch with the original full forward routine. It then rebuilds the whole map and checks replay identity, all frame hashes and all complete steps. The map and the three separate forward batches have separate timing receipts. Use `--verify` on this tool for the latter, then check the entire dense panel with the original verifier and extractor.

Use `python tools/trace_replication.py --case short/7310001/1500 --h 128` to rebuild one map. The case identifier gives the map, training seed and intervention step. The extra horizon may be any complete step from 0 to 512. To reproduce actual training use CPython 3.14.6 and the commands in the single-seed or full-grid blocks above. These are serial CPU jobs. A repeated collection checks existing records and computes missing ones. A stop flag in the project root is respected. Only a complete local run supports `--raw`.

The portable panels store success probabilities or exact counts in MM, MR, RM, RR order. The later record is the second letter. The denominator is 600 raised to the map limit. A dense path contains 513 rows. Decode Base64 and inflate zlib, then read unsigned big-endian integers, with the smallest byte width that holds the denominator. Additional future rows append the two alternative R-column cells. CSV values are probabilities. Multiply differences by 100 for percentage points.

The new reader exports `paid-write-timeline/1` for both cohorts. Use `sample` to identify the cohort and append `address` to the reader URL to reopen the case. The design and observation digests identify that cohort's own sources. The optional `diagnostic` field is populated only for the new cohort at 128 steps. The earlier reader keeps its separate `paid-write-case/1` format.

Run `python tools/replication_components.py` for a lossless reconstruction of the 4,608 diagnostic entries from the compact columns. It checks the signed terms against the independent integer outcomes, verifies word and state accounting, and reconstructs all 1,536 map digests in order. Add `--case medium/7310502/4500` to print one reconstructed entry. Replaying the actual training trajectories is a separate operation using `trace_replication.py`. Run `python tools/replication_screening.py --json` to reproduce the conditional intervals for missed effects and sign reversals.

The [additional terminal audit](replication-forward.md) stopped at the pilot. Its 255-second allowance was below the 3,248-second minimum forecast. This release has no 029 result panel. All four prespecified exhaustive seeds in 024 were checked. To run your own optional audit in a separate copy, use `python tools/check_replication_forward.py --pilot`. Supply an integer time budget in seconds with `--plan B` to the same script. If the timing rule permits a plan, run `--all --create`. The default review and `--case` commands need that independently generated result.

Run `python tools/verify.py --demo` for a clean startup with no original runs. A full checkout also supports `python tools/verify.py --full` using Python 3.14 and Node.js. Only Git checkouts support `python tools/bundle.py --check`. Optional real-browser exercises use an installed Playwright Core with Chrome or Edge. Run `node --single-threaded tests/browser_replication.js chrome` or substitute `msedge`. No web server is required.
