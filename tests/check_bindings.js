/* Pure unit test doubles for the control handlers. No browser, file dialog or DOM renderer. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const pages = ["manual","branch","drift","index"];
const options = process.argv.slice(2);
const selected = options.filter(value=>value.startsWith("--review-page="));
const reviewPage = selected[0]?.slice("--review-page=".length);
const reviewAll = options.includes("--review-all");
if (selected.length>1 || (selected.length && (reviewAll || !pages.includes(reviewPage))) ||
    options.some(value=>!["--review-all","--save-traces"].includes(value) &&
      !value.startsWith("--review-page=") && !/^--import-reports=.+/.test(value))) {
  throw Error("Expected --review-all or --review-page=manual|branch|drift|index, with optional --save-traces and --import-reports=DIR");
}
const W = require("../web/engine.js");
const art = require("../web/art.js");
const LabSelfCheck = require("../web/selfcheck.js");
const LabFileReview = require("../web/review.js");
const LabAcceptance = require("../web/acceptance.js");
const LabReportImport = require("../web/report-import.js");
const LabReportAnalysis = require("../web/report-analysis.js");
const LabReportRetest = require("../web/report-retest.js");
const LabReportOriginals = require("../web/report-originals.js");
const reviewCases = require("./review_cases.js");
const acceptanceCases = require("./acceptance_cases.js");
const importCases = require("./import_cases.js");
const install = require("../web/app.js");
if (!global.File) global.File=require("node:buffer").File;
const template = fs.readFileSync("web/template.html","utf8");
const table = new Map(), events = {}, lineItems = {}, nav = [], buttons = [];
class Stub {
  constructor(scope=table,id="") {
    this.scope=scope; this.id=id;
    this.children=[]; this.dataset={}; this.attributes={};
    this.classList={toggle:(k,v)=>{this.attributes[k]=v;}};
    this.clientWidth=910; this.scrollLeft=0;
    this.disabled=false; this.hidden=false; this.value="";
  }
  get innerHTML(){return this.markup || "";}
  set innerHTML(v) { this.markup=v; registerIds(v,this.scope); }
  setAttribute(key,value){this.attributes[key]=value;}
  getAttribute(key){return this.attributes[key] ?? null;}
  removeAttribute(key){delete this.attributes[key];}
  contains(){return false;}
  querySelectorAll(selector) {
    assert.equal(this.id,"seedChart");
    assert.equal(selector,"button");
    return Array.from(this.innerHTML.matchAll(/data-seed="(\d+)"/g),m=>{
      const child=new Stub(this.scope);
      child.dataset.seed=m[1];
      return child;
    });
  }
  querySelector(selector) {
    if (selector==="svg") {
      const label=this.markup?.match(/<svg [^>]*aria-label="([^"]*)"/);
      return label ? {getAttribute:key=>key==="aria-label"?label[1]:null} : null;
    }
    assert.match(selector,/^\[(aria-pressed|data-(t|a|download))="[^"]+"\]$/);
    for (const [tag] of this.innerHTML.matchAll(/<button [^>]+>/g)) {
      if (!tag.includes(selector.slice(1,-1))) continue;
      const child=new Stub(this.scope);
      for (const [,key,value] of tag.matchAll(/data-(\w+)="(.*?)"/g)) child.dataset[key]=value;
      child.onclick=event=>this.onclick(event);
      return child;
    }
    return null;
  }
  append(child){this.children.push(child);}
  replaceChildren(){this.children=[];}
  cloneNode(){return new Stub(undefined,this.id);}
  dispatchEvent(event){this["on"+event.type]({target:this});}
  getBoundingClientRect(){return {width:110,left:15,right:125};}
  add(option){this.children.push(option);}
  click(){if (!this.disabled && this.onclick) return this.onclick({target:this});}
  closest(){return this;}
  focus(){this.focused=true;}
  scrollIntoView(options){this.scrolled=options;}
  remove(){}
}
function registerIds(html,scope=table) {
  for (const match of html.matchAll(/\bid="([\w-]+)"/g))
    if (!scope.has(match[1])) scope.set(match[1],new Stub(scope,match[1]));
  if (html.includes('id="branchDownloads"'))
    scope.get("branchDownloads").markup=html.split('id="branchDownloads"')[1].split("</div>")[0];
}
registerIds(template);
const el = name => {assert.ok(table.has(name),"unbound control "+name); return table.get(name);};
for (const page of ["lab","study","rules"]) nav.push(Object.assign(new Stub(),{hash:"#"+page}));
for (const axis of ["real","total"]) buttons.push(Object.assign(new Stub(),{dataset:{axis}}));
const fakeDocument = {
  getElementById:el, activeElement:null, body:{appendChild(){}}, location:{protocol:"file:"},
  createDocumentFragment() {
    const copy=new Map(), tbody=new Stub(copy);
    return {
      append(child){
        if (child.id==="lab") registerIds(template.split('<section id="lab"')[1].split('<section id="study"')[0],copy);
        child.scope=copy;
        copy.set(child.id,child);
      },
      getElementById:id=>copy.get(id),
      querySelector:selector=>{ assert.equal(selector,"#options tbody"); return tbody; }
    };
  },
  createElement(tag) {
    if (["li","b","span","strong","button"].includes(tag)) return new Stub();
    assert.equal(tag,"a");
    const link=new Stub();
    link.click=()=>{
      assert.equal(link.href,"test");
      if (blockDownload) throw Error("private download policy");
      downloads++;
      savedName=link.download;
      saved=pendingDownload;
    };
    return link;
  },
  querySelector(selector) {
    assert.match(selector,/^#(options|performance|costs) tbody$/);
    return lineItems[selector] ||= new Stub();
  },
  querySelectorAll(selector) {
    return {"nav a":nav,"[data-axis]":buttons,"[data-icon]":[]}[selector] || [];
  },
  addEventListener:(type,listener)=>{events[type]=listener;}
};
const fakeWindow = {crypto:require("node:crypto").webcrypto,addEventListener(type,listener) {
  const previous=events[type];
  events[type]=(...args)=>{ previous?.(...args); listener(...args); };
},scrollTo(){}};
global.document=fakeDocument; global.window=fakeWindow;
global.Option=class { constructor(name,value){ this.name=name; this.value=value; } };
const LabStudy=require("../web/study.js");
const LabPairs=require("../web/pairs.js");
const payload=file=>fs.readFileSync(file,"utf8").split('id="payload">')[1].split("</script>")[0];
const configMaps=JSON.parse(fs.readFileSync("config/maps.json","utf8"));
// Preserve the key order actually used by the report for byte-level download checks.
const firstPage=["report/index.html","report/manual.html"].find(file=>fs.existsSync(file));
const maps=firstPage?JSON.parse(payload(firstPage)).maps:configMaps;
assert.deepEqual(maps,configMaps);
const short=maps.short;
const manual=(seq,id,t,alt)=>({id,title:id,name:id,intro:"fixture",origin:"手工样例",
  layout:"short",trace:W.exportTrace(W.play(short,seq.split(" "))),policy:"test",t,alt});
const examples=[
  manual("E S PICK E N E E OPEN","wrong",2,"N"),
  manual("E N PICK E S S N S N S N S N E E OPEN","detour",6,"E"),
  manual("E W E N PICK E S E E OPEN E E","equal",2,"WAIT")
];
// Only the trace and decision are needed here. Frozen-policy values are tested independently.
const fileCases=[examples[0]];
if (fs.existsSync("report/intervention.json")) {
  const example=JSON.parse(fs.readFileSync("report/intervention.json","utf8")).case;
  if (example.id==="learned-error") {
    const fixture={...example,policy:"test"};
    fileCases.push(fixture);
    examples.push(fixture);
  }
}
const study=firstPage ? JSON.parse(payload(firstPage)).study : null;
const state={maps,cases:examples,policies:{test:{label:"test",epsilon:1,data:{clock:"exact",rows:[]}}},
  draws:[Array.from({length:25},()=>[0.4,0.3])],tapeSeed:1,study,
  initial:"wrong",references:{short:"test",medium:"test",long:"test"}};
el("payload").textContent=JSON.stringify(state); el("speed").value="700";
const location={hash:"#lab"};
let active=null, interval=null, saved=null, savedName=null, pendingDownload=null, downloads=0, blockDownload=false;
const env={KeyWorld:W,LabArt:art,LabStudy,LabPairs,LabSelfCheck,LabFileReview,LabAcceptance,LabReportAnalysis,LabReportImport,
  LabReportRetest,LabReportOriginals,document:fakeDocument,window:fakeWindow,location,Option,Blob,
  URL:{createObjectURL:blob=>{pendingDownload=blob; return "test";},revokeObjectURL(){pendingDownload=null;}},
  setInterval:(callback,ms)=>{active=callback; interval=ms; return 1;},
  clearInterval:()=>{active=null;},setTimeout:callback=>callback()};
install(env);
const click=(id,property,value)=>{
  const target=new Stub(); target.dataset[property]=value;
  el(id).onclick({target});
};
const change=(id,value)=>el(id).onchange({target:{value}});
const result=i=>el("outcome"+i).textContent;

function outputDirectory() {
  if (!process.argv.includes("--save-traces")) return null;
  const root=fs.realpathSync(path.join(__dirname,".."));
  assert.equal(fs.realpathSync("."),root);
  const local=path.join(root,".local");
  fs.mkdirSync(local,{recursive:true});
  assert.equal(fs.realpathSync(local),local);
  return fs.mkdtempSync(path.join(local,"trace-check-"));
}

async function captureTrace(layout,i,trigger) {
  saved=null; savedName=null;
  trigger();
  const name="trace-"+layout+"-"+["original","suffix","plan"][i]+".json";
  assert.equal(savedName,name);
  assert.equal(saved.type,"application/json;charset=utf-8");
  return {name,bytes:Buffer.from(await saved.arrayBuffer())};
}

async function checkRoundTrip({id,layout,t,alt,trace},directory) {
  const original=W.restore(trace,maps);
  const {suffix,replan}=W.branch(original,t,alt,new W.Graph(original.board));
  const tracks=[original,suffix,replan];
  const end=Math.max(...tracks.map(r=>r.actions.length));
  change("example",id);
  click("tape","t",String(t));
  click("choices","a",original.actions[t-1]);
  assert.equal(el("divergence").textContent,"照旧轨迹完全相同");
  click("choices","a",alt);
  assert.equal(el("scrub").max,String(end));
  el("reset").click();
  el("speed").value="1400"; el("play").click();
  assert.equal(interval,1400);
  for (let frame=0; frame<=end; frame++) {
    if (frame===1) {
      el("speed").value="350"; el("speed").onchange();
      assert.equal(interval,350);
    }
    if (frame) active();
    assert.equal(el("counter").textContent,frame+" / "+end+" 步");
    assert.ok(el("picked").textContent.startsWith("第 "+t+" 步"));
    tracks.forEach((tr,i)=>{
      const n=Math.min(frame,tr.actions.length), s=tr.states[n];
      const live=(n<frame?"停在":"")+"第 "+n+" 步";
      assert.ok(el("live"+i).textContent.startsWith(live+" · "));
      const map=el("map"+i).innerHTML;
      assert.ok(map.includes("第 "+(s.y+1)+" 行第 "+(s.x+1)+" 列，钥匙 "+(s.key||"无")));
      assert.ok(map.includes("剩 "+s.left+" 步，最短"));
    });
  }
  assert.equal(active,null);
  assert.equal(el("next").disabled,true);
  el("scrub").oninput({target:{value:"1"}});
  const files=[];
  for (const [i,tr] of tracks.entries()) {
    const download=button=>click(button,"download",String(i));
    const file=await captureTrace(layout,i,()=>download("tracks"));
    assert.deepEqual(JSON.parse(file.bytes.toString("utf8")),W.exportTrace(tr));
    const compact=await captureTrace(layout,i,()=>i ? download("branchDownloads") : el("save").click());
    assert.deepEqual(compact,file);
    if (directory) {
      const target=path.join(directory,file.name);
      fs.writeFileSync(target,file.bytes,{flag:"wx"});
      file.bytes=fs.readFileSync(target);
    }
    files.push(file);
  }
  change("example","equal");
  for (const [i,file] of files.entries()) {
    const input=new Blob([file.bytes],{type:"application/json"});
    await el("file").onchange({target:{files:[input]}});
    const tr=tracks[i];
    assert.ok(el("notice").textContent.includes("已核验 "+tr.states.length+" 个快照"));
    assert.equal(el("source").textContent,i?"本地载入":examples.find(c=>c.id===id).origin);
    el("scrub").oninput({target:{value:el("scrub").max}});
    assert.ok(el("live0").textContent.includes("第 "+tr.actions.length+" 步"));
    const again=await captureTrace(layout,0,()=>el("save").click());
    assert.deepEqual(again.bytes,file.bytes);
    const corrupt=JSON.parse(file.bytes.toString("utf8"));
    corrupt.states[t].left++;
    await el("file").onchange({target:{files:[new Blob([JSON.stringify(corrupt)])]}});
    assert.match(el("notice").textContent,/未载入/);
    assert.deepEqual((await captureTrace(layout,0,()=>el("save").click())).bytes,file.bytes);
  }
  process.stdout.write(id+" t="+t+" frames="+(end+1)+" tracks="+
    tracks.map(r=>r.outcome+"/"+r.states.length).join(", ")+" OK\n");
}

// Run the actual offline checks with control doubles and the published Python reference data.
// No page scripts are evaluated from HTML. Only read the JSON payload of each available demo.
async function checkSelfCheck(directory) {
  const rows=()=>el("checkRows").children.map(li=>li.children.map(child=>child.textContent));
  const button=el("selfCheck");
  const snapshot=()=>[el("example").value,el("example").children.length,el("speed").value,
    el("tape").innerHTML,el("choices").innerHTML,el("counter").textContent,el("notice").textContent,
    ...[0,1,2].map(i=>el("map"+i).innerHTML),location.hash,active,interval,savedName,saved,downloads];
  const run=async(failures=[])=>{
    const before=snapshot();
    const job=button.click();
    assert.equal(button.getAttribute("aria-disabled"),"true");
    await button.click();  // A second click while reading a File must not start another run.
    await job;
    assert.deepEqual(snapshot(),before,"the visible lab changed during self-check");
    assert.equal(button.getAttribute("aria-disabled"),null);
    assert.equal(button.getAttribute("aria-expanded"),"true");
    assert.equal(el("checkPanel").hidden,false);
    assert.equal(el("checkRows").getAttribute("aria-busy"),"false");
    assert.ok(el("checkCase").textContent.startsWith("本地文件 · "));
    const result=rows();
    assert.deepEqual(result.filter(row=>row[0]==="失败").map(row=>row[1]),failures,JSON.stringify(result));
    assert.equal(result.length,6);
    assert.ok(el("checkStatus").textContent.startsWith((6-failures.length)+" / 6 项通过"));
    return result;
  };
  let fault=null;
  const withFaults={
    isolate(...args) {
      const box=LabSelfCheck.isolate(...args);
      if (fault==="position") {
        const picker=box.$("file"), load=picker.onchange;
        picker.onchange=async event=>{
          await load(event);
          if (event.target.files[0].name.endsWith("-original.json"))
            box.click("tape",'[data-t="1"]');
        };
      }
      if (fault==="frame") {
        const scrub=box.$("scrub"), seek=scrub.oninput;
        scrub.oninput=event=>{
          seek(event);
          if (scrub.value==="5" && box.$("outcome0").textContent==="成功 · 10 步")
            box.$("map0").innerHTML="";
        };
      }
      return box;
    },
    setup(doc,data,engine,mount,acceptance) {
      LabSelfCheck.setup(doc,data,engine,(root,clock,receive)=>{
        const replay=mount(root,clock,(name,blob)=>{
          if (fault==="tamper" && name.endsWith("-plan.json")) {
            const plan=structuredClone(data.selfCheck.wrong[1]);
            plan.states[5].left++;
            blob=new Blob([JSON.stringify(plan)],{type:blob.type});
          }
          receive(fault==="name" && name.endsWith("-plan.json") ? "wrong.json" : name,blob);
        });
        if (fault==="next") root.getElementById("next").onclick=()=>{};
        if (fault==="action") root.getElementById("choices").onclick=()=>{};
        if (fault==="read") root.getElementById("file").onchange=async()=>{};
        if (fault==="stale") root.getElementById("file").onchange=async event=>{
          const notice=root.getElementById("notice");
          notice.hidden=false;
          const copy=JSON.parse(await event.target.files[0].text());
          notice.textContent="已核验 "+copy.states.length+" 个快照。";
        };
        return replay;
      },acceptance);
    }
  };
  let count=0;
  for (const page of pages) {
    const file="report/"+page+".html";
    if (reviewAll || reviewPage===page) assert.ok(fs.existsSync(file),"Missing "+file);
    if (!fs.existsSync(file)) continue;
    const json=payload(file);
    const data=JSON.parse(json);
    el("payload").textContent=json;
    el("example").replaceChildren();
    location.hash="#lab";
    fakeDocument.location.pathname="/private/path/"+page+".html";
    fakeWindow.navigator=acceptanceCases.edge();
    install({...env,LabSelfCheck:withFaults});
    const review=reviewCases({el,change,click,captureTrace,snapshot,data,directory,page});
    const importer=importCases({el,change,snapshot,data,page,directory,exportFiles:review.exportFiles,
      setFault:value=>{fault=value;}});
    const reports=acceptanceCases.create({el,change,click,captureTrace,data,directory,page,importer,
      run,setFault:value=>{fault=value;},failDownload:()=>{
        const before=snapshot();
        blockDownload=true;
        try { el("exportAcceptance").click(); }
        finally { blockDownload=false; }
        assert.equal(pendingDownload,null);
        assert.deepEqual(snapshot(),before);
        assert.match(el("acceptanceNotice").textContent,/无法导出.*重试/);
      },download:()=>{
        const before=snapshot(), n=downloads;
        el("exportAcceptance").click();
        assert.equal(downloads,n+1,"expected a single JSON download");
        assert.deepEqual(snapshot().slice(0,-3),before.slice(0,-3),"export changed the replay");
        return {name:savedName,blob:saved};
      }});
    await reports.initial();
    let reviewed=0;
    for (const sample of data.cases) {
      change("example",sample.id);
      el("play").click();
      const result=await run();
      const downloaded=await review.checkExample(sample);
      assert.ok(el("checkCase").textContent.includes(sample.name));
      const traces=[sample.trace,...data.selfCheck[sample.id]];
      const snapshots=traces.reduce((n,tr)=>n+tr.states.length,0);
      assert.ok(el("checkStatus").textContent.endsWith("3 条轨迹，"+snapshots+" 个快照一致"));
      for (const [i,tr] of traces.entries()) {
        assert.ok(result[i+2][2].includes(tr.states.length+" 个快照"));
        assert.ok(result[i+2][2].includes(["original","suffix","plan"][i]+".json"));
      }
      if (sample.id==="wrong") {
        assert.match(result[0][2],/^11 帧同步/);
        assert.match(result[1][2],/向下 改为 向上/);
        assert.match(result[2][2],/^卡门 · 8 步 · 9 个快照/);
        assert.match(result[3][2],/^未完成 · 8 步 · 9 个快照/);
        assert.match(result[4][2],/^成功 · 10 步 · 11 个快照/);
      }
      count++;
      assert.equal(typeof active,"function");
      el("play").click();
      el("closeCheck").click();
      assert.equal(el("checkPanel").hidden,true);
      assert.equal(button.getAttribute("aria-expanded"),"false");
      await reports.passed(sample,snapshots,downloaded);
      if (reviewAll || reviewPage===page) reviewed+=await review.checkForks(sample,reports.fork);
    }
    if (reviewAll || reviewPage===page) {
      const expected=data.cases.reduce((n,c)=>n+c.trace.actions.length,0)*W.actions.length;
      assert.ok(expected>0 && reviewed===expected,"Incomplete fork review for "+page);
    }
    if (page==="manual") {
      await reports.failures();
      await review.checkFailures(value=>{fault=value;});
      change("example","wrong");
      fault="next"; await run(["时间轴"]);
      fault="action"; await run(["动作替换"]);
      fault="name"; await run(["重新规划"]);
      fault="tamper";
      assert.match((await run(["重新规划"]))[4][2],/第 5 步快照/);
      fault="read"; await run(["原轨迹","照旧回放","重新规划","异常文件"]);
      fault="stale"; await run(["原轨迹","照旧回放","重新规划","异常文件"]);
      fault=null;
      const local=data.selfCheck.wrong[1];
      await el("file").onchange({target:{files:[new Blob([JSON.stringify(local)])]}});
      assert.equal(el("example").value,"import");
      await run();
      assert.match(el("checkCase").textContent,/默认案例/);
      await reports.imported();
      el("save").click();
      assert.deepEqual(JSON.parse(await saved.text()),local);
      location.hash="#rules"; events.hashchange();
      await run();
      assert.equal(el("rules").hidden,false);
      assert.equal(el("lab").hidden,true);
    }
    await importer.navigate();
    process.stdout.write(page+" offline self-check: "+data.cases.length+" built-in cases OK\n");
  }
  assert.ok(count,"run python run.py demo to create the offline check fixtures");
  process.stdout.write(count+" self-check cases OK, with isolation, retry and injected faults\n");
}

async function check(){
  assert.match(result(0),/卡门/); assert.match(result(1),/未完成/); assert.match(result(2),/成功/);
  assert.equal(el("counter").textContent,"2 / 10 步");
  el("play").click(); el("beforeFork").click();
  assert.equal(active,null);
  assert.equal(el("scrub").value,"1");
  assert.deepEqual([0,1,2].map(i=>el("marginNow"+i).textContent),Array(3).fill("余 6 步"));
  el("afterFork").click();
  assert.equal(el("marginNow0").textContent,"无路");
  el("endFrame").click();
  assert.equal(el("marginNow0").textContent,"停在 8 · 无路");
  assert.equal(el("marginNow2").textContent,"已抵达");
  el("moment1").click();
  assert.equal(el("scrub").value,"8");
  assert.equal(el("marginNow1").textContent,"余 2 步");
  el("moment0").click();
  assert.equal(el("scrub").value,"2");
  assert.match(el("scrub").getAttribute("aria-valuetext"),/分叉步 2/);
  const originalMap=el("map0").innerHTML;
  el("reset").click(); assert.equal(el("scrub").value,"0");
  assert.equal(el("reset").disabled,true);
  el("play").click(); assert.equal(el("reset").disabled,false);
  el("play").click(); assert.equal(el("reset").disabled,true);
  el("play").click(); el("reset").click();
  assert.equal(active,null); assert.equal(el("scrub").value,"0");
  el("play").click(); assert.equal(typeof active,"function");
  active(); assert.equal(el("scrub").value,"1");
  el("play").click(); assert.equal(active,null);
  el("next").click(); assert.equal(el("map0").innerHTML,originalMap);
  el("back").click(); assert.equal(el("scrub").value,"1");
  el("scrub").oninput({target:{value:"9"}});
  assert.match(el("live0").textContent,/停在第 8 步/);
  el("play").click(); active(); assert.equal(active,null);
  assert.match(el("live2").textContent,/抵达终点/);
  click("choices","a","S"); assert.match(result(1),/卡门/);
  click("options","a","N"); assert.match(result(2),/成功/);
  click("tape","t","8");
  click("choices","a","OPEN");
  assert.match(el("live2").textContent,/错钥匙卡门/);
  change("example","detour");
  assert.match(result(1),/超时/); assert.match(result(2),/成功/);
  for (const [i,n] of [12,13,10].entries()) {
    el("moment"+i).click();
    assert.equal(el("scrub").value,String(n));
    assert.match(el("picked").textContent,/第 6 步/);
  }
  el("saveComparison").click();
  const {reachability}=JSON.parse(await saved.text());
  assert.deepEqual(Object.values(reachability).map(t=>t.firstLost),[12,13,null]);
  assert.equal(reachability.original.frames[11].margin,0);
  assert.equal(reachability.original.frames[12].margin,-2);
  assert.equal(reachability.plan.frames.length,11);
  el("criticalJump").click(); assert.match(el("picked").textContent,/12/);
  assert.match(el("proof").innerHTML,/4 步，最少需 6 步/);
  click("tape","t","6"); assert.match(el("picked").textContent,/第 6 步/);
  change("example","equal"); assert.match(result(0),/成功/); assert.match(result(1),/成功/);
  el("save").click();
  const exported=JSON.parse(await saved.text());
  assert.deepEqual(exported,examples[2].trace);
  const readFile=async data=>{
    const content=JSON.stringify(data);
    return el("file").onchange({target:{files:[{size:content.length,text:async()=>content}]}});
  };
  // A slow first file must never replace a newer selection after it has loaded.
  function delayedFile() {
    const pending={};
    const text=()=>new Promise((resolve,reject)=>Object.assign(pending,{resolve,reject}));
    el("file").value="same.json";
    pending.done=el("file").onchange({target:{files:[{size:100,text}]}});
    assert.equal(el("file").value,"","allow another selection of the same file");
    return pending;
  }
  const firstRead=delayedFile();
  await readFile(examples[1].trace);
  assert.equal(el("story").textContent,"detour");
  firstRead.resolve(JSON.stringify(examples[2].trace));
  await firstRead.done;
  assert.equal(el("story").textContent,"detour","a late file overrode the newer selection");
  const lateError=delayedFile();
  await readFile(examples[2].trace);
  lateError.reject(new Error("late read error"));
  await lateError.done;
  assert.match(el("notice").textContent,/已匹配原案例/);
  const slow=delayedFile();
  change("example","detour");
  slow.resolve(JSON.stringify(examples[2].trace));
  await slow.done;
  assert.equal(el("story").textContent,"detour");
  const leaving=delayedFile();
  location.hash="#rules"; events.hashchange();
  leaving.resolve(JSON.stringify(examples[2].trace));
  await leaving.done;
  assert.equal(el("rules").hidden,false);
  assert.equal(el("notice").hidden,true);
  location.hash="#lab"; events.hashchange();
  await readFile(examples[0].trace);
  assert.equal(el("story").textContent,"wrong");
  const tape=el("tape"), selected=new Stub();
  tape.querySelector=()=>selected;
  selected.getBoundingClientRect=()=>({left:185,right:215,width:30});
  tape.scrollLeft=0;
  events.resize();
  assert.equal(tape.scrollLeft,130);
  assert.match(el("picked").textContent,/第 2 步/);
  delete tape.querySelector; // Restore the real button lookup after the geometry-only assertion.
  click("tracks","download","2");
  const branch=JSON.parse(await saved.text());
  click("branchDownloads","download","1");
  const suffix=JSON.parse(await saved.text());
  assert.equal(W.restore(suffix,maps).outcome,"unfinished");
  click("branchDownloads","download","2");
  assert.deepEqual(JSON.parse(await saved.text()),branch);
  await readFile(branch);
  assert.equal(el("source").textContent,"本地载入");
  assert.match(result(0),/成功/);
  await readFile({...branch, actions:["INVALID"]});
  assert.match(el("notice").textContent,/未载入/); assert.match(result(0),/成功/);
  el("saveComparison").click(); assert.equal(Object.keys(JSON.parse(await saved.text()).candidates).length,7);
  location.hash="#rules"; events.hashchange();
  assert.equal(el("notice").hidden,true);
  assert.equal(el("rules").hidden,false); assert.equal(el("lab").hidden,true);
  if (study) {
    location.hash="#study"; events.hashchange();
    const first=el("chart").innerHTML;
    assert.match(first,/真实环境步数/);
    assert.equal(el("pairSelect").value,"C1-B1");
    assert.equal(el("seedChart").querySelectorAll("button").length,20);
    assert.match(el("pairCounts").innerHTML,/\+0\.0279.*−0\.1186/);
    click("seedChart","seed","111");
    assert.match(el("seedTitle").textContent,/种子 111/);
    assert.match(el("seedNote").innerHTML,/−0\.4141/);
    el("allSeeds").click();
    assert.match(el("seedNote").innerHTML,/−0\.1228 至 −0\.1146/);
    click("budget","axis","total"); assert.match(el("chart").innerHTML,/真实与模拟转移总数/);
    change("count","4"); assert.match(el("series").innerHTML,/R4/);
    el("pairSelect").value="R4-B4";
    el("pairSelect").onchange();
    assert.match(el("pairCounts").innerHTML,/\+0\.1529.*−0\.0765/);
    el("savePair").click();
    assert.equal(savedName,"pairs-008-all-R4-B4.json");
    assert.equal(JSON.parse(await saved.text()).costs.total.B4.raw,"B4T");
    change("layout","long"); assert.match(el("chartTitle").textContent,/长延迟/);
    change("count","2");
    const b2=study.views.total.long.rows.B2;
    const b2Row=lineItems["#performance tbody"].innerHTML.split("</tr>").find(row=>row.includes("B2 回放"));
    assert.ok(b2Row.includes('<td>'+b2.reached+" / "+b2.n+'</td><td>'+b2.end_reached+" / "+b2.n+'</td>'));
    assert.ok(b2.end_reached<=b2.reached);
    assert.ok(!b2Row.includes("undefined"));
    change("count","4");
    const before=el("chart").innerHTML;
    click("series","curve","M4"); assert.notEqual(el("chart").innerHTML,before);
    el("probe").oninput({target:{value:"3"}}); assert.match(el("probeLabel").textContent,/1,800/);
    el("chart").clientWidth=270; events.resize(); assert.match(el("chart").innerHTML,/0 0 270 285/);
    assert.doesNotMatch(el("chart").innerHTML,/>9,000</);
    assert.match(el("chart").innerHTML,/>6,000</);
    assert.match(el("chart").innerHTML,/>12,000</);
    el("chart").clientWidth=237; events.resize(); assert.match(el("chart").innerHTML,/0 0 237 285/);
    const ticks=Array.from(el("chart").innerHTML.matchAll(/<g data-probe="(\d+)">/g), m=>m[1]);
    assert.deepEqual(ticks,["0","10","20"]);
    for (const probe of ticks) {
      const target={closest:key=>key==="[data-probe]" ? {dataset:{probe}} : null};
      el("chart").onpointerdown({target,clientX:210});
      assert.equal(el("probe").value,probe);
    }
    assert.equal(el("probeLabel").textContent,"预算 12,000");
    el("chart").onpointermove({target:{closest:()=>null},pointerType:"mouse",clientX:146});
    assert.equal(el("probeLabel").textContent,"预算 6,000");
    el("downloadResults").click(); assert.equal(JSON.parse(await saved.text()).run,study.run);
  }
  const directory=outputDirectory();
  for (const item of fileCases) await checkRoundTrip(item,directory);
  if (directory) process.stdout.write("Node test fixtures: "+path.relative(".",directory)+"\n");
  process.stdout.write("control doubles OK: step, seek, play, pause, reset, switch, export, import, invalid data, stale reads"+
    (study?", chart, axis, map, branches, series, readout":"")+"\n");
  await checkSelfCheck(directory);
}
check().catch(err=>{process.stderr.write(err.stack+"\n"); process.exitCode=1;});
