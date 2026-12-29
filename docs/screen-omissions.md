# 三条队列漏掉了哪些真例？ · Which targets did the queues miss?

[研究结果 / Findings](screen-results.md) · [全部对照 / All controls](screen-tables.md) · [复算 / Reproduce](screen-reproduction.md)

这是看过主结果后的描述性追查。用同一份封存名单，逐块比较三条原有规则。A 是主排序，B 把分歧概率换成有无分歧的标记，C 用该标记乘以旧样本同地图、同一时点的漏报率。主比较仍是 A 对同块均匀随机的精确期望。

This descriptive review follows the primary analysis. A uses the weighted split probability, B the same weights times the split flag, and C the historical target rate by map and step times that flag. All three orders were sealed before online auditing. Only A versus the exact uniform expectation is primary.

## 10% 档的遗漏 · Omissions at the 10% budget

列出至少一条队列漏掉的全部真例，按块号和位置号排序。粗体名次超出本块名额 K。h 是首次动作分歧步，Fₘ 和 D 的单位是百分点。下载项目后在本地打开位置链接，先看 A 的排队决定，再揭示该处的在线差。

Every target missed by at least one queue, in block and slot order. Bold ranks exceed K. The first action difference occurs at h. Both gaps use percentage points. Open the links from a local copy for a blind view of A, then reveal the online outcome.

|块与位置 · Block and slot|Map|t|K|A|B|C|h|Fₘ|D|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|[30/40](../report/screen.html#b=30&rule=weighted&k=10&s=40&lang=zh) · [EN](../report/screen.html#b=30&rule=weighted&k=10&s=40&lang=en)|medium|3000|7|**8**|7|7|2|0|−11.329|
|[39/4](../report/screen.html#b=39&rule=weighted&k=10&s=4&lang=zh) · [EN](../report/screen.html#b=39&rule=weighted&k=10&s=4&lang=en)|medium|3000|7|**10**|**8**|**8**|52|0|−21.439|
|[103/67](../report/screen.html#b=103&rule=weighted&k=10&s=67&lang=zh) · [EN](../report/screen.html#b=103&rule=weighted&k=10&s=67&lang=en)|medium|3000|7|**8**|7|7|116|0|+52.239|
|[169/39](../report/screen.html#b=169&rule=weighted&k=10&s=39&lang=zh) · [EN](../report/screen.html#b=169&rule=weighted&k=10&s=39&lang=en)|medium|1500|7|**10**|**12**|**45**|42|0|+5.896|
|[171/13](../report/screen.html#b=171&rule=weighted&k=10&s=13&lang=zh) · [EN](../report/screen.html#b=171&rule=weighted&k=10&s=13&lang=en)|medium|3000|7|6|**8**|**8**|111|0|+27.034|
|[180/13](../report/screen.html#b=180&rule=weighted&k=10&s=13&lang=zh) · [EN](../report/screen.html#b=180&rule=weighted&k=10&s=13&lang=en)|medium|3000|7|6|**8**|**8**|87|0|+9.522|
|[201/30](../report/screen.html#b=201&rule=weighted&k=10&s=30&lang=zh) · [EN](../report/screen.html#b=201&rule=weighted&k=10&s=30&lang=en)|medium|1500|7|**12**|**13**|**52**|60|0|−6.454|
|[206/22](../report/screen.html#b=206&rule=weighted&k=10&s=22&lang=zh) · [EN](../report/screen.html#b=206&rule=weighted&k=10&s=22&lang=en)|medium|3000|7|**8**|7|7|45|0|+28.841|
|[263/31](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=zh) · [EN](../report/screen.html#b=263&rule=weighted&k=10&s=31&lang=en)|medium|3000|7|**9**|**9**|**9**|69|0|+86.936|
|[288/40](../report/screen.html#b=288&rule=weighted&k=10&s=40&lang=zh) · [EN](../report/screen.html#b=288&rule=weighted&k=10&s=40&lang=en)|medium|3000|7|**9**|**8**|**8**|82|0|−36.958|
|[308/67](../report/screen.html#b=308&rule=weighted&k=10&s=67&lang=zh) · [EN](../report/screen.html#b=308&rule=weighted&k=10&s=67&lang=en)|medium|3000|7|7|**8**|**8**|90|0|+14.231|
|[363/36](../report/screen.html#b=363&rule=weighted&k=10&s=36&lang=zh) · [EN](../report/screen.html#b=363&rule=weighted&k=10&s=36&lang=en)|short|1500|7|4|**9**|6|37|0|+89.607|
|[363/50](../report/screen.html#b=363&rule=weighted&k=10&s=50&lang=zh) · [EN](../report/screen.html#b=363&rule=weighted&k=10&s=50&lang=en)|medium|4500|7|1|3|**9**|39|0|+41.599|
|[415/4](../report/screen.html#b=415&rule=weighted&k=10&s=4&lang=zh) · [EN](../report/screen.html#b=415&rule=weighted&k=10&s=4&lang=en)|medium|3000|7|**10**|**9**|**9**|40|0|+73.826|
|[415/58](../report/screen.html#b=415&rule=weighted&k=10&s=58&lang=zh) · [EN](../report/screen.html#b=415&rule=weighted&k=10&s=58&lang=en)|medium|3000|7|**9**|**10**|**10**|74|0|+31.462|
|[426/40](../report/screen.html#b=426&rule=weighted&k=10&s=40&lang=zh) · [EN](../report/screen.html#b=426&rule=weighted&k=10&s=40&lang=en)|medium|3000|7|**8**|**8**|**8**|1|0|+28.210|
|[497/31](../report/screen.html#b=497&rule=weighted&k=10&s=31&lang=zh) · [EN](../report/screen.html#b=497&rule=weighted&k=10&s=31&lang=en)|medium|3000|7|**8**|7|7|35|−0.002|+30.264|
|[499/12](../report/screen.html#b=499&rule=weighted&k=10&s=12&lang=zh) · [EN](../report/screen.html#b=499&rule=weighted&k=10&s=12&lang=en)|medium|1500|7|**8**|**10**|**55**|114|0|−7.031|
|[508/4](../report/screen.html#b=508&rule=weighted&k=10&s=4&lang=zh) · [EN](../report/screen.html#b=508&rule=weighted&k=10&s=4&lang=en)|medium|3000|7|**10**|**10**|**10**|5|0|−7.415|
|[508/18](../report/screen.html#b=508&rule=weighted&k=10&s=18&lang=zh) · [EN](../report/screen.html#b=508&rule=weighted&k=10&s=18&lang=en)|short|1500|7|**8**|5|1|101|0|−82.962|
|[508/45](../report/screen.html#b=508&rule=weighted&k=10&s=45&lang=zh) · [EN](../report/screen.html#b=508&rule=weighted&k=10&s=45&lang=en)|short|1500|7|**9**|7|3|99|0|+37.561|
|[508/63](../report/screen.html#b=508&rule=weighted&k=10&s=63&lang=zh) · [EN](../report/screen.html#b=508&rule=weighted&k=10&s=63&lang=en)|short|1500|7|7|**8**|4|118|0|−95.772|

## 旧样本的空白 · Strata with no historical hits

按旧样本是否出现过目标分组。后三列均为在本次新样本的 10% 档命中的数量。

Partition the new targets by the old target rate of their stratum. The last three columns count discoveries at the registered 10% budget.

|旧漏报率 · Old rate|目标 · Targets|A|B|C|
|---|---:|---:|---:|---:|
|0|3|0|0|0|
|> 0|403|390|391|392|

## 交换了多少名额 · Where the choices differ

换位列是每条队列各自独有的名额。随后四列把真例分成共同查到、仅 A 查到、仅对照查到、共同遗漏。胜负按整块命中数计，平局不计。只有 10% 档另跑过入选分支。

Exchanged seats count one side of a swap. The next four columns partition all targets. Wins and losses count blocks where A found more or fewer targets, excluding ties. Only the 10% selections were audited separately.

|预算 · Rate|对照 · Control|K total|Exchanged|Both|A only|Control only|Neither|Wins|Losses|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|0%|weighted_flag|0|0|0|0|0|406|0|0|
|0%|history_flag|0|0|0|0|0|406|0|0|
|2%|weighted_flag|512|191|53|40|21|292|36|17|
|2%|history_flag|512|417|19|74|75|238|64|65|
|5%|weighted_flag|1536|227|203|47|28|128|35|16|
|5%|history_flag|1536|495|186|64|63|93|51|50|
|10%|weighted_flag|3573|158|385|5|6|10|4|5|
|10%|history_flag|3573|1032|386|4|6|10|4|5|
|15%|weighted_flag|5120|118|404|1|0|1|1|0|
|15%|history_flag|5120|1991|403|2|0|1|2|0|
|20%|weighted_flag|7157|31|406|0|0|0|0|0|
|20%|history_flag|7157|2484|403|3|0|0|3|0|
|25%|weighted_flag|9019|10|406|0|0|0|0|0|
|25%|history_flag|9019|2439|403|3|0|0|3|0|
|50%|weighted_flag|18224|0|406|0|0|0|0|0|
|50%|history_flag|18224|1636|403|3|0|0|3|0|
|100%|weighted_flag|36608|0|406|0|0|0|0|0|
|100%|history_flag|36608|0|406|0|0|0|0|0|

A = `weighted` · B = `weighted_flag` · C = `history_flag`

核对本页 · Verify this page with `python tools/screen_omissions.py`.
