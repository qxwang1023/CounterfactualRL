/* Read the outcome panel after the decision checks. No choice or estimator is fitted here. */
const QuotaSummary = (Q,S) => {
  "use strict";
  const five=after=>after.stats.panels[5];
  const labels=f=>{
    const {t}=f;
    return {
      compare:t("名额与精排","Allocation & order"),
      methods:t("13 条规则","13 methods"),
      room:t("可换人空间","Room to reorder"),
      time:t("实际成本","Measured cost"),
      stress:t("稳健性","Sensitivity")
    };
  };
  function overview(after,f) {
    const {t,n,number,percent,signed,interval,stat}=f;
    const b=five(after), x=after.stats.bootstrap.estimates.primary;
    const a=b.rules.history_flag, c=b.rules.quota_p, cheap=b.rules.quota_flag;
    const count=b.comparisons.primary, sample=after.stats.cohort;
    const message={
      positive:t("新分配加精排有正向优势","The combined rule found more targets"),
      negative:t("原规则的命中表现更好","The historical rule found more targets"),
      inconclusive:t("现有证据未能区分两条规则","The evidence is inconclusive"),
      undefined:t("数据不足以判定方向","Direction undefined")
    }[x.direction];
    const note=x.direction==="inconclusive"?t("区间包含零，不能据此认定两者等效。",
      "The interval includes zero. Equivalence is unproven."):
      t("主优势要求配对区间下界严格大于零。","Superiority requires a paired lower bound strictly above zero.");
    const matched=cheap.hits>=c.hits?t(
        `同用新分配，廉价抽签命中 ${n(cheap.hits)} 例，${cheap.hits===c.hits?"与精排实测相同":"超过精排"}。`,
        `Under the new allocation, tickets alone found ${n(cheap.hits)} targets, ${cheap.hits===c.hits?"matching":"exceeding"} the observed exact count.`):
      t(`新分配下，精排比同组抽签净多 ${n(c.hits-cheap.hits)} 例。精排贡献另看固定名额的配对区间。`,
        `Under new quotas, exact ranking found ${n(c.hits-cheap.hits)} more. See the fixed-quota interval for this contrast.`);
    return `<article class="result">
      <div class="resultStat"><span>${t("5% 主比较 · 每百次净增","5% PRIMARY · NET PER 100 AUDITS")}</span>
        <strong>${signed(x.per_100)}</strong><b>95% ${t("配对区间","paired interval")} ${interval(x.ci95)}</b></div>
      <div class="resultText"><h2>${message}</h2>
        <p>${t(`新分配加精排命中 ${n(c.hits)} 例，原名额抽签命中 ${n(a.hits)} 例。各复核 ${n(b.seats)} 次。`,
        `New quotas with exact ranking found ${n(c.hits)} targets. Old quotas with tickets found ${n(a.hits)}. Each used ${n(b.seats)} audits.`)} ${note}</p>
        <p>${matched}</p></div>
      <div class="stats">
        ${stat(t("候选 / 真例","Eligible / targets"),n(sample.eligible)+" / "+n(sample.targets),
          t(`${n(sample.zero_target_blocks)} 块没有真例`,`${n(sample.zero_target_blocks)} blocks with no targets`))}
        ${stat(t("增获 / 丢失","Gained / lost"),n(count.gained)+" / "+n(count.lost),
          t("净命中 ","Net ")+signed(count.net,0))}
        ${stat(t("原召回 → 新召回","Recall, old → new"),percent(a.recall_pct)+" → "+percent(c.recall_pct),
          t("双方都漏了 ","Missed by both ")+n(count.both_missed))}
        ${stat(t("实际抽查比例","Realized budget"),percent(b.actual_pct,2),t("各块向下取整","Floored per block"))}
      </div>
      <p class="caption">${t(`本栏固定使用 ${n(sample.seeds)} 颗新种子的 5% 全样本。下方换块或切换预算只改变局部视图。`,
        `This panel always shows 5% across ${n(sample.seeds)} new seeds. Changing the block or rate below affects only the local view.`)}</p>
    </article>`;
  }
  function tabs(f,key) {
    return Object.entries(labels(f)).map(([id,text])=>`<button type="button" data-tab="${id}"
      aria-pressed="${id===key}" aria-controls="analysis">${text}</button>`).join("");
  }
  function effects(after,f) {
    const {n,t,signed,sign,interval,direction}=f;
    const b=after.stats.bootstrap;
    const names={
      primary:t("组合策略 − 原规则","Combined − historical"),
      allocation_at_lottery:t("改分配 · 同为抽签","Allocation · tickets"),
      allocation_at_p:t("改分配 · 同为精排","Allocation · exact"),
      ordering_at_old:t("改精排 · 原名额","Exact · old seats"),
      ordering_at_new:t("改精排 · 新名额","Exact · new seats"),
      interaction:t("交互 · 新旧精排增益差","Interaction · change in ordering gain")
    };
    const xs=Object.values(b.estimates).flatMap(x=>x.ci95.limits||[0]);
    const limit=Math.max(1,Math.ceil(Math.max(...xs.map(Math.abs))*1.15));
    const position=x=>50+50*x/limit;
    const bar=x=>{
      if (!x.ci95.limits) return "";
      const [a,b]=x.ci95.limits;
      return `<i class="ci" style="left:${position(a)}%;width:${position(b)-position(a)}%"></i>
        <i class="estimate" style="left:${position(x.per_100)}%"></i>`;
    };
    const rows=Object.entries(names).map(([key,name])=>{
      const x=b.estimates[key];
      return `<div class="estimateRow">
        <div>${name}<small>${direction(x.direction)}</small></div>
        <div class="whisker" aria-hidden="true">${bar(x)}</div>
        <div>${sign(x.per_100,2)} <small>${interval(x.ci95)}</small></div>
      </div>`;
    }).join("");
    return `<h3>${t("每百次复核的净命中变化","Net change per 100 audits")}</h3>
      <div class="forest">${rows}
        <div class="axis"><span>−${limit}</span><span>0</span><span>+${limit}</span></div></div>
      <p class="caption">${t(`点为实测差，横线为 95% 配对区间。本机已复算 ${n(b.draws)} 次整块重抽和全部 11 个区间，每次重算净命中和总席数。首行是唯一主比较。`,
        `Dots show differences. Lines show 95% paired intervals. Your device checked all 11 intervals from ${n(b.draws)} whole-block resamples, recomputing hits and seats each time. Only the top row is primary.`)}</p>`;
  }
  function compare(after,f) {
    const {t,n,rule,sign,signed,interval,direction,number,table,detail,note,real,percent}=f;
    const b=five(after), ties=after.ties[5], estimates=after.stats.bootstrap.estimates;
    const report=[
      ["allocation_at_lottery",t("换名额，抽签","Change seats, tickets")],
      ["allocation_at_p",t("换名额，精排","Change seats, exact")],
      ["ordering_at_old",t("精排，原名额","Exact, old quota")],
      ["ordering_at_new",t("精排，新名额","Exact, new quota")],
      ["interaction",t("交互","Interaction")]];
    const second=table([t("次要比较","Secondary"),t("净命中","Net hits"),t("99% 区间","99% interval"),t("方向","Direction")],
      report.map(([k,label])=>{
        const x=estimates[k];return [label,sign(x.net),interval(x.ci99),direction(x.direction99)];
      }));
    const observed=S.four.map(name=>{
      const row=b.rules[name];
      return [rule(name),n(row.hits),percent(row.recall_pct),number(row.per_100),number(real(ties.rules[name].expected),2)];
    });
    const hits=table([t("5% 等名额","5% matched seats"),t("命中","Found"),t("召回","Recall"),
      t("每百次","Per 100"),t("边界期望命中","Expected hits at ties")],observed);
    const path=(name,row)=>[name,...["allocation","ordering","interaction","total"].map(k=>sign(real(row[k]),2))];
    const explanation=table([t("命中数","Hits"),t("分配","Allocation"),t("精排","Ordering"),
        t("交互","Interaction"),t("合计","Total")],
      [path(t("实测","Observed"),ties.paths_observed),path(t("重抽同分签","New shared tickets"),ties.paths_expected)]);
    const readings=["ordering_at_old","ordering_at_new"].map((key,index)=>{
      const label=index?t("新名额","New seats"):t("原名额","Old seats");
      const x=estimates[key];
      return `<li><b>${label}</b> · ${x.direction==="positive"?t("在此名额下支持精排增益。","Evidence for exact ordering at these quotas."):
        x.direction==="negative"?t("在此名额下，抽签的区间表现占优。","The interval favors the ticket at these quotas."):
        x.direction==="inconclusive"?t("未能分辨精排增益，不能判定等效。","No clear ordering gain. Equivalence is unproven."):
        t("没有可用的估计。","No estimate available.")} ${t("每百次","Per 100")} ${signed(x.per_100)}${t("。",".")}</li>`;
    }).join("");
    return `<div class="forestSplit"><div>${effects(after,f)}</div>
        <div><h3>${t("固定另一项再比较","Hold the other factor fixed")}</h3>
        ${hits}<ul>${readings}</ul></div></div>
      ${detail(t("两条路径和交互项","Both routes and the interaction"),
        explanation+note(t("两条路径分别先换分配或先换排序。各贡献是两条路径上对应增量的平均数，相加等于合计。交互单列，表示换分配后精排的增益改变了多少。旧全局同分若重抽也会改变部分名额。","Each contribution averages the two routes through the table. Allocation plus ordering gives the total. Interaction measures how the ordering gain changes with allocation. Reshuffling global historical ties may also move seats.")))}
      ${detail(t("五项次要比较的 99% 区间","99% intervals for the five secondary contrasts"),
        second+note(t("99% 区间只用于检查多重比较敏感性。主比较仍按 95% 下端严格大于 0 判定。","The 99% intervals check multiplicity sensitivity. The primary rule still requires the lower 95% endpoint to exceed zero.")))}`;
  }
  function methods(after,f) {
    const {t,n,rule,badge,table,number,percent,sign,real,note,detail}=f;
    const b=five(after), raw=b.rules.history_flag.hits;
    const lineup=[...S.four,"updated_flag","smooth_flag","updated_p","smooth_p","weighted_flag",
      "weighted","history_scene_p","within","random"];
    const panels=after.stats.panels;
    const results=table([t("规则 / 代号","Rule / code"),t("2% 命中","2% hits"),t("5% 命中","5% hits"),
      t("10% 命中","10% hits"),t("5% 净增","5% Δ"),t("5% 召回","5% recall"),t("5% 每百次","5% per 100"),
      t("5% 同分期望","5% tie mean")],lineup.map(key=>{
        const row=b.rules[key];
        return [rule(key)+badge(key),n(panels[2].rules[key].hits),`<b>${n(row.hits)}</b>`,n(panels[10].rules[key].hits),
          sign(row.hits-raw),percent(row.recall_pct),number(row.per_100),number(real(after.ties[5].rules[key].expected))];
      }),"","methods");
    const main=b.comparisons.primary;
    const changes=table([t("比较","Comparison"),t("增获","Gained"),t("丢失","Lost"),t("净增","Net"),t("换人","Swaps")],
      ["refreshed_history","smoothing","slope_at_lottery","ordering_at_new","new_over_updated","new_over_smooth"].map(key=>{
        const c=b.comparisons[key];
        return [rule(c.left)+" − "+rule(c.right),n(c.gained),n(c.lost),sign(c.net),n(c.swapped_each_way)];
      }));
    const limits=after.mechanism.ceilings[5].rules;
    const capacity=table([t("规则","Rule"),t("总名额不足","Block shortage"),t("场景错配","Scene"),
          t("标记组","Flag"),t("层内排序","Within-cell"),t("命中","Hits")],
        [...S.four,"updated_flag","smooth_flag","weighted"].map(k=>{
          const v=limits[k];return [rule(k),...["shortage","allocation","flag","ordering","hits"].map(x=>n(v[x]))];
        }));
    return `<h3>${t("等席位对照","Equal numbers of seats")}</h3>
      <p>${t("只有 5% 逐规则实际复核。2% 和 10% 用普查给同一队列前缀计分。净增均相对原名额抽签。",
        "Only 5% was audited separately for each method. The census scores the 2% and 10% prefixes of those same queues. Deltas use the old ticket rule.")}</p>
      <div class="rateLine">${Q.rates.map(r=>`<span>${r}% · <b>${n(panels[r].seats)}</b> ${t("席","seats")} · ${t("实际","Actual")} ${percent(panels[r].actual_pct,2)}</span>`).join("")}</div>
      ${results}
      ${note(t(`主比较换出、换入各 ${n(main.swapped_each_way)} 人。共同找到 ${n(main.common)} 例。按块计，新规则胜 ${n(main.wins)}、平 ${n(main.draws)}、负 ${n(main.losses)}。`,
        `Each primary rule selected ${n(main.swapped_each_way)} positions the other omitted. They found ${n(main.common)} common targets. Across blocks, the new rule won ${n(main.wins)}, tied ${n(main.draws)} and lost ${n(main.losses)}.`))}
      ${detail(t("更新历史资料本身带来多少？","What changes with more history?"),changes+
        note(t("原名额使用 021、022。更新历史率、平滑率和递减名额都用 021 至 023。更新历史率仍用全部候选作分母，平滑率改用有标记者作分母并平滑。相邻比较用于描述归因。",
          "Old quotas use 021 and 022. Updated, smoothed and diminishing priorities all use 021–023. Updated rates use all candidates. Smoothed rates use flagged candidates with smoothing. Adjacent comparisons are descriptive.")),true)}
      ${detail(t("按约束逐层计算遗漏","Separate constraints on attainable hits"),capacity+
        note(t("每块先用总席数和真例数中较小者作上限，再依次固定场景名额、标记组名额和最终人选。相邻上限的差是这项约束下的损失。四类损失与命中之和为真例总数。",
          "In each block start with the lesser of seats and targets. Fix scene quotas, then flag-cell quotas, then the selected positions. Successive drops measure lost capacity. The four losses plus hits sum to all targets.")))}`;
  }
  function room(after,f) {
    const {t,n,rule,table,number,percent,real,sign,note,detail}=f;
    const view=after.opportunities.full;
    const classes={unfunded:t("零席","No seats"), full:t("全部入选","All selected"),
      no_target:t("部分 · 无真例","Partial · no targets"),all_targets:t("部分 · 全是真例","Partial · all targets"),
      one_score:t("部分 · 混合且全同分","Partial · mixed, tied"),
      mixed_scores:t("部分 · 混合且分数不同","Partial · mixed, varied")};
    function display([group,panel]) {
      const row=panel.total, mixed=panel.groups.mixed_scores, variable=panel.shared;
      const heading=group==="history"?t("原分配","Old quotas"):t("新分配","New quotas");
      const counts=table([t("有标记的组","Flagged groups"),t("组数","Groups"),t("精算数","Scores"),
          t("换人","Swaps"),t("净增","Net")],
        Object.entries(classes).map(([tag,label])=>{
          const x=panel.groups[tag];return [label,n(x.cells),n(x.precise),n(x.swaps),sign(x.net)];
        }));
      return `<section class="workPanel">
        <h3>${heading}</h3><p>${t(`${n(panel.partial_blocks)} 块需要精算，共 ${n(row.precise)} 个位置。${n(mixed.cells)} 组既有不同分数、也有不同真值。`,
          `${n(panel.partial_blocks)} blocks needed ${n(row.precise)} scores. ${n(mixed.cells)} groups had both varied scores and mixed outcomes.`)}</p>
        ${counts}
        ${f.dl([[t("精排命中 − 抽签命中","Exact − ticket hits"),sign(row.net)],
          [t("重抽同分签的期望差","Mean with new tickets"),sign(real(row.expected_net),2)],
          [t("同分签中间 95%","Middle 95% of tickets"),"["+variable.central95.join(", ")+"]"],
          [t("组内配对数","Within-cell pairs"),n(row.pairs)],
          [t("真例排得更高，平分计半","Concordance, ties count half"),
            row.pairs?percent(real(row.concordance)*100,2):f.dash]])}
      </section>`;
    }
    const byScene=table([t("场景","Scene"),t("候选","Pool"),t("标记","Flags"),t("真例","Targets"),
        t("原席","Old K"),t("新席","New K"),t("原命中","Old hits"),t("新命中","New hits"),
        t("增获","Gained"),t("丢失","Lost")],after.mechanism.scenes.map(r=>{
          const a=r.rules.history_flag, b=r.rules.quota_p;
          return [f.scene(r.scene),...[r.pool,r.flags,r.targets,a.seats,b.seats,a.hits,b.hits,r.gained,r.lost].map(n)];
        }));
    return `<h3>${t("哪些组真的有选择余地？","Which cells can actually change membership?")}</h3>
      <p>${t("固定每块的场景和标记名额。只需精算有标记且部分入选的组。没有真例或全是真例的组，换人也不会改变命中数。真例组成只能在普查后知道。",
       "Hold seats per map, clock and flag fixed in each block. Score only partially filled flagged groups. Swaps cannot change the count in groups with no targets or all targets. Their composition is known only after the census.")}</p>
      <div class="workSplit">${["history","quota"].map(k=>display([k,view[k]])).join("")}</div>
      ${note(t("这里重抽每个组内的共用签，保留跨场景同分造成的名额差异。组内每个真例和每个非真例组成一对。配对可能共用位置，不能当作独立样本。",
        "This ticket calculation keeps realized quotas, even those affected by cross-scene ties. Compare each target with each non-target in a partial group. Pairs can share positions and are dependent."))}
      ${detail(t("九场景的名额与命中","Seats and hits by scene"),byScene)}`;
  }
  function time(after,f) {
    const {t,n,rule,detail,table,note,number,percent,duration,sign,real}=f;
    const b=after.clock.matched, observations=after.clock.phases;
    const seconds=v=>duration(v,1e9,3), ms=v=>duration(v,1e6,2);
    const order=[...S.four,"quota_lazy","updated_flag","smooth_flag","weighted"];
    const records=table([t("计时规则","Timed method"), t("命中","Hits"),t("精算数","Scores"),
      t("决策 ms","Decision ms"),t("R ms","R ms"),t("全程 s","Total s"),t("秒 / 命中","s / hit")],order.map(key=>{
        const row=b.results[key];
        return [rule(key),n(row.hits),n(row.work.precise),ms(row.wall),ms(row.paid),seconds(row.end_to_end),
          number(row.seconds_per_hit,3)];
      }));
    const groups=after.opportunities.cost;
    const diffs=table([t("精排 − 同分配抽签","Exact − matched ticket"), t("块","Blocks"),t("精算位置","Positions"),
      t("决策差 ms","Δ decision ms"),t("块中位 ms","Median ms"),t("全程差 ms","Δ total ms")],
      ["history_p","quota_p","quota_lazy"].flatMap(k=>["all","no_partial_cell","partial_cell"].map(group=>{
        const row=groups[k][group], name={all:t("全部","All"),no_partial_cell:t("无须精算","No scores"),
          partial_cell:t("须精算","Scores needed")}[group];
        const x=row.extra_ns;
        return [rule(k)+" · "+name,n(row.blocks),n(row.methods[k].precise),sign(x.wall_ns.total/1e6,2),
          row.blocks?sign(x.wall_ns.median/1e6,2):f.dash,sign(x.total_ns.total/1e6,2)];
      })));
    const phases=table([t("计时规则","Method"),t("重放和判标","Replay & flag"), t("分配","Allocate"),
      t("精算段","Exact step"), t("收尾","Finish"),t("累计进程钟","CPU clock")],
      order.map(key=>[rule(key),...["replay_ns","assign_ns","exact_ns","finish_ns","process_ns"].map(k=>
        ms(b.results[key].work[k]))]));
    const pair=table([t("与新名额精排比较","Against new exact"),t("R 单价","R price"),
        t("新席","New seats"),t("对照席","Other seats"),t("新命中","New hits"),t("对照命中","Other hits"),
        t("净增","Net"),t("含分数席","Fractional Δ")],
      [S.control,"quota_flag","updated_flag","smooth_flag"].flatMap(other=>["1/2","1","2"].map(scale=>{
        const x=after.clock.equal_time[other][scale], a=x.rules[S.primary], c=x.rules[other];
        return [rule(other),scale+"×",n(a.seats),n(c.seats),n(a.hits),n(c.hits),sign(x.net),sign(x.fractional_net,2)];
      })));
    const {shared,visible,branch}=observations;
    const actual=Object.values(branch).reduce((v,x)=>v+x.restore+x.continuation+x.frozen,0);
    const overall=[
      [t("公共 M 与投影","Shared M and projection"),visible.factual+visible.project],
      [t("单流重放","Single-stream replay"),visible.replay],
      [t("单独判标","Standalone classification"),shared.classify],
      [t("五种廉价分配合计","Five allocations"),Object.values(observations.allocation).reduce((a,b)=>a+b,0)],
      [t("精确分数","Exact scores"),shared.exact],[t("排序","Sort"),shared.sort],
      [t("13 条规则实际 R 合计","All 13 paid R methods"),actual],
      [t("普查计算四格","Census, four cells"),shared.four_cells],
      [t("独立平表重建","Independent flat tables"),shared.flat]
    ];
    const raw=after.audits;
    return `<h3>${t("等额 R 复核的实测代价","Measured cost with matched R counts")}</h3>
      <p>${t(`预先选定的 ${n(b.blocks)} 个计时块，每条规则复核 ${n(b.seats)} 次。全程 = 公共 M 与投影 ${seconds(b.common)} 秒 + 单独决策 + 实付 R。`,
        `The ${n(b.blocks)} designated timing blocks used ${n(b.seats)} audits per method. Total = ${seconds(b.common)} s of shared M work and projection + decision + paid R.`)}</p>
      ${records}
      ${note(t("决策从同一份已观察的 M 记录起算，含重放、判标、分配和必要的精算。延迟精排先用标记锁名额，再重放有需要的组，复用完全相同名单的 R 计时。",
        "Decisions start from identical recorded M experience and include replay, flagging, allocation and any required scoring. Deferred scoring replays only contested cells a second time and uses the matching R audit times."))}
      ${detail(t("拆开决策时间和配对时差，单位为毫秒","Decision phases and paired differences in ms"),
        phases+note(t("廉价方法的精算段只有计时与分支开销。精算数为零时未算 p。进程钟分辨率可能较低。正差表示精排更慢。","For flag methods the exact step contains timing and control overhead. Zero scores means no p evaluation. CPU clocks may be coarse. Positive differences mean slower refinement."))+diffs)}
      <h3 class="sectionTitle">${t("相同时间上限下能查多少？","How many fit the same time cap?")}</h3>
      <p>${t("离线计价。每块单独给两条规则同一上限，取各自查完 K 席所需成本的较大者。按封存队列购买，下一席买不起就停。分数席用余款除以下一席价格。",
        "Offline pricing. Each pair gets the higher of the two costs of K seats in that block. Buy only a consecutive prefix. Fractional credit divides the balance by the next seat price.")}</p>
      ${pair}
      ${note(t("复核单价来自普查后的逐位置计时。固定 5% 的决策费，延长前缀可能有额外精排费用。只有前面的等席位结果用于主判断。",
        "R prices come from separate post-census runs. These scenarios hold 5% decision fees fixed and may omit extra ranking costs on longer prefixes. The primary test uses matched seat counts."))}
      ${detail(t("全样本阶段计费","Recorded components over the full cohort"),
        table([t("阶段","Phase"),t("累计秒数","Seconds")],overall.map(([k,x])=>[k,seconds(x)]))+
        note(t(`13 条规则实际执行 ${n(raw.purchases)} 次 R，涉及 ${n(raw.unique)} 个不同位置。以上是各分项用时，另有进程启动、哈希、读写和核验成本。`,
          `All 13 rules paid for ${n(raw.purchases)} R branches at ${n(raw.unique)} distinct positions. These component times exclude additional process, hashing, I/O and verification overhead.`)))}`;
  }
  function stress(after,f) {
    const {t,n,rule,table,number,percent,real,sign,detail,note,dl,stat}=f;
    const rounding=after.mechanism.rounding[5], leave=after.mechanism.leave_one_out;
    const ties=after.ties[5].shared_primary;
    const law=after.robustness.resampling.estimates.primary;
    const shuffle=[["ticket",t("重排匿名签","Tickets")],["regroup",t("整颗种子重组","Regroup seeds")]];
    const group=table([t("改变什么","Perturbation"),t("有效次数","Valid"),t("均值","Mean"),
      "2.5%","50%","97.5%",t("正 / 零 / 负","Positive / zero / negative")],shuffle.map(([key,label])=>{
        const x=after.redraws[key].estimates.primary.per_100;
        return [label,n(x.valid),sign(real(x.mean),2),...(x.quantiles||[null,null,null]).map(v=>sign(real(v),2)),
          [x.positive,x.zero,x.negative].map(n).join(" / ")];
      }));
    const credit=table([t("规则","Rule"),t("实际命中","Actual hits"),t("多一席会命中","Next-seat hits"),
        t("余量折算命中","Fractional hits added"),t("折算后每百次","Repriced per 100")],
      S.four.map(key=>{
        const x=rounding.rules[key];
        return [rule(key),n(x.integer_hits),n(x.next_would_hit),number(real(x.marginal_hits)),number(x.fractional_per_100)];
      }));
    const maps=table([t("保留地图","Maps kept"),t("候选","Pool"),t("席位","Seats"),t("真例","Targets"),
        t("原分配抽签","Old ticket"),t("新分配精排","New exact"),t("净增","Net")],
      after.robustness.subsets.map(item=>[item.maps.map(k=>f.map(S.grids.indexOf(k))).join(" + "),
        n(item.eligible),n(item.seats),n(item.targets),n(item.hits[S.control]),n(item.hits[S.primary]),sign(item.transitions.net)]));
    const removal=leave.valid?
      t(`每次舍去一个整块，每百次的主差在 ${number(leave.minimum.per_100)} 至 ${number(leave.maximum.per_100)} 之间。去掉第 ${S.block(leave.most_influential.omitted)} 块带来的点估计变化最大。`,
        `Omitting one block at a time puts the main difference between ${number(leave.minimum.per_100)} and ${number(leave.maximum.per_100)} per 100. Block ${S.block(leave.most_influential.omitted)} moves the estimate most.`):
      t("没有可定义的留一块比较。","No leave-one-block estimate is defined.");
    return `<h3>${t("换签和重新分块","Tickets and block membership")}</h3>
      <p>${t("下表为组合策略相对原规则每百次净增。保留原观测，只重排匿名签，或保持每颗种子的九个位置一起打散重组。",
        "Net gains per 100 over the original rule. Keep the observations fixed. Either redraw common tickets or regroup seeds with all nine positions intact.")}</p>
      ${group}
      <div class="stats sensitivity">
        ${stat(t("共用签期望净命中","Expected net with shared tickets"),sign(real(ties.mean),2))}
        ${stat(t("签的中间 95% · 例","Middle 95% · hits"),"["+ties.central95.join(", ")+"]")}
        ${stat(t("抽签净增为正","Positive net on redrawing tickets"),percent(100*ties.sign.positive,2))}
      </div>
      ${note(t("共用签按同分边界精确积分。以上量只描述这批数据对票序和分块的敏感性，不能替代整块重抽的主区间。",
        "The shared-ticket law integrates ties exactly. These summaries describe sensitivity to order and grouping for this cohort. Use the paired block bootstrap for the primary interval."))}
      <p>${removal}</p>
      ${detail(t("逐块取整少用了多少名额？","What did rounding cost?"),
        `<p>${t(`名义容量 ${number(real(rounding.nominal))}，实际复核 ${n(rounding.spent)} 席，取整余量 ${number(real(rounding.unused))} 席。各块余量只按下一席是否命中折算，不能跨块转让。`,
          `Nominal capacity ${number(real(rounding.nominal))}. Actual seats ${n(rounding.spent)}. Rounding left ${number(real(rounding.unused))} unused. Each remainder buys a fraction of the next candidate for this calculation only, with no transfer between blocks.`)}</p>`+credit,true)}
      ${detail(t("限制地图后重新分配","Reallocate on subsets of maps"),
        note(t("保留相同整块，只在保留的地图内重新算 5% 名额。这项离线压力测试会改变实际席数。",
          "Keep the blocks and recalculate 5% capacity over the retained maps. This offline stress test changes seat counts."))+maps)}
      ${detail(t("完整经验重抽的符号概率","Signs over the full bootstrap law"),
        (law.sign?dl([[t("正","Positive"),percent(100*law.sign.positive,3)],
          [t("零","Zero"),percent(100*law.sign.zero,3)],[t("负","Negative"),percent(100*law.sign.negative,3)]]):f.dash)+
        note(t("用整数计数检查经验重抽的数值稳定性。这里的比例不能解释为原假设的 p 值或后验概率。",
          "An integer count of the empirical bootstrap provides a numerical check. These proportions are neither null p-values nor posterior probabilities.")))}`;
  }
  function render(after,f,tab) {
    const views={compare,methods,room,time,stress};
    Q.check(Object.hasOwn(views,tab),"results tab");
    return views[tab](after,f);
  }
  return {overview,labels,tabs,render};
};
if (typeof module==="object" && module.exports) module.exports=QuotaSummary;
