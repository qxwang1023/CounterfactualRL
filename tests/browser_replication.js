/* Optional real-browser exercise. Uses installed Playwright Core and a disposable local profile. */
"use strict";
const fs = require("node:fs");
const assert = require("node:assert/strict");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");
const app = require("../web/replication_math.js");
const root = fs.realpathSync(path.join(__dirname,".."));
const channel = process.argv[2] ?? "msedge";
const capture = process.argv.includes("--capture");
const start = Date.now();
const read = p => fs.readFileSync(p,"utf8");
const fingerprint = p => createHash("sha256").update(fs.readFileSync(p)).digest("hex");

function guard() {
  assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")), "STOP_REQUESTED");
  assert(Date.now()-start<145000,"Stop before the local batch limit");
}

async function main() {
  guard();
  assert(["chrome","msedge"].includes(channel));
  const local = path.join(root,".local");
  fs.mkdirSync(local,{recursive:true});
  assert.equal(fs.realpathSync(local),local);
  const dir = fs.mkdtempSync(path.join(local,"022-browser-"+channel+"-"));
  console.log("Evidence:",path.relative(root,dir));
  for (const key of ["TEMP","TMP","TMPDIR"]) process.env[key] = dir;
  const lib = require.resolve("playwright-core",{paths:[path.join(local,"lab-browser")]});
  const {chromium} = require(lib);
  const file = path.join(root,"report","replication.html");
  const data = JSON.parse(read(file).split('id="replicationData">')[1].split("</script>")[0]);
  const url = pathToFileURL(file).href;
  const browser = await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded","--disable-background-networking"]});
  const result = {channel,version:browser.version(),sha256:fingerprint(file),errors:[],
    resources:[],layouts:[],downloads:[],views:[],checkpoints:[]};
  try {
    const page = await browser.newPage({offline:true,acceptDownloads:true,locale:"zh-CN",
      viewport:{width:1366,height:850}});
    page.setDefaultTimeout(8000);
    const find = selector => page.locator(selector);
    const click = async selector => {guard(); await find(selector).click();};
    const select = async (selector,value) => {guard(); await find(selector).selectOption(String(value));};
    function log(s) {
      guard();
      result.checkpoints.push(s);
    }
    page.on("pageerror", e => result.errors.push(e.message));
    page.on("console",e => {if (e.type()==="error") result.errors.push(e.text());});
    page.on("request",r => result.resources.push([r.resourceType(),r.url().split(":")[0]]));
    async function screenshot(name) {
      if (!capture) return;
      guard();
      await page.screenshot({path:path.join(dir,name+".png"),animations:"disabled"});
    }
    async function expect(view) {
      guard();
      const recorded = app.track(data,view);
      const selected = recorded.rows[recorded.times.indexOf(view.h)];
      const ui = await page.evaluate(() => {
        const id = k => document.getElementById(k);
        const number = s => s==="≈0" ? 0 : Number(s.replace("−","-").replace("%",""));
        const list = s => [...document.querySelectorAll(s)].map(el => number(el.textContent.trim()));
        return {
          lang:document.documentElement.lang,
          sample:document.querySelector("#cohorts [aria-pressed=true]").dataset.cohort,
          key:["map","seed","time"].map(k => id(k).value).join("/"),
          slot:Number(id("scrub").value),last:Number(id("scrub").max),h:id("h").textContent,
          probabilities:list("#matrix td strong"),contrasts:list("#effects dd:last-of-type"),
          checks:list("#horizons [aria-pressed=true]"), hash:location.hash, error:!id("error").hidden,
          meaningful:id("selection").textContent,source:id("write").textContent,
          conditional:id("conditional")?.textContent ?? null,
          parts:id("components").hidden ? null : [...document.querySelectorAll("#components .metric strong")]
            .map(el => number(el.textContent.trim().split(" ")[0])),
          example:document.querySelector("#timeline svg")?.getAttribute("aria-label")
        };
      });
      assert.equal(ui.lang,view.lang==="zh"?"zh-CN":"en");
      assert.equal(ui.sample,view.cohort);
      assert.equal(ui.key,view.key);
      assert.equal(ui.h,"h = "+view.h);
      assert.equal(ui.slot,recorded.times.indexOf(view.h));
      assert.equal(ui.last,recorded.times.length-1);
      assert.equal(ui.error,false);
      assert.equal(ui.hash,app.address(view));
      assert(ui.meaningful.includes(String(view.key.split("/")[1])));
      assert(ui.source.includes(String(recorded.event.ticket[1])));
      assert(ui.example.includes("h = "+view.h));
      assert.deepEqual(ui.checks,selected.scheduled?[view.h]:[]);
      assert.equal(ui.probabilities.length,4);
      assert.equal(ui.contrasts.length,5);
      const diagnostic = app.diagnostic(data,view);
      if (diagnostic) {
        assert.equal(ui.parts.length,2);
        for (const [i,value] of ui.parts.entries()) {
          assert(Math.abs(value-100*[diagnostic.real,diagnostic.model][i])<=.000501);
        }
      } else assert.equal(ui.parts,null);
      if (view.cohort==="022") assert(ui.conditional.includes((data.diagnostics.large_miss.rate*100).toFixed(1)+"%"));
      else assert.equal(ui.conditional,null);
      ui.probabilities.forEach((v,i) => assert(Math.abs(v-selected.y[i]*100)<=.000501));
      ui.contrasts.forEach((v,i) => assert(Math.abs(v-selected.metrics[["D","FM","FR","F","E"][i]]*100)<=.000501));
      result.views.push(app.address(view));
    }
    async function layout(width,lang) {
      guard();
      await page.setViewportSize({width,height:850});
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const report = await page.evaluate(() => {
        const errors = [];
        const elements = "header,nav,main,section,article,fieldset,button,select,details,summary,table,td,th,output,dl,code,.forest-row,.metrics,.metric";
        for (const el of document.querySelectorAll(elements)) {
          if (!el.getClientRects().length) continue;
          const box = el.getBoundingClientRect();
          if (el.scrollWidth>el.clientWidth+2 || box.right>innerWidth+1 || box.left< -1) {
            errors.push([el.id || el.className || el.localName,el.clientWidth,el.scrollWidth,
              el.textContent.trim().slice(0,42)]);
          }
        }
        const blank = [...document.querySelectorAll("button,a,summary")].filter(el =>
          el.getClientRects().length && !el.getAttribute("aria-label") && !el.textContent.trim()).length;
        return {width:innerWidth,scroll:document.documentElement.scrollWidth,errors,blank};
      });
      assert.equal(report.width,width);
      result.layouts.push({lang,...report});
      // Inspect every viewport before reporting layout failures.
    }
    async function download(button,view,filtered) {
      guard();
      const [item] = await Promise.all([page.waitForEvent("download"),click(button)]);
      const name = item.suggestedFilename();
      assert(/^C1-02[12]-[a-z0-9-]+\.(csv|json)$/.test(name));
      const dest = path.join(dir,name);
      assert(!fs.existsSync(dest));
      await item.saveAs(dest);
      const content = read(dest);
      const record = app.track(data,view);
      if (button==="#save") {
        const file = JSON.parse(content);
        assert.deepEqual(file,app.exportCase(data,view,record));
        assert.equal(file.selected.h,view.h);
        assert.equal(file.observations.length,record.path ? 513 : 4);
      } else if (button==="#timingCSV") {
        assert.equal(name,"C1-022-timing.csv");
        assert.equal(content,app.exportTiming(data));
        assert.equal(content.trimEnd().split("\r\n").length,data.dense.overall.n+1);
      } else {
        const chosen = filtered ?? record.rows.map(r => ({...r,key:view.key,scope:record.scope}));
        assert.equal(content,app.exportRows(view.cohort,chosen));
        assert.equal(content.trimEnd().split("\r\n").length,chosen.length+1);
      }
      result.downloads.push({name,bytes:fs.statSync(dest).size,sha256:fingerprint(dest)});
    }
    await page.goto(pathToFileURL(path.join(root,"report","index.html")).href);
    await find("#replicationStudy").waitFor();
    for (const width of [320,390,1366]) {
      await page.setViewportSize({width,height:850});
      const entry = await find("#replicationStudy").boundingBox();
      assert(entry && entry.x>=0 && entry.x+entry.width<=width+1 && entry.height>=24);
    }
    await find("#replicationStudy").focus();
    await page.keyboard.press("Enter");
    await find("#matrix td").first().waitFor();
    assert(page.url().startsWith(url));
    const first = app.initial(data);
    await expect(first);
    const examples = data.cohorts["022"].examples;
    const distinct = new Set([...Object.values(examples),...Object.values(data.dense.examples)].filter(Boolean));
    assert.equal(await find("#examples button").count(),distinct.size);
    assert.equal(await find('#examples [aria-pressed="true"]').count(),1);
    assert.equal(examples.miss,first.key);
    assert.equal(examples.blind,first.key);
    assert((await find("#sharedExample").textContent()).includes("双流都为零"));
    await screenshot("desktop");
    await click('nav a[href="#case"]');
    await screenshot("desktop-case");
    await click("#trace summary");
    await download("#save",first);
    await download("#csv",first);
    await find("#scrub").focus();
    await page.keyboard.press("ArrowRight");
    await expect({...first,h:129});
    await page.keyboard.press("End");
    await expect({...first,h:512});
    assert(await find("#forward").isDisabled());
    await page.keyboard.press("Home");
    await expect({...first,h:0});
    assert(await find("#back").isDisabled());
    await click("#forward");
    await expect({...first,h:1});
    await click("#back");
    await click('#horizons [data-jump="16"]');
    await expect({...first,h:16});
    await click("#language");
    await expect({...first,lang:"en",h:16});
    assert((await find("#sharedExample").textContent()).includes("Both locks zero"));
    log("Navigation, key controls, 513 rows and downloads");
    const sparse = Object.keys(data.cohorts["022"].events).find(key => !data.curves[key]);
    const [m,s,t] = sparse.split("/");
    for (const [k,v] of [["map",m],["seed",s],["time",t]]) await select("#"+k,v);
    await expect({lang:"en",cohort:"022",key:sparse,h:16});
    await find("#scrub").focus();
    await page.keyboard.press("ArrowRight");
    const coarse = {lang:"en",cohort:"022",key:sparse,h:128};
    await expect(coarse);
    assert(await find("#sharedExample").isHidden());
    await download("#csv",coarse);
    assert.equal(await find("#timeline .series").count(),0);
    await click("#prior");
    await expect(app.initial(data,"en","021"));
    await expect({lang:"en",cohort:"021",key:"short/610015/1500",h:128});
    await download("#save",app.initial(data,"en","021"));
    await download("#timingCSV",app.initial(data,"en","021"));
    await click("#fresh");
    await expect({...first,lang:"en"});
    log("Sparse views and historical case");
    for (const tag of ["hidden","most_loss"]) {
      const lost = data.dense.examples[tag];
      if (!lost) continue;
      await click("[data-example="+tag+"]");
      await expect({lang:"en",cohort:"022",key:lost,h:data.dense.peak_h[lost]});
    }
    const ordered = app.cohortRows(data,"022");
    await click("#showSevere");
    assert.equal(await find("#filter").inputValue(),"severe");
    assert(await find("#filter").evaluate(el => el===document.activeElement));
    const severe = app.filterRows(ordered,"severe");
    assert.equal(severe.length,data.cohorts["022"].tables[128].overall.screening.F.missed_tail);
    await download("#export",{...first,lang:"en"},severe);
    await select("#filter","tail");
    const tails = app.filterRows(ordered,"tail");
    if (tails.length) await download("#export",{...first,lang:"en"},tails);
    await select("#filter","miss");
    if (app.filterRows(ordered,"miss").length) {
      await find("#cases button").first().click();
      await expect({lang:"en",cohort:"022",key:app.filterRows(ordered,"miss")[0].key,h:128});
    }
    await select("#filter","all");
    await click("#next");
    assert((await find("#range").textContent()).startsWith("9–"));
    await click("#previous");
    await find("#groups button").first().click();
    await expect({lang:"en",cohort:"022",key:app.group(ordered,"short",1500).top,h:128});
    await click("[data-example=largest]");
    log("Filters and map-by-intervention cross-links");
    // Opening a disclosure changes the list of matches. Keep the locator stable.
    for (const d of await page.locator("details").all()) {
      if (await d.getAttribute("open")===null) await d.locator(":scope > summary").click();
    }
    assert.equal(await page.locator("details:not([open])").count(),0);
    for (const language of ["en","zh"]) {
      if (language==="zh") await click("#language");
      for (const width of [1366,956,768,600,390,320]) await layout(width,language);
      await click('nav a[href="#overview"]');
      await screenshot(language+"-narrow");
      await click('nav a[href="#case"]');
      await screenshot(language+"-case");
    }
    const failures = result.layouts.filter(r => r.scroll>r.width || r.errors.length || r.blank);
    assert.equal(failures.length,0,JSON.stringify(failures));
    await page.setViewportSize({width:1280,height:840});
    await page.goto(url+"#en/021/short/610015/1500/129");
    await find("#selection").filter({hasText:"610015"}).waitFor();
    await expect({lang:"en",cohort:"021",key:"short/610015/1500",h:129});
    await page.goto(url+"#en/022/"+sparse+"/127");
    await find("#error").waitFor();
    await click("[data-example=largest]");
    await expect({...first,lang:"en"});
    assert.equal(await find("#home").getAttribute("href"),"index.html");
    assert.equal(await find("#archive").getAttribute("href"),"write.html");
    await click("#archive");
    await find("#replicationLink").waitFor();
    await click("#replicationLink");
    await find("#matrix td").first().waitFor();
    await expect(first);
    await click("#home");
    await find("#replicationStudy").waitFor();
    assert.deepEqual(result.errors,[]);
    assert(result.resources.every(([kind,scheme]) => kind==="document" && scheme==="file"));
    log("Bilingual widths, valid and missing deep links, local-only page");
    result.passed = true;
  } finally {
    await browser.close();
    result.seconds = (Date.now()-start)/1000;
    fs.writeFileSync(path.join(dir,"checks.json"),JSON.stringify(result,null,2)+"\n");
  }
  console.log(channel,result.version,result.views.length,"views,",result.layouts.length,"layouts,",
    result.downloads.length,"downloads,",result.seconds,"seconds");
}
main().catch(e => { console.error(e); process.exitCode=1; });
