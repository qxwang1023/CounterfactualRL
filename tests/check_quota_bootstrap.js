/* Verify the independent browser arithmetic on Python-supplied fixtures. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const B=require("../web/quota_bootstrap.js");
const S=require("../web/quota_sheet.js")(require("../web/quota_queue.js"),require("../web/screen_queue.js"));
const checkpoint=()=>assert(!fs.existsSync(path.resolve(__dirname,"../STOP_REQUESTED")),"STOP_REQUESTED");
const clone=value=>JSON.parse(JSON.stringify(value));

async function run({vectors,wide,cases}) {
  let words=0,indices=0,intervals=0,rejected=0;
  const checked=[];
  for (const item of vectors) {
    const generator=B.generator(item.seed);
    for (const x of item.words) {
      assert.equal(generator.word(),x);
      words++;
    }
    for (const [n,expected] of item.indices) {
      const pick=B.generator(item.seed).choose(n);
      for (const index of expected) {
        assert.equal(pick(),index);
        indices++;
      }
    }
  }
  let longWords=0;
  for (const {keys,words} of wide) {
    checkpoint();
    const copy=keys.slice();
    const generator=B.keyed(keys);
    for (const word of words) {
      assert.equal(generator.word(),word);
      longWords++;
    }
    assert.deepEqual(keys,copy);
  }
  for (const value of [null,{},[],[-1],[2**32],[0,0.5],Array(625).fill(1)])
    assert.throws(()=>B.keyed(value),/word vector/);
  assert.equal(B.percentile([[-100,3,1],[50,2,1]],2,100).ratio,"-25/6");
  assert.equal(B.percentile([[-100,3,1],[50,2,1]],2,0).ratio,"-100/3");
  assert.equal(B.percentile([[-100,3,1],[50,2,1]],2,200).ratio,"25");
  for (const {rows,registered} of cases) {
    checkpoint();
    let last=-1;
    const result=await B.verify(rows,registered,S.sha,async(n,total)=>{
      checkpoint();
      assert(n>last && total===20000 && n<=total);
      last=n;
    });
    assert.equal(last,20000);
    assert.equal(result.valid,20000-registered.zero_seat_draws);
    assert.equal(result.blocks,rows.length);
    assert.equal(result.draws,20000);
    checked.push(result.resampling);
    intervals+=result.intervals;
  }
  assert.equal(cases[0].registered.zero_seat_draws,20000);
  assert(cases[4].registered.zero_seat_draws>0 && cases[4].registered.zero_seat_draws<20000);
  const entry=cases[5];
  const failure=async(change,pattern)=>{
    const copy=clone(entry);
    change(copy.registered,copy.rows);
    await assert.rejects(()=>B.verify(copy.rows,copy.registered,S.sha),pattern);
    rejected++;
  };
  await failure(v=>v.seed++,/registration/);
  await failure(v=>v.draws--,/registration/);
  await failure(v=>v.rows="a".repeat(64),/row identity/);
  await failure((v,x)=>x.reverse(),/row identity/);
  await failure((v,x)=>x[1][0]=4,/per-block/);
  await failure(v=>v.resampling="a".repeat(64),/draw identity/);
  await failure(v=>v.zero_seat_draws++,/draw identity/);
  await failure(v=>v.estimates.primary.exact="1/10000",/point estimate/);
  await failure(v=>v.estimates.primary.ci95.exact.reverse(),/exact endpoints/);
  await failure(v=>v.estimates.primary.ci95.valid--,/effective draws/);
  await failure(v=>v.estimates.ordering_at_old.ci99.limits[0]+=0.0001,/display endpoints/);
  await failure(v=>v.estimates.ordering_at_new.direction99="undefined",/direction/);
  await failure(v=>delete v.estimates.interaction,/effect names/);
  await assert.rejects(()=>B.verify(entry.rows,entry.registered,S.sha,async n=>{
    if (n>0) throw new Error("cancelled");
  }),/cancelled/);
  assert.throws(()=>B.validate([]),/row count/);
  assert.throws(()=>B.validate(Array(1281).fill([1,0,0,0,0,0])),/row count/);
  assert.throws(()=>B.validate([[1,0,0,1,0,1]]),/per-block/);
  assert.throws(()=>B.generator(2**32),/key/);
  assert.throws(()=>B.generator(1).choose(0),/block count/);
  return {words,wide:longWords,indices,checked,intervals,rejected};
}
if (require.main===module) {
  run(JSON.parse(fs.readFileSync(0,"utf8"))).then(x=>console.log(JSON.stringify(x)))
    .catch(e=>{console.error(e);process.exitCode=1;});
}
module.exports={run};
