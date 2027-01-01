# Changes

## 025 · Commitments for the 5% audit study

- Complete the M windows and sparse replay for 10,240 seeds. Commit [allocations](config/quota-seats.json), [queues](config/quota-queues.json) with their [reader](config/quota-reader-lock.json), and [paid receipts](config/quota-paid.json) in order.
- Check 16,640 complete orders and 49,920 prefixes. Verify 49,920 paid continuations at 5%, including calls repeated across rules.
- Preserve the [census checkpoint](docs/quota-status.md#study-024-status) at 581 of 1,280 blocks. Effect estimates, intervals and equal-time comparisons remain pending.

## 024 · Blind collection checkpoint

- Verify the first 1,167 of 1,280 M blocks (9,336 seeds) against the registered order. The [coverage report](docs/quota-status.md#study-024-status) gives the digest and reproduction commands. All allocations, rankings, paid branches and census labels remain pending.
- Add an [independent M reader](tools/check_quota_visible.py) and synthetic tests for interrupted collection, mismatched receipts, invalid menus and recovery. No comparison of policy yields is available yet.

### Registration and engineering checks

- Freeze the [5% audit design](docs/quota-protocol.md), 1,280 paired blocks, anonymous tickets, historical weights and the two allocation and ordering factors.
- Check isolation, recovery and the sequence of commitments on engineering data. Recreate the published 023 baseline with a [separate JavaScript learner](docs/quota-mirror.md).
- Register the full cohort before its first observation. The latest empirical report remains 023.

## 023 · Which training decisions to audit

- Seal [M-only rankings](docs/screen-protocol.md) before paying for any follow-up R branch. Across 4,096 held-out training seeds, 3,573 audits found 390 of 406 missed effects. The gain over exact uniform sampling was 9.806 discoveries per 100 audits, with a paired block interval of [8.909, 10.697]. The best inexpensive rule found 392.
- Separate the contributions of map and step, the possibility of an action split and the remaining ranking. Keep the [time comparison](docs/screen-time.md), [tie sensitivity](docs/screen-ties.md) and [all omissions](docs/screen-omissions.md) separate from the primary test. Recheck alternative couplings and horizons on the original 64 diagnostic blocks.
- Inspect the sealed decisions in the [offline reader](report/screen.html#lang=en) before revealing the outcomes. Compare budgets, follow paired trajectories and export decisions, outcomes, cases and a budget table. Shared links reopen on the decision.
- Rebuild [public evidence](docs/screen-reproduction.md) from exact numerators, complete block rosters and checksums. Cross-check every position with the original learner and an independent array implementation. Verify the two interrupted blocks without local training files.

## 022 · Fresh training seeds and missed peaks

- Repeat the [paid-write comparison](docs/replication-results.md) on 512 new C1 training seeds. The mean absolute gap at 128 further steps was 0.669 percentage points, with a paired 95% interval of [0.485, 0.868]. Both fixed records can report zero when the online effects are large. The [earlier sample](docs/write-results.md) remains separate.
- Track every complete step through 512 for a [preselected subset](docs/replication-protocol.md). Compare four checkpoints with the full trajectory and count how many large gaps, spells and peaks they miss. Record unfinished spells at the window boundary.
- Switch between samples in the [offline reader](report/replication.html), compare the four cells and their contrasts, and follow the first differing action back to the paid write. Export positions, individual cases and the complete timing table. The older three-track replay still works offline.
- Rebuild one position or [check the public observations](docs/replication-reproduction.md) from a fresh copy. The [independent audit](tools/audit_replication.py) uses integer probability counts, whole-seed resampling and the original case identifiers. Separate checks cover random-stream pairing, same-write controls and recovery after interruption.
- Report [conditional intervals](docs/replication-screening.md) for missed effects and opposite signs, with each draw carrying all nine positions of a seed. Trace [real and simulated updates](docs/replication-diagnostics.md) and the frozen decisions that contribute to each gap. Validate every field in the local training CSV against its source records.
- Publish a numbered local archive or restored source tree only after its files pass verification. Check for stop requests while reading large historical result indexes. The original study runs and replay formats remain unchanged.

## 021 · One paid write

- Compare two uses of one paid C1 simulation at 576 positions across 64 training seeds. Keep the online actions and both crossed training streams distinct. The [study plan](docs/write-protocol.md) fixes the primary horizon, error definition, seed-level uncertainty and stopping rules.
- Reconstruct the main four-cell table with a second implementation and integer success counts. Keep the two original budget comparisons and the historical B2T example separate. See [results and limitations](docs/write-results.md).
- Add a bilingual [offline comparison](report/write.html) with case export and a link from the three-track player. The replay and acceptance formats remain at 020. The original ten training runs and their manifests are unchanged.
- Include a [reproduction guide](docs/write-reproduction.md) for rebuilding one seed from scratch, resuming batches, comparing random couplings and inspecting repeated futures. The local archive keeps source, portable extracts and checksums. Raw observations stay in their numbered directories.

## 020 · v0.2.0

- Jump to the last shared frame, the action's successor or the end. Three aligned strips show exactly where each trajectory first loses a feasible route. The decision evidence includes the recorded frame margins.
- Compare two budgets for each training seed, inspect individual maps and export the paired data. Recompute all contrasts from integer win counts with [the CSV checker](tools/check_pairs.py). Two new [English](report/seeds.en.svg) and [Chinese](report/seeds.svg) plots use the same saved study.
- Keep all three download buttons together on small screens. Add an optional [offline browser test](tests/browser.js) for actual downloads, input events, file digests, error locations, keyboard controls, paired exports and report comparisons.
- The acceptance viewer identifies itself as 020 and reads 011 through 016 reports. The trace and acceptance schemas stay unchanged. The study data and training code are unchanged.

## 019

- Check saved endpoints in batches of at most 100 records. Each batch has a 165-second limit and respects any earlier session deadline. A stop leaves the published reports in place.
- Resume an interrupted rebuild with `python tools/check_rebuild.py --resume`. A direct `python tools/audit.py --resume` uses a separate checkpoint. Both reread the inputs. Regular verification and CI always replay the endpoints from scratch.
- Exercise interrupted, expired, corrupted and stale checkpoints with four small cells generated in a temporary directory. All published data, reports and offline pages are unchanged.

## 018

- Verify a clean source-only startup with `python tools/verify.py --demo`. Both normal and full verification include this check.
- Exercise report navigation on the hand-authored detour when no training data is present. The complete distribution still requires the learned failure at step 7. With incomplete data, the report command now says whether it created a page or kept an existing one.
- Clarify the preselected action in the opening example. Training data, result values and the lab's app version are unchanged.

## 017

- Put a documented learned failure and the paired budget comparison on both project home pages. Generate the two route diagrams from the selected trace. Use explicit SVG backgrounds for viewers that handle percentage sizes differently.
- Add a single offline verification command, a byte-for-byte rebuild in a temporary directory, individual page checks and per-run digests for the published records. Reject invalid review options and links that rely on local files or different capitalization.
- Add a read-only GitHub Actions workflow, software citation metadata, contribution and replay guides, bilingual issue and pull request templates, and local ZIP packaging from a checked commit.
- The replay and report format remain at app version 016. The experimental design, seeds and raw measurements are unchanged.

## 016

- Added **核对三份原件** for a three-file check against the imported report's own intervention, independent of the visible replay and live retest. The viewer reports snapshot failures, file changes and missing evidence by trajectory role.
- Recorded SHA-256 digests of successfully reloaded files when the local browser allows it. Both saved report inputs check these digests against reconstructed reference bytes. Older reports and restricted browsers retain replay verification with an explicit limitation on byte matching.
- Separated the report panel styles from the study comparison grid. Added tests and sample files for whitespace edits of the same length and a damaged snapshot at step five.
- Reused read-only diagnostic graphs per immutable map. Compared all seven actions and every remaining time budget against independent graphs. Playback state, policies and individual plans remain separate.

## 015

- Added **导出本次复测** to save only the checks started after report import for the selected intervention. Ordinary report exports flag earlier attempts and keep their existing scope.
- Added **对比复测报告** to compare two saved reports after reopening a page. The viewer checks each record, intervention, export time and individual start time. It excludes carried results and keeps the current replay and live retest intact.
- Rejected duplicate JSON keys, including escaped equivalents, and decimal or exponent notation that could round to an expected integer. Both the page and the independent Python trace checker apply these checks. The viewer reports the affected snapshot when known.
- Kept the study results and JSON formats unchanged. Added checks for late reads, partial retests, conflicting timestamps, saved comparisons and recovery from invalid files.

## 014

- Added **本页复测** for comparing a saved report with checks started after import. It shows changed outcomes and remaining failures without changing the original report or its export format.
- Matched file reviews by unique trajectory role. A different intervention, an interrupted read or a preset self-check on a custom intervention cannot produce a full retest pass.
- Extended verification to repeat each three-file check after a report jump, rerun the preset self-checks and check recovery from failed or late reads.

## 013

- Added explicit jumps from imported reports to the exported intervention or a failure's local replay frame. The return button restores focus to the diagnostic. Passive import preserves playback. An active three-file review blocks jumps until it finishes.
- Corrected cases where a negative statement beginning with the expected frame or snapshot count could pass. Highlighted conflicting rows, rejected duplicate JSON keys and restricted jumps to verified local references.
- Extended the offline control tests to leave and reconstruct every exported intervention. Original study data and the acceptance report format are unchanged.

## 012

- Added **导入验收报告** to analyze a single saved acceptance report offline. The viewer checks the six self-test items, the three download records and their intervention settings against local replay references. It flags conflicting summaries, missing checks and unavailable references.
- Added repair suggestions with the affected file, step, frame and expected snapshot values when known. Imported data is displayed as text and kept separate from the current replay and export session.
- Tested version 011 and 012 reports, malformed files, contradictory records, cancelled reads and repeat selection. Study results and the acceptance JSON schema are unchanged.

## 011

- Added **导出验收报告** to the standalone pages. A single click downloads a JSON report with browser version, the latest self-check and three-file review, the selected intervention, timestamps, failures and byte warnings.
- Kept completed results after closing panels. Different interventions, missing checks and interrupted reads are identified. Retrying replaces the corresponding attempt. Report data stays in memory until the page is closed or reloaded.
- Added tests for version restrictions, mismatched snapshots, incorrect reload positions, stale reads and failed download attempts. The report omits local paths, nonstandard filenames and raw trajectories. No study data changed.

## 010

- Added **复核下载文件** to the offline reports. Select three downloaded JSON files in any order to check them against the current case, decision and action.
- The review identifies the first inconsistent snapshot, reloads each matching file through the single-file handler, checks every frame and compares the re-exported bytes. It reports formatting differences separately and preserves the visible replay.
- Added disk fixtures, coverage of every decision and action, and regression tests for delayed reads, repeated filenames, identical branches, incorrect reload positions and missing frames. The study data and results are unchanged.

## 009

- Added **一键离线自检** to the standalone reports. The check uses an isolated copy of the replay controls and Python reference branches for each built-in case.
- Checked timeline synchronization, action replacement, all three in-memory JSON round trips and rejection of altered snapshots. The result panel reports individual failures and the number of verified snapshots.
- Added regression tests for stale views, failed controls, incorrect filenames and damaged data. The check leaves the current replay untouched and does not open native file dialogs. Training records and metrics are unchanged.

## 008

- Fixed out-of-order local imports. A delayed read or error can no longer replace a later selection, a new example or a different view.
- Tested playback and file round trips using the source handlers with test doubles, including the unfinished branch. Added an independent Python checker for three exported files and release checks for the offline resource policy.
- Recorded the scope of the direct Edge file check in [browser acceptance](docs/browser-acceptance.md). No training or evaluation data changed.

## 007

- Kept the selected replay step visible after resizing or switching views. The speed control now stays beside the playback buttons on small screens, and longer end-of-track messages have room to wrap without shifting the timeline.
- Added both branch downloads below the explanation on narrow screens. Leaving a view clears stale import messages.
- Allowed reset during the first playback interval. A replacement that immediately jams the door or times out now shows that terminal event on the planning track.
- Reduced narrow chart tick density and linked whole tick labels to the matching budget samples. Added regression checks for the controls and the four embedded pages.
- Recorded [browser acceptance](docs/browser-acceptance.md). The training runs and evaluation protocol are unchanged.

## 006

- Added probability integration for any replacement action, alongside the 96 paired draws. The worst paired total-cost failure has a small positive chance of recovery after the alternative turn.
- Separated first attainment from endpoint attainment. Added an independent probability audit for 2,460 endpoints. Preserved all sampled scores and the locked protocol.
- Reconstructed the B2 long-route decline with two frozen replays, per-update success and all 13 local preference switches. This is a post-study diagnostic.
- Added source reconstruction and in-memory single-cell reproduction for all ten run directories, bilingual evidence, run and cost tables, and offline publication checks.

## 005

- Completed all 900 primary cells and both prespecified sensitivity checks. Replayed 78,720 frozen episodes across 2,460 saved endpoints.
- Built the offline three-track replay, the budget and branch controls, bilingual SVG plots, downloadable data and an isolated learned failure case.
- Added cross-language action checks, input round trips and control-level tests with test doubles.

## 004

- Compared independent branches with four-step fragments and reversed single-step backups. Retained the long-route, fixed-cost failures.
- Recorded pooled and partially pooled clock results and a matched real action log on the development split.
- Added endpoint policies, paired action probes, memory readings and a source and design lock for the independent evaluation.

## 003

- Matched real and total budgets for replay, single-step branches and TD-prioritized source selection at 1, 2 and 4 extra updates.
- Added paired seed reductions and saved the complete 195-cell validation grid in runs/002.
- Found a fixed-cost counterexample on the medium map with seed 37. This is development evidence only.

## 002

- Added finite-horizon tabular Q-learning and a paired, two-seed smoke run.
- Saved checkpoints as individual verified records. Added time limits, a single-writer lock and a recovery probe that interrupts the second training cell.

## 001

- Added three deterministic key maps, immutable snapshots, a reverse breadth-first search and exact action substitution.
- Added three hand-authored traces, a JSON export, replay checks and exhaustive tiny-grid tests.
- Closed a shortcut around the key rooms with a visible key gate.
