/* File-only controller. The outcome script's text is first accessed in reveal(). */
const QuotaReader = (win,doc,Q,S,R,F,D,Y,E) => {
  "use strict";
  const el=id=>doc.getElementById(id);
  const source=doc.body.dataset, count=Number(source.count);
  let language="zh-CN", input=null, current=null, after=null, pending=false, failure=null;
  let completed=0, showProgress=false, resampling=0;
  const strings=()=>F(Q,S,language);
  const initial=()=>({stage:1,index:0,cell:-1,rate:5,rule:S.primary,scope:"pool",scene:"all",
    focus:undefined,page:0,tab:"compare",example:"quota",role:"missed",lag:null});
  let v=initial();
  const put=(id,text)=>{el(id).textContent=text;};
  const markup=QuotaMarkup(win,Q);
  const html=(id,content)=>markup.replace(el(id),content);
  const hide=(id,hidden)=>{el(id).hidden=hidden;};
  const pressed=(node,flag)=>node.setAttribute("aria-pressed",String(flag));
  const focus=id=>{const node=el(id);node.focus({preventScroll:true});node.scrollIntoView({block:"start"});};
  function translate() {
    const {t,zh}=strings();
    doc.documentElement.lang=language;
    doc.title="CounterfactualRL · "+t("5% 的名额怎么分？","Who gets the 5%?");
    for (const node of doc.querySelectorAll("[data-zh]")) node.textContent=t(node.dataset.zh,node.dataset.en);
    for (const node of doc.querySelectorAll("[data-label-zh]")) {
      node.setAttribute("aria-label",t(node.dataset.labelZh,node.dataset.labelEn));
    }
    el("language").lang=zh?"en":"zh-CN";
    put("language",t("English","中文"));
    if (failure) describeError();
  }
  function describeError() {
    const {t}=strings();
    const why=String(failure?.message||"");
    const code=/^(quota|queue)\/[a-zA-Z0-9 _=.-]{1,60}$/.test(why)?why:"quota/read";
    if (code==="quota/export") {
      put("error",t("导出失败。请确认浏览器允许从本地文件下载，再重新读取。","Export failed. Allow downloads from local files and try again."));
      return;
    }
    if (code.startsWith("quota/bootstrap ")) {
      put("error",t("本机重抽与记录不一致。已隐藏结果，请核对原文件后重试。",
        "Local resampling disagrees with the record. Results are hidden. Check the original file and retry.")+" ("+code+")");
      return;
    }
    const support=code==="quota/hash support";
    const explanation=support?
      t("请用支持本地 SHA-256 校验的现代浏览器打开解压后的页面。",
        "Open the extracted page in a current browser that supports local SHA-256 checks."):
      t("数据缺失、校验失败或浏览器无法读取。请检查文件是否完整，重新解压后再试。",
        "A record is missing, failed verification or could not be read. Check the file and extract it again.");
    put("error",explanation+" ("+code+")");
  }
  function clearTruth() {
    after=null;
    hide("changes",true);el("changes").open=false;
    html("changesTitle","");html("changesBody","");
    for (const id of ["overview","jump","findings","examples"]) hide(id,true);
    for (const id of ["overview","tabs","analysis","examples"]) html(id,"");
    v.example="quota";v.role="missed";v.lag=null;v.tab="compare";
  }
  function problem(error) {
    failure=error;
    input=null;current=null;
    clearTruth();
    hide("ready",true);hide("problem",false);hide("workflow",true);
    html("meter","");
    for (const id of ["four","rows","position","matrix","allocationDetail","methodBody"]) html(id,"");
    delete doc.body.dataset.stage;
    describeError();
  }
  function progress() {
    const {t,n}=strings();
    hide("checking",!pending);
    if (!pending) return;
    if (showProgress && resampling) {
      el("bar").max=resampling;
      el("bar").value=completed;
      put("progressText",t(`整块配对重抽 · ${n(completed)} / ${n(resampling)} 次`,
        `Checking paired block resamples · ${n(completed)} / ${n(resampling)}`));
      return;
    }
    el("bar").max=count;
    if (showProgress) el("bar").value=completed;
    else el("bar").removeAttribute("value");
    put("progressText",showProgress?
      t(`重算队列并核对真值 · ${n(completed)} / ${n(count)} 块`,`Verifying queues and outcomes · ${n(completed)} / ${n(count)} blocks`):
      t("正在核对名额和名单…","Checking allocations and queues…"));
  }
  function busy(active) {
    pending=active;
    el("language").disabled=active;
    for (const id of ["ready","steps","nextStep","retry"]) el(id).inert=active;
    el("workflow").setAttribute("aria-busy",String(active));
    progress();
  }
  async function perform(task,destination) {
    if (pending) return;
    showProgress=false;
    busy(true);
    try {
      await task();
      draw();
    } catch(error) {
      problem(error);
    } finally {
      busy(false);
    }
    if (destination && !failure) focus(destination);
  }
  function steps() {
    const {t}=strings();
    const labels=[t("分名额","Allocate"),t("看名单","Decide"),t("揭示真值","Reveal")];
    html("steps",labels.map((name,j)=>{
      const active=v.stage===j+1,done=j+1<v.stage;
      return `<button type="button" class="step${done?" complete":""}" data-stage="${j+1}"
        ${active?'aria-current="step"':""} ${j===2 && v.stage===1?"disabled":""}>
        <i>${done?"✓":j+1}</i> <span>${name}</span></button>`;
    }).join(""));
    const hints=[
      t("仅看场景、标记与历史资料分配名额。精排和真值尚未读取。",
        "Allocate with scene, flag and history. No exact scores or outcomes have been opened."),
      t("席数已经固定。先比较名单，再揭示线上差距达到 5 个百分点的真例。",
        "Seats are fixed. Compare the lists before revealing absolute online gaps of at least 5 percentage points."),
      t("真值已揭示。重新开始会清除本页的结果视图并返回第 0 块。",
        "Outcomes are open. Restart clears the result view and returns to block 0.")];
    put("stageHint",hints[v.stage-1]);
    put("nextStep",[t("查看入选名单 →","Inspect selections →"),t("揭示真值 →","Reveal outcomes →"),
      t("重新开始","Restart")][v.stage-1]);
    el("nextStep").disabled=false;
  }
  function method() {
    const f=strings(),{t,n,dl}=f;
    const cases=t("候选须满足 |MM − RM| < 1 个百分点。池内 |MM − RR| ≥ 5 个百分点为真漏报。两列差都以 M 写入为正方向。标记只表示动作可能不同，p 也只估计这种分歧。",
      "Eligibility requires |MM − RM| < 1 percentage point. Within the pool, |MM − RR| ≥ 5 points is a target. Positive gaps favor M. Both the flag and p concern action disagreement.");
    const design=t("每颗种子保留九个位置。每八颗成块，不跨块借席。5% 时每块取候选数除以 20 后向下取整。每条规则的名单都先封存，再分别支付 R，最后全池普查。",
      "Keep all nine positions of each seed. Eight seeds form a block. At 5%, take the floor of eligible positions divided by 20. No borrowing across blocks. Commit all lists before paid R audits, then conduct the census.");
    const boundary=t("页面只在点击揭示后读取结果。离线文件已内含数据，隐藏用于分步阅读。实际研究用分阶段采集和独立程序隔离信息。下标从 0 开始。导出使用匿名签，CSV 中差值和 p 保存为分数。",
      "The page reads outcomes only on reveal. The complete file contains them. Actual isolation uses separate collection stages and programs. Block and ticket indices start at zero. Exports use anonymous tickets. CSV gaps and p are exact fractions.");
    const evidence=[[t("登记","Registration"),input.registration],[t("实现","Implementation"),input.experiment],
      [t("名额","Seats"),input.seats],[t("完整名单","Queues"),input.queues],[t("匿名包","Initial packet"),source.inputSha]];
    if (after) evidence.push([t("实付","Paid"),after.receipts.paid],[t("普查","Census"),after.receipts.outcomes],
      [t("推断","Analysis"),after.receipts.results],[t("时间","Timing"),after.receipts.timing]);
    html("methodBody",`<div class="twoText"><div><p>${cases}</p><p>${design}</p></div>
      <div><p>${boundary}</p><p>${n(count*8)} ${t("颗种子","seeds")} · ${n(count)} ${t("块","blocks")}
       · ${n(input.totals.positions)} ${t("位置","positions")} · keys/1 · C1 · h = 128 · ε = 0.02</p></div></div>
       <div class="hashes">${dl(evidence)}</div>`);
  }
  function decisions() {
    hide("decisions",v.stage===1);
    if (v.stage===1) {
      for (const id of ["four","rule","scene","scope","rows","position"]) html(id,"");
      return;
    }
    const f=strings(),{t}=f;
    hide("reveal",v.stage===3);
    put("decisionContext",D.context(v,f));
    const options=D.menu(current,v,f);
    html("rule",options.rules);
    html("scope",options.scopes);
    html("scene",options.scenes);
    const list=D.list(current,v,f);
    v.focus=list.focus;v.page=list.page;
    html("four",D.square(current,v,f));
    if (current.observations) {
      const changes=D.movements(current,v,f);
      put("changesTitle",changes.heading);html("changesBody",changes.body);
      hide("changes",false);
    }
    html("rows",list.items);
    el("backPage").disabled=v.page===0;
    el("forwardPage").disabled=v.page+1===list.pages;
    put("pageCount",t(`${list.count} 项 · ${v.page+1} / ${list.pages} 页`,`${list.count} items · Page ${v.page+1} / ${list.pages}`));
    html("position",D.describe(current,v,f,v.focus));
  }
  function allocation() {
    const f=strings(),{t}=f;
    const part=S.partition(current,v.rate);
    if (!S.isIndex(v.cell,9)) v.cell=D.chooseScene(part);
    const panel=D.allocation(current,v,f,part);
    html("meter",D.meter(current,v,f,part));
    put("allocationContext",panel.context);
    html("legend",panel.legend);
    html("matrix",panel.grid);
    put("matrixHint",panel.hint);
    html("allocationDetail",panel.text);
    html("formulaText",panel.formula);
    el("number").value=v.index;
    el("number").max=count-1;
    el("prevBlock").disabled=v.index===0;
    el("nextBlock").disabled=v.index===count-1;
    put("bounds","0 – "+(count-1));
    for (const node of doc.querySelectorAll("[data-rate]")) pressed(node,Number(node.dataset.rate)===v.rate);
    put("feedback",v.rate===5?"":t("辅助档位只按普查计分，没有额外付费复核。",
      "Secondary rate. The census scores this prefix without new paid audits."));
  }
  function analysis() {
    if (!after) return;
    const f=strings();
    html("tabs",Y.tabs(f,v.tab));
    html("analysis",Y.render(after,f,v.tab));
  }
  function frame(h) {
    const f=strings(), data=E.read(after,input,v);
    if (!data) return;
    const k=Math.max(0,Math.min(128,h??data.recording.first??0));
    v.lag=k;
    el("lag").value=k;
    put("lagPrev","−");put("lagNext","+");
    el("lagPrev").disabled=k===0;
    el("lagNext").disabled=k===128;
    html("currentFrame",E.frame(data,f,k));
    for (const button of doc.querySelectorAll("[data-lag]")) pressed(button,Number(button.dataset.lag)===k);
  }
  function examples() {
    if (!after) return;
    html("examples",E.render(after,input,v,strings()));
    frame(v.lag);
  }
  function draw() {
    if (failure || !input || !current) return;
    hide("ready",false);hide("workflow",false);
    steps();allocation();decisions();method();
    doc.body.dataset.stage=v.stage;
    if (after) {
      for (const id of ["overview","jump","findings","examples"]) hide(id,false);
      html("overview",Y.overview(after,strings()));
      analysis();examples();
    }
  }
  async function load() {
    current=await S.allocate(input,v.index);
    if (v.stage>1) current=await S.rank(current);
    if (v.stage===3) current=R.join(current,after.blocks[v.index]);
  }
  async function start() {
    failure=null;input=null;current=null;
    clearTruth();
    v=initial();
    hide("ready",true);hide("workflow",false);hide("problem",true);
    Q.check(Number.isInteger(count) && count>0,"block count");
    input=await S.packet(el("quota-input").textContent,source.inputSha,count);
    await load();
  }
  async function reveal() {
    Q.check(v.stage===2 && current.decision && !after,"decision required");
    showProgress=true;completed=0;resampling=0;progress();
    el("workflow").scrollIntoView({block:"start"});
    const truth=await R.packet(el("quota-outcome").textContent,source.outcomeSha,source.inputSha,count);
    await R.verify(input,truth,async(n,total)=>{
      Q.check(total===count,"coverage");
      completed=n;progress();
      await new Promise(resolve=>win.setTimeout(resolve,0));
    },async(done,total)=>{
      resampling=total;completed=done;progress();
      await new Promise(resolve=>win.setTimeout(resolve,0));
    });
    after=truth;
    current=R.join(current,truth.blocks[v.index]);
    v.stage=3;
    v.example=R.cases.find(k=>truth.examples.cards[k])??"quota";
  }
  function stage(number) {
    if (v.stage===number) return;
    if (number===1) return perform(start,"workflow");
    if (number===2) return perform(async()=>{
      if (after) await start();
      current=await S.rank(current);
      v.stage=2;
    },"decisions");
    if (number===3 && v.stage===2) return perform(reveal,"overview");
  }
  function move(number) {
    if (!S.isIndex(number,count)) {
      const {t}=strings();
      put("feedback",t(`块号应为 0 至 ${count-1} 的整数。`,`Enter a block number from 0 to ${count-1}.`));
      el("number").value=v.index;
      return;
    }
    if (v.index===number) return;
    return perform(async()=>{
      v.index=number;v.cell=-1;v.focus=undefined;v.page=0;
      await load();
    });
  }
  function pick(ticket,tag) {
    if (tag) {v.rule=tag;v.scope="pool";v.scene="all";}
    const position=D.filter(current,v).indexOf(ticket);
    Q.check(position>=0,"filtered position");
    v.focus=ticket;v.page=Math.floor(position/D.size);
    v.cell=current.rows[ticket].scene;
    decisions();allocation();
  }
  function goCase() {
    const card=after.examples.cards[v.example];
    if (!card) return;
    return perform(async()=>{
      v.index=card.block;v.rate=5;
      await load();
      pick(card[v.role]??card.missed,card.rule);
    },"decisions");
  }
  function save(csv) {
    const table=after?R.exportBlock(input,current,v.rate,after):S.exportBlock(input,current,v.rate);
    const ext=csv?"csv":"json";
    const filename=["quota",S.block(v.index),v.rate,table.stage].join("-")+"."+ext;
    const payload=csv?S.csv(table):Q.stable(table)+"\n";
    const mime=csv?"text/csv":"application/json";
    const url=win.URL.createObjectURL(new win.Blob([payload],{type:mime+";charset=utf-8"}));
    const link=doc.createElement("a");
    try {
      link.href=url;link.download=filename;
      doc.body.append(link);
      link.click();
      put("feedback",strings().t("已准备下载 ","Download prepared ")+filename);
    } finally {
      link.remove();
      win.setTimeout(()=>win.URL.revokeObjectURL(url),1000);
    }
  }
  function keepFocus(button) {
    if (button.isConnected || !button.matches("button")) return;
    const key=Object.keys(button.dataset)[0];
    if (!key) return;
    const next=Array.from(doc.querySelectorAll("button")).find(node=>
      Object.keys(button.dataset).every(k=>node.dataset[k]===button.dataset[k]));
    if (next) next.focus({preventScroll:true});
  }
  function press(event) {
    const button=event.target.closest("button,[data-row]");
    if (!button || button.disabled || pending) return;
    const {id,dataset:d}=button;
    if (id==="language") {
      language=language==="zh-CN"?"en":"zh-CN";
      translate();
      draw();
      return;
    }
    if (id==="retry") return perform(start,"workflow");
    if (!input || failure) return;
    if (id==="nextStep") return stage(v.stage%3+1);
    if (id==="reveal") return stage(3);
    if (d.stage) return stage(Number(d.stage));
    if (id==="prevBlock" || id==="nextBlock") return move(v.index+(id==="prevBlock"?-1:1));
    if (id==="saveCSV" || id==="saveJSON") {
      try { return save(id==="saveCSV"); }
      catch { return problem(Error("quota/export")); }
    }
    if (id==="goCase") return goCase();
    if (d.rate) {
      v.rate=Number(d.rate);v.page=0;v.focus=undefined;v.cell=-1;
      allocation();decisions();
    } else if ("cell" in d) {
      v.cell=Number(d.cell);
      allocation();
    } else if (id==="backPage" || id==="forwardPage") {
      v.page+=id==="backPage"?-1:1;
      v.focus=undefined;
      decisions();
    } else if (d.rule) {
      v.rule=d.rule;v.scope="pool";v.scene="all";v.focus=undefined;v.page=0;
      decisions();allocation();
    } else if ("ticket" in d || "row" in d) {
      pick(Number(d.ticket??d.row),d.method);
      if (win.innerWidth<760 && !event.detail) focus("position");
    } else if (d.tab && after) {
      v.tab=d.tab;analysis();
    } else if (d.example && after) {
      v.example=d.example;v.role="missed";v.lag=null;
      examples();
    } else if (d.role && after) {
      v.role=d.role;v.lag=null;examples();
    } else if ("lag" in d && after) {
      frame(Number(d.lag));
    } else if (d.shift && after) {
      frame(v.lag+Number(d.shift));
    }
    keepFocus(button);
  }
  function change(event) {
    if (pending || !input || failure) return;
    const {id,value}=event.target;
    if (id==="number") return move(value.trim()?Number(value):NaN);
    if (id==="rule" || id==="scene" || id==="scope") {
      v[id]=value;v.focus=undefined;v.page=0;
      decisions();allocation();
    }
  }
  function protect(fn) {
    return event=>{
      try { fn(event); } catch(error) { problem(error); }
    };
  }
  function run() {
    doc.addEventListener("click",protect(press));
    doc.addEventListener("change",protect(change));
    doc.addEventListener("input",protect(event=>{
      if (!pending && after && event.target.id==="lag") frame(Number(event.target.value));
    }));
    doc.addEventListener("keydown",protect(event=>{
      if (!pending && !failure && event.target.id==="number" && event.key==="Enter") {
        event.preventDefault();change(event);
      }
    }));
    translate();
    return perform(start);
  }
  return {run};
};

if (typeof module==="object" && module.exports) module.exports=QuotaReader;
else {
  const readerSheet=QuotaSheet(QuotaQueue,AuditQueue);
  const readerReveal=QuotaReveal(QuotaQueue,readerSheet,AuditQueue,KeyWorld);
  QuotaReader(window,document,QuotaQueue,readerSheet,readerReveal,QuotaFormat,
    QuotaDecisions(QuotaQueue,readerSheet,AuditQueue),QuotaSummary(QuotaQueue,readerSheet),
    QuotaExamples(QuotaQueue,readerSheet,readerReveal,KeyWorld)).run();
}
