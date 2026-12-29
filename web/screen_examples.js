/* Only the registered roster supplies illustrations. A blind link can focus one after reveal. */
const AuditExamples = (Q,S,F,dom,review,api) => {
  "use strict";
  const {get,node,p,text,title,table,control,section,options}=dom;
  const {examples,conditional,oneStep,maps}=review.report;
  const {planned,supplementary}=examples.roster;
  const roles=["hit","omission","false_positive","tied_target","tied_other",
    "smaller_budget_omission","equal_score_hit","equal_score_missed","zero_check"]
    .filter(k=>planned[k] || supplementary[k]);
  const ref=k=>planned[k] ? {row:planned[k],percent:10} : supplementary[k];
  const key=k=>ref(k).row.join("/");
  const item=()=>examples.cases[key(role)];
  const moment=()=>item().trace.first.action ?? 128;
  let role=roles[0], h=role ? moment() : 0;
  let words;
  const symbol={N:"↑",S:"↓",W:"←",E:"→",WAIT:"·",PICK:"P",OPEN:"O"};
  const fixed=(x,d=3)=>x==null ? "—" : Number(x).toFixed(d);
  const coord=s=>"("+s[0]+", "+s[1]+")";
  function labels(L) {
    return {
      hit:L("真例 · 查到","Target · found"),omission:L("真例 · 漏掉","Target · missed"),
      false_positive:L("高分 · 未达线","High rank · below threshold"),
      tied_target:L("同分 · 真例","Equal score · target"),tied_other:L("同分 · 非目标","Equal score · other"),
      smaller_budget_omission:L("小预算 · 漏掉","Smaller budget · missed"),
      equal_score_hit:L("同分真例 · 查到","Tied targets · found"),
      equal_score_missed:L("同分真例 · 漏掉","Tied targets · missed"),
      zero_check:L("零分抽查","Zero-score check")
    };
  }
  function state(s,L) {
    const status={live:L("继续","live"),won:L("成功","won"),jammed:L("卡死","jammed"),timeout:L("超时","timeout")};
    return [coord(s),L("钥匙 ","key ")+(s[2] || "–"),s[3] ? L("门开","open") : L("门关","closed"),
      L("锁定 ","latch ")+(s[4] || "–"),L("剩 ","left ")+s[5],status[s[6]]].join(" · ");
  }

  function boardAt(board,origin,after,action,arm,L) {
    const map=node("div",null,"miniBoard "+arm);
    map.setAttribute("role","img");
    map.setAttribute("aria-label",arm+" · "+coord(origin)+" "+action+" → "+state(after,L));
    for (const [y,line] of board.grid.entries()) {
      for (const [x,c] of [...line].entries()) {
        const from=origin[0]===x && origin[1]===y;
        const to=after[0]===x && after[1]===y;
        const square=node("span",c==="#" || c==="." ? "" : c,c==="#" ? "wall" : "");
        if (from && !to) square.classList.add("from");
        if (to) square.classList.add("to");
        if (to) square.append(node("b",symbol[action]));
        map.append(square);
      }
    }
    return map;
  }

  function drawFrame() {
    const {L,unit}=words;
    const sample=item(), trace=sample.trace, arch=trace.ticket;
    const {states,frames}=trace, den=BigInt(trace.denominator);
    const event=h ? frames[h-1] : null;
    const [mm,mr,rm,rr]=trace.profiles[h].map(BigInt);
    const total=F.gap(mm-rr,den);
    const first=trace.first.action;
    const titleText=h ? L("后续第 "+h+" 步","Follow-up step "+h) : L("首笔写入","Initial write");
    const scrub=get("lag");
    scrub.value=h;
    scrub.setAttribute("aria-valuetext",titleText+", D = "+total+unit);
    get("moment").textContent=titleText+" · t = "+(trace.step+h);
    get("backStep").disabled=h===0;
    get("nextStep").disabled=h===128;
    for (const b of get("jumps").querySelectorAll("button[data-h]")) {
      b.setAttribute("aria-pressed",String(+b.dataset.h===h));
    }
    const source=event ? event[0] : arch.slot, inserted=event ? event[1] : arch.inserted;
    const parts=node("div",null,"twoPaths");
    for (const [j,arm] of ["M","R"].entries()) {
      const [a,action,b]=event ? event[2+j] : [0,arch.real[1],0];
      const origin=event ? states[a] : arch.real[0];
      const after=event ? states[b] : arch.real[3];
      const actual=event ? event[4+j] : [null,arch.original[1],null];
      const extra=event ? event[6+j] : [null,j ? arch.original[1] : arch.proposed[1],null];
      const stash=event ? states[actual[0]] : arch.original[0];
      const pane=node("div",null,"arm");
      const notes=node("div");
      const header=title(arm+"   "+coord(origin)+"  "+action+"  →  "+coord(after),"h4");
      notes.append(header,p(state(after,L),"small"),
        p(L("缓存 ","Buffer ")+coord(stash)+" "+actual[1]+"　·　"+L("写入 ","Write ")+extra[1]));
      if (after[6]!=="live") notes.append(p(L("终局，下一步回到起点。","Terminal. Reset before the next step."),"warn"));
      pane.append(boardAt(maps[trace.map],origin,after,action,arm,L),notes);
      parts.append(pane);
    }
    const below=node("div",null,"stepScore");
    below.append(p("Fₘ = "+F.gap(mm-rm,den)+unit),
      p("RM − RR = "+F.gap(rm-rr,den)+unit),
      p("D = "+total+unit));
    const footer=p(L("共同物理槽 "+source+"，源经验写于真实步 "+inserted+"。","Shared physical slot "+source+
      ". Source inserted at real step "+inserted+".")+" "+
      (h===first ? L("这一步首次选了不同动作。","First action split here.") :
        h ? "" : L("这一步真实动作相同，只有付费答案的写入方式不同。",
          "Identical real action. Only the paid write differs.")));
    const small=p(["MM","MR","RM","RR"].map((s,i)=>s+" "+F.percent([[mm,mr,rm,rr][i],den])).join("　·　"),"small");
    get("scene").replaceChildren(parts,footer,below,small);
  }

  function move(v) {
    h=Math.max(0,Math.min(128,v));
    drawFrame();
  }

  function tracePanel() {
    const {L}=words, {trace}=item();
    const panel=get("trace");
    const track=node("div",null,"timeTrack");
    const scrub=node("input");
    scrub.id="lag";
    scrub.type="range";
    scrub.min=0;
    scrub.max=128;
    scrub.step=1;
    scrub.addEventListener("input",e=>move(Number(e.target.value)));
    scrub.setAttribute("aria-controls","scene");
    const when=node("label");
    when.htmlFor="lag";
    when.id="moment";
    const prev=control("−1","backStep",()=>move(h-1));
    prev.setAttribute("aria-label",L("上一步","Previous step"));
    const next=control("+1","nextStep",()=>move(h+1));
    next.setAttribute("aria-label",L("下一步","Next step"));
    track.append(when,prev,scrub,next);
    const jumps=node("div",null,"jumps");
    jumps.id="jumps";
    const [apart,reunion,real,sim,buffer]=trace.changes;
    for (const [lag,label,id] of [
      [0,L("首写","First write"),"atStart"],[trace.first.action,L("首次分歧","First split"),"atSplit"],
      [reunion,L("重合","Reunion"),"atReunion"],[128,L("终点","Endpoint"),"atEnd"]]) {
      if (lag==null) continue;
      const jump=control(label+" · "+lag,id,()=>move(lag));
      jump.dataset.h=lag;
      jumps.append(jump);
    }
    const scene=node("div");
    scene.id="scene";
    const resets=review.paths[key(role)].resets;
    panel.replaceChildren(jumps,track,scene,p(L(
      "深色格标记动作后的位置，描边格是出发位置。箭头表示移动，P 拾取，O 开门，· 等待。各步从地图起点另做冻结评分。",
      "Filled cells show destinations, outlines show origins. Arrows move, P picks up, O opens, · waits. Each frozen score starts from the map entrance."),"small"),
      p(L("128 步中，两臂有 "+apart+" 步的下一决策状态不同，"+real+" 步的真实经验不同，"+buffer+
        " 步取出的源经验不同，"+sim+" 步的模拟经验不同。M 重置 "+resets[0]+" 次，R 重置 "+resets[1]+" 次。",
        "Over 128 steps, next decision states differ "+apart+" times, real experiences "+real+", source experiences "+
        buffer+" and simulations "+sim+". Resets total "+resets[0]+" for M and "+resets[1]+" for R.")));
    drawFrame();
  }

  function impact() {
    const {L,unit}=words, {trace}=item();
    const channel=trace.explanation.paths, best=channel.leading, edits=trace.critical_updates;
    const den=BigInt(trace.denominator);
    const note=section(L("终点的 RM − RR 从哪里来？","Where does the final RM − RR come from?"),
      p(L("两张表都用原经验做首写。此后 RM 接收 M 的记录，RR 接收 R 的记录。终点最佳动作不同的状态有 "+
        channel.policy_differences+" 个，贡献非零的有 "+channel.nonzero+" 个。",
        "Both start by replaying the source. RM then takes the M record and RR takes the R record. Their final best actions differ in "+
        channel.policy_differences+" states. "+channel.nonzero+" contributions are nonzero.")),
      p(L("正贡献 ","Positive ")+F.gap(BigInt(channel.positive),den)+unit+"　·　"+
        L("负贡献 ","Negative ")+F.gap(BigInt(channel.negative),den)+unit));
    if (best) {
      note.append(p(L("绝对贡献最大的状态","Largest absolute contribution")+"　"+state(best.state,L)),
        p(L("RM 到达概率 ","RM reach ")+fixed(100*best.reach,4)+"% × "+
          L("局部优势 ","local advantage ")+fixed(best.advantage_pp,4)+unit+" ≈ "+F.gap(BigInt(best.numerator),den)+unit),
        p("RM　"+best.left.join(" / ")+"　·　RR　"+best.right.join(" / ")),
        p(L("在此状态，从 RR 改用一步 RM，再接回 RR。优势乘 RM 的到达概率给出该项贡献。分项精确相加等于最终差值，不能把它全归因于某次写入。",
          "Switch one action distribution from RR to RM here, then continue with RR. Weight the advantage by RM’s reach. Contributions sum exactly to the endpoint gap. They do not isolate the effect of a single update."),"small"));
      if (edits?.touched.length) {
        const kinds={paid_replay:L("首写","Initial"),real:L("真实","Real"),model:L("模拟","Simulated")};
        note.append(table(L("该状态的 Q 写入","Q updates in this state"),
          [L("表","Table"),"h",L("类型","Type"),L("动作","Action"),L("写前","Before"),L("写后","After"),
            L("最佳动作变化","Best actions")],
          edits.touched.map(e=>[e.cell,e.lag,kinds[e.kind],e.action,fixed(e.before,6),fixed(e.after,6),
            e.best_before.join("/")+" → "+e.best_after.join("/")])));
      }
    }
    get("impact").replaceChildren(note);
  }

  function localChange() {
    const {L,unit}=words;
    const a=oneStep[key(role)], change=a.first_label_change, den=BigInt(item().trace.denominator);
    const [n,d]=a.flip_exact_hex.split("/").map(x=>BigInt("0x"+x));
    const focus=change?.lag ?? item().trace.first.action ?? 1;
    const group=Math.floor((focus-1)/16), start=16*group+1, end=start+15;
    const detail=section(L("只换一步，标签会变吗？","Can changing just one step flip the label?"),
      p(L("探索性复算。保持所有 M 动作和其他随机数，单独替换一步的两个行为随机数。128 步中有 "+
        a.variable_actions+" 步能改变当步 R 动作，"+a.variable_labels+" 步能让最终线上差跨过 5 点线。均匀选一步再在兼容格点里抽签，翻转概率为 "+
        F.percent([n,d])+"。",
        "Exploratory replay. Replace the two behavior ranks at just one step, preserving all M actions and other draws. Of 128 steps, "+
        a.variable_actions+" allow a different R action and "+a.variable_labels+
        " can flip the final label. Draw a step uniformly, then a compatible rank pair. Flip probability is "+F.percent([n,d])+".")));
    if (change) {
      detail.append(p(L("最早在第 "+change.lag+" 步，R 可以由 "+change.original+" 改为 "+change.other+
        "。单改这一步后，D = "+F.gap(BigInt(change.delta),den)+unit+"。",
        "The earliest change is at step "+change.lag+", from "+change.original+" to "+change.other+
        " in R. With this single replacement D = "+F.gap(BigInt(change.delta),den)+unit+".")));
    }
    detail.append(p(L("若要求两侧所有真实动作相同，至少需要替换 "+a.minimum_for_same_actions+
      " 步。这条路径上 D = Fₘ。只改变标签所需的步数可能更少。",
      "Making all real actions agree requires at least "+a.minimum_for_same_actions+
      " substitutions. That path has D = Fₘ. Changing the label alone can require fewer.")),
      text(L("复核第 "+start+" 至 "+end+" 步","Check steps "+start+"–"+end),
        "python tools/screen_witness_run.py --replay "+key(role)+" --part "+group));
    return detail;
  }

  function redraw() {
    const {L,unit}=words, {trace}=item();
    const c=conditional[key(role)], den=BigInt(trace.denominator);
    const bins=[c.negative,c.trials-c.hits,c.positive];
    const frequencies=bins.map((n,i)=>{
      const fill=node("meter");
      fill.min=0; fill.max=c.trials; fill.value=n;
      const label=["D ≤ −5","−5 < D < 5","D ≥ 5"][i];
      fill.setAttribute("aria-label",label);
      return [label,fill,n,fixed(100*n/c.trials,2)+"%"];
    });
    get("redraw").replaceChildren(localChange(),section(L("固定 M，再重抽 4,096 次","Hold M fixed and redraw 4,096 times"),
      p(L("保留已见的 M 动作和经验，只更换能产生相同动作的行为随机数。每次重新跑满 128 步 R。实际分开 "+
        c.splits+" 次，其中 |D| ≥ 5 点的有 "+c.hits+" 次。",
        "Keep the M actions and experience fixed. Redraw compatible behavior ranks and run R for 128 steps each time. Of "+
        c.splits+" actual splits, "+c.hits+" have |D| ≥ 5 pp.")),
      table(L("兼容重抽下的 D","D under compatible redraws"),[L("区间 / 点","Bin in pp"),L("占比","Share"),
        L("次数","Count"),"%"],frequencies),
      p(L("最小 ","Min ")+F.gap(BigInt(c.minimum),den)+unit+"　·　"+L("平均 ","Mean ")+fixed(c.mean_pp)+unit+
        "　·　"+L("最大 ","Max ")+F.gap(BigInt(c.maximum),den)+unit),
      p(L("只解释这个例子。每次重抽都沿用同一条 M 记录，主研究仍用原来的线上结果。",
        "This describes one case. Every redraw reuses the same M record. The main study uses the original online outcome."),"small"),
      text(L("独立重放本例第一批","Replay the first batch"),"python tools/screen_reassign.py --replay "+key(role)+" --part 0")));
  }

  function refresh() {
    const {L,name,unit}=words;
    const a=item(), {trace}=a, d=BigInt(trace.denominator);
    const {percent}=ref(role), seats=a.slots[percent];
    const [mm,,rm,rr]=trace.profiles[128].map(BigInt);
    const selected=a.rank<=seats;
    const flag=selected ? (a.target ? L("查到目标","Target found") : L("入选，未达线","Selected, below threshold"))
      : (a.target ? L("遗漏目标","Target missed") : L("未选，未达线","Skipped, below threshold"));
    const list=get("caseSummary");
    const [lo,hi]=a.equal_ranks;
    const tie=lo===hi ? "" : L("，同分名次 "+lo+"–"+hi,", tied at ranks "+lo+"–"+hi);
    const row=title(L("块 ","Block ")+a.block+" · "+name(a.slot)+"　"+flag);
    const split=trace.p.split("/").map(BigInt);
    const facts=p(L("预算 "+percent+"%，名次 "+a.rank+"，名额 "+seats+tie+"。训练种子 "+trace.seed+"。",
      percent+"% budget, rank "+a.rank+" for "+seats+" seats"+tie+". Training seed "+trace.seed+"."));
    const score=p("p = "+F.percent([split[0],split[1] ?? 1n])+"　·　Fₘ = "+F.gap(mm-rm,d)+unit+
      "　·　D = "+F.gap(mm-rr,d)+unit);
    list.replaceChildren(row,facts,score);
    if (role==="zero_check") list.append(p(L("此处额外跑了零分抽查，不占主名额。",
      "The zero-score check ran separately, outside the primary budget."),"small"));
    if (role.startsWith("equal_score")) list.append(p(ref(role).same_block ?
      L("这一对同分真例在同一块，抽签决定谁入选。","This tied pair shares one block. A draw resolved the cutoff.") :
      L("这一对同分真例分属两块，面对的候选不同。","These two equally scored targets compete in different blocks."),"small"));
    tracePanel();
    impact();
    redraw();
  }

  function render(view) {
    if (!words && view.rule==="weighted") {
      // Match a shared decision once. Translations keep the chosen case and trace step.
      const match=roles.find(k=>ref(k).percent===view.rate && key(k)===view.block+"/"+view.slot);
      if (match) { role=match; h=moment(); }
    }
    words=F.words(view.lang);
    const {L}=words;
    if (!roles.length) {
      get("caseControls").replaceChildren(p(L("没有符合预设条件的案例。","No case met the criteria.")));
      return;
    }
    const choose=node("label",L("案例","Case"));
    choose.htmlFor="example";
    const select=node("select");
    select.id="example";
    select.addEventListener("change",e=>{ role=e.target.value; h=moment(); refresh(); });
    const toolbar=node("div",null,"caseTools");
    toolbar.append(choose,select,control(L("在名单中定位","Locate in queue"),"locate",()=>{
      const {block,slot}=item();
      api.showSlot(block,slot,ref(role).percent);
    }),control(L("导出案例 JSON","Save case · JSON"),"saveCase",()=>{
      api.download("case-"+key(role).replace("/","-"),{schema:"audit-example/1",role,budget:ref(role).percent,
        item:item(),reassignments:conditional[key(role)],one_pair:oneStep[key(role)],frame:examples.frame,state:examples.state,
        transition:examples.transition,profile:examples.profile,exact_integer_encoding:"decimal string for large integers",
        map:maps[item().trace.map],inputs:review.report.stats.inputs});
    }));
    const list=node("div");
    list.id="caseSummary";
    const label=labels(L);
    get("caseControls").replaceChildren(p(L(
      "这些个例在揭示后按预定条件选取，不能据此估计出现频率。真例优先展示线上差最大的，误报优先展示主分数最高的。",
      "These illustrations follow prespecified criteria after reveal. They cannot estimate prevalence. Target examples maximize absolute online gaps. The false positive maximizes the primary score.")),toolbar,list);
    options("example",roles.map(k=>[k,label[k]+" · "+ref(k).percent+"%"]),role);
    refresh();
  }
  return {render};
};
