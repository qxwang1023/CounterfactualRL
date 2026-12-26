/* Integration tests for the download picker using the project's existing control doubles. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const W=require("../web/engine.js");

module.exports=function reviewCases({el,change,click,captureTrace,snapshot,data,directory,page}) {
  const picker=el("reviewFiles"), button=el("reviewDownloads"), panel=el("reviewPanel");
  const status=el("reviewStatus"), list=el("reviewRows");
  const names=["原轨迹","照旧回放","重新规划"];
  const jsonFile=(name,part)=>new File([part],name,{type:"application/json"});
  const rows=()=>list.children.map(li=>li.children.map(child=>child.textContent));
  const output=()=>[status.textContent,...rows().flat(),el("reviewNote").textContent].join(" ");

  // Clearing a real file input can immediately empty the FileList the handler just read.
  let inputValue="";
  Object.defineProperty(picker,"value",{
    configurable:true,
    get:()=>inputValue,
    set(value) {
      inputValue=value;
      if (!value && picker.files) {
        for (let i=0;i<picker.files.length;i++) delete picker.files[i];
        picker.files.length=0;
      }
    }
  });
  function choose(files) {
    // Like a FileList, the input has indexed files and length but no Array methods.
    picker.files={...files,length:files.length};
    picker.value=files.length?"selection":"";
    const result=picker.onchange({target:picker});
    assert.equal(picker.value,"","same files must be selectable again");
    assert.equal(picker.files.length,0);
    return result;
  }
  async function check(files,expected="ok") {
    const before=snapshot();
    await choose(files);
    assert.deepEqual(snapshot(),before,"download review changed playback, navigation or downloads");
    assert.equal(panel.hidden,false);
    assert.equal(button.getAttribute("aria-expanded"),"true");
    assert.equal(list.getAttribute("aria-busy"),"false");
    assert.equal(status.className,expected,output());
    if (expected==="ok") {
      assert.deepEqual(rows().map(row=>row[1]),names);
      assert.match(status.textContent,/3 \/ 3 条重新载入一致 .* 3 \/ 3 份字节一致/);
      assert.ok(rows().every(row=>row[0]==="通过" && row[2].includes("重新载入一致")));
    }
    return output();
  }
  async function exportFiles(layout) {
    const files=[];
    for (let i=0; i<3; i++) {
      const {name,bytes}=await captureTrace(layout,i,()=>click("tracks","download",String(i)));
      files.push(jsonFile(name,bytes));
    }
    return files;
  }
  async function checkExample(sample) {
    const files=await exportFiles(sample.layout);
    const traces=[sample.trace,...data.selfCheck[sample.id]];
    const total=traces.reduce((n,tr)=>n+tr.states.length,0);
    if (directory && page==="index" && ["wrong","learned-error"].includes(sample.id)) {
      for (let i=0; i<3; i++) {
        const name=files[i].name;
        const bytes=fs.readFileSync(path.join(directory,name));
        assert.deepEqual(bytes,Buffer.from(await files[i].arrayBuffer()));
        files[i]=jsonFile(name,bytes);
      }
      process.stdout.write("disk -> three-file picker: "+sample.id+" "+total+" snapshots\n");
    }
    const result=await check([files[2],files[0],files[1]]);
    assert.ok(result.includes(total+" 个快照"));
    assert.match(el("reviewNote").textContent,/SHA-256/);
    for (const [i,tr] of traces.entries()) {
      assert.ok(rows()[i][2].includes(files[i].name));
      assert.ok(rows()[i][2].includes(tr.states.length+" 个快照"));
    }
    assert.ok(el("reviewCase").textContent.includes(sample.name));
    el("closeReview").click();
    assert.equal(panel.hidden,true);
    assert.equal(button.getAttribute("aria-expanded"),"false");
    return files;
  }

  async function checkForks(sample,checkExport) {
    if (!process.argv.includes("--review-all")) return;
    let sets=0, snapshots=0, equal=0;
    for (let t=1;t<=sample.trace.actions.length;t++) {
      if (fs.existsSync("STOP_REQUESTED")) throw Error("download review tests stopped");
      click("tape","t",String(t));
      for (const action of W.actions) {
        click("choices","a",action);
        const files=await exportFiles(sample.layout);
        const contents=[];
        for (const file of files) contents.push(await file.text());
        if (new Set(contents).size<3) equal++;
        const size=contents.reduce((n,text)=>n+JSON.parse(text).states.length,0);
        const selected=[files[1],files[2],files[0]];
        const message=await check(selected);
        assert.ok(message.includes(size+" 个快照"),page+" "+sample.id+" "+t+" "+action);
        await checkExport(sample,t,action,size,selected);
        snapshots+=size;
        sets++;
      }
    }
    process.stdout.write("forks "+page+" "+sample.id+": "+sets+" sets, "+snapshots+
      " snapshots, "+equal+" sets with coincident tracks\n");
    el("closeReview").click();
  }

  async function checkFailures(setFault) {
    change("example","wrong");
    const files=await exportFiles("short"), [a,b,c]=files;
    const replace=content=>[a,b,jsonFile(c.name,content)];
    const edited=async edit=>{
      const copy=JSON.parse(await c.text());
      edit(copy);
      return replace(JSON.stringify(copy));
    };
    let opened=0;
    picker.onclick=()=>{opened++;};
    button.click();
    assert.equal(opened,1);
    await choose([]);
    assert.equal(panel.hidden,true);
    for (const order of [[a,b,c],[a,c,b],[b,a,c],[b,c,a],[c,a,b],[c,b,a]]) await check(order);
    await check(files.map(f=>jsonFile(f.name.replace(".json"," (12).JSON"),f)));
    const renamed=[jsonFile("甲.json",a),jsonFile("乙.json",b),jsonFile("丙.json",c)];
    await check(renamed.reverse());
    for (const group of [[a],[a,c],[a,b,c,c]]) {
      assert.match(await check(group,"bad"),/需要恰好 3 个/);
      assert.equal(rows().length,0);
    }
    assert.match(await check([a,jsonFile("trace-short-original (1).json",a),c],"bad"),/缺少照旧回放.*重复选择/);
    assert.match(await check([a,jsonFile(b.name,c),jsonFile(c.name,b)],"bad"),/文件名与内容不符/);
    assert.match(await check([a,b,jsonFile("test.txt",c)],"bad"),/扩展名/);
    assert.match(await check([a,b,jsonFile("trace-long-plan.json",c)],"bad"),/地图与内容不符/);
    assert.match(await check(replace("{"),"bad"),/有效的 JSON/);
    assert.match(await check(replace(" ".repeat(131073)),"bad"),/128 KiB/);
    assert.match(await check(await edited(tr=>{tr.seed++;}),"bad"),/种子与当前案例不符/);
    assert.match(await check(await edited(tr=>{tr.environment="other";}),"bad"),/keys\/1/);
    assert.match(await check(await edited(tr=>{tr.seed=Number.MAX_SAFE_INTEGER+1;}),"bad"),/整数种子/);
    assert.match(await check(await edited(tr=>{tr.actions[3]="BAD";}),"bad"),/未知动作/);
    assert.match(await check(await edited(tr=>{tr.states[2].door=0;}),"bad"),/第 2 步/);
    assert.match(await check(await edited(tr=>{tr.surprise=null;}),"bad"),/不支持的字段/);
    const foreign=W.exportTrace(W.play(data.maps.medium,["E","S"]));
    assert.match(await check(replace(JSON.stringify(foreign)),"bad"),/地图与当前案例不符/);
    assert.match(await check(await edited(tr=>{tr.states.pop();}),"bad"),/快照数量不符/);
    assert.match(await check(await edited(tr=>{tr.actions.push("WAIT");}),"bad"),/已终止/);
    for (const n of [0,5,10]) {
      const bad=await edited(tr=>{tr.states[n].left++;});
      assert.ok((await check(bad,"bad")).includes("首处差异在第 "+n+" 步"));
      assert.equal(rows().filter(row=>row[0]==="通过").length,2);
    }
    const compact=JSON.stringify(JSON.parse(await c.text()));
    assert.match(await check(replace(compact),"warn"),/2 \/ 3 份字节一致.*导出字节不同/);
    const escaped=compact.replaceAll('"left"', '"l\\u0065ft"');
    assert.match(await check(replace("\uFEFF"+escaped),"warn"),/2 \/ 3 份字节一致/);
    for (const [key,value,expected] of [
      ['"left":16','"left":99,"left":16',/第 0 步.*重复字段/],
      ['"left":11','"l\\u0065ft":11,"left":11',/第 5 步.*重复字段/],
      ['"left":6','"left":6.00000000000000001',/第 10 步.*整数/],
      ['"left":11','"left":11e0',/第 5 步.*整数/],
      ['"limit":16','"limit":1,"limit":16',/重复字段/],
      ['"states":','"states":[],"states":',/重复字段/]
    ]) {
      const raw=compact.replace(key,value);
      assert.notEqual(raw,compact);
      assert.match(await check(replace(raw),"bad"),expected);
      assert.equal(rows().filter(row=>row[0]==="通过").length,2);
      const before=snapshot();
      await el("file").onchange({target:{files:[jsonFile(c.name,raw)]}});
      assert.match(el("notice").textContent,/未载入/);
      assert.match(el("notice").textContent,expected);
      assert.equal(el("example").value,"wrong");
      assert.deepEqual(snapshot().slice(7),before.slice(7),"invalid file changed a map or download");
    }
    const literal="<b>renamed</b>.json";
    assert.ok((await check([a,b,jsonFile(literal,c)])).includes(literal));
    assert.equal(list.children[2].children[2].innerHTML,"");
    const blocked={name:c.name,size:10,text:async()=>{throw Error("read failed");}};
    assert.match(await check([a,b,blocked],"bad"),/文件读取失败/);
    let reads=0;
    const inconsistent={name:c.name,size:c.size,text:async()=>++reads===1?c.text():a.text()};
    assert.match(await check([a,b,inconsistent],"bad"),/重新载入复核失败/);
    assert.equal(reads,2);
    setFault("frame");
    assert.match(await check(files,"bad"),/第 5 帧未同步/);
    assert.deepEqual(rows().map(row=>row[0]),["通过","通过","失败"]);
    assert.doesNotMatch(rows()[2][2],/原轨迹/);
    setFault("position");
    assert.match(await check(files,"bad"),/第 2 步/);
    assert.deepEqual(rows().map(row=>row[0]),["失败","通过","通过"]);
    setFault(null);
    await check(files);
    const ignored={name:c.name,size:131073,text:()=>{throw Error("must not read");}};
    assert.match(await check([a,b,ignored],"bad"),/128 KiB/);
    const pending=()=>{
      const wait={};
      const slow={name:c.name,size:c.size,text:()=>new Promise(resolve=>{wait.resolve=resolve;})};
      wait.done=choose([slow,a,b]);
      return wait;
    };
    const earlier=pending();
    const success=await check(files);
    earlier.resolve("broken"); await earlier.done;
    assert.equal(output(),success);
    const closed=pending();
    el("closeReview").click();
    closed.resolve(await c.text()); await closed.done;
    assert.equal(panel.hidden,true);
    assert.equal(rows().length,0);
    const changed=pending();
    click("choices","a","S");
    changed.resolve(await c.text()); await changed.done;
    assert.equal(panel.hidden,true);
    assert.match(await check(files,"bad"),/动作从第 2 步/);
    const same=await exportFiles("short");
    assert.equal(await same[0].text(),await same[1].text());
    await check(same);
    await check([jsonFile("renamed.json",same[1]),same[2],same[0]]);
    assert.match(await check(same.map((f,i)=>jsonFile(i+".json",f)),"bad"),/无法区分/);
    click("tape","t","3");
    click("choices","a","WAIT");
    assert.equal(panel.hidden,true);
    await check(await exportFiles("short"));
    change("example","detour");
    assert.equal(panel.hidden,true);
    assert.match(await check(files,"bad"),/动作从第/);
    await el("file").onchange({target:{files:[c]}});
    assert.equal(el("example").value,"import");
    await check(await exportFiles("short"));
    assert.equal(el("example").value,"import");
    el("closeReview").click();
    process.stdout.write("picker controls OK: all orders, names, identity, invalid sets, snapshot errors, reload mismatch, stale reads, custom fork and import\n");
  }
  return {checkExample,checkFailures,checkForks,exportFiles};
};
