/* Read-only viewer. Imported reports never enter the live acceptance session. */
"use strict";
const LabReportImport = (() => {
  function setup(document,data,W,analysis) {
    const $=id=>document.getElementById(id);
    const button=$("importAcceptance"),picker=$("acceptanceFile"),panel=$("analysisPanel");
    const status=$("analysisStatus"),meta=$("analysisMeta"),summary=$("analysisSummary");
    const issues=$("analysisFindings"),checks=$("analysisChecks"),files=$("analysisFiles");
    const {states,describe}=analysis;
    const tone=s=>s==="passed"?"ok":["inconsistent","failed","invalid"].includes(s)?"bad":"warn";
    let generation=0;
    function reset() {
      for (const node of [issues,checks,files]) node.replaceChildren();
      for (const node of [status,meta,summary]) node.textContent="";
      $("analysisResults").hidden=true;
      $("analysisAdvice").hidden=true;
      status.className="";
      status.dataset.result="";
    }
    function entry(parent,level,parts) {
      const row=document.createElement("li");
      row.className=tone(level);
      for (const [tag,text] of parts) {
        const node=document.createElement(tag);
        node.textContent=text;
        row.append(node);
      }
      parent.append(row);
    }
    function section(key,list,part,source,heading) {
      $("analysis"+key+"Title").textContent=heading+" · "+states[part.status];
      $("analysis"+key+"Case").textContent=source.selection?
        describe(source.selection)+(part.match?"":" · 非导出时的分叉"):"此项暂无记录";
      for (const row of part.rows) entry(list,row.status,[
        ["b",states[row.status]],["strong",row.title],["span",row.detail]
      ]);
    }
    function show(report,result,fileName) {
      const {browser,selection,appVersion,page,protocol,exportedAt}=report;
      const {self,review,references,findings}=result;
      const source={fullVersionList:"完整版本",userAgent:"浏览器标识",brands:"品牌列表",unknown:"版本未知"};
      const name=browser.name==="Unknown"?"未知浏览器":browser.name;
      meta.textContent=fileName+" · "+name+" "+(browser.version || "")+" · "+source[browser.source]+
        " · 版本 "+appVersion+" · "+page+" · "+protocol+" · "+exportedAt.replace("T"," ").replace("Z"," UTC");
      summary.textContent="导出时为"+describe(selection)+"。报告标为「"+states[report.status]+
        "」，按分项状态汇总为「"+states[result.derived]+"」。"+references+" / 2 项检查有本页回放基准。"+
        (result.status==="inconsistent"?"记录有冲突，请先核对下方提示。":"");
      section("Check",checks,self,report.selfCheck,"自检 "+self.passed+" / 6 · "+self.snapshots+" 个快照");
      section("File",files,review,report.fileReview,"重载 "+review.reloaded+" / 3 · "+review.snapshots+
        " 个快照 · "+review.exact+" 份字节一致");
      for (const issue of findings) entry(issues,issue.level,[
        ["strong",issue.title],["span",issue.detail],["span","建议　"+issue.advice]
      ]);
      $("analysisAdvice").hidden=!findings.length;
      $("analysisResults").hidden=false;
      status.className=tone(result.status);
      status.dataset.result=result.status;
      status.textContent=result.status==="passed"?"核对通过":states[result.status]+" · "+findings.length+" 条提示";
    }
    button.onclick=()=>picker.click();
    $("closeAnalysis").onclick=()=>{
      generation++;
      reset();
      panel.hidden=true;
      panel.setAttribute("aria-busy","false");
      button.setAttribute("aria-expanded","false");
      button.focus();
    };
    picker.onchange=async event=>{
      const file=event.target.files?.[0];
      if (!file) return;
      picker.value="";
      const ticket=++generation;
      reset();
      button.setAttribute("aria-expanded","true");
      panel.hidden=false;
      panel.setAttribute("aria-busy","true");
      status.textContent="正在本机核对…";
      try {
        if (!/\.json$/i.test(file.name)) throw Error("请选择 .json 格式的验收报告。");
        if (file.size>131072) throw Error("文件超过 128 KiB，请选择单份验收报告。");
        let raw;
        try { raw=await file.text(); }
        catch { throw Error("无法读取文件。请确认下载已完成且文件仍可访问。"); }
        if (ticket!==generation) return;
        let report;
        try { report=JSON.parse(raw.replace(/^\uFEFF/,"")); }
        catch { throw Error("JSON 无法解析。请重新选择未修改的验收报告。"); }
        show(report,analysis.analyze(report,data,W),file.name);
      } catch (error) {
        if (ticket!==generation) return;
        reset();
        status.className="bad";
        status.dataset.result="invalid";
        status.textContent="无法分析报告";
        summary.textContent=error.message;
      } finally {
        if (ticket===generation) panel.setAttribute("aria-busy","false");
      }
    };
  }
  return {setup};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportImport;
