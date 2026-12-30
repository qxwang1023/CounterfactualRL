/* Cross-runtime audit of 024's paired block inference. No library or external input.
 * Reproduce the registered integer-seeded MT sequence, including rejected words.
 * Sort exact ratios by integer cross-products. Interpolate only the endpoints.
 */
const QuotaBootstrap = (() => {
  "use strict";
  const draws=20000, seed=60502431;
  const labels=["primary","allocation_at_lottery","allocation_at_p","ordering_at_old",
    "ordering_at_new","interaction"];
  const check=(v,why)=>{if (!v) throw new Error("quota/bootstrap "+why);};
  const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  const exact=(x,y)=>x===y || (Number.isFinite(x) && Number.isFinite(y) && Math.abs(x-y)<=5.01e-10);

  // MT19937, one unsigned 32-bit key as used for the registered Python integer.
  function generator(key) {
    check(Number.isInteger(key) && key>=0 && key<2**32,"key");
    return keyed([key]);
  }
  function keyed(words) {
    check(Array.isArray(words) && words.length>0 && words.length<=624 &&
      words.every(k=>Number.isInteger(k) && k>=0 && k<2**32),"word vector");
    const state=new Uint32Array(624);
    state[0]=19650218;
    const mix=(x,a)=>Math.imul(x^(x>>>30),a);
    for (let j=1;j<624;j++) state[j]=mix(state[j-1],1812433253)+j;
    let i=1;
    for (const [iterations,multiplier] of [[624,1664525],[623,1566083941]]) {
      for (let t=0;t<iterations;t++) {
        state[i]=(state[i]^mix(state[i-1],multiplier))+(iterations===624?words[t%words.length]+t%words.length:-i);
        if (++i===624) {state[0]=state[623];i=1;}
      }
    }
    state[0]=0x80000000;
    let index=624;
    function word() {
      if (index===624) {
        for (let j=0;j<624;j++) {
          const x=(state[j]&0x80000000)|(state[j===623?0:j+1]&0x7fffffff);
          state[j]=state[j<227?j+397:j-227]^(x>>>1)^((x&1)?0x9908b0df:0);
        }
        index=0;
      }
      let a=state[index++];
      a^=a>>>11;
      a^=(a<<7)&0x9d2c5680;
      a^=(a<<15)&0xefc60000;
      return (a^(a>>>18))>>>0;
    }
    function choose(n) {
      check(Number.isInteger(n) && n>0 && n<2**31,"block count");
      // Take bit_length(n) high bits, rejecting out-of-range results.
      const shift=Math.clz32(n);
      return ()=>{
        let j=word()>>>shift;
        while (j>=n) j=word()>>>shift;
        return j;
      };
    }
    return {word,choose};
  }

  function difference([,,a,b,c,d]) {return [d-a,c-a,d-b,b-a,d-c,d-c-b+a];}
  const fraction=(n,d)=>{
    check(d>0n,"denominator");
    let u=n<0n?-n:n, v=d;
    while (v) [u,v]=[v,u%v];
    return {ratio:d===u?String(n/u):String(n/u)+"/"+String(d/u),value:Number(n)/Number(d),n};
  };
  const compare=(x,y)=>{
    for (let j=0;j<6;j++) if (x[0][j]!==y[0][j]) return x[0][j]-y[0][j];
    return 0;
  };

  function validate(rows) {
    check(Array.isArray(rows) && rows.length>0 && rows.length<=1280,"row count");
    const total=[0,0,0,0,0,0];
    for (const row of rows) {
      check(Array.isArray(row) && row.length===6 && row.every(Number.isInteger) &&
        row[0]>=0 && row[0]<=3 && row[1]>=0 && row[1]<=72 &&
        row.slice(2).every(v=>v>=0 && v<=Math.min(row[0],row[1])),"per-block counts");
      for (let i=0;i<6;i++) total[i]+=row[i];
    }
    return total;
  }
  async function resample(rows,progress) {
    const n=rows.length, pick=generator(seed).choose(n), hist=new Map();
    const seats=new Uint8Array(n), goals=new Uint8Array(n), hits=new Uint8Array(4*n);
    rows.forEach((row,i)=>{
      seats[i]=row[0];
      goals[i]=row[1];
      for (let j=0;j<4;j++) hits[i*4+j]=row[2+j];
    });
    let omitted=0;
    for (let trial=0;trial<draws;trial++) {
      if (trial%400===0) await progress(trial,draws);
      let k=0,g=0,a=0,b=0,c=0,d=0;
      for (let s=0;s<n;s++) {
        const i=pick(), q=4*i;
        k+=seats[i];g+=goals[i];
        a+=hits[q];b+=hits[q+1];c+=hits[q+2];d+=hits[q+3];
      }
      if (!k) omitted++;
      const row=[k,g,a,b,c,d], code=row.join(",");
      const bin=hist.get(code);
      if (bin) bin[1]++;
      else hist.set(code,[row,1]);
    }
    await progress(draws,draws);
    return {table:Array.from(hist.values()).sort(compare),omitted};
  }

  // Each score is numerator / seats with multiplicity. At 1,280 blocks,
  // 100 * (2 * 3 * 1280) * (3 * 1280) fits exactly in binary64 integers.
  function percentile(values,size,part) {
    check(Number.isInteger(part) && part>=0 && part<=200 && size>0,"quantile");
    const offset=(size-1)*part, low=Math.floor(offset/200), remainder=offset%200;
    const high=low+Number(remainder>0);
    let past=0, first;
    for (const item of values) {
      past+=item[2];
      if (past>low && !first) first=item;
      if (past>high) {
        const [a,b]=first.map(BigInt), [c,d]=item.map(BigInt), w=BigInt(remainder);
        return fraction((200n-w)*a*d+w*c*b,200n*b*d);
      }
    }
    throw new Error("quota/bootstrap quantile coverage");
  }

  function checkIntervals(row,values,valid,tail,defined) {
    const level=tail===5?"95":"99", ci=row["ci"+level];
    check(ci && ci.valid===valid,"effective draws");
    let direction="undefined";
    if (!valid) {
      check(ci.exact===null && ci.limits===null,"empty interval");
    } else {
      const ends=[tail,200-tail].map(q=>percentile(values,valid,q));
      check(same(ends.map(v=>v.ratio),ci.exact),"exact endpoints");
      check(Array.isArray(ci.limits) && ci.limits.length===2 &&
        ends.every((end,i)=>exact(end.value,ci.limits[i])),"display endpoints");
      if (defined) direction=ends[0].n>0n?"positive":ends[1].n<0n?"negative":"inconclusive";
    }
    check(row[level==="95"?"direction":"direction99"]===direction,"direction");
  }

  function estimates(total,table,omitted,results) {
    check(same(Object.keys(results).sort(),labels.slice().sort()),"effect names");
    const contrasts=table.filter(([row])=>row[0]).map(([row,times])=>[row[0],difference(row),times]);
    const valid=contrasts.reduce((n,v)=>n+v[2],0);
    check(valid+omitted===draws,"draws");
    const observed=difference(total), defined=total[0]>0 && total[1]>0;
    labels.forEach((tag,j)=>{
      const net=observed[j], result=results[tag];
      const point=total[0]?fraction(BigInt(100*net),BigInt(total[0])):null;
      check(result.net===net && result.exact===(point?.ratio??null) &&
        exact(result.per_100,point?.value??null),"point estimate");
      const ratios=contrasts.map(([k,ns,m])=>[100*ns[j],k,m]);
      ratios.sort((x,y)=>x[0]*y[1]-x[1]*y[0]);
      checkIntervals(result,ratios,valid,5,defined);
      if (j) checkIntervals(result,ratios,valid,1,defined);
    });
  }

  async function verify(rows,registered,sha,progress=async()=>{}) {
    const totals=validate(rows);
    check(registered.draws===draws && registered.seed===seed && same(totals,registered.totals),"registration");
    check(await sha(JSON.stringify(rows))===registered.rows,"row identity");
    const {table,omitted}=await resample(rows,progress);
    check(omitted===registered.zero_seat_draws &&
      await sha(JSON.stringify(table))===registered.resampling,"draw identity");
    estimates(totals,table,omitted,registered.estimates);
    return {blocks:rows.length,draws,valid:draws-omitted,intervals:11,rows:registered.rows,
      resampling:registered.resampling};
  }
  return {verify,generator,keyed,validate,percentile,resample,estimates};
})();
if (typeof module==="object" && module.exports) module.exports=QuotaBootstrap;
