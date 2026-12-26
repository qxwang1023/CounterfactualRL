/* Exercise the imported report's files with a different live intervention. */
"use strict";
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");

module.exports=function originalCases({el,change,content,snapshot,shown,exportFiles,file,setFault,directory}) {
  const button=el("verifyOriginals"),picker=el("originalsFiles"),panel=el("originalsPanel");
  const status=el("originalsStatus"),rows=el("originalsRows"),close=el("closeOriginals");
  const display=()=>[status.textContent,el("originalsCase").textContent,content(rows),
    el("originalsNote").textContent].join(" ");
  const live=()=>[snapshot(),shown(),...["retestStatus","retestDetails","retestChanges","retestReceipt",
    "pairStatus","pairMeta","pairDetails","pairChanges","reviewRows","reviewStatus","checkRows","acceptanceNotice"]
    .map(id=>content(el(id))),el("exportRetest").disabled,el("analysisStatus").dataset.result];
  let value="";
  Object.defineProperty(picker,"value",{configurable:true,get:()=>value,set:v=>{
    value=v;
    if (!value && picker.files) picker.files.length=0;
  }});
  function choose(files) {
    picker.files=files.slice();
    picker.value=files.length?"selection":"";
    const done=picker.onchange({target:picker});
    assert.equal(picker.value,"","allow same files again");
    return done;
  }
  async function verify(files,expected) {
    const before=live();
    assert.equal(button.hidden,false);
    await choose(files);
    assert.deepEqual(live(),before,"checking originals altered replay, retest, active review or downloads");
    assert.equal(panel.hidden,false);
    assert.equal(button.getAttribute("aria-expanded"),"true");
    assert.equal(panel.getAttribute("aria-busy"),"false");
    assert.equal(status.dataset.result,expected,display());
    assert.doesNotMatch(display(),/undefined|\[object Object\]/);
    return display();
  }
  async function cases({load,open,saved}) {
    change("example","wrong");
    const [a,b,c]=await exportFiles("short"), files=[c,a,b];
    const plan=await c.text();
    const sameName=raw=>file(raw,c.name);
    async function setOfThree(folder,planText) {
      const picked=[a,b,sameName(planText)];
      if (!directory) return picked;
      const dir=path.join(directory,folder);
      fs.mkdirSync(dir);
      const saved=[];
      for (const item of picked) {
        const target=path.join(dir,item.name);
        const bytes=Buffer.from(await item.arrayBuffer());
        fs.writeFileSync(target,bytes,{flag:"wx"});
        const original=fs.readFileSync(target);
        assert.deepEqual(original,bytes);
        saved.push(new File([original],item.name,{type:"application/json"}));
      }
      return saved;
    }
    await load(file(saved.complete),"passed");
    let clicks=0;
    picker.onclick=()=>{clicks++;};
    button.click();
    assert.equal(clicks,1);
    await el("selfCheck").click();
    assert.equal(el("retestStatus").dataset.result,"partial");
    const matched=await verify(files,"matched");
    assert.match(matched,/3 \/ 3 份摘要一致/);
    assert.match(matched,/29 个快照/);
    await choose([]);
    assert.equal(display(),matched);
    change("example","detour");
    el("play").click();
    assert.equal(el("play").getAttribute("aria-label"),"暂停");
    const foreign=await exportFiles("short");
    await verify([a,b,c],"matched");
    assert.match(el("originalsCase").textContent,/选错钥匙.*第 2 步向上/);
    assert.equal(el("play").getAttribute("aria-label"),"暂停");
    assert.match(await verify(foreign,"failed"),/不符|不属于/);
    el("play").click();
    const renamed=[file(await b.text(),"renamed.json"),a,file(plan,"<b>raw</b>.json")];
    assert.match(await verify(renamed,"matched"),/重新规划/);
    assert.equal(rows.children[2].children.at(-1).innerHTML,"");
    assert.match(await verify([a,b],"invalid"),/恰好 3/);
    assert.equal(rows.children.length,0);
    assert.match(await verify([c,a,b,a],"invalid"),/恰好 3/);
    assert.match(await verify([a,b,b],"failed"),/重复选择/);
    const damaged=await setOfThree("damaged-step5",plan.replace('"left": 11','"left": 8'));
    const fault=await verify(damaged,"failed");
    assert.match(fault,/第 5 步.*剩余步数 left = 11/);
    assert.match(fault,/重新导出/);
    assert.match(await verify([a,b,sameName("{")],"failed"),/JSON/);
    const big={name:c.name,size:131073,text:()=>{throw Error("must not read");}};
    assert.match(await verify([a,b,big],"failed"),/128 KiB/);
    setFault("frame");
    assert.match(await verify(files,"failed"),/第 5 帧/);
    setFault(null);
    const first=plan.replace("  ","\t "),second=plan.replace("  "," \t");
    assert.notEqual(first,second);
    assert.equal(Buffer.byteLength(first),c.size);
    assert.equal(Buffer.byteLength(second),c.size);
    const sameBytesCount=await setOfThree("changed-spacing",first);
    const changed=await verify(sameBytesCount,"changed");
    assert.match(changed,/重新规划.*文件字节不同/);
    assert.match(changed,/2 \/ 3 份摘要一致/);
    const prefix=text=>createHash("sha256").update(text).digest("hex").slice(0,12);
    assert.ok(changed.includes(prefix(plan)) && changed.includes(prefix(first)));
    const warned=structuredClone(saved.warning);
    const planRow=warned.fileReview.files.find(r=>r.role==="plan");
    planRow.sha256=createHash("sha256").update(first).digest("hex");
    planRow.sizeBytes=c.size;
    await load(file(warned),"warning");
    assert.match(await verify([a,b,sameName(first)],"matched"),/与本页导出不同/);
    assert.match(await verify([a,b,sameName(second)],"changed"),/文件字节不同/);
    planRow.sizeBytes++;
    await load(file(warned),"warning");
    assert.match(await verify([a,b,sameName(first)],"inconsistent"),/大小.*冲突/);
    const legacy=structuredClone(saved.complete);
    legacy.appVersion="015";
    for (const record of legacy.fileReview.files) delete record.sha256;
    await load(file(legacy),"passed");
    assert.match(await verify(files,"unverified"),/原报告未记录摘要/);
    await load(file(saved.complete),"passed");
    const allowed=window.crypto;
    try {
      window.crypto=undefined;
      assert.match(await verify(files,"unverified"),/本页未能计算摘要/);
    } finally { window.crypto=allowed; }
    await open("two-failures","failed");
    assert.match(await verify(files,"unverified"),/原报告未成功重载/);
    const beforeSelection=snapshot();
    let resumeLive;
    const slowLive=new File([foreign[0]],foreign[0].name);
    slowLive.text=()=>new Promise(resolve=>{resumeLive=resolve;});
    const readSelected=el("reviewFiles").onchange({target:{files:[slowLive,...foreign.slice(1)]}});
    await verify(files,"unverified");
    assert.equal(el("reviewRows").getAttribute("aria-busy"),"true");
    delete slowLive.text;
    resumeLive(foreign[0].text());
    await readSelected;
    assert.match(el("reviewStatus").textContent,/3 \/ 3 条重新载入一致/);
    assert.deepEqual(snapshot(),beforeSelection);
    function delayed() {
      const slow=new File([c],c.name);
      let resume;
      slow.text=()=>new Promise(resolve=>{resume=resolve;});
      const done=choose([slow,a,b]);
      assert.equal(panel.getAttribute("aria-busy"),"true");
      assert.equal(rows.children.length,0);
      return async()=>{delete slow.text; resume(plan);await done;};
    }
    const late=delayed();
    const failed=await verify([a,b,b],"failed");
    await late();
    assert.equal(display(),failed);
    const closed=delayed();
    close.click();
    await closed();
    assert.equal(panel.hidden,true);
    assert.equal(button.getAttribute("aria-expanded"),"false");
    assert.ok(button.focused);
    assert.equal(display().trim(),"");
    const replaced=delayed();
    await open("self-only","incomplete");
    await replaced();
    assert.equal(panel.hidden,true);
    assert.equal(button.hidden,true);
    await choose(files);
    assert.equal(panel.hidden,true);
    await load(file(saved.complete),"passed");
    const pending=delayed();
    el("closeAnalysis").click();
    await pending();
    assert.equal(panel.hidden,true);
    assert.equal(display().trim(),"");
    process.stdout.write("original files OK: independent fork, live playback, changes, warnings, legacy, failures and late reads\n");
  }
  return {verify,cases};
};
