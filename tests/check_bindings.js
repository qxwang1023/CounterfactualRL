/* Pure unit test doubles for the control handlers. No browser, file dialog or DOM renderer. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const W = require("../web/engine.js");
const art = require("../web/art.js");
const install = require("../web/app.js");
const table = new Map(), events = {}, lineItems = {}, nav = [], buttons = [];
class Stub {
  constructor() {
    this.children=[]; this.dataset={}; this.attributes={};
    this.classList={toggle:(k,v)=>{this.attributes[k]=v;}};
    this.clientWidth=910; this.scrollLeft=0;
    this.disabled=false; this.hidden=false; this.value="";
  }
  get innerHTML(){return this.markup || "";}
  set innerHTML(v) { this.markup=v; registerIds(v); }
  setAttribute(key,value){this.attributes[key]=value;}
  removeAttribute(key){delete this.attributes[key];}
  contains(){return false;}
  querySelector() {return new Stub();}
  getBoundingClientRect(){return {width:110,left:15,right:125};}
  add(option){this.children.push(option);}
  click(){if (!this.disabled && this.onclick) this.onclick({target:this});}
  closest(){return this;}
  focus(){}
  remove(){}
}
function registerIds(html) {
  for (const match of html.matchAll(/\bid="([\w-]+)"/g))
    if (!table.has(match[1])) table.set(match[1],new Stub());
}
registerIds(fs.readFileSync("web/template.html","utf8"));
const el = name => {assert.ok(table.has(name),"unbound control "+name); return table.get(name);};
for (const page of ["lab","study","rules"]) nav.push(Object.assign(new Stub(),{hash:"#"+page}));
for (const axis of ["real","total"]) buttons.push(Object.assign(new Stub(),{dataset:{axis}}));
const fakeDocument = {
  getElementById:el, activeElement:null, body:{appendChild(){}},
  createElement(tag) {
    assert.equal(tag,"a");
    const link=new Stub();
    link.click=()=>{
      assert.equal(link.href,"test");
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
const fakeWindow = {addEventListener(type,listener) {
  const previous=events[type];
  events[type]=(...args)=>{ previous?.(...args); listener(...args); };
},scrollTo(){}};
global.document=fakeDocument; global.window=fakeWindow;
global.Option=class { constructor(name,value){ this.name=name; this.value=value; } };
const LabStudy=require("../web/study.js");
const maps=JSON.parse(fs.readFileSync("config/maps.json","utf8"));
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
const study=fs.existsSync("report/summary.json") ? JSON.parse(fs.readFileSync("report/summary.json","utf8")) : null;
const state={maps,cases:examples,policies:{test:{label:"test",epsilon:1,data:{clock:"exact",rows:[]}}},
  draws:[Array.from({length:25},()=>[0.4,0.3])],tapeSeed:1,study,
  initial:"wrong",references:{short:"test",medium:"test",long:"test"}};
el("payload").textContent=JSON.stringify(state); el("speed").value="700";
const location={hash:"#lab"};
let active=null, interval=null, saved=null, savedName=null, pendingDownload=null;
install({KeyWorld:W,LabArt:art,LabStudy,document:fakeDocument,window:fakeWindow,location,Option,Blob,
  URL:{createObjectURL:blob=>{pendingDownload=blob; return "test";},revokeObjectURL(){pendingDownload=null;}},
  setInterval:(callback,ms)=>{active=callback; interval=ms; return 1;},
  clearInterval:()=>{active=null;},setTimeout:callback=>callback()});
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

async function check(){
  assert.match(result(0),/卡门/); assert.match(result(1),/未完成/); assert.match(result(2),/成功/);
  assert.equal(el("counter").textContent,"2 / 10 步");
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
    click("budget","axis","total"); assert.match(el("chart").innerHTML,/真实与模拟转移总数/);
    change("count","4"); assert.match(el("series").innerHTML,/R4/);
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
}
check().catch(err=>{process.stderr.write(err.stack+"\n"); process.exitCode=1;});
