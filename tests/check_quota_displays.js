/* Exercise every stage without a DOM. For artificial M-only sheets, construct
 * explicit ±5 pp values only after independently checking the locked orders.
 */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const Q=require("../web/quota_queue.js"), base=require("../web/screen_queue.js");
const S=require("../web/quota_sheet.js")(Q,base);
const W=require("../web/engine.js");
const R=require("../web/quota_reveal.js")(Q,S,base,W);
const format=require("../web/quota_format.js");
const D=require("../web/quota_decisions.js")(Q,S,base);
const Y=require("../web/quota_summary.js")(Q,S);
const E=require("../web/quota_examples.js")(Q,S,R,W);
const languages=["zh-CN","en"];

function clean(value,f) {
  const text=String(value);
  assert(!/undefined|NaN|Infinity|\[object Object\]/.test(text),text.slice(0,70));
  if (!f.zh) assert(!/[一-龥。；，]/u.test(text),text.match(/.{0,35}[一-龥。；，].{0,35}/u)?.[0]);
}
function numbers() {
  const f=format(Q,S,"en");
  for(const limit of [16,20,25]) {
    const row={denominator:600n**BigInt(limit)},den=row.denominator;
    for(const threshold of [1n,5n]) {
      const cut=threshold*den/100n;
      for(const [x,expected] of [[1n,"> "],[-1n,"< "],[0n,""]]) {
        assert.equal(f.gap(cut+x,row),expected+threshold+".000");
        const inverse=expected?expected==="> "?"< ":"> ":"";
        assert.equal(f.gap(-cut-x,row),inverse+"−"+threshold+".000");
      }
    }
    assert.equal(f.p([1n,den]),"< 0.001%");
    assert.equal(f.p([den-1n,den]),"> 99.999%");
    assert.equal(f.p([den,den]),"100.000%");
    assert.equal(f.p([0n,den]),"0%");
    assert.equal(f.gap(0n,row),"0");
  }
  assert.equal(f.direction("inconclusive"),"Inconclusive");
  assert.equal(f.interval({limits:null}),"—");
  assert.equal(f.number(null),"—");
  assert.equal(f.number(3.125),"3.12");
  assert.equal(f.number(-3.375),"−3.38");
  assert.equal(f.number(3.1250000000000004),"3.13");
  assert.equal(f.number(0.5,0),"0");
  assert.equal(f.number(3.5,0),"4");
  assert.equal(f.number(1.0625,3),"1.062");
  assert.equal(f.signed(-0.0001),"> −0.01");
  assert.equal(f.signed(0.0001),"< 0.01");
  assert.equal(f.precise([1n,32n],100,2),"3.12");
  assert.equal(f.signed(null),"—");
  assert.equal(f.option("7","<test>",7),'<option value="7">&lt;test&gt;</option>');
}
function initial(index,rate,rule=S.primary) {
  return {index,rate,rule,scene:"all",scope:"pool",page:0,focus:undefined,cell:0};
}
function synthetic(decision) {
  const values=[], split=[];
  for(const r of decision.rows) {
    let x=r.gap;
    if(r.flag){
      const sign=r.id%2?-1n:1n;
      x=sign*(r.denominator/20n-BigInt(r.id%3===0));
      split.push([r.id,r.choices[0][0]]);
    }
    if(x)values.push([r.id,String(x)]);
  }
  const paid=Array.from(new Set(Q.rules.flatMap(key=>S.chosen(decision,key,5)))).sort((a,b)=>a-b);
  return {online:values,split,audited:paid};
}
function local(a,b,c,index,f) {
  let fragments=0;
  const test=html=>{clean(html,f);fragments++;};
  for (const rate of Q.rates) {
    const v=initial(index,rate);
    const part=S.partition(a,rate),scene=D.chooseScene(part);
    assert(scene>=0 && scene<9);
    v.cell=scene;
    assert.throws(()=>D.movements(b,v,f),/outcomes required/);
    const rows=D.movements(c,v,f);
    const targets=c.rows.filter(r=>c.observations[r.id].target).map(r=>r.id);
    const groups=S.four.map(name=>S.chosen(c,name,rate));
    const all=new Set([...targets,...groups.flat()]);
    assert.deepEqual(new Set(rows.union),all);
    assert.equal(rows.targets,targets.length);
    const [before,,,after]=groups;
    assert.equal(rows.gained,targets.filter(i=>after.includes(i)&&!before.includes(i)).length);
    assert.equal(rows.lost,targets.filter(i=>before.includes(i)&&!after.includes(i)).length);
    assert.equal((rows.body.match(/data-change="row"/g)||[]).length,all.size);
    test(rows.body);test(rows.heading);
    for(const current of [a,b,c]) {
      test(D.meter(current,v,f,part));
      const panel=D.allocation(current,v,f,part);
      for(const html of Object.values(panel))test(html);
      assert.equal((panel.grid.match(/class="cellTruth"/g)||[]).length,current===c?9:0);
      assert.equal((panel.text.match(/class="routeSeat/g)||[]).length,part.k*2);
      if(current===a)continue;
      const menu=D.menu(current,v,f);
      assert.equal(menu.scopes.includes('value="missed"'),current===c);
      assert.equal((menu.rules.match(/<option/g)||[]).length,13);
      const square=D.square(current,v,f);
      assert.equal((square.match(/data-ticket="/g)||[]).length,part.k*4);
      assert.equal((square.match(/✓/g)||[]).length,current===c?
        groups.flat().filter(i=>targets.includes(i)).length:0);
      test(square);
      for(const scope of ["all","pool","selected","outside","marked","missed","targets"]) {
        const local={...v,scope};
        const list=D.list(current,local,f);
        const missed=targets.filter(i=>!after.includes(i));
        const counts={all:72,pool:part.n,selected:part.k,marked:part.m,outside:72-part.n,
          missed:current===c?missed.length:0,targets:current===c?targets.length:0};
        assert.equal(list.count,counts[scope],scope);
        assert.equal(list.focus===undefined,!list.count);
        test(list.items);
        test(D.describe(current,local,f,list.focus));
      }
      for(const rule of Q.rules) {
        const chosen=S.chosen(current,rule,rate);
        const id=chosen.at(-1)??0;
        const ev=D.describe(current,{...v,rule},f,id);
        if(current===b)assert(!ev.includes("MM − RR = "));
        else assert(ev.includes("MM − RR = "));
        test(ev);
      }
    }
  }
  return fragments;
}
async function decisionOnly(sheet) {
  numbers();
  const before=Q.initial(sheet,sheet.blocks.length);
  let fragments=0,empty=0;
  for(let j=0;j<before.blocks.length;j++) {
    const a=await S.allocate(before,j), b=await S.rank(a);
    const c=R.join(b,synthetic(b));
    const goal=r=>r.flag && r.id%3!==0;
    assert.deepEqual(c.observations.map(obs=>obs.target),b.rows.map(goal));
    if(!S.chosen(c,S.primary,5).length)empty++;
    for(const language of languages)fragments+=local(a,b,c,j,format(Q,S,language));
  }
  assert(empty);
  return {fragments,empty,blocks:before.blocks.length};
}
async function displayed(before,after,ids) {
  numbers();
  const labels=Object.keys(Y.labels(format(Q,S,"en")));
  let fragments=0,frames=0;
  for(const language of languages){
    const f=format(Q,S,language);
    clean(Y.overview(after,f),f);
    for(const key of labels)clean(Y.render(after,f,key),f);
    for(const key of R.cases) {
      const v={example:key,role:"missed",lag:null};
      const card=after.examples.cards[key];
      const html=E.render(after,before,v,f);
      clean(html,f);
      assert.equal(html.includes("pathControl"),Boolean(card));
      const none={examples:{cards:{...after.examples.cards,[key]:null}}};
      assert.match(E.render(none,before,v,f),/class="empty"/);
      if(!card)continue;
      for(const role of ["missed","witness"]) {
        if(card[role]===null)continue;
        const data=E.read(after,before,{...v,role});
        assert.equal(data.position,card[role]);
        for(let h=0;h<=128;h++) {
          const frame=E.frame(data,f,h);
          clean(frame,f);
          assert.equal((frame.match(/class="keyMap"/g)||[]).length,2);
          assert(frame.includes(`h = ${h}`));
          frames++;
        }
      }
    }
  }
  for(const j of ids) {
    const a=await S.allocate(before,j),b=await S.rank(a),c=R.join(b,after.blocks[j]);
    for(const lang of languages)fragments+=local(a,b,c,j,format(Q,S,lang));
  }
  return {tabs:labels.length,fragments,frames};
}
if(require.main===module) {
  const source=JSON.parse(fs.readFileSync(0,"utf8"));
  if (process.argv[2]==="--numbers") {
    const f=format(Q,S,"en");
    const labels=source.map(([a,b])=>[f.number(a,b),f.signed(a,b)]);
    console.log(require("node:crypto").createHash("sha256").update(JSON.stringify(labels)).digest("hex"));
  } else {
    decisionOnly(source).then(r=>console.log(JSON.stringify(r)))
      .catch(e=>{console.error(e);process.exitCode=1;});
  }
}
module.exports={decisionOnly,displayed};
