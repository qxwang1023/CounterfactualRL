/* Browser-independent checks of the presentation layer, including broken inputs. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const Q = require("../web/screen_queue.js");
const S = require("../web/screen_sheet.js")(Q);
const F = require("../web/screen_format.js")(Q,S);
const Y = require("../web/screen_review.js")(Q,S);
const W = require("../web/engine.js");
const R = require("../web/screen_replay.js")(W,Q,S);

function formatting() {
  const d=Q.denominators[2];
  assert.equal(F.percent([0n,d]),"0%");
  assert.equal(F.percent([d,d]),"100%");
  assert.equal(F.percent([d-1n,d]),"<100%");
  assert.equal(F.percent([1n,d]),"<0.0001%");
  assert.equal(F.gap(0n,d),"0");
  assert.equal(F.gap(-d/20n,d),"−5");
  assert.equal(F.gap(d/100n,d),"+1");
  assert.equal(F.gap(d/100n-1n,d),"<+1");
  assert.equal(F.gap(1n-d/100n,d),">−1");
  assert.equal(F.gap(-d/20n-1n,d),"<−5");
  assert.equal(F.gap(d/20n+1n,d),">+5");
  assert.equal(F.gap(d/3n,d),"+33.3333");
  assert.equal(F.interval([1n,8n]),"0.125");
  assert.throws(()=>F.decimal(0n,0n));
  for (const lang of ["zh","en"]) {
    const t = F.words(lang);
    assert.equal(t.maps.length,3);
    for (const key of Q.rules) {
      assert.ok(t.rule(key) && t.meaning(key));
      for (const k of Q.rates) {
        for (const slot of [0,7,34,71,null]) {
          const v = {block:k===100 ? 511 : 0, lang, slot, rule:key, rate:k};
          assert.deepEqual(F.route(F.address(v)),v);
        }
      }
    }
  }
  assert.deepEqual(F.route(""),F.defaults("zh"));
  assert.deepEqual(F.route("#lang=en"),F.defaults("en"));
  for (const hash of ["#b=512","#rule=rr","#s=72","#k=7","#lang=us","#b=00","#s=1&s=1",
    "#reveal=1","#b=1&outcome=true","#s=-1","#s=#1","#k=2.0","#lang=zh%00","#s=%3Csvg%3E"]) {
    assert.deepEqual(F.route(hash),{...F.defaults("zh"),invalid:true});
  }
  for (let i=0;i<72;i++) {
    assert.equal(F.move(i,"Home"),i-i%9);
    assert.equal(F.move(i,"End"),i-i%9+8);
    assert.equal(F.move(i,"Home",true),0);
    assert.equal(F.move(i,"End",true),71);
    assert.equal(F.move(i,"Tab"),null);
    for (const key of ["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"]) {
      const j=F.move(i,key);
      assert(j>=0 && j<72);
      if (["ArrowLeft","ArrowRight"].includes(key)) assert.equal(Math.floor(i/9),Math.floor(j/9));
      else assert.equal(i%9,j%9);
    }
  }
}

function counterfeit() {
  const first = [[0,128],[9,2]];
  const d=Q.denominators[0];
  const packet = {
    gaps:[[1,String(d/100n)],[2,String(1n-d/100n)]],
    choices:[[0,[[128,2,1,2,0]]],[9,[[2,2,1,2,0]]],[18,[[2,2,1,2,1]]]],
    horizon:128,reverse:false,lotteries:Array(4).fill(Q.alphabet)
  };
  const b=Q.run(packet);
  const rows={first, difference:[[0,String(-d/20n)],...packet.gaps,[9,String(d/20n-1n)]]};
  const result=Y.reveal(b,rows);
  assert.equal(b.pool.length,71);
  assert.equal(result.filter(r=>r.target).length,1);
  assert(result[0].target && !result[9].target);
  assert(!b.rows[18].flag);
  for (const fault of [
    {first:[]},{first:[[0,127],[9,2]]},{first:[...first,[18,2]]},{first:[[0,128],[0,128]]},
    {first:[[0,null],[9,2]]},{first:[...first,[19,5]]},{difference:[]},
    {difference:[...rows.difference,[14,String(d+1n)]]},{extra:"unknown"}
  ]) assert.throws(()=>Y.reveal(b,{...rows,...fault}),/review|queue/);
  const blank=()=>Object.fromEntries(Q.rates.map(r=>[r,Y.totals()]));
  const test=blank();
  Y.accumulate(test,b,result);
  const {counts,seats,targets}=test[10];
  assert.equal(seats,7);
  assert.equal(targets,1);
  const unit=test[100].counts.weighted;
  assert(unit>0n);
  assert.equal(counts.uniform*71n,7n*unit);
  // Both split-capable candidates in this map and clock are selected.
  assert.equal(counts.same_support,unit);
  const zero=Y.conclusion({audits:0,targets:3},{additional_per100:{uniform:{valid:0,undefined:20000}}});
  assert.equal(zero,"no_audits");
  for (const [low,high,label] of [[0,1,"inconclusive"],[-1,-.1,"lower"],[.1,1,"higher"]]) {
    assert.equal(Y.conclusion({audits:7,targets:1},
      {additional_per100:{uniform:{valid:20000,undefined:0,low,high}}}),label);
  }
  const full=Q.run({...packet,choices:[],gaps:Array.from({length:72},(_,i)=>[
    i,String(Q.denominators[Math.floor(i%9/3)]/100n)])});
  const empty=blank();
  Y.accumulate(empty,full,full.rows.map(r=>({n:r.numerator,first:null,target:false})));
  assert.deepEqual(empty,blank());
}

function published(links=false) {
  const read=p=>fs.readFileSync(path.join(__dirname,"..",p),"utf8");
  const html=read("report/screen.html");
  function packet(id,tag) {
    const [before,after]=html.split('id="'+id+'">');
    const raw=after.split("</"+tag+">")[0];
    const expected=before.split('data-sha="').at(-1).split('"')[0];
    assert.equal(crypto.createHash("sha256").update(raw).digest("hex"),expected);
    assert(!/[<>&]/.test(raw));
    return JSON.parse(raw);
  }
  const data=S.validate(packet("screenData","script")), report=packet("afterAudit","template");
  assert.deepEqual(report.stats,JSON.parse(read("config/screen-results.json")).body);
  const task=Y.start(data,report);
  assert.throws(task.finish,/review\/incomplete/);
  for (let i=0;i<512;i++) assert.equal(task.advance(),i+1);
  const checked=task.finish();
  const paths=R.verify(data,checked);
  const changed=Object.keys(report.oneStep).find(id=>report.oneStep[id].first_label_change);
  assert(changed);
  function corrupt(record,field,bad,message) {
    const previous=record[field];
    try {
      record[field]=bad;
      assert.throws(()=>R.verify(data,checked),message);
    } finally {
      record[field]=previous;
    }
  }
  const draws=report.conditional[changed], single=report.oneStep[changed];
  corrupt(draws,"negative",draws.negative+1,/trace\/redraw/);
  corrupt(draws,"mean_pp",draws.mean_pp+1,/trace\/redraw/);
  corrupt(draws,"first",{"129":draws.splits},/trace\/redraw-lag/);
  corrupt(single,"changing_lags",[0],/trace\/one-step/);
  corrupt(single,"flip_exact_hex","1/0",/trace\/one-step-mass/);
  corrupt(single.first_label_change,"original","BAD",/trace\/one-step-label/);
  corrupt(single.first_label_change,"lag",129,/trace\/one-step-label/);
  assert.deepEqual(R.verify(data,checked),paths);
  for (const item of Object.values(report.examples.cases)) {
    const frame=item.trace.frames[0], original=frame[1];
    frame[1]++;
    assert.throws(()=>R.walk(report.maps[item.trace.map],item.trace),/physical-slot/);
    frame[1]=original;
    const previous=frame[2][1];
    frame[2][1]="invalid";
    assert.throws(()=>R.walk(report.maps[item.trace.map],item.trace));
    frame[2][1]=previous;
  }
  assert.throws(task.advance,/review\/extra/);
  const original=report.stats.primary.hits;
  report.stats.primary.hits++;
  assert.throws(task.finish,/review\/numbers/);
  report.stats.primary.hits=original;
  assert.equal(task.finish().records.length,512);
  let total=0, misses=0;
  for (let i=0;i<512;i++) {
    const b=S.read(data,i);
    const v=Y.observed(b,{rule:"weighted",rate:10},checked);
    assert(v.separately_audited);
    assert.deepEqual(v.decisions,S.decision(b,"weighted",10));
    assert.equal(v.outcomes.length,72);
    for (const row of v.outcomes) {
      if (row.target) {
        total++;
        if (!v.decisions.rows[row.slot].selected) misses++;
      }
    }
  }
  assert.equal(total,report.stats.primary.targets);
  assert.equal(misses,report.stats.primary.missed);
  const docs=links ? require("./check_screen_links.js")({data,checked,S,F}) : undefined;
  return {blocks:512,methods:Q.rules.length,budgets:Q.rates.length,targets:total,missed:misses,
    paths:Object.keys(paths).length,docs};
}

if (require.main===module) {
  formatting();
  counterfeit();
  const result=process.argv.includes("--synthetic") ? {} : published(process.argv.includes("--links"));
  console.log(JSON.stringify({display:true,synthetic:true,...result}));
}
module.exports={formatting,counterfeit,published};
