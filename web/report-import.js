/* Read-only viewer. Imported reports never enter the live acceptance session. */
"use strict";
const LabReportImport = (() => {
  function parseReport(raw) {
    const source=raw.replace(/^\uFEFF/,"");
    let report;
    try { report=JSON.parse(source); }
    catch { throw Error("JSON 无法解析。请重新选择未修改的验收报告。"); }
    // JSON.parse keeps only the last duplicate key. Inspect valid JSON tokens before
    // trusting the result, counting decoded keys separately for each object.
    const scopes=[];
    for (const [token,quoted,colon] of source.matchAll(/[{}]|("(?:[^"\\]|\\.)*")(\s*:)?/g)) {
      if (token==="{") scopes.push(new Set());
      else if (token==="}") scopes.pop();
      else if (colon) {
        const key=JSON.parse(quoted), keys=scopes.at(-1);
        if (keys.has(key)) throw Error("报告含有重复字段，无法确定应使用哪个值。请重新导出原始报告。");
        keys.add(key);
      }
    }
    return report;
  }
  async function readReport(file) {
    if (!/\.json$/i.test(file.name)) throw Error("请选择 .json 格式的验收报告。");
    if (file.size>131072) throw Error("文件超过 128 KiB，请选择单份验收报告。");
    let raw;
    try { raw=await file.text(); }
    catch { throw Error("无法读取文件。请确认下载已完成且文件仍可访问。"); }
    return parseReport(raw);
  }
  function metadata(fileName,{browser,appVersion,page,protocol,exportedAt}) {
    const source={fullVersionList:"完整版本",userAgent:"浏览器标识",brands:"品牌列表",unknown:"版本未知"};
    const name=browser.name==="Unknown"?"未知浏览器":browser.name;
    return fileName+" · "+name+" "+(browser.version || "")+" · "+source[browser.source]+
      " · 版本 "+appVersion+" · "+page+" · "+protocol+" · "+exportedAt.replace("T"," ").replace("Z"," UTC");
  }
  function setup(document,data,W,analysis,locate,retest) {
    const $=id=>document.getElementById(id);
    const button=$("importAcceptance"),picker=$("acceptanceFile"),panel=$("analysisPanel");
    const status=$("analysisStatus"),meta=$("analysisMeta"),summary=$("analysisSummary");
    const issues=$("analysisFindings"),checks=$("analysisChecks"),files=$("analysisFiles");
    const jump=$("reportJump"),context=$("reportContext"),back=$("returnToReport");
    const notice=$("reportJumpNotice");
    const compare=$("compareAcceptance"),second=$("comparisonFile"),pair=$("pairPanel");
    const badge=$("pairStatus"),pairMeta=$("pairMeta"),details=$("pairDetails");
    const {states,describe}=analysis;
    const tone=s=>s==="passed"?"ok":["inconsistent","failed","invalid"].includes(s)?"bad":"warn";
    let generation=0,comparison=0,baseline=null;
    function clearPair() {
      comparison++;
      pair.hidden=true;
      pair.setAttribute("aria-busy","false");
      compare.setAttribute("aria-expanded","false");
      badge.dataset.result=badge.className=badge.textContent=pairMeta.textContent=details.textContent="";
      $("pairChanges").replaceChildren();
      $("pairChanges").hidden=true;
    }
    compare.onclick=()=>{ if (baseline) second.click(); };
    $("closePair").onclick=()=>{clearPair();compare.focus();};
    second.onchange=async event=>{
      const file=event.target.files?.[0];
      second.value="";
      if (!file || !baseline) return;
      clearPair();
      const ticket=comparison;
      compare.setAttribute("aria-expanded","true");
      pair.hidden=false;
      pair.setAttribute("aria-busy","true");
      badge.textContent="正在核对两份报告…";
      try {
        const report=await readReport(file);
        if (ticket!==comparison) return;
        retest.showSaved(baseline,report);
        pairMeta.textContent="复测报告 · "+metadata(file.name,report);
      } catch (error) {
        if (ticket!==comparison) return;
        badge.className="bad";
        badge.dataset.result="invalid";
        badge.textContent="无法对比复测报告";
        details.textContent=error.message;
      } finally {
        if (ticket===comparison) pair.setAttribute("aria-busy","false");
      }
    };
    function leave() {
      context.hidden=true;
      $("reportFocus").textContent="";
      $("tracks").dataset.reference="";
      back.onclick=null;
    }
    function connect(control,position,title) {
      const ticket=generation;
      const sample=data.cases.find(c=>c.id===position.caseId);
      const frame=position.frame===0?"起点":"第 "+position.frame+" 帧";
      const label=describe({...position,caseName:sample.name,seed:sample.trace.seed});
      control.setAttribute("aria-label",control.textContent+"，"+title+"，"+label);
      control.onclick=()=>{
        if (ticket!==generation || panel.hidden) return;
        if ($("reviewRows").getAttribute("aria-busy")==="true") {
          notice.textContent="三份下载文件正在复核。请等待复核完成，再定位回放。";
          return;
        }
        notice.textContent="";
        locate(position);
        $("tracks").dataset.reference=position.role || "";
        $("reportFocus").textContent=title+" · "+label+" · 基准位置为"+frame;
        context.hidden=false;
        back.onclick=()=>{
          if (ticket!==generation) return;
          leave();
          control.focus({preventScroll:true});
          control.scrollIntoView({block:"center"});
        };
        back.focus({preventScroll:true});
        context.scrollIntoView({block:"start"});
      };
    }
    function reset() {
      baseline=null;
      clearPair();
      compare.hidden=true;
      retest.clear();
      leave();
      jump.onclick=null;
      jump.hidden=$("reportActions").hidden=true;
      notice.textContent="";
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
      return row;
    }
    function section(key,list,part,source,heading) {
      $("analysis"+key+"Title").textContent=heading+" · "+states[part.conflicting?"inconsistent":part.status];
      $("analysis"+key+"Case").textContent=source.selection?
        describe(source.selection)+(part.match?"":" · 非导出时的分叉"):"此项暂无记录";
      for (const row of part.rows) entry(list,row.status,[
        ["b",row.status==="inconsistent"?"冲突":states[row.status]],["strong",row.title],["span",row.detail]
      ]);
    }
    function show(report,result,fileName) {
      const {selection}=report;
      const {self,review,references,findings}=result;
      meta.textContent="原报告 · "+metadata(fileName,report);
      summary.textContent="导出时为"+describe(selection)+"。报告标为「"+states[report.status]+
        "」，按分项状态汇总为「"+states[result.derived]+"」。"+references+" / 2 项检查有本页回放基准。"+
        (result.status==="inconsistent"?"记录有冲突，请先核对下方提示。":"");
      section("Check",checks,self,report.selfCheck,"自检 "+self.passed+" / 6 · "+self.snapshots+" 个快照");
      section("File",files,review,report.fileReview,"重载 "+review.reloaded+" / 3 · "+review.snapshots+
        " 个快照 · "+review.exact+" 份字节一致");
      if (result.position) {
        baseline=report;
        compare.hidden=jump.hidden=$("reportActions").hidden=false;
        connect(jump,result.position,"导出时的分叉");
        retest.start(report);
      }
      for (const issue of findings) {
        const row=entry(issues,issue.level,[
          ["strong",issue.title],["span",issue.detail],["span","建议　"+issue.advice]
        ]);
        if (!issue.position) continue;
        const control=document.createElement("button");
        control.type="button";
        control.setAttribute("aria-controls","lab");
        control.setAttribute("aria-describedby","reportJumpHint");
        const frame=issue.position.frame;
        control.textContent=issue.level==="incomplete"?"打开这项检查的分叉":
          frame===0?"定位起点":"定位第 "+frame+" 帧";
        connect(control,issue.position,issue.title);
        row.append(control);
      }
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
        const report=await readReport(file);
        if (ticket!==generation) return;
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
    return {leave};
  }
  return {setup};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportImport;
