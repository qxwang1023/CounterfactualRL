# 024 · 先看名额，再看名单

[English](#reading-the-queue-before-the-audit) · [研究登记](quota-protocol.md) · [手算例](quota-example.md) · [还原脚本](../tools/quota_sheet.py)

离线读者先看到各场景有几席，可以先猜哪些位置入选。第二步显示所有队列和精排所依据的动作分歧概率。最后才按需展开在线复核和全池普查的结果。隐藏面板只用于阅读，离线包里的真值可以查看源码取得。实验中的隔离要靠**生成顺序和独立程序**来保证。

## 能从名单追溯什么

1. 全部块的廉价分配封存后，精排程序才能运行。第二道封存记录每块的队列摘要、三档入选集合及 5% 付费位置的 M 边际摘要。此时没有付费 R 记录。
2. 再从这两道封存和冻结的开发表生成一个匿名输入。各块列出按共用签排列的 72 个场景号、非零单流差分子和出现过的不同菜单。菜单包含相对步、宽度、两张表的最佳动作掩码及已见的 M 动作。另给出场景签、同场景随机签与全池随机签。摘要仅用于查错。输入中没有训练编号、文件名、R 轨迹、随机数或结果列。
3. [浏览器计算](../web/quota_queue.js)先用小整数判断动作分歧是否可能，由场景号、标记、共用顺序、场景签和历史权重给出各席归属。之后用大整数复算兼容的随机数对数量，按精确分数在已定的单元内换人。不会用屏幕上取整的值或浮点概率破同分。全程进入排序的标识只有匿名位置。旧权重和兼容数算法与 [023 读者](../web/screen_queue.js) 共用。
4. [Node 校验](../tests/check_quota_queue.js)逐块比对分配和精排摘要，覆盖 13 条完整队列、各自三个前缀及所有非零精确分数，并对三种时点的 3,195 个单菜单组合交叉检查标记。全部相符才登记 `config/quota-reader-lock.json`。登记工具拒绝在已有 R 或普查产物后补写。正式采集还要求本地 Git 中有对应的队列和读者登记。随后才进行 5% 付费复核，再封存付费结果，最后普查。2% 和 10% 的名单只供普查后对照。
5. 生成离线页时重新核对首屏输入的规范 JSON 摘要。更换真值不能改变第一、二步。下面两条命令分别由 Python 重建初始输入、由 Node 重算页面实际携带的输入。命令仅需公开文件。登记时才用 `--create`。

```text
python tools/quota_sheet.py --node
node --single-threaded tests/check_quota_queue.js
```

公开材料足以验证阶段的依赖关系、名单内容和提交顺序。单凭摘要不能证明私有机器上从未执行过其他程序，浏览器显示也不构成安全隔离。原始支付证据的本地核对见[复算方法](quota-reconstruction.md)。

## Reading the queue before the audit

First inspect the seats per scene, then the selected positions and the exact action-disagreement scores. Open the audits and census only when ready. The reveal is a reading aid. Anyone with the offline file can inspect the embedded outcomes. The experimental separation comes from the order of collection and the isolated workers.

1. The complete low-cost allocation precedes the ranking step. The second checkpoint commits every queue, all three prefixes, and the M marginals for the 5% purchases. It precedes the paid R branches.
2. The [reader generator](../tools/quota_sheet.py) uses these two checkpoints and frozen historical coefficients. Within each block the common ticket orders the 72 scene codes, sparse single-stream gap numerators and changed menus. A menu records lag, width, two greedy masks and the observed M action. The input includes the scene, within-scene and uniform tickets, plus verification digests. It omits training IDs, paths, R trajectories, random draws and outcome columns.
3. The [browser code](../web/quota_queue.js) detects possible disagreement with small integers. It assigns cells using only scene, flag, ticket order and fixed coefficients. It then counts compatible draws with big integers and refines the prespecified queues in place within each locked cell. Rounded display values never break ties. The 023 count routine and historical weights come from the [previous reader](../web/screen_queue.js).
4. Before the first R purchase, the [Node check](../tests/check_quota_queue.js) reconstructs both decision digests per block, all nonzero exact scores, all 13 orders and their three prefixes. It checks the support test against 3,195 one-menu combinations across the three clocks. Only then is `config/quota-reader-lock.json` issued. Its creator refuses late issuance. The collection procedure requires a local commit of the queues and reader digest before paid audits. The census follows the paid checkpoint. Only the 5% selections incur separate purchases.
5. The page build matches the canonical input against that digest again. The two commands above check the public evidence and the actual embedded packet respectively. The first command also works without `--node` for a Python-only check. The registration command uses `--create` once.

The public files support checks on dependencies, decisions and Git order. Hashes alone cannot rule out unrelated computation on a private machine. See [reconstruction](quota-reconstruction.md) for the local checks on the paid records.
