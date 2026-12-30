/* Read the second packet only on request. Match paid positions and replay every real transition. */
const QuotaReveal = (Q, S, base, world) => {
  "use strict";
  const check=Q.check, same=(a,b)=>Q.stable(a)===Q.stable(b);
  const cases=["quota","ordering","largest_primary","largest_control"];
  const pct=(hits,seats)=>seats?100*hits/seats:null;
  const near=(x,y)=>x===y || (Number.isFinite(x) && Number.isFinite(y) && Math.abs(x-y)<1e-8);
  async function packet(text,expected,key,count) {
    check(Q.hash(expected) && await S.sha(text)===expected,"outcome checksum");
    const after=JSON.parse(text);
    check(after.schema==="quota-reveal/1" && after.packet===key && Q.hash(after.commitment) &&
      Q.exactKeys(after.receipts,"costs,diagnostics,extremes,opportunities,outcomes,paid,results,timing") &&
      Object.values(after.receipts).every(Q.hash) && Array.isArray(after.blocks) && after.blocks.length===count &&
      after.robustness.results===after.receipts.results && after.opportunities.results===after.receipts.results &&
      after.opportunities.timing===after.receipts.timing,"outcome identity");
    check(Q.exactKeys(after.boards,"long,medium,short") && S.grids.every((name,j)=>{
      const b=after.boards[name];
      return b.limit===[16,20,25][j] && ["A","B"].includes(b.target) && b.grid.length===7 &&
        b.grid.every(row=>/^[#.JTSDGAB]{7}$/.test(row));
    }),"map parameters");
    return after;
  }
  function join(state,evidence) {
    check(state.decision && Q.exactKeys(evidence,"audited,online,split"),"missing decision");
    const online=base.sparse(evidence.online), first=base.sparse(evidence.split);
    const orders=state.decision.selected;
    const paid=[...new Set(Q.rules.flatMap(k=>orders[k][5]))].sort((a,b)=>a-b);
    check(same(paid,evidence.audited),"purchases");
    const observations=state.rows.map(row=>{
      const i=row.id;
      const signed=online.has(i)?base.gap(online.get(i),3*row.map):0n;
      const h=first.get(i)??null;
      if (first.has(i)) {
        check(Number.isInteger(h) && h>=1 && h<=128 && (!row.eligible || row.flag),"first split");
      } else check(row.gap===signed,"difference without split");
      const target=row.eligible && 20n*base.abs(signed)>=row.denominator;
      check(!target || (h!==null && row.flag),"unsupported target");
      return {online:signed,first:h,target,audited:paid.includes(i)};
    });
    return {...state,observations};
  }
  function totals() {
    const zero=()=>Object.fromEntries(Q.rules.map(k=>[k,0]));
    const rates=Object.fromEntries(Q.rates.map(r=>[r,{seats:0,zero:0,hits:zero(),gained:0,lost:0,common:0,
      both_missed:0,wins:0,draws:0,losses:0,swapped_each_way:0,changed_blocks:0}]));
    const scenes=S.range(9).map(()=>({pool:0,flags:0,targets:0,seats:zero(),hits:zero()}));
    return {rates,scenes,eligible:0,flagged:0,targets:0,zero_target_blocks:0,unique:0,split_actions:0};
  }
  function accumulate(t,view) {
    const {decision,rows,observations:obs}=view, hit=i=>obs[i].target;
    let goals=0;
    for (const item of rows) {
      const g=t.scenes[item.scene],o=obs[item.id];
      t.unique+=o.audited;
      t.split_actions+=o.first!==null;
      t.eligible+=item.eligible;
      t.flagged+=item.flag;
      goals+=o.target;
      g.pool+=item.eligible;
      g.flags+=item.flag;
      g.targets+=o.target;
    }
    t.targets+=goals;
    t.zero_target_blocks+=!goals;
    for (const r of Q.rates) {
      const row=t.rates[r], picks=key=>decision.selected[key][r];
      const a=picks(S.control), b=picks(S.primary), seats=view.allocation.seats[r];
      row.seats+=seats;
      row.zero+=!seats;
      for (const key of Q.rules) {
        const selected=picks(key);
        check(selected.length===seats,"budget parity");
        row.hits[key]+=selected.filter(hit).length;
        if (r===5) for (const i of selected) {
          const scene=t.scenes[rows[i].scene];
          scene.seats[key]++;
          scene.hits[key]+=hit(i);
        }
      }
      const shared=a.filter(i=>hit(i) && b.includes(i)).length;
      const x=a.filter(hit).length, y=b.filter(hit).length;
      row.common+=shared;
      row.gained+=y-shared;
      row.lost+=x-shared;
      row.both_missed+=goals-x-y+shared;
      row.swapped_each_way+=a.filter(i=>!b.includes(i)).length;
      row.changed_blocks+=a.some(i=>!b.includes(i));
      row[y>x?"wins":x>y?"losses":"draws"]++;
    }
  }
  function match(t,after,input) {
    const {stats,mechanism,audits}=after;
    for (const k of ["eligible","flagged","targets","zero_target_blocks"]) {
      check(t[k]===stats.cohort[k],"cohort");
      if (k in input.totals) check(t[k]===input.totals[k],"input totals");
    }
    check(stats.cohort.blocks===input.blocks.length && stats.cohort.seeds===input.blocks.length*8
      && stats.cohort.positions===input.totals.positions && t.unique===audits.unique &&
      t.split_actions===audits.split_actions && audits.purchases===t.rates[5].seats*Q.rules.length &&
      audits.repeated===audits.purchases-audits.unique && audits.census_positions===input.totals.positions &&
      audits.flat_positions===input.totals.positions,"verified positions");
    for (const r of Q.rates) {
      const row=t.rates[r], table=stats.panels[r], comparison=table.comparisons.primary;
      check(input.totals.budgets[r]===row.seats && table.seats===row.seats &&
        table.zero_budget_blocks===row.zero && comparison.net===row.gained-row.lost &&
        near(comparison.per_100,pct(comparison.net,table.seats)),"transitions");
      for (const field of ["gained","lost","common","both_missed","wins","draws","losses",
        "changed_blocks","swapped_each_way"]) check(row[field]===comparison[field],"paired totals");
      for (const rule of Q.rules) {
        const outcome=table.rules[rule], hits=row.hits[rule];
        const cap=mechanism.ceilings[r].rules[rule];
        check(outcome.hits===hits && t.targets===hits+outcome.missed && near(outcome.per_100,pct(hits,row.seats)) &&
          near(outcome.recall_pct,pct(hits,t.targets)) && after.ties[r].rules[rule].observed===hits &&
          hits===cap.hits && hits+cap.allocation+cap.flag+cap.ordering+cap.shortage===t.targets,"method totals");
      }
    }
    t.scenes.forEach((s,i)=>{
      const actual=mechanism.scenes[i];
      check(actual.scene===i && s.pool===actual.pool && s.flags===actual.flags &&
        s.targets===actual.targets,"scene counts");
      for (const rule of Q.rules) check(s.seats[rule]===actual.rules[rule].seats &&
        s.hits[rule]===actual.rules[rule].hits,"scene outcomes");
    });
    const a=stats.bootstrap;
    const five=t.rates[5], [h,u,q,v]=S.four.map(name=>five.hits[name]);
    check(a.draws===20000 && same(a.totals,[five.seats,t.targets,h,u,q,v]),"bootstrap totals");
    const effects={primary:v-h,allocation_at_lottery:q-h,allocation_at_p:v-u,
      ordering_at_old:u-h,ordering_at_new:v-q,interaction:v-q-u+h};
    for (const [key,val] of Object.entries(effects)) {
      const result=a.estimates[key];
      check(result.net===val && near(result.per_100,pct(val,five.seats)) &&
        result.ci95.valid+a.zero_seat_draws===a.draws,"contrast");
      const defined=five.seats && t.targets && result.ci95.valid;
      const sign=x=>BigInt(x.split("/")[0]);
      const decision=!defined?"undefined":sign(result.ci95.exact[0])>0n?"positive":
        sign(result.ci95.exact[1])<0n?"negative":"inconclusive";
      check(decision===result.direction,"registered decision");
    }
  }
  function decode(d) {
    check(Array.isArray(d) && d.length===7,"state");
    const [x,y,key,door,latch,left,status]=d;
    return {x,y,key,door,latch,left,status};
  }
  function trace(view,after,j) {
    const row=view.rows[j], data=view.observations[j];
    const recording=after.examples.traces[view.index+"/"+j];
    check(recording && recording.map===S.grids[row.map] && recording.step===row.step &&
      recording.first===data.first && Q.hash(recording.trajectory),"trace identifier");
    const board=after.boards[recording.map], frames=recording.frames;
    let mark=null;
    for (const arm of ["M","R"]) {
      check(frames[arm].length===128,"frame count");
      let current=decode(recording.source.resume);
      for (let k=0;k<128;k++) {
        const [before,a,reward,next]=frames[arm][k][0], move=world.step(board,current,a);
        check(same(current,decode(before)) && move.event!=="invalid" && move.event!=="absorbed" &&
          move.reward===reward && same(move.after,decode(next)),"real transition "+arm+" h="+(k+1));
        current=move.after.status==="live"?move.after:world.initial(board);
        if (!mark && frames.M[k][0][1]!==frames.R[k][0][1]) mark=k+1;
      }
    }
    check(mark===recording.first,"first changed action");
    const moments=recording.timeline;
    let last=-1;
    for (const [h,...values] of moments) {
      check(S.isIndex(h,129) && h>last && values.length===4 &&
        values.every(v=>typeof v==="string" && /^(0|[1-9]\d{0,69})$/.test(v) &&
          BigInt(v)<=row.denominator),"frozen value");
      if (!mark || h<mark) check(values[0]===values[1] && values[2]===values[3],"pre-split");
      last=h;
    }
    const [h,mm,,rm,rr]=moments.at(-1);
    check(moments[0][0]===0 && h===128 && BigInt(mm)-BigInt(rm)===row.gap &&
      BigInt(mm)-BigInt(rr)===data.online,"trace endpoint");
    return recording;
  }
  function caseCheck(view,after,tag,card) {
    const {rule,missed,witness}=card;
    const order=view.decision.orders[rule], seats=S.chosen(view,rule,5), item=view.rows[missed];
    const isTarget=i=>view.observations[i].target, inScene=i=>view.rows[i].scene===item.scene;
    const cell=i=>inScene(i) && view.rows[i].flag;
    const local=order.filter(inScene), inCell=order.filter(cell), group=seats.filter(cell);
    const quota=seats.filter(inScene);
    check(rule===(tag==="largest_control"?S.control:S.primary) && card.block===view.index &&
      !seats.includes(missed) && isTarget(missed) && item.flag && item.scene===card.scene &&
      item.step===card.step && S.grids[item.map]===card.map && card.rank===order.indexOf(missed)+1 &&
      card.scene_rank===local.indexOf(missed)+1 && card.seats===seats.length,"case choice");
    check(card.scene_seats===quota.length && card.scene_targets===local.filter(isTarget).length &&
      card.scene_hits===quota.filter(isTarget).length && card.cell_seats===group.length &&
      card.cell_targets===inCell.filter(isTarget).length && card.cell_hits===group.filter(isTarget).length &&
      card.scene_extra_needed===card.scene_rank-quota.length,"case counts");
    check(card.quota===(card.scene_targets>quota.length && card.scene_hits===quota.length) &&
      card.ordering===(group.length>=card.cell_targets) && (!["quota","ordering"].includes(tag) || card[tag]),
      "case type");
    const pick=group.filter(i=>!isTarget(i)).at(-1)??seats.filter(i=>!inScene(i)&&!isTarget(i)).at(-1)??
      seats.at(-1)??null;
    check(pick===witness,"case counterpart");
    trace(view,after,missed);
    if (witness!==null) {
      check(isTarget(witness)===card.selected_target && cell(witness)===card.same_cell &&
        card.direct_swap_net===1-Number(isTarget(witness)),"selected case");
      trace(view,after,witness);
    }
  }
  function search(view,largest) {
    const target=i=>view.observations[i].target;
    function offer(key,item) {
      const score=[base.abs(view.observations[item.id].online),item.denominator];
      if (!largest[key] || Q.compare(score,largest[key])>0) largest[key]=score;
    }
    const old=S.chosen(view,S.control,5), fresh=S.chosen(view,S.primary,5);
    for (const item of view.rows) {
      if (!target(item.id)) continue;
      if (!old.includes(item.id)) offer("largest_control",item);
      if (fresh.includes(item.id)) continue;
      offer("largest_primary",item);
      const goals=view.rows.filter(v=>v.scene===item.scene && target(v.id)).length;
      const local=fresh.filter(i=>view.rows[i].scene===item.scene);
      if (goals>local.length && local.every(target)) offer("quota",item);
      if (goals<=local.filter(i=>view.rows[i].flag).length) offer("ordering",item);
    }
  }
  function inferenceRow(view) {
    const target=i=>view.observations[i].target;
    return [view.allocation.seats[5],view.observations.filter(row=>row.target).length,
      ...S.four.map(rule=>view.decision.selected[rule][5].filter(target).length)];
  }
  async function verify(input,after,progress=async()=>{},drawProgress=async()=>{}) {
    const rows=[];
    const tally=totals(), n=input.blocks.length, largest={}, seen={};
    check(Q.exactKeys(after.examples.cards,"largest_control,largest_primary,ordering,quota"),"example keys");
    for (let j=0;j<n;j++) {
      const decision=await S.rank(await S.allocate(input,j));
      const view=join(decision,after.blocks[j]);
      accumulate(tally,view);
      rows.push(inferenceRow(view));
      search(view,largest);
      for (const k of cases) {
        const card=after.examples.cards[k];
        if (card && card.block===j) {
          caseCheck(view,after,k,card);
          seen[k]=[base.abs(view.observations[card.missed].online),view.rows[card.missed].denominator];
        }
      }
      if ((j+1)%16===0 || j+1===n) await progress(j+1,n);
    }
    for (const k of cases) check(largest[k] ? seen[k] && Q.compare(largest[k],seen[k])===0
      : after.examples.cards[k]===null,"largest eligible case");
    match(tally,after,input);
    const engine=typeof module==="object" && module.exports?require("./quota_bootstrap.js"):QuotaBootstrap;
    tally.recomputed=await engine.verify(rows,after.stats.bootstrap,S.sha,drawProgress);
    return tally;
  }
  function exportBlock(input,state,rate,after) {
    const body=S.exportBlock(input,state,rate);
    check(state.observations && after.blocks[state.index],"unrevealed export");
    body.stage="revealed";
    body.receipts=after.receipts;
    body.rows.forEach(r=>{
      const value=state.observations[r.id];
      r.online=S.ratio([value.online,state.rows[r.id].denominator]);
      r.first=value.first;
      r.target=value.target;
      r.audited=value.audited;
    });
    return body;
  }
  return {cases,packet,join,totals,accumulate,match,decode,trace,caseCheck,verify,exportBlock};
};
if (typeof module === "object" && module.exports) module.exports=QuotaReveal;
