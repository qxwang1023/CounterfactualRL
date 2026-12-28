/* Optional exhaustive DOM check. Reads 012 and 013 independently of the page and its JS. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {performance}=require("node:perf_hooks");
const {pathToFileURL}=require("node:url");
const root=fs.realpathSync(path.join(__dirname,".."));
const local=path.join(root,".local");
const channel=process.argv[2]||"msedge";
const read=file=>JSON.parse(fs.readFileSync(path.join(root,file),"utf8"));
const hash=buf=>createHash("sha256").update(buf).digest("hex");
const stop=()=>assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"STOP_REQUESTED");
const file=path.join(root,"report/write.html");
const url=pathToFileURL(file).href;
const fields=["real","charged","used","discarded","replay_writes","updates"];
const near=(v,expected,label)=>assert(Number.isFinite(v) && Math.abs(v-expected)<=1e-12,
    label+" received "+v+" expected "+expected);

function contrast({MM,MR,RM,RR}) {
  return {D:MM-RR,FM:MM-RM,FR:MR-RR,F:(MM-RM+MR-RR)/2,E:(MM+RM-MR-RR)/2};
}
function shown(text,value,places=2,normalize=false) {
  const x=Number(text.replaceAll("−","-"));
  const target=normalize && Math.abs(value)<=1e-12 ? 0:value;
  assert(Number.isFinite(x) && Math.abs(x-target)<=.501*10**(-places),
    "Visible "+text+" expected "+target);
  if (Math.abs(target)>.00000001 && places!==6) assert.equal(Math.sign(x),Math.sign(target));
}
function check(observed, event, reverse, view, map, supplement) {
  const {lang,key,h}=view;
  assert.equal(observed.address,"#"+lang+"/"+key+"/"+h);
  assert.equal(observed.key,key);
  assert.equal(observed.h,h);
  assert.equal(observed.lang,lang==="zh"?"zh-CN":"en");
  assert.equal(observed.scroll,false,"horizontal document overflow");
  assert.deepEqual(observed.overflow,[],"clipped control or table");
  const point=event.points.find(row=>row.h===h), result=contrast(point);
  assert.deepEqual(Object.keys(observed.cells).sort(),["MM","MR","RM","RR"]);
  for (const [k,[title,percent]] of Object.entries(observed.cells)) {
    near(title/100,point[k],"cell "+k);
    if (percent.startsWith("<")) assert(point[k]>0 && point[k]<.00005);
    else shown(percent.slice(0,-1),point[k]*100);
  }
  assert.deepEqual(Object.keys(observed.effects).sort(),["D","E","F","FM","FR","abs_E"]);
  for (const [k,[title,text]] of Object.entries(observed.effects)) {
    const x=k==="abs_E"?Math.abs(result.E):result[k];
    near(title/100,x,"gap "+k);
    shown(text,Math.abs(x)<=1e-12?0:x*100);
  }
  assert.deepEqual(observed.first,Object.fromEntries(Object.entries(event.first).map(
    ([k,v])=>[k,v!==null && v<=h?v:null])));
  const when=event.decision;
  if (when && h>=when.h) {
    assert(observed.decision.includes(String(when.real)));
    for (const side of ["M","R"]) assert(observed.decision.includes(side+" → "+when[side]));
  } else assert(!observed.decision.includes("→"));
  const payment=event.bills.find(x=>x.h===h);
  assert.deepEqual(observed.bills,fields.map(k=>[payment.M[k],payment.R[k]]));
  const src=event.source;
  assert.equal(observed.here,src.original[0][0]+src.original[0][1]*map.grid[0].length);
  assert.deepEqual(observed.q.map(r=>r[0]).sort(),Object.keys(src.before).sort());
  for (const [a,counts] of observed.q) {
    for (const [j,[x,visible,changed]] of counts.entries()) {
      const side=["before","M","R"][j];
      assert.equal(x,src[side][a]);
      shown(visible,x,6);
      assert.equal(changed,j===1?a===src.proposed[1]:j===2 && a===src.original[1]);
    }
  }
  for (const [i,update] of observed.calcs.updates.entries()) {
    const tape=i===0?src.proposed:src.original;
    const side=i===0?"M":"R";
    assert.equal(update.action,tape[1]);
    assert.equal(update.before,src.before[tape[1]]);
    assert.equal(update.after,src[side][tape[1]]);
    near(update.target,tape[2]+.97*(src.bootstrap[side]??0),"TD target");
  }
  assert.equal(observed.calcs.updates.length,2);
  for (const [i,rec] of [event,reverse].entries()) {
    const pair=contrast(rec.points.find(q=>q.h===128));
    const [d,f]=observed.robust[i];
    near(d/100,pair.D,"pair D"); near(f/100,pair.F,"pair F");
  }
  if (supplement) {
    const a=supplement.time.positions[key];
    assert.equal(observed.time,a.points?.length||0);
    assert.equal(observed.traces,a.nextWrites?4:0);
    assert.equal(observed.traceSteps,a.nextWrites?8:0);
    assert.equal(observed.insets,1+Number(Boolean(supplement.conditional.positions[key])));
    const conditional=supplement.conditional.positions[key];
    assert.equal(observed.pairs.length,conditional?3:0);
    if (conditional) {
      for (const [i,subset] of ["first","added","all"].entries()) {
        const r=conditional.paired_D[subset];
        const lower=i===1?conditional.paired_D.first.n+1:1;
        const [label,values]=observed.pairs[i];
        assert.equal(label,lower+"–"+(lower+r.n-1));
        assert.equal(values.length,3);
        for (const [j,expected] of [r.primary.mean,r.reverse.mean,r.delta.se].entries()) {
          const [value,text]=values[j];
          near(value/100,expected,"paired subset");
          shown(text,Math.abs(expected)<=1e-12?0:expected*100,3);
        }
      }
    }
    assert.equal(observed.summaryRows,3);
    const text=observed.neighbors;
    const triple=text.match(/[+−]?[0-9]+\.[0-9]+(?:e−[0-9]+)?/g);
    assert.equal(triple.length,3);
    triple.forEach((x,i)=>shown(x,Math.abs(a.neighborhood[i])<=1e-12?0:a.neighborhood[i]*100,3));
  }
}

/* Only inspect user-facing text, titles, labels and table cells. Do not invoke page helpers. */
async function extract(address) {
  if (location.hash!==address) await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error("hash did not change")),5000);
    window.addEventListener("hashchange",()=>{clearTimeout(timer);resolve();},{once:true});
    location.hash=address;
  });
  const id=s=>document.getElementById(s);
  const all=q=>Array.from(document.querySelectorAll(q));
  const titles=el=>[Number(el.title),el.textContent];
  const effects=Object.fromEntries(all("[data-effect]").map(el=>[el.dataset.effect,
    titles(el.querySelector("strong span"))]));
  effects.E=titles(id("signedGap").querySelector("span"));
  effects.abs_E=titles(id("absoluteGap"));
  const overflow=all("table,button,td,th,section,.choice,.effect,.selectors,fieldset")
    .filter(el=>el.getClientRects().length && (el.scrollWidth>el.clientWidth+2 ||
        el.getBoundingClientRect().right>innerWidth+1))
    .map(el=>[el.id||el.className||el.localName,el.textContent.trim().slice(0,40)]);
  return {address:location.hash,key:["map","seed","time"].map(k=>id(k).value).join("/"),
    h:Number(document.querySelector("#horizons input:checked").value),lang:document.documentElement.lang,
    scroll:document.documentElement.scrollWidth>innerWidth,overflow,
    cells:Object.fromEntries(all("[data-cell]").map(el=>[el.dataset.cell,
      [Number(el.title.split(" · ").pop().slice(0,-1)),el.querySelector("strong").textContent]])),
    effects,first:Object.fromEntries(all("[data-first]").map(el=>[el.dataset.first,
      el.textContent.startsWith("h = ")?Number(el.textContent.slice(4)):null])),
    decision:id("decision").textContent,
    bills:all("#bills tbody tr").map(r=>[...r.cells].slice(1).map(el=>Number(el.textContent))),
    q:all("#qTable tbody tr").map(r=>[r.cells[0].textContent,
      [...r.cells].slice(1).map(el=>[...titles(el),el.classList.contains("changed")])]),
    here:all("#board span").findIndex(el=>el.classList.contains("here")),
    calcs:JSON.parse(id("rawQ").textContent),
    robust:all("#robust table:first-of-type tbody tr").map(r=>[...r.querySelectorAll("span[title]")].map(el=>Number(el.title))),
    pairs:all("#casePairs tbody tr").map(r=>[r.cells[0].textContent,[...r.querySelectorAll("span[title]")].map(titles)]),
    time:all("#timeDetail tbody tr").length,
    traces:all("#nextWrites details").length,traceSteps:all("#nextWrites .trace-step").length,
    neighbors:all("#timeDetail p").at(-1)?.textContent,
    insets:all("#robust .inset").length,summaryRows:all("#drawsTable tbody tr").length,
    heap:performance.memory?.usedJSHeapSize||0};
}

async function main() {
  stop();
  assert(["msedge","chrome"].includes(channel));
  assert.equal(fs.realpathSync(local),local);
  const dir=fs.mkdtempSync(path.join(local,"write-grid-"+channel+"-"));
  console.log("Evidence",path.relative(root,dir));
  for (const key of ["TEMP","TMP","TMPDIR"]) process.env[key]=dir;
  const {chromium}=require(require.resolve("playwright-core",{paths:[path.join(local,"lab-browser")]}));
  const sha=hash(fs.readFileSync(file));
  const plan=read("config/write-plan.json"), frozen=read("config/write-lock.json");
  const maps=read("config/maps.json"), seeds=frozen.design.selection.seeds;
  const supplement=fs.existsSync(path.join(root,"config/write-evidence.json"))?
    read("config/write-evidence.json").body:null;
  const result={channel,sha256:sha,full:Boolean(supplement),addresses:0,units:0,errors:[],
    widthRanges:[],queries:0,heapHigh:0,workerRssHigh:0,longest:0};
  const browser=await chromium.launch({channel,headless:true,chromiumSandbox:true,
    args:["--disable-gpu","--renderer-process-limit=1","--js-flags=--single-threaded","--disable-background-networking"]});
  const started=performance.now();
  try {
    result.version=browser.version();
    for (const [i,name] of plan.maps.entries()) {
      for (const [j,lang] of ["zh","en"].entries()) {
        const width=(channel==="msedge"?[320,1366,412,830,375,980]:[1050,350,768,320,1366,375])[i*2+j];
        const page=await browser.newPage({offline:true,locale:"zh-CN",viewport:{width,height:840}});
        result.widthRanges.push({lang,name,width});
        page.on("pageerror",e=>result.errors.push(e.message));
        page.on("console",m=>{if(m.type()==="error")result.errors.push(m.text());});
        page.on("request",r=>{
          result.queries++;
          if (r.resourceType()!=="document" || r.url().split("#")[0]!==url) result.errors.push(r.resourceType());
        });
        page.setDefaultTimeout(8000);
        await page.goto(url);
        for (const seed of seeds) {
          stop();
          const t0=performance.now();
          const raw=read("runs/012/cells/main-"+seed+"-"+name+".json");
          const other=read("runs/013/cells/reverse-"+seed+"-"+name+".json");
          for (const r of [raw,other]) {
            assert.equal(r.signature,frozen.signature);
            assert.equal(r.job.seed,seed); assert.equal(r.job.map,name);
          }
          for (const t of plan.interventions) {
            const key=[name,seed,t].join("/");
            const event=raw.result.events.find(e=>e.t===t);
            const reverse=other.result.events.find(e=>e.t===t);
            for (const h of plan.horizons) {
              stop();
              assert(performance.now()-t0<140000,"batch timeout");
              const address="#"+lang+"/"+key+"/"+h;
              result.last=address;
              const observed=await page.evaluate(extract,address);
              check(observed,event,reverse,{lang,key,h},maps[name],supplement);
              result.heapHigh=Math.max(result.heapHigh,observed.heap);
              result.workerRssHigh=Math.max(result.workerRssHigh,process.memoryUsage().rss);
              assert(result.heapHigh+result.workerRssHigh<850*1024*1024,"worker memory");
              assert.deepEqual(result.errors,[]);
              result.addresses++;
            }
          }
          stop();
          result.units++;
          result.longest=Math.max(result.longest,(performance.now()-t0)/1000);
          assert(result.longest<150,"batch timeout");
          fs.writeFileSync(path.join(dir,"progress.json"),JSON.stringify(result)+"\n");
        }
        await page.close();
        console.log(name,lang,width,result.addresses);
      }
    }
    assert.equal(result.addresses,4608); assert.equal(result.queries,6);
    assert.equal(sha,hash(fs.readFileSync(file)));
    stop();
    result.ok=true;
  } finally {
    await browser.close();
    result.seconds=(performance.now()-started)/1000;
    fs.writeFileSync(path.join(dir,"summary.json"),JSON.stringify(result,null,2)+"\n");
  }
  console.log(JSON.stringify(result));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
