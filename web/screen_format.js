/* Display and deep links for a single blind decision. No label channel. */
const AuditFormat = (Q, S) => {
  "use strict";

  // Never print an infinitesimal positive probability as zero or a near-one
  // probability as exactly one. Decisions themselves always use integers.
  function decimal(n, d, digits=4, plus=false) {
    if (d <= 0n || !Number.isInteger(digits) || digits < 1 || digits > 8) {
      throw new Error("display/fraction");
    }
    if (n === 0n) return "0";
    const size = Q.abs(n), sign = n < 0n ? "−" : plus ? "+" : "";
    const scale = 10n ** BigInt(digits);
    const scaled = (size*scale*2n+d)/(2n*d);
    const value = x => (x/scale).toString() +
      (x%scale ? "."+(x%scale).toString().padStart(digits,"0").replace(/0+$/,"") : "");
    if (scaled === 0n) return (n < 0n ? ">" : "<") + sign + value(1n);
    if (scaled%scale === 0n && size*scale !== scaled*d) {
      // On either side of a displayed integer threshold, keep the true side.
      return (n*scale < (n < 0n ? -scaled : scaled)*d ? "<" : ">")+sign+value(scaled);
    }
    return sign+value(scaled);
  }

  function percent([n,d]) {
    return decimal(100n*n,d)+"%";
  }

  function gap(n,d) {
    return decimal(n*100n, d, 4, true);
  }

  function interval([n,d]) {
    return decimal(n,d,6);
  }

  const mapNames = [["短图","中图","长图"], ["Short","Medium","Long"]];
  const ruleNames = {
    weighted:["分歧概率 × 历史权重","Split probability × weight"],
    random:["全池随机 · 固定抽签","Uniform · fixed draw"],
    history:["历史漏报率","Historical miss rate"],
    within:["同层随机","Random within strata"],
    possible:["可能分歧","Any possible split"],
    absolute:["单流差的绝对值","Absolute M-only gap"],
    split:["分歧概率","Split probability"],
    weighted_flag:["分歧标记 × 历史权重","Split flag × weight"],
    history_flag:["分歧标记 × 历史漏报率","Split flag × historical rate"],
    within_possible:["同层同标记随机","Random within stratum and flag"]
  };
  const meanings = {
    weighted:["按 p × 历史权重从高到低选取。",
      "Rank by p times the historical weight. This is the sole primary rule."],
    random:["每块保留一次固定随机抽签。主比较用全池均匀随机的精确期望。",
      "One fixed draw per block. The primary comparison uses the exact uniform expectation."],
    history:["只看旧样本中相同地图和真实步的候选漏报率。",
      "Use the past target fraction among candidates with this map and clock."],
    within:["照主规则的顺序逐个匹配地图和真实步，在同层内随机抽取且不放回。",
      "Match the primary queue’s map and clock seat by seat. Draw without replacement in each stratum."],
    possible:["先查 p 大于零的候选，同组通过预定抽签排序。",
      "Put positive p first. Use the registered draw within each group."],
    absolute:["把 |Fₘ| 较大的候选排在前面，资格上限仍是严格小于 1 点。",
      "Larger |Fₘ| first. Only gaps strictly below 1 pp in magnitude qualify."],
    split:["只按 p 降序排列，不使用历史权重。",
      "Rank by p alone, with no historical weight."],
    weighted_flag:["把 p 换成有无可能分歧的标记，保留主规则的历史权重。",
      "Replace p by its positive indicator and keep the primary rule’s weights."],
    history_flag:["用有无可能分歧的标记乘以同层历史漏报率。",
      "Multiply the positive indicator by the historical rate in the same stratum."],
    within_possible:["逐个匹配主规则的地图、真实步和分歧标记，组内抽签且不放回。",
      "Match map, clock and split flag for each primary seat. Draw without replacement in each group."]
  };

  const defaults = lang => ({block:0, rule:"weighted", rate:10, slot:null, lang});
  function address(view) {
    const {block, rule, rate, slot, lang} = view;
    return "#b="+block+"&rule="+rule+"&k="+rate+(slot === null ? "" : "&s="+slot)+"&lang="+lang;
  }

  function route(hash, fallback="zh") {
    if (!hash || hash === "#") return defaults(fallback);
    const wrong = () => ({...defaults(fallback), invalid:true});
    if (!hash.startsWith("#") || hash.length > 120) return wrong();
    const entry = new URLSearchParams(hash.slice(1));
    if (!Array.from(entry.keys()).every(key => ["b","rule","k","s","lang"].includes(key)
        && entry.getAll(key).length === 1)) return wrong();
    const present = (name, alt) => entry.has(name) ? entry.get(name) : alt;
    const number = (name, alt) => /^(0|[1-9]\d{0,2})$/.test(present(name,"")) ? +entry.get(name)
      : entry.has(name) ? NaN : alt;
    const block = number("b",0), lang = present("lang",fallback);
    const rule = present("rule","weighted"), rate = number("k",10), slot = number("s",null);
    if (!(block >= 0 && block < 512 && ["zh","en"].includes(lang) && Q.rules.includes(rule)
        && Q.rates.includes(rate) && (slot === null || (slot >= 0 && slot < 72)))) return wrong();
    return {block, rule, rate, slot, lang};
  }

  // Rows are training seeds. A horizontal move stays in the same row.
  function move(slot, key, edge=false) {
    const col = slot%9;
    const row = slot-col;
    switch (key) {
      case "ArrowLeft": return col > 0 ? slot-1 : slot;
      case "ArrowRight": return col < 8 ? slot+1 : slot;
      case "ArrowUp": return slot >= 9 ? slot-9 : slot;
      case "ArrowDown": return slot < 63 ? slot+9 : slot;
      case "Home": return edge ? 0 : row;
      case "End": return edge ? 71 : row+8;
      default: return null;
    }
  }

  function words(lang) {
    const i = lang === "en" ? 1 : 0;
    const L = (zh,en) => i ? en : zh;
    const maps = mapNames[i], rule = key => ruleNames[key][i], meaning = key => meanings[key][i];
    const name = slot => S.label(slot)+" · "+maps[Math.floor(slot%9/3)]+" · "+Q.clocks[slot%3];
    return {L, maps, rule, meaning, name, unit:L(" 点"," pp")};
  }

  return {decimal, percent, gap, interval, defaults, address, route, move, words};
};

if (typeof module === "object" && module.exports) module.exports = AuditFormat;
