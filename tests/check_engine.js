/* Pure JavaScript state machine acceptance, with no browser or network access. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const W = require("../web/engine.js");
const fixture = JSON.parse(fs.readFileSync(0, "utf8"));
let decisions=0, substitutions=0, states=0, marginFrames=0;
for (const item of fixture.layouts) {
  const graph=new W.Graph(item.board);
  assert.equal(graph.expanded,item.expanded);
  for (const [s,distance,legal,feasible] of item.states) {
    assert.equal(graph.distance(s),distance);
    assert.deepEqual(graph.legal(s),legal);
    assert.equal(graph.feasible(s),feasible);
    states++;
  }
}
for (const entry of fixture.examples) {
  const tr=W.restore(entry.trace,fixture.maps);
  const graph=new W.Graph(tr.board);
  const policy=W.policy(entry.policy.data);
  const probability=W.continuation(graph,policy,entry.policy.epsilon);
  const snapshot=JSON.stringify(tr);
  assert.deepEqual(W.exportTrace(tr),entry.trace);
  for (const item of entry.steps) {
    const {t}=item;
    decisions++;
    const scores=W.compare(tr,t,graph,policy,entry.policy.epsilon,fixture.draws);
    assert.deepEqual(scores,item.proof);
    for (const a of W.actions) {
      const {suffix,replan}=W.branch(tr,t,a,graph);
      const p=probability(suffix.states[t]);
      assert.ok(Math.abs(p-item.exact[a])<=1e-12*Math.max(p,item.exact[a],1e-100));
      for (const [i,track] of [suffix,replan].entries()) {
        const {actions,margins}=item.substitutions[a][i];
        assert.deepEqual(track.actions,actions);
        const {firstLost,frames}=W.reachability(track,graph);
        assert.deepEqual(frames.map(f=>[f.minimum,f.margin,f.feasible]),margins);
        const loss=margins.findIndex(row=>!row[2]);
        assert.equal(firstLost,loss<0?null:loss);
        assert.ok(loss<0 || frames.slice(loss).every(f=>!f.feasible));
        assert.equal(frames.length,track.states.length);
        for (const [j,f] of frames.entries()) {
          assert.equal(f.frame,j);
          assert.equal(f.left,track.states[j].left);
          assert.equal(f.status,track.states[j].status);
        }
        marginFrames+=frames.length;
      }
      assert.deepEqual(W.restore(W.exportTrace(suffix),fixture.maps),suffix);
      assert.deepEqual(W.restore(W.exportTrace(replan),fixture.maps),replan);
      if (tr.actions[t-1]===a) assert.deepEqual(suffix,tr);
      substitutions++;
    }
  }
  assert.equal(JSON.stringify(tr),snapshot);
  const corrupt=JSON.parse(JSON.stringify(entry.trace));
  corrupt.states[1].left=-1;
  assert.throws(()=>W.restore(corrupt,fixture.maps));
  assert.throws(()=>W.restore({...entry.trace, seed:false},fixture.maps));
  assert.throws(()=>W.restore({...entry.trace, actions:["<script>"]},fixture.maps));
  assert.throws(()=>W.restore({...entry.trace, environment:"unsupported"},fixture.maps));
}
process.stdout.write(JSON.stringify({states,decisions,substitutions,marginFrames,examples:fixture.examples.length})+"\n");
