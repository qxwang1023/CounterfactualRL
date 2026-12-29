# 复现研究结果

[项目首页](../README.zh-CN.md) · [English](reproduction.md) · [运行索引](runs.md) · [实验协议](protocol.md)

## 在完整下载中核对

在项目根目录执行。使用 Python 3.14 和 Node.js 24 可以运行所有检查。Python 3.10 起可运行基础演示，标准库已足够。保留 LF 换行，避免文件摘要在解压或编辑时改变。

|目的|命令|行为|
|---|---|---|
|快速体验|`python run.py demo`|生成手工页和短图样本|
|验证纯源码|`python tools/verify.py --demo`|在没有原始运行目录的临时副本中生成手工页、首页和三份写入研究页，核对可恢复绕路、时间轴和审计名单|
|检查已保存的数据|`python tools/verify.py --python-only`|校验研究配置、单测、冒烟、断点、数据、表格和七页内容，含[原四格对照](write-reproduction.md)、[新样本复核](replication-reproduction.md)和[有限预算审计](screen-reproduction.md)|
|加入交互检查|`python tools/verify.py`|另用 Node.js 核对 Python 与 JavaScript 的实现、控件、真实磁盘样本和模拟验收报告|
|逐文件重建|`python tools/check_rebuild.py`|在临时目录重建全部报告文件，要求文件名与内容逐字节一致|
|完整检查|`python tools/verify.py --full`|标准检查、独立重建，按页遍历 1,274 个案例与动作组合|

重建与完整检查需使用原研究的 Python 3.14。不会改写随附报告或新增正式训练记录。`--python-only` 也可与 `--full` 合用以省略 Node.js。交互检查生成的独立样本目录会打印在终端中。页面实际显示和原生窗口按[操作指南](replay.zh-CN.md)单独核对。若要有意更新公开结果，先阅读[贡献指南](../CONTRIBUTING.md)。

### 末端核验中断后如何继续

核验每 100 条记录保存一次进度。每批限时 165 秒，如有更早的会话截止时间则以它为准。回放中超时、按 Ctrl+C 或遇到 `STOP_REQUESTED` 时也会保存已完成的末端，原报告保持不动。准备继续时再移除停止标记。

|中断的任务|继续方式|
|---|---|
|临时重建，包括 `verify.py --full` 中的末端核验阶段|运行 `python tools/check_rebuild.py --resume`，在新的临时目录重建并比对全部报告文件。|
|直接运行 `tools/audit.py` 生成核验表|运行 `python tools/audit.py --resume`。所有组通过后写入核验 JSON 和 CSV。|

两条命令的断点分开存放在 `.local/audit/`。只恢复自己在本机生成的断点。每条原始记录、耗时和曲线都会重新检查。只有程序、解释器、配置、记录摘要和预算轴均匹配的末端才可复用。断点损坏时去掉 `--resume` 从头计算。核验成功会清空已存末端。`verify.py --full` 始终从头计算，还会测试页面控件。

## 只复现一个关键失败

```sh
python tools/reproduce_cell.py 8 medium 111 C1
```

这会在内存中复训下面的单元并比较科学结果，忽略耗时。完整记录已经随项目提供。

## 最值得查看的第 7 步

打开 [单文件回放](../report/branch.html) 或 [原轨迹 JSON](../report/learned-error.json)。它来自中图种子 111，C1 在总预算 12,000 时冻结评估的第 1 局。选例规则是从 60 个地图与种子组合中，找出 C1 相对 B1 的最大面积退步。

![第七步的原动作序列和两条分支](../report/decision.svg)

原动作向左后，剩 13 步，最短路需要 14 步。改成向下后，12 步就有一条可行路径。照旧执行仍会超时，重新规划能在第 19 步抵达。冻结策略在 96 次配对尝试中成功 **0 次**。把所有后续动作按策略概率加权，得到约 **0.0000455%** 的正概率。递推计算是评测完成后增加的展示诊断。

[C1 原始记录](../runs/008/cells/medium-111-C1.json) 的面积为 0.04844，末端成功 0/32。[B1 计费对照](../runs/008/cells/medium-111-B1T.json) 的面积为 0.46250，末端成功 32/32。另有 [选例依据](../report/failure.json) 和 [七个替代动作的证据](../report/intervention.json)。

## 读懂完整结果

![固定真实步和总转移的成功率曲线](../report/curves.svg)

![两种预算下的配对面积差](../report/effects.svg)

固定真实步时，TD 优先 D1 相对 C1 的收益尚不能区分。每步模拟四次时，延长分支、逆序逐步更新都提高了面积。R4 在真实步口径下的面积达到 0.763，末端成功率却低于 B4。把模拟计费后，R4 的面积比 B4 低 0.0765。此口径下，精确时钟主实验长图的所有运行均未在末端达到 80%。只有 [B2 种子 106](../runs/008/cells/long-106-B2T.json) 之前曾经达标，在 11,400 步时成功 26/32，12,000 步时降为 0/32。

另外两组复核说明结论依赖条件。统一使用 A 采集的真实行为带后，固定真实步时 C1 减 B1 为 −0.0147，95% 区间 [−0.0393, +0.0083]。若把不同剩余时间合并，A 的面积从 0.260 升到 0.740，R4 从 0.763 降到 0.099。合并表项会混淆不同截止条件。两次复核沿用同一批独立种子。

![最后一千次更新的路口首选与整局胜率](../report/drift.svg)

## 方法与计费

|代号|训练规则|
|---|---|
|A|每个真实转移更新一次 Q 值。|
|B|从最多 2,048 条最近的真实转移中均匀、有放回地抽取并重放。|
|C|抽取已见真实快照，用已知环境模拟另一个合法动作。|
|D|在 C 的基础上改变分叉点。15% 均匀抽取，其余从 4 个候选中选择真实 TD 误差绝对值最大的快照。|
|M4|将 4 次模拟用于连续片段，第一步换动作，后续按行为策略执行。遇终止再从新快照补足。|
|R4|沿用 M4 的模拟规则，每段内逆序做单步 Q 更新。|

C 和 D 的数字代表每个真实步另抽 1、2 或 4 个分叉快照。每个状态含等待在内只有 2 至 4 个合法动作。允许重复抽到相同状态。B 匹配同档模拟组的额外更新数，重放缓存不调用环境。

|预算 12,000|真实步|模拟步|回放更新|Q 更新|
|---|---:|---:|---:|---:|
|B1 固定真实步|12,000|0|12,000|24,000|
|C1 固定真实步|12,000|12,000|0|24,000|
|B1T 固定总量|12,000|0|6,000|18,000|
|C1 固定总量|6,000|6,000|0|12,000|

原始文件的 T 后缀表示 B 的总量调度。固定总量时 B 有更多真实交互，因此总 Q 更新数高于 C。报告单列诊断、评估及墙钟时间。在线学习器的访问状态可能不同。所有模拟方法都需要准确的环境模型。

**指标。** 从预算 0 起，每隔 600 个预算单位冻结评估 32 局，探索率 0.02。面积按实际预算做梯形积分后除以 12,000。成功率取最后一个检查点。首次达标指首次达到 80% 的预算，CSV 中的空值表示未达标，条件中位数排除空值，同时列出达标数。末端关键失误率以动作前仍可行的决策为分母。评估随机带在检查点和方法之间共用。95% 区间按整个训练种子配对重采样 5,000 次，其余切片作描述性对照。

主表键包含剩余时间。成功、卡门、超时均停止自举。求解器只诊断和验收，建图节点单列。可查看 [实验协议](../docs/protocol.md)、[结果解读](../docs/findings.md)、[统计汇总](../report/summary.json)、[单元指标](../report/metrics.csv)、[曲线计数](../report/curves.csv) 和 [末端审计](../report/audit.json)。

## 从源代码运行

```sh
python run.py demo
python run.py smoke
python run.py report
```

- `demo` 输出三个手工样例，生成 [manual.html](../report/manual.html) 与 [demo.json](../report/demo.json)。这个独立小页面的策略是均匀随机策略。
- `smoke` 用种子 11、23 在短图训练只用真实步的基线，检查数值结果。
- `report` 校验已存数据，重算统计、CSV、图表和单条轨迹。缺少完整锁定实验时，若目录中没有首页则生成手工首页，已有首页会原样保留并给出提示。此命令不训练。

核心只用 Python 标准库，在 CPU 上串行运行。可选的 JavaScript 测试使用本机 Node.js。

## 复现与恢复

```sh
python tools/verify_lock.py
python run.py experiment --minutes 20 --resume
python run.py experiment --profile logged --minutes 12 --resume
python run.py experiment --profile clockcheck --minutes 8 --resume
python run.py report
python tools/audit.py
python tools/drift.py
```

默认配置为 [study](../config/study.json)，后两项为 [共同输入](../config/logged.json) 和 [合并时钟](../config/clockcheck.json)。已有同条件结果会校验后复用。配置、地图摘要、科学代码或 Python 次版本改变时，新建数字目录。种子 101 到 120 未用于开发迭代。[运行索引](../docs/runs.md) 记录了前期各轮对照。

加 `--max-batches 1` 只做一个新单元。每个单元原子落盘，到时或中断后重复原命令即可。根目录的空文件 `STOP_REQUESTED` 会让程序在批次间安全停止并保留该文件。打算恢复时再移除它。项目无需系统计划任务、常驻服务或后台训练。

`audit.py` 重放全部已保存的末端并写出[逐策略概率](../report/endpoint-probabilities.csv)。`drift.py` 仅在内存中复训 B2T 的一个单元，还原较早检查点并保存[逐次更新数据](../report/drift.json)。随附记录来自 Python 3.14，复训单元会核对主次版本。

## 单项诊断命令

```sh
python -m unittest discover -v
python tools/recovery_check.py
python tools/history.py
python tools/reproduce_cell.py 7 long 11 M4 --historical
python tools/reproduce_cell.py 8 medium 111 C1
python tools/inspect_run.py 8
python tools/tables.py
python tools/check_release.py
python tools/check_engine.py
node --single-threaded tests/check_bindings.js
```

最后两条需要 Node.js。恢复测试让一个独立测试进程中途退出，再与从头运行的结果比较，排除耗时。单元复训命令使用本项目附带的编号和原科学代码。完整交付检查需要随附数据，会核对相对链接、图表、离线页面、CSV、源码摘要和原始记录。JavaScript 检查覆盖转移、分叉和控件替身。

给 Node 控件测试加 `--review-all`，可对每个决策步的七种动作逐一复核文件、导出报告、导入分析、核对原件、定位回放并保存复测。加 `--save-traces` 可保留测试文件和两组故障示例。`node --single-threaded tests/check_acceptance.js` 另测复测起点、浏览器版本识别和权限受限时的行为。[浏览器验收记录](../docs/browser-acceptance.md) 说明如何复验已保存的报告以及在 Edge 中手动检查。020 可读取 011 至 016 的旧报告。可选的 `node --single-threaded tests/browser.js msedge` 直接使用磁盘文件，覆盖真实下载、文件选择事件、摘要和布局。在 Chrome 中将最后一个参数改为 `chrome`。安装测试库的方法见上方浏览器验收记录。

可按原轨迹、照旧回放、重新规划的顺序传入三个文件，独立验证动作、种子及每个快照。首屏默认第 2 步改向上，检查 C1 预算反例时另加 `--step 7 --action S`。Node 控件测试加 `--save-traces` 后可在 `.local/` 生成一组独立的测试文件。

```sh
python tools/check_traces.py trace-short-original.json trace-short-suffix.json trace-short-plan.json
```
