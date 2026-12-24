/* Round trips through the independent file picker, without mutating the live replay. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {verify,checkCorruption}=require("./check_report_analysis.js");
const {states}=require("../web/report-analysis.js");
module.exports=function imports({el,snapshot,data,page}) {
  const button=el("importAcceptance"),picker=el("acceptanceFile"),panel=el("analysisPanel");
  const status=el("analysisStatus"),findings=el("analysisFindings");
  const file=(value,name="acceptance-20261224-000000-001.json")=>
    new File([typeof value==="string"?value:JSON.stringify(value)],name,{type:"application/json"});
  const content=node=>[node.textContent,...node.children.map(content)].join(" ");
  const shown=()=>["analysisSummary","analysisMeta","analysisFindings","analysisChecks","analysisFiles"]
    .map(id=>content(el(id))).join("\n");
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
  async function roundTrip(report,input,label) {
    const result=verify(report,data);
    const displayed=await load(input,result.status);
    assert.ok(status.textContent.includes(states[result.status]));
    assert.ok(el("analysisMeta").textContent.includes(input.name),"identify the selected report");
    assert.ok(displayed.includes(report.browser.name) && displayed.includes(report.selection.caseName));
    assert.equal(el("analysisChecks").children.length,report.selfCheck.items?.length || 0);
    assert.equal(el("analysisFiles").children.length,report.fileReview.files?.length || 0);
    assert.equal(findings.children.length,result.findings.length);
    for (const item of result.findings) {
      assert.ok(displayed.includes(item.detail) && displayed.includes(item.advice));
    }
    if (page==="index" && label==="wrong") {
      checkCorruption(report,data);
      await boundaries(report);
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
    assert.match(await load(file("{"),"invalid"),/JSON/);
    assert.equal(el("analysisFiles").children.length,0);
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
    const arg=process.argv.find(value=>value.startsWith("--import-reports="));
    if (!arg || page!=="index") return;
    const dir=arg.slice("--import-reports=".length);
    let count=0;
    for (const name of fs.readdirSync(dir).filter(name=>name.endsWith(".json"))) {
      if (fs.existsSync("STOP_REQUESTED")) throw Error("report imports stopped");
      const bytes=fs.readFileSync(path.join(dir,name));
      await roundTrip(JSON.parse(bytes.toString("utf8")),new File([bytes],name,{type:"application/json"}),null);
      count++;
    }
    assert.ok(count);
    process.stdout.write("archived reports through independent picker: "+count+" OK\n");
  }
  return {roundTrip,archived};
};
