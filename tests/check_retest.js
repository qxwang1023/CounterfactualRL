/* Compare actual exporter fixtures. A matching file is identified by its role, not picker order. */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const W=require("../web/engine.js");
const analysis=require("../web/report-analysis.js");
const retest=require("../web/report-retest.js");

function check(read,data) {
  const good=read("wrong"),bad=read("two-failures"),warn=read("format-warning");
  const previous=JSON.stringify([good,bad,warn]);
  const compare=(a,b)=>retest.compare(a,b,data,W,analysis);
  const changes=result=>result.changes.map(c=>[c.source,c.key,c.before,c.after]);
  assert.notEqual(bad.fileReview.files[2].selectionIndex,good.fileReview.files[2].selectionIndex);
  const repaired=compare(bad,good);
  assert.equal(repaired.status,"passed");
  assert.deepEqual(changes(repaired),[["selfCheck","plan","failed","passed"],
    ["fileReview","plan","failed","passed"]]);
  assert.equal(compare(good,bad).status,"failed");
  assert.deepEqual(changes(compare(good,bad)),[["selfCheck","plan","passed","failed"],
    ["fileReview","plan","passed","failed"]]);
  assert.deepEqual(changes(compare(good,good)),[]);
  assert.deepEqual(changes(compare(bad,bad)),[["selfCheck","plan","failed","failed"],
    ["fileReview","plan","failed","failed"]]);
  assert.equal(compare(bad,warn).status,"warning");
  assert.deepEqual(changes(compare(warn,good)),[["fileReview","plan","warning","passed"]]);
  assert.equal(compare(good,read("learned-error")).status,"different");
  assert.equal(compare(good,read("other-fork")).status,"different");
  const custom=read("other-fork");
  const customResult=compare(custom,custom);
  assert.equal(customResult.status,"filesOnly");
  assert.match(customResult.details[0],/预设/);
  assert.deepEqual(customResult.changes,[]);
  assert.equal(compare(good,read("external")).status,"different");
  const partial=compare(bad,read("self-only"));
  assert.equal(partial.status,"partial");
  assert.deepEqual(changes(partial),[["selfCheck","plan","failed","passed"]]);
  const inProgress=read("running");
  assert.equal(compare(bad,inProgress).status,"running");
  inProgress.selfCheck={status:"not_run",matchesCurrent:null};
  assert.equal(compare(bad,inProgress).status,"waiting");
  const other=read("timeline-failure");
  const different=compare(other,good);
  assert.equal(different.status,"passed");
  assert.deepEqual(changes(different),[["selfCheck","timeline","failed","passed"]]);
  assert.match(different.details[1],/不对照/);
  const sameNameOtherFile=structuredClone(good);
  sameNameOtherFile.fileReview.files.reverse();
  assert.deepEqual(changes(compare(bad,sameNameOtherFile)),changes(repaired));
  for (const order of [[1,2,3],[1,3,2],[2,1,3],[2,3,1],[3,1,2],[3,2,1]]) {
    const shuffled=structuredClone(good);
    shuffled.fileReview.files.forEach((f,i)=>{f.selectionIndex=order[i];});
    assert.deepEqual(changes(compare(bad,shuffled)),changes(repaired));
  }
  const invalid=structuredClone(good);
  invalid.selfCheck.passed=0;
  assert.equal(compare(bad,invalid).status,"inconsistent");
  const wrongAction=structuredClone(good);
  wrongAction.selection.action="E";
  assert.equal(compare(good,wrongAction).status,"different");
  assert.equal(JSON.stringify([good,bad,warn]),previous,"comparison cannot modify either report");
  process.stdout.write("retest comparisons OK: new, repeated and cleared failures, warnings, mismatches, incomplete and reordered files\n");
}
if (require.main===module) {
  const dirs=process.argv.slice(2),dir=dirs[0];
  assert.ok(dir,"pass the simulated-acceptance directory produced with --save-traces");
  const html=fs.readFileSync("report/index.html","utf8");
  const data=JSON.parse(html.split('id="payload">')[1].split("</script>")[0]);
  check(name=>JSON.parse(fs.readFileSync(path.join(dir,name+".json"),"utf8")),data);
  const readAll=folder=>fs.readdirSync(folder).filter(s=>s.endsWith(".json")).map(name=>
    JSON.parse(fs.readFileSync(path.join(folder,name),"utf8")));
  const current=readAll(dir), counts={};
  // Cross the labelled fixtures from each release with every result in the new release.
  for (const folder of dirs) {
    const archived=readAll(folder);
    assert.ok(archived.length);
    for (const before of archived) {
      if (fs.existsSync("STOP_REQUESTED")) throw Error("comparison stopped");
      for (const after of current) {
        const pair=retest.compare(before,after,data,W,analysis);
        const same=after.selection.caseId!=="import" && W.same(before.selection,after.selection);
        let expected="different";
        if (same) {
          expected=after.status;
          if (expected==="incomplete") expected=after.selfCheck.status==="running"?"running":
            after.fileReview.status==="passed" && !after.selfCheck.matchesCurrent?"filesOnly":"partial";
        }
        assert.equal(pair.status,expected);
        if (!same) assert.equal(pair.changes.length,0);
        for (const change of pair.changes) {
          if (change.before===null) continue;
          const old=before[change.source], next=after[change.source];
          assert.ok(old.matchesCurrent && next.matchesCurrent);
          assert.deepEqual(old.selection,next.selection);
          for (const [part,status] of [[old,change.before],[next,change.after]]) {
            const matching=(part.items || part.files).filter(item=>(item.id || item.role)===change.key);
            assert.equal(matching.length,1);
            assert.equal(matching[0].status,status);
          }
        }
        counts[expected]=(counts[expected] || 0)+1;
      }
    }
  }
  process.stdout.write("fixture comparisons OK: "+JSON.stringify(counts)+"\n");
}
module.exports=check;
