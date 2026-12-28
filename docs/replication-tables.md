# 固定经验的误差 · Error from fixing later experience

[中文解读与 English summary](replication-results.md) · [Protocol](replication-protocol.md) · [Offline reader](../report/replication.html) · [Summary JSON](../config/replication-summary.json)

成功率和误差以百分点表示。带 % 的数值为比例。区间为 20,000 次整种子配对重采样的百分位数。除了新样本 h = 128 的平均绝对误差，其余数字用于描述。

Effects and errors are in percentage points. Proportions carry a % sign. Intervals use 20,000 paired whole-seed resamples. Only mean absolute error at h = 128 in the new cohort is primary.

## 同一时距 · At h = 128

|量 · Metric|022|95%|021|95%|
|---|---:|---:|---:|---:|
|D|−0.076|[−0.304, 0.151]|−0.535|[−1.471, 0.383]|
|F_M|+0.137|[−0.012, 0.294]|+0.312|[−0.258, 0.929]|
|F_R|+0.064|[−0.088, 0.223]|−0.014|[−0.760, 0.739]|
|F|+0.100|[−0.034, 0.243]|+0.149|[−0.427, 0.752]|
|D − F|−0.176|[−0.372, 0.014]|−0.684|[−1.415, −0.055]|
|abs(D − F_M)|0.684|[0.487, 0.898]|1.027|[0.391, 1.750]|
|abs(D − F_R)|0.663|[0.472, 0.869]|0.997|[0.314, 1.860]|
|**abs(D − F)**|0.669|[0.485, 0.868]|1.010|[0.408, 1.720]|

## 锁流筛查 · Classification at h = 128

两侧使用绝对值 1 点线。双方达线且方向不同才计反向。在线达线、锁流未达线为漏报。最后两列以在线差至少 5 点的位置为分母。

A miss reaches 1 pp online only. A reversal requires both estimates to reach 1 pp in magnitude with opposite signs. The last two columns condition on an online magnitude of at least 5 pp.

|流 · Lock|N|同向 · Same|反向 · Reversed|漏报 · Missed|误报 · False alarm|均小 · Neither|大差漏报 · Missed|大差报零 · Zero|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|022 · F|4608|32|4/36|60/96|10|4502|35/62|26/62|
|022 · FM|4608|30|4/34|62/96|5|4507|38/62|33/62|
|022 · FR|4608|26|1/27|69/96|9|4503|41/62|37/62|
|021 · F|576|7|1/8|9/17|2|557|6/13|6/13|
|021 · FM|576|4|0/4|13/17|1|558|9/13|9/13|
|021 · FR|576|6|1/7|10/17|1|558|7/13|6/13|

## 集中度 · Concentration

|样本 · Cohort|达 5 点 · Positions|含大误差 · Seeds|最大贡献 · Seed|份额 · Share|去掉该颗 · Omitted|留一范围 · Leave-one|双流报零 · Both zero¹|
|---|---:|---:|---:|---:|---:|---:|---:|
|022|56/4608|54/512|7310333|4.34%|0.641|0.641 – 0.670|26/62|
|021|12/576|10/64|610015|23.49%|0.785|0.785 – 1.026|6/13|

¹ 最后一列以在线差至少 5 点为条件。The last column conditions on an online magnitude of at least 5 pp.

## 四个检查点 · Four scheduled horizons

|样本 · h|D|F|E|平均绝对误差 · MAE|数值零 · Zero|≥ 5|
|---|---:|---:|---:|---:|---:|---:|
|022 · 0|+0.137|+0.137|0.000|0.000|4608|0/4608|
|022 · 16|+0.091|+0.128|−0.037|0.100|4514|13/4608|
|022 · 128|−0.076|+0.100|−0.176|0.669|4185|56/4608|
|022 · 512|−0.318|−0.049|−0.269|2.351|3679|176/4608|
|021 · 0|+0.156|+0.156|0.000|0.000|576|0/576|
|021 · 16|−0.069|+0.084|−0.153|0.155|565|1/576|
|021 · 128|−0.535|+0.149|−0.684|1.010|529|12/576|
|021 · 512|+0.241|−0.214|+0.455|2.522|460|20/576|

## 新样本切片 · 022 by map and intervention

|地图与时点 · Map/t|N|D|F|MAE|≥ 5|漏报 · Missed|反向 · Reversed|
|---|---:|---:|---:|---:|---:|---:|---:|
|all/all|4608|−0.076|+0.100|0.669|56|60/96|4/36|
|all/1500|1536|−0.061|+0.363|1.010|30|38/55|3/17|
|all/3000|1536|−0.001|−0.010|0.111|8|4/12|0/8|
|all/4500|1536|−0.165|−0.051|0.885|18|18/29|1/11|
|short/all|1536|−0.058|+0.362|0.999|30|30/47|3/17|
|short/1500|512|−0.176|+1.084|2.996|30|30/47|3/17|
|short/3000|512|+0.002|≈0|0.001|0|—|—|
|short/4500|512|≈0|≈0|≈0|0|—|—|
|medium/all|1536|−0.167|−0.059|1.004|26|29/48|1/19|
|medium/1500|512|−0.006|+0.003|0.034|0|8/8|—|
|medium/3000|512|−0.004|−0.031|0.330|8|4/12|0/8|
|medium/4500|512|−0.491|−0.150|2.647|18|17/28|1/11|
|long/all|1536|−0.002|−0.001|0.003|0|1/1|—|
|long/1500|512|≈0|≈0|≈0|0|—|—|
|long/3000|512|≈0|≈0|0.002|0|—|—|
|long/4500|512|−0.005|−0.004|0.007|0|1/1|—|

## 密集检查 · Step-by-step observation

|切片 · Group|N|曾达线 · Ever|捕获 · Caught|漏检 · Missed|比例 · Capture|区段 · Spells|右删失 · Open|平均峰值损失 · Peak loss¹|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|all|2304|218|119|99|54.59%|1410|96|40.482|
|1500|768|86|51|35|59.30%|692|44|43.676|
|3000|768|69|33|36|47.83%|305|28|28.174|
|4500|768|63|35|28|55.56%|413|24|49.602|
|long|768|0|0|0|—|0|0|—|
|medium|768|139|69|70|49.64%|729|53|36.754|
|short|768|79|50|29|63.29%|681|43|47.041|

¹ 只在曾达到 5 点的位置平均。Peak loss is averaged over positions ever reaching 5 pp.

四点检出比例的 95% 配对区间 · Paired limits for capture [48.00%, 60.95%] (20,000 draws).

|量 · Quantity|N|均值 · Mean|中位数 · Median|P90|最大 · Max|
|---|---:|---:|---:|---:|---:|
|首次达线 · First step|218|224.02|214.00|434.60|511.00|
|所有区段长度 · All spell lengths|1410|17.95|15.00|39.00|190.00|
|已结束区段 · Finished spells|1314|17.71|15.00|38.00|172.00|
|每位置达线步数 · Steps|218|116.09|98.00|241.30|328.00|
|漏检位置达线步数 · Steps on missed paths|99|87.48|68.00|210.20|328.00|
|漏检峰值 · Missed peak (pp)|99|64.22|85.66|96.33|97.69|
|漏检峰值损失 · Loss on missed paths (pp)|99|63.39|85.47|94.88|97.29|

|持续至少 · Steps|区段 · Spells|已知达线 · Known|上界 · Upper bound|
|---|---:|---:|---:|
|2|1410|1311|1314|
|16|1410|654|709|
|128|1410|4|98|
|512|1410|0|96|

上界包含窗口结束时尚未确定的区段。The upper count includes unresolved open spells.

|时距 · h|检出 · Observed|首次检出 · First check|仅此处 · Only check|
|---|---:|---:|---:|
|0|0|0|0|
|16|9|9|3|
|128|30|26|17|
|512|96|84|84|

相邻步的 1 表示该步达到 5 点。Each bit marks a gap of at least 5 pp at that step.

|127 / 128 / 129|位置 · Positions|
|---|---:|
|000|183|
|001|4|
|010|0|
|011|0|
|100|1|
|101|0|
|110|0|
|111|30|

首次达线后回到数值零 · Reached numerical zero after a large error 18/218. 其中再次达线 · Recurred after that return 15/18.

## 补充时距比较 · Supplementary schedule comparison

|时距 · Schedule|次数 · Checks|捕获 · Caught|漏检 · Missed|比例 · Rate|平均峰值损失 · Peak loss|
|---|---:|---:|---:|---:|---:|
|0, 16, 128, 512|4|119|99|54.59%|40.482|
|0, 171, 341, 512|4|148|70|67.89%|29.447|
|每 128 步 · Step size 128|5|148|70|67.89%|29.793|
|每 64 步 · Step size 64|9|181|37|83.03%|17.994|
|每 32 步 · Step size 32|17|197|21|90.37%|9.469|
|每 16 步 · Step size 16|33|209|9|95.87%|4.344|
|每 8 步 · Step size 8|65|214|4|98.17%|2.739|
|每 4 步 · Step size 4|129|215|3|98.62%|1.328|
|每 2 步 · Step size 2|257|217|1|99.54%|0.269|
|每 1 步 · Step size 1|513|218|0|100.00%|0.000|
|两端固定 · Random interior|4|138.83|79.17|63.68%|—|

随机安排的次数为期望值。峰值损失以曾达线位置为分母。[时距定义](replication-inspection.md)。The random schedule row gives expected counts. Peak losses use positions ever reaching 5 pp.

## 换锚点与重抽 · Random anchor and repeated futures

|h|M 锚 MAE|R 锚 MAE|R − M|变化 · Changed|新增 ≥ 5|消失 ≥ 5|在线反向 · Flip|
|---|---:|---:|---:|---:|---:|---:|---:|
|0|0.000|0.000|0.000|0/576|0|0|0|
|16|0.079|0.079|0.000|0/576|0|0|0|
|128|0.4458228|0.4458222|−0.0000006|2/576|0|0|0|
|512|3.169|2.750|−0.419|68/576|4|8|2|

64 颗种子 · training seeds, 576 个位置 · positions. R − M, h = 128, 95% [−0.0000017, ≈0].
≈0 表示非零值舍入后显示为零。The ≈0 symbol marks a nonzero value below display precision.

32 颗种子 · training seeds, 288 个位置 · positions, 2,304 对未来 · paired futures.

|配对 · Pairing|结果 · Estimate|95%|
|---|---:|---:|
|逐次取绝对值 · Matched MAE|0.721|[0.330, 1.202]|
|先平均 · Absolute mean error|0.371|[0.175, 0.592]|
|异序候选 · Reversed MAE|0.808|[0.381, 1.310]|
|异序减原配对 · Reversed minus matched|+0.087|[−0.092, 0.315]|
|异编号 · Off-diagonal MAE|7.080|[6.036, 8.090]|
|异编号减原配对 · Off-diagonal minus matched|+6.359|[5.266, 7.439]|

以上对照共用同一首笔写入，按整颗种子重采样。These comparisons share the same paid write and resample the whole training seed.

## 补充分析 · Re-pairing the observed streams

|结果 · Outcome|最小 · Min|原配对 · Matched|最大 · Max|可变化的位置 · Variable positions|
|---|---:|---:|---:|---:|
|平均绝对误差 · MAE|0.375|0.721|9.295|280/288|
|≥ 5 点 · ≥ 5 pp|16/2304|29/2304|341/2304|74/288|

每个位置只重排已有两列。两行各自取极值，范围不表示抽样不确定性。Each row gives attainable extremes for the observed columns, separately. [Pairing calculation](replication-pairing.md).

[Independent reader](../tools/audit_replication.py) · [Compact evidence guide](replication-reproduction.md)
