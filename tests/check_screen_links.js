/* Read the Markdown links with the same routing and data as the offline page.
   Run with node --single-threaded tests/check_screen_review.js --links. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

module.exports = function checkLinks({data, checked, S, F}) {
  const root = path.join(__dirname, "..");
  const files = ["README.md", "README.zh-CN.md", "CHANGELOG.md", "CONTRIBUTING.md",
    ...fs.readdirSync(path.join(root,"docs")).filter(s=>s.endsWith(".md")).map(s=>"docs/"+s)];
  const indices = new Map();
  const block = index => {
    if (!indices.has(index)) indices.set(index,S.read(data,index));
    return indices.get(index);
  };
  const methods = ["weighted","weighted_flag","history_flag"];
  const missing = new Set();
  checked.records.forEach((records,b)=>{
    records.forEach((row,s)=>{
      if (row.target && methods.some(r=>!S.inspect(block(b),r,10,s).chosen)) missing.add(b+"/"+s);
    });
  });
  const trace = new Set(), traced = new Set();
  const paired = new Set(["162/27","263/31"].flatMap(k=>["zh","en"].map(lang=>k+"-"+lang)));
  let links=0, positions=0;
  function omission(line, views) {
    assert.equal(views.length,2);
    const [zh,en]=views;
    assert.equal(zh.lang,"zh");
    assert.deepEqual(en,{...zh,lang:"en"});
    const key=zh.block+"/"+zh.slot;
    assert(missing.delete(key),"Repeated or unexpected omission "+key);
    const b=block(zh.block), y=checked.records[zh.block][zh.slot], row=b.rows[zh.slot];
    assert(y.target && row.eligible && y.first);
    const ranks=methods.map(r=>{
      const {rank,chosen}=S.inspect(b,r,10,zh.slot);
      return chosen ? String(rank) : "**"+rank+"**";
    });
    const format=n=>F.decimal(100n*n,row.den,3,true);
    const fields=line.split("|").slice(2,-1);
    const values=[S.names[row.layout],String(row.step),String(b.k[10]),...ranks,String(y.first),
                  format(row.numerator),format(y.n)];
    // The table keeps trailing decimal zeros. The interactive format trims them.
    for (const i of [7,8]) fields[i]=fields[i].replace(/(\.\d*?)0+$/,"$1").replace(/\.$/,"");
    assert.deepEqual(fields,values,key);
  }
  for (const file of files) {
    const text=fs.readFileSync(path.join(root,file),"utf8");
    const examples=new Set(paired);
    for (const line of text.split(/\r?\n/)) {
      const views=[];
      for (const [full,title,name,hash=""] of line.matchAll(/\[([^\]\n]+)\]\(([^()\s]*screen\.html)(#[^)\s]*)?\)/g)) {
        assert.equal(path.resolve(root,path.dirname(file),name),path.join(root,"report","screen.html"));
        const v=F.route(hash);
        assert(!v.invalid,file+" "+full);
        links++;
        if (v.slot===null) {
          assert(["","#lang=en","#lang=zh"].includes(hash),full);
          continue;
        }
        assert.equal(hash,F.address(v));
        assert.equal(v.rule,"weighted");
        assert.equal(v.rate,10);
        const key=v.block+"/"+v.slot;
        const named=title.match(/[0-9]+\/[0-9]+/);
        if (named) assert.equal(named[0],key,full);
        const {chosen,row}=S.inspect(block(v.block),v.rule,v.rate,v.slot);
        const y=checked.records[v.block][v.slot];
        assert(row.eligible);
        if (file.startsWith("README") || file==="docs/screen-reproduction.md") {
          assert(["162/27","263/31"].includes(key) && y.target && row.numerator===0n);
          assert.equal(chosen,key==="162/27");
          assert.equal(y.first,chosen ? 44 : 69);
          assert.equal(chosen,/hit|命中/.test(title),full);
          if (file==="README.md") assert.equal(v.lang,"en");
          if (file==="README.zh-CN.md") assert.equal(v.lang,"zh");
          examples.delete(key+"-"+v.lang);
          if (file.startsWith("README")) traced.add(key+"-"+v.lang);
        }
        if (file==="docs/screen-results.md") {
          assert(named && Object.hasOwn(checked.report.examples.cases,key));
          trace.add(key+"-"+v.lang);
        }
        views.push(v);
        positions++;
      }
      if (file==="docs/screen-omissions.md" && views.length) omission(line,views);
    }
    if (file==="docs/screen-reproduction.md") assert.equal(examples.size,0);
  }
  assert.deepEqual(traced,paired);
  assert.equal(missing.size,0,"An omitted target has no pair of links");
  for (const key of Object.keys(checked.report.examples.cases)) {
    if (key==="0/35") continue;
    for (const lang of ["zh","en"]) assert(trace.has(key+"-"+lang),key);
  }
  return {links, positions};
};
