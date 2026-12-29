# 名额与排序 · Allocation and ranking

[研究结果 · Findings](screen-results.md) · [逐例遗漏 · Omissions](screen-omissions.md) · [事后分析方案 · Post-hoc plan](../config/screen-resolution-plan.json)

**探索性分析。** 看过主结果后，沿用原生配对的 128 步候选池和 10% 封存名单。只读普查和原队列。没有重新分配名额或增加抽查。

**Exploratory.** We examined the native 128-step pool and sealed 10% selection after the primary findings. These calculations use the original census and queues with no new orders or audits.

## 给定名额最多能查到几个 · How many targets could fit?

假设事先知道真值，按每组的目标数和原名额取较小者，再求和。每往下一行多固定一项，末行为实际命中。下降列为与上一行的差额。这是名额允许的上限，现实筛查时无法知道真值。

Take the smaller of the original seat count and the number of targets in each cell, then sum. Each constraint is added to the earlier ones. The final row gives the observed count. The ceilings require knowledge of the outcomes.

|保留名额 · Quotas|命中 · Finds|下降 · Shortfall from previous|
|---|---:|---:|
|全部目标 · Targets|406|—|
|块 · Block|406|0|
|再固定地图和时点 · Also scene|397|9|
|再固定分歧标记 · Also split flag|397|0|
|实际 · Observed|390|7|

## 各场景上限 · Ceilings by scene

同一地图和时点组成一个场景。先在块内算上限，再跨块求和。标记指 p > 0。

Scenes fix the map and training step. Apply each ceiling within blocks before summing. The flag means p > 0.

|场景 · Scene|目标 · Targets|名额 · Seats|固定场景 · Scene|再固定标记 · Flag|实际 · Hits|
|---|---:|---:|---:|---:|---:|
|short 1500|188|1013|188|188|186|
|short 3000|0|72|0|0|0|
|short 4500|0|16|0|0|0|
|medium 1500|3|101|0|0|0|
|medium 3000|101|690|95|95|90|
|medium 4500|114|778|114|114|114|
|long 1500|0|192|0|0|0|
|long 3000|0|274|0|0|0|
|long 4500|0|437|0|0|0|

## 同场景内的分数 · Scores within a scene

每块每场景最多有八处，只比较 p > 0 的候选。同场景的平滑权重严格为正且相同，用精确分歧概率 p 和用主分数的高低次序一致。把一个正例与同组每个负例配对。按正例分数较高、相等、较低分别记 1、½、0。并列不用签号。

Each block has at most eight positions in one scene. Use candidates with p > 0. Their shared smoothing weight is positive, so the exact split probability p and the primary score give the same order. Pair each positive with every negative in that group. Award one point when the positive has higher p, half for a tie, and zero when lower. Ignore tie tickets.

可比正例至少有一个对手。块数和组数只计有配对者。按对是合并全部配对后取平均，按组给每个有配对的组同一权重。末三列逐次删除一个整块，列出按对平均的范围和分母仍非零的次数。破折号表示没有可比对。

Compared positives have at least one negative in their group. Blocks and groups count only those with pairs. Pair weighting averages all pairs. Group weighting averages the informative group means. The final three columns give the range and count of defined pair averages after omitting each whole block in turn. A dash means no comparison.

同一位置可以多次配对，不能将配对数当作独立样本量。删块范围只检查集中度。最后一张表按普查结果筛选，只能用于事后解释。

Pairs can share positions. They are dependent, and the deletion ranges only check concentration. The last table conditions on observed outcomes and can only help explain the result after the fact.

## 实际动作分歧 · Native split

正例为动作曾分开。 Positive if the actions ever split.

|场景 Scene|n|正例 Pos|可比 Compared|块 Blocks|组 Groups|配对 Pairs|高 Higher|同 Equal|低 Lower|按对 Pair|按组 Group|最低 Min|最高 Max|有效 Valid|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|short 1500|1009|957|90|45|45|93|70|0|23|75.27%|77.04%|74.16%|77.78%|512|
|short 3000|79|74|0|0|0|0|0|0|0|—|—|—|—|0|
|short 4500|5|5|0|0|0|0|0|0|0|—|—|—|—|0|
|medium 1500|799|740|70|38|38|71|54|0|17|76.06%|78.73%|74.63%|78.26%|512|
|medium 3000|766|727|51|30|30|52|35|0|17|67.31%|72.78%|65.31%|70.83%|512|
|medium 4500|772|753|25|14|14|25|17|0|8|68.00%|69.05%|63.64%|77.27%|512|
|long 1500|751|696|57|36|36|57|47|0|10|82.46%|82.41%|81.13%|87.04%|512|
|long 3000|695|659|37|26|26|37|29|0|8|78.38%|76.28%|76.47%|80.56%|512|
|long 4500|691|668|26|15|15|26|21|0|5|80.77%|70.00%|77.27%|84.00%|512|
|合计 Total|5567|5279|356|170|204|361|273|0|88|75.62%|76.51%|75.28%|76.26%|512|

## 真漏报 · Target

正例为在线差绝对值至少 5 点。 Positive if the absolute online gap reached five points.

|场景 Scene|n|正例 Pos|可比 Compared|块 Blocks|组 Groups|配对 Pairs|高 Higher|同 Equal|低 Lower|按对 Pair|按组 Group|最低 Min|最高 Max|有效 Valid|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|short 1500|1009|188|145|125|125|245|150|0|95|61.22%|63.80%|60.25%|62.76%|512|
|short 3000|79|0|0|0|0|0|0|0|0|—|—|—|—|0|
|short 4500|5|0|0|0|0|0|0|0|0|—|—|—|—|0|
|medium 1500|799|3|3|3|3|4|4|0|0|100.00%|100.00%|100.00%|100.00%|512|
|medium 3000|766|101|75|66|66|124|80|0|44|64.52%|65.28%|63.33%|65.83%|512|
|medium 4500|772|114|85|79|79|136|86|0|50|63.24%|61.94%|61.54%|65.15%|512|
|long 1500|751|0|0|0|0|0|0|0|0|—|—|—|—|0|
|long 3000|695|0|0|0|0|0|0|0|0|—|—|—|—|0|
|long 4500|691|0|0|0|0|0|0|0|0|—|—|—|—|0|
|合计 Total|5567|406|308|232|273|509|320|0|189|62.87%|64.02%|62.35%|63.62%|512|

## 已分歧位置的真漏报 · Target among observed splits

只保留动作实际分开的位置，正例仍为真漏报。 Restrict to actual splits. A positive is still a target.

|场景 Scene|n|正例 Pos|可比 Compared|块 Blocks|组 Groups|配对 Pairs|高 Higher|同 Equal|低 Lower|按对 Pair|按组 Group|最低 Min|最高 Max|有效 Valid|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|short 1500|957|188|141|123|123|229|139|0|90|60.70%|62.53%|59.64%|62.33%|512|
|short 3000|74|0|0|0|0|0|0|0|0|—|—|—|—|0|
|short 4500|5|0|0|0|0|0|0|0|0|—|—|—|—|0|
|medium 1500|740|3|3|3|3|4|4|0|0|100.00%|100.00%|100.00%|100.00%|512|
|medium 3000|727|101|72|63|63|115|73|0|42|63.48%|63.89%|62.50%|64.86%|512|
|medium 4500|753|114|84|78|78|134|84|0|50|62.69%|61.45%|60.94%|64.62%|512|
|long 1500|696|0|0|0|0|0|0|0|0|—|—|—|—|0|
|long 3000|659|0|0|0|0|0|0|0|0|—|—|—|—|0|
|long 4500|668|0|0|0|0|0|0|0|0|—|—|—|—|0|
|合计 Total|5279|406|300|229|267|482|300|0|182|62.24%|62.96%|61.68%|63.03%|512|

复算 · Reproduce with `python tools/screen_resolution.py`. 独立核对 · Independent check with `python -I -S tools/check_screen_resolution.py`.
