/* Only local Web Crypto is needed. Node's independent byte digest is the test oracle. */
"use strict";
const assert=require("node:assert/strict");
const {createHash,webcrypto}=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const {fingerprint}=require("../web/review.js");
const W=require("../web/engine.js");
const analysis=require("../web/report-analysis.js");

const expected=bytes=>createHash("sha256").update(bytes).digest("hex");
const roles=["original","suffix","plan"];
async function check() {
  const dir=process.argv[2];
  assert.ok(dir,"pass the trace directory from --save-traces");
  const files=roles.map(role=>fs.readFileSync(path.join(dir,"trace-short-"+role+".json")));
  const report=JSON.parse(fs.readFileSync(path.join(dir,"simulated-acceptance","wrong.json"),"utf8"));
  const data=JSON.parse(fs.readFileSync("report/index.html","utf8").split('id="payload">')[1].split("</script>")[0]);
  const hash=bytes=>fingerprint(bytes,{crypto:webcrypto});
  const audit=(r,fn=hash)=>analysis.audit(r,data,W,fn);
  const current=structuredClone(report);
  current.appVersion="020";
  for (const [i,file] of current.fileReview.files.entries()) {
    const value=await hash(files[i]);
    assert.equal(value,expected(files[i]));
    if (["016","020"].includes(report.appVersion)) assert.equal(file.sha256,value);
    file.sha256=value;
  }
  const sameSize=files[2].toString("utf8");
  const variants=[sameSize,sameSize.replace("  ","\t "),sameSize.replace("  "," \t")];
  const hashes=new Set();
  for (const text of variants) {
    assert.equal(Buffer.byteLength(text),files[2].length);
    assert.deepEqual(JSON.parse(text),JSON.parse(sameSize));
    hashes.add(await hash(Buffer.from(text)));
  }
  assert.equal(hashes.size,3);
  for (const host of [null,{}, {get crypto(){throw Error("private");}},
        {crypto:{subtle:{digest:async()=>{throw Error("permission");}}}},
        {crypto:{subtle:{digest:async()=>new ArrayBuffer(1)}}}]) {
    assert.equal(await fingerprint(files[0],host),null);
  }
  const audited=await audit(current);
  assert.equal(audited.status,"passed");
  assert.equal(audited.review.hashMatches,3);
  assert.equal(audited.review.recordedHashes,3);
  const unavailable=await audit(current,async()=>null);
  assert.equal(unavailable.review.hashMatches,0);
  assert.equal(unavailable.review.recordedHashes,3);
  assert.equal(unavailable.status,"passed","a normal trajectory check still counts");
  for (const version of ["011","012","013","014","015","016","020"]) {
    const earlier=structuredClone(current);
    earlier.appVersion=version;
    for (const file of earlier.fileReview.files) {
      if (["016","020"].includes(version)) file.sha256=null;
      else delete file.sha256;
    }
    const plain=await audit(earlier);
    assert.equal(plain.status,"passed");
    assert.equal(plain.review.recordedHashes,0);
  }
  for (const change of [f=>f.sha256="not-a-digest",f=>f.sha256="a".repeat(63),
    f=>f.sha256="A".repeat(64),f=>delete f.sha256,f=>f.sha256="0".repeat(64)]) {
    const broken=structuredClone(current);
    change(broken.fileReview.files[2]);
    const result=await audit(broken);
    assert.equal(result.status,"inconsistent");
    assert.equal(result.review.conflicting,true);
    assert.equal(result.position,null);
    assert.ok(result.findings.some(item=>item.title.includes("摘要")));
  }
  if (["016","020"].includes(report.appVersion)) {
    const altered=JSON.parse(fs.readFileSync(path.join(dir,"simulated-acceptance","format-warning.json"),"utf8"));
    const warning=await audit(altered);
    assert.equal(warning.status,"warning");
    assert.equal(warning.review.recordedHashes,3);
    assert.equal(warning.review.hashMatches,2);
    altered.fileReview.files[2].sha256=current.fileReview.files[2].sha256;
    assert.equal((await audit(altered)).status,"inconsistent");
  }
  process.stdout.write("file digests OK: byte identity, equal-size edits, unavailable API, legacy reports and contradictions\n");
}
check().catch(error=>{process.stderr.write(error.stack+"\n");process.exitCode=1;});
