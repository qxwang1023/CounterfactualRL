/* Compare immutable page maps with fresh diagnostic graphs. Timings are descriptive. */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const W=require("../web/engine.js");
const analysis=require("../web/report-analysis.js");
const stop=()=>{if (fs.existsSync("STOP_REQUESTED")) throw Error("graph checks stopped");};
const load=page=>JSON.parse(fs.readFileSync("report/"+page+".html","utf8").split('id="payload">')[1].split("</script>")[0]);

function verify() {
  let cases=0,forks=0,states=0;
  for (const page of ["manual","branch","drift","index"]) {
    if (!fs.existsSync("report/"+page+".html")) continue;
    const data=load(page);
    const mutable=structuredClone(data.maps.short);
    assert.notEqual(W.graphFor(mutable),W.graphFor(mutable),"ordinary maps remain independent");
    Object.freeze(mutable);
    assert.notEqual(W.graphFor(mutable),W.graphFor(mutable),"the grid is still mutable");
    const nested=Object.freeze({...mutable,grid:Object.freeze(mutable.grid.map(row=>Array.from(row)))});
    assert.notEqual(W.graphFor(nested),W.graphFor(nested),"the row arrays are still mutable");
    W.freezeMaps(data.maps);
    const graphs=new Set();
    for (const board of Object.values(data.maps)) {
      assert.ok(Object.isFrozen(board) && Object.isFrozen(board.grid));
      const graph=W.graphFor(board);
      graphs.add(graph);
      assert.equal(graph,W.graphFor(board));
      assert.equal(graph.board,board);
      assert.ok(Object.isFrozen(graph));
      assert.equal(graph.edges,undefined,"hide writable maps");
      assert.equal(graph.valid,undefined);
      assert.equal(graph.distanceByPose,undefined);
      assert.throws(()=>graph.legal(W.initial(board)).pop(),TypeError);
      const plan=graph.plan(W.initial(board)),expected=plan.slice();
      plan.pop();
      assert.deepEqual(graph.plan(W.initial(board)),expected,"plans must not alias one another");
      const duplicate=structuredClone(board);
      W.freezeMaps({duplicate});
      assert.notEqual(graph,W.graphFor(duplicate),"do not conflate map identities");
    }
    assert.equal(graphs.size,Object.keys(data.maps).length);
    for (const sample of data.cases) {
      stop();
      const tr=W.restore(sample.trace,data.maps);
      const reused=W.graphFor(tr.board), direct=new W.Graph(tr.board);
      assert.equal(reused.expanded,direct.expanded);
      assert.deepEqual(W.diagnose(tr,reused),W.diagnose(tr,direct));
      for (const [i,state] of tr.states.entries()) {
        for (let left=0;left<=tr.board.limit;left++) {
          const current={...state,left};
          for (const key of ["legal","distance","feasible","plan"])
            assert.deepEqual(reused[key](current),direct[key](current),key);
          states++;
        }
        if (i>=tr.actions.length) continue;
        for (const action of W.actions) {
          assert.deepEqual(W.branch(tr,i+1,action,reused),W.branch(tr,i+1,action,direct));
          forks++;
        }
      }
      cases++;
    }
  }
  assert.ok(cases>0);
  process.stdout.write("immutable graphs OK: "+JSON.stringify({cases,forks,states})+"\n");
}
function measure(dirs) {
  const reports=dirs.flatMap(dir=>fs.readdirSync(dir).filter(name=>name.endsWith(".json")).sort()
    .map(name=>JSON.parse(fs.readFileSync(path.join(dir,name),"utf8"))));
  assert.ok(reports.length);
  const direct=load("index"),cached=load("index");
  W.freezeMaps(cached.maps);
  const times={direct:[],cached:[]}, builds={};
  let expected;
  function one(kind,warmup=false) {
    stop();
    let count=0;
    const graphs=new WeakSet();
    const env={...W,graphFor(board) {
      const graph=W.graphFor(board);
      if (!graphs.has(graph)) count++;
      graphs.add(graph);
      return graph;
    }};
    const input=kind==="direct"?direct:cached;
    const start=performance.now();
    const output=reports.map(r=>analysis.analyze(r,input,env));
    const elapsed=performance.now()-start;
    if (!expected) expected=output;
    else assert.deepEqual(output,expected);
    if (!warmup) times[kind].push(Math.round(elapsed*100)/100);
    builds[kind]=count;
  }
  for (const k of ["direct","cached"]) one(k,true);
  for (let i=0;i<8;i++) {
    for (const k of i%2?["cached","direct"]:["direct","cached"]) one(k);
  }
  const median=ms=>{const sorted=ms.slice().sort((a,b)=>a-b);return (sorted[3]+sorted[4])/2;};
  assert.ok(builds.direct>=builds.cached && builds.cached<=Object.keys(cached.maps).length);
  assert.ok(builds.cached>0);
  process.stdout.write("report graph timing "+JSON.stringify({reports:reports.length,graphs:builds,
    elapsedMs:times,medianMs:{direct:median(times.direct),cached:median(times.cached)}})+"\n");
}
verify();
if (process.argv.length>2) measure(process.argv.slice(2));
