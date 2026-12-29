/* Different accounting units and sensitivity checks stay outside the main comparison. */
const AuditLedger = (dom,report,t) => {
  "use strict";
  const {stats,costTest:price,pairTest:pair}=report;
  const {get,title,p,section,table,text} = dom;
  const {L,fmt,name,signed,span} = t;
  const c=stats.costs, paid=c.paid;
  const parts=[
    [L("生成 M 训练记录","Factual training"),c.factual],
    [L("提取连续 M 经验","Project the M records"),c.projection],
    [L("M 带双表重放总计","M replay of both tables"),c.replay_inclusive],
    [L("　其中 MM 更新与冻结","　MM updates and scoring"),c.mm],
    [L("　其中 RM 更新与冻结","　RM updates and scoring"),c.rm],
    [L("　其中动作列表","　Action menus"),c.menu_extraction],
    [L("全套规则进程","All queue processes"),c.queue_inclusive],
    [L("　其中 p 与加权排序","　p and weighted sort"),c.weighted_count_and_order],
    [L("　其中标记与加权排序","　Flag and weighted sort"),c.support_and_order],
    [L("恢复抽查用 M 快照","Recreate audit snapshots"),c.audit_fact_rebuild],
    [L("主规则 R 抽查","Primary R audits"),paid.weighted.seconds],
    [L("在线四格普查","Four-cell census"),c.census_inclusive],
    [L("原训练器冷复算","Original cold replay"),c.cold_original],
    [L("独立数组冷复算","Independent array replay"),c.cold_flat]
  ];
  const bills=Object.entries(paid).map(([k,a])=>[k==="sentinel" ? L("零分抽查","Zero-p check") : name(k),
    a.n,fmt(a.seconds),fmt(a.milliseconds_each,3)]);
  const scenarios=["weighted","all_queues","weighted_flag"].map((k,i)=>{
    const r=price.scenarios[k];
    const labels=[L("随机 · 分项价","Uniform · components"),L("随机 · 全进程价","Uniform · full process"),
      L("加权标记 · 分项差","Flag × w · component gap")];
    return [labels[i],fmt(r.extra_seconds ?? r.net_seconds,3),r.extra_slots,fmt(r.expected_hits ?? r.hits),signed(r.surplus_hits)];
  });
  get("bills").replaceChildren(p(L(
    "已有 M 时，所有规则都需先算候选池。提取动作列表用时 "+fmt(c.menu_extraction)+" 秒，主规则计数和排序用时 "+
    fmt(c.weighted_count_and_order,3)+" 秒。"+paid.weighted.n+" 次主抽查用时 "+fmt(paid.weighted.seconds)+" 秒。",
    "Given M, all rules first need the candidate pool. Extracting action menus took "+fmt(c.menu_extraction)+
    " s and counting and sorting for the primary rule took "+fmt(c.weighted_count_and_order,3)+" s. Its "+paid.weighted.n+
    " audits took "+fmt(paid.weighted.seconds)+" s.")),
    section(L("分项计时和各规则实付","Component clocks and separately paid continuations"),
      table(L("本机墙钟秒数","Wall seconds on this machine"),[L("任务","Step"),L("秒","Seconds")],
        parts.map(([k,n])=>[k,fmt(n,3)])),
      p(L("缩进行已计入上一项。恢复快照由各方法共用。全进程包含十套排序、进程启动和通信。各项不可直接相加。",
        "Indented clocks are nested. Snapshot reconstruction is shared. The full queue process includes ten rules, startup and communication. The rows overlap."),"small"),
      table(L("每个名额单独运行 128 步","One separate 128-step run per seat"),
        [L("规则","Rule"),L("次数","Branches"),L("秒","Seconds"),L("毫秒 / 次","ms each")],bills)),
    section(L("把节省的筛查时间换成额外名额","Converting screening time into extra seats"),
      p(L("假设额外分支一律按均匀随机对照的实测均价 "+fmt(price.common_ms,3)+
        " 毫秒计。给随机对照增加名额时，从合并的剩余候选中无放回抽取。要在期望上追平主规则，需要再抽 "+
        (price.uniform_extra_to_match ?? "—")+" 处。",
        "Price each extra branch at the observed uniform mean of "+fmt(price.common_ms,3)+
        " ms. Draw extra uniform seats without replacement from the pooled remainder. Matching the primary count in expectation takes "+
        (price.uniform_extra_to_match ?? "—")+" extra seats.")),
      table(L("固定用时的假设情景","Hypothetical time allowances"),
        [L("对照与节省来源","Comparator and saving"),L("时间差 / 秒","Saved s"),L("加抽","Extra"),
          L("对照命中","Control hits"),L("主规则多查到","Primary surplus")],scenarios),
      p(L("随机对照可省动作列表及相应排序费。全进程价把十种方法的进程开销全记给主规则。加权标记只省两种计数和排序的差价，按块轮流追加。以上按普查计分，未另跑追加名额。",
        "Uniform saves the menus and queue cost. Full-process pricing assigns all ten methods’ overhead to the primary rule. Flag × w saves only the component difference and extends block prefixes in round-robin order. The census scores these hypothetical seats."),"small")));

  const labels={"16":"h = 16","64":"h = 64","128":"h = 128","256":"h = 256","512":"h = 512",
    reverse:L("反转不同列表","Reverse unequal lists"),
    independent:L("独立 R","Independent R"),placebo:L("独立 M 对照","Independent M placebo")};
  const keys=["16","64","128","256","512","reverse","independent","placebo"];
  const tests=keys.map(k=>{
    const row=stats.diagnostics[k];
    return [labels[k],row.eligible,row.audits,row.targets,row.hits,signed(row.controls.uniform.additional_per100),
      span(stats.descriptive_intervals.diagnostic[k])];
  });
  const diff=stats.changes;
  const shifts=Object.keys(diff).map(k=>{
    const row=diff[k];
    return [labels[k],row.shared,row.lost,row.new,row.native_zero_targets,row.native_queue_hits,row.reranked_hits];
  });
  get("sensitivity").replaceChildren(title(L("换时距或换配对会怎样？","Changing the horizon or coupling")),
    p(L("诊断只用事先选定的 64 个块。每个时距都用相应长度的 M 记录重新排队。比较随机配对时固定时距为 128 步。",
      "Use the 64 prespecified diagnostic blocks. Rerank from M at each horizon. Coupling comparisons keep the horizon at 128 steps.")),
    table(L("10% 档的嵌套诊断","Nested checks at the 10% budget"),
      [L("设置","Setting"),L("候选","Pool"),L("名额","Seats"),L("目标","Targets"),L("查到","Found"),
        L("增量 / 百次","Extra / 100"),L("95% 区间","95% interval")],tests,2),
    p(L("独立 R 更换未来随机流。独立 M 对照保持首笔写入不变，只换未来随机流。二者都用原名单。此时零分保证不再适用。",
      "Independent R replaces future random streams. The M placebo changes future streams with the first write held fixed. Both reuse the native list. The zero-score guarantee need not hold.")),
    section(L("同一位置还是不是目标？","Which target identities persist?"),
      table(L("相对 64 块原配对","Against the native pairing in 64 blocks"),
        [L("配对","Pairing"),L("仍是","Kept"),L("失去","Lost"),L("新增","New"),L("原零分中","From p = 0"),
          L("原名单命中","Native list hits"),L("该设置命中","Setting hits")],shifts),
      p(L("原登记只说明首次动作分歧前的反转计数。既有实现还会在分歧后反转不同的探索和模拟列表。正式采集前另登记了只反转利用列表的读法。",
        "The original count describes reversal before the first split. The inherited implementation also reverses unequal exploration and proposal lists after divergence. A second reading, reversing exploitation alone, was registered before collection.")),
      p(L("两种反转共用同一名单，首次分歧时点逐处相同。分歧后有 "+pair.counts.different_in_pool+
        " 处候选的 D 改变，命中数从 "+pair.reverse.hits+" 变为 "+pair.greedy_only.hits+"。",
        "The two reversal readings have identical queues and first split times. Later differences change D at "+
        pair.counts.different_in_pool+" candidates. Discoveries change from "+pair.reverse.hits+" to "+pair.greedy_only.hits+"."))),
    p(L("研究范围限于 keys/1 的三张地图、C1 和已付费写入。区间按训练块反映抽样变化。额外时距、重抽或交叉回放都没有增加独立训练种子。本实验不能估计另买一次模拟的价值。",
      "Scope is limited to three keys/1 maps, C1 and a paid write. Intervals reflect sampling across blocks. More horizons, redraws and crossed replays add no independent training seeds. This experiment cannot price another simulation."),"limits"));

  get("checks").replaceChildren(section(L("来源与断网复算","Evidence and offline checks"),
    p(L("本页揭示时重新检查了 512 个块、十套队列和九档预算的计数。完整区间和复算程序随项目源码提供。",
      "Reveal rechecked the counts for 512 blocks, ten queues and nine budgets. The source distribution contains the interval and reconstruction code.")),
    text(L("在线普查摘要","Outcome digest"),stats.inputs.outcomes),
    text(L("计时账单摘要","Cost digest"),stats.inputs.costs),
    text(L("只需公开证据，独立核对主比较","Public evidence, independent arithmetic"),
      "python -I -S -B tools/check_screen_math.py"),
    text(L("重算各预算与时距的区间","Recompute budget and horizon intervals"),"python tools/screen_results.py --full"),
    text(L("从训练开始重建一块","Replay one block from training"),"python tools/screen_evidence.py --replay 0"),
    p(L("原始批次与逐项耗时只保留在实验机上。重新运行可检查科学结果，不能复原原机的时间。",
      "Raw batches and individual clocks stay on the study machine. Replay checks scientific results. Timings vary across runs."))));
};
