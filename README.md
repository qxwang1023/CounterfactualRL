# CounterfactualRL

[简体中文](README.zh-CN.md) · [Interactive replay](report/index.html) · [Learned failure](report/branch.html) · [Study design](docs/protocol.md)

Which decision first made success impossible? Does simulating another action improve learning when those simulations count against the budget?

On three deterministic key maps, one-step branching beat uniform replay by **0.0279** in normalized learning area at a fixed number of real steps. Charging simulator calls reversed the result to **−0.1186**. All 20 paired seed averages favored replay in that second comparison. These are separate tables trained on known layouts.

## Start offline

Double-click [report/index.html](report/index.html) on a local copy. The Chinese interface embeds the data, maps, scripts and diagrams. It needs no server, network, external font or build step. To start from source, use Python 3.10 or newer. The tested interpreter was Python 3.14.6 on Windows.

**Save an acceptance report.** Run **一键离线自检**, review the three downloads as described below, then click **导出验收报告**. Look for `acceptance-*.json` in Edge downloads. The report includes the browser version, individual results and failure details. Exporting preserves the latest attempt of each check without rerunning it. Save failures before retrying or refreshing.

**Analyze a saved report.** Click **导入验收报告** and select one `acceptance-*.json` file, up to 128 KiB. The page recomputes the overall result from the six checks and three file records, compares them with local replay data when available and suggests fixes. The panel shows the affected step, frame and expected field values when available. Import leaves your current replay and results untouched. To verify the original downloads again, use **复核下载文件** with all three traces.

**Go to a reported failure.** Choose **定位第 … 帧** or **定位起点** under a diagnostic to pause the replay at the matching local reference frame. The intervention keeps the step and action of that check. **打开导出时的分叉** opens the selection recorded at export. **返回报告** brings you back to the diagnostic and leaves that replay available for retesting. Reports with conflicting records, external trajectories or unsupported versions have no jump links.

**Save a retest.** Keep the imported report open, click **打开导出时的分叉**, rerun the self-check and review the three original files. In **本页复测**, use **导出本次复测** to save `acceptance-retest-*.json`. This includes only checks started after import for that intervention. If you rerun just the self-check, the file review is marked as unrun. A custom intervention can only be retested with files because the self-check uses a preset. Save before closing the analysis or importing another report. The top **导出验收报告** button still saves the latest attempt of each kind in the tab, including earlier results.

**Compare saved reports.** Import the earlier report, then click **对比复测报告** to select the later one. The page checks both records and shows changes or outstanding failures by self-check item and unique trajectory role. Each new check must have started after the first export. Saving an old result again cannot establish a new retest. Check clock alignment across devices. Import the second file separately to locate any new failures and see repair advice.

**Check the three originals.** Import a report with three reviewed files for the exported intervention. Click **核对三份原件** and select the three trace JSON files together. The viewer independently replays the reported intervention, checks every snapshot, reloads each file and compares SHA-256 digests by trajectory role. Playback and live retests are preserved. This can distinguish edits even when file names and sizes agree. If the report or browser lacks digests, replay results remain available and byte identity is marked unverified. Matching digests cannot establish provenance.

Trace and acceptance files use unique keys within each JSON object and plain integer notation. Repeated keys, decimals and exponents are rejected. A change in whitespace alone still permits replay and produces a byte warning in the file review.

To check real downloads in Edge, save the original, suffix and plan from the same decision. Keep the example, decision and replacement action selected. Click **复核下载文件** and use Ctrl to select all three JSON files in any order. The page checks every snapshot, reloads each file in isolated replay controls and compares the re-exported bytes. The opening case has 29 snapshots. An amber result means the data matches but the file bytes changed. Your current replay stays in place.

Click **一键离线自检** in the top bar. For the opening example, expect **6 / 6 项通过 · 3 条轨迹，29 个快照一致**. This checks the timeline, action replacement, each of the three JSON round trips and rejection of a damaged snapshot. Choose another built-in example to check its preset intervention. When viewing a custom import, the check uses the page's default example. It leaves the current replay alone.

The check creates files in memory, runs the normal import logic, compares snapshots with precomputed Python references and checks that re-exported bytes match. It requires neither Python nor Node.js on the viewing computer. See [browser acceptance](docs/browser-acceptance.md) for the separate native download and file picker checks.

```sh
python run.py demo
python run.py smoke
python run.py report
```

- `demo` prints three hand-authored examples and writes [manual.html](report/manual.html) and [demo.json](report/demo.json). Its standalone policy is uniform.
- `smoke` trains the real-only baseline on the short map with seeds 11 and 23 and checks numerical outcomes.
- `report` reduces verified records and rebuilds the study, CSV files, static figures and individual replays. Without a complete locked study, a fresh checkout gets a manual-only page. The command never starts training.

The core is standard-library Python. The optional JavaScript checks use a local Node.js installation. All training and diagnostic code runs sequentially on the CPU.

## The seventh decision

[Open the single-file replay](report/branch.html) or inspect [the recorded trace](report/learned-error.json). This is the first frozen evaluation episode of C1 on the medium map, seed 111, at a cost of 12,000 training transitions. It was selected for the largest C1 area loss relative to B1 among 60 map-seed pairs.

![Three action sequences before and after the seventh decision](report/decision.en.svg)

After going left, only 13 ticks remain for a route that requires 14. Going down instead leaves a 12-tick solution. Copying the remaining actions still times out. A shortest feasible continuation finishes at step 19. The frozen policy succeeds in **0 of 96** paired trials. Summing over its possible actions gives a small positive probability, about **0.0000455%**. This last calculation is a display-only diagnostic added after the study.

The [C1 record](runs/008/cells/medium-111-C1.json) has area 0.04844 and endpoint success 0/32. The matched [B1 record](runs/008/cells/medium-111-B1T.json) has area 0.46250 and endpoint success 32/32. See [selection evidence](report/failure.json) and [all seven alternatives](report/intervention.json).

## Reading a replay

Use the case selector, pick a numbered action in the original strip, and choose a replacement. The slider moves the observation time without moving the intervention. The three tracks share the snapshots through step t−1. Use Space to play or pause, the arrow keys to step, and Home to rewind when focus is outside a control.

| Question | Evidence |
|---|---|
| What if only this action changes? | Replay the recorded suffix. A live state with no remaining recorded action is unfinished. |
| Is any successful continuation left? | Reverse breadth-first search on position, inventory, door and latch gives a physical distance. Compare it with the ticks left. |
| Will this particular learner recover? | Freeze its saved action preferences and compare replacements with 96 paired random tapes. The display also integrates over legal actions. |

A **critical mistake** is the last decision with a feasible prefix, a viable alternative and an actual successor from which success is impossible. Later visible failures can occur many steps after this crossing. The opening hand-authored example commits to the wrong room at step 2 and jams the door at step 8. The detour is still recoverable at step 6 and loses feasibility at step 12. The third example rejoins after a different action.

Use the top button to export the original JSON trace. On wide screens, each map has its own download button. On narrow screens, the two branch downloads sit below the explanation of the selected decision. Import verifies the environment version, map, seed, actions and every reconstructed state. A trace does not contain a learner. Unmatched imports use a labeled reference policy on the same map. See [rules and probability calculation](docs/rules.md).

## Learning results

![Success curves at equal real steps and equal total transitions](report/curves.en.svg)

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

The one-step priority change D1 has an inconclusive real-step gain. At four simulator calls per real step, continuing one fragment and then reversing the update order increased area. R4 reached 0.763 at equal real steps, yet its final success was lower than B4's. With total transitions fixed, R4 lagged B4 by 0.0765 in area. On the long map, no exact-clock run finished above the 80% threshold under that total budget. Only [B2, seed 106](runs/008/cells/long-106-B2T.json) crossed it earlier, with 26/32 at 11,400 and 0/32 at 12,000.

Two checks show why the online result needs qualification. On identical real action logs collected by A, C1 minus B1 was −0.0147 with a 95% interval of [−0.0393, +0.0083] at equal real steps. Pooling remaining times changed A's real-step area from 0.260 to 0.740 and R4's from 0.763 to 0.099. The pooled table aliases states with different deadlines. The two checks reuse the same held-out seeds.

## A learned turn that stopped working

Open the [two-checkpoint replay](report/drift.html). With identical evaluation draws the first different action is the turn at step 2. The later table prefers the wrong room. The [diagnostic](docs/post-study.md) integrates all action probabilities from the start. This exploratory check uses a single selected run.

<!-- audit:begin -->

Success fell from 70.26% to 0.37% between checkpoints. Restoring only the earlier preference at that one state, with exploration still active, gave 72.01%. The preferred turn changed 13 times in this interval. The last switch was Q update 19,984, when success moved from 73.90% to 0.38%.

<!-- audit:end -->

![The preferred turn and the policy's success probability after each update](report/drift.en.svg)

## What the comparisons charge

| Code | Training rule |
|---|---|
| A | One Q update per real transition. |
| B | Also replay real transitions uniformly with replacement from a 2,048-entry rolling buffer. |
| C | Draw a real snapshot and simulate a different legal action using the known environment. |
| D | Change C's source sampling. Use a uniform draw 15% of the time and the largest absolute real TD error of four draws otherwise. |
| M4 | Spend four simulated transitions on forward fragments. Replace the first action, then follow the behavior policy. Restart after termination. |
| R4 | Apply the same one-step backups in reverse order within each M4 fragment. |

For C and D, the suffix 1, 2 or 4 counts independent snapshot draws per real step. A pose has 2 to 4 legal choices including WAIT. Four calls can revisit a snapshot. B matches the number of extra updates for that comparison. Replay uses stored transitions without a new simulator call.

| Budget of 12,000 | Real steps | Simulated steps | Replay updates | Q updates |
|---|---:|---:|---:|---:|
| B1, fixed real |12,000|0|12,000|24,000|
| C1, fixed real |12,000|12,000|0|24,000|
| B1T, fixed total |12,000|0|6,000|18,000|
| C1, fixed total |6,000|6,000|0|12,000|

The T suffix appears in raw B files. A and B use their entire real-step allowance. At fixed total cost, B has more total Q updates than C. Search, evaluation and wall times remain separate. The online learners can visit different real states. All model variants assume an accurate simulator.

**Measures.** Every 600 budget units, score 32 fresh frozen rollouts at exploration rate 0.02, including budget zero. Area uses the trapezoidal rule over the actual budget divided by 12,000. Report the last checkpoint. First attainment is the earliest checkpoint at or above 80%. Blank first-attainment cells in CSV mean never attained. The conditional median excludes those cells and the tables show counts. Critical-error rate divides critical actions by decisions still feasible before the action. The same episode tapes are reused across checkpoints and methods. Paired intervals resample whole training seeds 5,000 times. Secondary slices are descriptive.

The primary Q table includes remaining time. Every terminal, including a timeout, stops bootstrapping. The reachability solver only scores outcomes. Its graph visits are recorded separately. See [design and hypotheses](docs/protocol.md), [results interpretation](docs/findings.md), [summary](report/summary.json), [cell metrics](report/metrics.csv), [curve counts](report/curves.csv) and [endpoint audit](report/audit.json).

## Reproduce and resume

```sh
python tools/verify_lock.py
python run.py experiment --minutes 20 --resume
python run.py experiment --profile logged --minutes 12 --resume
python run.py experiment --profile clockcheck --minutes 8 --resume
python run.py report
python tools/audit.py
python tools/drift.py
```

The default profile is [study](config/study.json). The two following commands are the [shared-log](config/logged.json) and [pooled-clock](config/clockcheck.json) checks. A matching completed run is verified and reused. A fresh configuration, map digest, scientific code revision or Python minor version gets a new numeric directory. Seeds 101 through 120 are held out from development. Consult [run index](docs/runs.md) for earlier grids.

Use `--max-batches 1` to stop after one new cell. Cells are committed by atomic replacement. Reissue the same command after an interruption or time limit. A root-level `STOP_REQUESTED` file stops collection between cells and stays in place. Remove it when ready to resume. No scheduler, background service or second trainer is needed.

`audit.py` replays all saved endpoints and writes [policy probabilities](report/endpoint-probabilities.csv). `drift.py` reconstructs one B2T cell in memory to recover its earlier table and save [the update trace](report/drift.json). The supplied training records use Python 3.14. Repeating a cell checks that major and minor version.

```sh
python -m unittest discover -v
python tools/recovery_check.py
python tools/history.py
python tools/reproduce_cell.py 7 long 11 M4 --historical
python tools/reproduce_cell.py 8 medium 111 C1
python tools/inspect_run.py 8
python tools/tables.py
python tools/check_release.py
python tools/check_engine.py
node --single-threaded tests/check_bindings.js
```

The last two commands require Node.js. The recovery check intentionally exits one disposable worker, then checks both results against clean execution, excluding elapsed time. The single-cell command uses the supplied run number and original scientific code. The full release check expects the supplied data and verifies the local links, plot markup, offline documents, CSV rows, source digests and raw records. The JavaScript checks cover the state machine and control handlers using test doubles.

Add `--review-all` to the Node control test to check files, report export, import, original files, replay jumps and saved retests for every decision and all seven actions. Use `--save-traces` to retain test files and two deliberately changed sets. Run `node --single-threaded tests/check_acceptance.js` to check retest boundaries and version detection with restricted browser information. [Browser acceptance](docs/browser-acceptance.md) covers the Edge steps and checks for saved reports. Version 016 uses the page handlers, synthetic browser metadata and report fixtures from 011 through 016 in these tests. Browser automation could not interact with `file://`, so native downloads, file pickers, Web Crypto availability, rendering and the version returned by Edge remain unverified.

To check three exported files independently, pass them in original, suffix and plan order. For the opening case use the default step 2 and north. For the learned C1 failure, add `--step 7 --action S`. The verifier checks the actions, seed and every state against a fresh Python replay. The Node test can save separate test fixtures under `.local/` with `--save-traces`.

```sh
python tools/check_traces.py trace-short-original.json trace-short-suffix.json trace-short-plan.json
```

## Scope

The data consist solely of synthetic maps, local training records and evaluation episodes. There are no human data or external datasets. Each map has its own table. Map geometry and target keys vary with delay. These results do not establish zero-shot transfer, a general simulator advantage, or real-world causal identification. [MIT license](LICENSE).
