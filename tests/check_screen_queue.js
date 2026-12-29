/* Check every anonymous queue field using the no-DOM JavaScript implementation. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const crypto = require("node:crypto");
const screen = require("../web/screen_queue.js");

function canonical(item) {
  if (Array.isArray(item)) return "[" + item.map(canonical).join(",") + "]";
  if (typeof item !== "object" || item === null) return JSON.stringify(item);
  // Explicitly sort decimal-string keys lexicographically as in Python.
  return "{" + Object.keys(item).sort()
    .map(key => JSON.stringify(key) + ":" + canonical(item[key])).join(",") + "}";
}

function hash(item) {
  return crypto.createHash("sha256").update(canonical(item), "utf8").digest("hex");
}

function synthetic() {
  assert.equal(new Set(screen.alphabet).size, 72);
  const letters = screen.alphabet;
  const packet = {choices:[], gaps:[], horizon:128, reverse:false, lotteries:Array(4).fill(letters)};
  const result = screen.run(packet);
  assert.equal(result.pool.length, 72);
  assert.deepEqual(result.ties.weighted, [[0,72]]);
  assert.equal(result.k[10], 7);
  const den = screen.denominators[0];
  const edges = {...packet, gaps:[[0,String(den/100n)], [1,String(1n-den/100n)]]};
  assert.equal(screen.run(edges).rows[0].eligible, false);
  assert.equal(screen.run(edges).rows[1].eligible, true);

  const history = Array.from({length:100}, (_,i) => [1+i,2,1,2,0]);
  const almost = screen.run({...packet, choices:[[0,history.slice(1)],[9,history]]});
  const [a,b] = almost.rows[0].values.split;
  const [c,d] = almost.rows[9].values.split;
  assert(a < b && c < d && a*d < c*b);
  assert.equal(almost.orders.weighted[0], 9);
  for (const data of [{seed: 17}, {RR:[]}, {gaps:[[0,1]]}, {gaps:[[2,"0"]]},
    {choices:[[0,[[129,2,1,2,1]]]]}, {choices:[[1,[[7,3,1,2,0,1]]]]},
    {choices:[[0,[]]]}, {lotteries:Array(4).fill("x".repeat(72))}]) {
    assert.throws(() => screen.run({...packet, ...data}), /queue/);
  }
}

function verify(tests) {
  synthetic();
  let rules = 0;
  for (const [i, item] of tests.entries()) {
    const decision = screen.decision(screen.run(item.visible));
    assert.equal(hash(decision), item.digest, "independent queue disagreement at " + i);
    rules += Object.keys(decision.orders).length;
  }
  return {settings:tests.length, rules, budgets:rules*screen.rates.length};
}

if (require.main === module) {
  if (process.argv.includes("--wire")) {
    const test = JSON.parse(fs.readFileSync(0,"utf8"));
    console.log(JSON.stringify(verify(test)));
  } else {
    synthetic();
    console.log("Checked the browser queue on strict thresholds, hidden inputs and non-floating ties.");
  }
}
module.exports = {canonical, hash, verify};
