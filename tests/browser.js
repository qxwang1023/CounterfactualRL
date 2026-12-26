/* Optional real-browser checks. No server, no browser installation and no existing profile. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");
const root = fs.realpathSync(path.join(__dirname, ".."));
const local = path.join(root, ".local");
const channel = process.argv[2] || "msedge";
const roles = ["original","suffix","plan"];
const sha = file => createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const json = file => JSON.parse(fs.readFileSync(file,"utf8"));

function ready() {
  if (fs.existsSync(path.join(root,"STOP_REQUESTED"))) throw Error("Stopped by STOP_REQUESTED.");
}

async function run() {
  ready();
  assert.ok(["msedge","chrome"].includes(channel) && process.argv.length<=3,
    "Usage: node tests/browser.js [msedge|chrome]");
  fs.mkdirSync(local,{recursive:true});
  assert.equal(fs.realpathSync(local),local);
  const work=fs.mkdtempSync(path.join(local,"browser-"+channel+"-"));
  console.log("Local evidence:",path.relative(root,work));
  for (const key of ["TEMP","TMP","TMPDIR"]) process.env[key]=work;
  let chromium;
  try {
    const driver=require.resolve("playwright-core",{paths:[path.join(local,"lab-browser")]});
    ({chromium}=require(driver));
  } catch {
    throw Error("Optional playwright-core missing. See docs/browser-acceptance.md.");
  }
  const browser=await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded"]});
  const evidence={channel,version:browser.version(),pages:{},cases:[],widths:[]};
  const errors=[],external=[];
  try {
    const page=await browser.newPage({offline:true,acceptDownloads:true,locale:"zh-CN",
      viewport:{width:1366,height:800}});
    page.setDefaultTimeout(8000);
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if (m.type()==="error") errors.push(m.text());});
    page.on("request",r=>{if (/^https?:/i.test(r.url())) external.push(r.resourceType());});
    const find=selector=>page.locator(selector);
    const text=selector=>find(selector).textContent();
    const click=async selector=>{
      ready();
      if (await find("#toolsToggle").isVisible() && await find("#fileTools "+selector).count() &&
          !await find(selector).isVisible()) await find("#toolsToggle").click();
      await find(selector).click();
    };
    const settled=selector=>find(selector+'[aria-busy="false"]').waitFor();
    async function open(name) {
      ready();
      const file=path.join(root,"report",name+".html");
      const url=pathToFileURL(file).href;
      await page.goto(url);
      assert.equal(page.url(),url);
      await find("#map2 svg").waitFor();
      evidence.pages[name]=sha(file);
    }
    async function save(button,folder,pattern) {
      const [file]=await Promise.all([page.waitForEvent("download"),click(button)]);
      const name=file.suggestedFilename();
      assert.match(name,pattern);
      const target=path.join(folder,name);
      assert.ok(!fs.existsSync(target) && path.dirname(target)===folder);
      await file.saveAs(target);
      assert.equal(await file.failure(),null);
      return target;
    }
    async function choose(button,files) {
      const [picker]=await Promise.all([page.waitForEvent("filechooser"),click(button)]);
      assert.equal(picker.isMultiple(),Array.isArray(files));
      await picker.setFiles(files);
    }
    async function checkControls() {
      await click("#reset");
      assert.equal(await find("#scrub").inputValue(),"0");
      await click("#next");
      assert.equal(await find("#scrub").inputValue(),"1");
      await click("#back");
      await find("#speed").selectOption("350");
      await click("#play");
      await page.waitForFunction(()=>Number(document.querySelector("#scrub").value)>0);
      await click("#play");
      assert.equal(await find("#play").getAttribute("aria-label"),"播放");
      await find("#scrub").press("End");
      assert.ok(await find("#next").isDisabled());
      const box=await find("#scrub").boundingBox();
      await page.mouse.move(box.x+box.width-8,box.y+box.height/2);
      await page.mouse.down();
      await page.mouse.move(box.x+box.width/2,box.y+box.height/2,{steps:5});
      await page.mouse.up();
      assert.equal(await find("#scrub").inputValue(),"5");
      await click('#tape [data-t="1"]');
      await click('#tape [data-t="2"]');
      await click('#choices [data-a="S"]');
      assert.equal(await text("#divergence"),"照旧轨迹完全相同");
      assert.equal(await text("#outcome0"),await text("#outcome1"));
      await click('#choices [data-a="N"]');
      assert.equal(await text("#counter"),"2 / 10 步");
      assert.equal(await text("#outcome2"),"成功 · 10 步");
    }
    async function selfCheck() {
      await click("#selfCheck");
      await settled("#checkRows");
      assert.match(await text("#checkStatus"),/^6 \/ 6 项通过/);
    }
    async function review(files) {
      await choose("#reviewDownloads",files);
      await settled("#reviewRows");
      assert.match(await text("#reviewStatus"),/^3 \/ 3 条重新载入一致.*3 \/ 3 份字节一致$/);
    }
    async function badSnapshot(folder,files) {
      const edited=json(files[2]);
      const copy=path.join(folder,"damaged");
      fs.mkdirSync(copy);
      const corrupted=path.join(copy,path.basename(files[2]));
      edited.states[5].left-=3;
      fs.writeFileSync(corrupted,JSON.stringify(edited));
      await choose("#reviewDownloads",[...files.slice(0,2),corrupted]);
      await settled("#reviewRows");
      assert.match(await text("#reviewStatus"),/^2 \/ 3 条/);
      const trace=await save("#exportAcceptance",copy,/^acceptance-[\d-]+\.json$/);
      const report=json(trace);
      assert.equal(report.status,"failed");
      assert.equal(report.failures.length,1);
      assert.deepEqual(report.failures[0].fields,["left"]);
      assert.equal(report.failures[0].step,5);
      await choose("#importAcceptance",trace);
      await settled("#analysisPanel");
      assert.equal(await find("#analysisStatus").getAttribute("data-result"),"failed");
      assert.match(await text("#analysisFindings"),/剩余步数.*11/);
      await click("#analysisFindings button");
      assert.equal(await find("#scrub").inputValue(),"5");
      assert.equal(await find("#tracks").getAttribute("data-reference"),"plan");
      await click("#returnToReport");
      assert.ok(await find("#analysisFindings button:focus").count());
      await click("#closeAnalysis");
      await click("#closeReview");
    }
    async function landmarks() {
      const fork=await find("#picked").textContent();
      for (const [id,frame] of Object.entries({beforeFork:6,afterFork:7,endFrame:20,
        moment0:7,moment1:9,moment2:19})) {
        await click("#"+id);
        assert.equal(await find("#scrub").inputValue(),String(frame));
        assert.equal(await text("#picked"),fork);
        assert.equal(await find("#play").getAttribute("aria-label"),"播放");
      }
      await click("#afterFork");
      assert.equal(await text("#marginNow0"),"差 1 步");
      assert.equal(await text("#marginNow1"),"余 1 步");
      const file=await save("#saveComparison",work,/^decision-7\.json$/);
      const {original,suffix,plan}=json(file).reachability;
      assert.deepEqual([original.firstLost,suffix.firstLost,plan.firstLost],[7,9,null]);
      assert.equal(suffix.frames[8].margin,0);
      assert.equal(suffix.frames[9].margin,-1);
      assert.equal(plan.frames.at(-1).status,"won");
    }
    async function studyChecks() {
      await click("#studyLink");
      await find("#seedChart button").first().waitFor();
      assert.equal(await find("#seedChart button").count(),20);
      assert.match(await text("#pairCounts"),/18.*持平 1.*0.*持平 0.*20/);
      await click('[data-seed="114"]');
      await page.keyboard.press("ArrowRight");
      assert.match(await text("#seedTitle"),/种子 115/);
      assert.equal(await find("#seedChart button:focus").getAttribute("data-seed"),"115");
      await click('[data-seed="117"]');
      assert.equal(await text("#seedRows tr:last-child td:first-of-type"),"0.0000");
      await click("#allSeeds");
      assert.match(await text("#seedNote"),/\+0\.0246 至 \+0\.0301/);
      await page.setViewportSize({width:1366,height:800});
      await find(".pair-view").screenshot({path:path.join(work,"seeds.png")});
      const first=await save("#savePair",work,/^pairs-008-all-C1-B1\.json$/);
      assert.equal(json(first).summary.total.negative,20);
      await click('[data-axis="total"]');
      await find("#layout").selectOption("medium");
      await click('[data-seed="111"]');
      assert.equal(await text("#seedRows tr:last-child td:nth-of-type(2)"),"−0.4141");
      await find("#count").selectOption("4");
      await find("#pairSelect").selectOption("R4-B4");
      await page.setViewportSize({width:320,height:800});
      await find(".pair-view").screenshot({path:path.join(work,"seeds-phone.png")});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
      const other=await save("#savePair",work,/^pairs-008-medium-R4-B4\.json$/);
      assert.equal(json(other).costs.total.B4.raw,"B4T");
      assert.equal(json(other).points.length,20);
      evidence.pairs=[first,other].map(file=>({file:path.basename(file),sha256:sha(file)}));
    }
    async function filesAndReports(name,layout) {
      const folder=path.join(work,name);
      fs.mkdirSync(folder);
      const input=JSON.parse(await text("#payload"));
      const sample=input.cases.find(c=>c.id===input.initial);
      const expected=[sample.trace,...input.selfCheck[sample.id]];
      const snapshots=expected.reduce((total,tr)=>total+tr.states.length,0);
      await selfCheck();
      const files=[];
      for (let i=0;i<3;i++) {
        const selector='[data-download="'+i+'"]';
        const original=await find("#compactOriginal").isVisible()?"#compactOriginal":"#save";
        const file=await save(i===0?original:selector+":visible",folder,/^trace-\w+-\w+\.json$/);
        assert.equal(path.basename(file),"trace-"+layout+"-"+roles[i]+".json");
        assert.deepEqual(json(file),expected[i]);
        files.push(file);
      }
      await review([files[2],files[0],files[1]]);
      const saved=await save("#exportAcceptance",folder,/^acceptance-[\d-]+\.json$/);
      const report=json(saved);
      assert.equal(report.status,"passed");
      assert.equal(report.appVersion,"020");
      assert.equal(report.protocol,"file:");
      assert.equal(report.page,name+".html");
      assert.equal(report.browser.name,channel==="msedge"?"Microsoft Edge":"Google Chrome");
      assert.equal(report.browser.version.split(".")[0],browser.version().split(".")[0]);
      assert.equal(report.selfCheck.snapshots,snapshots);
      assert.equal(report.fileReview.snapshots,snapshots);
      assert.deepEqual(report.fileReview.files.map(f=>f.sha256),files.map(sha));
      await choose("#importAcceptance",saved);
      await settled("#analysisPanel");
      assert.equal(await find("#analysisStatus").getAttribute("data-result"),"passed");
      await choose("#verifyOriginals",files);
      await settled("#originalsPanel");
      assert.equal(await find("#originalsStatus").getAttribute("data-result"),"matched");
      await selfCheck();
      await review(files);
      const again=await save("#exportRetest",folder,/^acceptance-retest-[\d-]+\.json$/);
      assert.equal(json(again).status,"passed");
      await choose("#compareAcceptance",again);
      await settled("#pairPanel");
      assert.equal(await find("#pairStatus").getAttribute("data-result"),"passed");
      for (const button of ["#closeAnalysis","#closeReview","#closeCheck"]) await click(button);
      if (layout==="short") await badSnapshot(folder,files);
      for (const [i,file] of files.entries()) {
        await choose("#load",file);
        await find("#notice").filter({hasText:"已核验 "+expected[i].states.length+" 个快照"}).waitFor();
        const copy=path.join(folder,roles[i]);
        fs.mkdirSync(copy);
        const roundTrip=await save("#save",copy,/^trace-\w+-original\.json$/);
        assert.equal(sha(roundTrip),sha(file));
      }
      evidence.cases.push({page:name,layout,snapshots,step:sample.t,action:sample.alt,
        browser:report.browser,hashes:files.map(sha)});
      console.log(name,snapshots,"snapshots, downloads, reloads, reports and retest matched.");
    }

    await open("index");
    await checkControls();
    await filesAndReports("index","short");
    await page.setViewportSize({width:360,height:800});
    await open("branch");
    assert.ok(!await find("#fileTools").isVisible());
    await click("#toolsToggle");
    assert.ok(await find("#reviewDownloads").isVisible());
    await find("#reviewDownloads").press("Escape");
    assert.ok(!await find("#fileTools").isVisible());
    assert.ok(await find("#toolsToggle:focus").count());
    await landmarks();
    await filesAndReports("branch","medium");
    for (const name of ["manual","drift"]) {
      await open(name);
      await selfCheck();
    }
    await open("index");
    for (const width of [320,360,390,411,550,551,630,631,768,860,861,1001,1021,1261,1366]) {
      ready();
      await page.setViewportSize({width,height:800});
      const size=await page.evaluate(()=>{
        const bottom=sel=>Math.round(document.querySelector(sel).getBoundingClientRect().bottom);
        return {width:innerWidth,scroll:document.documentElement.scrollWidth,
          header:bottom(".topbar"),transport:bottom(".transport")};
      });
      assert.equal(size.scroll,width,"Unexpected page overflow at "+width);
      assert.ok(size.header<=100,"Crowded header at "+width);
      if (width<=390) assert.ok(size.transport<=800,"Controls below fold at "+width);
      evidence.widths.push(size);
      if ([320,390,1366].includes(width))
        await page.screenshot({path:path.join(work,"layout-"+width+".png")});
    }
    await studyChecks();
    assert.deepEqual(external,[]);
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(work,"checks.json"),JSON.stringify(evidence,null,2)+"\n");
    console.log(channel,evidence.version,evidence.widths.length,
      "widths passed. Local files, automated file choosers, no HTTP requests.");
  } finally {
    await browser.close();
  }
}

run().catch(error=>{console.error(error);process.exitCode=1;});
