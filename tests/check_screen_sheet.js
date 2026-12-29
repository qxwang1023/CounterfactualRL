/* Inspect the exact same first-load packet before and after the truth file exists. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Q = require("../web/screen_queue.js");
const S = require("../web/screen_sheet.js")(Q);
const {hash} = require("./check_screen_queue.js");
const read = file => fs.readFileSync(path.join(__dirname,"..",file),"utf8");
const commitments = JSON.parse(read("config/screen-queues.json"));

function review(data) {
  S.validate(data);
  assert.equal(data.seal, commitments.sha256);
  assert.equal(data.registration, commitments.body.registration);
  let eligible=0, seats=0, decisions=0, exclusions=0, partial=0;
  const replacements = Object.fromEntries(Q.rates.map(k => [k, {seats:0, changed:0, different_blocks:0}]));
  for (let n=0; n<data.blocks.length; n++) {
    const b = S.read(data,n);
    const sealed = commitments.body.blocks[n];
    assert.equal(b.seal, sealed.queues["128"]);
    eligible += b.pool.length;
    seats += b.k[10];
    for (const rate of Q.rates) {
      const k = b.k[rate], t = replacements[rate];
      const overlap = b.orders.weighted.slice(0,k).filter(i => b.orders.weighted_flag.indexOf(i)<k);
      t.seats += k;
      t.changed += k-overlap.length;
      t.different_blocks += Number(overlap.length !== k);
    }
    for (const key of Q.rules) {
      assert.deepEqual(b.orders[key].slice(0, b.k[10]), sealed.selected[key]);
      for (const rate of Q.rates) {
        const k = b.k[rate];
        assert.equal(k, Math.floor(b.pool.length*rate/100));
        if (k) assert.equal(S.inspect(b,key,rate,b.orders[key][k-1]).chosen,true);
        if (k < b.pool.length) assert.equal(S.inspect(b,key,rate,b.orders[key][k]).chosen,false);
        decisions++;
      }
    }
    const exported = S.decision(b,"weighted",10);
    assert.deepEqual(exported.selection, sealed.selected.weighted);
    assert.equal(exported.rows.filter(r=>r.selected).length,b.k[10]);
    for (const r of exported.rows) {
      assert.equal(r.eligible, Q.abs(BigInt(r.gap_numerator))*100n < BigInt(r.denominator));
      if (!r.eligible) {
        assert.equal(r.rank,null);
        assert.equal(r.split_fraction,null);
        assert.equal(r.selected,false);
        exclusions++;
      }
      if (r.boundary_tie) {
        assert(r.tied_ranks[0] <= b.k[10] && r.tied_ranks[1] > b.k[10]);
        partial++;
      }
    }
    assert(!/"(?:seed|true_gap|outcome|RR|MR|first_action|target|hits|online|D|label)":/.test(JSON.stringify(exported)));
  }
  assert.equal(eligible, data.totals.eligible);
  assert.equal(seats, data.totals.seats);
  assert.equal(exclusions+eligible,data.totals.positions);
  assert.throws(()=>S.validate({...data, truth:{}}), /fields/);
  assert.throws(()=>S.read(data,-1), /number/);
  const b = S.read(data,0);
  assert.throws(()=>S.inspect(b,"unknown",10,1), /selection/);
  assert.throws(()=>S.inspect(b,"weighted",9,1), /selection/);
  assert.throws(()=>S.inspect(b,"weighted",10,72), /selection/);
  const x = data.blocks[0];
  const changed = {blocks:[{...x, orders:[x.orders[0]+"!", ...x.orders.slice(1)]}]};
  assert.throws(()=>S.read(changed,0), /rank/);
  return {sha256:hash(data), eligible, seats, exclusions, partial, decisions, replacements};
}

if (require.main === module) {
  const wire = process.argv.includes("--wire");
  const raw = wire ? fs.readFileSync(0,"utf8")
    : read("report/screen.html").split('id="screenData">')[1].split("</script>")[0];
  const receipt = review(JSON.parse(raw));
  if (!wire) {
    const expected = JSON.parse(read("config/screen-reader-lock.json")).body;
    assert.equal(receipt.sha256,expected.packet);
    assert.equal(receipt.decisions,expected.decisions);
    assert.deepEqual(receipt.replacements,expected.weighted_flag_replacements);
  }
  console.log(JSON.stringify(receipt));
}
module.exports = review;
