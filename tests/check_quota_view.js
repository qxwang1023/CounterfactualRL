/* Verify the embedded records and every block using only local scripts. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const base=require("../web/screen_queue.js"), Q=require("../web/quota_queue.js");
const S=require("../web/quota_sheet.js")(Q,base);
const R=require("../web/quota_reveal.js")(Q,S,base,require("../web/engine.js"));
const root=path.resolve(__dirname,"..");
const read=file=>fs.readFileSync(file,"utf8");
const sum=text=>createHash("sha256").update(text,"utf8").digest("hex");
const copy=obj=>JSON.parse(JSON.stringify(obj));
const permitted=dir=>path.join(root,dir);

function embedded() {
  const html=read(permitted("report/quota.html"));
  function script(id) {
    const match=html.match(new RegExp('<script id="quota-'+id+'" type="application/json">([^<]+)</script>'));
    assert(match,id+" JSON script");
    return match[1];
  }
  function hash(id) {
    const match=html.match(new RegExp('data-'+id+'-sha="([a-f0-9]{64})"'));
    assert(match,id+" digest");
    return match[1];
  }
  const data={input:script("input"),outcome:script("outcome"),
              input_hash:hash("input"),outcome_hash:hash("outcome"),count:1280};
  const reader=JSON.parse(read(permitted("config/quota-reader-lock.json")));
  const after=JSON.parse(data.outcome);
  assert.equal(sum(Q.stable(reader.body)),reader.sha256);
  assert.equal(reader.body.packet,data.input_hash);
  assert.equal(after.commitment,reader.sha256);
  for (const [name,id] of Object.entries(after.receipts)) {
    assert(/^[a-z]+$/.test(name));
    assert.equal(id,JSON.parse(read(permitted("config/quota-"+name+".json"))).sha256);
  }
  return data;
}

async function checkExport(input,after,index) {
  const a=await S.allocate(input,index), b=await S.rank(a), c=R.join(b,after.blocks[index]);
  for (const rate of Q.rates) {
    const panel=S.partition(a,rate);
    assert.equal(panel.k,Math.floor(panel.n*rate/100));
    assert.equal(panel.scenes.reduce((v,x)=>v+x.flags,0),panel.m);
    for (const tag of Q.cheap) {
      assert.equal(panel.scenes.reduce((v,x)=>v+x.quotas[tag].total,0),panel.k);
      assert.deepEqual(S.chosen(a,tag,rate),S.chosen(b,tag,rate));
    }
    const offered=S.exportBlock(input,a,rate);
    const ordered=S.exportBlock(input,b,rate);
    const revealed=R.exportBlock(input,c,rate,after);
    assert.deepEqual(offered.rules,Q.cheap);
    assert.equal(offered.orders,undefined);
    assert.equal(offered.decision,undefined);
    assert.equal(offered.rows[0].p,undefined);
    assert.equal(ordered.stage,"decision");
    assert.equal(ordered.rows.filter(x=>x.p!==null).length,panel.n);
    assert.equal(revealed.stage,"revealed");
    assert.deepEqual(ordered.selected,revealed.selected);
    for (const payload of [offered,ordered,revealed]) {
      const csv=S.csv(payload).trim().split("\r\n");
      assert.equal(csv.length,73);
      const fields=csv[0].split(",");
      assert(csv.every(row=>row.split(",").length===fields.length));
      assert.equal(fields.includes("target"),payload===revealed);
      assert.equal(fields.includes("p"),payload!==offered);
      for (const name of payload.rules) assert.equal(payload.selected[name].length,panel.k);
    }
    for (const data of [offered,ordered]) {
      assert(!JSON.stringify(data).match(/"(target|outcome|online|audited|MR|RR|label|seed|first|receipt)":/));
    }
    for (const name of Q.rules) for (const i of S.chosen(b,name,rate)) {
      assert(S.inspect(b,name,rate,i).selected);
    }
  }
}

async function verify(data) {
  const {input,outcome,input_hash,outcome_hash,count}=data;
  assert.equal(sum(input),input_hash);
  const before=await S.packet(input,input_hash,count);
  const after=await R.packet(outcome,outcome_hash,input_hash,count);
  const checkpoint=async()=>assert(!fs.existsSync(permitted("STOP_REQUESTED")),"STOP_REQUESTED");
  const tally=await R.verify(before,after,checkpoint,checkpoint);
  assert.equal(tally.recomputed.blocks,count);
  assert.equal(tally.recomputed.intervals,11);
  assert.equal(tally.recomputed.draws,20000);
  assert.equal(tally.recomputed.resampling,after.stats.bootstrap.resampling);
  const ids=new Set([0,Math.floor(count/2),count-1,...Object.values(after.examples.cards).filter(Boolean).map(c=>c.block)]);
  for (const index of ids) await checkExport(before,after,index);
  await assert.rejects(()=>S.packet(input+" ",input_hash,count),/checksum/);
  await assert.rejects(()=>R.packet(outcome+" ",outcome_hash,input_hash,count),/checksum/);
  await assert.rejects(()=>R.packet(outcome,outcome_hash,outcome_hash,count),/identity/);
  await assert.rejects(()=>S.allocate(before,count),/block index/);
  await assert.rejects(()=>S.sha("text",{}),/hash support/);
  const mismatched={...before,blocks:[{...before.blocks[0],assignment:"0".repeat(64)}]};
  await assert.rejects(()=>S.allocate(mismatched,0),/allocation digest/);
  const stage=await S.allocate(before,0);
  const changed={...stage,block:{...stage.block,decision:"0".repeat(64)}};
  await assert.rejects(()=>S.rank(changed),/decision digest/);
  assert.throws(()=>S.chosen(stage,"quota_p",5),/unknown rule/);
  const first=await S.rank(stage), obs=after.blocks[0];
  assert.throws(()=>R.join(first,{...obs,audited:[-1]}),/purchases/);
  assert.throws(()=>R.join(first,{...obs,online:[[0,"+0"]]}),/integer/);
  assert.throws(()=>R.join(first,{...obs,split:[[0,null]]}),/first split/);
  const wrong=copy(tally);
  wrong.rates[5].hits.quota_p+=1;
  assert.throws(()=>R.match(wrong,after,before),/method totals/);
  const trace=Object.keys(after.examples.traces)[0];
  if (trace) {
    const [index,id]=trace.split("/").map(Number);
    const view=R.join(await S.rank(await S.allocate(before,index)),after.blocks[index]);
    const fake=copy(after.examples.traces[trace]);
    fake.frames.R[90][0][2]+=1;
    const invalid={boards:after.boards,examples:{traces:{[trace]:fake}}};
    assert.throws(()=>R.trace(view,invalid,id),/real transition R h=91/);
  }
  const display=await require("./check_quota_displays.js").displayed(before,after,ids);
  return {blocks:count,eligible:tally.eligible,targets:tally.targets,verified_purchases:tally.unique,display,
    draws:tally.recomputed.draws,intervals:tally.recomputed.intervals,
    splits:tally.split_actions,checked_exports:ids.size*9,traces:Object.keys(after.examples.traces).length};
}

if (require.main===module) {
  const data=process.argv[2]==="--stdin"?JSON.parse(fs.readFileSync(0,"utf8")):embedded();
  verify(data).then(v=>console.log(JSON.stringify(v))).catch(e=>{console.error(e);process.exitCode=1;});
}
module.exports={verify,embedded,checkExport};
