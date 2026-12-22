# Rules and evidence

## State and clock

The map is visible and fixed within an episode. Coordinates start at the upper left. Each trace stores its map once, the environment version, a seed for provenance, the actions and every snapshot from time zero. The dynamics are deterministic and have no random state. Randomness belongs to action selection. Reproducing a recorded trajectory only requires the map, rules version and actual action list. Reproducing a stochastic evaluation also requires the saved policy and random tape specification.

| Tile | Meaning |
|---|---|
| S | Start |
| J | Junction. It closes upon first entry to a key room. |
| A, B | One-way choice. Entering a room sets the latch and bars future entry to either room. Pick the key before moving away. |
| T | Passage that requires any held key |
| D | Locked door. Use OPEN while orthogonally adjacent. A wrong key jams it irreversibly. |
| G | Goal |
| #, . | Wall and open floor |

The target key is printed on the map. One of N, E, S, W, PICK, OPEN or WAIT consumes one tick and costs 0.01. Illegal grid actions consume the same tick without changing the physical state. Unknown action names are rejected. Legal training actions exclude invalid moves and unavailable operations, include WAIT and allow trying a wrong key. A goal adds 1, a jam subtracts 1. A goal or jam on the last tick takes precedence over timeout. After termination every valid command is absorbed without time or reward.

## Three interventions

Action t uses snapshot t minus one. Keep exactly that prefix and apply the replacement once.

1. Copy the remaining recorded actions and stop at the first terminal. An exhausted action list with a live state is unfinished.
2. Ask if any plan fits. Search the directed graph of position, latch, inventory and door, including loops. Ignore the clock when building physical distances. Reverse breadth-first search from goal states gives the minimum ticks. An unlocked goal has distance zero, a structural dead end or jam has no path. A timeout may have a finite physical distance and still be too late. For an infeasible intervention the planning trace stops immediately and displays that evidence.
3. Freeze a learned table and use it from the next state. Draw paired random numbers from the dedicated intervention stream. Each of the 96 samples supplies two uniforms per future tick. The first tests exploration, the second picks among legal actions or tied maxima. Reuse a sample across replacements. This is a conditional estimate for that policy. It is distinct from the existence of a path.

A critical decision has a viable pre-state, at least one viable alternative and a nonviable actual next state. Report the last such decision. With these rules feasibility cannot return after it is lost. A later jam is evidence of failure, not necessarily the cause of losing feasibility. A recoverable detour consumes slack but admits a path. Two actions may leave the same next state or simply produce the same suffix outcome. A prefix already outside the budget gets its own label. An episode without a detected critical decision has no critical index.

## Frozen-policy probability

The display also integrates over the legal action tree. This is a post-study diagnostic. It changes neither the 96 paired samples nor the locked evaluation. At a live state, assign each legal action a mass of ε divided by the number of legal actions. Divide the remaining mass equally among Q-maximizers. An unseen row ties all legal choices. Set goal value to 1 and timeout or jam value to 0. The value of a live state is the weighted sum of its successors' values. Each edge spends one tick, so memoization is exact up to floating-point rounding. The replacement action is forced once before this calculation. A sample count of 0/96 can accompany a small positive probability.

## 中文速查

起点为 S，进入 A 或 B 房时单向机关落锁，路口 J 和两个钥匙房都不能再次进入。先拾取才能离房。持任一把钥匙可过 T。与门 D 正交相邻时可以开门，错钥匙会卡门。踏进 G 即成功。每个动作耗一步并扣 0.01，撞墙或无法执行的操作同样耗时。抵达追加 1，卡门另扣 1。最后一步抵达或卡门均优先于超时，终止后重复动作零消耗。

分叉发生在执行第 t 个动作之前。照旧回放耗尽后仍未终止，记为未完成。重规划按位置、库存、门和机关的有向图计算最短物理距离，再与剩余步数比较。冻结策略用同一组 96 条独立于训练的随机带评估各替代动作。可行性、照旧结局和策略成功率是三个不同问题。只有原本仍可行、存在可行替代、实际动作令成功不可达时，才记为关键失误。结论限于本规则和当前预算。

另列策略递推概率，作为主评测之外的展示诊断。每个合法动作先分得 ε 除以合法动作数的概率，剩余概率由所有最大 Q 动作均分。未见状态的各动作并列。成功取 1，卡门和超时取 0，进行中的状态按各动作概率加权后续胜率。每一条边都耗时，因此可以缓存并在有限步内递推完成。只存在浮点舍入误差。
