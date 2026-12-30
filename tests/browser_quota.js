/* Optional offline browser checks. Uses the installed channel and a disposable browser
 * profile. Run one suite per process, e.g. node tests/browser_quota.js chrome stages.
 * An optional fourth argument names an extracted, byte-identical report under .local/.
 */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const Q=require("../web/quota_queue.js"),base=require("../web/screen_queue.js");
const S=require("../web/quota_sheet.js")(Q,base);
const R=require("../web/quota_reveal.js")(Q,S,base,require("../web/engine.js"));
const root=fs.realpathSync(path.resolve(__dirname,".."));
const scratch=path.join(root,".local");
const hash=data=>createHash("sha256").update(data).digest("hex");
const flag=path.join(root,"STOP_REQUESTED");
const clock=Date.now();
function checkTime() {
  assert(!fs.existsSync(flag),"STOP_REQUESTED");
  assert(Date.now()-clock<130000,"end the browser batch under 150 s");
}
const script=(html,name)=>html.split(`<script id="quota-${name}" type="application/json">`)[1].split("</script>")[0];
const read=file=>fs.readFileSync(file,"utf8");
const permitted=folder=>fs.realpathSync(folder).startsWith(scratch+path.sep);
function reference(dir,name) {
  const known=path.join(root,"report",name+".html");
  if (!dir) return known;
  assert(permitted(dir),"use a local extraction");
  const candidate=path.join(fs.realpathSync(dir),name+".html");
  assert.equal(fs.realpathSync(candidate),candidate);
  assert.equal(hash(fs.readFileSync(known)),hash(fs.readFileSync(candidate)));
  return candidate;
}
async function inspect(page,file,log) {
  const html=read(file),url=pathToFileURL(file).href;
  const n=log.blocks;
  const input=Q.initial(JSON.parse(script(html,"input")),n);
  const truth=()=>JSON.parse(script(html,"outcome"));
  const find=s=>page.locator(s);
  const click=async s=>{checkTime();await find(s).click();};
  const show=s=>find(s).waitFor({state:"visible"});
  const hidden=async s=>assert(await find(s).isHidden(),"hidden "+s);
  const select=async(s,k)=>{checkTime();await find(s).selectOption(String(k));};
  const choose=r=>click(`[data-rate="${r}"]`);
  const stage=async k=>{
    await show("body[data-stage='"+k+"'],#problem:not([hidden])");
    assert(await find("#problem").isHidden(),await find("#error").textContent());
    assert.equal(await find(".step[aria-current]").getAttribute("data-stage"),String(k));
    assert.equal(await find("#workflow").getAttribute("aria-busy"),"false");
  };
  const press=async(k,selector="#nextStep")=>{await click(selector);await stage(k);};
  const occluded=async()=>{
    for (const s of ["#overview","#examples","#findings","#jump"]) await hidden(s);
    assert.equal(await find(".cellTruth,.hit,.keyMap,#scope option[value=missed]").count(),0);
    for (const s of ["#overview","#analysis","#examples","#changesTitle","#changesBody"]) assert.equal(await find(s).textContent(),"");
  };
  const readings=()=>page.evaluate(()=>window.packetReads.slice());
  const open=async()=>{
    await page.goto(url);
    await stage(1);
  };
  const go=async j=>{
    const number=find("#number");
    await number.fill(String(j));
    await number.press("Enter");
    await page.waitForFunction(idx=>document.querySelector(".meterTop")?.textContent.includes(idx)
      && document.getElementById("workflow").getAttribute("aria-busy")==="false",S.block(j));
    assert.equal(await number.inputValue(),String(j));
  };
  log.file=hash(html);
  page.setDefaultTimeout(18000);
  page.on("console",m=>{if(["warning","error"].includes(m.type()))log.errors.push(m.text().slice(0,160));});
  page.on("pageerror",e=>log.errors.push(e.message.slice(0,160)));
  page.on("request",r=>log.requests.push([new URL(r.url()).protocol,r.resourceType()]));
  await page.addInitScript(()=>{
    let proto=HTMLScriptElement.prototype;
    while(!Object.hasOwn(proto,"textContent")) proto=Object.getPrototypeOf(proto);
    const prop=Object.getOwnPropertyDescriptor(proto,"textContent");
    window.packetReads=[];
    Object.defineProperty(proto,"textContent",{
      ...prop,get() {
        if (this.id==="quota-outcome" || this.id==="quota-input") window.packetReads.push(this.id);
        return prop.get.call(this);
      }
    });
  });
  async function download(expected,type) {
    checkTime();
    const waiting=page.waitForEvent("download");
    await click("#save"+type.toUpperCase());
    const item=await waiting;
    const data=fs.readFileSync(await item.path());
    const body=type==="json"?Q.stable(expected)+"\n":S.csv(expected);
    const file=["quota",S.block(expected.block),expected.percent,expected.stage].join("-")+"."+type;
    assert.equal(item.suggestedFilename(),file);
    assert.equal(hash(data),hash(body),file);
    if (expected.stage!=="revealed") {
      assert(!/"(?:first|target|online|seed|outcomes|receipts)"\s*:/.test(body));
      assert(!/,(?:mm_minus_rr|target|first_action_split|audited_at_5)(?:,|\r)/.test(body));
    }
    log.downloads.push({file,bytes:data.length,sha256:hash(data)});
    await item.delete();
  }
  async function exportsAt(k,index) {
    let current=await S.allocate(input,index);
    if (k>1) current=await S.rank(current);
    const after=k===3?truth():null;
    if (after) current=R.join(current,after.blocks[index]);
    for (const rate of [2,10,5]) {
      await choose(rate);
      const expected=k===3?R.exportBlock(input,current,rate,after):S.exportBlock(input,current,rate);
      assert.equal(Number(await find(".capacity strong").textContent()),expected.seats);
      assert.equal(await find(".routeSeat").count(),2*expected.seats);
      if(k>1)assert.equal(await find(".pick").count(),4*expected.seats);
      for (const type of ["json","csv"]) await download(expected,type);
    }
  }
  async function stages() {
    await open();
    await occluded();
    await hidden("#decisions");
    assert(await find('[data-stage="3"]').isDisabled());
    assert(await find("#prevBlock").isDisabled());
    assert.equal(await find(".sceneTile").count(),9);
    const index=n-1;
    await go(index);
    assert(await find("#nextBlock").isDisabled());
    await exportsAt(1,index);
    assert.deepEqual(await readings(),["quota-input"]);
    await press(2);
    await occluded();
    await exportsAt(2,index);
    assert.deepEqual(await readings(),["quota-input"]);
    await press(3,"#reveal");
    assert.deepEqual(await readings(),["quota-input","quota-outcome"]);
    const primary=await find("#overview").textContent();
    assert.equal(await find(".cellTruth").count(),9);
    await exportsAt(3,index);
    assert.equal(Number(await find("#bar").getAttribute("value")),20000);
    assert.equal(Number(await find("#bar").getAttribute("max")),20000);
    assert.match(await find("#analysis").textContent(),/11 个区间/);
    await go(0);
    assert.equal(await find("#overview").textContent(),primary);
    await press(1);
    await occluded();
    assert.equal(await find("#number").inputValue(),"0");
    assert.equal(await find("#rows").textContent(),"");
    await press(2);
    assert.deepEqual(await readings(),["quota-input","quota-outcome","quota-input"]);
    await occluded();
    log.stages=["allocation","decision","revealed","restart","decision"];
  }

  async function controls() {
    await open();
    assert.equal(await find("html").getAttribute("lang"),"zh-CN");
    await click("#language");
    assert.equal(await find("html").getAttribute("lang"),"en");
    for(const x of ["", "-1", "0.5", String(n)]) {
      await find("#number").fill(x);
      await find("#number").press("Enter");
      assert.match(await find("#feedback").textContent(),/Enter a block/);
      assert.equal(await find("#number").inputValue(),"0");
    }
    await click("#nextBlock");
    await page.waitForFunction(()=>document.getElementById("number").value==="1");
    await click("#prevBlock");
    await page.waitForFunction(()=>document.getElementById("number").value==="0");
    await click("#formula summary");
    assert.match(await find("#formulaText").innerText(),/priority|priorit/i);
    for(let i=0;i<9;i++) {
      const tile=`.sceneTile[data-cell="${i}"]`;
      await click(tile);
      assert.equal(await find(tile).getAttribute("aria-pressed"),"true");
      assert.match(await find("#allocationDetail h3").innerText(),new RegExp(String(1500*(1+i%3))));
      assert(await find(tile).evaluate(el=>el===document.activeElement));
    }
    await press(2,".step[data-stage='2']");
    await occluded();
    const current=await S.rank(await S.allocate(input,0));
    const expected=await find("#rule option").evaluateAll(xs=>xs.map(x=>x.value));
    assert.deepEqual(expected,Q.rules);
    await select("#scope","selected");
    for (const key of Q.rules) {
      await select("#rule",key);
      assert.deepEqual(await find("#rows tr[data-row]").evaluateAll(xs=>xs.map(x=>Number(x.dataset.row))),
        S.chosen(current,key,5));
    }
    for (const key of S.four) {
      await click(`[data-rule="${key}"]`);
      assert.equal(await find("#rule").inputValue(),key);
      const first=S.chosen(current,key,5)[0];
      if (first!==undefined) {
        assert.equal(Number(await find(".pick[aria-pressed=true]").getAttribute("data-ticket")),first);
        await click(`.pick[data-method="${key}"][data-ticket="${first}"]`);
        assert.equal(Number(await find(".focused").getAttribute("data-row")),first);
      }
    }
    await select("#scope","all");
    await click("#forwardPage");
    assert.match(await find("#pageCount").textContent(),/Page 2/);
    await click("#backPage");
    assert(await find("#backPage").isDisabled());
    for(let i=0;i<9;i++) {
      await select("#scene",i);
      assert.equal(await find("tr[data-row]").count(),8);
      for(const scope of ["outside","marked","pool","all"]) {
        await select("#scope",scope);
        const ids=await find("tr[data-row]").evaluateAll(xs=>xs.map(x=>Number(x.dataset.row)).sort((a,b)=>a-b));
        const match=r=>({all:true,outside:!r.eligible,marked:r.flag,pool:r.eligible}[scope]);
        assert.deepEqual(ids,current.rows.filter(r=>r.scene===i && match(r)).map(r=>r.id));
      }
    }
    await select("#scene","all");
    await click("#rows tr[data-row]:nth-child(2) button");
    await click("#position summary");
    assert.match(await find("#position .fraction").first().innerText(),/p = |MM − RM/);
    await press(3);
    for(const tab of ["room","methods","time","stress","compare"]) {
      await click(`[data-tab="${tab}"]`);
      assert((await find("#analysis table").count())>0);
      assert(!/[一-龥。；，]|NaN|undefined/.test(await find("#analysis").textContent()));
    }
    for(const scope of ["missed","targets"]) await select("#scope",scope);
    await click("#language");
    assert.match(await find("#analysis").innerText(),/精排/);
    await press(2,".step[data-stage='2']");
    await occluded();
    assert.equal(await find("#scope").inputValue(),"pool");
    log.controls={scenes:9,methods:expected.length,tabs:5,invalid_inputs:4};
  }
  async function paths() {
    await open();
    await press(2);await press(3);
    const after=truth();
    for (const tag of R.cases) {
      await click(`[data-example="${tag}"]`);
      const card=after.examples.cards[tag];
      if(!card){
        assert.match(await find("#examples .empty").innerText(),/没有/);
        log.cases.push({tag,empty:true});
        continue;
      }
      for(const role of ["missed","witness"]) {
        if(card[role]===null) continue;
        const id=card[role], event=after.examples.traces[card.block+"/"+id];
        await click(`[data-role="${role}"]`);
        assert.equal(Number(await find("#lag").inputValue()),event.first??0);
        assert.equal(await find(".keyMap").count(),2);
        assert.equal(await find(".actionTrack i").count(),128);
        const ticks=await find("[data-lag]").evaluateAll(xs=>Array.from(new Set(xs.map(x=>Number(x.dataset.lag)))));
        for(const h of ticks) {
          await click(`[data-lag="${h}"]:not(.jumpSplit)`);
          assert.equal(Number(await find("#lag").inputValue()),h);
          assert.equal(await find(".lagLabel b").innerText(),"h = "+h);
          assert.equal(await find("#lagPrev").isDisabled(),h===0);
          assert.equal(await find("#lagNext").isDisabled(),h===128);
        }
        await find("#lag").press("Home");
        await click("#lagNext");
        assert.equal(await find("#lag").inputValue(),"1");
        await find("#lag").press("ArrowRight");
        assert.equal(await find("#lag").inputValue(),"2");
        await click("#lagPrev");
        assert.equal(await find("#lag").inputValue(),"1");
        await find("#lag").press("End");
        if(event.first) {
          await click(".jumpSplit");
          assert.equal(Number(await find("#lag").inputValue()),event.first);
        }
        await click("#goCase");
        await page.waitForFunction(ticket=>Number(document.querySelector(".focused")?.dataset.row)===ticket
          && document.getElementById("workflow").getAttribute("aria-busy")==="false",id);
        assert.equal(await find("#rule").inputValue(),card.rule);
        assert.equal(Number(await find("#number").inputValue()),card.block);
        assert.equal(await find(".focused").evaluate(el=>el.classList.contains("paid")),role==="witness");
        log.cases.push({tag,role,ticks:ticks.length});
      }
    }
  }

  async function layout() {
    await open();
    const measure=async(width,name,language)=>{
      checkTime();
      const view=await page.evaluate(()=>{
        const body=document.documentElement;
        const visible=e=>e.getClientRects().length>0 && e.clientWidth>0;
        const all=s=>[...document.querySelectorAll(s)].filter(visible);
        const over=all("main *,header *,footer *").filter(e=>!e.closest("svg") &&
          e.scrollWidth>e.clientWidth+2 && getComputedStyle(e).overflowX==="visible")
          .map(e=>e.id||e.className||e.localName);
        const tall=all(".axis span").some(e=>e.clientHeight>parseFloat(getComputedStyle(e).lineHeight)+1);
        const broken=all("button,select,input,summary,a,svg[role=img],progress").filter(e=>{
          if(e.getAttribute("aria-label")||e.getAttribute("aria-labelledby")||e.innerText?.trim()||e.labels?.length)
            return false;
          return !e.closest("[aria-hidden=true]");
        }).map(e=>e.id||e.className||e.localName);
        const show=all("main *:not(script)").map(e=>e.children.length?"":e.textContent).join(" ");
        return {width:body.clientWidth,height:body.scrollHeight,scroll:body.scrollWidth,
          lang:body.lang,regional:show.match(/[一-龥。；，]/)?.[0]??null,over,tall,broken,
          invalid:/undefined|NaN|Infinity|\[object Object\]/.test(show),
          horizontal:all(".tableWrap").filter(e=>e.scrollWidth>e.clientWidth+2).length};
      });
      log.layouts.push({name,...view});
      assert.equal(view.lang,language);
      assert.equal(view.width,width);
      assert.equal(view.scroll,width,language+" "+width+" "+name);
      assert.deepEqual(view.over,[],language+" "+width+" "+name+" overflow");
      assert.deepEqual(view.broken,[],language+" "+width+" "+name+" labels");
      assert(!view.tall,"axis labels on one line");
      assert(!view.invalid,"invalid text");
      if(language==="en")assert(!view.regional,"untranslated text "+view.regional);
    };
    for(const stage of [1,2,3]) {
      if(stage>1)await press(stage);
      for(const lang of ["zh-CN","en"]) {
        if(lang!==await find("html").getAttribute("lang"))await click("#language");
        await choose(10);
        for(const width of [320,375,480,768,1024,1366]) {
          await page.setViewportSize({width,height:824});
          for(const tag of stage===3?["compare","room","time","methods","stress"]:["step"+stage]) {
            if(stage===3)await click(`[data-tab="${tag}"]`);
            await page.evaluate(()=>{for(const details of document.querySelectorAll("details"))details.open=true;});
            await measure(width,tag,lang);
          }
        }
      }
    }
    await page.emulateMedia({media:"print"});
    await page.setViewportSize({width:1060,height:850});
    assert(await find("#overview").isVisible());
    assert(await find("#workflow").isHidden());
    assert(await find("#examples").isVisible());
  }
  async function faults() {
    const vocabulary=async()=>{
      const checks=await page.evaluate(()=>{
        const box=document.createElement("div");
        const display=QuotaMarkup(window,QuotaQueue);
        display.replace(box,'<i style="left:7.5%;width:0%">1 &lt; 2</i>');
        const original=box.firstChild;
        const failures=[];
        for(const markup of ['<aside>annotation</aside>','<b lang="en">control</b>',
          '<a href="#unknown">link</a>','<div id="other"></div>',
          '<span style="width:12px">unit</span>', '<svg><path fill="orange"/></svg>',
          '<input type="number">']) {
          try{display.replace(box,markup);}
          catch(e){failures.push(e.message);}
        }
        return [original===box.firstChild,box.textContent,failures];
      });
      assert.deepEqual(checks,[true,"1 < 2",["display tag","display field","display link",
        "display identifier","chart coordinates","map color","control type"].map(s=>"quota/"+s)]);
      log.rejected_fields=checks[2].length;
    };
    const problem=async re=>{
      await show("#problem");
      const error=await find("#error").innerText();
      assert.match(error,re);
      await hidden("#ready");
      await hidden("#workflow");
      await occluded();
      log.faults.push(error.split("(").at(-1).replace(")",""));
      await click("#language");
      assert.match(await find("#error").innerText(),/failed|Open the extracted|Export|Local resampling/);
      await click("#language");
    };
    const restart=async()=>{
      await click("#retry");
      await stage(1);
      await occluded();
    };
    await open();
    await vocabulary();
    await page.evaluate(()=>{
      const node=document.querySelector("#quota-outcome");
      node.append(document.createTextNode(" "));
    });
    await press(2);
    assert.deepEqual(await readings(),["quota-input"]);
    await click("#nextStep");
    await problem(/outcome checksum/);
    await page.evaluate(()=>document.querySelector("#quota-outcome").lastChild.remove());
    await restart();
    await page.evaluate(async()=>{
      const el=document.querySelector("#quota-outcome");
      const content=JSON.parse(el.textContent);
      // Flip a secondary endpoint and update the outer checksum. The independent
      // bootstrap must reject the altered evidence even with a consistent envelope.
      content.stats.bootstrap.estimates.ordering_at_new.ci99.exact[0]="1234567/89";
      el.textContent=JSON.stringify(content);
      const bytes=new TextEncoder().encode(el.textContent);
      const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
      document.body.dataset.outcomeSha=Array.from(hash,b=>b.toString(16).padStart(2,"0")).join("");
    });
    await press(2);
    await click("#nextStep");
    await problem(/quota\/bootstrap exact endpoints/);
    await open();
    await page.evaluate(()=>document.querySelector("#quota-input").append(document.createTextNode(" ")));
    await press(2);
    await click(".step[data-stage='1']");
    await problem(/input checksum/);
    await page.evaluate(()=>document.querySelector("#quota-input").lastChild.remove());
    await restart();
    await page.evaluate(()=>{
      window.keepCrypto=Object.getOwnPropertyDescriptor(window,"crypto");
      Object.defineProperty(window,"crypto",{configurable:true,value:{}});
    });
    await click("#nextStep");
    await problem(/hash support/);
    await page.evaluate(()=>Object.defineProperty(window,"crypto",window.keepCrypto));
    await restart();
    await page.evaluate(()=>{window.keepBlob=URL.createObjectURL;URL.createObjectURL=()=>{throw Error("unsupported");};});
    await click("#saveCSV");
    await problem(/导出/);
    await page.evaluate(()=>{URL.createObjectURL=window.keepBlob;});
    await restart();
  }
  async function mobile() {
    await open();
    const tap=async s=>{checkTime();await find(s).tap();};
    assert(await page.evaluate(()=>navigator.maxTouchPoints>0));
    await tap("#language");
    await tap(".sceneTile[data-cell='8']");
    assert.match(await find("#allocationDetail h3").innerText(),/Long/);
    await tap("#nextStep");
    await stage(2);
    await occluded();
    await tap("[data-rate='10']");
    await tap("[data-rule='history_flag']");
    await tap("#rows tbody tr:nth-child(2) .ticket");
    await tap("#position summary");
    assert((await find("#position .fraction").count())>0);
    await tap("#reveal");
    await stage(3);
    await tap("#jump a[href='#decisions']");
    await tap("#changesTitle");
    await show("#changesBody table");
    const first=find("#changesBody button").first();
    const ticket=await first.getAttribute("data-ticket");
    await first.tap();
    assert.equal(await find("#rule").inputValue(),"quota_p");
    assert.equal(await find(".focused").getAttribute("data-row"),ticket);
    await find("#changesBody .tableWrap").evaluate(node=>node.scrollLeft=node.scrollWidth);
    assert(await find("#changesBody .tableWrap").evaluate(node=>node.scrollLeft>0));
    await tap("#language");
    await tap("#jump a[href='#examples']");
    if(await find("#lag").count()) {
      await tap("[data-lag='0']");
      await tap("#lagNext");
      assert.equal(await find("#lag").inputValue(),"1");
    }
    await tap("#nextStep");await stage(1);await occluded();
    assert.equal(await find("#number").inputValue(),"0");
    log.touch=true;
  }
  async function links() {
    await open();
    const anchor=async s=>{
      const target=await find(s).getAttribute("href");
      assert.match(target,/^#[a-zA-Z]+$/);
      await click(s);
      assert.equal(new URL(page.url()).hash,target);
      assert(await find(target).isVisible());
      log.anchors.push(target);
    };
    await find(".skip").focus();
    await anchor(".skip");
    await press(2);await press(3);
    for(const href of ["current","decisions","findings","examples","method"])await anchor(`#jump a[href="#${href}"]`);
    await anchor("footer a[href='#headline']");
    for(const [s,name] of [["#previous","screen"],["#home","index"]]) {
      const dest=reference(log.extracted?path.dirname(file):undefined,name);
      await click(s);
      await page.waitForURL(pathToFileURL(dest).href);
      await show("h1");
      await page.goBack();
      await show("#ready");
      log.anchors.push(name);
    }
  }
  const tests={stages,controls,paths,layout,faults,mobile,links};
  assert(Object.hasOwn(tests,log.suite));
  await tests[log.suite]();
  assert.deepEqual(log.errors,[]);
  assert(log.requests.length && log.requests.every(([p])=>["file:","blob:"].includes(p)));
  checkTime();
}

async function run({channel,suite,file,blocks,parent=scratch,extracted=false}) {
  checkTime();
  assert(["chrome","msedge"].includes(channel));
  assert(["stages","controls","paths","layout","faults","mobile","links"].includes(suite));
  fs.mkdirSync(scratch,{recursive:true});
  assert.equal(fs.realpathSync(scratch),scratch);
  assert(parent===scratch || permitted(parent));
  assert(file===path.join(root,"report","quota.html") || permitted(file));
  const dir=fs.mkdtempSync(path.join(parent,"quota-"+suite+"-"));
  console.log("Evidence:",path.relative(root,dir));
  for(const env of ["TEMP","TMP","TMPDIR"])process.env[env]=dir;
  const {chromium}=require(require.resolve("playwright-core",{paths:[path.join(scratch,"lab-browser")]}));
  const browser=await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded",
      "--disable-background-networking","--disable-extensions","--disable-component-update"]});
  const evidence={channel,suite,blocks,extracted,version:browser.version(),passed:false,
    errors:[],requests:[],downloads:[],layouts:[],cases:[],faults:[],anchors:[]};
  try {
    const page=await browser.newPage({offline:true,locale:"zh-CN",acceptDownloads:true,
      reducedMotion:"reduce",isMobile:suite==="mobile",hasTouch:suite==="mobile",
      viewport:suite==="mobile"?{width:375,height:812}:{width:1366,height:900}});
    await inspect(page,file,evidence);
    evidence.passed=true;
  } catch(e) {
    evidence.problem=String(e).slice(0,450);
    throw e;
  } finally {
    await browser.close();
    evidence.elapsed_ms=Date.now()-clock;
    fs.writeFileSync(path.join(dir,"evidence.json"),JSON.stringify(evidence,null,2)+"\n",{flag:"wx"});
  }
  console.log(JSON.stringify({channel,suite,elapsed:evidence.elapsed_ms,requests:evidence.requests.length,
    exports:evidence.downloads.length,cases:evidence.cases.length,widths:evidence.layouts.length,
    faults:evidence.faults.length,links:evidence.anchors.length}));
}
if (require.main===module) {
  const [channel="chrome",suite="stages",dir]=process.argv.slice(2);
  run({channel,suite,blocks:1280,file:reference(dir,"quota"),extracted:Boolean(dir)})
    .catch(e=>{console.error(e);process.exitCode=1;});
}
module.exports={run};
