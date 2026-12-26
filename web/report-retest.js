/* Compare an imported baseline with new attempts in this tab. No filesystem or browser state. */
"use strict";
const LabReportRetest = (() => {
  const done=part=>["passed","failed","warning"].includes(part.status);
  const labels={selfCheck:"自检",fileReview:"文件复核"};
  const tracks=["original","suffix","plan"];
  function compare(baseline,current,data,W,analysis) {
    const {sameSelection,states}=analysis;
    const details=[],changes=[];
    const {caseId,step,action}=baseline.selection;
    const sample=data.cases.find(item=>item.id===caseId);
    const custom=sample && (sample.t!==step || sample.alt!==action);
    const result=status=>({status,details,changes,custom});
    const matches=part=>part.matchesCurrent && sameSelection(part.selection,baseline.selection);
    if (current.selection.caseId==="import" || !sameSelection(baseline.selection,current.selection))
      return result("different");
    if (current.selfCheck.status==="not_run" && current.fileReview.status==="not_run") return result("waiting");
    // Reuse all replay checks. Local metadata is not sufficient to mark a retest passed.
    const checked=analysis.analyze(current,data,W);
    if (!checked.position) return result("inconsistent");
    let failed=false,running=false;
    for (const source of Object.keys(labels)) {
      const self=source==="selfCheck", info=self?checked.self:checked.review;
      const before=baseline[source], after=current[source], label=labels[source]+" · ";
      if (self && custom) { details.push(label+"只检查预设，不计入自选分叉"); continue; }
      if (after.status==="not_run") { details.push(label+"待复测"); continue; }
      if (!matches(after)) { details.push(label+"分叉不同，不对照"); continue; }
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
      list.replaceChildren();
      list.hidden=!result.changes.length;
      for (const change of result.changes) {
        const row=document.createElement("li");
        row.className=color(change.after);
        const old=change.before?"原报告"+analysis.states[change.before]:"无可比记录";
        row.textContent=labels[change.source]+" · "+change.title+"　"+old+" → 本次"+analysis.states[change.after]+
          (change.detail?" · "+change.detail:"");
        list.append(row);
      }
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
    return {start,clear};
  }
  return {compare,setup};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportRetest;
