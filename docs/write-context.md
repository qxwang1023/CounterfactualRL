# 这次写入和已有归因问题的关系

这里的干预发生在一次模拟已经付费、但还没把样本交给 Q 更新的时刻。每个分支都执行一次更新。比较的是替代经验与同一来源的原经验。其后真实行为和模拟来源内容都可以变化。以下材料只用于定位问题，未导入代码或运行外部模型。

|材料|可以借鉴的区分|本实验的边界|
|---|---|---|
|[RL-IF，§3.1–3.3 及附录 D.1.2](https://arxiv.org/html/2610.28883v1#S3)|跨训练轮的留一目标，区分优化路径和策略改变采样分布的影响。论文给出一阶递推，也讨论忽略采样影响的情形。|这里直接更换单次写入并实际续训。有限差 D−F 与一阶展开中的采样项没有等同关系。|
|[On-Policy Counterfactual Influence，问题定义与方法](https://arxiv.org/html/2612.10058v1)|去掉一个训练事件的梯度贡献后，策略、后续动作、更新会相互影响。|这里的估计对象是已付费经验的两种用法。C1 虽在线采集，更新使用离策略的最大值目标，贪心集合还可能跳变。|
|[PIToD 的留组比较代码](https://github.com/TakuyaHiraoka/Which-Experiences-Are-Influential-for-RL-Agents/blob/main/loo-main-TH.py#L1371-L1434)|指定索引段，复制保留下来的经验到另一个回放池中离线训练。|这里保留原缓存和第一时刻的两份真实前缀。两条后续记录均来自各自在线采集，交叉回放列只做诊断。|
|[CEA 的经验扩增代码](https://github.com/Bowen1911/CEA/blob/main/utils/CEA.py#L436-L524)|从真实经验批次生成其他动作，按匹配距离筛选并把生成经验放入经验池。|这里用已知离散转移函数得到答案。缓存只写入真实经验，不把模拟样本作为未来抽样来源。|

这些论文和代码研究的训练算法、删除单位、随机性和目标不同。本实验不检验它们的优劣，也不主张首创经验归因。论文链接固定到 v1，GitHub 链接指向可更新的 main。所有本轮数字仅来自项目内输入和实测记录。

## Reading guide

The intervention swaps the use of one already-paid simulator answer for one replay write from the same source. It preserves the number of updates. RL-IF and On-Policy Counterfactual Influence motivate checking policy-dependent future samples. The linked PIToD baseline withholds a replay group and trains offline. The CEA function augments replay with generated experience. Here the replay ring receives real experiences only. Exact frozen-policy evaluation is conditional on the learned table. Neither the online contrast nor its gap from a fixed-tape contrast identifies a general mediation effect or the value of buying a model query.
