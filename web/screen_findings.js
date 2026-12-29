/* Summary of the registered test and diagnostic comparisons. */
const AuditFindings = (Q,S,F,dom,review,api) => {
  "use strict";
  const {get,node,p,text,title,table,section,control} = dom;
  const {stats:u,costTest,pairTest} = review.report;
  const main=u.primary, controls=main.controls, intervals=u.intervals.additional_per100;
  const curve=AuditCurve(Q,dom,u,api);

  function words(view) {
    const {L,rule,...other}=F.words(view.lang);
    const fmt=(n,d=2)=> n==null ? "—" : n.toLocaleString("en-US",{maximumFractionDigits:d,minimumFractionDigits:d});
    const signed=(n,d=2)=>{
      if (n==null) return "—";
      if (n && !Number(n.toFixed(d))) return (n>0 ? "<+" : ">−")+fmt(10**(-d),d);
      return (n>0 ? "+" : "")+fmt(n,d);
    };
    const span=(ci,d=2)=>ci.valid ? "["+fmt(ci.low,d)+", "+fmt(ci.high,d)+"]" : "—";
    const group={
      same_stratum:L("同层随机期望","Within-stratum mean"),
      same_support:L("同层同标记期望","Matched stratum and flag mean"),
      uniform:L("全池均匀随机期望","Uniform expectation"),
      best_cheap:L("最强廉价规则","Best low-cost rule")
    };
    const name=k=>group[k] || rule(k);
    const percent=n=>n==null ? "—" : fmt(n)+"%";
    const signedCI=k=>signed(controls[k].additional_per100,3)+"  "+span(intervals[k],3);
    return {L,rule,name,fmt,signed,span,percent,signedCI,...other};
  }

  function headline(t) {
    const {L,fmt,signed,span,rule,percent,signedCI}=t;
    const overall=controls.uniform;
    const summary=node("div",null,"summary");
    const primary=node("div",null,"finding");
    const conclusion={
      higher:L("主规则比均匀随机多找到漏报。","The primary rule found more misses than uniform sampling."),
      lower:L("主规则比均匀随机少找到漏报。","The primary rule found fewer misses than uniform sampling."),
      inconclusive:L("区间包含零，尚不能分出高下。","The interval includes zero. No advantage is established."),
      no_targets:L("样本中没有目标。","No targets in this sample."),
      no_audits:L("本档没有审计名额。","No audit seats at this rate."),
      undefined:L("主区间没有定义。","The primary interval is undefined.")
    };
    primary.append(p(L("预登记主比较　/　10% 预算","REGISTERED TEST　/　10% BUDGET"),"kicker"),
      p(signed(overall.additional_per100),"number"),
      p(L("每百次审计多发现的漏报","Extra discoveries per 100 audits")),
      p(L("配对 95% 区间 ","Paired 95% interval ")+span(intervals.uniform),"bound"));
    const body=node("div");
    body.append(title(conclusion[u.decision]),p(L(
      fmt(main.audits,0)+" 次审计查到 "+main.hits+" / "+main.targets+" 处，覆盖 "+percent(main.coverage_percent)+
      "，剩余 "+main.missed+" 处。相同名额下均匀随机期望为 "+fmt(overall.hits)+" 处。",
      fmt(main.audits,0)+" audits found "+main.hits+" of "+main.targets+" targets, covering "+percent(main.coverage_percent)+
      " and leaving "+main.missed+". With the same seats, uniform sampling expects "+fmt(overall.hits)+".")));
    const winners=main.best_cheap_rules.map(rule).join(" / ");
    const better=intervals.best_cheap.valid && intervals.best_cheap.low>0;
    const weaker=intervals.best_cheap.valid && intervals.best_cheap.high<0;
    const message=better ? L("描述性区间在零以上。","The descriptive interval is above zero.")
      : weaker ? L("描述性区间在零以下。","The descriptive interval is below zero.")
      : L("没有明确的额外增益。","No clear additional gain.");
    body.append(p(L("与最强廉价规则（"+winners+"）相比，每百次差 "+signedCI("best_cheap")+"。"+message,
      "Compared with the best low-cost rule ("+winners+"), the difference per 100 is "+signedCI("best_cheap")+". "+message),"comparisonNote"));
    summary.append(primary,body);
    get("result").replaceChildren(summary);
  }

  function exportCurve() {
    const head=["nominal_percent","pool","audits","targets","found","missed","coverage_percent",
      "found_per100","uniform_expected","extra_per100","low95","high95","confirmatory"];
    const rows=Q.rates.map(rate=>{
      const z=u.curve[rate], ref=z.controls.uniform, ci=u.descriptive_intervals.budget[rate];
      return [rate,z.eligible,z.audits,z.targets,z.hits,z.missed,z.coverage_percent,z.yield_per100,
        ref.hits,ref.additional_per100,ci.low,ci.high,Number(rate===10)];
    });
    api.download("budgets",[head,...rows].map(row=>row.join(",")).join("\r\n")+"\r\n","csv");
  }

  function alternatives(t) {
    const {L,name,fmt,span,signed}=t;
    const methods=["weighted","uniform","random","history","within","same_stratum","possible","absolute",
      "split","weighted_flag","history_flag","within_possible","same_support","best_cheap"];
    const rows=methods.map(k=>{
      const primary=k==="weighted", m=primary ? main : controls[k];
      const observed=primary || Q.rules.includes(k) || k==="best_cheap";
      return [name(k),fmt(m.hits,observed ? 0 : 2),fmt(m.yield_per100),primary ? "—" : signed(m.additional_per100,3),
        primary ? "—" : span(intervals[k],3)];
    });
    const byRule=u.cutoff.rules;
    const replaced=review.report.replacements[10];
    const finite=Object.entries(review.report.lotteries).map(([k,v])=>[name(k),fmt(controls[k].hits),v.median,
      v.central_95.join(" … "),v.support.join(" … ")]);
    const ties=Object.entries(byRule).map(([k,a])=>[name(k),a.partial_tie_blocks,a.variable_hit_blocks,
      a.actual,fmt(a.expectation),a.minimum+" … "+a.maximum]);
    const details=section(L("如果边界重新抽签","Redrawing the cutoff ties"),
      p(L("固定高分名次，只在跨越入选线的同分组内重抽，逐块计算有限总体期望和可达范围。范围仅描述抽签能给出的极端值。",
        "Hold higher ranks fixed. Redraw only among ties split by the cutoff. The attainable range shows the extremes across draws.")),
      table(L("不同抽签的命中数","Discoveries under alternate tie draws"),
        [L("规则","Rule"),L("跨线块","Split ties"),L("命中可变块","Variable hits"),L("实抽","Actual"),
          L("重抽期望","Mean"),L("可达范围","Attainable")],ties));
    const out=get("alternatives");
    out.replaceChildren(title(L("同样名额，十种选择","Ten ways to spend the same seats")),
      p(L("主规则与同权重标记共同选了 "+replaced.retained+" 处，查到 "+replaced.common_hits+" 处目标。各自另选 "+
        replaced.changed+" 处。主规则独有名单查到 "+replaced.primary_only+" 处，标记独有名单查到 "+replaced.flag_only+" 处。",
        "The primary rule and same-weight flag share "+replaced.retained+" seats and "+replaced.common_hits+
        " targets. Each picks "+replaced.changed+" different seats. The primary-only picks find "+replaced.primary_only+
        " targets and the flag-only picks find "+replaced.flag_only+".")),
      p(L("下表固定在主预算。每百次差值按主规则减对照计算。全池随机的实际抽签只作复核。",
        "At the primary budget, subtract each comparator from the primary rule. The realized uniform draw is a check.")),
      table(L("10% 档　·　"+main.audits+" 次审计","10% budget　·　"+main.audits+" audits"),
        [L("规则或期望","Rule or expectation"),L("找到","Found"),L("每百次","Per 100"),L("差 / 百次","Gap / 100"),
          L("差的 95% 区间","95% interval for gap")],rows,1),
      p(L("512 个块整块配对重抽 20,000 次，每次重算命中数和名额的比。随机期望在各块按 K × 目标数 / 候选数求和。每次重抽都从预定五种廉价规则中重新取最强者。只有相对全池随机期望的一行作主判断。",
        "Resample 512 whole paired blocks 20,000 times, recomputing the ratio each time. The uniform reference sums K × targets / pool over blocks. Choose the best of the five prespecified low-cost rules anew in every draw. Only the uniform expectation row drives the primary inference."),"small"),
      section(L("随机抽查本身能波动多少？","How much can a random draw vary?"),
        table(L("固定候选和目标，重抽名单","Redraw seats with labels held fixed"),
          [L("规则","Rule"),L("均值","Mean"),L("中位数","Median"),L("中央 95%","Central 95%"),L("可达","Range")],finite),
        p(L("按每个分组无放回抽样的超几何分布精确卷积。这一行的随机性只来自抽签。主区间另按完整训练块重抽。",
          "Convolve the exact hypergeometric laws for draws without replacement. Only the draw varies here. The primary interval resamples whole training blocks."),"small")),
      details,control(L("导出主规则预算表 CSV","Save primary budgets · CSV"),"budgetCSV",exportCurve));
  }

  function strata(t) {
    const {L,fmt,signed,maps,percent}=t;
    const count=u.concentration, zones=u.zones, groups=zones.slices;
    const rows=u.strata.map((s,j)=>[maps[Math.floor(j/3)]+" · "+s.step,s.pool,s.possible,s.targets,s.selected,s.hits,
      s.missed,s.flag_hits,signed(s.terms_per100.total,3)]);
    const parts=["scene","support","ranking"].map(k=>u.strata.reduce((a,b)=>a+(b.terms_per100[k]||0),0));
    const lines=[
      [L("地图和时点","Map and clock"),L("同层随机期望 − 全池随机期望","Within stratum minus uniform")],
      [L("分歧标记","Split flag"),L("同层同标记期望 − 同层随机期望","Within stratum and flag minus within stratum")],
      [L("其余排序","Remaining ranking"),L("主规则 − 同层同标记期望","Primary minus matched stratum and flag")]
    ];
    const support=groups.no_split_possible;
    get("strata").replaceChildren(title(L("场景与个例各贡献多少？","Which gains come from the setting?")),
      table(L("每百次额外发现的来源","Extra discoveries per 100"),
        [L("来源","Source"),L("比较","Contrast"),L("贡献","Contribution")],
        lines.map((line,i)=>[...line,signed(parts[i],3)])),
      p(L("这三项相加回到主差值。第三项保留标记内排序和抽签的影响。要单看精细分数，另对照同权重的标记规则。",
        "The terms add to the main gap. The final term retains ranking and draw effects within flag groups. The same-weight flag control isolates the change in scoring.")),
      section(L("展开九层分配与集中度","Nine strata and concentration"),
        table(L("主预算按地图和时点分解","Primary seats by map and time"),
          [L("层","Stratum"),L("候选","Pool"),"p > 0",L("目标","Targets"),L("名额","Seats"),
            L("查到","Found"),L("漏掉","Missed"),L("加权标记查到","Flag × w found"),L("贡献 / 百次","Extra / 100")],rows),
        p(L("每层贡献都用全部 "+main.audits+" 个名额作分母。目标来自 "+count.target_seeds+" 颗种子、"+
          count.target_blocks+" 个块。目标最多的五块占 "+percent(count.largest_five_blocks_percent)+"。",
          "Each contribution uses all "+main.audits+" seats as denominator. Targets come from "+count.target_seeds+
          " seeds in "+count.target_blocks+" blocks. The top five blocks account for "+percent(count.largest_five_blocks_percent)+".")),
        p(L("逐一删去整块，主差值范围为 ","Dropping one block at a time gives a main gap range of ")+
          (count.leave_one_block_out_per100?.map(v=>fmt(v,3)).join(" … ") || "—"))),
      section(L("零分和零差的区别","Zero score versus zero gap"),
        p(L("单流差精确为零的候选中有 "+groups.zero_gap.targets+" 处目标。p = 0 的 "+support.pool+
          " 处无一发生动作分歧，另付费复查 "+zones.counts.sentinels+" 处。这个保证依赖原随机配对与 C1 均匀抽取。",
          "Exactly zero M-only gaps contain "+groups.zero_gap.targets+" targets. None of the "+support.pool+
          " positions with p = 0 split. Another "+zones.counts.sentinels+" were charged as separate checks. This guarantee needs the original coupling and uniform C1 replay.")),
        table(L("分组可能重叠，逐行读取","Read each group separately. Groups can overlap."),
          [L("条件","Condition"),L("候选","Pool"),L("真分歧","Splits"),L("目标","Targets"),L("查到","Found"),L("未选目标","Missed")],
          [["zero_gap","Fₘ = 0"],["nonzero_gap","Fₘ ≠ 0"],["no_split_possible","p = 0"],["possible","p > 0"],
            ["actual_split",L("实际分歧","Actual split")],["did_not_split",L("未分歧","No split")]]
            .map(([k,label])=>{ const b=groups[k]; return [label,b.pool,b.splits,b.targets,b.hits,b.omitted]; }))));
  }

  function render(view) {
    const t=words(view);
    headline(t);
    curve.render(view,t);
    alternatives(t);
    strata(t);
    AuditLedger(dom,{stats:u,costTest,pairTest},t);
  }

  function change(view) {
    curve.render(view,words(view));
  }

  return {render,change};
};
