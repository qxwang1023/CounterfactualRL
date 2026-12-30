# 024 · 用 Git 核对先后顺序

[English](#checking-order-in-git) · [输入屏蔽](quota-masking.md) · [数值复算](quota-reconstruction.md)

完整克隆可以核实每项证据第一次出现的提交、依赖关系和此后是否曾经改写。例如，只检查到队列阶段时，检查程序无需打开付费结果。以下命令不联网，不改动工作目录，检查当前 `HEAD` 中的内容。

```text
python -I -S tools/check_quota_history.py --through ready
python -I -S tools/check_quota_history.py --through queues
python -I -S tools/check_quota_history.py
```

检查以 023 的 `acd1d2de8f2d` 为起点。先按已登记的源码版本校验输入文件的 SHA-256，再逐个检查后代提交中的 Git 文件对象。即使后来改回原样，中途改写或移除也会被检测。两条独立分支各自首次出现同一份封存不能确立先后关系。

|终点|额外核对内容|
|---|---|
|`ready`|计时版本、设计版本、样本登记、通过工程测试的版本和实现登记|
|`seats`|按场景及标记冻结的名额|
|`queues`|完整队列和选中集合、读者初始输入摘要|
|`paid`|逐规则实付，须严格晚于队列与读者输入|
|`outcomes`|在线普查与计时投影，须严格晚于实付|
|`published`|结果、费用、极端遗漏和两项辅助诊断|

默认检查到 `published`。`introduced` 列出证据第一次进入历史的完整提交号，`fingerprints` 给出记录内的摘要。提交祖先关系可核实版本先后。提交日期由提交者设置，无法单凭它推断私有执行时间。ZIP 和浅克隆缺少历史，仍能用[数值复算](quota-reconstruction.md)核对随附的证据。

## Checking order in Git

Use the commands above in a full clone. The check reads committed objects at the current `HEAD` without fetching, modifying the working directory or opening private runs. Stopping at `queues` needs no paid or census results.

Start at the 023 baseline `acd1d2de8f2d`. Verify SHA-256 for the files at each registered source revision and check their Git object identities throughout the descendant commits. Deleting or changing a file and later restoring it will fail this check. Unrelated introductions on separate branches cannot establish order.

The stages are the implementation and cohort commitments (`ready`), allocation (`seats`), queues and initial reader packet (`queues`), paid receipts (`paid`), census and cost projections (`outcomes`), then results, timing, examples and supplementary checks (`published`, the default). Paid receipts must follow both queue commitments. The census must follow paid receipts.

`introduced` reports the full revision of each first appearance and `fingerprints` gives the corresponding content digest. Ancestry checks the sequence of commits. Authors can choose commit dates, so these dates cannot independently establish when computations took place. ZIP archives and shallow clones lack the requisite history. The [numerical checks](quota-reconstruction.md) still work from the published files.
