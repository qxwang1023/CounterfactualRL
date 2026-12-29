/* Small DOM helpers. Keep data in text nodes, including the explanatory menus. */
const AuditDOM = document => {
  "use strict";
  const get = id => document.getElementById(id);
  const set = (id, value) => { get(id).textContent = String(value); };
  const node = (tag, content, cls="") => {
    const e = document.createElement(tag);
    if (content !== undefined && content !== null) e.append(content);
    if (cls) e.className = cls;
    return e;
  };
  const p = (s, cls) => node("p",s,cls);
  const title = (s, tag="h3") => node(tag,s);
  const text = (label, value) => {
    const line = p(label);
    line.append(node("code",value));
    return line;
  };
  const definition = pairs => {
    const list = node("dl");
    for (const [label,value] of pairs) list.append(node("dt",label), node("dd",String(value)));
    return list;
  };
  const control = (label, id, handler) => {
    const button = node("button",label);
    button.type = "button";
    if (id) button.id = id;
    button.addEventListener("click",handler);
    return button;
  };
  function options(id, pairs, value) {
    const list = get(id);
    list.replaceChildren(...pairs.map(([k,label]) => {
      const option = node("option",label);
      option.value = k;
      return option;
    }));
    list.value = String(value);
  }
  function section(label, ...content) {
    const el = node("details",node("summary",label));
    el.append(...content);
    return el;
  }
  function table(label, keys, rows, active=-1) {
    const t = node("table",node("caption",label));
    const tr = t.createTHead().insertRow();
    for (const key of keys) {
      const th = node("th",key);
      th.scope = "col";
      tr.append(th);
    }
    const body = t.createTBody();
    rows.forEach((row,i)=>{
      const line = body.insertRow();
      if (active === i) line.className = "current";
      row.forEach((value,j)=>{
        const cell = node(j ? "td" : "th",value);
        if (j === 0) cell.scope = "row";
        line.append(cell);
      });
    });
    const overflow = node("div",t,"scroll");
    overflow.tabIndex = 0;
    overflow.setAttribute("role","region");
    overflow.setAttribute("aria-label",label);
    return overflow;
  }
  return {get, set, node, title, p, definition, text, control, table, section, options};
};

const AuditGrid = (Q, S, F, dom) => {
  "use strict";
  const {get, set, node, p, text, table, definition, options} = dom;
  const buttons = [];

  function create() {
    const rows = get("cells");
    for (let seed=0; seed<8; seed++) {
      const row = rows.insertRow();
      const heading = node("th",S.label(seed*9));
      heading.scope = "row";
      row.append(heading);
      for (let j=0; j<9; j++) {
        const cell = row.insertCell();
        const b = node("button");
        b.type = "button";
        b.dataset.slot = seed*9+j;
        b.setAttribute("aria-controls","inspect");
        cell.append(b);
        buttons.push(b);
      }
    }
    options("block",Array.from({length:512},(_,i)=>[i,String(i).padStart(3,"0")]),0);
    options("rate",Q.rates.map(r=>[r,r+"%"]),10);
  }

  function translate(view) {
    const {maps,L,rule} = F.words(view.lang);
    options("rule",Q.rules.map(k=>[k,rule(k)]),view.rule);
    get("prevBlock").setAttribute("aria-label",L("前一块","Previous block"));
    get("nextBlock").setAttribute("aria-label",L("后一块","Next block"));
    const head = get("matrixHead");
    head.replaceChildren();
    const top = head.insertRow(), times = head.insertRow();
    const stub = node("th",L("行","ID"));
    stub.rowSpan=2;
    stub.scope="col";
    top.append(stub);
    for (const map of maps) {
      const heading = node("th",map);
      heading.scope = "colgroup";
      heading.colSpan = 3;
      top.append(heading);
      for (const t of Q.clocks) {
        const th = node("th",t);
        th.scope = "col";
        times.append(th);
      }
    }
  }

  function legend(L, revealed, k) {
    const keys = [
      ["pick","",L("入选","Selected")+(k ? " ≤ "+k : " · 0")],
      ["","",L("未选","Skipped")],
      ["off","–",L("池外","Outside pool")]
    ];
    if (revealed) keys.push(["hit","◆",L("查到","Found")],["miss","!",L("漏掉","Missed")]);
    get("legend").replaceChildren(...keys.map(([kind,icon,label])=>{
      const mark = node("i",icon,kind);
      mark.setAttribute("aria-hidden","true");
      const item = node("span",mark);
      item.append(label);
      return item;
    }));
  }

  function paint(sheet,view,observations) {
    const {block,rule,rate,slot} = view;
    const {L,meaning,name} = F.words(view.lang);
    const k = sheet.k[rate], n = sheet.pool.length;
    get("block").value = String(block);
    get("rule").value = rule;
    get("rate").value = String(rate);
    get("prevBlock").disabled = block === 0;
    get("nextBlock").disabled = block === 511;
    set("seats",k+" / "+n);
    set("floor",L("按块向下取整","Rounded down per block"));
    set("meaning",meaning(rule));
    set("paid",rate === 10
      ? L("10% 档每个入选位置都单独跑了 128 步 R。不同规则重合的名额分别付费。",
          "At 10%, every selected position received its own 128-step R run. Overlaps were charged separately.")
      : L("本档用封存名单和全量普查做预算分析，只有 10% 档另跑入选的 R。",
          "This budget uses sealed lists and the census. Only the 10% choices received separate R runs."));
    let hits=0, targets=0;
    for (const [i,b] of buttons.entries()) {
      const r = S.inspect(sheet,rule,rate,i);
      const target = observations && observations[i].target;
      const tags = [name(i)];
      if (r.rank) tags.push(L("全块第 "+r.rank+" 名","Rank "+r.rank+" across this block"),
        r.chosen ? L("入选","Selected") : L("未选","Skipped"));
      else tags.push(L("池外","Outside pool"));
      if (target) {
        targets++;
        if (r.chosen) hits++;
        tags.push(r.chosen ? L("查到目标","Target found") : L("漏掉目标","Target missed"));
      }
      b.className = !r.rank ? "off" : r.chosen ? (target ? "pick hit" : "pick") : target ? "miss" : "";
      b.textContent = r.rank ?? "–";
      b.tabIndex = i === slot ? 0 : -1;
      b.setAttribute("aria-current",String(i === slot));
      b.setAttribute("aria-label",tags.join(" · "));
      b.title = tags.join(" · ");
    }
    legend(L,!!observations,k);
    get("blockResult").hidden = !observations;
    set("blockResult",observations ? L(
      "本块有 "+targets+" 处目标。选中 "+hits+" 处，漏掉 "+(targets-hits)+" 处。",
      "This block has "+targets+" targets. Found "+hits+" and missed "+(targets-hits)+".") : "");
    inspect(sheet,view,observations);
  }

  function menus(row,L) {
    const visible = (width, mask) => Array.from({length:width},(_,i)=>i+1)
      .filter(k=>mask & (1<<(k-1))).join(" ");
    const rows = row.choices.map(item=>{
      const [lag,width,m,r,a] = item;
      const {common,compatible} = Q.count(row.step,item,false);
      return [lag,visible(width,m),visible(width,r),a+1,F.percent([compatible-common,compatible])];
    });
    if (!rows.length) return [p(L("128 步中，两张表的最佳动作列表始终相同。",
      "Both tables have the same best-action list throughout all 128 steps."))];
    return [
      table(L("最佳动作列表不同的步","Steps with unequal best-action lists"),
        ["h","M","RM",L("已选","Took"),L("分歧","Split")],rows),
      p(L("按合法动作顺序从 1 编号。“已选”是 M 记录的动作。分歧列给出当步 1 − c/m，前提是之前都没分开。",
          "Numbered from 1 in legal order. Took is the actual M action. Split gives 1 − c/m at that step, conditional on no earlier split."))
    ];
  }

  function explainTie(r,rule,L) {
    if (!r.rank) return L("该位置不满足 |Fₘ| < 1 点，所有方法都跳过。",
      "This position fails |Fₘ| < 1 pp. All rules skip it.");
    if (rule === "within" || rule === "within_possible") {
      return L("这个名额按主规则的分组次序抽签，不按个体分数排序。",
        "This draw follows the primary group sequence. No individual scores order these draws.");
    }
    if (rule === "random") return L("全池等权，不放回抽签。","Equal weights. Drawn without replacement.");
    if (!r.tie) return L("该名次没有同分候选。","No other candidate has this exact score.");
    const span = r.tie.join("–");
    return L("第 "+span+" 名精确同分。"+(r.boundary ? "名额在这里用完，抽签决定去留。" : "同分组未跨过入选线。"),
      "Ranks "+span+" tie exactly. "+(r.boundary ? "A draw breaks the tie at the cutoff." : "The tie stays on one side of the cutoff."));
  }

  function inspect(sheet,view,observations) {
    const {rule,rate,slot} = view;
    const {L,name,unit} = F.words(view.lang);
    const r = S.inspect(sheet,rule,rate,slot), a = r.row;
    const prior = Q.old[a.group];
    const label = !r.rank ? L("池外","Outside pool") : r.chosen ? L("入选","Selected") : L("未选","Skipped");
    set("position",name(slot));
    set("status",label);
    get("status").className = r.chosen ? "positive" : "";
    const details = [
      [L("名次 / 名额","Rank / seats"), (r.rank ?? "–")+" / "+r.k],
      [L("单流差 Fₘ","M-only gap Fₘ"),F.gap(a.numerator,a.den)+unit]
    ];
    const scores = [
      [L("分歧概率 p","Split chance p"),F.percent(a.values.split)],
      [L("历史权重 w","Past weight w"),S.ratio(a.weight)],
      [L("主分数 p × w","Primary p × w"),F.interval(a.values.weighted)]
    ];
    if (r.rank) details.push(...scores);
    if (r.rank && !["weighted","split","random","within","within_possible"].includes(rule)) {
      const value = a.values[rule];
      const score = rule === "absolute" ? F.gap(Q.abs(a.numerator),a.den).replace("+","")+unit
        : rule === "history" ? F.percent(value) : F.interval(value);
      details.push([L("当前规则分数","Active score"),score]);
    }
    const side = get("explain");
    side.replaceChildren(definition(details),p(explainTie(r,rule,L)));
    if (r.rank && !a.flag) {
      side.append(p(L("此处 p 精确为零。在原配对下，两侧动作必然相同，D = Fₘ。",
        "Here p is exactly zero. The original coupling guarantees the same actions and D = Fₘ."),"good"));
    } else if (r.rank && a.numerator === 0n) {
      side.append(p(L("单流差精确为零，两张表仍可能选不同动作。",
        "The M-only gap is exactly zero, yet actions can still differ.")));
    }
    const exact = get("fractions");
    exact.replaceChildren(text(L("Fₘ（点）","Fₘ in pp"),S.ratio([100n*a.numerator,a.den])),
      p(L("旧同层的 "+prior[0]+" 个候选中，"+prior[1]+" 个可能分歧，"+prior[2]+" 个漏报。",
        "Past stratum with "+prior[0]+" candidates, "+prior[1]+" possible splits and "+prior[2]+" targets.")));
    if (r.rank) exact.append(text("p",S.ratio(a.values.split)),text("p × w",S.ratio(a.values.weighted)));
    exact.append(...menus(a,L));
    const result = get("observed");
    result.hidden = !observations;
    result.replaceChildren();
    if (observations) {
      const y = observations[slot];
      const finding = y.target ? (r.chosen ? L("查到目标","Target found") : L("漏掉目标","Target missed")) :
        r.rank ? L("线上差不足 5 点","Under 5 pp in magnitude") : L("池外，不计入目标","Outside pool, excluded");
      const time = y.first === null ? L("128 步内动作始终一致。","Actions agree through 128 steps.")
        : L("第 "+y.first+" 步首次选了不同动作。","The first different action was at step "+y.first+".");
      result.append(p(finding,y.target ? (r.chosen ? "good" : "warn") : ""),
        p("D = "+F.gap(y.n,a.den)+unit,"decisive"),p(time));
      exact.append(text(L("D（点）","D in pp"),S.ratio([100n*y.n,a.den])));
    }
    const previous = get("cells").querySelector('button[aria-current="true"]');
    if (previous && previous !== buttons[slot]) {
      previous.tabIndex = -1;
      previous.setAttribute("aria-current","false");
    }
    buttons[slot].tabIndex = 0;
    buttons[slot].setAttribute("aria-current","true");
  }

  return {create, translate, paint, inspect, buttons};
};
