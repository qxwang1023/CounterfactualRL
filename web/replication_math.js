/* The complete-step reader and exports have no DOM dependency. */
const Replication = (() => {
  "use strict";
  const abs = Math.abs;
  const cells = ["MM", "MR", "RM", "RR"];
  const effects = ["D", "FM", "FR", "F", "E", "abs_EM", "abs_ER", "abs_E"];
  const fields = ["sample", "map", "seed", "t", "h", "scope", "scheduled", ...cells,
    ...effects, "large", "screen_F", "screen_FM", "screen_FR"];

  function measure(row) {
    const [mm, mr, rm, rr] = row;
    const D = mm-rr, FM = mm-rm, FR = mr-rr;
    const F = (FM+FR)/2, E = D-F;
    return {D, FM, FR, F, E, abs_EM: abs(D-FM), abs_ER: abs(D-FR), abs_E: abs(E)};
  }

  function classify(d, f, cut) {
    if (abs(d) >= cut) {
      if (abs(f) < cut) return "miss";
      return d*f < 0 ? "reversal" : "same";
    }
    return abs(f) >= cut ? "false_alarm" : "neither";
  }

  const contains = (bouts, h) => bouts.some(([a,b]) => a <= h && h <= b);
  const caught = (path, p) => p.horizons.some(h => contains(path.bouts, h));
  const initial = (data, lang="zh", cohort="022") => ({
    lang, cohort, key: data.cohorts[cohort].examples.largest, h: data.plan.primary
  });
  const address = v => "#" + [v.lang, v.cohort, v.key, v.h].join("/");

  function route(data, hash) {
    if (!hash || hash === "#") return initial(data);
    const [lang, cohort, name, seed, t, time, ...tail] = hash.replace(/^#/, "").split("/");
    const key = [name, seed, t].join("/");
    if ((lang === "zh" || lang === "en") && (cohort === "022" || cohort === "021") &&
        Object.hasOwn(data.cohorts[cohort].events, key) && !tail.length &&
        /^(0|[1-9][0-9]{0,2})$/.test(time) && Number(time) <= 512 &&
        (data.curves[key] || data.plan.horizons.includes(Number(time)))) {
      return {lang, cohort, key, h: Number(time)};
    }
    return {...initial(data, lang === "en" ? "en" : "zh"), invalid: true};
  }

  function expand(path, pool) {
    const out = [];
    for (const changes of path.steps) {
      if (Number.isInteger(changes)) {
        out.push(out[changes]);
        continue;
      }
      const row = [];
      for (let i=0; i<changes.length; i+=2) {
        const until = changes[i+2] ?? 513;
        for (let h=changes[i]; h<until; h++) row.push(pool[changes[i+1]]);
      }
      out.push(row);
    }
    return out;
  }

  function point(p, y, h, path) {
    const metrics = measure(y);
    const scheduled = p.horizons.includes(h);
    const screens = ["F", "FM", "FR"].map(key => classify(metrics.D, metrics[key], p.material));
    const large = path ? contains(path.bouts,h) : metrics.abs_E >= p.tail;
    return {h, y, scheduled, metrics, screens, large};
  }

  function track(data, view) {
    const event = data.cohorts[view.cohort].events[view.key];
    const path = data.curves[view.key];
    const p = data.plan;
    const columns = path && expand(path, data.pool);
    const times = path ? Array.from({length:513}, (_, h) => h) : p.horizons;
    const rows = times.map(h => {
      const slot = p.horizons.indexOf(h);
      // Use the original four reported observations at the common checkpoints.
      const y = slot < 0 ? columns.map(v => v[h]) : event.y[slot];
      return point(p, y, h, path);
    });
    return {key:view.key, scope:path?.scope ?? "sparse", times, rows, event, path};
  }

  function cohortRows(data, cohort) {
    const sample = data.cohorts[cohort], plan = data.plan;
    const slot = plan.horizons.indexOf(plan.primary);
    const rows = [];
    for (const seed of sample.seeds) for (const map of plan.maps) for (const t of plan.interventions) {
      const key = [map,seed,t].join("/");
      const path = data.curves[key];
      const entry = sample.events[key];
      const outcome = point(plan, entry.y[slot], plan.primary, path);
      const {D, FM, FR} = outcome.metrics;
      const blind = abs(D) >= plan.tail && Math.max(abs(FM),abs(FR)) <= plan.tolerance;
      const severe = abs(D) >= plan.tail && outcome.screens[0] === "miss";
      const lost = path?.scope === "planned" && path.bouts.length > 0 && !caught(path, plan);
      rows.push({seed, map, t, key, ...outcome, blind, severe, lost, scope:path?.scope ?? "sparse"});
    }
    return rows.sort((a,b) => b.metrics.abs_E-a.metrics.abs_E);
  }

  function filterRows(rows, mode) {
    const rules = {
      all: () => true, tail: r => r.large, blind: r => r.blind, severe: r => r.severe,
      miss: r => r.screens[0] === "miss", reversal: r => r.screens[0] === "reversal",
      false_alarm: r => r.screens[0] === "false_alarm", lost: r => r.lost,
      missM: r => r.screens[1] === "miss", missR: r => r.screens[2] === "miss"
    };
    return rows.filter(rules[mode]);
  }

  function group(rows, map, t) {
    const selected = rows.filter(r => (!map || r.map === map) && (!t || r.t === t));
    const abs_E = selected.reduce((s,r) => s+r.metrics.abs_E, 0)/selected.length;
    return {n:selected.length, top:selected[0].key, tail:selected.filter(r => r.large).length, abs_E};
  }

  function exportRows(cohort, rows) {
    const lines = [fields.join(",")];
    for (const row of rows) {
      const {key, h, scope, scheduled, y, metrics, large, screens} = row;
      lines.push([cohort, ...key.split("/"), h, scope, Number(scheduled), ...y,
        ...effects.map(k => metrics[k]), Number(large), ...screens].join(","));
    }
    return lines.join("\r\n")+"\r\n";
  }

  // This table always uses the original preselected subset. Historical and extra
  // illustration paths must never be pooled with it, even when the reader switches samples.
  const timingFields = ["sample","map","seed","t","first_action_split","first_state_split",
    "first_state_rejoin","ever","caught","missed","first_high","first_below_after_high",
    "high_steps","spells","longest_observed","right_censored","peak_h","peak_abs_E",
    "four_peak_h","four_peak_abs_E","peak_loss","path_sha256"];
  function timingRow(data,key) {
    const path = data.curves[key];
    if (path?.scope !== "planned") throw new RangeError("Key outside the preselected timing subset");
    const columns = expand(path,data.pool);
    const gap = h => measure(columns.map(ys => ys[h])).abs_E;
    const dense = gap(path.peak), sparse = gap(path.sparse);
    const action = data.cohorts["022"].events[key].first[data.fields.first.indexOf("action")];
    const lengths = path.bouts.map(([a,b]) => b-a+1);
    const ever = lengths.length>0, captured = caught(path,data.plan);
    const end = path.bouts[0]?.[1];
    return ["022",...key.split("/"),action,path.state.split,path.state.rejoin,
      Number(ever),Number(captured),Number(ever && !captured),path.bouts[0]?.[0] ?? null,
      end<512 ? end+1 : null,lengths.reduce((a,b) => a+b,0),lengths.length,Math.max(0,...lengths),
      Number(path.bouts.some(pair => pair[1]===512)),path.peak,dense,path.sparse,sparse,
      Math.max(0,dense-sparse),path.sha256];
  }

  function exportTiming(data) {
    const lines = [timingFields.join(",")];
    for (const key of Object.keys(data.curves).sort()) {
      if (data.curves[key].scope === "planned") lines.push(timingRow(data,key).join(","));
    }
    return lines.join("\r\n")+"\r\n";
  }

  function diagnostic(data, view) {
    if (view.cohort !== "022" || view.h !== data.plan.primary) return null;
    const {fields, rows, components_sha256} = data.diagnostics;
    return {h:view.h, components_sha256, ...Object.fromEntries(fields.map((k,i) => [k,rows[view.key][i]]))};
  }

  function exportCase(data, view, record) {
    const {key, event, path, scope, rows} = record;
    const {lang, cohort, h} = view;
    const [layout, seed, t] = key.split("/");
    const source = data.cohorts[cohort];
    return {
      schema:"paid-write-timeline/1", sample:cohort, key, h, scope, address:address(view),
      layout, seed:Number(seed), t:Number(t), map:data.maps[layout], event,
      language:lang, source_summary_sha256:data.summary, design_sha256:source.design,
      observations_sha256:source.observations,
      probability_units:"0 to 1", difference_units:"probability difference, multiply by 100 for pp",
      threshold_units:"probability", fields:data.fields, plan:data.plan,
      selected:rows[record.times.indexOf(h)], diagnostic:diagnostic(data,view),
      curve:path ? {sha256:path.sha256, scope:path.scope, state:path.state, bouts:path.bouts,
        peak:path.peak, sparse:path.sparse, first:path.first} : null,
      observations:rows
    };
  }

  return {measure, classify, contains, caught, initial, route, address, expand,
    point, track, cohortRows, group, filterRows, exportRows, exportCase, diagnostic, fields, cells, effects,
    exportTiming, timingRow, timingFields};
})();
if (typeof module !== "undefined" && module.exports) module.exports = Replication;
