/* Compare a JS board constructed from web/engine.js with coordinate enumeration.
 * Only deterministic table patterns and a single 023 development stream are used.
 */
"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path");
const {createHash}=require("node:crypto");
const M=require("../tools/quota_mirror.js");
const check=()=>assert(!fs.existsSync(path.resolve(__dirname,"../STOP_REQUESTED")),"STOP_REQUESTED");
const key=rows=>createHash("sha256").update(M.encode(rows),"utf8").digest("hex");

function inspect(board) {
  const edges=board.rows.flatMap(row=>row.edges.map(edge=>edge.record));
  const cases=[];
  for (let id=0;id<=12;id++) {
    check();
    const table=new M.Values(board);
    for (let j=0;j<board.rows.length;j++) {
      if (!id || (j+id)%7===0) continue;
      table.used[j]=1;
      for (const e of board.rows[j].edges) {
        const code=(id*13+j*7+e.index*(id+3))%9;
        table.q[e.address]=id<=3?(e.index===id-1?1:0):(code-4)/8;
      }
    }
    const masks=board.rows.map((row,i)=>[table.mask(i),table.best(i)]);
    const before=table.signature();
    const clone=table.clone();
    clone.learn(board.rows[0].edges.at(-1));
    assert.equal(before,table.signature());
    assert.notEqual(clone.q,table.q);
    assert.notEqual(clone.used,table.used);
    cases.push([before,table.frozen().toString(),key(masks),clone.signature()]);
  }
  return {states:board.rows.length,edges:edges.length,moves:key(edges),cases};
}

function run({decimals,labels}) {
  check();
  for (const [binary,text] of decimals) {
    const value=Buffer.from(binary,"hex").readDoubleBE(0);
    assert.equal(M.decimal(value),text);
  }
  for (const x of [NaN,Infinity,-Infinity]) assert.throws(()=>M.decimal(x),/finite/);
  const sequences=labels.map(label=>{
    const rng=M.fromSeed(8420001,label);
    const stream=[];
    for (let j=0;j<2101;j++) {
      const n=[1,2,3,4,8,9,71,127,128,2047,2048][j%11];
      stream.push([rng.word(),rng.probability()*2**53,rng.uniform(n)]);
    }
    return key(stream);
  });
  const layouts=JSON.parse(fs.readFileSync(path.join(__dirname,"../config/maps.json"),"utf8"));
  const boards=M.prepare(layouts);
  const metrics=boards.map(inspect);
  assert.throws(()=>M.prepare({...layouts,short:{...layouts.short,limit:17}}),/horizon/);
  const task={seed:8420001,index:0,trace:[]};
  for (const change of [{index:8},{index:-1},{index:1.1},{seed:-1},{seed:2**53},
      {trace:[-1]},{trace:[9]},{trace:[0,0]},{index:7,trace:[72]},{trace:"0"},
      {trace:[1.1]},{ranking:[]},{rr:1},{path:"w"}])
    assert.throws(()=>M.recover(boards,{...task,...change}),/task fields|trace slots|seed slot/);
  // Success on the last tick takes precedence over timeout.
  const tiny=new M.Board({limit:2,grid:["S.G"],target:"A"});
  const base=new M.Values(tiny);
  assert.equal(base.frozen(),600n**2n/6n);
  const first=tiny.rows[0].edges.find(e=>e.name==="E");
  const second=tiny.rows[first.to].edges.find(e=>e.name==="E");
  assert(second.won && second.status==="won" && second.to===-1);
  const q=base.clone();
  q.learn(second);
  q.learn(first);
  assert.equal(q.frozen(),594n*592n);
  assert.equal(base.frozen(),60000n);
  assert.equal(q.learn(tiny.rows[0].edges.find(e=>e.name==="WAIT")),-.01);
  assert.equal(q.q[second.address],.45*.99);
  return {metrics,sequences,decimals:decimals.length};
}
if (require.main===module) {
  const answer=run(JSON.parse(fs.readFileSync(0,"utf8")));
  process.stdout.write(JSON.stringify(answer)+"\n");
}
module.exports={inspect,run};
