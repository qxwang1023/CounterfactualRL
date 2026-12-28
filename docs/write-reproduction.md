# 四格实验复算指南 · Reproducing one paid update

[离线中文](../report/write.html#zh/short/610015/1500/128) · [Offline English](../report/write.html#en/short/610015/1500/128) · [Results](write-results.md) · [Study lock](../config/write-lock.json) · [Plan](../config/write-plan.json)

## 只看结果

用浏览器直接打开本机的 `report/write.html`。可按地图、训练种子、干预步、时距定位。语言和定位记录在网址的井号后，如 #en/medium/610015/4500/128。双击打开时默认显示事后选出的最大绝对偏差例。**个例 JSON** 包含未舍入四格、首笔转移、写入前后 Q、首次分歧、各时距的累计账单和科学摘要。页面无远程依赖。选择或下载不会调用训练器。原三轨回放仍在 [index.html](../report/index.html)。

下列命令从项目根目录逐条运行。归档源码在没有报告时可用第一条生成四格页面。第二条核对页面与内嵌数据。第三条核对所有中英文定位、差值、观察窗、账单与导出。它们不训练。

~~~sh
python tools/build_write_view.py
python tools/build_write_view.py --check-page
node --single-threaded tests/check_write_view.js
~~~

浏览器只读四格页面内的快照。Python 用[精简记录](../config/write-display.json)、[模板](../web/write.html)、[样式](../web/write.css)和[显示代码](../web/write.js)重建。完整源码可独立重建该页。没有原三轨数据时用 `python run.py demo` 和 `python run.py report` 生成手工回放入口。完整项目可另按[原有流程](reproduction.zh-CN.md)复核历史记录。

## 从空白状态复算一颗种子

主引擎使用锁定的 CPython 3.14 和标准库。保持 LF 换行。这里的第一条明确执行训练，独立整数程序也会从空 Q 和初始环境开始生成样本。两者只按地图、种子和固定参数计算。科学摘要包含未展示的缓存来源、轨迹与末表身份。第二条只用整数复算程序，可用于其他解释器的兼容性抽查。

~~~sh
python tools/reproduce_write.py --seed 610001
python tools/reproduce_write.py --seed 610015 --integer-only
~~~

输出包括九个位置的平均绝对偏差、144 个成功率比较、最大数值差和各图摘要。选择的训练种子必须在 610001 至 610064 之内。旧研究、开发和计时种子都没有进入该范围。原计划中的两颗计时种子为 609991 和 609992。完整独立复核需要本机已保存或重新生成的主样本，不能只凭报告中的均值推断正确。

## 已有本机完整研究目录

先查根目录 `STOP_REQUESTED` 并保留该标记。只允许运行一个串行计算任务。每个单元开始、分段和结束检查可用时间、停止标记与资源，未提交的单元重来。签名、身份或数值不符则拒绝复用。不要重写研究设计或把 011 的开发计时当作正式样本。

~~~sh
python tools/write_study.py status
python tools/write_summary.py main --verify
python tools/write_summary.py reverse --verify
python tools/write_summary.py future --verify
python tools/build_write_view.py --verify
python tools/check_write_estimates.py main
python tools/check_write_estimates.py reverse
python tools/check_write_futures.py
python tools/check_write_cancellation.py --integer --compact
python tools/check_write_words.py --compact
~~~

状态命令只列出文件覆盖度。汇总核验会重读相应完整网格并重算数字。程序拒绝残缺、额外或损坏的单元。已有结果不会被覆盖。最后一条是[随机数消耗检查](write-pairing-audit.md)。首次执行会明确重建事实轨迹，已核验的单元保存在 `.local/write-words`。加 `--verify` 时只读核对已有账本。一次独立重跑和一次原引擎单独复制可用以下命令。

~~~sh
python tools/check_write_reference.py main --seed 610001 --fresh
python tools/write_study.py collect main --seed 610001 --replica
~~~

前者每次从零复算该种子的三图。后者的独立副本保存在项目内的 `.local/write-replica/012`。已存在的匹配副本会被复用。

在已有 012、013、014 的本地目录下，也可以用 CPython 3.13.18 对独立整数实现作兼容性核验。将上一段第一条命令中的 `--seed 610001` 去掉即可检查主表全部种子，再把 `main` 依次换为 `reverse`、`future`。保留 `--fresh` 会对每个单元从零运行独立程序并比对旧收据。原始计时字段仍然来自原来的单元。跨版本检查期间另记墙钟即可。原引擎采集仍需 CPython 3.14。

## 从归档清单重新采集

下列过程会消耗本地 CPU 时间。按依赖执行。主清单已经冻结，无需再次定档或执行 lock。运行目录须留给相应编号，若同编号属于其他研究则改在独立的源码还原目录复现。中断后重发该项命令即可核对并复用完整单元。采集命令可加 `--limit 1` 只做一个新单元。

~~~sh
python tools/write_study.py collect main
python tools/write_summary.py main
python tools/check_write_reference.py main
python tools/check_write_estimates.py main
python tools/write_study.py collect reverse
python tools/write_summary.py reverse
python tools/check_write_reference.py reverse
python tools/check_write_estimates.py reverse
python tools/write_study.py collect future
python tools/write_summary.py future
python tools/check_write_reference.py future
python tools/check_write_futures.py
python tools/check_write_paths.py
~~~

主表与次配对各为 192 个单元。预定多路径复验有 16 颗种子，每颗 3 图，每图 3 个位置和 16 组未来编号。每组 8 条，三位置合用一个文件，共 768 个单元和 18,432 对后续路径。每个位置内先检查所有编号的唯一性和首写入身份。原定复验的三个分析量不能混读，详见[重复未来](write-futures.md)。

|本地编号|用途|核对依据|
|---|---|---|
|011|两颗开发计时种子|主清单中保存估时依据，排除正式统计|
|012|主配对 64 颗种子|cells 下的 main 文件，analysis/main.csv 与 main.json|
|013|次配对与预选重复未来|reverse 和 future 分开汇总|
|014|独立构图与整数重建|各角色的来源签名、成功分子、条件估计和区间|
|015|拆分后续真实流、模拟流及状态贡献|[诊断恒等式](write-diagnostics.md)|
|016|两种配对的全位置条件压力测试|[探索方案](write-stress.md)与[极端种子复查](write-conditioning.md)，重叠编号只算一次|
|016/inspection|独立检查预先指定的未来编号|[抽查与个例](write-inspection.md)，复核来源、轨迹、末表和成功分子|
|017|真实更新和模型更新分别观察|[密集检查](write-time.md)，保留短例与摘要|
|018|四个事后个例的多次续训|沿用 016 最初的 128 条，另按编号追加，不增加独立种子|
|019|两种相同写入及交换随机数先后关系|[同写入检查](write-controls.md)，使用原来的干预位置|
|020|分数形式重算每次 Q 更新|[精度检查](write-precision.md)，独立于旧版本号 020|

011 以后是本次研究的本机目录。源码归档保留清单、程序和精简视图数据，原始运行与旧版档案分别存放。不能把重新计时后的运行摘要与旧文件的逐字节摘要混用。新实验的 science 字段只绑定研究输入和科学内容。含时间、内存的外层 checksum 则用于文件完整性检查。

## 复现补充研究

补充研究沿用相同训练前缀。它们是在主结果可见后制定的。归档中的 `config/write-manifests.json` 保存实际选定的六份补充方案，并记录 17 份结果内容摘要与 2 份 CSV 的字节摘要。摘要不含运行秒数或本机内存。用 `check` 核对代码、设计与视图的对应关系。只在需要从零计算这些补充时使用 `restore`，它只写缺少的清单。若发现同编号的不同清单或已有数据但来源不明的目录，会先拒绝写入。它不会伪造计时或研究记录。

已按上一节生成 012 至 015 后，继续执行以下命令。016 要先有 014 多路径核算，018 要先有 016 汇总。读取相同的已完成批次时会核对内容并复用。中断恢复也使用相同命令。最后两条复核跨分析的数字和页面数据。

~~~sh
python tools/write_manifests.py check
python tools/write_manifests.py restore
python tools/write_stress.py collect
python tools/write_stress_summary.py --capture
python tools/check_write_conditioning.py
python tools/check_write_repeat_intervals.py
python tools/check_write_fresh.py
python tools/check_write_match.py
python tools/check_write_stress.py collect
python tools/check_write_time.py collect
python tools/check_write_windows.py
python tools/check_write_equal.py collect
python tools/check_write_equal.py verify
python tools/check_write_words.py --swapped --compact
python tools/check_write_identical.py collect
python tools/check_write_identical.py verify
python tools/check_write_precision.py collect
python tools/check_write_precision.py verify
python tools/write_case_paths.py collect
python tools/write_case_paths.py summary
python tools/write_case_paths.py verify
python tools/check_write_case_pairs.py
python tools/check_write_split.py
python tools/check_write_split_audit.py
python tools/check_write_tables.py --split
python tools/build_write_evidence.py
python tools/write_manifests.py compare
python tools/build_write_view.py --verify
~~~

上述步骤重用当时的样本量。首次设计时，每项都先执行相应工具的 `bench`，再用 `select --available-bytes N` 按较慢开发种子的实测成本和 25% 余量定档，N 为当时剩余字节。每次计时会产生新的时间戳。已有清单禁止再次定档。仅核对已有本机全研究目录时，另可用 `python tools/check_write_ledger.py` 汇总计费、峰值内存和各研究的最长批次。它还需要 001 至 011 的原始数据来验证历史查重及计时凭据。加 `--core-only` 时核对 001 至 015 的依赖及本轮 011 至 015 的执行账本。

[重复未来的区间核验](write-repeat-intervals.md)保留每个位置的全部编号，以整颗训练种子为单位。从六个原始分子独立计算各区间端点和重排界。该工具只读已有记录。

[分组估计方向](write-split.md)对每条路径只使用其他编号来确定计分符号。两份程序均可用 `--verify` 重算。第一份按奇偶分组与逐条留一计算，核对三时距、两种配对和四个事后例子。第二份对 016 的六组完整网格逐条移除被计分的记录，用有理数重新平均，保存正负贡献与极端位置。收据在 `.local/write-split/summary.json` 与同目录的 `deletion.json`。

[沿用原记录的数值解释新未来](write-fresh.md)取原来的两种锁流结果、两者均值、一次在线结果和常数零，逐一对照同一位置重新抽取的在线差。独立的描述性结果保存在 `.local/write-fresh/summary.json`。

[固定 M 时的首次动作核验](write-match.md)仅需主表、次配对及相应整数审计。逐步核对原始首次行动分歧，再枚举可产生 M 动作的行为随机数。它将独立收据放在项目的 `.local/write-match/`。同一套输入可用 `python tools/check_write_match.py --verify` 复核。

019 换锚点保留原定档的 32 颗种子。其余位置用[同写入回归验收](write-acceptance.md)检查 M/M 和 R/R，另以单臂原生随机流核对 R/R。该命令只为软件一致性提供证据。

四例的[配对精度复核](write-case-pairs.md)分开原 128 个编号和仅新增的编号。比较同一编号的两套数值，保留协方差。若再次运行，可加 `--verify` 检查记录是否一致。展开四格页的“换一种随机配对或重抽未来”，可以核对两组各自及合并的平均 D、配对差的标准误和每组 128 条的反向次数。下载文件中 `post_hoc.conditional.paired_D` 按 first、added、all 保存这三行。合并行包含前两行，计算均值时不要再次加入任何一行。

第 128 步附近的[四例完整时序复核](write-windows.md)从原生环境重新生成四格的 1,025 个时刻，用整数序列摘要对照 017。保留原始动作分开与 127、128、129 步各写入的短证据，位置在 `.local/write-windows/`。在四例的离线页展开“事后追踪”，还能逐格查看第 129 步真实与模拟两次写入的 Q 值、目标和贪心动作。两次读数都包括在个例下载里。

## 历史对照与故障注入

以下前三条需原有历史记录。恢复演练在项目内部的临时目录内硬中断一个专用子进程，再串行比较连续运行与续跑的科学指纹，绝不删除项目根目录停止标记。

~~~sh
python tools/check_write_controls.py
python tools/check_pairs.py --with-node
python tools/check_write_anchor.py
python tools/check_write_anchor.py --seed 23 --identical
python tools/check_write_recovery.py
python -m unittest discover -s tests -p "test_write_*.py"
~~~

浏览器自检可使用[原浏览器验收](browser-acceptance.md)已有的本地驱动与浏览器。一次执行一个通道。检查从三轨页打开四格、键盘时距、切换语言、窄屏、真实下载、深链接、重载、无外部请求以及回到三轨页。无头隔离会话不复现个人浏览器设置或原生下载窗口。

~~~sh
node --single-threaded tests/browser_write.js msedge
node --single-threaded tests/browser_write.js chrome
~~~

本次验收中，最初的入口文字较长，导致原三轨页在 320 像素宽时换行，操作栏底边从第 796 像素移到第 825 像素。原检查捕获了该问题。入口改为“四格对照”，保留完整的辅助名称。原测试保持不变，另测链接与地图信息是否位于同一行，并用键盘打开。修正后 Edge 与 Chrome 的 320、360、390 像素宽视口中，操作栏底边分别为 796、766、799 像素。四格页在两种语言各十个宽度下通过，两个浏览器导出的相同个例逐字节一致。

若保留了 012、013 的本机原始记录，还可以串行运行下列穷举核对。每个浏览器各通过实际地址切换全部 4,608 种中英文组合。逐项把页面可见数值、动作、Q 表写入位置、首次分歧和账单对回原始单元。每颗种子、地图和语言构成一个短批次，每次均检查停止信号。它依赖原验收目录下的浏览器驱动。测试不会调用训练器或访问网络。

~~~sh
node --single-threaded tests/browser_write_grid.js msedge
node --single-threaded tests/browser_write_grid.js chrome
~~~

## English quick start

The [standalone file](../report/write.html#en/short/610015/1500/128) embeds its data, CSS and JavaScript. Changing a selection or saving a case launches no training. The URL fragment is language/map/seed/intervention/horizon. The exported JSON uses probabilities and differences as fractions. Displayed differences are in percentage points. Onsets in the selected window are right-censored. The full record in the same download also contains all four horizons.

For an archive without rendered reports, run the three commands in the first section. To reconstruct an entire seed from the map and empty tables, run `python tools/reproduce_write.py --seed 610001` with CPython 3.14. It checks nine positions, 144 probabilities, the first writes, ledgers, ordered tape hashes and the full primary output digest. The independent integer evaluator is available on its own with `--integer-only`. Only the frozen success probabilities use integer arithmetic. Training retains the original floating-point Q updates.

The ordered capture commands above rebuild the primary, alternative and repeated-path grids from the frozen plan. Use one local worker. The collection and audit commands honor STOP_REQUESTED, verify previous units and resume without treating missing observations as zeros. Fixed-record scores and exact evaluators never guide the online action. The main estimate uses 64 paired training seeds. Repeated futures and exploratory checks add no seeds.

For the supplemental analyses, `python tools/write_manifests.py check` verifies the archived designs against the sources. The `restore` command prepares six matching manifests. It creates no observations. The commands from `write_stress.py collect` through `write_case_paths.py verify` above regenerate the secondary evidence. Use `compare` to verify the 17 deterministic summaries and two CSV files against the recorded hashes. The complete local ledger also uses historical and timing observations that are kept separately from the source archive.

For the four illustrations, run `python tools/check_write_case_pairs.py` before rebuilding the evidence. The offline pairing panel and the exported case separate IDs 1–128, the additional IDs, and their union. The standard error is for the difference of paired means. Each future ID contributes exactly once to the union.
