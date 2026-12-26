/* Offline acceptance/1 audit. Use item records and local replay data, never execute report text. */
"use strict";
const LabReportAnalysis = (() => {
  const roles=["original","suffix","plan"];
  const tests=["timeline","replacement",...roles,"corrupt"];
  const titles={timeline:"时间轴",replacement:"动作替换",original:"原轨迹",suffix:"照旧回放",
    plan:"重新规划",corrupt:"异常文件",init:"初始化",unknown:"未识别文件"};
  const actions={N:"向上",E:"向右",S:"向下",W:"向左",OPEN:"开门",PICK:"拾取",WAIT:"等待"};
  const outcomes={won:"成功",jammed:"卡门",timeout:"超时",unfinished:"未完成"};
  const fields={x:"列",y:"行",left:"剩余步数",key:"钥匙",latch:"机关",door:"门状态",status:"终止状态"};
  const states={passed:"通过",failed:"失败",warning:"字节差异",incomplete:"未完整验收",
    running:"进行中",not_run:"未运行",cancelled:"已中断",inconsistent:"记录不一致",unverified:"基准不足"};
  const counts=n=>Number.isSafeInteger(n) && n>=0;
  const object=x=>x && typeof x==="object" && !Array.isArray(x);
  const list=(x,n)=>Array.isArray(x) && x.length<=n;
  const text=(x,n=512)=>typeof x==="string" && x.trim().length>0 && x.length<=n;
  const date=s=>text(s,35) && Number.isFinite(Date.parse(s)) && new Date(s).toISOString()===s;
  const has=(object,name)=>Object.prototype.hasOwnProperty.call(object,name);
  const describe=s=>s.caseName+" · 第 "+s.step+" 步"+actions[s.action]+" · 种子 "+s.seed;
  const contextKeys=["caseId","caseName","layout","seed","step","action"];
  const sameSelection=(a,b)=>Boolean(a && b && contextKeys.every(k=>a[k]===b[k]));
  const requireField=(ok,key)=>{
    if (!ok) throw Error("报告字段 "+key+" 缺失或格式错误。请重新导出完整的验收报告。");
  };

  function validateHeader(r,W) {
    if (!object(r) || !r.schema)
      throw Error("请选择“导出验收报告”生成的 acceptance-*.json。轨迹文件请用“复核下载文件”。");
    if (r.schema!=="counterfactualrl.acceptance/1") throw Error("不支持此报告格式版本。请使用导出该报告的实验室版本。");
    if (r.environment!==W.version) throw Error("环境版本不匹配。本页仅能分析 "+W.version+" 的报告。");
    requireField(text(r.appVersion,3) && /^\d{3}$/.test(r.appVersion),"appVersion");
    requireField(date(r.exportedAt),"exportedAt");
    requireField(["index.html","manual.html","branch.html","drift.html","standalone"].includes(r.page) &&
      text(r.protocol,24) && /^[a-z][a-z0-9+.-]*:$/.test(r.protocol),"page / protocol");
    const b=r.browser;
    requireField(object(b) && text(b.name,64) && ["fullVersionList","brands","userAgent","unknown"].includes(b.source) &&
      (b.source==="unknown"?b.version===null:text(b.version,64) && /^\d+(?:\.\d+)*$/.test(b.version)),"browser");
    requireField(["passed","failed","incomplete","warning"].includes(r.status),"status");
    requireField(list(r.failures,12) && list(r.warnings,3),"failures / warnings");
  }

  function locationInfo(e,trace) {
    requireField(object(e) && text(e.message) && ["step","frame","observedStep"].every(k=>
      !has(e,k) || counts(e[k])) && (!has(e,"fields") ||
        (list(e.fields,12) && e.fields.every(k=>text(k,32) && has(fields,k)))),"错误定位");
    const parts=[];
    if (has(e,"step")) parts.push("第 "+e.step+" 步"+(e.step===0?"（起点）":""));
    if (has(e,"observedStep")) parts.push("实际第 "+e.observedStep+" 步");
    if (has(e,"frame")) parts.push("第 "+e.frame+" 帧");
    if (e.fields?.length) {
      const expected=trace?.states[e.step];
      const values=e.fields.map(k=>fields[k]+" "+k+(expected?" = "+JSON.stringify(expected[k]):""));
      parts.push((expected?"本页基准为":"差异字段为")+values.join("、"));
    }
    return [...parts,e.message].join(" · ");
  }

  function selfAdvice(id,s) {
    if (id==="timeline") return "点击“重置”，用“下一步”和滑杆停在出错帧，核对进度与三张地图，再重新自检。";
    if (id==="replacement") return "在原动作带选第 "+s.step+" 步，先恢复原动作，再将替代动作设为“"+actions[s.action]+"”，复查共同前缀。";
    if (id==="corrupt") return "暂停使用本次载入的轨迹。刷新原版页面，重新自检，确认损坏快照被拒绝且原轨迹不变。";
    if (id==="init") return "重新打开完整的离线 HTML。若仍缺少分支基准，请从项目根目录运行 python run.py report 重建。";
    return "用相同案例的预设分叉重新自检，单独导出“"+titles[id]+"”并用“载入轨迹”检查。若仍失败，请保留本报告和对应文件。";
  }

  function fileAdvice(stage,issue,s) {
    if (stage==="read" && typeof issue.message==="string") {
      if (issue.message.includes("重复字段")) return "同一对象内每个字段应只出现一次。请保留冲突文件，重新下载该轨迹，再与另两份原件一起复核。";
      if (issue.message.includes("整数写法")) return "轨迹中的数值应使用整数。请排除自动改写为小数或指数的工具，从原分叉重新导出。";
    }
    if (stage==="read") return "确认下载已完成，文件可读且不超过 128 KiB。请选单条轨迹 JSON，排除本步证据和验收报告。";
    if (stage==="replay") return "从“"+s.caseName+"”重新导出对应轨迹，保留原文件，按上述步号和字段核对快照。";
    if (stage==="match") return "恢复"+describe(s)+"，重新下载原轨迹、照旧回放、重新规划各一份，保留下载文件名并一起复核。";
    if (has(issue,"frame")) return "另开实验室，用“载入轨迹”打开该文件，拖到第 "+issue.frame+" 帧，对照第一栏位置、钥匙和剩余步数。";
    if (has(issue,"observedStep") && has(issue,"step")) return "用“载入轨迹”单独打开该文件，检查动作带和滑杆是否都定位在第 "+issue.step+" 步。";
    return "在新标签页用“载入轨迹”单独打开对应文件，核对终局并再次导出。若问题重复，请保留两次文件和报告。";
  }

  function analyze(report,data,W,digestFor) {
    validateHeader(report,W);
    const withDigests=["016","020"].includes(report.appVersion);
    const knownText=withDigests || ["011","012","013","014","015"].includes(report.appVersion);
    const findings=[], failures=[], warnings=[];
    let references=0;
    const add=(level,title,detail,advice,position=null)=>findings.push({level,title,detail,advice,position});
    const check=(ok,title,detail)=>{
      if (!ok) add("inconsistent",title,detail,"请使用同一页面新导出的原始验收报告，核对分叉后重试。");
    };
    function compare(actual,expected,title) {
      check(actual===expected,title,"报告记录 "+actual+"，核对得到 "+expected+"。");
    }
    const conflictSince=start=>findings.slice(start).some(f=>f.level==="inconsistent");
    if (!knownText) add("unverified","报告来自未验证的版本",
      "实验室版本 "+report.appVersion+"，仅核对已知结构和可用的回放数据。",
      "请用导出报告的实验室核对原始提示，或在本页重新完成验收。");
    check((report.browser.name==="Unknown")===(report.browser.source==="unknown"),
      "浏览器标识与版本来源不符","未知浏览器不应附有已识别的版本信息。");

    // Reconstruct known messages from the records. A positive prefix can also begin a failure message.
    function checkSummary(part,result,label,self) {
      if (!knownText) return;
      let expected;
      if (self) {
        expected=part.items.some(item=>item.id==="init")?"自检未完成，请刷新页面后重试":
          result.passed+" / 6 项通过"+(result.passed===6?
            " · 3 条轨迹，"+result.snapshots+" 个快照一致":"，请查看失败项");
      } else if (part.error) {
        expected=part.error.message;
      } else if (result.reloaded===3) {
        expected="3 / 3 条重新载入一致 · "+result.snapshots+" 个快照 · "+result.exact+" / 3 份字节一致";
      } else {
        const missing=roles.filter(role=>!part.files.some(file=>file.role===role));
        expected=result.reloaded+" / 3 条重新载入一致"+(missing.length?
          " · 缺少"+missing.map(role=>titles[role]).join("、"):" · 请查看失败项");
      }
      compare(part.summary,expected,label+"摘要与明细不符");
    }

    function checkPassed(item,selection,traces,index) {
      const {id}=item, {step,action,layout}=selection;
      if (index>=0) {
        const trace=traces?.[index];
        if (trace) compare(item.snapshots,trace.states.length,"自检 · "+titles[id]+"快照数不符");
      }
      if (!knownText || !traces || id==="init") return;
      let message;
      if (id==="timeline") {
        message=Math.max(...traces.map(tr=>tr.states.length))+" 帧同步 · 重置、单步、播放、暂停、拖动与倍速";
      } else if (id==="replacement") {
        const actual=traces[0].actions[step-1];
        const change=action===actual?"原动作复验":actions[actual]+" 改为 "+actions[action]+
          (traces[1].events[step-1]==="invalid"?" · 无效耗时":"");
        message="第 "+step+" 步 · "+change+" · 原动作复验一致";
      } else if (id==="corrupt") {
        message="已拒绝第 "+step+" 步剩余步数错误的文件，保留原轨迹";
      } else {
        const trace=traces[index];
        message=outcomes[trace.outcome]+" · "+trace.actions.length+" 步 · "+trace.states.length+
          " 个快照 · trace-"+layout+"-"+id+".json 回读一致";
      }
      compare(item.message,message,"自检 · "+titles[id]+"的通过说明与基准不符");
    }
    function validateSelection(s,key) {
      requireField(object(s) && text(s.caseId,64) && text(s.caseName,120) &&
        text(s.layout,20) && has(data.maps,s.layout) && Number.isSafeInteger(s.seed) &&
        counts(s.step) && s.step>=1 && s.step<=data.maps[s.layout].limit && W.actions.includes(s.action),key);
      const sample=data.cases.find(item=>item.id===s.caseId);
      if (sample) {
        check(s.layout===sample.layout && s.seed===sample.trace.seed && s.caseName===sample.name &&
          s.step<=sample.trace.actions.length,key+" 与内置案例不符","请核对地图、种子、案例名和决策步。");
      }
      return sample;
    }
    const selected=validateSelection(report.selection,"selection");

    // The intervention and the frame being inspected are independent. Only pass bounded
    // coordinates to the live lab, never a report-supplied file, element id or URL.
    function positionOf(s,frame=s.step,role=null) {
      return {caseId:s.caseId,step:s.step,action:s.action,frame,role};
    }
    function failure(title,issue,s,traces,role,advice) {
      const track=traces?.[roles.indexOf(role)];
      let detail=locationInfo(issue,track), position=null;
      const frame=issue.frame ?? issue.step;
      if (frame!==undefined && traces) {
        const last=track?.actions.length ?? Math.max(...traces.map(tr=>tr.actions.length));
        if (frame<=last) position=positionOf(s,frame,track?role:null);
        else {
          detail+="。本页基准只到第 "+last+" 帧，无法定位到报告中的位置。";
          advice="核对案例和分叉，确认原文件与报告来自同一次验收，再重新复核。";
        }
      }
      add("failed",title,detail,advice,position);
    }

    function reference(sample,s,self) {
      if (!sample) {
        const external=s.caseId==="import";
        add("unverified",self?"缺少自检基准":"缺少文件基准",
          external?"外部轨迹没有包含在验收报告中。":"当前页面没有“"+s.caseName+"”的回放基准。",
          external?"用“载入轨迹”打开原文件，恢复相同分叉后重新复核三份下载。":
            "请用包含该案例的离线页面导入报告，原页面为 "+report.page+"。");
        return null;
      }
      const preset=s.step===sample.t && s.action===sample.alt;
      if (self) check(preset,"自检分叉不符","预设为第 "+sample.t+" 步"+actions[sample.alt]+"。");
      if (s.step>sample.trace.actions.length || s.layout!==sample.layout) return null;
      const original=W.restore(sample.trace,data.maps);
      const fork=W.branch(original,s.step,s.action,W.graphFor(original.board));
      const traces=[original,fork.suffix,fork.replan];
      if (preset) check(W.same(traces.slice(1).map(W.exportTrace),data.selfCheck?.[sample.id]),
        "本页预设与重算结果不一致","建议使用同一版本的完整报告页面。");
      references++;
      return traces;
    }

    function section(key,self) {
      const start=findings.length;
      const part=report[key], label=self?"自检":"文件复核";
      const result={rows:[],passed:0,reloaded:0,exact:0,snapshots:0,match:false,status:"not_run"};
      if (!self) Object.assign(result,{recordedHashes:0,checkedHashes:0,hashMatches:0});
      requireField(object(part) && (self?["not_run","running","passed","failed"]:
        ["not_run","running","cancelled","passed","failed","warning"]).includes(part.status),key+".status");
      const next=self?"选择内置案例，点击“一键离线自检”，等待六项结束。":
        "保持同一分叉，点击“复核下载文件”，按 Ctrl 一次选中三份轨迹 JSON。";
      if (part.status==="not_run") {
        check(part.matchesCurrent===null && Object.keys(part).length===2,label+"记录冲突","未运行的检查不应有明细。");
        add("incomplete",label+"未运行","报告中没有这项检查的结果。",next);
        result.conflicting=conflictSince(start);
        return result;
      }
      const s=part.selection;
      const sample=validateSelection(s,key+".selection");
      const running=part.status==="running", done=!running && part.status!=="cancelled";
      requireField(typeof part.matchesCurrent==="boolean" && date(part.startedAt) &&
        (running?part.finishedAt===null:date(part.finishedAt) && text(part.summary)),key+" 时间或汇总");
      const end=Date.parse(part.finishedAt ?? report.exportedAt);
      check(Date.parse(part.startedAt)<=end && end<=Date.parse(report.exportedAt),
        label+"时间顺序异常","开始、完成与导出时间先后不符，请检查本机时钟。");
      const equal=sameSelection(s,report.selection);
      // Two different imported files can have indistinguishable public metadata.
      if (!equal || s.caseId!=="import") compare(part.matchesCurrent,equal,label+"分叉标记不符");
      result.match=equal && part.matchesCurrent;
      if (!result.match) add("incomplete",label+"与导出时的分叉不同",describe(s)+
        (s.caseId==="import"?"。同名外部轨迹可能来自不同文件。":"。"),
        self?"自检使用预设分叉。若要核对同一分叉，请选回预设后完成两项检查再导出。":
          "在导出时的案例和动作下重新下载三条轨迹，再用“复核下载文件”一起检查。",
        sample?positionOf(s):null);
      if (!done) add("incomplete",label+states[part.status],
        running?"导出时检查尚未结束。":"读取期间收起了面板或切换了分叉。",next+" 完成后再导出报告。");
      const traces=reference(sample,s,self);
      const before=failures.length;
      if (self) inspectSelf(part,result,traces,done);
      else inspectFiles(part,result,traces,done);
      compare(part.snapshots,result.snapshots,label+"快照总数不符");
      if (done) checkSummary(part,result,label,self);
      result.status=!done?part.status:failures.length>before?"failed":
        !result.allPresent?"incomplete":!self && warnings.length?"warning":"passed";
      compare(part.status,result.status,label+"状态与明细不符");
      result.conflicting=conflictSince(start);
      return result;
    }

    function inspectSelf(c,out,traces,done) {
      requireField(["preset","default"].includes(c.source) && list(c.items,7) &&
        counts(c.passed) && counts(c.total) && counts(c.snapshots),"selfCheck");
      compare(c.total,tests.length,"自检总项数不符");
      const seen=new Set();
      for (const item of c.items) {
        const start=findings.length;
        requireField(object(item) && [...tests,"init"].includes(item.id) && text(item.title,50) &&
          ["passed","failed"].includes(item.status) && text(item.message),"selfCheck.items");
        const {id,status}=item, title=titles[id], index=roles.indexOf(id);
        check(!seen.has(id) && item.title===title,"自检项目不符",title+"重复出现或标题不符。");
        seen.add(id);
        if (status==="failed") {
          failures.push({source:"selfCheck",...item});
          failure("自检 · "+title,item,c.selection,traces,id,selfAdvice(id,c.selection));
        } else {
          out.passed++;
          check(id!=="init" && (index>=0 || !has(item,"snapshots")) &&
            !["error","step","observedStep","frame","fields"].some(k=>has(item,k)),
            "自检条目冲突",title+"标为通过，但记录中存在不属于这项结果的字段。");
          if (index>=0) {
            requireField(counts(item.snapshots),"selfCheck.items.snapshots");
            out.snapshots+=item.snapshots;
          }
          checkPassed(item,c.selection,traces,index);
        }
        out.rows.push({status:conflictSince(start)?"inconsistent":status,title,detail:item.message});
      }
      if (done && !seen.has("init")) {
        const missing=tests.filter(id=>!seen.has(id));
        check(!missing.length,"缺少自检项目",missing.map(id=>titles[id]).join("、"));
      }
      compare(c.passed,out.passed,"自检通过数不符");
      out.allPresent=c.items.length===tests.length && tests.every(id=>seen.has(id));
    }

    function inspectFiles(r,out,traces,done) {
      requireField(r.source==="selected_files" && list(r.files,3) && counts(r.selectedCount) &&
        counts(r.reloaded) && counts(r.snapshots) && counts(r.byteMatches),"fileReview");
      const seen=new Set(), positions=new Set();
      if (has(r,"error")) {
        const detail=locationInfo(r.error);
        failures.push({source:"fileReview",id:"batch",...r.error});
        add("failed","文件复核 · 整组未完成",detail,r.selectedCount===3?
          "重新打开同一版本的报告，恢复分叉后再次选择三个文件。":
          "按 Ctrl 一次选择原轨迹、照旧回放、重新规划各一份，排除验收报告和本步证据。");
      } else if (done) {
        compare(r.selectedCount,3,"选择的文件数异常");
        compare(r.files.length,3,"文件明细数量异常");
      }
      for (const file of r.files) {
        const start=findings.length;
        requireField(object(file) && [...roles,"unknown"].includes(file.role) && text(file.name,260) &&
          typeof file.nameRedacted==="boolean" && counts(file.sizeBytes) && counts(file.snapshots) &&
          [1,2,3].includes(file.selectionIndex) && ["failed","warning","passed"].includes(file.status) &&
          ["passed","failed","not_run"].includes(file.reload) &&
          [true,false,null].includes(file.byteIdentical),"fileReview.files");
        const {role,selectionIndex,stage}=file, label=titles[role], title=label+" · 文件 "+selectionIndex;
        const ref={source:"fileReview",id:role,selectionIndex};
        const expected=traces?.[roles.indexOf(role)];
        check(!positions.has(selectionIndex),"文件序号重复",title);
        positions.add(selectionIndex);
        if (file.reload!=="passed" || has(file,"error") || file.status==="failed") {
          check(!has(file,"sha256"),title+"的文件摘要异常","未成功重载的轨迹不应记录文件摘要。");
          requireField(["read","replay","match","reload"].includes(stage),"fileReview.files.stage");
          requireField(object(file.error),"fileReview.files.error");
          failures.push({...ref,stage,...file.error});
          check(file.status==="failed" && file.byteIdentical===null && file.snapshots===0 &&
            file.reload===(stage==="reload"?"failed":"not_run"),title+"的失败标记冲突","重新载入、快照或字节结果不符。");
          const phase={read:"读取",replay:"快照重放",match:"分叉匹配",reload:"重新载入"};
          failure(title+" · "+phase[stage],file.error,r.selection,traces,role,fileAdvice(stage,file.error,r.selection));
          out.rows.push({title,status:"failed",detail:file.name+" · "+file.error.message});
          continue;
        }
        requireField(counts(file.actionCount) && text(file.outcome,24) && has(outcomes,file.outcome),
          "fileReview.files.actionCount / outcome");
        check(roles.includes(role) && !seen.has(role),"文件角色重复或未知",title);
        check(!has(file,"stage"),title+"的重载状态冲突","已通过的文件仍记录了失败阶段。");
        seen.add(role);
        const named=/^trace-(short|medium|long)-(original|suffix|plan)(?: *\(\d+\))*\.json$/i.exec(file.name);
        check(file.nameRedacted ? file.name==="file-"+selectionIndex :
          named && named[1].toLowerCase()===r.selection.layout && named[2].toLowerCase()===role,
          title+"的文件名与角色不符",file.name);
        check(file.actionCount>0 && file.actionCount<=data.maps[r.selection.layout].limit &&
          file.snapshots===file.actionCount+1,title+"的动作与快照数不符","含起点的快照应比动作多一个。");
        check(file.sizeBytes>0 && file.sizeBytes<=131072 && typeof file.byteIdentical==="boolean",
          title+"的文件信息不符","文件大小或字节比较记录异常。");
        const recorded=typeof file.sha256==="string" && /^[0-9a-f]{64}$/.test(file.sha256);
          if (knownText) check(withDigests ? recorded || file.sha256===null : !has(file,"sha256"),
          title+"的文件摘要格式与版本不符","请使用对应版本直接导出的原始报告。");
        if (recorded) out.recordedHashes++;
        if (expected) {
          compare(file.actionCount,expected.actions.length,title+"的动作数与基准不符");
          compare(file.outcome,expected.outcome,title+"的结局与基准不符");
          if (file.byteIdentical || recorded) {
            const reference=new Blob([JSON.stringify(W.exportTrace(expected),null,2)+"\n"]);
            if (file.byteIdentical) compare(file.sizeBytes,reference.size,title+"的字节数与基准不符");
            const digest=recorded && digestFor?.(file,reference);
            if (digest) {
              out.checkedHashes++;
              const equal=digest===file.sha256;
              check(equal===file.byteIdentical,title+"的文件摘要与字节结论不符",
                "根据本页回放重新导出的文件摘要与报告中的字节比较结果矛盾。");
              if (equal) out.hashMatches++;
            }
          }
        }
        out.snapshots+=file.snapshots;
        out.reloaded++;
        const status=file.byteIdentical?"passed":"warning";
        compare(file.status,status,title+"的字节状态冲突");
        if (file.byteIdentical) out.exact++;
        else {
          const message="数据一致，重新导出的字节不同";
          warnings.push({...ref,stage:"bytes",message});
          add("warning",title+" · 字节差异",message+"。","选取未经编辑的下载原件，检查缩进、换行或字段顺序，再复核三份文件。");
        }
        const conflict=conflictSince(start);
        out.rows.push({title,status:conflict?"inconsistent":status,detail:file.name+" · "+outcomes[file.outcome]+" · "+
          file.actionCount+" 步 · "+file.snapshots+" 个快照"+(conflict?"":" · 重载一致")});
      }
      compare(r.reloaded,out.reloaded,"文件重载通过数不符");
      compare(r.byteMatches,out.exact,"字节一致数不符");
      out.allPresent=r.selectedCount===3 && positions.size===3 && roles.every(role=>seen.has(role));
    }

    const self=section("selfCheck",true), review=section("fileReview",false);
    function verifyIssues(given,expected,label) {
      const keys=["source","id","selectionIndex","stage","status","title","message","step","observedStep","frame","fields"];
      const same=(a,b)=>object(b) && keys.every(k=>W.same(a[k],b[k]));
      check(given.length===expected.length && expected.every(item=>given.some(entry=>same(item,entry))),
        label+"清单不符","请以分项记录为线索，核实"+label+"位置和原因。");
    }
    verifyIssues(report.failures,failures,"失败");
    verifyIssues(report.warnings,warnings,"警告");
    const complete=[self,review].every(part=>part.match && ["passed","warning"].includes(part.status));
    const derived=failures.length?"failed":!complete?"incomplete":warnings.length?"warning":"passed";
    compare(report.status,derived,"总状态与明细不符");
    if (report.protocol!=="file:") add("unverified","未记录为文件直开",
      "报告打开方式为 "+report.protocol,"请在 Edge 直接打开本机 HTML，再运行检查以验证离线使用。");
    const status=findings.some(f=>f.level==="inconsistent")?"inconsistent":
      derived==="passed" && findings.some(f=>f.level==="unverified")?"unverified":derived;
    const order=["inconsistent","failed","warning","incomplete","unverified"];
    findings.sort((a,b)=>order.indexOf(a.level)-order.indexOf(b.level));
    const position=selected && knownText && report.protocol==="file:" && status!=="inconsistent"
      ? positionOf(report.selection):null;
    if (!position) for (const issue of findings) issue.position=null;
    return {status,derived,self,review,references,findings,position};
  }
  // Validate the structure first. Hash only reconstructed local reference bytes,
  // never arbitrary parts of an imported report. A format warning need not match.
  async function audit(report,data,W,hash) {
    const references=new Map();
    const result=analyze(report,data,W,(file,reference)=>{references.set(file,reference);});
    if (!hash || !result.position || !references.size) return result;
    const digests=new Map();
    for (const [file,reference] of references) {
      const value=await hash(await reference.arrayBuffer());
      if (value) digests.set(file,value);
    }
    return digests.size?analyze(report,data,W,file=>digests.get(file)):result;
  }
  function explainFile(file,reference,selection) {
    return locationInfo(file.error,reference)+"　建议　"+fileAdvice(file.stage,file.error,selection);
  }
  return {analyze,audit,describe,states,sameSelection,explainFile};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabReportAnalysis;
