# 给定 M 的训练记录，R 还能一路选中同一动作吗？

这是主结果可见后的离线核验。保留主研究的 64 颗种子、576 个干预位置与 C1 训练规则。首选配对查 0、16、128、512 步，次配对查它实际覆盖的 0、128 步。首要验收是从锁定 M 的重放中精确还原在线的首次行为分歧，验证没有分歧时四格满足的等式。另计算一个条件概率，帮助说明为什么全表贪心变化不一定会触发真实动作变化。

## 两个不同的问题

**原随机数会在第几步分开？** 从干预后两张表出发，始终按 M 记录的真实和模拟经验各更新一次。在每个真实动作之前，用各自当前表、M 的真实状态和该步原有的两个行为随机数计算各自会选的动作。首次不同的时刻应精确等于在线 M 与 R 首次实际动作不同的时刻。在那之前，两条分支的状态、行为、真实经验及抽中的模拟经验相同。缓存的优先级可以不同，但 C1 均匀抽样不使用它。两侧会按相同规则重置。相同来源的替代候选相同，因而不会消耗不同数量的随机字。以上性质逐步归纳成立。首次分开后，锁定 M 的 R 表只能用来算 RM，不能再据此推断 R 的在线动作。

**还有多少行为随机数可以走完同一记录？** 这是另行定义的有限枚举实验。保留 M 的全部已记录动作、来源索引、替代提议字和稳定的环境规则。仅把每一真实步的两个行为均匀数，换成会令 M 选中该动作的任意一对，逐步独立、等概率选择。只利用记录中的动作，不锁定探索标记。种子已知时原随机数完全确定。这个人为定义的重新赋值不代表原随机发生器在给定种子下还有不确定性，也不改变原来的两套在线结果。

## 精确计数

单个均匀数取自 0 到 2⁵³−1 的整数格点，除以 2⁵³。第一个数与训练时浮点探索率比较，第二个数进入原来的浮点乘法与整数截断。用单调二分定位实际索引的格点区间，保留三候选时的舍入边界。探索时双方合法动作元组相同。利用时设两侧贪心元组为 L、R，若按次配对且元组不同，则反转右侧的索引。

设当前记录的动作为 a。探索格点数为 x，总格点数为 N，合法动作中选中 a 的第二个数区间为 J，利用时两侧对应的区间为 U、V，不包含 a 时取空集。则

- 能产生 M 所录动作的格点对数为 m = x |J| + (N − x) |U|。
- 同时令两侧都选中所录动作的对数为 c = x |J| + (N − x) |U ∩ V|。

每步 c/m 按分数连乘。到 h 步首次分开的累计概率 p 为 1 减去上述连乘。只沿一直没分开的那一条路径计算，所以不需要猜测分开之后的 R 表，也不需要重训其他行为。若 p 严格为零，全部兼容的赋值都给出相同的动作，因此两列必相同，D = F_M = F_R，E = 0。反向推断一般无效。若全表贪心已变，但共同决策未遇到这些状态，则 p 仍为零。即使遇到了，记录中的动作也可能只能由共同的探索选择产生。

## 读数和边界

- 用原输入重建 M 的整个事实轨迹、MM 与 RM 末表、所有预定时距的精确成功分子和有序记录摘要。比较两个配对的首次共同决策贪心分歧、首次行为分歧、没有分歧时的两列恒等式。单一记录不符即查明原因。对小格点另做完整枚举。
- 原始在线是否分开和上述条件概率分开报告。对有序类别依次统计全表贪心改变、共同决策时遇到改变、兼容赋值允许分开、原有随机数造成分开、E 超过数值零、|E| 达到 5 个百分点。位置只有 576 个，分支、时距和格点不新增统计单位。
- 令 A = (MM + RM)/2，B = (MR + RR)/2。始终有 E = A − B。锁定 M 后 A 与 F_M 固定，未分开时 B = A 且 D = F_M。仅由 0 ≤ B,RR ≤ 1 得到重新赋值下平均 |E| 的宽松上界 p max(A,1−A)，平均 D 在 F_M − p(1−RM) 与 F_M + p RM 之间。**这是对兼容赋值平均量的包络。** 某条实际路径完全可能在该范围以外。这里没有预测分开之后的具体收益，也没有用该量选择动作、首写入或购买查询。

运行 `python tools/check_write_match.py`。每颗种子、每张图单独核对并保存到项目本机目录 `.local/write-match/`。中断后重复同一命令。只核对已有收据使用 `--verify`。本项依赖已生成的 012、013 和 014 研究记录。

## Reading note

Along the recorded M tape, the R row reproduces R's online choices only up to the first action split. We check the exact first split using the original draws. Separately, we enumerate the pairs of 53-bit behavior draws that would each reproduce the logged M action and assign equal mass independently at each step. The survival product gives a conditional probability under that explicit reassignment experiment. It is neither uncertainty about a known seed nor a prediction of R's training outcome after the split. The derived envelope bounds averages over compatible assignments. It does not constrain a single observed difference.
