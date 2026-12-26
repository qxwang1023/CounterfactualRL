/* Exercise every snapshot in the six trace downloads saved by check_bindings.js. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const W=require("../web/engine.js");
const analysis=require("../web/report-analysis.js");
const {compareSaved}=require("../web/report-retest.js");
const dir=process.argv[2];
assert.ok(dir,"pass the trace directory created by --save-traces");
const html=fs.readFileSync("report/index.html","utf8");
const data=JSON.parse(html.split('id="payload">')[1].split("</script>")[0]);
const read=name=>fs.readFileSync(path.join(dir,name),"utf8");
const files=fs.readdirSync(dir).filter(name=>/^trace-.*\.json$/.test(name));
assert.equal(files.length,6);

let snapshots=0,numeric=0,duplicates=0;
for (const name of files) {
  if (fs.existsSync("STOP_REQUESTED")) throw Error("input checks stopped");
  const trace=W.parseFileJSON(read(name),"轨迹");
  assert.deepEqual(W.exportTrace(W.restore(trace,data.maps)),trace);
  const raw=JSON.stringify(trace);
  trace.states.forEach((state,step)=>{
    snapshots++;
    const text=JSON.stringify(state);
    for (const [key,value] of Object.entries(state)) {
      const field=JSON.stringify(key)+":"+JSON.stringify(value);
      function check(replacement,reason) {
        const bad=raw.replace(text,text.replace(field,replacement));
        assert.throws(()=>W.parseFileJSON(bad,"轨迹"),error=>
          error.step===step && error.fields?.[0]===key && reason.test(error.message),name+" "+step+" "+field);
      }
      const escaped="\\u"+key.charCodeAt(0).toString(16).padStart(4,"0")+key.slice(1);
      for (const spelling of [key,escaped]) {
        check('"'+spelling+'":false,'+field,/重复字段/);
        duplicates++;
      }
      if (typeof value==="number") {
        for (const suffix of ["e0",".0000000000000000000000000000000001"]) {
          check(field+suffix,/整数/);
          numeric++;
        }
      }
    }
  });
}
for (const message of ['e+3]0,[{"0":"\\"}"}]',"1.3e3, -6.4",":{} {name}","🧭",
                       {plain:"foo",nested:[[],{plain:1}]}]) {
  assert.deepEqual(W.parseFileJSON(JSON.stringify({message}),"验收报告"),{message});
}
process.stdout.write("input rejections OK: "+snapshots+" snapshots, "+duplicates+
  " duplicate fields, "+numeric+" non-integer literals\n");

const saved=name=>W.parseFileJSON(read("simulated-"+name+".json"),"验收报告");
const before=saved("acceptance/two-failures");
for (const [name,status] of [["self-only","partial"],["both","passed"],["warning","warning"],["new-failure","failed"]]) {
  const report=saved("retests/"+name);
  const result=compareSaved(before,report,data,W,analysis);
  assert.equal(result.status,status);
  assert.deepEqual(result.changes.map(row=>row.key),name==="self-only"?["plan"]:
    name==="new-failure"?["timeline","plan"]:["plan","plan"]);
}
process.stdout.write("saved retest files OK: partial, complete, byte difference and new timeline failure\n");
