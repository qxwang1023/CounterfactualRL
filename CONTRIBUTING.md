# Contributing · 参与贡献

[English guide](README.md) · [中文指南](README.zh-CN.md) · [Study protocol](docs/protocol.md) · [Run index](docs/runs.md)

## Reproduce the issue first

For a replay bug, give the page, case, decision number, replacement action and first differing frame. For a result discrepancy, give the run, map, seed, raw method, budget and command. The [issue template](.github/ISSUE_TEMPLATE/bug_report.md) has space for both. Remove personal paths and review any attachments before posting.

## Make one change at a time

- Work from a full checkout. Keep LF line endings. The study fingerprints original source bytes.
- For 023, include the zero-based block and slot, queue rule and budget in a discrepancy report. Use the [audit reproduction guide](docs/screen-reproduction.md) to distinguish decision, outcome and timing checks. Rebuild its summaries with `python tools/screen_tables.py --write` and `python tools/screen_omissions.py --write`.
- Edit the [page sources](web/) or [Python generators](lab/) and add a regression test. Rebuild with `python run.py demo`, `python run.py report` and `python tools/drift.py` for changes shared by all four pages. The last command requires Python 3.14. Use `python tools/tables.py --write` to refresh generated README sections.
- Keep the supplied ten runs intact. New experiments belong in separate numeric directories. Preserve the original configurations, all seeds, regressions and negative results. For a new scientific design, describe how it differs from the [locked study](config/lock.json) before introducing a separate data version.
- Run `python tools/verify.py` with Python 3.14 and Node.js 24. Use `--full` for a fresh rebuild and all forks. A focused page check looks like `node --single-threaded tests/check_bindings.js --review-page=branch`.
- Include your commands, observations and anything still untested in the [pull request](.github/pull_request_template.md). Describe native browser results separately from the control tests.

See [reproduction](docs/reproduction.md) for details. The [verification workflow](.github/workflows/verify.yml) checks pull requests and pushes to main or master. Manual runs can choose the full checks or a Windows runner. The workflow has read access and no publication step.

## Prepare a local distribution

Use a clean Git checkout. Run `python tools/bundle.py --check` to compare the committed file set and bytes with the public inventory. The scan also flags common machine paths and credential patterns. Review the diff and commit history separately before sharing.

After `python tools/verify.py --full` passes, `python tools/bundle.py 23` builds the full project ZIP, an offline-only ZIP and `SHA256SUMS` under `.local/dist/023/`. Use a new number for a new distribution. Existing folders are preserved. Only the seven self-contained pages, a text guide and the license go into the offline ZIP. Bundling stays local.

## 中文说明

回放问题请注明页面、案例、分叉步、替代动作和第一个出错帧。实验差异请注明运行编号、地图、种子、原始方法、预算和命令。公开前请检查附件并去掉本机路径。

1. 从完整检出开始，保留 LF 换行。修改 [web](web/) 或 [lab](lab/) 里的源文件，先补充可复现的测试。
2. 改动共享页面后，依次执行 `python run.py demo`、`python run.py report` 和 `python tools/drift.py`。表格由 `python tools/tables.py --write` 生成。
3. 随附的十组记录与预设种子必须保持完整。新实验使用独立编号，保留退步与未达标结果。研究设计变化请先说明与[原方案](config/lock.json)的差别。
4. 用 Python 3.14 和 Node.js 24 运行 `python tools/verify.py`。加 `--full` 可独立重建并遍历所有分叉。详见[复现指南](docs/reproduction.zh-CN.md)。
5. 提交说明请列出命令、结果和未验证项，把浏览器实测与控件模拟分开。工作流仅读取仓库，无发布步骤。

反馈 023 的差异时，附上从零开始的块号和位置号、规则与预算，按[审计复算指南](docs/screen-reproduction.md)区分决定、真值和计时。用 `python tools/screen_tables.py --write` 和 `python tools/screen_omissions.py --write` 重建本轮表格和简介。

在干净的 Git 检出中运行 `python tools/bundle.py --check` 核对公开文件范围、提交字节和常见的个人路径、凭据格式。公开前还应单独检查提交历史。完整验证通过后可用 `python tools/bundle.py 23` 在 `.local/dist/023/` 生成完整包、七页离线体验包和校验表。已有目录不会被覆盖，命令不会创建标签或上传文件。
