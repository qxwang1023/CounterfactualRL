/* Two saved acceptance files must establish their own chronology without a live session. */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const W=require("../web/engine.js");
const analysis=require("../web/report-analysis.js");
const {compareSaved}=require("../web/report-retest.js");

const read=(dir,name)=>JSON.parse(fs.readFileSync(path.join(dir,name+".json"),"utf8"));
const sections=["selfCheck","fileReview"];
const time=ms=>new Date(Date.UTC(2026,0,1)+ms).toISOString();

// Use explicit timestamps so millisecond precision cannot make a test nondeterministic.
function at(r,t) {
  const copy=structuredClone(r);
  copy.exportedAt=time(t);
  for (const key of sections) {
    const run=copy[key];
    if (run.status==="not_run") continue;
    run.startedAt=time(t-20);
    if (run.finishedAt) run.finishedAt=time(t-10);
  }
  return copy;
}
function check(dir,data) {
  const load=(name,t=100)=>at(read(dir,name),t);
  const before=load("two-failures",0),after=load("wrong");
  const original=JSON.stringify([before,after]);
  const pair=(a,b)=>compareSaved(a,b,data,W,analysis);
  const good=pair(before,after);
  assert.equal(good.status,"passed");
  const changes=r=>r.changes.map(c=>[c.source,c.key,c.before,c.after]);
  assert.deepEqual(changes(good),sections.map(s=>[s,"plan","failed","passed"]));
  assert.equal(JSON.stringify([before,after]),original);
  for (const other of [before,at(after,0),at(after,-100)]) {
    const result=pair(before,other);
    assert.equal(result.status,"order");
    assert.deepEqual(result.changes,[]);
    assert.match(result.details.join(" "),/导出时间/);
  }
  const carried={...before,exportedAt:time(200)};
  assert.equal(pair(before,carried).status,"stale");
  assert.equal(pair(after,{...after,exportedAt:time(200)}).status,"stale");
  for (const key of sections) {
    const other=sections.find(s=>s!==key);
    for (const t of [-10,0,1]) {
      const next=structuredClone(after);
      next[key].startedAt=time(t);
      const result=pair(before,next);
      if (t===1) assert.equal(result.status,"passed");
      else {
        assert.equal(result.status,"partial");
        assert.deepEqual(changes(result),[[other,"plan","failed","passed"]]);
        assert.match(result.details.join(" "),/未计入/);
      }
    }
    const mixed=load("two-failures");
    mixed[key].startedAt=time(-1);
    const stillFailed=pair(before,mixed);
    assert.equal(stillFailed.status,"failed");
    assert.deepEqual(changes(stillFailed),[[other,"plan","failed","failed"]]);
  }
  assert.equal(pair(before,load("format-warning")).status,"warning");
  assert.equal(pair(before,load("running")).status,"running");
  assert.equal(pair(before,load("self-only")).status,"partial");
  const custom=load("other-fork");
  assert.equal(pair(before,custom).status,"different");
  assert.equal(pair(at(custom,0),custom).status,"filesOnly");
  assert.equal(pair(at(custom,0),{...at(custom,0),exportedAt:time(100)}).status,"stale");
  assert.equal(pair(load("learned-error",0),after).status,"different");
  for (const change of [r=>r.appVersion="999",r=>r.protocol="https:"]) {
    for (const index of [0,1]) {
      const inputs=structuredClone([before,after]);
      change(inputs[index]);
      const result=pair(...inputs);
      assert.equal(result.status,"unverified");
      assert.deepEqual(result.changes,[]);
    }
  }
  assert.equal(pair(before,load("external")).status,"unverified");
  assert.equal(pair({...before,status:"passed"},after).status,"inconsistent");
  assert.equal(pair(before,{...after,status:"failed"}).status,"inconsistent");
  assert.throws(()=>pair(before,{...after,schema:"other"}),/版本/);
  const changedBrowser={...after,browser:{name:"Firefox",source:"userAgent",version:"130"}};
  assert.deepEqual(changes(pair(before,changedBrowser)),changes(good));
  process.stdout.write("saved pairs OK: strict chronology, partial carryover, bad order, separate forks, conflicts and versions\n");
}
function matrix(dirs,data) {
  const all=dir=>fs.readdirSync(dir).filter(f=>f.endsWith(".json")).map(f=>read(dir,f.slice(0,-5)));
  const current=all(dirs[0]), totals={};
  assert.ok(current.length);
  for (const dir of dirs) {
    const old=all(dir);
    assert.ok(old.length);
    for (const a of old) {
      if (fs.existsSync("STOP_REQUESTED")) throw Error("comparison stopped");
      for (const b of current) {
        const result=compareSaved(a,b,data,W,analysis);
        const same=W.same(a.selection,b.selection);
        const counts=key=>b[key].matchesCurrent && Date.parse(b[key].startedAt)>Date.parse(a.exportedAt);
        if ([a,b].some(r=>r.selection.caseId==="import")) assert.equal(result.status,"unverified");
        else if (!same) assert.equal(result.status,"different");
        else if (Date.parse(b.exportedAt)<=Date.parse(a.exportedAt)) assert.equal(result.status,"order");
        else if (!sections.some(counts)) assert.equal(result.status,"stale");
        else if (sections.every(counts)) assert.equal(result.status,b.status);
        else assert.ok(["partial","running","filesOnly","failed","warning"].includes(result.status));
        for (const change of result.changes) {
          assert.ok(same && counts(change.source));
          if (change.before) assert.ok(a[change.source].matchesCurrent);
        }
        if (result.status==="passed") assert.ok(sections.every(counts));
        totals[result.status]=(totals[result.status]||0)+1;
      }
    }
  }
  process.stdout.write("saved report matrix OK: "+JSON.stringify(totals)+"\n");
}
const dirs=process.argv.slice(2);
assert.ok(dirs.length,"provide one or more simulated-acceptance directories, newest first");
const html=fs.readFileSync("report/index.html","utf8");
const data=JSON.parse(html.split('id="payload">')[1].split("</script>")[0]);
check(dirs[0],data);
matrix(dirs,data);
