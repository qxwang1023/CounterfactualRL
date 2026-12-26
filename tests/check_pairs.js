/* Compare all values, including individual maps, to independent Python CSV integrations. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {create}=require("../web/pairs.js");
const expected=JSON.parse(fs.readFileSync(0,"utf8"));
const source=fs.readFileSync("report/index.html","utf8").split('id="payload">')[1].split("</script>")[0];
const {study}=JSON.parse(source);
const compare=create(study);
const {seeds,maps}=study.config;
const names=Object.keys(study.views.real.all.pairs);
assert.equal(Object.keys(expected).length,names.length*(maps.length+1));
let count=0;
for (const level of ["all",...maps]) {
  for (const name of names) {
    const actual=compare(name,level);
    assert.deepEqual(actual,expected[level+"/"+name]);
    for (const row of actual.points) {
      const {real,total}=row;
      const shift=(total.left-real.left)-(total.right-real.right);
      assert.ok(Math.abs(shift-(total.gap-real.gap))<1e-12);
      count++;
    }
  }
}
const primary=compare("C1-B1","all");
assert.equal(primary.points.length,seeds.length);
assert.equal(primary.points.find(p=>p.seed===117).real.gap,0);
assert.equal(primary.costs.total.B1.raw,"B1T");
assert.equal(primary.costs.real.B1.raw,"B1");
assert.ok(primary.summary.real.leaveOneOut[0]>0 && primary.summary.total.leaveOneOut[1]<0);
const rows=study.observations;
assert.deepEqual(create({...study,observations:rows.toReversed()})("C1-B1","all"),primary);
for (const corrupt of [
  [...rows,rows[0]],
  rows.filter(r=>!(r.map==="long" && r.seed===101 && r.method==="C1")),
  [{...rows[0],curve:rows[0].curve.slice(1)},...rows.slice(1)],
  [{...rows[0],auc:rows[0].auc+.01},...rows.slice(1)]
]) assert.throws(()=>create({...study,observations:corrupt})("C1-B1","all"),/配对数据不完整/);
console.log(count,"paired seeds checked, including budgets, per-map wins, exact ties and costs.");
