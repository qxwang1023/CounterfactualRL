/* Independent Node checks can run at the queue gate, before any R is executed. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const Q = require("../web/quota_queue.js");
const root = path.resolve(__dirname,"..");
const sha = text => createHash("sha256").update(text,"utf8").digest("hex");
const key = value => sha(Q.stable(value));

function menus() {
  let checked=0;
  for (let width=2; width<=4; width++) {
    for (let m=1; m<1<<width; m++) for (let r=1; r<1<<width; r++) {
      for (let a=0; a<width; a++) {
        const event=[128,width,m,r,a];
        for (const step of [1500,3000,4500]) {
          const p=Q.precise([event],step);
          assert.equal(Q.support(event),p[0]>0n);
          assert(p[0]>=0n && p[0]<p[1]);
          checked++;
        }
      }
    }
  }
  const repeated=Array.from({length:128},(_,i)=>[i+1,4,1,2,0]);
  const [x,y]=Q.precise(repeated,4500);
  assert(x>0n && x<y && x.toString(2).length>1024);
  assert.deepEqual(Q.precise([],3000),[0n,1n]);
  assert.equal(Q.compact(Q.precise([[2,2,3,2,0]],1)),
    (3243851479854273n).toString(16)+"/"+(4503599627370496n).toString(16));
  return checked;
}

function damaged(input) {
  const first=input.blocks[0];
  const bad = change => {
    const block = {...first,...change};
    assert.throws(() => Q.rank(Q.assign({...input,blocks:[block]},0)));
  };
  for (const field of ["RR","seed","first_action","MR","label","filename","future","trajectory_R"]) {
    bad({[field]:null});
    assert.throws(() => Q.initial({...input,[field]:null},input.blocks.length));
  }
  bad({gaps:[[1,"12"],[0,"1"]]});
  bad({gaps:[[0,"001"]]});
  bad({gaps:[[0,0]]});
  bad({changes:[[0,[[129,2,1,2,0]]]]});
  bad({changes:[[0,[[1,3,4,2,3]]]]});
  bad({changes:[[0,[[1,2,1,1,0]]]]});
  bad({changes:[[0,[]]]});
  bad({scenes:"111111111"});
  bad({layers:"0".repeat(72)});
  bad({within:"a".repeat(72)});
  bad({random:"."});
  bad({decision:false});
  assert.throws(() => Q.initial(input,input.blocks.length+1));
  assert.throws(() => Q.assign(input,-1));
  assert.throws(() => Q.assign(input,input.blocks.length));
  assert.throws(() => Q.weights({...input.model,slope:"2/1"}));
}

function verify(input, count=1280) {
  Q.initial(input,count);
  const observed = {positions:0,eligible:0,flagged:0,budgets:{"2":0,"5":0,"10":0}};
  const controls = menus();
  damaged(input);
  for (let j=0;j<count;j++) {
    if (!(j%32)) assert(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"STOP_REQUESTED");
    const stage = Q.assign(input,j);
    const {allocation,block,rows} = stage;
    const before = key(allocation);
    assert.equal(before,block.assignment,"changed allocations in block "+j);
    assert(!("decision" in stage || "p" in stage));
    assert(rows.every(row => !("p" in row)));
    const {decision} = Q.rank(stage);
    assert.equal(key(allocation),before,"refinement changed the original seats");
    assert.equal(key(decision),block.decision,"changed scores, ranks or selections in block "+j);
    const valid=rows.filter(r => r.eligible), allowed = new Set(valid.map(r => r.id));
    observed.positions+=rows.length;
    observed.eligible+=valid.length;
    observed.flagged+=rows.filter(r => r.flag).length;
    for (const rate of Q.rates) {
      const k=Math.floor(valid.length*rate/100);
      observed.budgets[rate]+=k;
      assert.equal(allocation.seats[rate],k);
      for (const name of Q.rules) {
        const order=decision.orders[name], seats=decision.selected[name][rate];
        assert.equal(new Set(order).size,allowed.size);
        assert(order.every(i=>allowed.has(i)));
        assert.equal(seats.length,k);
        assert.deepEqual(seats,order.slice(0,k));
        if (Q.cheap.includes(name)) {
          const cells=Array(18).fill(0);
          for (const i of seats) cells[allocation.codes[i]]++;
          assert.deepEqual(cells,allocation.quotas[name][rate]);
        }
      }
    }
  }
  assert.deepEqual(observed,input.totals);
  return {packet:key(input),blocks:count,totals:observed,menus:controls,
    complete_orders:count*Q.rules.length,prefixes:count*Q.rules.length*Q.rates.length};
}

if (require.main===module) {
  const fromPipe=process.argv[2]==="--stdin";
  const count=fromPipe && process.argv[3] ? Number(process.argv[3]) : 1280;
  let text;
  if (fromPipe) {
    text=fs.readFileSync(0,"utf8");
  } else {
    const html=fs.readFileSync(path.join(root,"report","quota.html"),"utf8");
    const matched=html.match(/<script id="quota-input" type="application\/json">([^<]+)<\/script>/);
    assert(matched,"missing decision evidence");
    text=matched[1];
  }
  const data=JSON.parse(text);
  assert.equal(text,Q.stable(data),"noncanonical or duplicated input");
  const report=verify(data,count);
  if (!fromPipe) {
    const lock=JSON.parse(fs.readFileSync(path.join(root,"config","quota-reader-lock.json"),"utf8"));
    assert.equal(key(lock.body),lock.sha256);
    for (const field of ["packet","blocks","totals","complete_orders","prefixes"]) {
      assert.deepEqual(report[field],lock.body[field]);
    }
  }
  console.log(JSON.stringify(report));
}
module.exports={verify};
