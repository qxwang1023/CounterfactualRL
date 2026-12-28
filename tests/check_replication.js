/* Offline reader arithmetic. Run with Node.js alone, from a project or source copy. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const zlib = require("node:zlib");
const root = path.join(__dirname,"..");
const reader = require("../web/replication_math.js");
const read = name => fs.readFileSync(path.join(root,name),"utf8");
const evidence = name => JSON.parse(read("config/"+name+".json")).body;
const html = read("report/replication.html");
const data = JSON.parse(html.split('id="replicationData">')[1].split("</script>")[0]);
const source = html.split("<script>")[1].split("</script>")[0];
assert.equal(source,read("web/replication_math.js")+"\n"+read("web/replication.js"));
new vm.Script(source);
assert.equal(data.schema,"paid-write-reader/1");
const summary = evidence("replication-summary");
const main = evidence("replication-main");
const original = evidence("write-display");
const earlier = require("../web/write.js");
if (fs.existsSync(path.join(root,"docs/replication-results.md"))) {
  // The source-only demo deliberately omits documentation.
  const files = ["README.md","README.zh-CN.md","CHANGELOG.md","CONTRIBUTING.md",
    ...fs.readdirSync(path.join(root,"docs")).filter(n=>n.endsWith(".md")).map(n=>"docs/"+n)];
  const seen = new Set();
  let links=0;
  for (const name of files) {
    for (const match of read(name).matchAll(/\]\([^\n)]*?report\/(replication|write)\.html(#[^\n)]+)\)/g)) {
      const [,page,hash] = match;
      const view = page==="replication" ? reader.route(data,hash) : earlier.route(hash,original);
      assert(!view.invalid,name+" "+hash);
      assert.equal((page==="replication" ? reader : earlier).address(view),hash,name);
      seen.add(page+"-"+view.lang);
      links++;
    }
  }
  for (const lang of ["en","zh"]) {
    assert(seen.has("replication-"+lang) && seen.has("write-"+lang),lang);
  }
  console.log("Checked",links,"documented case links with their actual readers.");
}
const dense = evidence("replication-dense").events;
const other = evidence("replication-illustrations");
const components = evidence("replication-components");
const screening = evidence("replication-screening");
assert.equal(data.diagnostics.components_sha256,JSON.parse(read("config/replication-components.json")).sha256);
assert.deepEqual(data.diagnostics.large_miss.ci,screening.resampled.large_miss.ci);
assert.equal(data.diagnostics.large_miss.rate,screening.rates.large_miss.rate);
assert.equal(data.diagnostics.large_miss.seeds,screening.rates.large_miss.contributing_seeds);
assert.equal(Object.keys(data.diagnostics.rows).length,Object.keys(main.events).length);
assert.deepEqual(data.cohorts["022"].events,main.events);
assert.deepEqual(data.dense,summary.dense);
assert.deepEqual(data.schedules,summary.schedules);
assert.deepEqual(data.future,summary.future);
assert.deepEqual(data.anchor,summary.anchor);
const {abs} = Math;
const close = (a,b) => assert(abs(a-b)<=1e-12,"different probability "+a+" and "+b);
const positive = x => x<0n ? -x : x;
const first = reader.initial(data);
assert.equal(first.key,summary.current.examples.largest);
assert.equal(first.h,128);
assert.deepEqual(reader.route(data,reader.address(first)),first);
const oldHash = "#zh/021/short/610015/1500/128";
const old = reader.route(data,oldHash);
assert.equal(reader.address(old),oldHash);
assert.equal(old.key,"short/610015/1500");
assert(reader.track(data,old).rows[128].metrics.E<-.90);
const sparse = Object.keys(main.events).find(k => !data.curves[k]);
assert(sparse);
for (const invalid of [
  oldHash+"/0",oldHash.replace("021","022"),oldHash.replace("128","513"),
  oldHash.replace("128","-1"),"#en/022/"+sparse+"/127","#zh/constructor/toString",
  "#zh/022/short/7310001/1500/01","#en/021/x<script>/1/2/0"
]) assert.equal(reader.route(data,invalid).invalid,true);
assert.equal(reader.classify(.01,0,.01),"miss");
assert.equal(reader.classify(.01,-.01,.01),"reversal");
assert.equal(reader.classify(.01,.01,.01),"same");
assert.equal(reader.classify(.009,.01,.01),"false_alarm");
assert.equal(reader.classify(0,0,.01),"neither");
assert.deepEqual(reader.expand({steps:[[0,0,2,1],0,[0,1],2]},[.1,.2])[1].slice(0,4),[.1,.1,.2,.2]);

let planned = 0, archive = 0, illustrations = 0, checked = 0, values = 0;
const begin = Date.now();
function guard() {
  assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"STOP_REQUESTED");
  assert(process.memoryUsage().rss<850*1024*1024,"Memory allowance");
  assert(Date.now()-begin<147000,"Local batch limit");
}
const timing = reader.exportTiming(data).trimEnd().split("\r\n");
assert.equal(timing.shift(),reader.timingFields.join(","));
assert.equal(timing.length,Object.keys(dense).length);
const timingByKey = new Map(timing.map(line => {
  const fields = line.split(",");
  assert.equal(fields.length,reader.timingFields.length);
  assert.equal(fields[0],"022");
  return [fields.slice(1,4).join("/"),Object.fromEntries(reader.timingFields.map((k,i)=>[k,fields[i]]))];
}));
assert.deepEqual(Array.from(timingByKey.keys()),Object.keys(dense).sort());
assert.throws(() => reader.timingRow(data,old.key),RangeError);
assert.throws(() => reader.timingRow(data,sparse),RangeError);
function checkExact(view,record) {
  const {key} = view;
  const base = dense[key]??other.events[key];
  const path = record.path;
  assert.equal(path.sha256,base.sha256);
  assert.deepEqual(path.state,base.state);
  const denominator = 600n**BigInt(data.maps[key.split("/")[0]].limit);
  const size = Math.ceil(denominator.toString(2).length/8);
  const expected = 4*size*513;
  const bytes = zlib.inflateSync(Buffer.from(base.whole,"base64"),{maxOutputLength:expected});
  assert.equal(bytes.length,expected);
  let maxGap = -1n, maxSparse = -1n, peak = null, scheduled = null;
  const spans = [];
  for (let h=0; h<=512; h++) {
    const row = record.rows[h];
    const int = [];
    assert.equal(h,row.h);
    for (let j=0; j<4; j++) {
      const offset = (4*h+j)*size;
      const x = BigInt("0x"+bytes.toString("hex",offset,offset+size));
      int.push(x);
      close(Number(x)/Number(denominator),row.y[j]);
      values++;
    }
    const [a,b,c,d] = int;
    const gap = positive(a+c-b-d);
    const hit = gap*10n>=denominator;
    if (hit) {
      if (spans.length && spans.at(-1)[1]+1===h) spans.at(-1)[1] = h;
      else spans.push([h,h]);
    }
    assert.equal(row.large,hit);
    if (gap>maxGap) { maxGap=gap; peak=h; }
    if (row.scheduled && gap>maxSparse) { maxSparse=gap; scheduled=h; }
  }
  assert.deepEqual(path.bouts,spans);
  assert.equal(path.peak,peak);
  assert.equal(path.sparse,scheduled);
  if (dense[key]) {
    const line = timingByKey.get(key);
    const caught = maxSparse*10n>=denominator;
    const lengths = spans.map(([a,b])=>b-a+1);
    const firstEnd = spans[0]?.[1];
    const action = record.event.first[data.fields.first.indexOf("action")];
    for (const [field,expected] of Object.entries({
      first_action_split:action,first_state_split:base.state.split,first_state_rejoin:base.state.rejoin,
      ever:Number(spans.length>0),caught:Number(caught),missed:Number(spans.length>0 && !caught),
      first_high:spans[0]?.[0],first_below_after_high:firstEnd<512 ? firstEnd+1 : null,
      high_steps:record.rows.filter(r=>r.large).length,spells:spans.length,
      longest_observed:Math.max(0,...lengths),right_censored:Number(record.rows[512].large),
      peak_h:peak,four_peak_h:scheduled,path_sha256:base.sha256
    })) assert.equal(line[field],String(expected??""),field+" "+key);
    close(Number(line.peak_abs_E),Number(maxGap)/Number(2n*denominator));
    close(Number(line.four_peak_abs_E),Number(maxSparse)/Number(2n*denominator));
    close(Number(line.peak_loss),Number(maxGap-maxSparse)/Number(2n*denominator));
  }
}
for (const id of ["021","022"]) {
  const campaign = data.cohorts[id];
  const reference = (id==="022" ? summary.current : summary.prior);
  const out = reader.cohortRows(data,id);
  assert.equal(out.length,campaign.seeds.length*9);
  const t = reference.tables["128"];
  assert.equal(out[0].key,reference.examples.largest);
  const screen = t.overall.screening;
  for (const [mode,count] of Object.entries({
    all:t.overall.n,tail:t.overall.tail,miss:screen.F.miss,severe:screen.F.missed_tail,reversal:screen.F.reversal,
    blind:t.overall.both_zero_tail,false_alarm:screen.F.false_alarm,
    missM:screen.FM.miss,missR:screen.FR.miss,lost:id==="022" ? summary.dense.overall.missed : 0
  })) assert.equal(reader.filterRows(out,mode).length,count,mode);
  for (const [key,numbers] of Object.entries(t.panels)) {
    const [map,step] = key.split("/");
    const group = reader.group(out,map==="all"?null:map,step==="all"?null:Number(step));
    close(group.abs_E,numbers.mean.abs_E);
    assert.equal(group.tail,numbers.tail);
    assert.equal(group.n,numbers.n);
  }
  const csv = reader.exportRows(id,out).trimEnd().split("\r\n");
  assert.equal(csv[0],reader.fields.join(","));
  assert.equal(csv.length,out.length+1);
  for (const r of out) {
    if (checked%64===0) guard();
    const view = {cohort:id,key:r.key,h:128,lang:"en"};
    const record = reader.track(data,view);
    const raw = id==="022" ? main.events[r.key].y :
      original.events[r.key].points.map(y => [y.MM,y.MR,y.RM,y.RR]);
    assert.deepEqual(record.rows.filter(y => y.scheduled).map(y => y.y),raw);
    assert.deepEqual(reader.route(data,reader.address(view)),view);
    if (record.scope==="archive") archive++;
    if (record.scope==="planned") planned++;
    if (record.scope==="illustration") {
      illustrations++;
      assert(other.info.case_only.includes(r.key));
    }
    if (record.path) checkExact(view,record);
    else assert.deepEqual(record.times,[0,16,128,512]);
    const selected = record.rows[record.times.indexOf(128)];
    assert.deepEqual(selected.metrics,r.metrics);
    const note = reader.diagnostic(data,view);
    assert.equal(reader.diagnostic(data,{...view,h:512}),null);
    if (id==="022") {
      const ref = Object.fromEntries(components.fields.map((k,i) => [k,components.rows[r.key][i]]));
      const unit = 4 * Math.pow(600,data.maps[r.map].limit);
      close(note.real+note.model,selected.metrics.E);
      for (const kind of ["real","model"]) close(note[kind],ref[kind]/unit);
      for (const k of ["real_changes","model_changes","source_changes","state_count"]) {
        assert.equal(note[k],ref[k]);
      }
      if (ref.leading) {
        close(note.leading.term,ref.leading.term/unit);
        assert.deepEqual(note.leading.state,ref.leading.state);
      } else assert.equal(note.leading,null);
    } else assert.equal(note,null);
    for (const row of record.rows) {
      const [mm,mr,rm,rr] = row.y;
      close(row.metrics.D,mm-rr);
      close(row.metrics.F,(mm+mr-rm-rr)/2);
      close(row.metrics.E,(mm+rm-mr-rr)/2);
    }
    checked++;
  }
  const value = reader.exportCase(data,reader.initial(data,"en",id),reader.track(data,reader.initial(data,"en",id)));
  const parent = JSON.parse(read("config/"+(id==="022"?"replication-main":"write-display")+".json"));
  assert.equal(value.schema,"paid-write-timeline/1");
  assert.equal(value.observations_sha256,parent.sha256);
  assert.equal(value.design_sha256,parent.body.signature);
  assert.equal([value.layout,value.seed,value.t].join("/"),value.key);
  assert.equal(value.address,"#en/"+id+"/"+value.key+"/128");
  assert.equal(value.selected.h,128);
  assert.equal(value.key,reference.examples.largest);
  assert.equal(value.observations.length,513);
  assert.deepEqual(value.diagnostic,reader.diagnostic(data,reader.initial(data,"en",id)));
}
guard();
assert.equal(planned,summary.dense.overall.n);
assert.equal(archive,576);
assert.equal(illustrations,other.info.case_only.length);
assert.equal(checked,summary.current.tables["128"].overall.n+576);
assert.equal(values,4*513*Object.keys(data.curves).length);
console.log("Checked",checked,"interventions,",values,"exact per-cell counts,",
  planned,"planned paths,",archive,"historical,",illustrations,"case-only.");
