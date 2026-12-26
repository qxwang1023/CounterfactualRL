"use strict";
const levelNames = {short:"短延迟",medium:"中延迟",long:"长延迟"};

// Both the visible lab and the detached check use the same controls and file codec.
function installReplay({KeyWorld,LabArt,document,Option,setInterval,clearInterval},data,download,openLab,onSelection) {
  const $ = id => document.getElementById(id);
  const W = KeyWorld, art = LabArt;
  const names = {N:"向上",E:"向右",S:"向下",W:"向左",PICK:"拾取",OPEN:"开门",WAIT:"等待"};
  const status = {won:"成功",jammed:"卡门",timeout:"超时",unfinished:"未完成",live:"进行中"};
  const type = {critical:"关键失误",recoverable:"可恢复绕路",neutral:"消耗余量",
    already_unreachable:"之前已无解",no_alternative:"没有可行替代",progress:"沿最短路前进"};
  const labels = ["原轨迹","照旧回放","重新规划"];
  const allCases = [...data.cases];
  let example, original, graph, evidence, decisions, frozen, probability, exact, critical, t, alt;
  let traces = [], reach = [], frame = 0, end = 0, timer = null;
  let fileSelection = 0;
  const optionCache = new Map();
  const pct = x => (x*100).toFixed(1)+"%";
  const precise = x => {
    if (x===0 || x===1) return x*100+"%";
    if (x<0.0001) return (x*100).toPrecision(3)+"%";
    return x>0.99995 ? ">99.99%" : (x*100).toFixed(2)+"%";
  };
  const plain = value => value === null ? "无路" : String(value);
  const distance = row => row.distance === null ? "无可达路径" :
    (row.distance === 0 ? "已抵达" : "最少需 "+row.distance+" 步");
  const html = (id, text) => { $(id).innerHTML = text; };
  const text = (id, value) => { $(id).textContent = value; };

  function notify(message, error=false) {
    $("notice").hidden = !message;
    $("notice").classList.toggle("bad",error);
    text("notice",message);
  }
  function saveTrace(i) {
    const kind = ["original","suffix","plan"][i];
    download("trace-"+example.layout+"-"+kind+".json",W.exportTrace(traces[i]));
  }
  function showButton() {
    const running = timer !== null, name = running ? "暂停" : "播放";
    html("play",art.icon(running ? "pause" : "play",16)+name);
    $("play").setAttribute("aria-label",name);
    updateReset();
  }
  function updateReset() {
    $("reset").disabled = frame === 0 && timer === null;
  }
  function pause() {
    if (timer !== null) clearInterval(timer);
    timer = null; showButton();
  }
  function start() {
    pause();
    if (frame >= end) seek(0);
    timer = setInterval(() => {
      seek(frame+1);
      if (frame === end) pause();
    },Number($("speed").value));
    showButton();
  }
  function seek(n) {
    frame = Math.min(end,Math.max(0,n));
    $("scrub").value = String(frame);
    text("counter",frame+" / "+end+" 步");
    $("back").disabled = frame === 0;
    $("next").disabled = frame === end;
    updateReset();
    for (const [id,target] of [["beforeFork",t-1],["afterFork",t],["endFrame",end]]) {
      if (frame===target) $(id).setAttribute("aria-current","step");
      else $(id).removeAttribute("aria-current");
    }
    text("marginTime","观察第 "+frame+" 步");
    $("scrub").setAttribute("aria-valuetext","第 "+frame+" 步，共 "+end+" 步，分叉步 "+t);
    $("margins").setAttribute("style","--frames:"+(end+1)+";--at:"+frame);
    traces.forEach((tr,i) => drawTrack(tr,i));
  }

  function jump(n) {
    pause();
    seek(n);
    $("scrub").focus({preventScroll:true});
    if ($("tracks").getBoundingClientRect().top<0) $("tracks").scrollIntoView({block:"start"});
  }
  function frameKind(f) {
    if (f.status==="won") return "arrived";
    if (f.minimum===null) return "blocked";
    return f.margin<0?"late":f.margin===0?"tight":"spare";
  }
  function frameLabel(f) {
    if (f.status==="won") return "已抵达";
    if (f.minimum===null) return "无路";
    return f.margin<0?"差 "+(-f.margin)+" 步":f.margin===0?"刚好够":"余 "+f.margin+" 步";
  }
  function drawMargins() {
    reach=traces.map(tr=>W.reachability(tr,graph));
    text("beforeFork","分叉前 "+(t-1));
    text("afterFork","分叉后 "+t);
    text("endFrame","末帧 "+end);
    $("endFrame").hidden=end===t;
    html("margins",reach.map(({firstLost,frames},i)=>{
      const last=frames.at(-1), target=firstLost ?? last.frame;
      const label=firstLost===0?"起点无解":"第 "+target+" 步"+
        (firstLost!==null?"起不可达":last.status==="won"?"抵达":"仍有解");
      const cells=frames.map(f=>{
        const caption="第 "+f.frame+" 步 · "+frameLabel(f);
        const mark=f.status==="won"?"✓":f.minimum===null?"×":f.margin>0?"+"+f.margin:String(f.margin);
        const symbol=mark[0]==="-"?"−":mark[0];
        return '<span class="'+frameKind(f)+'" title="'+caption+'" data-mark="'+symbol+'">'+mark+'</span>';
      }).join("");
      return '<div class="reach-row"><strong>'+labels[i]+'</strong><span id="marginNow'+i+'"></span>'+
        '<div class="reach-strip" aria-hidden="true" style="--last:'+last.frame+'">'+cells+'</div>'+
        '<button type="button" id="moment'+i+'" aria-controls="scrub tracks" aria-label="'+
        labels[i]+'，'+label+'，跳到第 '+target+' 步">'+label+'</button></div>';
    }).join(""));
    reach.forEach(({firstLost,frames},i)=>{
      $("moment"+i).onclick=()=>jump(firstLost ?? frames.length-1);
    });
  }

  function drawTrack(tr,i) {
    const n = Math.min(frame,tr.actions.length), s = tr.states[n];
    const stopped = i === 2 && !evidence.candidates[alt].viable;
    const d = graph.distance(s);
    const door = s.status === "jammed" ? "卡住" : s.door ? "已开" : "关闭";
    let result = status[tr.outcome];
    if (stopped && tr.outcome === "unfinished") result = "不可行";
    text("outcome"+i,result+" · "+tr.actions.length+" 步");
    let event = n ? names[tr.actions[n-1]] : "起点";
    if (tr.events[n-1] === "invalid") event += "无效";
    if (tr.events[n-1] === "commit") event += "进 "+s.latch+" 房";
    if (tr.events[n-1] === "pick") event += " "+s.key;
    if (tr.events[n-1] === "jam") event = "错钥匙卡门";
    if (n === tr.actions.length) {
      if (stopped && s.status === "live") event = "无可行后续";
      else if (s.status === "live") event = "原动作耗尽";
      else if (s.status === "won") event = "抵达终点";
      else if (s.status === "timeout") event = "耗尽步数";
    }
    const intro = frame > n ? "停在第 "+n+" 步" : "第 "+n+" 步";
    const current = intro+" · "+event;
    const observed=reach[i].frames[n], held=frame>n;
    text("marginNow"+i,(held?"停在 "+n+" · ":"")+frameLabel(observed));
    $("marginNow"+i).className=frameKind(observed);
    $("moment"+i).setAttribute("aria-current",frame===(reach[i].firstLost ?? tr.actions.length)?"step":"false");
    const aria = labels[i]+"，"+current+"，第 "+(s.y+1)+" 行第 "+(s.x+1)+" 列，钥匙 "+
      (s.key || "无")+"，门"+door+"，剩 "+s.left+" 步，最短 "+plain(d);
    html("map"+i,art.draw(tr,n,t,aria));
    text("live"+i,current);
    html("state"+i,[["剩余",s.left],["钥匙",s.key || "无"],["门",door],["最短",plain(d)]]
      .map(([k,v]) => '<div><span>'+k+'</span><b>'+v+'</b></div>').join(""));
  }

  function revealDecision() {
    if ($("lab").hidden) return;
    const tape=$("tape"), selected=tape.querySelector('[aria-pressed="true"]');
    if (!selected) return;
    const rect=selected.getBoundingClientRect(), parent=tape.getBoundingClientRect();
    if (rect.left < parent.left+1 || rect.right > parent.right-1)
      tape.scrollLeft += rect.left - parent.left - (parent.width-rect.width)/2;
  }
  function decisionButtons() {
    const current = document.activeElement || null;
    const hadTape = $("tape").contains(current), hadChoice = $("choices").contains(current);
    const keep = $("tape").scrollLeft;
    html("tape",decisions.map(row => {
      const crit = row.kind === "critical";
      const label = "第 "+row.t+" 步"+names[row.action]+"，"+type[row.kind];
      return '<button type="button" data-t="'+row.t+'" aria-pressed="'+(row.t===t)+
        '" aria-label="'+label+'" title="'+label+'" class="'+(crit ? "is-critical" : "")+'">'+
        '<small>'+row.t+'</small>'+art.icon(row.action,18)+'</button>';
    }).join(""));
    $("tape").scrollLeft = keep;
    revealDecision();
    const actual = decisions[t-1].action;
    text("picked","第 "+t+" 步 · "+names[actual]);
    text("criticalJump",critical ? "定位关键步 "+critical : "无关键失误");
    $("criticalJump").disabled = !critical;
    html("choices",W.actions.map(a => {
      const valid = evidence.candidates[a].legal;
      const label = names[a] + (valid ? "" : "，此时无效，消耗一步");
      return '<button type="button" data-a="'+a+'" class="'+(valid?"":"invalid")+
        '" aria-pressed="'+(a===alt)+'" title="'+label+'" aria-label="'+label+'">'+art.icon(a,18)+
        '<small>'+names[a]+'</small></button>';
    }).join(""));
    if (hadTape) $("tape").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    if (hadChoice) $("choices").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    const choice = evidence.candidates[alt];
    text("replacement",alt === actual ? "原动作复验" : names[actual]+" 改为 "+names[alt]+
      (choice.legal ? "" : " · 无效耗时"));
    text("divergence",alt === actual ? "照旧轨迹完全相同" :
      "前 "+(t-1)+" 步相同，第 "+t+" 步动作分歧");
  }

  function explain() {
    const row = evidence.decision, actual = evidence.candidates[row.action], next = evidence.candidates[alt];
    const same = alt === row.action;
    let summary = type[row.kind], comment;
    if (row.kind === "critical") {
      comment = "原动作后还剩 "+actual.left+" 步，"+distance(actual)+"。";
      if (actual.distance === null && original.events[t-1] === "commit")
        comment = "进入 "+original.states[t].latch+" 房后机关落锁。门需要 "+original.board.target+
          "，剩下 "+actual.left+" 步也无法换钥匙。";
    } else if (row.kind === "already_unreachable") {
      comment = "动作前剩 "+original.states[t-1].left+" 步，"+
        (row.before === null ? "已没有可达路径" : "最少需 "+row.before+" 步")+"。";
    } else {
      comment = "原动作后剩 "+actual.left+" 步，"+distance(actual)+"。";
    }
    if (!same && !["critical","already_unreachable"].includes(row.kind)) {
      if (next.same_state) summary="等效动作";
      else if (next.suffix==="won" && !next.changed) summary="结局相同";
    }
    if (same) comment += "动作未改，照旧轨迹与原轨迹逐步相同。";
    else if (next.same_state) comment += "两个动作到达完全相同的快照，照旧结局一致。";
    else if (next.viable) {
      comment += "改为"+names[alt]+"后"+distance(next)+"。照旧"+status[next.suffix]+
        (next.suffix === "won" ? (next.changed ? "，改变原结局。" : "，结局不变。") : "，重规划可成功。");
    } else comment += "改为"+names[alt]+"后"+distance(next)+"，在剩余预算内不可行。";
    $("proof").dataset.kind = row.kind;
    html("proof","<strong>"+summary+"</strong><span>"+comment+" 冻结策略成功 "+
      next.wins+" / "+next.n+"，递推概率 "+precise(exact[alt])+"。</span>");
    const policy = data.policies[example.policy];
    text("policyInfo",policy.label+"，探索率 "+pct(policy.epsilon)+"。选择任一行可同步更新地图。");
    text("policyNote","冻结策略从替换后的状态继续。每个候选共用 "+next.n+
      " 组随机数。加号表示替换后由败转胜，减号表示由胜转败。策略概率逐步加权全部合法后续，抽样零胜也可能有非零概率。虚线按钮代表无效动作，仍耗一步。");
    const tab = document.querySelector("#options tbody");
    const wasRow = tab.contains(document.activeElement || null);
    tab.innerHTML = W.actions.map(a => {
      const v=evidence.candidates[a], chosen=alt===a, orig=a===row.action;
      return '<tr class="'+(chosen ? "selected" : "")+'"><td><button type="button" data-a="'+a+
        '" aria-pressed="'+chosen+'">'+art.icon(a)+names[a]+'</button>'+
        (orig?'<small>原动作</small>':"")+(v.legal?"":'<small>无效</small>')+
        '</td><td>'+status[v.suffix]+(v.changed?'<small>改变</small>':"")+
        '</td><td class="'+(v.viable?"ok":"bad")+'">'+(v.viable?"可达":"不可行")+
        '</td><td>'+plain(v.distance)+'</td><td><span class="ratio"><span class="meter"><i style="width:'+
        pct(v.wins/v.n)+'"></i></span>'+v.wins+" / "+v.n+'</span></td><td>+'+v.gains+'　−'+v.losses+
        '</td><td>'+precise(exact[a])+'</td></tr>';
    }).join("");
    if (wasRow) tab.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
  }

  function selectAction(action) {
    pause(); alt=action;
    const changed = W.branch(original,t,alt,graph);
    traces = [original,changed.suffix,changed.replan];
    end = Math.max(...traces.map(tr => tr.actions.length));
    $("scrub").max = String(end);
    drawMargins(); decisionButtons(); explain(); seek(t);
    onSelection?.({example,t,alt,action:names[alt]});
  }
  function selectStep(target, replacement=null) {
    t=target;
    if (!optionCache.has(t)) optionCache.set(t, W.compare(original,t,graph,frozen,
      data.policies[example.policy].epsilon,data.draws));
    evidence=optionCache.get(t);
    exact=Object.fromEntries(W.actions.map(a=>[a,probability(W.step(original.board,original.states[t-1],a).after)]));
    const row=evidence.decision;
    const fallback = row.alternatives.find(a => !evidence.candidates[a].same_state && a!=="WAIT")
      || row.alternatives[0] || graph.legal(original.states[t-1]).find(a => a!==row.action) || "WAIT";
    selectAction(replacement || fallback);
  }
  function chooseCase(id,position) {
    example=allCases.find(c => c.id===id) || allCases[0];
    $("example").value=example.id;
    optionCache.clear();
    original=W.restore(example.trace,data.maps);
    graph=W.graphFor(original.board);
    frozen=W.policy(data.policies[example.policy].data);
    probability=W.continuation(graph,frozen,data.policies[example.policy].epsilon);
    decisions=W.diagnose(original,graph);
    critical=decisions.reduce((found,d) => d.kind==="critical" ? d.t : found, null);
    text("source",example.origin); $("source").classList.toggle("learned",example.origin==="学得策略");
    text("mapName",levelNames[example.layout]+"　限 "+original.board.limit+" 步　门需要 "+original.board.target);
    text("story",example.title); text("premise",example.intro);
    selectStep(position?.step ?? (example.t || critical || 1),position?.action ?? example.alt);
  }
  function addOption(c) { $("example").add(new Option(c.name,c.id)); }
  function cancelRead() {
    fileSelection++;
    notify("");
  }
  function goTo(id) {
    chooseCase(id); openLab();
  }
  function locate(position) {
    cancelRead();
    if (position.caseId===example.id) selectStep(position.step,position.action);
    else chooseCase(position.caseId,position);
    if (position.frame!==position.step) seek(position.frame);
    openLab();
  }
  async function loadFile(file) {
    if (!file) return;
    // The same file can be selected again while its first read is still pending.
    const selection=++fileSelection;
    $("file").value="";
    pause();
    try {
      const input=await W.readFile(file);
      if (selection!==fileSelection) return;
      const trace=W.restore(input,data.maps);
      const found=data.cases.find(c => W.same(c.trace,input));
      if (found) goTo(found.id);
      else {
        const layout=Object.keys(data.maps).find(k => W.same(data.maps[k],trace.board));
        const imported={id:"import",name:"载入的轨迹",origin:"本地载入",layout,
          title:"回放导入的 "+trace.actions.length+" 个动作",
          intro:"已逐步核验全部快照。冻结评估使用同图参考策略，文件不含原策略。",
          trace:W.exportTrace(trace),policy:data.references[layout]};
        const old=allCases.findIndex(c => c.id==="import");
        if (old<0) { allCases.push(imported); addOption(imported); }
        else allCases[old]=imported;
        goTo(imported.id);
      }
      notify("已核验 "+trace.states.length+" 个快照。"+(found ? "已匹配原案例。" : "已载入本地轨迹。"));
    } catch (error) {
      if (selection!==fileSelection) return;
      notify("未载入。"+error.message,true);
    }
  }

  html("tracks",["original","suffix","plan"].map((style,i) =>
    '<section class="track '+style+'" aria-labelledby="track'+i+'">'+
    '<div class="track-heading"><h2 id="track'+i+'">'+labels[i]+'</h2><span class="status" title="该轨迹的最终结果与总步数" id="outcome'+i+'"></span>'+
    '<button class="mini" type="button" data-download="'+i+'" aria-label="导出'+labels[i]+'" title="导出'+labels[i]+'">'+
    art.icon("download",16)+'</button></div><div class="map" id="map'+i+'"></div>'+
    '<div class="state" id="state'+i+'"></div><div class="live-step" id="live'+i+'"></div></section>').join(""));
  allCases.forEach(addOption);
  $("example").onchange=event => {
    cancelRead();
    chooseCase(event.target.value);
  };
  $("tracks").onclick=$("branchDownloads").onclick=event => {
    const btn=event.target.closest("[data-download]");
    if (btn) saveTrace(Number(btn.dataset.download));
  };
  $("tape").onclick=event => {
    const btn=event.target.closest("[data-t]");
    if (btn) selectStep(Number(btn.dataset.t));
  };
  for (const id of ["choices","options"]) $(id).onclick=event => {
    const btn=event.target.closest("[data-a]") || event.target.closest("tbody tr")?.querySelector("[data-a]");
    if (btn) selectAction(btn.dataset.a);
  };
  $("criticalJump").onclick=() => { if (critical) selectStep(critical); };
  $("compactOriginal").onclick=$("save").onclick=() => saveTrace(0);
  $("saveComparison").onclick=() => download("decision-"+t+".json",{
    trace:W.exportTrace(original), step:t, replacement:alt,
    policy:data.policies[example.policy], interventionSeed:data.tapeSeed,
    samples:data.draws.length, horizon:data.draws[0].length, probabilities:exact, ...evidence,
    reachability:{original:reach[0],suffix:reach[1],plan:reach[2]}
  });
  $("load").onclick=() => $("file").click();
  $("file").onchange=event => loadFile(event.target.files[0]);
  $("play").onclick=() => timer === null ? start() : pause();
  $("back").onclick=() => { pause(); seek(frame-1); };
  $("next").onclick=() => { pause(); seek(frame+1); };
  $("reset").onclick=() => { pause(); seek(0); };
  $("beforeFork").onclick=()=>jump(t-1);
  $("afterFork").onclick=()=>jump(t);
  $("endFrame").onclick=()=>jump(end);
  $("speed").onchange=() => { if (timer!==null) start(); };
  $("scrub").oninput=e => { pause(); seek(Number(e.target.value)); };
  return {chooseCase,goTo,pause,revealDecision,cancelRead,locate};
}

function installLab(env) {
  const {KeyWorld:W,LabArt,LabStudy,LabSelfCheck,LabFileReview,LabAcceptance,
    document,window,location,URL,Blob,setTimeout}=env;
  const $ = id => document.getElementById(id);
  const data = JSON.parse($("payload").textContent);
  W.freezeMaps(data.maps);
  const tools=$("toolsToggle");
  const toolsOpen=()=>tools.getAttribute("aria-expanded")==="true";
  tools.onclick=()=>tools.setAttribute("aria-expanded",String(!toolsOpen()));
  $("fileTools").onkeydown=tools.onkeydown=e=>{
    if (e.key==="Escape" && toolsOpen() && tools.getClientRects().length) {
      tools.setAttribute("aria-expanded","false");
      tools.focus();
    }
  };
  const writeJSON = save => (name,obj) => save(name,new Blob([JSON.stringify(obj,null,2)+"\n"],
    {type:"application/json;charset=utf-8"}));
  const mount=(root,clock,receive)=>installReplay({...env,document:root,...clock},data,writeJSON(receive),()=>{});
  const download=writeJSON((name,blob)=>{
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    try {
      link.href = url; link.download = name;
      document.body.appendChild(link); link.click();
    } finally {
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url),3000);
    }
  });
  const acceptance=LabAcceptance.setup(env,download);
  const hash=bytes=>LabFileReview.fingerprint(bytes,window);
  LabSelfCheck.setup(document,data,W,mount,acceptance);
  const review=LabFileReview.setup(document,data,W,
    layout=>LabSelfCheck.isolate(document,data,W,mount,layout),acceptance,hash);
  let chart=null, activePage;
  const replay=installReplay(env,data,download,()=>{ location.hash="lab"; navigate(); },target=>{
    reports.leave();
    acceptance.select(target);
    review.select(target);
  });
  const retest=env.LabReportRetest.setup(document,data,W,env.LabReportAnalysis,acceptance.watchNew);
  const originals=env.LabReportOriginals.setup(document,data,env.LabReportAnalysis,review.verify);
  const reports=env.LabReportImport.setup(document,data,W,env.LabReportAnalysis,replay.locate,retest,hash,originals);
  function navigate() {
    const hash = location.hash.slice(1);
    const page = hash==="rules" || (hash==="study" && data.study) ? hash : "lab";
    const changed=activePage!==page;
    if (changed) replay.cancelRead();
    activePage=page;
    replay.pause();
    for (const name of ["lab","study","rules"]) $(name).hidden=name!==page;
    document.querySelectorAll("nav a").forEach(link => {
      if (link.hash==="#"+page) link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    });
    if (page==="study") chart.render();
    if (page==="lab") replay.revealDecision();
    if (changed) window.scrollTo(0,0);
  }
  document.querySelectorAll("[data-icon]").forEach(el => { el.innerHTML=LabArt.icon(el.dataset.icon); });
  $("atlas").innerHTML=LabArt.atlas();
  $("mapGuide").textContent=Object.entries(data.maps).map(([k,b]) =>
    levelNames[k]+"最少 "+W.graphFor(b).distance(W.initial(b))+" 步，限 "+b.limit+" 步").join("。")+"。";
  document.addEventListener("keydown",e => {
    if ($("lab").hidden || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey ||
        e.target.closest("button,select,input,a,summary,textarea,[contenteditable]")) return;
    const commands={" ": "play", ArrowRight:"next", ArrowLeft:"back", Home:"reset"};
    if (commands[e.key]) { e.preventDefault(); $(commands[e.key]).click(); }
  });
  $("studyLink").hidden=!data.study;
  if (data.study) {
    const pairs=env.LabPairs.setup(document,data.study,download);
    chart=LabStudy.setup(data.study,download,replay.goTo,pairs);
  }
  $("provenance").textContent=data.note;
  window.addEventListener("hashchange",navigate);
  window.addEventListener("resize",replay.revealDecision);
  replay.chooseCase(data.initial || data.cases[0].id);
  navigate();
}
if (typeof module !== "undefined" && module.exports) module.exports=installLab;
else installLab({KeyWorld,LabArt,LabStudy,LabPairs,LabSelfCheck,LabFileReview,LabAcceptance,LabReportAnalysis,LabReportImport,LabReportRetest,LabReportOriginals,
                 document,window,location,Option,URL,Blob,
                 setInterval:window.setInterval.bind(window),clearInterval:window.clearInterval.bind(window),
                 setTimeout:window.setTimeout.bind(window)});
