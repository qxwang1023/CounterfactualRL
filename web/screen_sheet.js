/* Decision-only state and exports. This module does not accept online results. */
const AuditSheet = Q => {
  "use strict";
  const requireValue = (ok, cause) => { if (!ok) throw new Error("sheet/" + cause); };
  const keys = (obj, names) => obj && Object.keys(obj).sort().join() === names;
  const isHash = x => typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
  const ratio = ([n,d]) => d === 1n ? String(n) : n.toString()+"/"+d.toString();
  const names = ["short","medium","long"];

  function validate(data) {
    requireValue(keys(data, "blocks,rates,registration,rules,schema,seal,totals")
      && data.schema === "prospective-audit-sheet/1" && isHash(data.registration) && isHash(data.seal)
      && JSON.stringify(data.rates) === JSON.stringify(Q.rates)
      && JSON.stringify(data.rules) === JSON.stringify(Q.rules)
      && Array.isArray(data.blocks) && data.blocks.length === 512
      && keys(data.totals, "eligible,positions,seats"), "fields");
    let eligible=0, seats=0;
    for (const block of data.blocks) {
      requireValue(keys(block,"input,orders,seal") && block.input.horizon === 128 && block.input.reverse === false
        && isHash(block.seal) && Array.isArray(block.orders) && block.orders.length === Q.rules.length
        && typeof block.orders[0] === "string" && block.orders[0].length <= 72, "block");
      eligible += block.orders[0].length;
      seats += Math.floor(block.orders[0].length/10);
    }
    requireValue(eligible === data.totals.eligible && seats === data.totals.seats
      && data.totals.positions === 72*data.blocks.length, "coverage");
    return data;
  }

  function read(data, number) {
    requireValue(Number.isInteger(number) && number >= 0 && number < data.blocks.length, "number");
    const block = data.blocks[number];
    const result = Q.run(block.input);
    Q.rules.forEach((key, j) => {
      const computed = result.orders[key].map(i => Q.alphabet[i]).join("");
      requireValue(computed === block.orders[j], "rank");
    });
    return {number, ...result, seal:block.seal, study:data.seal};
  }

  function inspect(sheet, rule, rate, slot) {
    requireValue(Q.rules.includes(rule) && Q.rates.includes(rate) && Number.isInteger(slot)
      && slot >= 0 && slot < 72, "selection");
    const row = sheet.rows[slot];
    const index = sheet.orders[rule].indexOf(slot);
    const k = sheet.k[rate];
    requireValue(row.eligible === (index >= 0), "membership");
    const tie = sheet.ties[rule].find(([a,b]) => a <= index && index < b);
    return {slot, row, rank:row.eligible ? index+1 : null, k, chosen:index >= 0 && index < k,
      tie:tie ? [tie[0]+1,tie[1]] : null, boundary:Boolean(tie && tie[0] < k && k < tie[1])};
  }

  function label(slot) {
    return String.fromCharCode(65+Math.floor(slot/9));
  }

  function decision(sheet, rule, rate) {
    const rows = sheet.rows.map((r,i) => {
      const entry = inspect(sheet, rule, rate, i);
      const key = r.eligible ? r.values[rule] : null;
      return {slot:i, row:label(i), map:names[r.layout], step:r.step,
        gap_numerator:String(r.numerator), denominator:String(r.den), eligible:r.eligible,
        split_fraction:r.eligible ? ratio(r.values.split) : null, historical_weight:ratio(r.weight),
        weighted_fraction:r.eligible ? ratio(r.values.weighted) : null,
        order_value:key ? ratio(key) : null, rank:entry.rank, tied_ranks:entry.tie,
        boundary_tie:entry.boundary, selected:entry.chosen, unequal_menus:r.choices.map(v=>v.slice())};
    });
    const order = sheet.orders[rule];
    return {schema:"audit-decision/1", block:sheet.number, global_commitment:sheet.study,
      queue_commitment:sheet.seal, horizon:128, rule, nominal_percent:rate,
      pool:sheet.pool.length, seats:sheet.k[rate], selection:order.slice(0,sheet.k[rate]),
      menu_fields:["lag","width","M_mask","RM_mask","M_action_index"], rows};
  }

  return {validate, read, inspect, decision, ratio, label, names};
};

if (typeof module === "object" && module.exports) module.exports = AuditSheet;
