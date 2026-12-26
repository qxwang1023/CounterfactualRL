# Compare individual training seeds · 逐种子核对

[English home](../README.md) · [中文首页](../README.zh-CN.md) · [Replay](../report/index.html) · [CSV checkpoints](../report/curves.csv)

## Which results change with the budget?

Open the offline lab and choose **学习对照**. Under **逐个种子看两种预算**, each column joins two results for the same training seed. A blue circle uses the real-step budget. A green diamond uses the total-transition budget. A point above zero favors the method on the left. Hidden curves in the chart above do not filter the paired comparison.

- The layout and branch count controls also change the pairs available here. The dropdown selects a contrast. Both budgets stay visible.
- Select a seed, then use the left and right arrow keys to inspect neighbors. Home and End reach the first and last seed. The table shows the left method, right method and their difference. **变化** subtracts the real-step column from the total column. Differences use full precision before display rounding.
- **看全部均值** restores the average over all training seeds. The two ranges show the smallest and largest means after removing one whole seed at a time, keeping its maps together. This is a sensitivity check. The separate 95% intervals in the study use paired resampling.
- **导出配对明细** saves one `pairs-*.json` for all seeds of the selected contrast and layout. Selecting a single seed changes the readout only.

In the primary C1 − B1 contrast, charging simulator calls reduces C1's real steps and changes B1's replay schedule. The raw replay methods are B1 and B1T. The table describes both changes. It cannot isolate an effect of simulation price alone. The leave-one-out check was added after training. It does not change the [original design](protocol.md) or the evaluation split.

## 哪些种子的结果会随计费变化

离线打开 [index.html](../report/index.html)，选择 **学习对照**。蓝色圆点表示固定真实步，绿色菱形表示固定总转移。一条连线对应同一个训练种子。零线上方是左侧方法更高，零线下方是右侧方法更高。

1. 选地图、分支数和配对方法。切换预算会突出对应的敏感性范围，两种计费的数据始终并列。上方隐藏曲线只影响折线图。
2. 点击种子，或聚焦后用方向键、Home 和 End 切换。表中“变化”是总转移面积减真实步面积，使用完整精度相减后再显示。选中三图平均时，右侧会列出每张地图的面积差。固定总转移、中图、C1 减 B1 的种子 111 对应[第 7 步的失败样例](../report/branch.html)。
3. 点 **看全部均值** 恢复汇总。每次移除一个种子的全部地图，再对其余种子取均值，记录最小值与最大值。这是事后敏感性检查。上方的 95% 区间另按训练种子配对重采样。
4. 点 **导出配对明细** 保存当前地图范围和方法对照下的全部种子。点选种子只改变页面读数，导出不会丢掉其他种子。

固定总转移时，C1 收到的真实步减少，B1 的回放更新也随之减少，原始记录使用 B1T。两个组的更新总数仍有区别。这里展示两边各自变化了多少，无法单独归因于模拟调用的价格。详见[计费方案](reproduction.zh-CN.md)和[原始协议](protocol.md)。

## Verify a file · 独立复核

Run in the full project folder. Replace the final argument with the path to your download. The second command also checks all web calculations and requires Node.js. Both commands work offline.

在完整项目根目录运行。第一条命令最后一个参数换成下载文件的路径。第二条会用 Node.js 交叉核对所有配对计算。两条都无需联网。

```sh
python tools/check_pairs.py pairs-008-all-C1-B1.json
python tools/check_pairs.py --with-node
```

For each map, add the two endpoint win counts and twice every interior win count. Divide by `unitsPerMap`, twice the number of intervals times episodes per evaluation. This is the normalized trapezoidal area with the study's evenly spaced checkpoints. The integers stored in `points[].real.byMap` and `points[].total.byMap` are the numerators. Integer sums keep ties exact.

每张图用两个端点的胜局数，加上各内部评估点胜局数的两倍。主实验有 20 段，每点评估 32 局，分母为 1,280。JSON 的 `byMap` 存各图整数分子。先在每个种子内等权平均所选地图，再比较两种方法。整数分子相等时准确记作平局。

[Python verifier](../tools/check_pairs.py) reads the [wins](../report/curves.csv) and [training counts](../report/metrics.csv) independently of the [browser calculation](../web/pairs.js). The stored 95% bounds come from [the paired study summary](../report/summary.json). The file check verifies their transcription. The full rebuild recomputes them.

[Python 复核](../tools/check_pairs.py)从胜局数、训练计数和原始方法名重新计算，核对每个种子和地图。95% 区间从汇总文件核对，独立重算区间请运行 `python tools/verify.py --full`。
