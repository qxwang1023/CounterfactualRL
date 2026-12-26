/* One local JSON download. Keep the latest attempt of each kind, independent of panel visibility. */
"use strict";
const LabAcceptance = (() => {
  const states={not_run:"未运行",running:"进行中",passed:"通过",failed:"失败",
    warning:"字节差异",cancelled:"已中断"};
  const stamp=()=>new Date().toISOString();

  function optional(read,fallback) {
    try { return read() ?? fallback; }
    catch { return fallback; }
  }

  function browserInfo(nav,fullVersions) {
    const ua=optional(()=>nav?.userAgent,"");
    const versions=Array.isArray(fullVersions)?fullVersions:[];
    const advertised=optional(()=>nav?.userAgentData?.brands,[]);
    const brands=Array.isArray(advertised)?advertised:[];
    const browsers=[
      ["Microsoft Edge",/\b(?:Edg|Edge|EdgA|EdgiOS)\/([\d.]+)/],
      ["Firefox",/\b(?:Firefox|FxiOS)\/([\d.]+)/],
      ["Opera",/\bOPR\/([\d.]+)/],
      ["Google Chrome",/\b(?:Chrome|CriOS)\/([\d.]+)/],
      ["Chromium",/\bChromium\/([\d.]+)/],
      ["Safari",/\bVersion\/([\d.]+).*Safari\//]
    ];
    for (const [name,pattern] of browsers) {
      const match=item=>item?.brand===name && /^\d+(?:\.\d+)*$/.test(item.version);
      const full=versions.find(match)?.version, token=pattern.exec(ua)?.[1];
      const version=full || token || brands.find(match)?.version;
      if (version) return {name,version,source:full?"fullVersionList":token?"userAgent":"brands"};
    }
    return {name:"Unknown",version:null,source:"unknown"};
  }

  function selection({example,t,alt}) {
    return {caseId:example.id,caseName:example.name,layout:example.layout,
      seed:example.trace.seed,step:t,action:alt};
  }

  // Errors raised by the replay may carry positions. Never copy a stack, file path or input value.
  function detail(error) {
    const text=String(error?.message || "检查未完成");
    const message=/(?:file:\/\/|[a-z]:[\\/]|\\\\)/i.test(text)
      ? "本地操作失败，已省略路径" : text.slice(0,400);
    const result={message};
    for (const key of ["step","observedStep","frame"])
      if (Number.isInteger(error?.[key])) result[key]=error[key];
    if (Array.isArray(error?.fields)) result.fields=error.fields;
    return result;
  }

  function setup({document,window,KeyWorld},download) {
    const $=id=>document.getElementById(id);
    const notice=$("acceptanceNotice");
    const runs={};
    const nav=optional(()=>window.navigator,null);
    let current, browser=browserInfo(nav),watcher=null;
    // Keep the user's click synchronous even if the browser only exposes a reduced version.
    async function refineVersion() {
      try {
        const hints=await nav?.userAgentData?.getHighEntropyValues?.(["fullVersionList"]);
        if (hints?.fullVersionList) browser=browserInfo(nav,hints.fullVersionList);
      } catch { /* The user agent and brand list are sufficient when extra hints are denied. */ }
    }
    refineVersion();

    function resetNotice() {
      notice.textContent="";
      notice.className="";
    }
    function select(target) {
      current=target;
      resetNotice();
      watcher?.update();
    }
    function begin(key,target,fields) {
      resetNotice();
      const result={status:"running",startedAt:stamp(),finishedAt:null,selection:selection(target),...fields};
      runs[key]={target,result};
      watcher?.update();
      return result;
    }
    function finish(result,status,summary) {
      Object.assign(result,{status,summary,finishedAt:stamp()});
      watcher?.update();
    }
    function latest(key,prior,sameForkOnly) {
      const attempt=runs[key];
      if (!attempt || prior?.has(attempt.result)) return {status:"not_run",matchesCurrent:null};
      const {target,result}=attempt;
      // Separate external imports can share the same display id, seed and decision.
      const matchesCurrent=target.example===current.example && target.t===current.t && target.alt===current.alt;
      if (sameForkOnly && !matchesCurrent) return {status:"not_run",matchesCurrent:null};
      return {...result,matchesCurrent};
    }
    function build(prior,sameForkOnly=false) {
      const selfCheck=latest("selfCheck",prior,sameForkOnly), fileReview=latest("fileReview",prior,sameForkOnly);
      const failures=[], warnings=[];
      for (const item of selfCheck.items || []) {
        if (item.status==="failed") failures.push({source:"selfCheck",...item});
      }
      if (fileReview.error) failures.push({source:"fileReview",id:"batch",...fileReview.error});
      for (const file of fileReview.files || []) {
        const ref={source:"fileReview",id:file.role,selectionIndex:file.selectionIndex};
        if (file.status==="failed") failures.push({...ref,stage:file.stage,...file.error});
        if (file.status==="warning") warnings.push({...ref,stage:"bytes",message:"数据一致，重新导出的字节不同"});
      }
      const complete=[selfCheck,fileReview].every(run=>
        run.matchesCurrent && ["passed","warning"].includes(run.status));
      const status=failures.length?"failed":!complete?"incomplete":warnings.length?"warning":"passed";
      const location=document.location;
      const page=/(?:^|\/)(index|manual|branch|drift)\.html$/i.exec(location?.pathname || "");
      return {schema:"counterfactualrl.acceptance/1",appVersion:"020",exportedAt:stamp(),
        environment:KeyWorld.version,page:page?page[1].toLowerCase()+".html":"standalone",
        protocol:location?.protocol || "unknown",browser,selection:selection(current),status,
        selfCheck,fileReview,failures,warnings};
    }

    // A check started before import stays excluded even when it finishes later.
    // Object identity also handles two attempts in the same clock tick.
    function watchNew(observer) {
      const prior=new WeakSet(Object.values(runs).map(run=>run.result));
      const scope={prior,update() {
        const report=build(prior);
        const fresh=[report.selfCheck,report.fileReview].filter(part=>part.matchesCurrent);
        const ready=fresh.length && fresh.every(part=>part.status!=="running");
        // Bind a click to this view. Rebuild at click time for the latest browser metadata
        // and export time, filtering before computing failures, warnings and the verdict.
        const save=output=>{
          if (watcher===scope && scope.save===save) offer(build(prior,true),output,true);
        };
        scope.save=ready?save:null;
        observer(report,scope.save);
      }};
      watcher=scope;
      scope.update();
      return ()=>{if (watcher===scope) watcher=null;};
    }
    function offer(report,output,retest) {
      try {
        const {selfCheck,fileReview,status}=report;
        const time=report.exportedAt.replaceAll("-","").replaceAll(":","").replace("T","-").replace(".","-").slice(0,-1);
        const name=(retest?"acceptance-retest-":"acceptance-")+time+".json";
        download(name,report);
        const describe=run=>states[run.status]+(run.matchesCurrent===false?"（其他案例或分叉）":"");
        const carried=!retest && watcher && Object.values(runs).some(run=>watcher.prior.has(run.result));
        output.className=status==="failed"?"bad":status==="passed" && !carried?"ok":"warn";
        output.textContent="已请求下载 "+name+" · 自检"+describe(selfCheck)+" · 文件复核"+describe(fileReview)+
          (status==="incomplete"?"。报告已标记为未完整验收。":"")+
          (carried?" 此报告包含导入前开始的检查。只保存新结果请用“导出本次复测”。":"");
      } catch {
        output.className="bad";
        output.textContent="无法导出验收报告。请检查浏览器的下载权限后重试，检查结果已保留。";
      }
    }
    $("exportAcceptance").onclick=()=>offer(build(),notice,false);
    return {select,begin,finish,detail,watchNew};
  }
  return {setup,browserInfo};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabAcceptance;
