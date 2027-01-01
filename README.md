# CounterfactualRL

[简体中文](README.zh-CN.md) · [Replay guide](docs/replay.md) · [Reproduce the study](docs/reproduction.md) · [Contributing](CONTRIBUTING.md)

**Study 024 has sealed the decisions and paid audits.** At a [5% review budget](docs/quota-status.md#study-024-status), each of 13 rules used 3,840 seats across 1,280 blocks. The census covers 581 of 1,280 blocks. Allocation gains, ranking gains and equal-time comparisons remain undetermined. The results and offline report below cover 023.

## Which training decisions deserve a second run?

Suppose a recorded training run M is already available. Replaying its next 128 steps suggests that changing one paid write matters by **less than 1 percentage point**. Where could learning online on the other branch R still produce a gap of **at least 5 points**? The 023 study ranks candidates using M alone, before running R.

<!-- screen:begin -->

Of 36,608 candidates from 4,096 new training seeds, 406 had an online difference of at least 5 percentage points in magnitude. At 10% rounded down within each block, 3,573 audits found **390/406** (96.1%) and missed 16. Uniform sampling within the same blocks would find 39.64 in expectation.

**The difference was +9.806 finds per 100 audits** with a paired 95% block interval of [8.909, 10.697]. The primary interval supports a gain over uniform sampling. The same weights applied to a binary disagreement flag found 391. The highest count across the five inexpensive rules was 392.

<!-- screen:end -->

Most of the gain came from where the queue allocated seats and whether the actions could diverge. The data give no clear advantage to estimating the exact split probability over a cheaper flag. Both arms already paid for the first simulation. Equal numbers of audited branches can take different amounts of time.

![Audit discoveries by budget, with uniform and weighted flag comparisons](report/screen.en.svg)

Download the project ZIP, extract it and open [report/screen.html](report/screen.html#lang=en) locally. Pick a block, rule and budget. Export the decisions first, then select **Reveal online outcomes**. Compare [a hit](report/screen.html#b=162&rule=weighted&k=10&s=27&lang=en) with [a miss](report/screen.html#b=263&rule=weighted&k=10&s=31&lang=en). Both had exactly zero estimated difference on the M record.

[Findings and limits](docs/screen-results.md#findings) · [Numerical tables](docs/screen-tables.md) · [Every miss](docs/screen-omissions.md) · [Protocol](docs/screen-protocol.md#registered-audit-design) · [Reproduce from a public copy](docs/screen-reproduction.md#checking-the-public-copy)

## Replay a single action

Change one action in a reinforcement learning trajectory. Compare the original run, the same remaining actions after the change, and a new plan that fits the remaining time.

![Step 7 on a learned run. Left needs 14 more steps with only 13 left. Down followed by the recorded actions times out. Down followed by a new plan reaches the goal at step 19.](report/fork.en.svg)

In this [recorded evaluation](report/learned-error.json) on the medium map, seed 111, moving down reaches the right room. The recorded actions never pick up the key. A planner can still finish, but the frozen learner recovered in **0 of 96** paired trials. [Action sequences](report/decision.en.svg) · [All seven choices](report/intervention.json)

## Try it offline

1. On GitHub, choose **Code → Download ZIP**, extract the folder and open [report/index.html](report/index.html) locally. The page includes its data and scripts. No installation or server is needed.
2. In the opening hand-authored example, select **向下** at step 2 to restore the original move. Select **向上** to enter the other room. Pick a numbered action to move the fork, or drag the timeline to inspect another moment.
3. Open [report/branch.html](report/branch.html) for step 7 above. Use **分叉前** and **分叉后** to inspect the decision. The three strips below the controls jump to the first infeasible frame or the end of the track. The original loses feasibility at step 7, the changed suffix at step 9. Replanning finishes at step 19. The [English guide](docs/replay.md) maps the Chinese controls.

## How far off is a fixed training record?

Open the [bilingual comparison](report/replication.html) and choose **English**. Both arms pay for the same simulation. M writes its answer. R replays the source experience. When the learner continues online, the write can change later actions. We hold each later record fixed in turn, average the two estimates and compare that average with the online fork.

<!-- replication:begin -->

Across 4,608 positions on 512 new training seeds, the mean absolute error after 128 more real steps was **0.669 percentage points (pp)**. Its whole-seed paired 95% interval was [0.485, 0.868]. The upper limit is below 1 pp.

The error reached 5 pp at 56/4608 positions. Among online effects of at least 5 pp in magnitude, 35/62 had a symmetric fixed-record estimate under 1 pp in magnitude. [Inspect the largest error](report/replication.html#en/022/medium/7310502/4500/128).

We observed every complete step from 0 to 512 on 256 preselected seeds. Checks at 0, 16, 128 and 512 caught 119/218 positions that ever reached 5 pp and missed 99.

<!-- replication:end -->

![Seed intervals at 128 further steps and capture by four checks on the preselected subset](report/replication.en.svg)

Run `python tools/audit_replication.py` in the source directory to recompute the primary result and timing counts from compact evidence. The training seed is the independent unit. The estimates concern C1 on these three maps under the specified pairing of random draws. They cannot tell us whether to buy a simulation.

[Findings](docs/replication-results.md) · [Numerical tables](docs/replication-tables.md) · [Protocol](docs/replication-protocol.md) · [Reproduction and tracing](docs/replication-reproduction.md)

## Historical comparison from 021

Open the [offline four-cell comparison](report/write.html#en/short/610015/1500/128). Both arms pay for the same simulation. M uses the alternative outcome. R replays the original experience from that same source. Compare learning online with replaying each of the two subsequent training records.

<!-- write:begin -->

At 576 positions across 64 training seeds, after 128 more real steps, the online success difference M − R averaged −0.535 percentage points (pp). The two fixed-record contrasts averaged +0.149 pp. Taking the absolute gap at each position before averaging gave **1.010 pp** with a paired 95% seed interval of [0.408, 1.720]. The gap reached 5 pp at 12/576 positions.

<!-- write:end -->

The interval spans the prespecified 1 pp threshold. Whether the average gap exceeds it remains uncertain. Open the [opposite-sign case](report/write.html#en/medium/610015/4500/128) and compare it with **Zero effect**. These examples were selected after viewing outcomes. This experiment cannot tell us whether to buy a simulation.

[Results](docs/write-results.md) · [Protocol](docs/write-protocol.md) · [Reproduction](docs/write-reproduction.md) · [Related work and scope](docs/write-context.md)

## Does branching help learning?

Each of three known maps has its own tabular Q-learner. C1 simulates one alternative legal action from a previously visited state per real step. B1 replays stored real transitions uniformly. C1 gained normalized learning-curve area at equal real steps. Charging simulator calls reversed the result.

<!-- headline:begin -->

|Budget|Area difference, C1 − B1|Paired 95% interval|C1 higher / tied / B1 higher|
|---|---:|---:|---:|
|12,000 real steps|**+0.0279**|[+0.0167, +0.0400]|18 / 1 / 1|
|12,000 real + simulated transitions|**−0.1186**|[−0.1355, −0.1014]|0 / 0 / 20|

<!-- headline:end -->

![Paired area differences for all 20 seeds. Every diamond lies below zero when simulation counts against the budget.](report/seeds.en.svg)

<!-- shift:begin -->

Under the total budget, C1 takes 6,000 real steps and its mean area falls by 0.2075. B1 also cuts replay to 6,000 updates and loses 0.0611. The gap shifts by 0.1465 toward B1.

<!-- shift:end -->

In **学习对照**, select a seed in the paired chart. Compare its map scores or export the [paired results](docs/pairs.md).

Each training seed contributes one average over three maps. Paired intervals resample the 20 training seeds. See the [budget and update counts](docs/reproduction.md), [study protocol](docs/protocol.md), [cell metrics](report/metrics.csv) and [learning curves](report/curves.en.svg).

<details>
<summary>All 12 methods and paired intervals</summary>

<!-- results:begin -->

Means across 20 seeds after averaging three maps per seed. Area includes the sample SD across seeds.

|Method|Real-step area|Total-cost area|End success, real|End success, total|
|---|---:|---:|---:|---:|
|A|0.260 ± 0.025|0.260 ± 0.025|54.2%|54.2%|
|B1|0.426 ± 0.023|0.365 ± 0.028|67.0%|64.8%|
|C1|0.454 ± 0.023|0.246 ± 0.022|70.5%|42.5%|
|D1|0.462 ± 0.027|0.260 ± 0.024|69.7%|50.3%|
|B2|0.494 ± 0.027|0.403 ± 0.023|77.4%|65.1%|
|C2|0.525 ± 0.030|0.233 ± 0.022|88.3%|41.9%|
|D2|0.527 ± 0.025|0.222 ± 0.039|84.6%|41.8%|
|B4|0.610 ± 0.031|0.409 ± 0.027|96.7%|65.8%|
|C4|0.612 ± 0.036|0.165 ± 0.031|96.4%|40.4%|
|D4|0.613 ± 0.032|0.161 ± 0.041|96.5%|36.7%|
|M4|0.729 ± 0.023|0.259 ± 0.033|95.8%|48.1%|
|R4|0.763 ± 0.028|0.333 ± 0.046|94.4%|60.5%|

Paired area differences and 95% intervals

|Contrast|Fixed real steps|Fixed total transitions|
|---|---:|---:|
|C1 − B1|+0.0279 [+0.0167, +0.0400]|−0.1186 [−0.1355, −0.1014]|
|D1 − C1|+0.0083 [−0.0016, +0.0191]|+0.0140 [+0.0010, +0.0268]|
|M4 − C4|+0.1169 [+0.1011, +0.1319]|+0.0939 [+0.0776, +0.1099]|
|R4 − M4|+0.0339 [+0.0227, +0.0445]|+0.0740 [+0.0450, +0.1032]|
|R4 − B4|+0.1529 [+0.1355, +0.1713]|−0.0765 [−0.1039, −0.0493]|

<!-- results:end -->

![Paired area contrasts under the two budgets](report/effects.en.svg)

</details>

## What went wrong late in training?

The [checkpoint replay](report/drift.html) compares the same learner at 11,400 and 12,000 steps. This exploratory example uses seed 106 on the long map. The diagnostic integrates the frozen policy's action probabilities.

<!-- audit:begin -->

Success fell from 70.26% to 0.37% between checkpoints. Restoring only the earlier preference at that one state, with exploration still active, gave 72.01%. The preferred turn changed 13 times in this interval. The last switch was Q update 19,984, when success moved from 73.90% to 0.38%.

<!-- audit:end -->

[Update history](report/drift.en.svg) · [Diagnostic method](docs/post-study.md) · [Failures and limitations](docs/findings.md)

## Verify the download

From the project root, use Python 3.14 and Node.js 24. No third-party packages are required.

```sh
python tools/verify.py
```

Use `--python-only` to skip Node.js. Choose `--demo` for a source-only startup or `--full` to rebuild all seven pages, check every replay fork and recompute the paired intervals. Run `python -I -S tools/check_screen_math.py` to verify the audit queues and main result alone. Standard checks include the offline page logic. Optional native browser checks cover [replays](docs/browser-acceptance.md), [the timeline](docs/replication-reproduction.md) and [audit decisions and exports](docs/screen-reproduction.md#browser-checks).

All data come from synthetic maps and local experiments. Branching assumes an accurate simulator. These results describe the tested layouts and budgets. They do not establish transfer to new maps or real-world causality.

[Run index](docs/runs.md) · [Changelog](CHANGELOG.md) · [Cite](CITATION.cff) · [MIT license](LICENSE)
