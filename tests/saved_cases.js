/* Independent saved-report comparison. Use actual downloads from the control harness. */
"use strict";
const assert=require("node:assert/strict");

module.exports=async function savedCases({el,open,content,file,shown,saved,snapshot,examples,load}) {
  const pick=el("comparisonFile"),button=el("compareAcceptance"),panel=el("pairPanel");
  const status=el("pairStatus"),details=el("pairDetails"),list=el("pairChanges"),meta=el("pairMeta");
  const close=el("closePair"),{complete,partial,warning,regression}=saved;
  const record=()=>[meta.textContent,status.textContent,details.textContent,content(list)].join(" ");
  const baseline=JSON.parse(await examples.get("two-failures").text());
  const live=()=>[snapshot(),shown(),content(el("retestPanel")),el("acceptanceNotice").textContent,
    el("exportRetest").disabled,el("analysisStatus").dataset.result,el("retestStatus").dataset.result];
  function select(input) {
    pick.files=input?[input]:[];
    pick.value=input?"chosen":"";
    const reading=pick.onchange({target:pick});
    assert.equal(pick.value,"","allow immediate retry");
    return reading;
  }
  async function compare(input,expected) {
    const before=live();
    await select(input);
    assert.deepEqual(live(),before,"second file altered first report, retest or replay");
    assert.equal(panel.getAttribute("aria-busy"),"false");
    assert.equal(panel.hidden,false);
    assert.equal(button.getAttribute("aria-expanded"),"true");
    assert.equal(status.dataset.result,expected,record());
    assert.ok(status.textContent && details.textContent);
    assert.doesNotMatch(record(),/undefined|\[object Object\]/);
    return record();
  }
  function delayed() {
    let resume;
    const done=select({name:"late.json",size:100,text:()=>new Promise(resolve=>{resume=resolve;})});
    assert.equal(panel.getAttribute("aria-busy"),"true");
    assert.equal(list.children.length,0);
    return async()=>{resume(JSON.stringify(complete));await done;};
  }
  await open("two-failures","failed");
  assert.equal(button.hidden,false);
  let clicks=0;
  pick.onclick=()=>{clicks++;};
  button.click();
  assert.equal(clicks,1);
  const input=file(complete,"acceptance-retest (1).JSON");
  const ok=await compare(input,"passed");
  for (const label of [input.name,complete.appVersion,complete.browser.version,"UTC","两项均通过"])
    assert.ok(ok.includes(label),label);
  assert.equal(list.children.length,2);
  assert.match(content(list),/自检.*重新规划.*失败.*通过/);
  assert.match(content(list),/文件复核.*重新规划.*失败.*通过/);
  await select(null);
  assert.equal(record(),ok);
  await el("selfCheck").click();
  assert.equal(el("retestStatus").dataset.result,"partial");
  assert.equal(record(),ok);
  assert.match(await compare(file(partial),"partial"),/文件复核.*未运行/);
  assert.equal(list.children.length,1);
  assert.match(await compare(file(warning),"warning"),/字节差异/);
  assert.match(await compare(file(regression),"failed"),/时间轴.*通过.*失败/);
  assert.match(await compare(file(baseline),"order"),/导出时间/);
  assert.equal(list.children.length,0);
  const later={...baseline,exportedAt:complete.exportedAt};
  assert.match(await compare(file(later),"stale"),/未计入/);
  assert.match(await compare(examples.get("other-fork"),"different"),/向下/);
  assert.match(await compare(file({...complete,status:"failed"}),"inconsistent"),/不符/);
  const wrongHash=structuredClone(complete);
  wrongHash.fileReview.files[0].sha256="0".repeat(64);
  assert.match(await compare(file(wrongHash),"inconsistent"),/文件摘要/);
  assert.match(await compare(file({...complete,appVersion:"999"}),"unverified"),/版本/);
  assert.match(await compare(file({...complete,protocol:"http:"}),"unverified"),/直开/);
  const markup="<img src=x onerror=alert(1)>";
  assert.ok((await compare(file(complete,markup+".json"),"passed")).includes(markup));
  assert.equal(meta.innerHTML,"");
  const duplicate=JSON.stringify(complete).replace('"status":"passed"','"st\\u0061tus":"failed","status":"passed"');
  assert.match(await compare(file(duplicate),"invalid"),/重复字段/);
  const rounded=JSON.stringify(complete).replace('"step":2','"step":2.00000000000000001');
  assert.match(await compare(file(rounded),"invalid"),/整数/);
  assert.equal(meta.textContent,"");
  assert.match(await compare(file("{"),"invalid"),/JSON/);
  assert.match(await compare(file(complete,"not-json.txt"),"invalid"),/\.json/);
  let read=false;
  assert.match(await compare({name:"big.json",size:131073,text:()=>{read=true;}},"invalid"),/128 KiB/);
  assert.equal(read,false);
  const denied={name:"a.json",size:1,text:async()=>{throw Error("private");}};
  assert.match(await compare(denied,"invalid"),/读取/);
  assert.doesNotMatch(record(),/private/);
  const old=delayed();
  const newer=await compare(file(warning),"warning");
  await old();
  assert.equal(record(),newer);
  const pending=delayed();
  close.click();
  await pending();
  assert.equal(panel.hidden,true);
  assert.equal(button.getAttribute("aria-expanded"),"false");
  assert.ok(button.focused);
  assert.equal(record().trim(),"");
  assert.equal(el("retestStatus").dataset.result,"partial");
  assert.equal(await compare(input,"passed"),ok);
  const replaced=delayed();
  await open("self-only","incomplete");
  await replaced();
  assert.equal(panel.hidden,true);
  assert.equal(record().trim(),"");
  await compare(input,"passed");
  assert.equal(list.children.length,0,"previous failure leaked into new baseline");
  const closing=delayed();
  el("closeAnalysis").click();
  await closing();
  assert.equal(panel.hidden,true);
  await load(file({...baseline,status:"passed"}),"inconsistent");
  assert.equal(button.hidden,true);
  await select(input);
  assert.equal(panel.hidden,true);
  process.stdout.write("saved picker OK: round trips, carried runs, changed fork, invalid, repeated, delayed and cancelled reads\n");
};
