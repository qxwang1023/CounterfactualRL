/* Exercise the user-facing download handler with synthetic browser metadata. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const sha256=bytes=>require("node:crypto").createHash("sha256").update(bytes).digest("hex");

const edge=()=>({
  userAgent:"Mozilla/5.0 (private) Chrome/120.0.0.0 Safari/537.36 Edg/121.0.0.0",
  userAgentData:{getHighEntropyValues:async fields=>{
    assert.deepEqual(fields,["fullVersionList"]);
    return {fullVersionList:[{brand:"Chromium",version:"120.1.2.3"},
      {brand:"Microsoft Edge",version:"121.4.5.6"}]};
  }}
});

function create({el,change,click,captureTrace,data,directory,page,run,setFault,download,failDownload,importer}) {
  const picker=el("reviewFiles");
  const select=files=>picker.onchange({target:{files}});
  const asFile=(name,bytes)=>new File([bytes],name,{type:"application/json"});
  const read=async (label,retestFiles)=>{
    const {name,blob}=download();
    assert.match(name,/^acceptance-\d{8}-\d{6}-\d{3}\.json$/);
    assert.equal(blob.type,"application/json;charset=utf-8");
    assert.ok(el("acceptanceNotice").textContent.includes(name));
    const raw=await blob.text();
    assert.ok(raw.endsWith("\n"));
    assert.doesNotMatch(raw,/private|secret|file:\/\/|Mozilla|"(board|states|actions|policies|draws|stack)"\s*:/i);
    const report=JSON.parse(raw);
    assert.equal(report.schema,"counterfactualrl.acceptance/1");
    assert.match(report.appVersion,/^\d{3}$/);
    assert.equal(report.environment,"keys/1");
    assert.equal(report.page,page+".html");
    assert.equal(report.protocol,"file:");
    assert.equal(new Date(report.exportedAt).toISOString(),report.exportedAt);
    let bytes=blob;
    if (directory && label) {
      const dir=path.join(directory,"simulated-acceptance");
      fs.mkdirSync(dir,{recursive:true});
      const target=path.join(dir,label+".json");
      fs.writeFileSync(target,Buffer.from(await blob.arrayBuffer()),{flag:"wx"});
      bytes=fs.readFileSync(target);
      assert.deepEqual(JSON.parse(bytes.toString("utf8")),report);
    }
    await importer.roundTrip(report,asFile(name,bytes),label,retestFiles);
    return report;
  };
  async function initial() {
    const report=await read();
    assert.equal(report.status,"incomplete");
    assert.equal(report.selfCheck.status,"not_run");
    assert.equal(report.fileReview.status,"not_run");
    assert.deepEqual(report.failures,[]);
    assert.equal(report.selection.caseId,data.initial);
    assert.match(el("acceptanceNotice").textContent,/未运行/);
    if (page==="index") {
      await importer.archived();
      const after=await read();
      assert.deepEqual(after.selfCheck,report.selfCheck);
      assert.deepEqual(after.fileReview,report.fileReview);
      assert.deepEqual(after.selection,report.selection);
      assert.deepEqual(after.failures,[]);
      assert.deepEqual(after.warnings,[]);
    }
    if (page==="manual") {
      const job=el("selfCheck").click();
      const running=await read("running");
      assert.equal(running.status,"incomplete");
      assert.equal(running.selfCheck.status,"running");
      assert.equal(running.selfCheck.finishedAt,null);
      await job;
      const partial=await read("self-only");
      assert.equal(partial.status,"incomplete");
      assert.equal(partial.selfCheck.status,"passed");
      assert.equal(partial.fileReview.status,"not_run");
    }
  }
  async function passed(sample,total,downloaded) {
    assert.equal(el("reviewPanel").hidden,true);
    assert.equal(el("checkPanel").hidden,true);
    const report=await read(page==="index" ? sample.id : null);
    const {selfCheck:check,fileReview:review}=report;
    assert.equal(report.status,"passed");
    assert.deepEqual(report.failures,[]);
    assert.deepEqual(report.warnings,[]);
    assert.deepEqual(report.browser,{name:"Microsoft Edge",version:"121.4.5.6",source:"fullVersionList"});
    assert.deepEqual(report.selection,{caseId:sample.id,caseName:sample.name,layout:sample.layout,
      seed:sample.trace.seed,step:sample.t,action:sample.alt});
    for (const section of [check,review]) {
      assert.equal(section.status,"passed");
      assert.equal(section.matchesCurrent,true);
      assert.deepEqual(section.selection,report.selection);
      assert.ok(Date.parse(section.startedAt)<=Date.parse(section.finishedAt));
      assert.equal(section.snapshots,total);
    }
    assert.equal(check.source,"preset");
    assert.equal(check.passed,6);
    assert.equal(check.items.length,6);
    assert.deepEqual(check.items.map(r=>r.id),["timeline","replacement","original","suffix","plan","corrupt"]);
    assert.ok(check.items.every(r=>r.status==="passed" && r.message));
    assert.equal(review.source,"selected_files");
    assert.equal(review.selectedCount,3);
    assert.equal(review.reloaded,3);
    assert.equal(review.byteMatches,3);
    assert.deepEqual(review.files.map(f=>f.role),["original","suffix","plan"]);
    assert.deepEqual(review.files.map(f=>f.selectionIndex),[2,3,1]);
    for (const [i,source] of downloaded.entries()) {
      assert.equal(review.files[i].sha256,sha256(Buffer.from(await source.arrayBuffer())));
    }
    const traces=[sample.trace,...data.selfCheck[sample.id]];
    review.files.forEach((file,i)=>{
      assert.equal(file.name,"trace-"+sample.layout+"-"+file.role+".json");
      assert.ok(file.sizeBytes>0 && !file.nameRedacted);
      assert.equal(file.status,"passed");
      assert.equal(file.reload,"passed");
      assert.equal(file.byteIdentical,true);
      assert.equal(file.snapshots,traces[i].states.length);
      assert.equal(file.actionCount,traces[i].actions.length);
      const terminal=traces[i].states.at(-1).status;
      assert.equal(file.outcome,terminal==="live"?"unfinished":terminal);
    });
  }

  async function fork(sample,t,action,size,files) {
    assert.equal(files.length,3);
    const report=await read(null,files);
    const preset=t===sample.t && action===sample.alt;
    assert.equal(report.status,preset?"passed":"incomplete");
    assert.equal(report.selfCheck.matchesCurrent,preset);
    assert.equal(report.selection.caseId,sample.id);
    assert.equal(report.selection.step,t);
    assert.equal(report.selection.action,action);
    assert.equal(report.fileReview.matchesCurrent,true);
    assert.deepEqual(report.fileReview.selection,report.selection);
    assert.equal(report.fileReview.snapshots,size);
    assert.equal(report.fileReview.byteMatches,3);
    assert.equal(report.fileReview.status,"passed");
    for (const record of report.fileReview.files) {
      const source=files[record.selectionIndex-1];
      assert.equal(record.sha256,sha256(Buffer.from(await source.arrayBuffer())));
    }
    assert.deepEqual(report.failures,[]);
  }
  async function failures() {
    change("example","wrong");
    const files=[];
    for (let i=0;i<3;i++) {
      const {name,bytes}=await captureTrace("short",i,()=>click("tracks","download",String(i)));
      files.push(asFile(name,bytes));
    }
    const [a,b,c]=files;
    const plan=JSON.parse(await c.text());
    setFault("next");
    await run(["时间轴"]);
    const timeline=await read("timeline-failure");
    assert.equal(timeline.failures[0].id,"timeline");
    assert.equal(timeline.failures[0].frame,1);
    setFault("action");
    await run(["动作替换"]);
    const action=await read("replacement-failure");
    assert.equal(action.failures[0].id,"replacement");
    assert.equal(action.failures[0].step,2);
    setFault("tamper");
    await run(["重新规划"]);
    const bad=structuredClone(plan);
    bad.states[0].left++;
    await select([a,b,asFile(c.name,JSON.stringify(bad))]);
    const failed=await read("two-failures");
    assert.equal(failed.status,"failed");
    assert.equal(failed.selfCheck.passed,5);
    assert.equal(failed.fileReview.status,"failed");
    assert.equal(failed.fileReview.reloaded,2);
    assert.equal(failed.fileReview.files[2].reload,"not_run");
    assert.equal(failed.fileReview.files[2].byteIdentical,null);
    assert.equal(Object.hasOwn(failed.fileReview.files[2],"sha256"),false);
    assert.deepEqual(failed.failures.map(f=>[f.source,f.id,f.step]),
      [["selfCheck","plan",5],["fileReview","plan",0]]);
    assert.deepEqual(failed.failures[0].fields,["left"]);
    assert.deepEqual(failed.failures[1].fields,["left"]);
    assert.match(failed.failures[1].message,/第 0 步/);
    failDownload();
    assert.deepEqual((await read()).failures,failed.failures);
    setFault(null);
    await run();
    await select([a,b,asFile("secret.json",JSON.stringify(plan))]);
    const warned=await read("format-warning");
    assert.equal(warned.status,"warning");
    assert.equal(warned.fileReview.byteMatches,2);
    assert.equal(warned.fileReview.files[2].status,"warning");
    assert.equal(warned.fileReview.files[2].nameRedacted,true);
    assert.equal(warned.fileReview.files[2].reload,"passed");
    assert.equal(warned.fileReview.files[2].byteIdentical,false);
    assert.equal(warned.fileReview.files[2].sha256,sha256(JSON.stringify(plan)));
    assert.equal(warned.warnings.length,1);
    assert.deepEqual(warned.failures,[]);
    await select([a,c]);
    const short=await read();
    assert.equal(short.status,"failed");
    assert.equal(short.fileReview.selectedCount,2);
    assert.deepEqual(short.fileReview.files,[]);
    assert.match(short.failures[0].message,/恰好 3 个/);
    setFault("frame");
    await select(files);
    const stale=await read("wrong-frame");
    assert.equal(stale.fileReview.files[2].reload,"failed");
    assert.equal(stale.failures[0].frame,5);
    setFault("position");
    await select(files);
    const misplaced=await read();
    assert.equal(misplaced.failures[0].stage,"reload");
    assert.equal(misplaced.failures[0].step,2);
    assert.equal(misplaced.failures[0].observedStep,1);
    setFault(null);
    await select([a,b,asFile("secret.json","{ secret ")]);
    const invalid=await read();
    assert.equal(invalid.failures[0].stage,"read");
    assert.equal(invalid.failures[0].selectionIndex,3);
    assert.equal(invalid.fileReview.files[2].nameRedacted,true);
    assert.equal(Object.hasOwn(invalid.fileReview.files[2],"sha256"),false);
    const raw=JSON.stringify(JSON.parse(await c.text()));
    const allowed=window.crypto;
    window.crypto={subtle:{digest:async()=>{throw Error("permission");}}};
    try {
      await select(files);
      assert.match(el("reviewNote").textContent,/未能生成/);
      const limited=await read();
      assert.equal(limited.status,"passed");
      assert.ok(limited.fileReview.files.every(f=>f.sha256===null));
    } finally { window.crypto=allowed; }
    for (const token of ['"l\\u0065ft":14,"left":11','"left":11.00000000000000001']) {
      await select([a,b,asFile(c.name,raw.replace('"left":11',token))]);
      const ambiguous=await read();
      assert.equal(ambiguous.status,"failed");
      const problem=ambiguous.failures[0];
      assert.equal(problem.id,"plan");
      assert.equal(problem.stage,"read");
      assert.equal(problem.step,5);
      assert.deepEqual(problem.fields,["left"]);
      assert.match(problem.message,/重复字段|整数/);
    }
    await select([a,b,asFile("trace-short-suffix (1).json",b)]);
    const duplicate=await read();
    assert.equal(duplicate.fileReview.reloaded,1);
    assert.equal(duplicate.failures.length,2);
    assert.ok(duplicate.failures.every(f=>f.id==="suffix" && f.stage==="match"));
    await select(files);
    const retried=await read();
    assert.equal(retried.status,"passed");
    assert.deepEqual(retried.failures,[]);
    click("choices","a","S");
    const changed=await read();
    assert.equal(changed.status,"incomplete");
    assert.equal(changed.fileReview.matchesCurrent,false);
    assert.equal(changed.fileReview.selection.action,"N");
    assert.equal(changed.selection.action,"S");
    const sameTracks=[];
    for (let i=0;i<3;i++) {
      const {name,bytes}=await captureTrace("short",i,()=>click("tracks","download",String(i)));
      sameTracks.push(asFile(name.replace(".json"," (2).json"),bytes));
    }
    await select(sameTracks.reverse());
    const split=await read("other-fork");
    assert.equal(split.status,"incomplete");
    assert.equal(split.selfCheck.matchesCurrent,false);
    assert.equal(split.fileReview.matchesCurrent,true);
    assert.equal(split.fileReview.status,"passed");
    assert.ok(split.fileReview.files.every(file=>file.name.endsWith(" (2).json")));
    change("example","detour");
    assert.equal((await read()).selfCheck.matchesCurrent,false);
    change("example","wrong");
    let release;
    const pending=select([{name:c.name,size:c.size,text:()=>new Promise(resolve=>{release=resolve;})},a,b]);
    assert.equal(typeof release,"function");
    assert.equal((await read()).fileReview.status,"running");
    el("closeReview").click();
    assert.equal((await read()).fileReview.status,"cancelled");
    await select(files);
    release("bad"); await pending;
    assert.equal((await read()).status,"passed");
    el("closeReview").click();
    el("closeCheck").click();
    process.stdout.write("acceptance JSON OK: failed, warning, retry, changed fork, cancellation and privacy\n");
  }
  async function imported() {
    const report=await read("external");
    assert.equal(report.selection.caseId,"import");
    assert.equal(report.selfCheck.source,"default");
    assert.equal(report.selfCheck.selection.caseId,data.initial);
    assert.equal(report.selfCheck.matchesCurrent,false);
    assert.equal(report.fileReview.selection.caseId,"import");
    assert.equal(report.fileReview.matchesCurrent,false,"two distinct imports shared their results");
    assert.equal(report.status,"incomplete");
  }
  return {initial,passed,failures,imported,fork};
}
module.exports={create,edge};
