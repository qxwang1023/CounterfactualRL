/* Compare one baseline with live attempts or a second independently checked report. */
"use strict";
const LabReportRetest = (() => {
  const done=part=>["passed","failed","warning"].includes(part.status);
  const labels={selfCheck:"自检",fileReview:"文件复核"};
  const tracks=["original","suffix","plan"];
  const empty=(status,...details)=>({status,details,changes:[]});
  function compareSaved(baseline,current,data,W,analysis,checked) {
    const prior=analysis.analyze(baseline,data,W), next=checked ?? analysis.analyze(current,data,W);
    for (const [name,report] of [["原报告",prior],["复测报告",next]]) {
      if (report.position) continue;
      const status=report.status==="inconsistent"?"inconsistent":"unverified";
      const issue=report.findings.find(item=>item.level===status);
      return empty(status,name+" · "+(issue?issue.title+"。"+issue.advice:
        "本页无法核对该分叉，请选择包含此案例的离线页面。"));
    }
    if (!analysis.sameSelection(baseline.selection,current.selection)) return empty("different",
      "复测报告为"+analysis.describe(current.selection)+"。请选择与原报告同一案例、步号和动作的报告。");
    const since=Date.parse(baseline.exportedAt);
    if (Date.parse(current.exportedAt)<=since) return empty("order",
      "复测报告的导出时间必须晚于原报告。请核对文件顺序和设备时钟，排除重复选择。");
    return compareParts(baseline,current,data,analysis,next,since);
  }
  function compare(baseline,current,data,W,analysis) {
    if (current.selection.caseId==="import" || !analysis.sameSelection(baseline.selection,current.selection))
      return empty("different");
    // Live checks are scoped by object identity. They do not depend on the reporting clock.
    const checked=analysis.analyze(current,data,W);
    if (!checked.position) return empty("inconsistent");
    return compareParts(baseline,current,data,analysis,checked);
  }
  function compareParts(baseline,current,data,analysis,checked,since) {
    const {sameSelection,states}=analysis;
    const details=[],changes=[];
    const {caseId,step,action}=baseline.selection;
    const sample=data.cases.find(item=>item.id===caseId);
    const custom=sample && (sample.t!==step || sample.alt!==action);
    const result=status=>({status,details,changes,custom});
    const matches=part=>part.matchesCurrent && sameSelection(part.selection,baseline.selection);
    if (current.selfCheck.status==="not_run" && current.fileReview.status==="not_run") return result("waiting");
    let failed=false,running=false,stale=false,fresh=false;
    for (const source of Object.keys(labels)) {
      const self=source==="selfCheck", info=self?checked.self:checked.review;
      const before=baseline[source], after=current[source], label=labels[source]+" · ";
      if (self && custom) { details.push(label+"只检查预设，不计入自选分叉"); continue; }
      if (after.status==="not_run") { details.push(label+(since===undefined?"待复测":"未运行")); continue; }
      if (!matches(after)) { details.push(label+"分叉不同，不对照"); continue; }
      // Exporting the same tab twice may carry over just one of the two earlier runs.
      if (since!==undefined && Date.parse(after.startedAt)<=since) {
        stale=true;
        details.push(label+"开始时间不晚于原报告导出时间，未计入复测");
        continue;
      }
      fresh=true;
      if (!done(after)) {
        if (after.status==="running") running=true;
        details.push(label+states[after.status]);
        continue;
      }
      if (after.status==="failed") failed=true;
      const summary=self?info.passed+" / 6 项通过":info.reloaded+" / 3 条重载，"+info.exact+" 份字节一致";
      const comparable=done(before) && matches(before);
      const records=part=>self?part.items:part.files;
      const keyOf=row=>self?row.id:row.role;
      const old=comparable?records(before):[];
      const rows=records(after);
      const unique=(list,key)=>list.filter(row=>keyOf(row)===key).length===1;
      const canPair=key=>self?key!=="init":tracks.includes(key);
      const pairable=key=>canPair(key) && unique(old,key) && unique(rows,key);
      const ambiguous=comparable && [...old,...rows].some(row=>!pairable(keyOf(row)));
      const note=!comparable?"原报告未完成或分叉不同，不对照":
        ambiguous || before.error || after.error?"只对照能逐项匹配的记录":"";
      details.push(label+summary+(note?" · "+note:""));
      if (after.error) changes.push({source,key:"batch",title:"整组文件",before:null,after:"failed",
        detail:after.error.message});
      for (const [i,row] of rows.entries()) {
        const key=keyOf(row);
        const prev=pairable(key)?old.find(item=>keyOf(item)===key).status:null;
        if (row.status==="passed" && (!prev || prev==="passed")) continue;
        changes.push({source,key,before:prev,after:row.status,title:info.rows[i].title,
          detail:row.status==="failed"?info.rows[i].detail:""});
      }
    }
    if (failed) return result("failed");
    if (running) return result("running");
    if (stale) return result(fresh?"partial":"stale");
    if (custom && matches(current.fileReview)) {
      if (current.fileReview.status==="passed") return result("filesOnly");
      if (current.fileReview.status==="warning") return result("warning");
    }
    return result(["passed","warning"].includes(checked.status)?checked.status:"partial");
  }
  function setup(document,data,W,analysis,watchNew) {
    const $=id=>document.getElementById(id);
    const panel=$("retestPanel"),status=$("retestStatus"),details=$("retestDetails"),list=$("retestChanges");
    const download=$("exportRetest"),receipt=$("retestReceipt");
    const titles={waiting:"等待复测",different:"当前分叉不同",partial:"复测未完成",running:"复测中",
      filesOnly:"自选分叉 · 仅文件复测通过",
      passed:"本次两项均通过",warning:"存在字节差异",failed:"本次有失败项",inconsistent:"本次记录需核实"};
    const savedTitles={...titles,waiting:"报告中没有检查记录",different:"两份报告分叉不同",running:"导出时仍在检查",
      order:"无法确认报告先后",stale:"没有新的同分叉检查",unverified:"缺少可核对的基准",inconsistent:"记录有冲突",
      passed:"复测报告两项均通过",failed:"复测报告有失败项"};
    const color=value=>value==="passed"?"ok":value==="failed" || value==="inconsistent"?"bad":"warn";
    let stop;
    function setDownload(save) {
      receipt.textContent="";
      receipt.className="";
      download.disabled=!save;
      download.onclick=save?()=>save(receipt):null;
    }
    function clear() {
      stop?.();
      stop=null;
      setDownload(null);
      panel.hidden=true;
      list.replaceChildren();
      status.textContent=details.textContent="";
      status.dataset.result="";
    }
    function render(result) {
      const hints={different:"请先打开导出时的分叉，再对照本页结果。",
        waiting:result.custom?"自检只检查预设，本分叉请用“复核下载文件”重验三份原件。":
          "再次运行“一键离线自检”和“复核下载文件”，会自动显示变化。",
        inconsistent:"请先核实本页检查结果与回放基准。"};
      status.dataset.result=result.status;
      status.className=color(result.status);
      status.textContent=titles[result.status];
      details.textContent=hints[result.status] || result.details.join("　");
      renderChanges(list,result.changes,"本次");
    }
    function renderChanges(target,changes,label) {
      target.replaceChildren();
      target.hidden=!changes.length;
      for (const change of changes) {
        const row=document.createElement("li");
        row.className=color(change.after);
        const old=change.before?"原报告"+analysis.states[change.before]:"无可比记录";
        row.textContent=labels[change.source]+" · "+change.title+"　"+old+" → "+label+analysis.states[change.after]+
          (change.detail?" · "+change.detail:"");
        target.append(row);
      }
    }
    function showSaved(baseline,report,checked) {
      const result=compareSaved(baseline,report,data,W,analysis,checked);
      const badge=$("pairStatus");
      badge.dataset.result=result.status;
      badge.className=color(result.status);
      badge.textContent=savedTitles[result.status];
      const hint=result.status==="failed"?"。单独导入复测报告可定位新故障并查看修复建议。":"";
      $("pairDetails").textContent=(result.details.join("　") || "请在相同分叉完成检查后重新导出。")+hint;
      renderChanges($("pairChanges"),result.changes,"复测报告");
    }
    function start(baseline) {
      clear();
      panel.hidden=false;
      stop=watchNew((current,save)=>{
        // A comparison must never interrupt the live check or turn an error into a pass.
        let result;
        try { result=compare(baseline,current,data,W,analysis); }
        catch { result={status:"inconsistent",details:[],changes:[]}; }
        setDownload(["different","waiting","inconsistent"].includes(result.status)?null:save);
        render(result);
      });
    }
    return {start,clear,showSaved};
  }
  return {compare,compareSaved,setup};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportRetest;
