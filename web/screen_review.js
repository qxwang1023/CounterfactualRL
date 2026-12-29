/* Run only on explicit reveal. Independently count the sealed seats and
   targets using integer thresholds and ratios on a common denominator. */
const AuditReview = (Q, S) => {
  "use strict";
  const check = (ok, name) => { if (!ok) throw new Error("review/"+name); };
  const integer = Number.isInteger;
  const scale = Array.from({length:72},(_,i)=>BigInt(i+1)).reduce((a,b)=>a*b,1n);
  const expected = (seats,targets,pool) => pool ? BigInt(seats*targets)*(scale/BigInt(pool)) : 0n;
  const cheap = ["history","possible","absolute","weighted_flag","history_flag"];
  const percent = (a,b) => b ? 100*(a/b) : null;
  const almost = (a,b) => a === b || (Number.isFinite(a) && Number.isFinite(b) && Math.abs(a-b)<1e-10);
  const times = count => Array.from({length:count},()=>0);
  const zeros = names => Object.fromEntries(names.map(k=>[k,0n]));

  function reveal(sheet,record) {
    check(Object.keys(record).sort().join() === "difference,first", "outcome");
    const delta = Q.sparse(record.difference), lags = Q.sparse(record.first);
    return sheet.rows.map((r,i) => {
      const n = delta.has(i) ? Q.gap(delta.get(i),i) : 0n;
      const first = lags.has(i) ? lags.get(i) : null;
      if (lags.has(i)) {
        check(integer(first) && first >= 1 && first <= 128, "clock");
        const item = r.choices.find(row => row[0] === first);
        check(item && r.flag, "split");
        const bit = Q.count(r.step,item,false);
        check(bit.common < bit.compatible, "support");
      } else {
        check(n === r.numerator,"matched-actions");
      }
      const target = r.eligible && Q.abs(n)*100n >= r.den*5n;
      return {first,n,target};
    });
  }

  function totals() {
    return {eligible:0, targets:0, seats:0,
      counts:zeros([...Q.rules,"uniform","same_stratum","same_support"])};
  }

  // At each budget the primary prefix fixes the stratum counts. Pay one
  // stratum expectation for each seat, including repeated draws in a group.
  function accumulate(bins,sheet,y) {
    const positive = y.map(row=>Number(row.target));
    const targets = positive.reduce((a,b)=>a+b,0);
    const n = sheet.pool.length, pool = times(27), good = times(27);
    const group = i => i%9;
    const bucket = i => i%9+(sheet.rows[i].flag ? 9 : 18);
    for (const i of sheet.pool) {
      for (const j of [group(i),bucket(i)]) {
        pool[j]++;
        good[j]+=positive[i];
      }
    }
    const hits = Object.fromEntries(Q.rules.map(rule=>[rule,0]));
    let same = 0n, support = 0n, j = 0;
    for (const rate of Q.rates) {
      const k = sheet.k[rate], t = bins[rate];
      while (j < k) {
        for (const rule of Q.rules) hits[rule]+=positive[sheet.orders[rule][j]];
        const i = sheet.orders.weighted[j++];
        const a = group(i), b = bucket(i);
        same+=expected(1,good[a],pool[a]);
        support+=expected(1,good[b],pool[b]);
      }
      t.eligible+=n;
      t.targets+=targets;
      t.seats+=k;
      for (const rule of Q.rules) t.counts[rule]+=BigInt(hits[rule])*scale;
      t.counts.uniform+=expected(k,targets,n);
      t.counts.same_stratum+=same;
      t.counts.same_support+=support;
    }
  }

  function reconcile(t, point, blocks) {
    const counts = t.counts, hits = Number(counts.weighted/scale);
    const keys = Object.keys(counts).filter(k=>k!=="weighted");
    const best = cheap.map(k=>counts[k]).reduce((x,y)=>x>y ? x : y);
    const winners = cheap.filter(k=>counts[k] === best);
    check(point.blocks === blocks && t.eligible === point.eligible && t.targets === point.targets
      && t.seats === point.audits && hits === point.hits && point.missed === t.targets-hits
      && winners.join() === point.best_cheap_rules.join(), "numbers");
    check(almost(point.yield_per100,percent(hits,t.seats))
      && almost(point.coverage_percent,percent(hits,t.targets))
      && almost(point.realized_budget_percent,percent(t.seats,t.eligible)), "percentages");
    check(Object.keys(point.controls).sort().join() === [...keys,"best_cheap"].sort().join(), "methods");
    for (const [key,c] of Object.entries(point.controls)) {
      const value = key === "best_cheap" ? best : counts[key];
      const [p,d=1n] = c.expected_or_observed.split("/").map(BigInt);
      check(d > 0n && scale*p === value*d, "control-fraction");
      const count = Number(value)/Number(scale);
      check(almost(count,c.hits) && almost(c.yield_per100,percent(count,t.seats))
        && almost(c.additional_per100,percent(hits-count,t.seats)), "control");
    }
  }

  function conclusion(point,intervals) {
    const range = intervals.additional_per100.uniform;
    check(integer(range.valid) && integer(range.undefined) && range.valid >= 0 && range.undefined >= 0
      && range.valid+range.undefined === 20000, "draws");
    if (!point.audits) return "no_audits";
    if (!point.targets) return "no_targets";
    if (!range.valid) return "undefined";
    check(Number.isFinite(range.low) && Number.isFinite(range.high) && range.low <= range.high, "interval");
    return range.low > 0 ? "higher" : range.high < 0 ? "lower" : "inconclusive";
  }

  // Review keeps no ordering function with access to online evidence. Every
  // order comes from S.read, which accepts only the original decision packet.
  function start(data,report) {
    const stats = report.stats;
    check(report.schema === "audit-review/1" && report.records.length === data.blocks.length
      && stats.inputs.registration === data.registration && stats.inputs.seal === data.seal, "link");
    const bins = Object.fromEntries(Q.rates.map(k => [k,totals()]));
    const records = [];
    function advance() {
      const n = records.length;
      check(n < data.blocks.length,"extra");
      const sheet = S.read(data,n);
      const rows = reveal(sheet,report.records[n]);
      records.push(rows);
      accumulate(bins,sheet,rows);
      return records.length;
    }
    function finish() {
      check(records.length === data.blocks.length, "incomplete");
      for (const k of Q.rates) reconcile(bins[k],stats.curve[k],records.length);
      reconcile(bins[10],stats.primary,records.length);
      check(stats.decision === conclusion(stats.primary,stats.intervals), "decision");
      return {report,records};
    }
    return {advance,finish};
  }

  function observed(sheet,view,review) {
    const base = S.decision(sheet,view.rule,view.rate);
    const rows = review.records[sheet.number].map(({n,first,target},slot)=>({
      slot, online_numerator:String(n), first_different_action:first, target
    }));
    return {schema:"audited-block/1", decisions:base, outcomes:rows,
      online_commitment:review.report.stats.inputs.outcomes,
      units:"signed success fractions with the same denominators as decisions",
      separately_audited:view.rate === 10};
  }
  return {start, observed, reveal, totals, accumulate, reconcile, conclusion};
};

if (typeof module === "object" && module.exports) module.exports = AuditReview;
