/* Synthetic navigator data only. All lookups are local and may be unavailable. */
"use strict";
const assert=require("node:assert/strict");
const {browserInfo,setup}=require("../web/acceptance.js");
const {edge}=require("./acceptance_cases.js");

async function restrictedBrowser(nav,expected) {
  const button={},notice={};
  const document={location:{protocol:"file:",pathname:"/private/my-name.html"},
    getElementById:id=>({exportAcceptance:button,acceptanceNotice:notice})[id]};
  let report;
  const session=setup({document,window:{navigator:nav},KeyWorld:{version:"keys/1"}},
    (name,snapshot)=>{report=snapshot;});
  session.select({example:{id:"x",name:"Example",layout:"short",trace:{seed:12}},t:1,alt:"N"});
  await Promise.resolve();
  button.onclick();
  assert.deepEqual(report.browser,expected);
  assert.equal(report.page,"standalone");
  assert.doesNotMatch(JSON.stringify(report),/private|my-name/);
}

function saveRetestOnly() {
  const button={},notice={},receipt={};
  const document={location:{protocol:"file:",pathname:"index.html"},
    getElementById:id=>({exportAcceptance:button,acceptanceNotice:notice})[id]};
  const downloads=[];
  let blocked=false,save;
  const session=setup({document,window:{},KeyWorld:{version:"keys/1"}},(name,report)=>{
    if (blocked) throw Error("private");
    downloads.push({name,report});
  });
  const target={example:{id:"wrong",name:"x",layout:"short",trace:{seed:0}},t:2,alt:"N"};
  const self=()=>session.begin("selfCheck",target,{items:[]});
  session.select(target);
  const old=session.begin("fileReview",target,{files:[]});
  const stop=session.watchNew((_,download)=>{save=download;});
  session.finish(old,"passed","before import");
  const first=self();
  assert.ok(!save);
  session.finish(first,"passed","fresh");
  button.onclick();
  assert.equal(downloads[0].report.status,"passed","ordinary export still keeps the latest of each");
  assert.match(notice.textContent,/导入前.*导出本次复测/);
  assert.equal(typeof save,"function","fresh checks must be downloadable on their own");
  blocked=true;
  save(receipt);
  assert.match(receipt.textContent,/下载权限/);
  assert.doesNotMatch(receipt.textContent,/private/);
  blocked=false;
  save(receipt);
  const {name,report}=downloads[1];
  assert.match(name,/^acceptance-retest-\d{8}-\d{6}-\d{3}\.json$/);
  assert.ok(receipt.textContent.includes(name));
  assert.equal(report.status,"incomplete");
  assert.equal(report.selfCheck.summary,"fresh");
  assert.deepEqual(report.fileReview,{status:"not_run",matchesCurrent:null});
  const outdated=save;
  const retry=self();
  assert.ok(!save);
  outdated(receipt);
  assert.equal(downloads.length,2,"superseded downloads must not run");
  session.finish(retry,"passed","second");
  const other={...target,t:1};
  session.finish(session.begin("fileReview",other,{files:[],error:{message:"unrelated"}}),"failed","other");
  save(receipt);
  assert.deepEqual(downloads[2].report.failures,[]);
  assert.deepEqual(downloads[2].report.fileReview,{status:"not_run",matchesCurrent:null});
  button.onclick();
  assert.equal(downloads[3].report.status,"failed");
  assert.doesNotMatch(notice.textContent,/导入前/);
  const last=save;
  stop();
  last(receipt);
  assert.equal(downloads.length,4,"closing a report expires its export control");
  process.stdout.write("retest export OK: no carryover, unmatched fork, cancelled link, failed download and retry\n");
}

function afterImport() {
  const button={},notice={};
  const document={location:{protocol:"file:",pathname:"index.html"},
    getElementById:id=>({exportAcceptance:button,acceptanceNotice:notice})[id]};
  const downloads=[],observed=[];
  const session=setup({document,window:{},KeyWorld:{version:"keys/1"}},(_,r)=>downloads.push(r));
  const target={example:{id:"wrong",name:"x",layout:"short",trace:{seed:0}},t:2,alt:"N"};
  session.select(target);
  const prior=session.begin("selfCheck",target,{items:[]});
  session.finish(prior,"passed","done");
  const pending=session.begin("fileReview",target,{files:[]});
  const stop=session.watchNew(report=>observed.push(structuredClone(report)));
  session.finish(pending,"failed","bad download");
  assert.equal(observed.at(-1).selfCheck.status,"not_run");
  assert.equal(observed.at(-1).fileReview.status,"not_run");
  const fresh=session.begin("selfCheck",target,{items:[]});
  assert.equal(observed.at(-1).selfCheck.status,"running");
  session.finish(fresh,"passed","done");
  assert.equal(observed.at(-1).selfCheck.status,"passed");
  session.select({...target,t:1});
  assert.equal(observed.at(-1).selfCheck.matchesCurrent,false);
  assert.equal(observed.at(-1).fileReview.status,"not_run");
  assert.equal(downloads.length,0,"observation must be local and passive");
  button.onclick();
  assert.equal(downloads[0].fileReview.status,"failed","normal export retains the real last attempt");
  const count=observed.length;
  stop();
  session.select(target);
  assert.equal(observed.length,count);
  process.stdout.write("retest boundary OK: previous, in progress, retry, change of fork, normal export, release\n");
}

async function check() {
  afterImport();
  saveRetestOnly();
  const nav=edge();
  const fallback={name:"Microsoft Edge",version:"121.0.0.0",source:"userAgent"};
  assert.deepEqual(browserInfo(nav),fallback);
  assert.deepEqual(browserInfo(nav,[{brand:"Chromium",version:"122.1"}]),fallback);
  assert.deepEqual(browserInfo(nav,(await nav.userAgentData.getHighEntropyValues(["fullVersionList"])).fullVersionList),
    {name:"Microsoft Edge",version:"121.4.5.6",source:"fullVersionList"});
  assert.deepEqual(browserInfo({userAgent:"Chrome/120.1.2.3 Safari/537.36"}),
    {name:"Google Chrome",version:"120.1.2.3",source:"userAgent"});
  assert.deepEqual(browserInfo({userAgent:"Version/18.4 Safari/605.1.15"}),
    {name:"Safari",version:"18.4",source:"userAgent"});
  assert.deepEqual(browserInfo({userAgent:"Firefox/129.0"}),
    {name:"Firefox",version:"129.0",source:"userAgent"});
  assert.deepEqual(browserInfo({userAgentData:{brands:[{brand:"Microsoft Edge",version:"124"}]}}),
    {name:"Microsoft Edge",version:"124",source:"brands"});
  assert.deepEqual(browserInfo(undefined),{name:"Unknown",version:null,source:"unknown"});
  assert.deepEqual(browserInfo(nav,[{brand:"Microsoft Edge",version:"private-path"}]),fallback);
  await restrictedBrowser({userAgent:nav.userAgent,userAgentData:{
    getHighEntropyValues(){return Promise.reject(Error("denied"));}
  }},fallback);
  await restrictedBrowser({userAgent:nav.userAgent,userAgentData:{
    getHighEntropyValues(){return new Promise(()=>{});}
  }},fallback);
  await restrictedBrowser({userAgent:nav.userAgent,get userAgentData(){throw Error("denied");}},fallback);
  await restrictedBrowser({get userAgent(){throw Error("denied");}},
    {name:"Unknown",version:null,source:"unknown"});
  process.stdout.write("browser metadata OK: Edge precedence, full and limited versions, fallbacks, missing values\n");
}
check().catch(error=>{process.stderr.write(error.stack+"\n"); process.exitCode=1;});
