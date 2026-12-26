/* Analyze real exporter output, including older directories supplied on the command line. */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const W=require("../web/engine.js");
const {analyze}=require("../web/report-analysis.js");

function verify(report,data) {
  const before=JSON.stringify(report);
  const result=analyze(report,data,W);
  assert.equal(JSON.stringify(report),before);
  assert.equal(result.derived,report.status);
  assert.equal(result.status,report.status,JSON.stringify(result.findings));
  assert.equal(result.self.passed,report.selfCheck.passed ?? 0);
  assert.equal(result.review.reloaded,report.fileReview.reloaded ?? 0);
  assert.equal(result.review.exact,report.fileReview.byteMatches ?? 0);
  assert.equal(result.self.snapshots,report.selfCheck.snapshots ?? 0);
  assert.equal(result.review.snapshots,report.fileReview.snapshots ?? 0);
  assert.equal(result.findings.filter(f=>f.level==="failed").length,report.failures.length);
  assert.equal(result.findings.filter(f=>f.level==="warning").length,report.warnings.length);
  const selection=report.selection;
  if (data.cases.some(c=>c.id===selection.caseId)) {
    assert.deepEqual(result.position,{caseId:selection.caseId,step:selection.step,action:selection.action,
      frame:selection.step,role:null});
  } else assert.equal(result.position,null);
  if (result.status==="passed") assert.equal(result.references,2);
  else assert.ok(result.findings.length);
  for (const issue of result.findings) {
    assert.ok(issue.title && issue.detail && issue.advice);
    assert.doesNotMatch(issue.title+issue.detail+issue.advice,/undefined|\[object Object\]/);
  }
  const output=JSON.stringify(result.findings);
  if (report.failures.length===2 && report.failures.every(f=>f.fields?.includes("left")) &&
      report.selection.caseId==="wrong" && report.failures.map(f=>f.step).join(",")==="5,0") {
    assert.ok(result.findings.some(f=>f.detail.includes("第 5 步") && f.detail.includes("left = 11")));
    assert.ok(result.findings.some(f=>f.detail.includes("第 0 步（起点）") && f.detail.includes("left = 16")));
    assert.deepEqual(result.findings.filter(f=>f.level==="failed").map(f=>f.position),[
      {caseId:"wrong",step:2,action:"N",frame:5,role:"plan"},
      {caseId:"wrong",step:2,action:"N",frame:0,role:"plan"}]);
  }
  if (report.selfCheck.status==="not_run") assert.match(output,/一键离线自检/);
  if (report.fileReview.status==="not_run") assert.match(output,/复核下载文件/);
  if (report.fileReview.status==="cancelled") assert.match(output,/中断/);
  if (report.fileReview.status==="running") assert.match(output,/进行中/);
  if (report.warnings.length) assert.match(output,/缩进|换行/);
  for (const f of report.failures) {
    if (f.step!==undefined) assert.ok(output.includes("第 "+f.step+" 步"));
    if (f.frame!==undefined) assert.ok(output.includes("第 "+f.frame+" 帧"));
    if (f.observedStep!==undefined) assert.ok(output.includes("实际第 "+f.observedStep+" 步"));
    if (f.fields?.includes("left")) assert.match(output,/剩余步数/);
    if (f.id==="timeline") assert.match(output,/下一步/);
    if (f.id==="replacement") assert.match(output,/替代动作/);
    if (f.stage==="match") assert.match(output,/各一份/);
    if (f.stage==="replay") assert.match(output,/重新导出/);
    if (f.stage==="reload") assert.match(output,/载入轨迹/);
    if (f.id==="batch") assert.match(output,/Ctrl/);
  }
  return result;
}

function checkCorruption(base,data) {
  const change=edit=>{const r=structuredClone(base);edit(r);return r;};
  const wrong=[
    r=>{r.status="failed";},
    r=>{r.selfCheck.passed=4;},
    r=>{r.selfCheck.summary="0 / 6 项通过，请查看失败项";},
    r=>{r.selfCheck.items[0].message="99 帧同步 · 重置和播放";},
    r=>{r.selfCheck.items[1].message="第 1 步 · 向上改为向下";},
    r=>{r.selfCheck.items[1].message="第 2 步 · 向上 改为 向下 · 原动作复验一致";},
    r=>{r.selfCheck.items[0].message="时间轴未同步";},
    r=>{r.selfCheck.items[0].message="11 帧同步失败";},
    r=>{r.selfCheck.items[0].message+="，末帧并未停止";},
    r=>{r.selfCheck.items[1].message="第 2 步 · 向下 改为 向上 · 无效耗时 · 原动作复验一致";},
    r=>{r.selfCheck.items[1].message="第 2 步 · 向下 改为 向上 · 替换失败 · 原动作复验一致";},
    r=>{r.selfCheck.items[2].message="卡门 · 8 步 · 9 个快照不一致 · trace-short-original.json 回读一致";},
    r=>{r.selfCheck.items[5].message="已拒绝第 2 步正确文件";},
    r=>{r.selfCheck.summary="6 / 6 项通过 · 3 条轨迹，29 个快照不一致";},
    r=>{r.selfCheck.summary+="，其实只有 2 项通过";},
    r=>{r.fileReview.summary="3 / 3 项通过 · 29 个快照 · 3 / 3 份字节一致";},
    r=>{r.fileReview.summary+="，重载失败";},
    r=>{r.browser.name="Unknown";},
    r=>{r.selfCheck.items[5].message="未能识别被改写的快照";},
    r=>{r.selfCheck.items[2].message=r.selfCheck.items[2].message.replace("original","suffix");},
    r=>{r.selfCheck.items[0].snapshots=29;},
    r=>{r.selfCheck.summary="6 / 6 项通过 · 2 条轨迹，29 个快照一致";},
    r=>{r.fileReview.summary="重载失败，请查看失败项";},
    r=>{r.selfCheck.items[2].message="成功 · 8 步 · 9 个快照";},
    r=>{r.selfCheck.items[1].frame=2;},
    r=>{r.selfCheck.items.pop();},
    r=>{r.selfCheck.items[3].id="original";},
    r=>{r.selfCheck.items[2].snapshots++; r.selfCheck.snapshots++;},
    r=>{r.fileReview.files[0].byteIdentical=false;},
    r=>{r.fileReview.files[1].stage="read";},
    r=>{r.fileReview.files[1].role="plan";},
    r=>{r.fileReview.files[1].selectionIndex=r.fileReview.files[2].selectionIndex;},
    r=>{r.fileReview.files[2].outcome="timeout";},
    r=>{r.fileReview.files[2].actionCount--;r.fileReview.files[2].snapshots--;r.fileReview.snapshots--;},
    r=>{r.fileReview.files[1].sizeBytes++;},
    r=>{r.fileReview.files[1].name="trace-long-plan.json";},
    r=>{r.fileReview.selectedCount=2;},
    r=>{r.fileReview.summary="3 / 3 条重新载入一致 · 99 个快照 · 3 / 3 份字节一致";},
    r=>{r.fileReview.summary="3 / 3 条重新载入一致 · 29 个快照 · 1 / 3 份字节一致";},
    r=>{r.fileReview.byteMatches=0;},
    r=>{r.fileReview.snapshots++;},
    r=>{r.fileReview.selection.action="S";},
    r=>{r.selfCheck.matchesCurrent=false;},
    r=>{r.selfCheck.selection.step=1;},
    r=>{r.selection.seed++;r.selfCheck.selection.seed++;r.fileReview.selection.seed++;},
    r=>{r.selfCheck.startedAt="2099-01-01T00:00:00.000Z";},
    r=>{r.selfCheck.startedAt="+010000-01-01T00:00:00.000Z";},
    r=>{r.fileReview.startedAt=r.fileReview.finishedAt="+010000-01-01T00:00:00.000Z";},
    r=>{r.warnings.push({source:"fileReview",id:"plan"});},
    r=>{r.failures.push({id:"plan",source:"selfCheck"});},
    r=>{r.fileReview.status="not_run";r.fileReview.matchesCurrent=null;},
    r=>{r.selfCheck.status="failed";}
  ];
  for (const edit of wrong) {
    const result=analyze(change(edit),data,W);
    assert.equal(result.status,"inconsistent",String(edit));
    assert.equal(result.position,null);
    assert.ok(!result.findings.some(f=>f.position));
    assert.ok(result.findings.some(f=>f.level==="inconsistent" && f.advice),String(edit));
  }
  for (const invalid of [null,[],{},base.selection,change(r=>{r.schema="future/3";}),
    change(r=>{r.environment="other";}),change(r=>{delete r.fileReview;}),
    change(r=>{r.selfCheck.items="6";}),change(r=>{r.fileReview.files[0]=null;}),
    change(r=>{r.selection.step=-2;}),change(r=>{r.selection.action="__proto__";}),
    change(r=>{r.browser.name={};}),change(r=>{r.selfCheck.passed="6";}),
    change(r=>{r.fileReview.files[0].byteIdentical=1;}),change(r=>{r.exportedAt="invalid";}),
    change(r=>{r.failures=new Array(4096).fill({});})]) {
    assert.throws(()=>analyze(invalid,data,W),/报告|格式|版本|字段|环境/);
  }
  const missing=analyze(base,{...data,cases:[]},W);
  assert.equal(missing.status,"unverified");
  assert.equal(missing.position,null);
  assert.equal(missing.references,0);
  assert.equal(analyze(change(r=>{r.selfCheck.items.pop();}),data,W).derived,"incomplete");
  assert.equal(analyze(change(r=>{r.fileReview.files.pop();}),data,W).derived,"incomplete");
  assert.equal(analyze(change(r=>{r.protocol="https:";}),data,W).status,"unverified");
  const future=analyze(change(r=>{r.appVersion="999";}),data,W);
  assert.equal(future.status,"unverified");
  assert.equal(future.position,null);
  assert.ok(future.findings.some(f=>f.level==="unverified" && f.detail.includes("999")));
  const contradictoryText=analyze(change(r=>{r.selfCheck.items[0].message="11 帧同步失败";}),data,W);
  assert.equal(contradictoryText.self.rows[0].status,"inconsistent");
  assert.equal(contradictoryText.self.rows[1].status,"passed");
  assert.equal(contradictoryText.self.conflicting,true);
  assert.equal(contradictoryText.review.conflicting,false);
  const altered=change(r=>{
    const item=r.selfCheck.items[0];
    item.status="failed"; item.frame=0; item.message="未跳到第 0 帧";
  });
  const contradicted=analyze(altered,data,W);
  assert.equal(contradicted.status,"inconsistent");
  assert.equal(contradicted.derived,"failed");
  assert.ok(contradicted.findings.some(f=>f.level==="failed" && f.detail.includes("第 0 帧")));
  assert.ok(!contradicted.findings.some(f=>f.position));
  const failed=structuredClone(altered);
  const c=failed.selfCheck;
  c.passed=5;
  c.status=failed.status="failed";
  c.summary="5 / 6 项通过，请查看失败项";
  const failureAt=frame=>{
    c.items[0].frame=frame;
    c.items[0].message="未跳到第 "+frame+" 帧";
    failed.failures=[{source:"selfCheck",...c.items[0]}];
    return analyze(failed,data,W);
  };
  const origin=failureAt(0);
  assert.equal(origin.status,"failed");
  assert.deepEqual(origin.findings[0].position,{caseId:"wrong",step:2,action:"N",frame:0,role:null});
  assert.equal(failureAt(10).findings[0].position.frame,10);
  assert.ok(!failureAt(11).findings.some(f=>f.position),"do not clamp out-of-range diagnostics");
  const elsewhere=failureAt(1);
  failed.selection.action="W";
  c.matchesCurrent=failed.fileReview.matchesCurrent=false;
  const stale=analyze(failed,data,W);
  assert.equal(stale.position.action,"W");
  assert.deepEqual(stale.findings.find(f=>f.level==="failed").position,elsewhere.findings[0].position);
  return wrong.length;
}

if (require.main===module) {
  const dir=process.argv[2];
  assert.ok(dir,"pass the simulated-acceptance directory produced with --save-traces");
  const html=fs.readFileSync("report/index.html","utf8");
  const data=JSON.parse(html.split('id="payload">')[1].split("</script>")[0]);
  let count=0,mutations=0;
  for (const name of fs.readdirSync(dir).filter(n=>n.endsWith(".json"))) {
    const report=JSON.parse(fs.readFileSync(path.join(dir,name),"utf8"));
    verify(report,data);
    if (name==="wrong.json") mutations=checkCorruption(report,data);
    count++;
  }
  assert.ok(count && mutations);
  process.stdout.write(count+" exported reports OK, "+mutations+" contradictions detected, malformed inputs rejected\n");
}
module.exports={verify,checkCorruption};
