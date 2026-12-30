/* Decision-side presentation and exports. Never read online observations in this module. */
const QuotaSheet = (Q, base) => {
  "use strict";
  const check = Q.check;
  const grids = ["short","medium","long"];
  const primary = "quota_p", control = "history_flag";
  const four = [control,"history_p","quota_flag",primary];
  const range = n => Array.from({length:n}, (_,i) => i);
  const ratio = ([a,b]) => String(a)+"/"+String(b);
  const slot = i => "#"+String(i).padStart(2,"0");
  const block = i => String(i).padStart(4,"0");
  const isIndex = (v,n) => Number.isInteger(v) && v>=0 && v<n;

  async function sha(text, env=globalThis) {
    check(env.crypto && env.crypto.subtle && env.TextEncoder, "hash support");
    const hash=await env.crypto.subtle.digest("SHA-256",new env.TextEncoder().encode(text));
    return Array.from(new Uint8Array(hash), v=>v.toString(16).padStart(2,"0")).join("");
  }
  async function packet(text, expected, count) {
    check(Q.hash(expected) && await sha(text) === expected,"input checksum");
    const value=JSON.parse(text);
    check(text === Q.stable(value), "input encoding");
    return Q.initial(value,count);
  }
  async function allocate(input,index) {
    const stage=Q.assign(input,index);
    check(await sha(Q.stable(stage.allocation)) === stage.block.assignment,"allocation digest");
    return stage;
  }
  async function rank(stage) {
    const ranked=Q.rank(stage);
    check(await sha(Q.stable(ranked.decision)) === stage.block.decision,"decision digest");
    return ranked;
  }
  function order(state,rule) {
    const queue=state.decision || state.allocation;
    check((state.decision ? Q.rules : Q.cheap).includes(rule),"unknown rule");
    return queue.orders[rule];
  }
  function chosen(state,rule,rate) {
    check(Q.rates.includes(rate),"rate");
    return order(state,rule).slice(0,state.allocation.seats[rate]);
  }
  function partition(state,rate) {
    const n=state.rows.filter(r=>r.eligible).length;
    const m=state.rows.filter(r=>r.flag).length;
    const scenes=range(9).map(scene => {
      const rows=state.rows.filter(r=>r.scene===scene && r.eligible);
      const flags=rows.filter(r=>r.flag);
      const quotas={};
      for (const rule of Q.cheap) {
        const cells=state.allocation.quotas[rule][rate];
        const k=cells[scene*2+1], all=k+cells[scene*2];
        check(k<=flags.length && all<=rows.length,"scene capacity");
        quotas[rule]={flags:k, total:all, partial:k>0 && k<flags.length};
      }
      return {scene,map:Math.floor(scene/3),step:base.clocks[scene%3],pool:rows.length,flags:flags.length,
        quotas,offers:range(flags.length).map(i=>Q.marginal(state.w,scene,flags.length,i+1))};
    });
    const k=state.allocation.seats[rate];
    const moved=scenes.reduce((v,s)=>v+Math.max(0,s.quotas.quota_flag.total-s.quotas.history_flag.total),0);
    const work=rule=>scenes.reduce((v,s)=>v+(s.quotas[rule].partial?s.flags:0),0);
    check(moved<=k && Math.floor(n*rate/100)===k,"budget");
    return {n,m,k,scenes,moved,work:{old:work(control),fresh:work("quota_flag")}};
  }
  function inspect(state,rule,rate,i) {
    check(isIndex(i,72),"anonymous position");
    const row=state.rows[i], queue=order(state,rule), chosen=queue.slice(0,state.allocation.seats[rate]);
    const same=queue.filter(j=>state.allocation.codes[i]===state.allocation.codes[j]);
    const rank=queue.indexOf(i);
    return {row,rank,selected:chosen.includes(i),cellPosition:same.indexOf(i),
      cellSeats:same.filter(j=>chosen.includes(j)).length,cellSize:same.length};
  }
  function exportBlock(input,state,rate) {
    const {index,allocation,rows,block}=state;
    const rules=state.decision ? Q.rules : Q.cheap;
    const ids=Object.fromEntries(rules.map(k=>[k,chosen(state,k,rate)]));
    const evidence=rows.map(r=>{
      const entry={id:r.id,map:grids[r.map],step:r.step,eligible:r.eligible,
        gap:ratio([r.gap,r.denominator]),flag:r.flag,menus:r.choices};
      if (state.decision) entry.p=r.eligible?ratio(state.p[r.id]):null;
      return entry;
    });
    const body={schema:"quota-export/1",stage:state.decision?"decision":"allocation",
      registration:input.registration,experiment:input.experiment,block:index,percent:rate,
      index_base:0,order:"anonymous",seats:allocation.seats[rate],assignment:block.assignment,
      quotas:Object.fromEntries(Q.cheap.map(tag=>[tag,allocation.quotas[tag][rate]])),
      rules,selected:ids,rows:evidence};
    if (state.decision) {
      body.decision=block.decision;
      body.queue_proof=input.queues;
      body.orders=state.decision.orders;
    }
    return body;
  }
  function csv(table) {
    // Columns are exclusively controlled identifiers, numbers and exact fractions.
    const cols=["block","ticket","map","step","eligible","flag","mm_minus_rm"];
    const exact=table.stage!=="allocation", paid=table.stage==="revealed";
    if (exact) cols.push("p");
    for (const name of table.rules) cols.push(name+"_selected");
    if (paid) cols.push("mm_minus_rr","target","first_action_split","audited_at_5");
    const text=[cols.join(",")];
    for (const r of table.rows) {
      const fields=[table.block,r.id,r.map,r.step,+r.eligible,+r.flag,r.gap];
      if (exact) fields.push(r.p??"");
      for (const key of table.rules) fields.push(+table.selected[key].includes(r.id));
      if (paid) fields.push(r.online,+r.target,r.first??"",+r.audited);
      check(fields.length===cols.length && fields.every(v=>/^(?:-?\d+(?:\/\d+)?|short|medium|long)?$/.test(String(v))),
        "export data");
      text.push(fields.join(","));
    }
    return text.join("\r\n")+"\r\n";
  }
  return {grids,primary,control,four,range,ratio,slot,block,isIndex,sha,packet,allocate,rank,order,
          chosen,partition,inspect,exportBlock,csv};
};
if (typeof module === "object" && module.exports) module.exports=QuotaSheet;
