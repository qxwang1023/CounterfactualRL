# Replay and file guide

[Project home](../README.md) · [简体中文](replay.zh-CN.md) · [Detailed acceptance record in Chinese](browser-acceptance.md)

Open [report/index.html](../report/index.html) from the extracted folder. The interface is in Chinese. The first case is hand-authored. Select **学得策略 · 预算反例** for the learned example on the project home page.

|Control|Action|
|---|---|
|案例|Choose a replay. The learned failure is also in [branch.html](../report/branch.html).|
|重置 · 播放 · 暂停|Rewind, play or pause. The action number stays selected.|
|分叉前 · 分叉后 · 末帧|Pause immediately before the intervention, after it, or at the final frame.|
|向上 · 向下 · 向左 · 向右|Move up, down, left or right.|
|拾取 · 开门 · 等待|Pick up a key, open the door or wait.|
|原轨迹 · 照旧回放 · 重新规划|Read the original track, the recorded suffix after a changed action, and the shortest continuation.|
|载入轨迹|Open one trace as a new original. To compare three downloads use **复核下载文件**.|

## Reading a replay

Use the case selector, pick a numbered action in the original strip, and choose a replacement. The slider moves the observation time without moving the intervention. The three tracks share the snapshots through step t−1. Use Space to play or pause, the arrow keys to step, and Home to rewind when focus is outside a control.

| Question | Evidence |
|---|---|
| What if only this action changes? | Replay the recorded suffix. A live state with no remaining recorded action is unfinished. |
| Is any successful continuation left? | Reverse breadth-first search on position, inventory, door and latch gives a physical distance. Compare it with the ticks left. |
| Will this particular learner recover? | Freeze its saved action preferences and compare replacements with 96 paired random tapes. The display also integrates over legal actions. |

A **critical mistake** is the last decision with a feasible prefix, a viable alternative and an actual successor from which success is impossible. Later visible failures can occur many steps after this crossing. The opening hand-authored example commits to the wrong room at step 2 and jams the door at step 8. The detour is still recoverable at step 6 and loses feasibility at step 12. The third example rejoins after a different action.

The three strips under **哪一步开始来不及** show time left minus minimum moves to the goal. Zero means only a shortest route fits. A negative value means even that route takes too long. A cross marks an unreachable goal and a check marks arrival. The first cell represents the starting state. Shorter traces stop at their last observation. Narrow displays use signs in the strips and show the selected values beside the track names.

Try [the seventh decision](../report/branch.html). Click the button at the end of each strip. The original loses feasibility at step 7. With the change, the recorded suffix loses it at step 9. Replanning reaches the goal at step 19. All three jumps preserve the intervention. **导出本步证据** exports these frame records under `reachability`. A null `firstLost` means every observed state was feasible, including an unfinished trace that still had enough time.

On wide screens, each map has its own download button. On narrow screens, all three downloads sit below the explanation. Use **文件** for the other file and report tools. Escape closes the group. Import verifies the environment version, map, seed, actions and every reconstructed state. A trace does not contain a learner. Unmatched imports use a labeled reference policy on the same map. See [rules and probability calculation](../docs/rules.md).

## Test the replay and review downloads

Click **一键离线自检** in the top bar. For the opening example, expect **6 / 6 项通过 · 3 条轨迹，29 个快照一致**. This checks the timeline, action replacement, each of the three JSON round trips and rejection of a damaged snapshot. Choose another built-in example to check its preset intervention. When viewing a custom import, the check uses the page's default example. It leaves the current replay alone.

The check creates files in memory, runs the normal import logic, compares snapshots with precomputed Python references and checks that re-exported bytes match. It requires neither Python nor Node.js on the viewing computer. See [browser acceptance](../docs/browser-acceptance.md) for the separate native download and file picker checks.

To check real downloads in Edge, save the original, suffix and plan from the same decision. Keep the example, decision and replacement action selected. Click **复核下载文件** and use Ctrl to select all three JSON files in any order. The page checks every snapshot, reloads each file in isolated replay controls and compares the re-exported bytes. The opening case has 29 snapshots. An amber result means the data matches but the file bytes changed. Your current replay stays in place.

Trace and acceptance files use unique keys within each JSON object and plain integer notation. Repeated keys, decimals and exponents are rejected. A change in whitespace alone still permits replay and produces a byte warning in the file review.

## Save, analyze and compare reports

**Save an acceptance report.** Run **一键离线自检**, review the three downloads as described above, then click **导出验收报告**. Look for `acceptance-*.json` in Edge downloads. The report includes the browser version, individual results and failure details. Exporting preserves the latest attempt of each check without rerunning it. Save failures before retrying or refreshing.

**Analyze a saved report.** Click **导入验收报告** and select one `acceptance-*.json` file, up to 128 KiB. The page recomputes the overall result from the six checks and three file records, compares them with local replay data when available and suggests fixes. The panel shows the affected step, frame and expected field values when available. Import leaves your current replay and results untouched. To verify the original downloads again, use **复核下载文件** with all three traces.

**Go to a reported failure.** Choose **定位第 … 帧** or **定位起点** under a diagnostic to pause the replay at the matching local reference frame. The intervention keeps the step and action of that check. **打开导出时的分叉** opens the selection recorded at export. **返回报告** brings you back to the diagnostic and leaves that replay available for retesting. Reports with conflicting records, external trajectories or unsupported versions have no jump links.

**Save a retest.** Keep the imported report open, click **打开导出时的分叉**, rerun the self-check and review the three original files. In **本页复测**, use **导出本次复测** to save `acceptance-retest-*.json`. This includes only checks started after import for that intervention. If you rerun just the self-check, the file review is marked as unrun. A custom intervention can only be retested with files because the self-check uses a preset. Save before closing the analysis or importing another report. The top **导出验收报告** button still saves the latest attempt of each kind in the tab, including earlier results.

**Compare saved reports.** Import the earlier report, then click **对比复测报告** to select the later one. The page checks both records and shows changes or outstanding failures by self-check item and unique trajectory role. Each new check must have started after the first export. Saving an old result again cannot establish a new retest. Check clock alignment across devices. Import the second file separately to locate any new failures and see repair advice.

**Check the three originals.** Import a report with three reviewed files for the exported intervention. Click **核对三份原件** and select the three trace JSON files together. The viewer independently replays the reported intervention, checks every snapshot, reloads each file and compares SHA-256 digests by trajectory role. Playback and live retests are preserved. This can distinguish edits even when file names and sizes agree. If the report or browser lacks digests, replay results remain available and byte identity is marked unverified. Matching digests cannot establish provenance.

## Before reporting a problem

The separate [browser check](../tests/browser.js) tests real downloads, file inputs and layout in isolated, offline Edge or Chrome. Check your operating system's native dialogs, profile settings and screen reader on the target device. Include the page, decision number, action and first differing field in a public issue. Review any report for browser details and timestamps before sharing. Local paths and the contents of your download folder are unnecessary.
