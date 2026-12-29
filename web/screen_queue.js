/* Recompute the sealed queue using only signed M gaps, ordered menus and the four lotteries. */
const AuditQueue = (() => {
  "use strict";
  const alphabet = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_~.=+!*()";
  const rules = ["weighted", "random", "history", "within", "possible", "absolute",
    "split", "weighted_flag", "history_flag", "within_possible"];
  const rates = [0, 2, 5, 10, 15, 20, 25, 50, 100];
  const clocks = [1500, 3000, 4500];
  const denominators = [16n, 20n, 25n].map(n => 600n ** n);
  // Old eligible positions, positions with support, large misses.
  const old = [[557,139,22],[576,13,0],[576,1,0],[575,126,0],[564,113,7],
    [565,107,18],[576,114,0],[576,108,0],[575,96,0]];
  const Q = 2n ** 53n;
  const abs = x => x < 0n ? -x : x;
  const range = n => Array.from({length:n}, (_, i) => i);
  const integer = Number.isInteger;
  const check = (ok, reason) => { if (!ok) throw new Error("queue/" + reason); };

  function fraction(numerator, denominator = 1n) {
    let a = numerator, b = denominator;
    while (b) [a, b] = [b, a % b];
    return [numerator/a, denominator/a];
  }

  const zero = [0n, 1n];
  function compare(a, b) {
    const x = a[0]*b[1] - b[0]*a[1];
    return x < 0n ? -1 : x > 0n ? 1 : 0;
  }

  function compact([n, d]) {
    return d === 1n ? Number(n) : n.toString(16) + "/" + d.toString(16);
  }

  // Locate boundaries of the actual binary64 menu index, including the
  // rounded cut at width three. Half-open integer intervals cover [0, Q).
  function boundary(size, index) {
    let lo = 0n, hi = Q;
    while (lo < hi) {
      const mid = (lo + hi) / 2n;
      if (Math.floor(Number(mid)/Number(Q)*size) < index) lo = mid+1n;
      else hi = mid;
    }
    return lo;
  }

  const cuts = range(5).map(size => size ? range(size+1).map(j => boundary(size,j)) : []);
  const span = (menu, action) => {
    const index = menu.indexOf(action);
    return index < 0 ? [0n,0n] : cuts[menu.length].slice(index, index+2);
  };

  function count(step, event, reverse) {
    const [lag, width, m, r, action] = event;
    const legal = range(width);
    const left = legal.filter(j => m & (1 << j));
    const right = legal.filter(j => r & (1 << j));
    if (reverse && m !== r) right.reverse();
    const [a,b] = span(left, action), [c,d] = span(right, action);
    const overlap = (b < d ? b : d) - (a > c ? a : c);
    const explore = BigInt(Math.ceil(Number(Q)*Math.max(.04, .28/(1+(step+lag-1)/2000))));
    const mass = explore*(cuts[width][action+1]-cuts[width][action]);
    const common = mass + (Q-explore)*(overlap > 0n ? overlap : 0n);
    const compatible = mass + (Q-explore)*(b-a);
    check(common > 0n && common <= compatible && compatible <= Q*Q, "count");
    return {common, compatible};
  }

  function gap(text, slot) {
    check(typeof text === "string" && /^-?[1-9][0-9]{0,69}$/.test(text), "integer");
    const value = BigInt(text);
    check(abs(value) <= denominators[Math.floor(slot%9/3)], "probability");
    return value;
  }

  function sparse(rows) {
    check(Array.isArray(rows) && rows.length <= 72, "density");
    let previous = -1;
    const out = new Map();
    for (const row of rows) {
      check(Array.isArray(row) && row.length === 2, "row");
      const [index,value] = row;
      check(integer(index) && previous < index && index < 72, "position");
      previous = index;
      out.set(index, value);
    }
    return out;
  }

  function decode(line) {
    check(typeof line === "string" && line.length === 72 && new Set(line).size === 72, "lottery");
    const values = [...line].map(x => alphabet.indexOf(x));
    check(values.length === 72 && values.every(x => x >= 0), "id");
    return values;
  }

  function scores(slot, numerator, choices, horizon, reverse) {
    let prev = 0, common = 1n, compatible = 1n;
    const group = slot % 9, layout = Math.floor(group/3), step = clocks[slot%3];
    const den = denominators[layout];
    const [n, active, targets] = old[group].map(BigInt);
    const weight = fraction(targets+1n, active+16n);
    check(Array.isArray(choices) && choices.length <= horizon, "choices");
    for (const row of choices) {
      check(Array.isArray(row) && row.length === 5 && row.every(integer), "event");
      const [h,width,l,r,a] = row;
      check(h > prev && h <= horizon && width >= 2 && width <= 4 && a >= 0 && a < width
        && l > 0 && l < (1<<width) && r > 0 && r < (1<<width) && l !== r, "window");
      prev = h;
      const v = count(step, row, reverse);
      if (v.common < v.compatible) {
        common *= v.common;
        compatible *= v.compatible;
      }
    }
    const p = fraction(compatible-common, compatible);
    const flag = p[0] > 0n;
    const history = fraction(targets, n);
    const values = {split:p, weighted:fraction(p[0]*weight[0], p[1]*weight[1]), history,
      absolute:fraction(abs(numerator), den), possible:[BigInt(flag),1n], random:zero,
      weighted_flag:flag ? weight : zero, history_flag:flag ? history : zero};
    return {slot, group, layout, step, numerator, den, weight, choices, flag, values,
      eligible:abs(numerator)*100n < den};
  }

  function matched(rows, primary, lottery, byFlag) {
    const buckets = range(18).map(() => []);
    const group = i => rows[i].group + (byFlag && rows[i].flag ? 9 : 0);
    for (const i of lottery) if (rows[i].eligible) buckets[group(i)].push(i);
    return primary.map(i => buckets[group(i)].shift());
  }

  function tied(order, value) {
    const groups = [];
    for (let start=0, end; start<order.length; start=end) {
      end = start+1;
      while (end < order.length && compare(value(order[start]), value(order[end])) === 0) end++;
      if (end-start > 1) groups.push([start,end]);
    }
    return groups;
  }

  function run(input) {
    check(input && Object.keys(input).sort().join() === "choices,gaps,horizon,lotteries,reverse", "fields");
    const {horizon, reverse, lotteries} = input;
    check([16,64,128,256,512].includes(horizon) && typeof reverse === "boolean", "horizon");
    check(Array.isArray(lotteries) && lotteries.length === 4, "tickets");
    const [blind, ...draws] = lotteries.map(decode);
    const indices = range(72), anonymous = indices.map(i => blind.indexOf(i));
    const changes = sparse(input.choices), gaps = sparse(input.gaps);
    const rows = indices.map(i => {
      check(!changes.has(i) || (Array.isArray(changes.get(i)) && changes.get(i).length), "empty");
      return scores(i, gaps.has(i) ? gap(gaps.get(i), i) : 0n,
        changes.has(i) ? changes.get(i) : [], horizon, reverse);
    });
    const pool = blind.filter(i => rows[i].eligible);
    const n = pool.length;
    const k = Object.fromEntries(rates.map(r => [r, Math.floor(n*r/100)]));
    const value = (i, key) => rows[i].values[key];
    const ordered = key => pool.slice().sort((a,b) => compare(value(b,key),value(a,key))
      || anonymous[a]-anonymous[b]);
    const ids = draws.map(line => line.map(i => blind[i]));
    const primary = ordered("weighted");
    const orders = {weighted:primary, random:ids[0].filter(i => rows[i].eligible),
      within:matched(rows, primary, ids[1], false), within_possible:matched(rows, primary, ids[2], true)};
    for (const rule of ["within","within_possible"]) {
      orders[rule].forEach((id,j) => { rows[id].values[rule] = [BigInt(n-j),1n]; });
    }
    const ties = {};
    for (const rule of rules) {
      if (!orders[rule]) orders[rule] = ordered(rule);
      check(orders[rule].length === n && new Set(orders[rule]).size === n
        && orders[rule].every(i => rows[i].eligible), "order");
      ties[rule] = tied(orders[rule], i => value(i,rule));
    }
    return {rows, pool, orders, k, ties, anonymous};
  }

  // The same anonymous coordinate system as the primary Python worker.
  function decision(result) {
    const {pool, orders, k, ties, rows, anonymous} = result;
    const d = {pool:pool.map(i => anonymous[i]), k, ties, scores:{}, orders:{}, selected:{}};
    for (const rule of rules) {
      d.scores[rule] = pool.map(i => compact(rows[i].values[rule]));
      d.orders[rule] = orders[rule].map(i => anonymous[i]);
      d.selected[rule] = Object.fromEntries(rates.map(r => [r,d.orders[rule].slice(0,k[r])]));
    }
    return d;
  }

  return {run, decision, rules, rates, clocks, denominators, alphabet, old, count, gap, abs, sparse};
})();

if (typeof module === "object" && module.exports) module.exports = AuditQueue;
