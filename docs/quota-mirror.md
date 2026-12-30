# 从地图重建四个终点 · Rebuilding the four endpoints

这是在获取 024 确认样本前增加的[软件交叉检查](../config/quota-mirror-plan.json)。[主方案](quota-protocol.md)与
[原重建计划](quota-reconstruction.md)保持不变。预演只使用已发布的 023 数据和预留工程样本。
对 024 运行时需要先有全体队列、实付清单、普查和分析材料。排序器没有调用这个程序的入口。
重建不增加确认样本，也不计入在线筛查或抽查成本。

## 两条可独立运行的路线

- [坐标实现](../tools/check_quota_cold.py)用 Python 标准库逐步生成合法转移，用按时间存放的真实经验恢复抽取对象。终点评估从未来向当前递推。
- [JavaScript 实现](../tools/quota_mirror.js)复用原有的 [keys/1 网页世界](../web/engine.js)，从地图枚举按剩余步数分层的图，使用独立的双精度数组、物理环形槽与前向概率质量递推。它用与 Python 兼容的整数字序列重建原始随机流。行为抽样用 53 位，索引抽样保留拒绝步骤。R 的备选动作先消费 M 的尝试字，数量不足时才从约定的独立流补齐。

单线程 Node 子进程每次接收一颗种子、块内下标和可选的轨迹位置。四个终点都由该进程直接计算。父进程在每八颗种子的 72 个位置全部算完之后，才依照各规则的实际次序抽取相应的 RR 校验值。若同一位置被多条规则选中，每条规则都须匹配。这样的校验可以发现名单与科学记录不一致，不能证明曾独立支付几次计算。实际执行次数和耗时还要核对原始回执、计时表及版本历史。

不输出轨迹时也重算干预前后表值、两条行为轨迹摘要、首次分离、重合、重置、溢出和四个终点。示例另核对干预前决策、更新账单、原始转移与中间时点。全部终点按整数比较，分母为 `600^L`，其中 `L` 取 16、20 或 25。训练仍使用二进制双精度。两条路线共同依赖地图、协议、序列化约定和已提交的回执格式，可能共享解释错误。两者不能替代下一次独立抽样。

## 公开复核

从仓库根目录按顺序执行。需要 Python 和 Node，无需网络、第三方数值库或本地实验目录。`--all` 会按块重训整个相应队列，可用 `--block 0` 先检查一块。只有完整队列才有全局聚合摘要。

```sh
python -I -S -B tools/check_quota_runtime.py
python -I -S -B tools/check_screen_mirror.py --all
python -I -S -B tools/check_quota_mirror.py
python -I -S -B tools/check_quota_mirror.py --all
python -I -S -B tools/check_quota_cold.py --all
```

第一项枚举三张图的可达状态、合法转移、13 种确定性表值配置与随机流边界。第二项只对照开发集 023，复原旧版十条规则另加的零支持哨兵。第三项会重训 024 案例所在的完整块并比对轨迹。最后两项应给出完全相同的 `ordered` 和六个分阶段摘要。`price` 对应登记过的计时子集。逐块重算的对象是科学数值，机器耗时与文件写入时间另行保存。版本先后顺序可按 [提交历史说明](quota-history.md) 检查。

---

This [software cross-check](../config/quota-mirror-plan.json) was added before observing the 024 confirmation cohort. It leaves the
[primary protocol](quota-protocol.md) and [reconstruction plan](quota-reconstruction.md) unchanged.
The rehearsal uses published development data from 023 and reserved engineering fixtures. The 024
check requires committed selections, paid receipts, a census and analysis. It adds no independent
samples. Its execution time is excluded from online screening and auditing costs.

The [Python route](../tools/check_quota_cold.py) uses coordinate transitions, chronological real
experience, and a backward recursion. The [JavaScript route](../tools/quota_mirror.js) builds a
time-layered graph from the existing [keys/1 web environment](../web/engine.js). It uses binary64
tables, a physical ring of real transitions and forward propagation of probability mass. It recreates
53-bit behavior draws and rejection sampling for indices. R first tries the proposal words consumed
on M, then draws from the designated overflow stream if needed. Exact endpoint comparisons use
integer numerators over `600^L` with L equal to 16, 20 or 25.

The single-threaded Node child gets only a seed, its index in the block, and optional trace slots.
It simulates all four endpoints. Only after the block is complete does the parent project its RR
records onto each paid list, preserving order and overlap. Matching signatures cannot by themselves
establish how many times a computation was paid for. Check the raw receipts, timings and version
history as well. Agreement also cannot rule out a shared misinterpretation of the protocol. Both
routes depend on the same maps and evidence schema.

Run the commands above in order, offline from the project root. The first checks the reachable
graph, legal transitions, 13 synthetic tables per map and random stream boundaries. The second
checks 023, including the zero-support sentinel in addition to the ten regular rosters. The third
reconstructs whole 024 example blocks and compares the detailed traces. The last two should print
identical `ordered` and six per-stage signatures for 024. The `price` signature covers only the
registered timing subset. Machine time and file timestamps are separate. Use `--block 0` for one
block. The whole-cohort digest requires `--all`. See [commit history checks](quota-history.md)
for the order of publication.
