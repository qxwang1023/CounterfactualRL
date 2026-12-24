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

async function check() {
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
