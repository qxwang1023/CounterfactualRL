/* 024 decision-side reader. This module receives no census or training IDs. */
const QuotaQueue = ((prior) => {
  "use strict";
  const rules = ["history_flag","quota_flag","updated_flag","smooth_flag","weighted_flag",
    "history_p","quota_p","updated_p","smooth_p","history_scene_p","weighted","within","random"];
  const rates = [2,5,10], cheap = rules.slice(0,5);
  const indices = length => Array.from({length}, (_, i) => i);
  const zeros = n => Array(n).fill(0);
  const hash = s => typeof s === "string" && /^[0-9a-f]{64}$/.test(s);
  function check(test, key) {
    if (!test) throw new Error("quota/" + key);
  }
  function exactKeys(value, names) {
    return !!value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).sort().join(",") === names && Object.keys(value).length === names.split(",").length;
  }
  function stable(value) {
    // Match Python's sorted JSON, including numeric-looking keys "10","2","5".
    if (Array.isArray(value)) return "[" + value.map(stable).join(",") + "]";
    if (value && typeof value === "object") {
      return "{" + Object.keys(value).sort().map(k => JSON.stringify(k)+":"+stable(value[k])).join(",") + "}";
    }
    return JSON.stringify(value);
  }
  const compare = (a,b) => {
    const x = a[0]*b[1]-b[0]*a[1];
    return x < 0n ? -1 : x > 0n ? 1 : 0;
  };
  const zero = [0n,1n];
  const multiply = (a,b) => [a[0]*b[0], a[1]*b[1]];
  function reduce(n,d) {
    let a=n, b=d;
    while (b) [a,b] = [b,a%b];
    return [n/a, d/a];
  }
  function compact(pair) {
    return pair[1] === 1n ? Number(pair[0]) : pair[0].toString(16)+"/"+pair[1].toString(16);
  }
  function weights(model) {
    check(exactKeys(model, "counts,slope") && Array.isArray(model.counts) && model.counts.length === 9
      && typeof model.slope === "string" && /^[1-9][0-9]{0,39}\/[1-9][0-9]{0,39}$/.test(model.slope), "model");
    const slope = model.slope.split("/").map(BigInt);
    check(slope[0] < slope[1], "slope");
    const row = entries => entries.map(d => {
      check(Array.isArray(d) && d.length === 3 && d.every(Number.isSafeInteger) &&
        d[0] > 0 && d[2] >= 0 && d[2] <= d[1] && d[1] <= d[0], "historical counts");
      return d.map(BigInt);
    });
    const early = row(prior.old), all = row(model.counts);
    const global = ([e,,t]) => reduce(t,e);
    const smooth = ([,p,t]) => reduce(t+1n,p+16n);
    return {history_flag:early.map(global), weighted_flag:early.map(smooth),
      updated_flag:all.map(global), smooth_flag:all.map(smooth), slope};
  }

  function permutation(text, alphabet) {
    const n=alphabet.length;
    check(typeof text === "string" && text.length === n && new Set(text).size === n, "ticket");
    const v = [...text].map(x => alphabet.indexOf(x));
    check(v.length === n && v.every(x => x >= 0), "ticket alphabet");
    return v;
  }
  function support(event) {
    // A uniform greedy choice lies in one of at most four bins. Test
    // containment with small integers. Common rational endpoints coincide
    // on the 53-bit grid for the allowed menu widths.
    const [,width,m,r,a] = event, ids = indices(width);
    const left = ids.filter(i => m & 1<<i), right = ids.filter(i => r & 1<<i);
    const i = left.indexOf(a), j = right.indexOf(a);
    return i >= 0 && (j < 0 || i*right.length < j*left.length ||
      (i+1)*right.length > (j+1)*left.length);
  }
  function precise(events, step) {
    let together=1n, observed=1n;
    for (const event of events) {
      const {common,compatible} = prior.count(step, event, false);
      if (common !== compatible) {
        together *= common;
        observed *= compatible;
      }
    }
    return reduce(observed-together, observed);
  }
  function readBlock(block) {
    check(exactKeys(block, "assignment,changes,decision,gaps,layers,random,scenes,within")
      && hash(block.assignment) && hash(block.decision), "block fields");
    const layers = block.layers;
    check(typeof layers === "string" && /^[0-8]{72}$/.test(layers)
      && indices(9).every(k => layers.split(String(k)).length === 9), "scenes");
    const changes = prior.sparse(block.changes), gaps = prior.sparse(block.gaps);
    return indices(72).map(i => {
      const scene=Number(layers[i]), map=Math.floor(scene/3), step=prior.clocks[scene%3];
      const gap = gaps.has(i) ? prior.gap(gaps.get(i), 3*map) : 0n;
      const choices = changes.get(i) ?? [];
      check(Array.isArray(choices) && choices.length <= 128 &&
        (!changes.has(i) || choices.length > 0), "menu list");
      let last=0;
      for (const event of choices) {
        check(Array.isArray(event) && event.length === 5 && event.every(Number.isInteger), "menu");
        const [h,w,m,r,a] = event;
        check(last < h && h <= 128 && 2 <= w && w <= 4 && 0 < m && m < (1<<w)
          && 0 < r && r < (1<<w) && r !== m && 0 <= a && a < w, "mask or lag");
        last=h;
      }
      const denominator=prior.denominators[map], eligible = prior.abs(gap)*100n < denominator;
      return {id:i, scene, map, step, gap, denominator, choices, eligible, flag:eligible && choices.some(support)};
    });
  }

  function marginal(w, scene, m, seat) {
    const [n,d] = w.slope, width=BigInt(m+1);
    return multiply(w.smooth_flag[scene], [d*width+n*(width-2n*BigInt(seat)),d*width]);
  }
  function allocate(codes, scenes, w) {
    // Allocate on codes and the fixed historical coefficients only.
    const pool=indices(72).filter(i => codes[i] >= 0);
    const cell = codes.map(c => Math.floor(c/2));
    const orders={}, quotas={}, seats={};
    for (const rate of rates) seats[rate]=Math.floor(pool.length*rate/100);
    const groups=indices(9).map(s => pool.filter(i => codes[i] === 2*s+1));
    const used=zeros(9), queue=[];
    while (true) {
      let winner=-1, score=null;
      for (const s of scenes) {
        if (used[s] >= groups[s].length) continue;
        const offer=marginal(w, s, groups[s].length, used[s]+1);
        if (!score || compare(offer,score)>0) {
          winner=s;
          score=offer;
        }
      }
      if (winner === -1) break;
      queue.push(groups[winner][used[winner]++]);
    }
    orders.quota_flag=queue.concat(pool.filter(i => codes[i]%2 === 0));
    for (const rule of cheap) {
      if (rule !== "quota_flag") {
        const value = i => codes[i]%2 ? w[rule][cell[i]] : zero;
        orders[rule] = [...pool].sort((a,b) => compare(value(b),value(a)) || a-b);
      }
      quotas[rule]={};
      for (const rate of rates) {
        const counts = zeros(18);
        for (const i of orders[rule].slice(0,seats[rate])) counts[codes[i]]++;
        quotas[rule][rate]=counts;
      }
    }
    return {codes, orders, seats, quotas};
  }

  function initial(input, count=1280) {
    check(exactKeys(input, "blocks,experiment,model,queues,rates,registration,rules,schema,seats,totals")
      && input.schema === "quota-sheet/1" && [input.registration,input.experiment,input.queues,input.seats].every(hash)
      && stable(input.rules) === stable(rules) && stable(input.rates) === stable(rates)
      && Array.isArray(input.blocks) && input.blocks.length === count && count > 0, "initial view");
    const t = input.totals;
    check(exactKeys(t,"budgets,eligible,flagged,positions") && t.positions === count*72
      && Number.isInteger(t.eligible) && t.eligible >= 0 && t.eligible <= t.positions
      && Number.isInteger(t.flagged) && t.flagged >= 0 && t.flagged <= t.eligible
      && exactKeys(t.budgets,"10,2,5") && rates.every(r => Number.isInteger(t.budgets[r])
        && t.budgets[r] >= 0 && t.budgets[r] <= t.eligible*r/100), "totals");
    weights(input.model);
    return input;
  }
  function assign(input, index) {
    check(Number.isInteger(index) && index >= 0 && index < input.blocks.length, "block index");
    const block = input.blocks[index], w=weights(input.model), rows=readBlock(block);
    const codes=rows.map(r => r.eligible ? 2*r.scene+Number(r.flag) : -1);
    const scenes=permutation(block.scenes,"012345678");
    const allocation=allocate(codes,scenes,w);
    return {index,block,rows,allocation,scenes,w};
  }
  function fill(order, labels, preference) {
    const queues=indices(18).map(() => []);
    for (const i of preference) queues[labels[i]].push(i);
    return order.map(i => queues[labels[i]].shift());
  }
  function rank(state) {
    const {block,rows,w,allocation} = state, {codes,seats}=allocation;
    const same=permutation(block.within,prior.alphabet), random=permutation(block.random,prior.alphabet);
    const pool = indices(72).filter(i => codes[i]>=0);
    const scenes=codes.map(k => Math.floor(k/2));
    const p=indices(72).map(() => zero), probability=[];
    for (const i of pool) {
      p[i]=precise(rows[i].choices,rows[i].step);
      check(!!p[i][0] === rows[i].flag,"support");
      if (p[i][0]) probability.push([i,compact(p[i])]);
    }
    const orders={...allocation.orders}, selected={};
    const sequence=[...pool].sort((a,b) => compare(p[b],p[a]) || a-b);
    for (const prefix of ["history","quota","updated","smooth"]) {
      const locked=orders[prefix+"_flag"];
      const order=fill(locked,codes,sequence);
      check(order.every((i,j) => codes[i] === codes[locked[j]]),"changed cell");
      orders[prefix+"_p"]=order;
    }
    orders.history_scene_p=fill(orders.history_flag,scenes,sequence);
    const weighted=i => multiply(p[i],w.weighted_flag[scenes[i]]);
    orders.weighted=[...pool].sort((a,b) => compare(weighted(b),weighted(a)) || a-b);
    orders.within=fill(orders.quota_flag,scenes,same.filter(i => codes[i]>=0));
    orders.random=random.filter(i => codes[i]>=0);
    for (const key of rules) {
      const v=orders[key];
      check(v.length === pool.length && new Set(v).size === pool.length && v.every(i => codes[i]>=0), "order");
      selected[key]=Object.fromEntries(rates.map(rate => [rate,v.slice(0,seats[rate])]));
    }
    return {...state, p, decision:{probability,orders,selected}};
  }
  return {rules,rates,cheap,check,hash,exactKeys,stable,compare,compact,initial,assign,rank,support,
    precise,marginal,readBlock,weights,denominators:prior.denominators};
})(typeof module === "object" && module.exports ? require("./screen_queue.js") : AuditQueue);

if (typeof module === "object" && module.exports) module.exports = QuotaQueue;
