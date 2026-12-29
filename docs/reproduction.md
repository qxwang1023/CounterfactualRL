# Reproduce the study

[Project home](../README.md) · [简体中文](reproduction.zh-CN.md) · [Run index](runs.md) · [Study protocol](protocol.md)

## Check a full download

Start in the project root. Use Python 3.14 and Node.js 24 for the complete checks. The basic demo uses only the Python 3.10+ standard library. Keep LF line endings so extraction and editing preserve the recorded source hashes.

|Goal|Command|What it does|
|---|---|---|
|Start small|`python run.py demo`|Write a hand-authored page and an example trace.|
|Test a source-only copy|`python tools/verify.py --demo`|Build the manual examples and three paid-write readers without the original run directories. Check detours, timelines and audit decisions.|
|Check saved data|`python tools/verify.py --python-only`|Check the study lock, tests, smoke run, recovery, data, tables and seven pages, including the [original comparison](write-reproduction.md), [replication](replication-reproduction.md) and [budgeted audits](screen-reproduction.md).|
|Check interactions too|`python tools/verify.py`|Also compare Python and JavaScript and test controls, on-disk traces and simulated reports using Node.js.|
|Regenerate all outputs|`python tools/check_rebuild.py`|Regenerate all report files in scratch space and compare names and every byte.|
|Run everything|`python tools/verify.py --full`|Run the standard checks, rebuild and check all 1,274 combinations by page.|

Rebuilding the diagnostics requires the original Python minor version, 3.14. The verification commands leave the supplied reports and training records intact. Combine `--full` with `--python-only` to omit Node.js. The page tests print a new fixture directory. For native browser checks, use the [replay guide](replay.md). See [contributing](../CONTRIBUTING.md) before intentionally changing published outputs.

### If the endpoint audit stops

The audit saves progress locally every 100 records. Each batch has up to 165 seconds, subject to the remaining session time. A timeout, Ctrl+C or `STOP_REQUESTED` during replay also saves the finished endpoints. The reports stay in place. After a stop request, remove the flag when you want to continue.

| What was interrupted | How to continue |
|---|---|
| Temporary rebuild, including the audit stage of `verify.py --full` | `python tools/check_rebuild.py --resume` rebuilds the complete report set in a new temporary directory and compares them. |
| Direct regeneration with `tools/audit.py` | `python tools/audit.py --resume` writes the audit JSON and CSV after all profiles pass. |

The two commands keep separate checkpoints in `.local/audit/`. Only resume your own local work. Both recheck every record, timing and curve. Reuse requires the same program, interpreter, configuration, record checksum and budget axis. A damaged checkpoint can be bypassed by omitting `--resume`. A successful audit clears its saved endpoints. The regular `verify.py --full` command always starts fresh and also exercises the page controls.

## Reproduce a single failure

```sh
python tools/reproduce_cell.py 8 medium 111 C1
```

The command retrains the cell below in memory and checks the scientific fields independently of timing. All training records are included in the project download.

## The seventh decision

[Open the single-file replay](../report/branch.html) or inspect [the recorded trace](../report/learned-error.json). This is the first frozen evaluation episode of C1 on the medium map, seed 111, at a cost of 12,000 training transitions. It was selected for the largest C1 area loss relative to B1 among 60 map-seed pairs.

![Three action sequences before and after the seventh decision](../report/decision.en.svg)

After going left, only 13 ticks remain for a route that requires 14. Going down instead leaves a 12-tick solution. Copying the remaining actions still times out. A shortest feasible continuation finishes at step 19. The frozen policy succeeds in **0 of 96** paired trials. Summing over its possible actions gives a small positive probability, about **0.0000455%**. This last calculation is a display-only diagnostic added after the study.

The [C1 record](../runs/008/cells/medium-111-C1.json) has area 0.04844 and endpoint success 0/32. The matched [B1 record](../runs/008/cells/medium-111-B1T.json) has area 0.46250 and endpoint success 32/32. See [selection evidence](../report/failure.json) and [all seven alternatives](../report/intervention.json).

## Reading the results

![Success curves at equal real steps and equal total transitions](../report/curves.en.svg)

![Paired area contrasts under the two budgets](../report/effects.en.svg)

The one-step priority change D1 has an inconclusive real-step gain. At four simulator calls per real step, continuing one fragment and then reversing the update order increased area. R4 reached 0.763 at equal real steps, yet its final success was lower than B4's. With total transitions fixed, R4 lagged B4 by 0.0765 in area. On the long map, no exact-clock run finished above the 80% threshold under that total budget. Only [B2, seed 106](../runs/008/cells/long-106-B2T.json) crossed it earlier, with 26/32 at 11,400 and 0/32 at 12,000.

Two checks show why the online result needs qualification. On identical real action logs collected by A, C1 minus B1 was −0.0147 with a 95% interval of [−0.0393, +0.0083] at equal real steps. Pooling remaining times changed A's real-step area from 0.260 to 0.740 and R4's from 0.763 to 0.099. The pooled table aliases states with different deadlines. The two checks reuse the same held-out seeds.

![The preferred turn and the policy's success probability after each update](../report/drift.en.svg)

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

The primary Q table includes remaining time. Every terminal, including a timeout, stops bootstrapping. The reachability solver only scores outcomes. Its graph visits are recorded separately. See [design and hypotheses](../docs/protocol.md), [results interpretation](../docs/findings.md), [summary](../report/summary.json), [cell metrics](../report/metrics.csv), [curve counts](../report/curves.csv) and [endpoint audit](../report/audit.json).

## Run from source

```sh
python run.py demo
python run.py smoke
python run.py report
```

- `demo` prints three hand-authored examples and writes [manual.html](../report/manual.html) and [demo.json](../report/demo.json). Its standalone policy is uniform.
- `smoke` trains the real-only baseline on the short map with seeds 11 and 23 and checks numerical outcomes.
- `report` reduces verified records and rebuilds the study, CSV files, static figures and individual replays. Without a complete locked study, a new directory gets a manual index. If an index already exists, the command leaves it in place and reports that it was preserved. The command never starts training.

The core is standard-library Python. The optional JavaScript checks use a local Node.js installation. All training and diagnostic code runs sequentially on the CPU.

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

The default profile is [study](../config/study.json). The two following commands are the [shared-log](../config/logged.json) and [pooled-clock](../config/clockcheck.json) checks. A matching completed run is verified and reused. A fresh configuration, map digest, scientific code revision or Python minor version gets a new numeric directory. Seeds 101 through 120 are held out from development. Consult [run index](../docs/runs.md) for earlier grids.

Use `--max-batches 1` to stop after one new cell. Cells are committed by atomic replacement. Reissue the same command after an interruption or time limit. A root-level `STOP_REQUESTED` file stops collection between cells and stays in place. Remove it when ready to resume. No scheduler, background service or second trainer is needed.

`audit.py` replays all saved endpoints and writes [policy probabilities](../report/endpoint-probabilities.csv). `drift.py` reconstructs one B2T cell in memory to recover its earlier table and save [the update trace](../report/drift.json). The supplied training records use Python 3.14. Repeating a cell checks that major and minor version.

## Individual checks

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

Add `--review-all` to the Node control test to check files, report export, import, original files, replay jumps and saved retests for every decision and all seven actions. Use `--save-traces` to retain test files and two deliberately changed sets. Run `node --single-threaded tests/check_acceptance.js` to check retest boundaries and version detection with restricted browser information. [Browser acceptance](../docs/browser-acceptance.md) covers the Edge steps and checks for saved reports. The 020 viewer accepts reports from 011 through 016. An optional test opens disk files in Edge or Chrome, checks real downloads, file inputs, digests and layout. Install `playwright-core@1.60.0` under `.local/lab-browser` as described in the browser guide, then run `node --single-threaded tests/browser.js msedge` or replace `msedge` with `chrome`.

To check three exported files independently, pass them in original, suffix and plan order. For the opening case use the default step 2 and north. For the learned C1 failure, add `--step 7 --action S`. The verifier checks the actions, seed and every state against a fresh Python replay. The Node test can save separate test fixtures under `.local/` with `--save-traces`.

```sh
python tools/check_traces.py trace-short-original.json trace-short-suffix.json trace-short-plan.json
```
