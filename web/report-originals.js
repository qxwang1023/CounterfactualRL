/* A saved report may refer to a different fork than the active replay. Keep this check
   independent of the two live attempts and never trust picker order or a filename. */
"use strict";
const LabReportOriginals = (() => {
  const roles={original:"原轨迹",suffix:"照旧回放",plan:"重新规划",unknown:"未识别文件"};
  const labels={matched:"一致",changed:"变化",failed:"失败",unverified:"待核",inconsistent:"冲突",invalid:"无效"};
  const tone=status=>status==="matched"?"ok":["changed","unverified"].includes(status)?"warn":"bad";
  function compare(before,current) {
    const rows=current.map(file=>{
      const result=(status,reason)=>({file,status,reason});
      if (file.reload!=="passed") return result("failed",file.diagnosis || file.error.message);
      const old=before.filter(item=>item.role===file.role);
      if (old.length!==1) return result("unverified","原报告缺少唯一的同类文件");
      const reference=old[0];
      if (reference.reload!=="passed") return result("unverified","原报告未成功重载，无法核对原件字节");
      if (!reference.sha256) return result("unverified","原报告未记录摘要，无法确认字节是否相同");
      if (!file.sha256) return result("unverified","本页未能计算摘要，无法确认字节是否相同");
      if (reference.sha256!==file.sha256) return result("changed","轨迹一致，文件字节不同 · SHA-256 前缀　原报告 "+
        reference.sha256.slice(0,12)+" → 本次 "+file.sha256.slice(0,12));
      if (reference.sizeBytes!==file.sizeBytes) return result("inconsistent","摘要相同，文件大小与原报告冲突");
      if (reference.byteIdentical!==file.byteIdentical) return result("inconsistent","摘要相同，字节比较结果与原报告冲突");
      return result("matched",file.byteIdentical?"摘要与原报告一致":"摘要与原报告一致，格式与本页导出不同");
    });
    const count=status=>rows.filter(r=>r.status===status).length;
    const status=["failed","inconsistent","changed","unverified"].find(count) || "matched";
    return {rows,status,matched:count("matched"),reloaded:current.filter(f=>f.reload==="passed").length,
      snapshots:current.reduce((n,f)=>n+f.snapshots,0)};
  }
  function setup(document,data,analysis,verify) {
    const $=id=>document.getElementById(id);
    const button=$("verifyOriginals"),picker=$("originalsFiles"),panel=$("originalsPanel");
    const heading=$("originalsCase"),status=$("originalsStatus"),list=$("originalsRows"),note=$("originalsNote");
    let baseline=null,generation=0;
    function dismiss() {
      generation++;
      panel.hidden=true;
      button.setAttribute("aria-expanded","false");
      panel.setAttribute("aria-busy","false");
      list.replaceChildren();
      status.dataset.result=status.className=status.textContent=heading.textContent=note.textContent="";
    }
    function clear() {
      dismiss();
      baseline=null;
      button.hidden=true;
    }
    function start(report) {
      const {fileReview:review}=report;
      if (!review.matchesCurrent || review.files?.length!==3 || review.selectedCount!==3 ||
          !["passed","failed","warning"].includes(review.status)) return;
      baseline=report;
      button.hidden=false;
    }
    function message(state,text,hint) {
      status.dataset.result=state;
      status.className=tone(state);
      status.textContent=text;
      note.textContent=hint;
    }
    function show(result) {
      const hints={
        matched:"三份文件与原报告记录的摘要相符。摘要不能证明文件来源。",
        failed:"请按失败项检查分叉和原始下载文件，再一起选择三份轨迹。",
        changed:"请检查换行、缩进或字段顺序，并找回原报告使用的下载文件。",
        inconsistent:"请核对原报告与原件，保留冲突记录后重新验收。",
        unverified:"已核对可用的轨迹。缺少对应摘要时无法确认文件字节，请保留原件。"
      };
      for (const row of result.rows) {
        const item=document.createElement("li"), file=row.file;
        item.className=tone(row.status);
        const description="文件 "+file.selectionIndex+" · "+file.name+" · "+
          (file.reload==="passed"?file.snapshots+" 个快照重载一致 · ":"")+row.reason;
        for (const [tag,text] of [["b",labels[row.status]],["strong",roles[file.role]],["span",description]]) {
          const node=document.createElement(tag);
          node.textContent=text;
          item.append(node);
        }
        list.append(item);
      }
      message(result.status,result.reloaded+" / 3 条重载 · "+result.snapshots+" 个快照 · "+
        result.matched+" / 3 份摘要一致",hints[result.status]+" 此项独立核对不写入本页复测。");
    }
    button.onclick=()=>{if (baseline) picker.click();};
    $("closeOriginals").onclick=()=>{dismiss();button.focus();};
    picker.onchange=async event=>{
      const chosen=event.target.files, count=chosen?.length;
      if (!count) return;
      const files=count===3?Array.from(chosen):[];
      picker.value="";
      if (!baseline) return;
      dismiss();
      const ticket=generation, active=()=>ticket===generation;
      const {selection,fileReview}=baseline;
      panel.hidden=false;
      button.setAttribute("aria-expanded","true");
      heading.textContent=analysis.describe(selection);
      if (count!==3) {
        message("invalid","选中了 "+count+" 个文件，需要恰好 3 个 JSON 文件",
          "请按住 Ctrl 同时选中原轨迹、照旧回放和重新规划。");
        return;
      }
      const example=data.cases.find(c=>c.id===selection.caseId);
      panel.setAttribute("aria-busy","true");
      status.textContent="正在按原报告分叉逐帧核对…";
      try {
        const records=[];
        await verify(files,{example,t:selection.step,alt:selection.action},active,(_,record,trace)=>{
          if (record.error) record.diagnosis=analysis.explainFile(record,trace,selection);
          records.push(record);
        });
        if (!active()) return;
        if (records.length!==3) throw Error("incomplete");
        show(compare(fileReview.files,records));
      } catch {
        if (!active()) return;
        list.replaceChildren();
        message("invalid","无法完成原件核对","请确认当前页面包含完整的回放基准，并重新选择三份原件。");
      } finally {
        if (active()) panel.setAttribute("aria-busy","false");
      }
    };
    return {start,clear};
  }
  return {setup,compare};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportOriginals;
