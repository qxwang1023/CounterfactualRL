# Run index · 运行索引

[English guide](../README.md) · [中文指南](../README.zh-CN.md) · [Study lock](../config/lock.json) · [Audit](../report/audit.json)

The table below covers the original runs 001–010. Each contains one parameter record with a checksum and one JSON file per layout, training seed and raw method. The signatures are content hashes for detecting changes. They do not authenticate an author. The table counts physical training cells. Training and scoring share checkpoints across the two views when possible.

For the local single-update study, see the [011–020 record index and reconstruction commands](write-reproduction.md) and the [four-cell results](write-results.md). The 64 training seeds in that study are separate from the earlier development and evaluation seeds. Supplemental checks and repeated futures never increase that seed count.

单次写入分叉实验使用本机编号 011 至 020。见[记录索引与复算步骤](write-reproduction.md)和[四格研究结果](write-results.md)。下表仍只列原研究的 001 至 010。

The [replication guide](replication-reproduction.md) maps local records 021–026 to a separate pilot and five studies on 512 fresh training seeds or their preselected subsets. Additional diagnostics start at 027. Portable evidence is in [config](../config/). Local run numbers and project version numbers have different meanings.

[新样本指南](replication-reproduction.md)列出计时编号 021、正式运行 022 至 026 和 027 起的补充核验。新样本共 512 颗训练种子，密集检查、同写入对照与未来重抽都使用其中的预选子集。运行编号与项目版本分别管理。

The [audit guide](screen-reproduction.md) covers 030 (timing), 031–032 (M and the queue), 033–036 (paid checks, census and two independent reconstructions), 037–038 (pre-reveal diagnostic windows and queues) and 039 (sensitivity checks). The supplementary reversal, redraw and one-step checks are 040–042. Read the [locked design](../config/screen-lock.json) and [sealed rankings](../config/screen-queues.json) to recover the order of collection. Numeric directory order has no timing meaning.

[有限预算审计](screen-reproduction.md)的本机目录为 030（计时）、031–032（M 与排队）、033–036（付费抽查、普查和两次独立重建）、037–038（揭示前的诊断窗口和排队）、039（敏感性复核）及 040–042（两种反转、兼容重赋和单步替换）。037–038 已在 033 之前完成。原始文件留在本机，公开副本提供逐块证据和重建命令。

[Published record digests](../config/records.json) cover all 2,277 files in the ten supplied runs. Each numeric entry counts the files and stores the SHA-256 of a JSON object mapping project-relative POSIX paths to lowercase SHA-256 hashes of file bytes. Keys are sorted, with compact separators, UTF-8 and no trailing newline. Run `python tools/check_release.py` to verify the recorded inputs. Additional local runs are outside that inventory.

[原始记录摘要](../config/records.json)按运行编号核对随附的 2,277 份文件，包含参数、训练结果和耗时。请保留 LF 换行。新编号的本机实验默认不随仓库提交。

|Run|Profile|Purpose|Seeds|Cells|Cell seconds|Signature prefix|
|---|---|---|---:|---:|---:|---|
|[001](../runs/001/parameters.json)|[smoke](../config/smoke.json)|Short baseline|2|2|0.168|f92c24845bd8|
|[002](../runs/002/parameters.json)|[validation](../config/validation.json)|Replay, branches and TD priorities|5|195|130.477|2d505c016d19|
|[003](../runs/003/parameters.json)|[depth](../config/depth.json)|One-step or continued simulation|5|30|33.841|e73c07eb8a88|
|[004](../runs/004/parameters.json)|[order](../config/order.json)|Forward or reverse backups|5|30|35.173|246e12ad5d82|
|[005](../runs/005/parameters.json)|[pooling](../config/pooling.json)|Share all remaining times|5|150|85.548|97ecb0cff701|
|[006](../runs/006/parameters.json)|[tail](../config/tail.json)|Keep the last four ticks distinct|5|90|53.293|ae60fdcef822|
|[007](../runs/007/parameters.json)|[shared](../config/shared.json)|Hold real action logs fixed|5|150|84.766|4c071dfed1bd|
|[008](../runs/008/parameters.json)|[study](../config/study.json)|Locked online comparison|20|900|633.880|6e0e786ddc7e|
|[009](../runs/009/parameters.json)|[logged](../config/logged.json)|Locked shared-input check|20|420|247.840|e374b09d9530|
|[010](../runs/010/parameters.json)|[clockcheck](../config/clockcheck.json)|Locked pooled-clock check|20|300|132.734|884abe05541f|

**Cell seconds** sums each record's `seconds.cell` before file writes. It includes the solver, training, evaluation and recording preferences in memory. CLI wall time also includes loading, validation, locking, persistence and progress reporting. For the three held-out commands it was 744.745, 265.686 and 143.822 seconds respectively. Times depend on machine load.

## Reading the raw records

The original dataset has 2,267 cells. The [design](protocol.md) predates the relevant training comparisons. The development split uses 11, 23, 37, 47 and 59. The smoke test uses only 11 and 23. Runs 008 through 010 reuse the same 20 evaluation seeds, 101 through 120. Do not add the sensitivity runs to the independent sample size.

- `parameters.json` contains the exact config, maps, version, Python major and minor version, map digest, scientific file digests and run signature.
- `cells/medium-111-C1.json` is an example filename. Its `job.id` binds the run signature, layout, seed and method. The checksum binds the job, result and timings. The scientific equality check excludes timings.
- `result.points` are sorted by real steps. Select indices from `result.views.real` or `result.views.total` before computing a curve. For C1 at cost 12,000 the total view ends at real step 6,000. For C4, D4, M4 and R4 it ends at 2,400. Using the last physical record for both axes would overcharge the model.
- A replay filename with T uses the fixed-total allowance. The normalized label B1 covers B1 in the real view and B1T in the total view. The [metrics CSV](../report/metrics.csv) contains both the normalized and raw names. It has 1,440 rows. The [curve CSV](../report/curves.csv) has 30,240 rows, including budget zero.
- `policy` contains tied maximizing actions at the last real checkpoint. Independent evaluation files store earlier budget endpoints in `other_endpoints`, keyed by real steps. A missing preference means a uniform tie. `q_hash` covers the full terminal Q table. Some early development runs predate additional counters and endpoint storage.
- `seconds.training` is cumulative, `seconds.evaluation` is per checkpoint and `seconds.search` covers graph construction. The view-specific times include only the selected evaluation points. Summing view times would count some work twice.
- A logged A record contains the real behavior string in action order N, E, S, W, PICK, OPEN, WAIT encoded as digits 0 through 6. Its paired learners store the digest. Each uses the same ordered stream up to its budget.

## Exact source recovery

```sh
python tools/history.py
python tools/reproduce_cell.py 7 long 11 M4 --historical
python tools/reproduce_cell.py 8 medium 111 C1
python tools/history.py --restore 7
```

Python 3.14.6 was used. The manifest checks the major and minor version when repeating a cell. Use LF line endings as specified in the repository. `history.py` checks the six SHA-256 values per run. It applies the line edits in [history.json](../config/history.json) only to matching source bytes and verifies the result before use. The source differences include the pre-instrumentation runner and evaluation comments recorded in run 007. No Git checkout is required. The historical option works in a temporary directory inside the project. It uses the original maps, schedule and training code plus current support routines for storage and verification. The optional restore command writes an inspection copy under `.local/reproduce/007` once and refuses to overwrite it. It does not duplicate the training data.

The calibration audit uses the stored preferences and does no training. The [instability diagnostic](post-study.md) is separate and retrains only the single B2T cell needed to reconstruct the previous checkpoint. No retraining is required for `python run.py report`.

## 中文速查

表中运行号按实际顺序排列。001 为冒烟，002 至 007 用固定开发集迭代，008 为锁定主实验，009 和 010 在同一批种子上复核行为数据和时钟。表中秒数为各单元内计时相加，不含落盘。正式三组命令合计 1,154.253 秒。单元计时的最长记录在 002，为 4.184 秒。

还原流程先按签名匹配配置、地图、环境和代码，再取对应的预算索引。工具不修改旧结果。若要复训早期单元，使用上方带 `--historical` 的命令。源码包和原始结果分开保存，复现统计需要保留对应编号的原始数据。
