/* Round trips through the independent file picker, without mutating the live replay. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {verify,checkCorruption}=require("./check_report_analysis.js");
const {states}=require("../web/report-analysis.js");
module.exports=function imports({el,change,snapshot,data,page,directory,exportFiles,setFault}) {
  const examples=new Map();
  const button=el("importAcceptance"),picker=el("acceptanceFile"),panel=el("analysisPanel");
  const status=el("analysisStatus"),findings=el("analysisFindings");
  const file=(value,name="acceptance-20261224-000000-001.json")=>
    new File([typeof value==="string"?value:JSON.stringify(value)],name,{type:"application/json"});
  const content=node=>[node.textContent,...node.children.map(content)].join(" ");
  const shown=()=>["analysisSummary","analysisMeta","analysisFindings","analysisChecks","analysisFiles"]
    .map(id=>content(el(id))).join("\n");
  const originals=require("./original_cases.js")({el,change,content,snapshot,shown,exportFiles,file,setFault,directory});
  function select(input) {
    picker.files=input?[input]:[];
    picker.value=input?"selection":"";
    const job=picker.onchange({target:picker});
    assert.equal(picker.value,"","permit immediate retry of the same report");
    return job;
  }
  async function load(input,expected) {
    const before=snapshot();
    const notice=el("acceptanceNotice").textContent;
    await select(input);
    assert.deepEqual(snapshot(),before,"analysis changed the live playback or downloaded a file");
    assert.equal(el("acceptanceNotice").textContent,notice);
    assert.equal(button.getAttribute("aria-expanded"),"true");
    assert.equal(panel.getAttribute("aria-busy"),"false");
    assert.equal(panel.hidden,false);
    assert.equal(status.dataset.result,expected,shown());
    return shown();
  }
  async function saveRetest(expected,label) {
    const before=snapshot(), notice=el("acceptanceNotice").textContent;
    const control=el("exportRetest");
    assert.equal(control.disabled,false,"expected an available retest");
    control.click();
    const after=snapshot(),[name,blob,count]=after.slice(-3);
    assert.equal(count,before.at(-1)+1);
    assert.deepEqual(after.slice(0,-3),before.slice(0,-3));
    assert.equal(el("acceptanceNotice").textContent,notice);
    assert.match(name,/^acceptance-retest-\d{8}-\d{6}-\d{3}\.json$/);
    assert.ok(el("retestReceipt").textContent.includes(name));
    const raw=await blob.text(), report=JSON.parse(raw);
    assert.doesNotMatch(raw,/private|secret|file:\/\/|Mozilla|"(board|states|actions|policies|draws|stack)"\s*:/i);
    assert.equal(report.status,expected);
    assert.equal(verify(report,data).status,expected);
    if (directory && label) {
      const dir=path.join(directory,"simulated-retests");
      fs.mkdirSync(dir,{recursive:true});
      const target=path.join(dir,label+".json");
      fs.writeFileSync(target,raw,{flag:"wx"});
      assert.deepEqual(JSON.parse(fs.readFileSync(target,"utf8")),report);
    }
    return report;
  }
  async function roundTrip(report,input,label,retestFiles) {
    if (label) examples.set(label,input);
    const result=verify(report,data);
    const displayed=await load(input,result.status);
    assert.equal(el("reportJump").hidden,!result.position);
    assert.equal(el("retestPanel").hidden,!result.position);
    assert.equal(el("pairPanel").hidden,true);
    assert.equal(el("compareAcceptance").hidden,!result.position);
    assert.equal(el("originalsPanel").hidden,true);
    const review=report.fileReview;
    const canCheck=result.position && review.matchesCurrent && review.files?.length===3 &&
      ["passed","failed","warning"].includes(review.status);
    assert.equal(el("verifyOriginals").hidden,!canCheck);
    assert.ok(status.textContent.includes(states[result.status]));
    assert.ok(el("analysisMeta").textContent.includes(input.name),"identify the selected report");
    assert.ok(displayed.includes(report.browser.name) && displayed.includes(report.selection.caseName));
    assert.equal(el("analysisChecks").children.length,report.selfCheck.items?.length || 0);
    assert.equal(el("analysisFiles").children.length,report.fileReview.files?.length || 0);
    if (["016","020"].includes(report.appVersion) && report.status==="passed") {
      const available=report.fileReview.files.every(f=>f.sha256);
      assert.match(el("analysisFileCase").textContent,available?/3 份文件摘要与本页基准一致/:/未记录文件摘要/);
    }
    assert.equal(findings.children.length,result.findings.length);
    for (const item of result.findings) {
      assert.ok(displayed.includes(item.detail) && displayed.includes(item.advice));
    }
    const ambiguous=report.failures.find(f=>f.stage==="read" && f.fields?.includes("left") && f.step===5);
    if (ambiguous && page==="manual") {
      const row=findings.children.find(li=>content(li).includes(ambiguous.message));
      assert.match(content(row),/left = 11/);
      assert.match(content(row),ambiguous.message.includes("重复字段")?/建议.*只出现一次/:/建议.*小数或指数/);
      row.children.find(node=>node.type==="button").click();
      assert.equal(el("scrub").value,"5");
      assert.equal(el("tracks").dataset.reference,"plan");
      assert.match(el("state2").innerHTML,/<b>11<\/b>/);
      el("returnToReport").click();
    }
    if (page==="index" && label==="wrong") {
      checkCorruption(report,data);
      await boundaries(report);
    }
    if (retestFiles) {
      const {step,action}=report.selection;
      const draw=()=>["picked","replacement","counter","map0","map1","map2","state0","state1","state2"]
        .map(id=>[el(id).textContent,el(id).innerHTML]);
      const expected=draw();
      // Move away from the stored decision before using the report to reconstruct it.
      el("tape").querySelector('[data-t="'+(step===1?2:1)+'"]').click();
      el("reset").click();
      assert.notDeepEqual(draw(),expected);
      const checked=await originals.verify(retestFiles,"matched");
      assert.ok(checked.includes(report.fileReview.snapshots+" 个快照"));
      assert.equal(el("originalsRows").children.length,3);
      el("closeOriginals").click();
      el("reportJump").click();
      assert.equal(el("scrub").value,String(step));
      assert.equal(el("choices").querySelector('[aria-pressed="true"]').dataset.a,action);
      assert.deepEqual(draw(),expected,"a report jump did not reproduce the exported fork");
      el("returnToReport").click();
      assert.equal(el("retestStatus").dataset.result,"waiting");
      await el("reviewFiles").onchange({target:{files:retestFiles}});
      assert.equal(el("retestStatus").dataset.result,report.selfCheck.matchesCurrent?"partial":"filesOnly");
      assert.ok(el("retestDetails").textContent.includes("3 / 3 条重载，3 份字节一致"));
      if (report.selfCheck.matchesCurrent) {
        await el("selfCheck").click();
        assert.equal(el("retestStatus").dataset.result,"passed");
        el("closeCheck").click();
      }
      assert.equal(el("retestChanges").children.length,0);
      const saved=await saveRetest(report.selfCheck.matchesCurrent?"passed":"incomplete");
      assert.deepEqual(saved.selection,report.selection);
      assert.equal(saved.selfCheck.status,report.selfCheck.matchesCurrent?"passed":"not_run");
      assert.equal(saved.fileReview.status,"passed");
      assert.deepEqual(draw(),expected,"retest changed the displayed replay");
    }
    el("closeAnalysis").click();
    assert.equal(panel.hidden,true);
    assert.equal(button.getAttribute("aria-expanded"),"false");
  }
  async function boundaries(base) {
    let opened=0;
    picker.onclick=()=>{opened++;};
    button.click();
    assert.equal(opened,1);
    const previous=shown();
    await select(null);
    assert.equal(shown(),previous);
    const contradictory=structuredClone(base);
    contradictory.fileReview.files[0].outcome="won";
    assert.match(await load(file(contradictory),"inconsistent"),/结局与基准不符/);
    assert.equal(el("reportJump").hidden,true);
    assert.match(el("analysisFileTitle").textContent,/记录不一致/);
    assert.equal(el("analysisFiles").children[0].className,"bad");
    assert.equal(el("analysisFiles").children[0].children[0].textContent,"冲突");
    assert.equal(el("analysisFiles").children[1].className,"ok");
    assert.doesNotMatch(el("analysisCheckTitle").textContent,/记录不一致/);
    if (["016","020"].includes(base.appVersion)) {
      const edited=structuredClone(base);
      edited.fileReview.files[2].sha256="0".repeat(64);
      assert.match(await load(file(edited),"inconsistent"),/文件摘要/);
      assert.equal(el("reportJump").hidden,true);
      assert.equal(el("compareAcceptance").hidden,true);
      assert.equal(el("analysisFiles").children[2].className,"bad");
    }
    assert.match(await load(file("{"),"invalid"),/JSON/);
    assert.equal(el("analysisFiles").children.length,0);
    const raw=JSON.stringify(base);
    const duplicate=raw.replace('"status":"passed"','"status":"failed","status":"passed"');
    const escaped=raw.replace('"reload":"passed"','"re\\u006coad":"failed","reload":"passed"');
    for (const conflict of [duplicate,escaped]) {
      assert.match(await load(file(conflict),"invalid"),/重复字段/);
      assert.equal(el("reportJump").hidden,true);
    }
    for (const number of ["2.00000000000000001","2e0"]) {
      const rounded=raw.replace('"step":2','"step":'+number);
      assert.notEqual(raw,rounded);
      assert.match(await load(file(rounded),"invalid"),/整数/);
    }
    const quotedNote={...base,note:'{"status":"一个字符串中的 \\"status\\"","status":"包含括号 }"}'};
    await load(file("\uFEFF"+JSON.stringify(quotedNote)),"passed");
    assert.match(await load(file(data.cases[0].trace),"invalid"),/轨迹/);
    assert.match(await load(file(base,"bad.txt"),"invalid"),/\.json/);
    assert.match(await load(file({...base,schema:"other"}),"invalid"),/版本/);
    let read=false;
    const huge={name:"huge.json",size:131073,text:()=>{read=true;}};
    assert.match(await load(huge,"invalid"),/128 KiB/);
    assert.equal(read,false);
    const blocked={name:"blocked.json",size:11,text:async()=>{throw Error("private");}};
    assert.match(await load(blocked,"invalid"),/读取/);
    assert.doesNotMatch(shown(),/private/);
    const literal="<img src=x onerror=alert(1)>";
    const changed=structuredClone(base);
    changed.selfCheck.items[0].message=literal;
    assert.ok((await load(file(changed,"renamed (1).JSON"),"inconsistent")).includes(literal));
    assert.equal(el("analysisChecks").children[0].children.at(-1).innerHTML,"");
    const delayed=()=>{
      const pending={};
      const old={name:"old.json",size:13,text:()=>new Promise(resolve=>{pending.resolve=resolve;})};
      pending.done=select(old);
      return pending;
    };
    const first=delayed();
    const same=file(base);
    const success=await load(same,"passed");
    first.resolve("{"); await first.done;
    assert.equal(shown(),success);
    const second=delayed();
    el("closeAnalysis").click();
    second.resolve(JSON.stringify(base)); await second.done;
    assert.equal(panel.hidden,true);
    assert.equal(findings.children.length,0);
    assert.equal(await load(same,"passed"),success);
    process.stdout.write("analysis controls OK: invalid, oversized, untrusted text, cancellation, stale reads, same-file retry\n");
  }
  async function archived() {
    const dirs=process.argv.filter(value=>value.startsWith("--import-reports="))
      .map(value=>value.slice("--import-reports=".length));
    if (!dirs.length || page!=="index") return;
    let count=0;
    for (const dir of dirs) {
      const names=fs.readdirSync(dir).filter(name=>name.endsWith(".json"));
      assert.ok(names.length);
      for (const name of names) {
        if (fs.existsSync("STOP_REQUESTED")) throw Error("report imports stopped");
        const bytes=fs.readFileSync(path.join(dir,name));
        await roundTrip(JSON.parse(bytes.toString("utf8")),new File([bytes],name,{type:"application/json"}),null);
        count++;
      }
    }
    process.stdout.write("archived reports through independent picker: "+count+" OK\n");
  }
  async function navigate() {
    const jump=el("reportJump"),back=el("returnToReport"),context=el("reportContext");
    const open=(label,status)=>{
      assert.ok(examples.has(label),page+" did not export the expected report: "+label);
      return load(examples.get(label),status);
    };
    function at(id,step,action,frame,role="") {
      assert.equal(el("lab").hidden,false);
      assert.equal(el("example").value,id);
      assert.equal(el("tape").querySelector('[aria-pressed="true"]').dataset.t,String(step));
      assert.equal(el("choices").querySelector('[aria-pressed="true"]').dataset.a,action);
      assert.equal(el("scrub").value,String(frame));
      assert.equal(el("play").getAttribute("aria-label"),"播放");
      assert.equal(el("tracks").dataset.reference,role);
      assert.equal(context.hidden,false);
      assert.ok(el("reportFocus").textContent.includes(frame?"第 "+frame+" 帧":"起点"));
      assert.ok(back.focused && context.scrolled);
    }
    const locate=i=>findings.children[i].children.find(node=>node.type==="button");
    if (page==="manual") {
      await open("two-failures","failed");
      assert.equal(el("rules").hidden,false,"import should leave the active page unchanged");
      const first=locate(0), second=locate(1);
      assert.match(first.textContent,/第 5 帧/);
      assert.match(second.textContent,/起点/);
      first.click();
      at("wrong",2,"N",5,"plan");
      assert.match(el("state2").innerHTML,/<b>11<\/b>/);
      back.click();
      assert.ok(first.focused && first.scrolled);
      assert.equal(context.hidden,true);
      second.click();
      at("wrong",2,"N",0,"plan");
      assert.match(el("state2").innerHTML,/<b>16<\/b>/);
      await open("other-fork","incomplete");
      assert.equal(context.hidden,true);
      const before=snapshot();
      first.click();
      assert.deepEqual(snapshot(),before,"a previous report button must be inert");
      jump.click();
      at("wrong",2,"S",2);
      locate(0).click();
      at("wrong",2,"N",2);
      await open("timeline-failure","failed");
      locate(0).click();
      at("wrong",2,"N",1);
      await open("replacement-failure","failed");
      locate(0).click();
      at("wrong",2,"N",2);
      await open("wrong-frame","failed");
      locate(0).click();
      at("wrong",2,"N",5,"plan");
      change("example","detour");
      assert.equal(context.hidden,true);
      assert.equal(el("tracks").dataset.reference,"");
      await open("external","incomplete");
      assert.equal(jump.hidden,true);
      assert.ok(findings.children.every((_,i)=>!locate(i)));
      const inputs={el,change,open,content,exportFiles,file,shown,setFault,saveRetest,load};
      const saved=await require("./retest_cases.js")(inputs);
      await require("./saved_cases.js")({...inputs,saved,snapshot,examples});
      await originals.cases({load,open,saved});
    }
    if (page==="index") {
      // A generated index without run data has the three hand-authored cases.
      // Exercise the same cross-case jump, including late reads, on both builds.
      const [target,step,action]=data.study===null ? ["detour",6,"E"] : ["learned-error",7,"S"];
      change("example","wrong");
      el("play").click();
      await open(target,"passed");
      assert.equal(el("play").getAttribute("aria-label"),"暂停");
      const files=await exportFiles("short");
      const before=snapshot();
      let complete;
      const original=files[0].text.bind(files[0]);
      files[0].text=()=>new Promise(resolve=>{complete=()=>resolve(original());});
      const reviewing=el("reviewFiles").onchange({target:{files}});
      assert.equal(el("reviewRows").getAttribute("aria-busy"),"true");
      jump.click();
      assert.deepEqual(snapshot(),before,"do not interrupt a file review");
      assert.match(el("reportJumpNotice").textContent,/复核/);
      files[0].text=original;
      complete();
      await reviewing;
      assert.match(el("reviewStatus").textContent,/3 \/ 3 条重新载入一致 .* 3 \/ 3 份字节一致/);
      let finish;
      const old=el("file").onchange({target:{files:[{size:1,text:()=>new Promise(resolve=>{finish=resolve;})}]}});
      jump.click();
      finish(JSON.stringify(data.cases[0].trace));
      await old;
      at(target,step,action,step);
      process.stdout.write("index report navigation: "+target+" step "+step+" "+action+" OK\n");
      assert.equal(el("reportJumpNotice").textContent,"");
      back.click();
      assert.ok(jump.focused);
      jump.click();
      el("closeAnalysis").click();
      assert.equal(context.hidden,true);
      assert.equal(jump.hidden,true);
    }
    if (!panel.hidden) el("closeAnalysis").click();
  }
  return {roundTrip,archived,navigate};
};
