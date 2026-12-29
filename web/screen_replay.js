/* Independent state and buffer reconstruction for the post-reveal illustrations.
   W is the existing JavaScript KeyWorld engine. No presaved outcome is used to
   choose an action here. Recorded moves must lead to their recorded endpoints. */
const AuditReplay = (W,Q,S) => {
  "use strict";
  const check=(ok,key)=>{ if (!ok) throw new Error("trace/"+key); };
  const same=W.same;
  const object=([x,y,key,door,latch,left,status])=>({x,y,key,door,latch,left,status});
  const vector=s=>[s.x,s.y,s.key,s.door,s.latch,s.left,s.status];
  const sourceStep=(now,slot)=>now-(now-1-slot)%2048;

  function walk(board,trace) {
    const {ticket,frames,states,step}=trace;
    const initial=vector(W.initial(board));
    const resume=dest=>dest[6]==="live" ? dest : initial;
    function transition(src,action,dst,pay=null) {
      check(src.length===7 && dst.length===7 && src[6]==="live" && src[5]>0,"origin");
      const change=W.step(board,object(src),action);
      check(change.event!=="invalid" && same(vector(change.after),dst),"destination");
      if (pay!==null) check(change.reward===pay,"reward");
      return [src,action,dst];
    }
    const full=([a,b,c,d])=>transition(a,b,d,c);
    const compact=([a,b,c])=>transition(states[a],b,states[c]);
    function identity(n,slot,inserted) {
      check(Number.isInteger(slot) && slot>=0 && slot<Math.min(n,2048)
        && sourceStep(n,slot)===inserted,"physical-slot");
    }
    identity(step,ticket.slot,ticket.inserted);
    const factual=full(ticket.real), source=full(ticket.original), answer=full(ticket.proposed);
    check(same(source[0],answer[0]) && source[1]!==answer[1],"first-simulation");
    const start=resume(factual[2]);
    check(same(start,ticket.resume) && ticket.reset===(factual[2][6]!=="live"),"first-reset");
    check(step!==ticket.inserted || same(factual,source),"first-history");
    const buffers=[0,1].map(()=>new Map([[step,factual],[ticket.inserted,source]]));
    let current=[start,start];
    const path={first:null,apart:0,reunion:null,real:0,simulated:0,sources:0,resets:[0,0]};
    check(frames.length===128 && trace.profiles.length===129,"length");
    for (const [j,frame] of frames.entries()) {
      const h=j+1, now=step+h, [slot,inserted]=frame;
      check(frame.length===8,"columns");
      identity(now,slot,inserted);
      const records=frame.slice(2).map(compact);
      for (const side of [0,1]) {
        const row=buffers[side];
        const [real,original,proposal]=[records[side],records[2+side],records[4+side]];
        check(same(current[side],real[0]),"continuity");
        row.set(now,real);
        if (inserted<step && !row.has(inserted)) row.set(inserted,original);
        check(same(row.get(inserted),original),"cached-experience");
        check(same(original[0],proposal[0]) && original[1]!==proposal[1],"simulation");
        if (inserted<step) check(same(records[2],records[3]),"prefix");
        if (real[2][6]!=="live") path.resets[side]++;
      }
      if (path.first===null && records[0][1]!==records[1][1]) path.first=h;
      current=[resume(records[0][2]),resume(records[1][2])];
      if (!same(...current)) path.apart++;
      else if (path.apart && path.reunion===null) path.reunion=h;
      if (!same(records[0],records[1])) path.real++;
      if (!same(records[2],records[3])) path.sources++;
      if (!same(records[4],records[5])) path.simulated++;
      if (same(records[2],records[3])) check(same(records[4],records[5]),"common-proposals");
    }
    check(trace.first.action===path.first && same(trace.changes,
      [path.apart,path.reunion,path.real,path.simulated,path.sources]),"path-summary");
    return path;
  }

  function checkProfile(row,y,trace) {
    const d=BigInt(trace.denominator);
    check(row.den===d && same(trace.choices,row.choices) && S.ratio(row.values.split)===trace.p,"prefix");
    for (const [h,point] of trace.profiles.entries()) {
      const a=point.map(BigInt);
      check(a.length===4 && a.every(v=>v>=0n && v<=d),"range");
      const [mm,mr,rm,rr]=a;
      if (y.first===null || h<y.first) check(mm===mr && rm===rr,"pre-split");
      if (h===128) {
        check(mm-rm===row.numerator && mm-rr===y.n,"endpoints");
        for (const [key,v] of [["direct",mm-rm],["paths",rm-rr],["online",mm-rr]]) {
          const e=trace.explanation[key];
          check(BigInt(e.numerator)===v && BigInt(e.positive)+BigInt(e.negative)===v,"contributions");
          if (e.leading) {
            const a=e.leading;
            check(BigInt(a.prefix_count)*BigInt(a.suffix_difference)===BigInt(a.numerator),"leading");
          }
        }
      }
    }
  }

  function distribution(row,c) {
    let hits=0, n=0, previous=null, negative=0, total=0n;
    for (const [raw,v] of c.distribution) {
      const delta=BigInt(raw);
      check(Q.abs(delta)<=row.den && Number.isInteger(v) && v>0
        && (previous===null || delta>previous),"draw");
      previous=delta;
      n+=v;
      total+=delta*BigInt(v);
      if (Q.abs(delta)*20n>=row.den) {
        hits+=v;
        if (delta<0n) negative+=v;
      }
    }
    let splits=0;
    for (const [lag,v] of Object.entries(c.first)) {
      check(Number.isInteger(+lag) && String(+lag)===lag && +lag>=1 && +lag<=128
        && Number.isInteger(v) && v>0,"redraw-lag");
      splits+=v;
    }
    check(c.p===S.ratio(row.values.split) && n===4096 && c.trials===n && hits===c.hits
      && hits<=c.splits && c.splits<=n && c.splits===splits && c.hit_fraction===hits/n
      && c.negative===negative && c.positive===hits-negative && c.distinct===c.distribution.length
      && BigInt(c.minimum)===BigInt(c.distribution[0][0]) && BigInt(c.maximum)===previous
      && Math.abs(c.mean_pp-100*Number(total)/Number(row.den)/n)<1e-10,"redraw");
  }

  function singleStep(board,row,y,trace,a) {
    const lags=a.changing_lags, first=a.first_label_change;
    const count=v=>Number.isInteger(v) && v>=0 && v<=128;
    check(count(a.variable_actions) && Array.isArray(lags) && a.variable_labels===lags.length
      && lags.length<=a.variable_actions && lags.every((v,i)=>count(v) && v>(lags[i-1] || 0))
      && count(a.minimum_for_same_actions) && (a.minimum_for_same_actions===0)===(y.first===null)
      && BigInt(a.no_split_gap)===row.numerator,"one-step");
    check(/^[0-9a-f]+\/[0-9a-f]+$/.test(a.flip_exact_hex),"one-step-format");
    const [n,d]=a.flip_exact_hex.split("/").map(x=>BigInt("0x"+x));
    check(d>0n && (lags.length ? n>0n && 128n*n<BigInt(lags.length)*d : n===0n)
      && (first===null)===(lags.length===0),"one-step-mass");
    if (!first) return;
    const [source,action]=trace.frames[lags[0]-1][3];
    const delta=BigInt(first.delta);
    check(first.lag===lags[0] && action===first.original && first.original!==first.other
      && W.step(board,object(trace.states[source]),first.other).event!=="invalid"
      && Q.abs(delta)<=row.den && (20n*Q.abs(delta)>=row.den)!==y.target,"one-step-label");
  }

  function verify(data,review) {
    const {examples,conditional,oneStep,maps}=review.report;
    const checked={};
    for (const [key,item] of Object.entries(examples.cases)) {
      const {block,slot,trace}=item;
      const sheet=S.read(data,block);
      const row=sheet.rows[slot], y=review.records[block][slot];
      check(key===block+"/"+slot && row.eligible && trace.map===S.names[row.layout]
        && trace.step===row.step && item.target===y.target && item.eligible===sheet.pool.length
        && y.first===trace.first.action,"position");
      const entry=S.inspect(sheet,"weighted",10,slot);
      check(entry.rank===item.rank && same(entry.tie || [entry.rank,entry.rank],item.equal_ranks)
        && same(sheet.k,item.slots),"rank");
      for (const rule of Q.rules) check(item.chosen[rule]===S.inspect(sheet,rule,10,slot).chosen,"selected");
      checked[key]=walk(maps[trace.map],trace);
      checkProfile(row,y,trace);
      distribution(row,conditional[key]);
      singleStep(maps[trace.map],row,y,trace,oneStep[key]);
    }
    check(Object.keys(checked).length===Object.keys(conditional).length
      && Object.keys(checked).length===Object.keys(oneStep).length,"roster");
    return checked;
  }
  return {walk,verify,checkProfile,distribution};
};

if (typeof module === "object" && module.exports) module.exports=AuditReplay;
