/* Recompute the visible numbers independently of Python. No browser or training. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const root=path.join(__dirname,"..");
const file=name=>fs.readFileSync(path.join(root,name),"utf8");
const guard=()=>assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"STOP_REQUESTED");
guard();
const app=require("../web/write.js");
const page=file("report/write.html");
const [fragment]=page.split('<script type="application/json" id="records">').slice(1);
const data=JSON.parse(fragment.split("</script>")[0]);
const extract=JSON.parse(file("config/write-display.json"));
const {sha256,repeats,evidence,...core}=data;
assert.deepEqual(core,extract.body);
if (repeats) assert.deepEqual(JSON.parse(file("config/write-repeats.json")),{sha256:repeats.sha256,
  body:Object.fromEntries(Object.entries(repeats).filter(([k])=>k!=="sha256"))});
if (evidence) {
  const {sha256:sum,...body}=evidence;
  assert.deepEqual({sha256:sum,body},JSON.parse(file("config/write-evidence.json")));
}
assert.equal(data.sha256,extract.sha256);
assert(page.includes(file("web/write.js")) && page.includes(file("web/write.css")));
const p=data.plan;
const approx=(a,b)=>assert(Number.isFinite(a) && Math.abs(a-b)<=1e-12,a+" differs from "+b);
assert.deepEqual(app.route("",data),app.initial(data));
for (const bad of ["#en/__proto__/1/2/3","#zh/short/610015/1500/1e2","#zh/short/610015/1500/0128",
   "#en/short/610015/1500/16/extra","#ja/short/610015/1500/0","#/","#__proto__","#%20<script>"]) {
  const r=app.route(bad,data);
  assert(r.invalid);
  assert.equal(r.key,data.examples.largest);
  assert.equal(r.h,p.primary);
}
const candidates=[];
for (const lang of ["zh","en"]) {
  for (const map of p.maps) for (const seed of data.seeds) for (const t of p.interventions) {
    const key=map+"/"+seed+"/"+t;
    const record=data.events[key], src=record.source;
    const initial=record.points[0].MM-record.points[0].RR;
    assert.equal(src.original[0].join("|"),src.proposed[0].join("|"));
    assert.notEqual(src.original[1],src.proposed[1]);
    for (const side of ["M","R"]) {
      const entry=side==="M"?src.proposed:src.original, action=entry[1];
      const v=src.before[action], b=src.bootstrap[side];
      const expected=(1-p.learning.alpha)*v+p.learning.alpha*(entry[2]+p.learning.gamma*(b===null?0:b));
      approx(src[side][action],expected);
      for (const a of Object.keys(src.before)) if (a!==action) assert.equal(src[side][a],src.before[a]);
    }
    for (const [i,h] of p.horizons.entries()) {
      const hash="#"+lang+"/"+key+"/"+h;
      const v=app.route(hash,data);
      assert.equal(app.address(v),hash);
      const m=app.inspect(data,v);
      const q=record.points[i],a=q.MM,b=q.MR,c=q.RM,d=q.RR;
      assert.deepEqual([m.map,m.t,m.seed,m.h],[map,t,seed,h]);
      assert.deepEqual(m.y,q);
      approx(m.D,a-d); approx(m.F,(a+b-c-d)/2);
      approx(m.E,((a-b)+(c-d))/2);
      approx(m.FM,a-c); approx(m.FR,b-d); approx(m.EM,c-d); approx(m.ER,a-b);
      approx(m.abs_E,Math.abs(m.E));
      assert.equal(m.flags.large,Math.abs(m.E)>=.05);
      const opposite=(x,y)=>(x>=.01&&y<=-.01)||(x<=-.01&&y>=.01);
      assert.equal(m.flags.opposite,opposite(m.D,m.F));
      assert.equal(m.flags.delayed,opposite(initial,m.D));
      for (const k of Object.keys(record.first)) {
        const when=record.first[k];
        assert.equal(m.first[k],when!==null && when<=h ? when : null);
      }
      assert.deepEqual(m.decision,m.first.action===null?null:record.decision);
      for (const [side,r] of [["M",0],["R",1]]) {
        assert.deepEqual(m.bill[side],{charged:t+h,discarded:r,real:t+h,replay_writes:r,updates:2*(t+h),used:t+h-r});
      }
      const download=JSON.parse(JSON.stringify(app.caseFile(data,v)));
      assert.equal(download.address,hash);
      assert.deepEqual(download.main_all_horizons,record);
      assert.equal(download.design,data.signature);
      if (evidence) {
        assert.deepEqual(download.post_hoc.time,evidence.time.positions[key]);
        assert.equal(Boolean(download.post_hoc.conditional),Object.values(data.examples).includes(key));
        const steps=download.post_hoc.time.nextWrites;
        assert.equal(Boolean(steps),Boolean(download.post_hoc.conditional));
        if (steps) {
          const sets=download.post_hoc.conditional.paired_D;
          assert.equal(sets.first.n+sets.added.n,sets.all.n);
          for (const k of ["primary","reverse","delta"]) {
            const weighted=sets.first[k].mean*sets.first.n + sets.added[k].mean*sets.added.n;
            approx(weighted/sets.all.n,sets.all[k].mean);
          }
          for (const pair of Object.values(sets)) {
            approx(pair.reverse.mean-pair.primary.mean,pair.delta.mean);
            approx(pair.delta.se**2,pair.primary.se**2+pair.reverse.se**2-2*pair.covariance_means);
          }
          assert.deepEqual(steps.map(r=>r.stage),["real","model"]);
          for (const [index,row] of steps.entries()) {
            assert.equal(row.h,129);
            for (const v of Object.values(row.updates)) {
              assert.equal(v.update_number,2*(t+129)-1+index);
              approx(v.new,(1-p.learning.alpha)*v.old+p.learning.alpha*v.target);
            }
          }
        }
      }
      assert.deepEqual(download.selected.first,m.first);
      if (data.repeats) {
        const row=download.repeated_futures_at_128;
        assert(row.negative+row.positive<=row.repeats && row.abs_E+1e-12>=row.abs_mean_E);
      }
      candidates.push(hash);
    }
    if (t===p.interventions[0]) guard();
  }
}
for (const h of p.horizons) {
  const g=data.groups[h].all, ordered=app.ranked(data,h,"largest");
  assert.equal(ordered.length,g.events);
  assert(ordered.every((m,i)=>i===0 || ordered[i-1].abs_E>=m.abs_E));
  for (const name of ["D","FM","FR","F","E","abs_E"]) {
    approx(ordered.reduce((total,m)=>total+m[name],0)/g.events,g.mean[name]);
  }
  for (const [filter,group] of [["zero","zero_D"],["large","large"],["delayed","opposite_now"],["opposite","opposite"]]) {
    assert.equal(app.ranked(data,h,filter).length,g.counts[group]);
  }
  assert.equal(app.ranked(data,h,"matched").length,data.onset[h].action.censored);
  for (const [key,suffix] of [["missM","_M"],["missR","_R"],["missF",""]]) {
    const n=g.signs.D.positive+g.signs.D.negative-g.counts["eligible"+suffix];
    assert.equal(app.ranked(data,h,key).length,n);
  }
  assert.equal(app.ranked(data,h,"extraF").length,g.signs.F.positive+g.signs.F.negative-g.counts.eligible);
  for (const m of app.ranked(data,h,"hidden")) {
    assert.equal(app.direction(m.FM,p),"zero");
    assert.equal(app.direction(m.FR,p),"zero");
    assert.notEqual(app.direction(m.D,p),"zero");
  }
  guard();
}
const sample=name=>app.inspect(data,{key:data.examples[name],h:p.primary});
assert.equal(sample("largest").key,app.ranked(data,p.primary,"largest")[0].key);
assert.equal(sample("zero").abs_E,0);
assert.equal(sample("zero").first.greedy,null);
if (data.examples.opposite) assert(sample("opposite").flags.opposite);
if (data.examples.positive) assert(sample("positive").D>=p.material);
assert.equal(new Set(candidates).size,2*p.maps.length*data.seeds.length*p.interventions.length*p.horizons.length);
guard();
console.log(candidates.length,"bilingual deep links, outcomes, censored onsets, ledger, controls and case exports OK");
