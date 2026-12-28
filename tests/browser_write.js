/* Optional offline acceptance of the standalone paid-write diagnostic. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto");
const {performance}=require("node:perf_hooks");
const root=fs.realpathSync(path.join(__dirname,".."));
const local=path.join(root,".local");
const channel=process.argv[2]||"msedge";
const app=require("../web/write.js");
const read=p=>fs.readFileSync(p,"utf8");
const hash=p=>createHash("sha256").update(fs.readFileSync(p)).digest("hex");
const start=performance.now();
function guard() {
  if (fs.existsSync(path.join(root,"STOP_REQUESTED"))) throw Error("STOP_REQUESTED");
  assert(performance.now()-start<145000,"Stop before the local batch limit.");
}
async function main() {
  guard();
  assert(["msedge","chrome"].includes(channel));
  fs.mkdirSync(local,{recursive:true});
  assert.equal(fs.realpathSync(local),local);
  const dir=fs.mkdtempSync(path.join(local,"write-browser-"+channel+"-"));
  console.log("Evidence:",path.relative(root,dir));
  for (const key of ["TEMP","TMP","TMPDIR"]) process.env[key]=dir;
  const script=require.resolve("playwright-core",{paths:[path.join(local,"lab-browser")]});
  const {chromium}=require(script);
  const file=path.join(root,"report","write.html");
  const data=JSON.parse(read(file).split('id="records">')[1].split("</script>")[0]);
  const url=pathToFileURL(file).href;
  const browser=await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded","--disable-background-networking"]});
  const result={channel,version:browser.version(),sha256:hash(file),errors:[],requests:[],widths:[],downloads:[],cases:0};
  try {
    const page=await browser.newPage({offline:true,acceptDownloads:true,locale:"zh-CN",viewport:{width:1366,height:830}});
    page.setDefaultTimeout(6500);
    const find=s=>page.locator(s);
    const click=async s=>{guard(); await find(s).click();};
    const select=async(s,value)=>{guard(); await find(s).selectOption(String(value));};
    const screenshot=async(name,fullPage=false)=>page.screenshot({path:path.join(dir,name+".png"),fullPage});
    page.on("pageerror",e=>result.errors.push(e.message));
    page.on("console",e=>{if(e.type()==="error") result.errors.push(e.text());});
    page.on("request",r=>result.requests.push({type:r.resourceType(),kind:r.url().split(":")[0]}));
    async function expect(view) {
      guard();
      const m=app.inspect(data,view);
      const summary=await page.evaluate(()=>{
        const id=s=>document.getElementById(s);
        const rows=s=>Array.from(id(s).tBodies[0].rows,r=>Array.from(r.cells,c=>c.textContent));
        return {
          lang:document.documentElement.lang,
          key:["map","seed","time"].map(k=>id(k).value).join("/"),
          h:Number(document.querySelector("#horizons input:checked").value),
          cells:Object.fromEntries([...document.querySelectorAll("[data-cell]")].map(el=>[el.dataset.cell,
            Number(el.title.split(" · ").pop().replace("%",""))/100])),
          metrics:Object.fromEntries([...document.querySelectorAll("[data-effect]")].map(el=>[el.dataset.effect,
            Number(el.querySelector("strong span").title)/100])),
          E:Number(id("signedGap").querySelector("span").title)/100,
          times:Object.fromEntries([...document.querySelectorAll("[data-first]")].map(el=>[el.dataset.first,
            el.textContent.startsWith("h = ") ? Number(el.textContent.slice(4)) : null])),
          q:[...id("qTable").tBodies[0].rows].map(r=>[r.cells[0].textContent,...[...r.cells].slice(1).map(v=>Number(v.title))]),
          bills:rows("bills").map(r=>r.slice(1).map(Number)),
          selected:id("selection").textContent
        };
      });
      assert.equal(summary.key,view.key); assert.equal(summary.h,view.h);
      assert.equal(summary.lang,view.lang==="en"?"en":"zh-CN");
      assert.equal(Object.keys(summary.cells).length,4);
      for (const [key,n] of Object.entries(summary.cells)) assert(Math.abs(n-m.y[key])<1e-12,key);
      assert.equal(Object.keys(summary.metrics).length,4);
      for (const [key,n] of Object.entries(summary.metrics)) assert(Math.abs(n-m[key])<1e-12,key);
      assert(Math.abs(summary.E-m.E)<1e-12);
      assert.deepEqual(summary.times,m.first);
      assert.deepEqual(summary.q,Object.keys(m.record.source.before).map(a=>
        [a,...["before","M","R"].map(side=>m.record.source[side][a])]));
      assert.deepEqual(summary.bills,["real","charged","used","discarded","replay_writes","updates"].map(k=>[m.bill.M[k],m.bill.R[k]]));
      result.cases++;
    }
    async function save(view) {
      const [download]=await Promise.all([page.waitForEvent("download"),click("#save")]);
      const name=download.suggestedFilename();
      assert(/^C1-(short|medium|long)-\d{6}-\d{4}-\d{1,3}\.json$/.test(name));
      const target=path.join(dir,name);
      assert(!fs.existsSync(target));
      await download.saveAs(target);
      assert.deepEqual(JSON.parse(read(target)),app.caseFile(data,view));
      result.downloads.push({name,bytes:fs.statSync(target).size,sha256:hash(target)});
    }
    async function layout(width,lang) {
      guard();
      await page.setViewportSize({width,height:850});
      const check=await page.evaluate(()=>{
        const overflow=[];
        for (const el of document.querySelectorAll("section,table,button,td,th,header,nav,fieldset,.selectors,.choice,#headline,.effect,.heading")) {
          if (!el.getClientRects().length) continue;
          if (el.scrollWidth > el.clientWidth+2 || el.getBoundingClientRect().right > innerWidth+1) {
            overflow.push([el.id||el.className||el.localName,el.scrollWidth,el.clientWidth,el.textContent.trim().slice(0,48)]);
          }
        }
        return {width:innerWidth,scroll:document.documentElement.scrollWidth,overflow};
      });
      result.widths.push({lang,...check});
      assert(check.scroll<=width && !check.overflow.length,JSON.stringify(check));
    }
    await page.goto(pathToFileURL(path.join(root,"report","index.html")).href);
    await find("#map2 svg").waitFor();
    // The extra link must not cost a line in the original player's narrow metadata row.
    result.entry=[];
    for (const width of [320,360,390]) {
      guard();
      await page.setViewportSize({width,height:800});
      const entry=await page.evaluate(()=>{
        const box=s=>document.querySelector(s).getBoundingClientRect();
        const nav=box("#writeLink"), info=box("#mapName");
        return {width:innerWidth,linkRight:nav.right,overlap:Math.min(info.bottom,nav.bottom)-
          Math.max(info.top,nav.top),bottom:Math.round(box(".transport").bottom)};
      });
      assert(entry.linkRight<=width && entry.overlap>0 && entry.bottom<=800,JSON.stringify(entry));
      result.entry.push(entry);
    }
    await find("#writeLink").focus();
    await page.keyboard.press("Enter");
    await find("#matrix [data-cell=MM]").waitFor();
    await page.setViewportSize({width:1366,height:830});
    const first=app.initial(data);
    await expect(first);
    await screenshot("opening",true);
    await save(first);
    await click("#h16");
    await expect({...first,h:16});
    await page.keyboard.press("ArrowLeft");
    await expect({...first,h:0});
    await click('[data-time="512"]');
    await expect({...first,h:512});
    for (const [name,key] of Object.entries(data.examples)) {
      await click("[data-example="+name+"]");
      await expect({...first,key});
    }
    await select("#map","long"); await select("#seed",data.seeds.at(-1)); await select("#time",4500);
    await click("#h512");
    const last={lang:"en",key:"long/"+data.seeds.at(-1)+"/4500",h:512};
    await click("#language");
    await expect(last);
    const lastUrl=page.url();
    assert.equal(lastUrl,url+app.address(last));
    await page.reload();
    await expect(last);
    await save(last);
    await click("#sensitivity summary"); await click("#provenance summary");
    await click("#screenTitle");
    await click("#write details summary >> nth=0");
    await click("#write details summary >> nth=1");
    await click("#write details summary >> nth=2");
    if (data.evidence) {
      await click("#window > summary");
      assert((await find("#timeDetail").textContent()).includes("129"));
      await click("#drawsTitle");
      for (const [i,cells] of Object.values(data.evidence.census).entries()) {
        const displayed=await find("#drawsTable tbody tr").nth(i).locator("span").evaluateAll(nodes=>nodes.map(n=>Number(n.title)));
        assert.deepEqual(displayed,[cells.primary.mean.abs_E,cells.primary.mean.abs_mean_E,cells.reverse.mean.abs_E].map(v=>v*100));
      }
    }
    await click("[data-example=largest]");
    for (const [i,key] of ["missM","missR","missF"].entries()) {
      const count=app.ranked(data,first.h,key).length;
      assert.equal(Number(await find("#screen tbody tr").nth(i).locator("td").nth(1).textContent()),count);
    }
    await click("nav a[data-jump=selector]");
    await expect({...first,lang:"en"});
    for (const lang of ["en","zh"]) {
      if (lang==="zh") await click("#language");
      if (data.evidence) {
        const trace=find("[data-trace-cell=MM]");
        const pairs=data.evidence.conditional.positions[first.key].paired_D;
        const shown=await find("#casePairs tbody tr").evaluateAll(rows=>rows.map(r=>
          [...r.querySelectorAll("span[title]")].map(el=>Number(el.title))));
        assert.deepEqual(shown,["first","added","all"].map(k=>[pairs[k].primary.mean*100,
          pairs[k].reverse.mean*100,pairs[k].delta.se*100]));
        assert.equal(await find("#nextWrites details").count(),4);
        assert.equal(await trace.getAttribute("open"),"");
        assert((await trace.locator("summary").textContent()).includes("0.80% → 77.20% → 77.20%"));
        const real=await trace.locator("[data-stage=real]").textContent();
        assert(real.includes("#3257") && real.includes("{WAIT} → {N}") && real.includes("0.04650257"));
        assert((await trace.locator("[data-stage=model]").textContent()).includes("#3258"));
        await click("[data-trace-cell=RR] summary");
        assert.equal(await find("[data-trace-cell=RR] .trace-step:visible").count(),2);
      }
      for (const width of [1366,1050,980,830,770,560,412,375,350,320]) {
        await layout(width,lang);
        if ([1366,375].includes(width)) await screenshot(lang+"-"+width,true);
      }
    }
    await select("#filter","opposite");
    const match=app.ranked(data,128,"opposite");
    assert.equal(await find("[data-open]").count(),match.length);
    await click("[data-open] >> nth=0"); await expect({...first,key:match[0].key});
    await select("#filter","zero"); await click("#next");
    assert.equal(await find("[data-open] >> nth=0").getAttribute("data-open"),app.ranked(data,128,"zero")[8].key);
    await click("#prev");
    await page.goto(url+"#en/short/610015/1500/128");
    await page.waitForFunction(()=>document.documentElement.lang==="en");
    await expect({...first,lang:"en"});
    await page.goto(url+"#en/not-a-map/0/0/0");
    await find("#selection").filter({hasText:"Unrecognized address"}).waitFor();
    await expect({...first,lang:"en"});
    await click("#home");
    await find("#map2 svg").waitFor();
    assert(!result.errors.length,result.errors.join("\n"));
    assert(result.requests.every(r=>r.kind==="file" && r.type==="document"),JSON.stringify(result.requests));
    assert.equal(hash(file),result.sha256);
    guard(); result.ok=true;
  } finally {
    await browser.close();
    result.seconds=(performance.now()-start)/1000;
    fs.writeFileSync(path.join(dir,"summary.json"),JSON.stringify(result,null,2)+"\n");
  }
  console.log(JSON.stringify(result));
}
main().catch(e=>{console.error(e); process.exitCode=1;});
