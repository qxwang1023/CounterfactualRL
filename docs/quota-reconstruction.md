# 024 · 从逐项证据到统计结论

[English](#independent-reconstruction) · [主协议](quota-protocol.md) · [先看名单](quota-replay.md) · [辅助检查](../config/quota-verification.json)

### 全新克隆能核对什么

先按[封存顺序](quota-replay.md)检查三个阶段。如果想先评判名额和队列，在 `--through queues` 停下。下列命令进入揭示后的复算。均在仓库根目录运行。

|命令|核对范围|
|---|---|
|`python tools/quota_evidence.py`|将实付、全池差值、分歧轨迹、独立复算和分阶段计时逐块接到原队列|
|`python tools/quota_analyze.py`|从公开表重算 20,000 次配对重抽、同分分布、两组各 512 次打散以及计费|
|`python -I -S tools/check_quota_math.py`|仅用标准库独立重建所有队列及实付集合，再复算统计、机制和价格|
|`python tools/quota_extremes.py`|原始学习器复跑指定反例和对应入选者，前向传播整数概率质量|
|`python -I -S tools/check_quota_cold.py`|另一套坐标模拟器复建同一批案例、每颗种子的全部九处终点和指定路径|
|`python -I -S tools/check_quota_cold.py --block 0`|从头重算一个完整八种子块的 72 个位置，包括池外位置|
|`python -I -S tools/check_quota_cold.py --all`|按登记顺序重算全部块。单线程，可能需要数小时|

两条统计命令均可加 `--quick`。这样会检查随附的打散行及汇总，省略重新生成两组置换的步骤。主重抽和区间仍会全算。`--all` 重做的是计算，原始训练受登记解释器约束。复核一块时可以换成 0 至 1279 之间的编号。

### 先锁定选择，再拼接结果

`quota-outcomes.json` 以物理位置保存非零的 MM − RR 分子。未列出的分子为零。分母是 600 的地图时限次幂。无首次动作分歧时 MR = MM、RR = RM。出现分歧时额外保存 MM、MR、首次分歧、溢出提议数、重置和轨迹差异。结合 `quota-seats.json` 中的 MM − RM 可还原该行四个端点。审计行须与 `quota-paid.json` 一致。未分歧且未被审计的行仅凭投影不能知道绝对基准值。需要绝对值时可从头重算。

`quota-results.json` 的统计内容只依赖科学记录。`quota-costs.json` 单列机器计时和运算计数，`quota-timing.json` 将费用接到同一个统计结果。不同机器不应复现相同纳秒数。`--quick` 仍检查这些表的关联及逐块会计恒等式。程序按每对规则、每块分别核对花费上限，不能把未花完的时间拿到别块。

独立统计复算先在物理位置上做集合运算，再按整块取样、逐列求和并排序插值。同分核对枚举旧规则在重叠组中选中的具体位置，保留这组位置对新规则同分排序的约束。打散核对逐席选取最高边际优先级。时间核对通过累计曲线找出可负担的最长前缀。每种核对都与完整表比对，防止总命中一致掩盖位置、费用或错失原因不一致。

### 额外的独立模拟

在样本登记完成后、正式采集前，增加[独立环境核对](../config/quota-verification.json)。这项核对不参与权重选择、样本量、名额或推断。原方案内的全池扁平数组复算和原学习器子样本照常执行。

坐标模拟器从地图和训练编号出发。它自己生成合法动作、奖励、终止和重置，用真实经验的写入序号找回 2,048 容量环形缓冲区中的样本。先记录 M 的行为和每次提议使用的随机数，再从干预时的写入前表重建两个在线后续和两个交叉重放。冻结评估按剩余时间反向递推。每个可达状态的概率权重合计为 600，探索分 12，贪心分 588。提前获胜时将剩余步数对应的总权重计入终点。

核对完整块时，模拟器先完成整个块的训练和四格结果，再按原提名集合核对审计答案和定价子集。比较的是科学内容，包括经验与最终表的摘要。机器耗时和执行次序需要另查。每条规则确实各运行了多少 R 分支，须回到原始审计记录及分阶段提交核对。独立重算重合位置时，一份相同答案可以核对多份回执，不能据此降低原费用。

### 如何读反例

按[预定标准](../config/quota-supplement.json)选两个错失类别，再为两个主要规则各取绝对漏报最大的例子。同一位置可满足多个标准。空类别保持为空，涉及同一训练编号时只重跑一次全部九处。每个错失位置优先配对同单元最后一个入选的非目标，其次取其他场景最后一个入选的非目标，若仍没有则取最后入选者。零名额时没有可配对者。

直接换人和顺序加席是两个问题。若入选者本身也是真例，替换它不能增加净命中。若遗漏者排在另一个未入选者之后，多给一席未必能轮到。轨迹中的中间时点仅用于解释分歧。唯一登记的终点仍是 128 步，任何例子都不改动实际名单。

### 原始记录仅在采集机

`python tools/quota_evidence.py --raw` 核对全部本地单元与两份投影。`python -I -S tools/check_quota_math.py --raw` 独立解压、查依赖、比较每项端点和计时字段。`python tools/quota_extremes.py --raw` 将案例对照原始路径。三者都需要采集机的 `runs/044` 至 `runs/053`，不能在缺失本地材料时自动生成替代记录。重做训练见[另存副本操作](quota-replay.md)。

## Independent reconstruction

First inspect the [three commitments](quota-replay.md). Stop at `--through queues` to judge the decisions before opening audit answers. The command table above covers post-reveal checks, in order, from the repository root.

The first command binds portable observations to the paid selections. The second reproduces inference, conditional lotteries and accounting. The third performs a separate standard-library calculation. Either statistical command accepts `--quick` to reuse the published permutation rows and check their summaries. Both still perform all 20,000 primary paired draws.

The next two commands reproduce the selected examples using the original learner with forward integer probabilities and a separate coordinate simulator with backward recursion. Use `--block 0` to re-create all 72 positions of block zero, or choose any block through 1279. Use `--all` to reproduce every block on one thread. Allow hours for the latter. Follow the registered interpreter requirements for the original collection.

The outcomes file stores sparse signed MM minus RR numerators in physical order. Missing numerators are zero. The denominator is 600 raised to the map limit. Until the actions diverge, MR equals MM and RR equals RM. For split paths the extra MM and MR columns and the previously sealed MM minus RM numerator identify all four endpoints. The projection alone does not give absolute levels for unaudited unsplit paths. Recompute them if needed. Audited positions must match the earlier paid table.

The scientific result has no clock input. A separate timing table links that result to the machine's original nanosecond records. Timings vary between runs. The independent reader uses bit sets for paired gains, sums ordinary columns on every bootstrap draw and interpolates the sorted sample. For cutoff ties it enumerates which old winners lie inside refined tie groups. It assigns seats one at a time during redraws and inverts cumulative price curves for equal-time comparisons, keeping balances within their original block.

The extra simulation check was specified after the sample lock and before collection. It leaves both the registered full-array replication and the original-learner subsample intact. It implements legal moves, rewards, deadlines and resets directly from coordinates. Insertion numbers recover the chronological entries represented by the 2,048-slot ring. A factual log of proposal words supports both online continuations and both crossed replays. Frozen evaluation propagates integer weights by remaining time, allocating 12 units to exploration and 588 to greedy actions at every state. Early wins carry the full remaining weight.

For a complete block the simulator generates all outcomes before attaching the actual selections. Check the scientific digests of the M records, independent prefix projections, four-cell census, array replica, paid answers and price population. A shared answer can validate multiple receipts during reconstruction. The original per-rule continuations are charged separately. Neither their physical execution nor the original timings can be certified by scientific equality alone.

The example classes are fixed. A single position may qualify several times. Empty classes remain empty. Check all nine positions per relevant training identity. Prefer the last selected non-target in the same cell, then the last selected non-target outside the scene, then the last selected position if any. Exchanging two targets adds no hit. Giving one additional seat to a scene need not reach the omitted candidate. Intermediate snapshots are explanatory only. The registered endpoint stays at 128 steps.

On the collection machine add `--raw` to `tools/quota_evidence.py`, `tools/check_quota_math.py` or `tools/quota_extremes.py` to validate the private originals. These checks require runs 044 through 053. Missing files are never replaced by a new observation. See the [replay instructions](quota-replay.md) to create a separate run.
