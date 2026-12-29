/* Optional native, network-disabled browser tests. No server or user profile.
   node tests/browser_screen.js chrome controls
   Suites: controls, layout, paths, faults, links, transitions. A fourth argument can point
   to a byte-identical extracted offline report directory under .local/. */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const {pathToFileURL}=require("node:url");
const Q=require("../web/screen_queue.js");
const S=require("../web/screen_sheet.js")(Q);
const F=require("../web/screen_format.js")(Q,S);
const Y=require("../web/screen_review.js")(Q,S);

const root=fs.realpathSync(path.resolve(__dirname,".."));
const local=path.join(root,".local");
const channel=process.argv[2] || "chrome", suite=process.argv[3] || "controls";
const supplied=process.argv[4];
const started=Date.now();
const read=p=>fs.readFileSync(p,"utf8");
const hash=s=>createHash("sha256").update(s).digest("hex");
const report=path.join(root,"report");
const save=(file,s)=>fs.writeFileSync(file,s,{flag:"wx"});
const evidence={channel,suite,passed:false,errors:[],requests:[],layouts:[],files:[],cases:[],faults:[]};

function guard() {
  assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"STOP_REQUESTED");
  assert(Date.now()-started<135000,"Close this test before the batch limit.");
}

function source(name) {
  const known=path.join(report,name+".html");
  const original=fs.readFileSync(known);
  if (!supplied) return known;
  const folder=fs.realpathSync(supplied);
  assert(folder.startsWith(local+path.sep));
  const file=path.join(folder,name+".html");
  assert.equal(fs.realpathSync(file),file);
  assert(original.equals(fs.readFileSync(file)),"Use a verified local extraction");
  return file;
}

function extract(html,id,tag) {
  return JSON.parse(html.split('id="'+id+'">')[1].split("</"+tag+">")[0]);
}

async function inspect(page,dir) {
  page.setDefaultTimeout(12000);
  page.on("console",m=>{if (["warning","error"].includes(m.type())) evidence.errors.push(m.text().slice(0,240));});
  page.on("pageerror",e=>evidence.errors.push(e.message));
  page.on("request",r=>evidence.requests.push([r.url().split(":")[0],r.resourceType()]));
  const find=selector=>page.locator(selector);
  const click=async selector=>{guard();await find(selector).click();};
  const select=async (selector,k)=>{guard();await find(selector).selectOption(String(k));};
  const visible=s=>find(s).waitFor({state:"visible"});
  const pathToReader=source("screen");
  const url=pathToFileURL(pathToReader).href;
  const html=read(pathToReader);
  const data=S.validate(extract(html,"screenData","script"));
  evidence.page=hash(html);

  async function download(id,type="json") {
    const waiting=page.waitForEvent("download");
    await click("#"+id);
    const file=await waiting;
    const bytes=fs.readFileSync(await file.path());
    const name=file.suggestedFilename();
    assert(/^C1-023-[a-z0-9_-]+\.(json|csv)$/.test(name));
    assert(name.endsWith("."+type));
    evidence.files.push({id,name,bytes:bytes.length,sha256:hash(bytes)});
    const dest=path.join(dir,evidence.files.length+"-"+name);
    save(dest,bytes);
    await file.delete();
    return type==="json" ? JSON.parse(bytes) : bytes.toString("utf8");
  }

  async function hidden() {
    for (const id of ["#overview","#findings","#observed","#saveTruth","#blockResult"]) assert(await find(id).isHidden());
    for (const id of ["#result","#observed","#trace","#bills","#caseControls","#comparison",
      "#alternatives","#strata","#curve","#impact","#redraw","#sensitivity","#checks","#blockResult"]) {
      assert.equal(await find(id).textContent(),"");
    }
    assert.equal(await find("#cells .hit, #cells .miss, #legend .hit, #legend .miss").count(),0);
    assert.equal(await find("#reveal").getAttribute("aria-expanded"),"false");
  }

  async function reveal() {
    const start=Date.now();
    await click("#reveal");
    await visible("#overview:visible, #problem:visible");
    assert(await find("#problem").isHidden(),await find("#error").textContent());
    await visible("#findings");
    evidence.reveal_ms=Date.now()-start;
    return extract(html,"afterAudit","template");
  }

  async function visit(link="") {
    guard();
    await page.goto(url+link);
    await visible("#cells button[aria-current=true]");
    await hidden();
    assert(await find("#problem").isHidden());
  }

  async function controls() {
    await visit();
    const b=S.read(data,0), context={block:0,rule:"weighted",rate:10,slot:b.orders.weighted[0],lang:"zh"};
    assert.equal(page.url().slice(url.length),F.address(context));
    const expected=S.decision(b,"weighted",10);
    const first=await download("save");
    assert.deepEqual(first,expected);
    await click("#language");
    assert.deepEqual(await download("save"),first);
    const exact=await reveal();
    const m=exact.stats.primary;
    assert((await find("#result").innerText()).includes(String(m.hits)));
    const rules=Q.rules, rates=Q.rates;
    for (const rule of rules) {
      await select("#rule",rule);
      for (const rate of rates) {
        await select("#rate",rate);
        const slots=await find("#cells button.pick").evaluateAll(buttons=>buttons.map(b=>+b.dataset.slot));
        const entries=b.orders[rule].slice(0,b.k[rate]).sort((x,y)=>x-y);
        assert.deepEqual(slots,entries);
        assert.equal(await find("#rate-"+rate).getAttribute("aria-pressed"),"true");
      }
    }
    evidence.sets=rules.length*rates.length;
    await click("#rate-10");
    await click("#chart-yield_per100");
    await click("#chart-hits");
    const snapshot=await find("#queue").ariaSnapshot();
    assert(snapshot.includes("grid") && (snapshot.match(/button /g)||[]).length>=72);
    await select("#rule","weighted");
    assert.deepEqual(await download("save"),first);
    const draft=await download("saveTruth");
    assert.deepEqual(draft.decisions,first);
    assert(draft.separately_audited);
    const truth=Y.reveal(b,exact.records[0]);
    assert.deepEqual(draft.outcomes,truth.map((r,slot)=>({slot,online_numerator:String(r.n),
      first_different_action:r.first,target:r.target})));
    const csv=await download("budgetCSV","csv");
    const rows=csv.trim().split("\r\n");
    assert.equal(rows.length,10);
    for (const [i,k] of rates.entries()) {
      const row=rows[i+1].split(","), stats=exact.stats.curve[k];
      assert.equal(row.length,13);
      assert.deepEqual(row.slice(0,6).map(Number),[k,stats.eligible,stats.audits,stats.targets,stats.hits,stats.missed]);
      assert.equal(row[12],k===10 ? "1" : "0");
      if (!k) assert.equal(row[7]+row[9]+row[10]+row[11],"");
    }
    await click("#language");
    assert.deepEqual(await download("saveTruth"),draft);
    await click("#reveal");
    await hidden();
    await select("#block",511);
    await find("#cells button[data-slot='0']").focus();
    await page.keyboard.press("End");
    await page.keyboard.press("ArrowDown");
    assert.equal(await find("#cells button[aria-current=true]").getAttribute("data-slot"),"17");
    await page.keyboard.press("Control+End");
    assert.equal(await find("#cells button[aria-current=true]").getAttribute("data-slot"),"71");
    const location=page.url();
    await page.reload();
    await visible("#cells button[aria-current=true]");
    await hidden();
    assert.equal(page.url(),location);
    assert.equal(await find("#block").inputValue(),"511");
    await click("#reset");
    assert.equal(await find("#block").inputValue(),"0");
  }

  async function layout() {
    await visit();
    await page.screenshot({path:path.join(dir,"initial.png")});
    await reveal();
    await click("#precision summary");
    for (const lang of ["zh","en"]) {
      if (lang==="en") await click("#language");
      for (const w of [320,360,480,620,768,870,900,1024,1280,1440]) {
        guard();
        await page.setViewportSize({width:w,height:900});
        const info=await page.evaluate(()=>{
          const all=[...document.querySelectorAll("body *")].filter(v=>v.offsetWidth>0 && !v.closest(".scroll,svg,.sr"));
          const outside=all.filter(v=>v.getBoundingClientRect().right>innerWidth+1 ||
            v.getBoundingClientRect().left < -1);
          const grid=[...document.querySelectorAll("#cells button")];
          const fit=[...document.querySelectorAll("button,h1,h2,h3,h4,label")].filter(n=>
            n.clientWidth && n.scrollWidth>n.clientWidth+2 && !n.classList.contains("sr"));
          return {w:innerWidth,lang:document.documentElement.lang,root:document.documentElement.scrollWidth,
            outside:outside.map(e=>[e.tagName,e.id,e.className]).slice(0,15),
            clipped:fit.map(e=>[e.id,e.className,e.textContent.slice(0,24)]),
            minimum:Math.min(...grid.map(n=>n.getBoundingClientRect().width))};
        });
        evidence.layouts.push(info);
        assert(info.root<=w+1 && info.minimum>=24 && !info.clipped.length && !info.outside.length,JSON.stringify(info));
        if (w===320 || w===1280) {
          for (const id of ["overview","curve","trace"]) {
            guard();
            await find("#"+id).screenshot({path:path.join(dir,[lang,w,id].join("-")+".png")});
          }
        }
      }
    }
    await page.emulateMedia({forcedColors:"active",reducedMotion:"reduce"});
    await find("#matrix").screenshot({path:path.join(dir,"contrast.png")});
    await page.emulateMedia({media:"print",forcedColors:"none"});
    assert(await find("#matrix").isVisible());
    assert(await find("#result").isVisible());
  }

  async function paths() {
    await visit("#lang=en");
    const report=await reveal();
    const {examples,conditional}=report;
    const roles=await find("#example option").evaluateAll(list=>list.map(e=>e.value));
    const {planned,supplementary}=examples.roster;
    assert.deepEqual(roles.slice().sort(),Object.keys({...planned,...supplementary}).sort());
    for (const role of roles) {
      guard();
      await select("#example",role);
      const ref=planned[role] ? {row:planned[role],percent:10} : supplementary[role];
      const key=ref.row.join("/");
      const sample=examples.cases[key];
      const record=await download("saveCase");
      assert.deepEqual(record.item,sample);
      assert.deepEqual(record.reassignments,conditional[key]);
      assert.deepEqual(record.one_pair,report.oneStep[key]);
      assert.equal(record.role,role);
      const focus=record.one_pair.changing_lags[0] ?? sample.trace.first.action ?? 1;
      const replay="screen_witness_run.py --replay "+key+" --part "+(Math.ceil(focus/16)-1);
      assert((await find("#redraw").textContent()).includes(replay));
      await click("#atStart");
      assert.equal(await find("#lag").inputValue(),"0");
      await click("#nextStep");
      assert.equal(await find("#lag").inputValue(),"1");
      await click("#atEnd");
      assert.equal(await find("#lag").inputValue(),"128");
      assert(await find("#nextStep").isDisabled());
      if (sample.trace.first.action!==null) {
        await click("#atSplit");
        assert.equal(+await find("#lag").inputValue(),sample.trace.first.action);
      }
      const position=await find("#lag").inputValue();
      await click("#language");
      assert.equal(await find("#example").inputValue(),role);
      assert.equal(await find("#lag").inputValue(),position);
      assert((await find("#redraw").textContent()).includes(replay));
      assert.deepEqual(await download("saveCase"),record);
      await click("#locate");
      assert.equal(+await find("#block").inputValue(),sample.block);
      assert.equal(+await find("#rate").inputValue(),ref.percent);
      assert.equal(+await find("#cells button[aria-current=true]").getAttribute("data-slot"),sample.slot);
      assert.equal(await find("#cells button[aria-current=true]").innerText(),String(sample.rank));
      const classes=(await find("#cells button[aria-current=true]").getAttribute("class")).split(" ");
      assert.equal(classes.includes("pick"),sample.rank<=sample.slots[ref.percent]);
      assert.equal(classes.includes("hit") || classes.includes("miss"),sample.target);
      const b=await download("saveTruth");
      assert.equal(b.outcomes[sample.slot].target,sample.target);
      assert.equal(b.separately_audited,ref.percent===10);
      evidence.cases.push({role,key,h:+position});
    }
    // Following a shared hit or omission must start blind, then open the corresponding path.
    const miss=planned.omission ? "omission" : "smaller_budget_omission";
    for (const tag of ["hit",miss].filter(t=>roles.includes(t))) {
      const r=planned[tag] ? {row:planned[tag],percent:10} : supplementary[tag];
      const [block,slot]=r.row;
      const link=F.address({block,slot,rule:"weighted",rate:r.percent,lang:"zh"});
      await page.goto(url+link);
      await page.reload();
      await visible("#cells button[aria-current=true]");
      await hidden();
      assert.equal(await find("#example").count(),0);
      await reveal();
      const selected=await find("#example").inputValue();
      const current=planned[selected] ? {row:planned[selected],percent:10} : supplementary[selected];
      assert.deepEqual([current.row,current.percent],[r.row,r.percent]);
      const detail=await download("saveCase");
      assert.deepEqual(detail.item,examples.cases[r.row.join("/")]);
      assert.equal(detail.item.rank<=detail.item.slots[r.percent],tag==="hit");
    }
  }

  async function faults() {
    await visit("#b=0&lang=en");
    await page.goto(url+"#b=512&reveal=1");
    await visible("#problem");
    await hidden();
    await click("#retry");
    await hidden();
    for (const which of ["decision","bytes","outcome","claim","path","redraw","witness"]) {
      guard();
      const early=which==="decision";
      const id=early ? "screenData" : "afterAudit";
      const packet=extract(html,id,early ? "script" : "template");
      if (early) packet.blocks[0].input.seed=1;
      if (which==="outcome") packet.records[0].first.push([72,1]);
      if (which==="claim") packet.stats.primary.hits++;
      if (which==="path") Object.values(packet.examples.cases)[0].trace.frames[0][1]++;
      if (which==="redraw") Object.values(packet.conditional)[0].negative++;
      if (which==="witness") Object.values(packet.oneStep)[0].variable_labels++;
      const replacement=JSON.stringify(packet).replaceAll("&","\\u0026").replaceAll("<","\\u003c").replaceAll(">","\\u003e");
      const key='id="'+id+'">';
      const prefix=html.slice(0,html.indexOf(key));
      const end=html.indexOf(early ? "</script>" : "</template>",prefix.length);
      const digest=which==="bytes" ? "0".repeat(64) : hash(replacement);
      const probe=prefix.replace(/data-sha="[a-f0-9]{64}" $/,'data-sha="'+digest+'" ')+key+replacement+html.slice(end);
      const file=path.join(dir,"损坏 # "+which+".html");
      save(file,probe);
      try {
        await page.goto(pathToFileURL(file).href+"#lang=en");
        if (!early) {
          await visible("#cells button[aria-current=true]");
          assert(await find("#problem").isHidden());
          await hidden();
          await click("#reveal");
        }
        await visible("#problem");
        await hidden();
        if (early) assert(await find("#reveal").isDisabled());
        else assert(await find("#save").isVisible());
        evidence.faults.push({which,message:await find("#error").innerText()});
      } finally {
        assert.equal(fs.realpathSync(file),file);
        assert.equal(hash(fs.readFileSync(file)),hash(probe));
        fs.unlinkSync(file);
      }
    }
  }

  async function links() {
    await visit();
    const home=pathToFileURL(source("index")).href;
    const prior=pathToFileURL(source("replication")).href;
    await click("#home");
    await page.waitForURL(home);
    await click("#screenStudy");
    await visible("#cells button[aria-current=true]");
    assert.equal(page.url().split("#")[0],url);
    await hidden();
    await click("#previous");
    assert.equal(page.url().split("#")[0],prior);
    await visible("#language");
    await page.goBack();
    await visible("#cells button[aria-current=true]");
    await hidden();
  }

  async function transitions() {
    await visit("#b=0&rule=weighted&k=10&s=23&lang=en");
    const initial=await find("#cells").ariaSnapshot();
    const noAnnouncement=async()=>{
      await hidden();
      assert.equal(await find("#live").textContent(),"");
    };
    await reveal();
    assert.equal(await find("#live").textContent(),await find("#result").textContent());
    await click("#reset");
    await noAnnouncement();
    await reveal();
    await page.goto(url+"#b=511&rule=history&k=2&s=71&lang=zh");
    await visible("#cells button[aria-current=true][data-slot='71']");
    assert.equal(await find("#block").inputValue(),"511");
    await noAnnouncement();
    await page.goto(url+"#b=0&rule=weighted&k=10&s=23&lang=en");
    await visible("#cells button[aria-current=true][data-slot='23']");
    assert.equal(await find("#cells").ariaSnapshot(),initial);
    await reveal();
    await click("#previous");
    await visible("#language");
    await page.goBack();
    await visible("#cells button[aria-current=true][data-slot='23']");
    await noAnnouncement();
    assert.equal(await find("#cells").ariaSnapshot(),initial);
    // Cancel while the outcome verifier has yielded and ensure it cannot publish later.
    const canceled=await page.evaluate(()=>{
      const reveal=document.getElementById("reveal");
      reveal.click();
      const started=reveal.disabled;
      document.getElementById("reset").click();
      return started && !reveal.disabled;
    });
    assert(canceled);
    await reveal();
    await click("#reveal");
    await hidden();
    assert.equal(await find("#live").textContent(),"Outcomes hidden.");
    await page.evaluate(()=>{URL.createObjectURL=()=>{throw new Error("download unavailable");};});
    await click("#save");
    await visible("#problem");
    assert.match(await find("#error").textContent(),/Export failed/);
    await click("#language");
    assert.match(await find("#error").textContent(),/导出/);
    await click("#retry");
    await noAnnouncement();
    assert(await find("#problem").isHidden());
    evidence.transitions=["reset","hash","back","interrupted","export"];
  }

  await ({controls,layout,paths,faults,links,transitions})[suite]();
  assert(!evidence.errors.length,JSON.stringify(evidence.errors));
  assert(evidence.requests.every(([protocol])=>["file","blob"].includes(protocol)));
}

async function main() {
  guard();
  assert(["controls","layout","paths","faults","links","transitions"].includes(suite));
  assert(["chrome","msedge"].includes(channel));
  fs.mkdirSync(local,{recursive:true});
  assert.equal(fs.realpathSync(local),local);
  const dir=fs.mkdtempSync(path.join(local,"023-"+channel+"-"+suite+"-"));
  console.log("Evidence:",path.relative(root,dir));
  for (const name of ["TEMP","TMP","TMPDIR"]) process.env[name]=dir;
  const {chromium}=require(require.resolve("playwright-core",{paths:[path.join(local,"lab-browser")]}));
  const browser=await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded",
      "--disable-background-networking","--disable-extensions","--disable-component-update"]});
  try {
    evidence.version=browser.version();
    const page=await browser.newPage({offline:true,acceptDownloads:true,locale:"zh-CN",viewport:{width:1366,height:900}});
    await inspect(page,dir);
    evidence.passed=true;
  } catch (error) {
    evidence.problem=String(error).slice(0,460);
    throw error;
  } finally {
    await browser.close();
    evidence.elapsed_ms=Date.now()-started;
    save(path.join(dir,"evidence.json"),JSON.stringify(evidence,null,2)+"\n");
  }
  console.log(JSON.stringify({passed:suite,ms:evidence.elapsed_ms,downloads:evidence.files.length,
    positions:evidence.cases.length,layouts:evidence.layouts.length,faults:evidence.faults.length}));
}
main().catch(e=>{ console.error(e); process.exitCode=1; });
