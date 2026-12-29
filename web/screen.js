/* Local file controller. The URL records a blind position, never a reveal. */
(async () => {
  "use strict";
  const Q = AuditQueue, S = AuditSheet(Q), F = AuditFormat(Q,S);
  const dom = AuditDOM(document), grid = AuditGrid(Q,S,F,dom);
  const {get,set,p,text} = dom;
  const start = F.route(location.hash);
  let view = start, data, sheet, review, dashboard, cases;
  let error = start.invalid ? "route" : "", generation=0, busy=false;
  const L = (zh,en) => view.lang === "zh" ? zh : en;
  const canHash = Boolean(window.crypto && window.crypto.subtle && window.TextEncoder);

  async function packet(element) {
    const raw = (element.content || element).textContent;
    if (canHash) {
      const bytes = new TextEncoder().encode(raw);
      const hash = await crypto.subtle.digest("SHA-256",bytes);
      const hex = Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,"0")).join("");
      if (hex !== element.dataset.sha) throw new Error("file/change");
    }
    return JSON.parse(raw);
  }

  function problem(kind) {
    error = kind;
    get("problem").hidden = !error;
    get("retry").hidden = error === "data";
    const message = {
      route:L("链接中的块、规则、预算或位置无效。已显示初始名单。",
        "The link has an invalid block, rule, budget or position. Showing the initial queue."),
      data:L("不能复算这份决策。请从同一发行版重新打开完整的 screen.html。",
        "The decision check failed. Open a complete screen.html from one release."),
      labels:L("真值与封存名单或汇总无法核对。已收起结果，仍可检查决策。",
        "The outcomes could not be reconciled with the sealed lists and totals. You can still inspect decisions."),
      file:L("浏览器未能导出文件。请检查下载权限，或从源码副本核对同一块。",
        "Export failed. Check download permissions or verify this block from a source copy.")
    };
    set("error",message[kind] || "");
  }

  function translate() {
    document.documentElement.lang = L("zh-CN","en");
    document.title = "CounterfactualRL · "+L("先查哪几处？","Where would you look first?");
    for (const el of document.querySelectorAll("[data-zh]")) el.textContent = el.dataset[view.lang];
    get("navigation").setAttribute("aria-label",L("已揭示结果","Revealed results"));
    get("language").lang = L("en","zh-CN");
    set("language",L("English","中文"));
    grid.translate(view);
    problem(error);
  }

  function sync() {
    const hash = F.address(view);
    if (location.hash !== hash) {
      try { history.replaceState(null,"",hash); }
      catch { location.replace(hash); }
    }
  }

  function explainSeal() {
    const ident = get("screenData").dataset.sha;
    const check = canHash ? L("本机浏览器已核对决策数据字节。","This browser checked the decision packet bytes.")
      : L("浏览器未提供文件摘要功能。仍会逐块重算名次。","Byte digest unavailable. Ranks are still checked block by block.");
    get("proof").replaceChildren(
      p(L("8 颗训练种子一块，每颗 9 处，共 "+data.totals.positions.toLocaleString("en-US")+" 处。"+
          "每次切换块，都用 M 的分数、动作列表和预定抽签重新计算十套名次并与封存名单核对。",
          "Eight training seeds per block, nine positions each, "+data.totals.positions.toLocaleString("en-US")+
          " in total. Each block change recomputes all ten orders from M-only data and the registered draws, then checks the sealed lists.")),
      p(check+" "+L("地址只保留决策位置。重开链接时，真值默认收起。",
        "Links save only the decision position. Reopening a link conceals the results.")),
      text(L("筛查协议","Registration"),data.registration),
      text(L("全部队列","All queues"),data.seal),
      text(L("本块队列","Block queues"),sheet.seal),
      text(L("首屏数据 SHA-256","Initial packet SHA-256"),ident),
      text(L("在源码副本中复查","Check in a source copy"),"node tests/check_screen_sheet.js")
    );
  }

  function mode() {
    set("mode",busy ? L("正在核对全部名单…","Checking all queues…") : review
      ? L("真值已揭示","Outcomes revealed") : L("仅显示 M 侧决策","M-only decisions"));
    set("reveal",review ? L("收起真值","Hide outcomes") : L("揭示线上真值","Reveal online outcomes"));
    get("reveal").disabled = busy || !sheet;
    get("reveal").setAttribute("aria-expanded",String(!!review));
    for (const id of ["overview","findings","saveTruth"]) get(id).hidden = !review;
    set("fileNote",L("决策文件始终只含 M 侧信息。","Decision files always contain only M-side information."));
  }

  function paint(full=false) {
    if (full) translate();
    if (!sheet || view.block !== sheet.number) sheet = S.read(data,view.block);
    if (view.slot === null) view.slot = sheet.orders[view.rule][0] ?? 0;
    grid.paint(sheet,view,review?.records[view.block]);
    explainSeal();
    mode();
    if (review) {
      if (full) {
        dashboard.render(view);
        cases.render(view);
      } else dashboard.change(view);
    }
    sync();
  }

  function hide() {
    generation++;
    busy=false;
    review=dashboard=cases=null;
    // Reset and link navigation must also retire the screen reader announcement.
    set("live","");
    for (const id of ["result","comparison","curve","alternatives","strata","caseControls","trace","impact",
      "redraw","bills","sensitivity","checks","blockResult","observed"]) get(id).replaceChildren();
    mode();
  }

  function recover(kind) {
    hide();
    try {
      if (!data) throw new Error("missing");
      view=F.defaults(view.lang);
      sheet=null;
      paint(true);
    } catch {
      sheet=null;
      get("queue").hidden=true;
      get("method").hidden=true;
      get("reveal").disabled=true;
      kind="data";
    }
    problem(kind);
    get("problem").scrollIntoView({block:"nearest"});
  }

  function change(changes,{local=false,translate=false,keepProblem=false}={}) {
    if (!keepProblem) problem("");
    view={...view,...changes};
    try {
      if (local) {
        grid.inspect(sheet,view,review?.records[view.block]);
        sync();
      } else paint(translate);
    } catch { recover("data"); }
  }

  function download(name,value,extension="json") {
    try {
      const isJson=extension === "json";
      const blob=new Blob([isJson ? JSON.stringify(value,null,2)+"\n" : value],
        {type:isJson ? "application/json;charset=utf-8" : "text/csv;charset=utf-8"});
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;
      link.download="C1-023-"+name+"."+extension;
      document.body.append(link);
      try { link.click(); }
      finally { link.remove(); setTimeout(()=>URL.revokeObjectURL(url),1500); }
      problem("");
      set("live",L("已请求下载 ","Requested download of ")+link.download);
    } catch { problem("file"); }
  }

  function showSlot(block,slot,rate=10) {
    change({block,slot,rule:"weighted",rate});
    get("queue").scrollIntoView({block:"start"});
    grid.buttons[slot].focus({preventScroll:true});
  }

  async function toggle() {
    if (busy || !sheet) return;
    problem("");
    if (review) {
      hide();
      paint();
      set("live",L("真值已收起。","Outcomes hidden."));
      return;
    }
    busy=true;
    const mark = ++generation;
    mode();
    try {
      const report = await packet(get("afterAudit"));
      const check = AuditReview(Q,S).start(data,report);
      for (let n=0; n<data.blocks.length; n++) {
        if (n%32 === 0) {
          set("mode",L("正在核对 ","Checking ")+n+" / "+data.blocks.length);
          await new Promise(done=>setTimeout(done,0));
          if (mark !== generation) return;
        }
        check.advance();
      }
      review=check.finish();
      review.paths=AuditReplay(KeyWorld,Q,S).verify(data,review);
      const api={showSlot,download,change};
      dashboard=AuditFindings(Q,S,F,dom,review,api);
      cases=AuditExamples(Q,S,F,dom,review,api);
      busy=false;
      paint(true);
      set("live",get("result").textContent);
    } catch {
      if (mark !== generation) return;
      hide();
      try { paint(); problem("labels"); }
      catch { recover("data"); }
    }
  }

  function reset() {
    hide();
    change(F.defaults(view.lang),{translate:true});
    for (const detail of document.querySelectorAll("details")) detail.open=false;
    get("queue").scrollIntoView({block:"start"});
    get("block").focus({preventScroll:true});
  }

  function handlers() {
    get("language").addEventListener("click",()=>{
      if (sheet) change({lang:L("en","zh")},{translate:true,keepProblem:true});
      else { view.lang=L("en","zh"); translate(); mode(); }
    });
    get("block").addEventListener("change",e=>change({block:+e.target.value,slot:null}));
    get("prevBlock").addEventListener("click",()=>change({block:view.block-1,slot:null}));
    get("nextBlock").addEventListener("click",()=>change({block:view.block+1,slot:null}));
    get("rule").addEventListener("change",e=>change({rule:e.target.value}));
    get("rate").addEventListener("change",e=>change({rate:+e.target.value}));
    get("cells").addEventListener("click",e=>{
      const b=e.target.closest("button[data-slot]");
      if (b) change({slot:+b.dataset.slot},{local:true});
    });
    get("cells").addEventListener("keydown",e=>{
      const next=F.move(view.slot,e.key,e.ctrlKey || e.metaKey);
      if (next===null || e.altKey) return;
      e.preventDefault();
      change({slot:next},{local:true});
      grid.buttons[next].focus();
    });
    get("save").addEventListener("click",()=>{
      const name=["decisions",view.block,view.rule,view.rate].join("-");
      download(name,S.decision(sheet,view.rule,view.rate));
    });
    get("saveTruth").addEventListener("click",()=>{
      if (!review) return;
      const name=["observed",view.block,view.rule,view.rate].join("-");
      download(name,AuditReview(Q,S).observed(sheet,view,review));
    });
    get("reveal").addEventListener("click",toggle);
    get("reset").addEventListener("click",reset);
    get("retry").addEventListener("click",reset);
    window.addEventListener("pagehide",()=>{
      // A back/forward cache may keep this entire document, including a pending reveal.
      if (!sheet || (!review && !busy)) return;
      hide();
      grid.paint(sheet,view);
    });
    window.addEventListener("hashchange",()=>{
      if (!data || ["#queue","#examples","#budgets","#costs","#headline"].includes(location.hash)) return;
      const requested=F.route(location.hash,view.lang);
      if (!requested.invalid && F.address(view) === F.address(requested)) return;
      hide();
      change(requested,{translate:true});
      if (requested.invalid) problem("route");
    });
  }

  try {
    grid.create();
    translate();
    handlers();
    get("reveal").disabled=true;
    data=S.validate(await packet(get("screenData")));
    paint();
  } catch { recover("data"); }
})();
