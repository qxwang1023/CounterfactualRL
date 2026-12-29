# 023 · 审计核算表 · Audit tables

[规则与分母 · Design](screen-protocol.md) · [复算 · Reproduce](screen-reproduction.md) · [统计量 · Estimates](../config/screen-results.json) · [成本 · Clocks](../config/screen-costs.json)

只有原生配对、128 步、10% 档相对同块均匀随机期望的增量是主比较。95% 区间对整个训练块配对重抽 20,000 次。破折号表示未定义或不适用。

Only the 10% native comparison at 128 steps against the exact blockwise uniform mean is primary. Intervals use 20,000 paired draws of whole training blocks. A dash means undefined or inapplicable.

## 预算 · Budget

各块分别向下取整。只有 10% 名单逐条付费运行，其余用普查标签回算。

Floor the budget in each block. Only the 10% orders received separate paid continuations. The other budgets use census labels.

|样本 Panel|候选 Pool|名额 Audits|真例 Targets|命中 Found|遗漏 Missed|覆盖 Coverage %|随机期望 Uniform|增量 Δ/100|95%|有效重抽 Draws|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|0%|36608|0|406|0|406|0.0|0.000|—|—|0|
|2%|36608|512|406|93|313|22.9|5.673|+17.056|[13.787, 20.371]|20000|
|5%|36608|1536|406|250|156|61.6|17.020|+15.168|[13.477, 16.871]|20000|
|10%|36608|3573|406|390|16|96.1|39.641|+9.806|[8.909, 10.697]|20000|
|15%|36608|5120|406|405|1|99.8|56.733|+6.802|[6.181, 7.424]|20000|
|20%|36608|7157|406|406|0|100.0|79.354|+4.564|[4.149, 4.979]|20000|
|25%|36608|9019|406|406|0|100.0|100.099|+3.392|[3.085, 3.699]|20000|
|50%|36608|18224|406|406|0|100.0|202.147|+1.119|[1.017, 1.220]|20000|
|100%|36608|36608|406|406|0|100.0|406.000|0.000|[0.000, 0.000]|20000|

## 相同名额下的规则 · Equal audit counts

Δ 是主规则减去本行。末四行依次为全池、同层、同层同标记的条件期望，以及五条廉价规则的最高合计命中数。

Δ subtracts the row from the primary rule. The last four rows are the three conditional means and the largest aggregate hit count among the five inexpensive rules. The R times cover paid continuations and scoring. They exclude reconstruction of the factual paths.

|规则 Rule|命中 Found|每百次 Per 100|Δ/100|95% Δ|R 秒 s|
|---|---:|---:|---:|---:|---:|
|`weighted`|390|10.915|0.000|—|22.59|
|`random`|38|1.064|+9.852|[8.885, 10.821]|22.75|
|`history`|167|4.674|+6.241|[5.462, 7.033]|16.50|
|`within`|140|3.918|+6.997|[6.217, 7.785]|22.53|
|`possible`|257|7.193|+3.722|[3.076, 4.397]|23.33|
|`absolute`|63|1.763|+9.152|[8.254, 10.073]|23.24|
|`split`|304|8.508|+2.407|[1.903, 2.940]|23.85|
|`weighted_flag`|391|10.943|−0.028|[−0.196, 0.140]|22.43|
|`history_flag`|392|10.971|−0.056|[−0.252, 0.112]|20.91|
|`within_possible`|390|10.915|0.000|[−0.140, 0.140]|22.36|
|`uniform`|39.641|1.109|+9.806|[8.909, 10.697]|—|
|`same_stratum`|122.946|3.441|+7.474|[6.791, 8.165]|—|
|`same_support`|388.483|10.873|+0.042|[−0.055, 0.144]|—|
|`best_cheap`|392|10.971|−0.056|[−0.252, 0.112]|—|

## 场景和个例 · Where the gain comes from

后三项分解依次考察场景名额、分歧标记和标记后的排序。分母都是全样本主预算。先按精确分数求和，再显示三位小数。

The three components use the total audit count as a common denominator. Contributions sum before rounding to three decimals.

|图和步 Stratum|候选 Pool|p > 0|真例 Targets|审计 Audits|命中 Found|遗漏 Missed|场景 Scene|标记 Flag|排序 Rank|Δ/100|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|short 1500|4000|1009|188|1013|186|2|+1.241|+3.450|+0.001|+4.693|
|short 3000|4094|79|0|72|0|0|0.000|0.000|0.000|0.000|
|short 4500|4096|5|0|16|0|0|0.000|0.000|0.000|0.000|
|medium 1500|4067|799|3|101|0|3|−0.008|0.000|0.000|−0.008|
|medium 3000|4047|766|101|690|90|11|+0.457|+1.744|+0.042|+2.243|
|medium 4500|4027|772|114|778|114|0|+0.641|+2.238|0.000|+2.879|
|long 1500|4096|751|0|192|0|0|0.000|0.000|0.000|0.000|
|long 3000|4096|695|0|274|0|0|0.000|0.000|0.000|0.000|
|long 4500|4085|691|0|437|0|0|0.000|0.000|0.000|0.000|
|合计 Total|36608|5567|406|3573|390|16|+2.332|+7.432|+0.042|+9.806|

## 零差与零分 · Zero gap and zero support

切片有重叠。tiny_gap 包含严格为零的位置，阈值是概率 10⁻¹²。实际分开只在普查后可见。

Slices overlap. The tiny-gap tolerance is 10⁻¹² in probability and includes exact zeros. Actual separation requires the online path.

|切片 Slice|候选 Pool|审计 Audits|真例 Targets|命中 Found|遗漏 Missed|分开 Splits|
|---|---:|---:|---:|---:|---:|---:|
|`actual_split`|5279|3363|406|390|16|5279|
|`did_not_split`|31329|210|0|0|0|0|
|`no_split_possible`|31041|73|0|0|0|0|
|`nonzero_gap`|3874|771|62|61|1|1165|
|`possible`|5567|3500|406|390|16|5279|
|`tiny_gap`|33167|2840|344|329|15|4190|
|`zero_gap`|32734|2802|344|329|15|4114|

## 同一组 64 个诊断块 · The same 64 diagnostic blocks

数字行按各自时距重新筛查。后三行在 128 步比较反转、独立 R 及首次写入不变的安慰剂。

Numeric rows rebuild the pool at each horizon. The last three use the inherited reversal, an independent R future and a placebo holding the first write fixed at 128 steps. See [the two reversal definitions](screen-coupling.md).

|样本 Panel|候选 Pool|名额 Audits|真例 Targets|命中 Found|遗漏 Missed|覆盖 Coverage %|随机期望 Uniform|增量 Δ/100|95%|有效重抽 Draws|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|16|4576|447|10|10|0|100.0|0.985|+2.017|[1.006, 3.227]|20000|
|64|4561|445|31|31|0|100.0|3.024|+6.287|[4.249, 8.474]|20000|
|128|4569|445|56|53|3|94.6|5.447|+10.686|[8.030, 13.526]|20000|
|256|4568|447|72|62|10|86.1|7.023|+12.299|[9.720, 14.993]|20000|
|512|4574|448|146|90|56|61.6|14.298|+16.898|[13.278, 20.657]|20000|
|reverse|4569|445|55|51|4|92.7|5.363|+10.256|[7.721, 12.935]|20000|
|independent|4569|445|601|133|468|22.1|58.521|+16.737|[12.550, 20.840]|20000|
|placebo|4569|445|600|131|469|21.8|58.422|+16.310|[12.269, 20.438]|20000|

## 有效原始批次 · Retained batch costs

各阶段合计有效记录内的秒数。计时包含对应的内层操作，不能再加上分项。这里不计失败尝试、重启、封存、补充试验和交接。

Stage totals already include nested operations. They exclude failed attempts, restarts, sealing, supplementary tests and handover work. The peak is for the worker.

|阶段 Stage|批数 Units|合计秒 Total s|最长秒 Max s|MiB|字节 Bytes|
|---|---:|---:|---:|---:|---:|
|`visible`|512|2295.21|6.47|42.79|5118595|
|`order`|512|74.66|0.33|37.30|2402429|
|`secondary_visible`|64|412.14|8.07|38.11|1488959|
|`secondary_order`|64|40.35|0.76|36.93|978034|
|`audit`|512|1660.19|5.27|48.31|2820948|
|`census`|512|3015.98|13.45|48.91|7368226|
|`original`|2048|19962.94|119.99|48.59|2031685|
|`replica`|512|2579.81|140.89|44.12|552380|
|`stress`|64|979.83|43.85|46.51|529842|

用 `python tools/screen_tables.py` 核对本页和两份 README。

Run `python tools/screen_tables.py` to verify these tables and both README summaries.
