# 024 · 从名额到普查的复核路径

[English](#checking-the-checkpoints) · [预登记](quota-protocol.md) · [身份和资源核验](../tools/check_quota_registration.py) · [封存核验](../tools/check_quota_queues.py)

### 先看决策

在项目根运行。前两条只读公开的开发材料和样本登记。第三条重放 023 的原队列并检查观察截止点。后续命令逐步扩大可读取的材料。`--through seats` 不读取精排队列或付费结果，也不计算精确概率。`--through queues` 不打开 R 记录。

```sh
python tools/quota_registration.py
python -I -S tools/check_quota_registration.py
python tools/check_quota_blind.py --all-history
python tools/quota_ready.py
python -I -S tools/check_quota_queues.py --through seats
python -I -S tools/check_quota_queues.py --through queues
python -I -S tools/check_quota_queues.py --through paid
```

1. `quota-seats.json` 只公开 M 窗口的非零差、不同菜单、回执摘要及每条廉价规则的名额。复算器先看每个已选动作可能对应的两个最外侧贪心随机数，判断另一张表是否可能选不同动作。新分配每次只比较各未满场景的下一席。生产实现则把全部优先级展开排序。
2. `quota-queues.json` 给出全队列的摘要、三个档位各自的有序物理位置，以及所有待审计位置的 MM 端点摘要。复算时按各菜单边界的并集划分 53 位随机数格点，逐区间计算匹配数，整条路径只在最后做一次分数除法。每个块的完整队列可以从上一份材料和同分签重建。
3. `quota-paid.json` 在普查前固定。相同位置的重复答案必须完全一致，按位置合并保存 MM、RR、首次分歧、额外提议数、重置数和最终表摘要。逐规则取回每笔调用的结果，复算与原始付费回执相同的科学摘要。调用次数和不同位置数分别列出。无动作分歧必须有 RM = RR 且不消耗溢出提议。若有分歧，在记录的该步必须能由 M 菜单解释。

公共材料可核对这些等式和各阶段的承诺。要独立检查训练过程或逐次计时，需本地原始回执或重跑。摘要只约束内容。实验的先后次序还要结合分阶段的 Git 提交、互斥锁和流程测试判断。

采集前还须核对另外 64 颗工程种子。8 颗用于停止和恢复，24 颗用于多块联调，32 颗用于完整分期演练。最后一组 44 个单元覆盖 288 个位置，独立坐标模拟要逐项核准 1,152 个整数端点及六类科学摘要。`quota_ready.py` 检查这些回执的范围和一致性，不重新训练。工程用的种子、四块隔离计时的 32 颗种子和正式样本互不重叠。补充登记的时间说明和计费条款分别保存在 `specified` 和 `timing` 字段。解析时拒绝重名键。

### 从头运行

训练代码要求登记时的 CPython 3.14.6。先执行 `python tools/quota_ready.py --train`。`python tools/quota_study.py cold --block 0` 在临时目录重跑指定整块，在每道检查时核对已发布的封存记录。完整复现时间较长。下列示例在新的本地子目录分阶段运行，三次封存都从这次计算的原始记录生成。

```sh
python tools/quota_study.py collect visible --scratch .local/quota-replay
python tools/quota_study.py collect prefix --scratch .local/quota-replay
python tools/quota_study.py collect assign --scratch .local/quota-replay
python tools/quota_study.py seal seats --scratch .local/quota-replay
python tools/quota_study.py collect rank --scratch .local/quota-replay
python tools/quota_study.py seal queues --scratch .local/quota-replay
python tools/quota_study.py collect audit --scratch .local/quota-replay
python tools/quota_study.py seal paid --scratch .local/quota-replay
python tools/quota_study.py collect census --scratch .local/quota-replay
python tools/quota_study.py collect flat --scratch .local/quota-replay
python tools/quota_study.py collect original --scratch .local/quota-replay
python tools/quota_study.py collect screen --scratch .local/quota-replay
python tools/quota_study.py collect price --scratch .local/quota-replay
python tools/quota_study.py status --scratch .local/quota-replay
python -I -S tools/check_quota_queues.py --directory .local/quota-replay/config
python tools/quota_rebuild.py --scratch .local/quota-replay --create
```

最后一步只在独立副本中补全缺失的投影、统计、计时与极端案例，已有结果必须逐字一致。对照公开版时，要求三个封存摘要、结局、科学统计及案例都相同，原始与重测时钟分列。去掉 `--create` 可完整复核这次副本。另见[独立模拟与逐项算术](quota-reconstruction.md)。

`collect` 可加 `--limit 1` 只新增一个单元。相同命令重新运行会验证已有单元。同一块的八颗种子始终归在一起，原学习器复算拆成八个独立写入的单元。根目录出现 `STOP_REQUESTED` 时，程序停下并保留文件。对某个已完成的阶段，把 `collect` 改成 `verify` 可复查原始文件，把 `seal` 改成 `check` 可重建并比对现有封存。`status` 只数文件及检查清单。

`python tools/quota_recovery.py` 在专用测试样本演练两次停止、写入后改名前退出，以及读取一半已有单元后的恢复。若真实中断留下未完成的临时文件，先查清对应目录，再对该次工作副本运行例如 `python tools/quota_study.py isolate rank --scratch .local/quota-replay`。仅移动能识别的本阶段临时文件，保留字节和摘要。损坏的已命名回执、不同的来源和未知文件均会拒绝继续。

### Checking the checkpoints

Run the first command group from the repository root to check the cohort, historical controls, code version and three commitments. The portable checker uses only the standard library. Stop at `seats` to examine cheap allocations without computing p or loading later decisions. Stop at `queues` to reconstruct all decisions without opening any R results.

The final command of the second group adds missing projections, statistical results, timing and checked examples to the separate rerun only. Existing files must agree byte for byte. Scientific outcomes, estimates and examples must match the published study. The two machines' timing results are compared separately. Omit `--create` to recheck that copy. See also the [isolated reconstruction](quota-reconstruction.md).

1. The first file supplies sparse M-column differences and changed menus, receipt digests and all cheap quotas. Check the outermost compatible greedy draws to test whether a split is possible. The separate evaluator picks the best next seat among nonempty scenes. Production sorts an expanded list of all seats.
2. The second file commits the full decisions, lists ordered physical positions at each budget and commits the MM endpoints of future purchases. For exact counts the checker partitions the 53-bit grid at the union of action boundaries. It divides once at the end of each path. Reconstruct every complete order using only the first file and the ticket commitments.
3. The third file precedes the census. Every repeated audit of the same position must have identical evidence. Store each distinct MM, RR, first split, overflow count, reset count and final table digest once. Re-expand each method's ordered purchases, including overlaps, and recover the scientific receipt digests. Without a split, RM must equal RR and there can be no extra proposals. Each first split must be possible at that step given the M menus.

The files support portable arithmetic and cross-checks of content. Inspect raw records or rerun to verify training and individual clocks. Digests alone do not date the events. The separate commits, writer lock and flow tests document the sequence.

Before collection, eight seeds exercise stopping and restarting, 24 test integration across blocks and 32 exercise the entire staged procedure. In the last panel, 44 units cover 288 positions. An independent coordinate simulation checks 1,152 integer endpoints and six groups of scientific digests. `quota_ready.py` checks coverage and agreement of the receipts without retraining. These 64 seeds, the 32 timing seeds and the prospective study are disjoint. The supplemental registration uses separate `specified` and `timing` fields for when the checks were set and how costs are handled. The reader rejects duplicate keys.

Cold training requires the registered CPython 3.14.6. Run `python tools/quota_ready.py --train` and `python tools/quota_study.py cold --block 0` to exercise one complete block in temporary storage. The second command group runs the full cohort in a new private directory and builds its own three checkpoints. This can take hours. Add `--limit 1` to collect one new unit. Reissuing the command authenticates existing receipts. All seeds stay in their original blocks even when the original learner checks one seed per file.

A root `STOP_REQUESTED` file stops execution and stays in place. Replace `collect` with `verify` to check completed raw files. Replace `seal` with `check` to compare a reconstructed checkpoint. Status is an inventory only. `python tools/quota_recovery.py` tests both stop points, actual process termination before atomic replace and a partial restart on separate seeds. After an interruption inspect the affected directory. For example, `python tools/quota_study.py isolate rank --scratch .local/quota-replay` moves only recognizable abandoned rank fragments to private storage with their exact bytes and digests. The collector rejects altered named receipts or unknown files.
