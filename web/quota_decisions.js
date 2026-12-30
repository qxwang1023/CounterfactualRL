/* Presentation of one block. Allocation and queue controls remain usable without reveal data. */
const QuotaDecisions = (Q,S,base) => {
  "use strict";
  const size=9;
  function chooseScene(part) {
    const rows=[...part.scenes];
    function weight(s) {
      return Math.abs(s.quotas.quota_flag.total-s.quotas.history_flag.total)*100+
        s.quotas.quota_flag.total*10+s.flags;
    }
    return rows.sort((a,b)=>weight(b)-weight(a))[0].scene;
  }
  function meter(state,v,f,part) {
    const {t,n,rule,number,level}=f;
    const {m,k}=part;
    const selected=state.decision?S.chosen(state,v.rule,v.rate):[];
    const ticks=state.rows.map(r=>{
      let type=r.eligible?"eligible":"out";
      if (state.decision) {
        if (selected.includes(r.id)) type="seat";
      } else if (r.flag) type="flag";
      return `<i class="${type}"></i>`;
    }).join("");
    const legend=state.decision?rule(v.rule)+t(" · 高亮入选"," · picks highlighted"):
      t("高亮有标记的位置","Flags highlighted");
    const spent=part.n?number(100*k/part.n,2)+"%":f.dash;
    return `<div class="meterTop"><span>${t("第 ","BLOCK ")}${S.block(v.index)}${t(" 块","")}</span>
      <span>${v.rate}% · ${level(v.rate)}</span></div>
      <div class="capacity"><strong>${k}</strong><b>${t("席","seats")}</b>
        <span>${t("从","among ")} <b>${n(part.n)}</b> ${t("个候选中选出","candidates")}</span></div>
      <div class="ticks" aria-hidden="true">${ticks}</div>
      <div class="meterKey"><span>${legend}</span><span>${t("实际","Actual")} ${spent}</span></div>`;
  }
  function matrix(state,v,f,part) {
    const {t,map,step,scene}=f;
    const corner=`<span class="corner">${t("图 / 时点","Map / step")}</span>`;
    const columns=S.range(3).map(i=>`<span class="colLabel">${step(i)}</span>`).join("");
    return corner+columns+part.scenes.map(s=>{
      const old=s.quotas.history_flag.total, fresh=s.quotas.quota_flag.total;
      const active=s.scene===v.cell;
      const truth=state.observations?state.rows.filter(r=>r.scene===s.scene && state.observations[r.id].target).length:null;
      const label=scene(s.scene)+t("，原名额 ",". Old ")+old+t("，新名额 ",", new ")+fresh+
        t("，标记 ",", flagged ")+s.flags+t("，池内总数 ",", eligible ")+s.pool+
        (truth===null?"":t("，真例 ",", targets ")+truth);
      return (s.scene%3?"":`<span class="rowLabel"><i class="mapMark map${s.map}"></i>${map(s.map)}</span>`)+
        `<button type="button" class="sceneTile ${fresh>old?"gain":fresh<old?"loss":""}" aria-label="${label}"
          data-cell="${s.scene}" aria-pressed="${active}">
          <span class="allocationDigits"><b>${old}</b><i>→</i><strong>${fresh}</strong></span>
          <small>${s.flags} / ${s.pool}${truth===null?"":`<span class="cellTruth"> · ${t("真","T")} ${truth}</span>`}</small>
        </button>`;
    }).join("");
  }
  function route(state,v,f,which) {
    const {t,small,scene}=f;
    const order=S.chosen(state,which,v.rate);
    const name=which===S.control?t("原分配","Old"):t("新分配","New");
    return `<div class="route"><strong>${name}</strong><div>${order.map((i,j)=>{
      const s=state.rows[i].scene;
      return `<button type="button" data-cell="${s}" class="routeSeat map${Math.floor(s/3)}"
        aria-pressed="${v.cell===s}" title="${j+1} · ${scene(s)}">${small(s)}</button>`;
    }).join("") || `<small>${t("本块零名额","No seats in this block")}</small>`}</div></div>`;
  }
  function allocation(state,v,f,part) {
    const {t,n,number,real,map,scene,sign,dl,table,step,note,p}=f;
    const detail=part.scenes[v.cell], a=detail.quotas.history_flag,b=detail.quotas.quota_flag;
    const old=state.w.history_flag[v.cell], smoothed=state.w.smooth_flag[v.cell];
    const relative=part.moved;
    const offered=detail.offers.map((value,index)=>{
      const inside=index<b.flags;
      const height=Number((value[0]*detail.offers[0][1]*10000n)/(value[1]*detail.offers[0][0]))/100;
      return `<div class="offerLine${inside?" inside":""}"><span>${index+1}</span>
        <div><i style="width:${height}%"></i></div><b>${number(real(value)*100,2)}</b>
        <span>${inside?t("获席","in"):t("候补","out")}</span></div>`;
    }).join("");
    const range=part.k?t("向下取整，逐块分配，余量不外借。","Round down in each block. No transfers between blocks."):
      t("取整后本块没有名额，仍保留在分析里。","No seats after rounding. This block stays in the analysis.");
    const context=t(`${part.n} 个候选中有 ${part.m} 个带标记。两种分配相差 ${relative} 个跨场景名额。`,
      `${part.m} of ${part.n} candidates flagged. ${relative} ${relative===1?"seat moves":"seats move"} between scenes.`);
    const legend=`<span>${t("原名额","Old")}</span><span aria-hidden="true">→</span><b>${t("新名额","New")}</b>`;
    const hint=t("下排为标记数 / 候选数。选一格查看该场景。","Lower row shows flagged / eligible. Select a scene for details.")+
      (state.observations?t("“真”表示真例数。"," T counts targets."):"");
    const text=`<div class="routes">${route(state,v,f,S.control)}${route(state,v,f,"quota_flag")}</div>
      <div class="sceneHead"><h3>${scene(v.cell)}</h3><span>${t("净移入","Change")} ${sign(b.total-a.total)}</span></div>
      <div class="sceneWeights">
        <span>${t("历史率","Old rate")} <b>${p(old)}</b></span>
        <span>${t("平滑率","Smoothed")} <b>${p(smoothed)}</b></span>
      </div>
      <div class="offerTitle">${t("逐席优先级 × 100","Priority per seat × 100")}</div>
      <div class="offers">${offered || `<p>${t("没有正标记，只有补位时才可能获席。","No flags here. Only fallback seats are possible.")}</p>`}</div>
      <p class="caption">${t("优先级是排序分，不能解读成这里有漏报的概率。","These scores set priorities. They do not estimate the chance of a missed effect.")}</p>`;
    const readout=[
      ["MM",t("写入模拟答案","Write model answer"),t("用 M 的后续经验","Follow M experience"),t("筛查可用","Visible")],
      ["RM",t("回放原经验","Replay source"),t("沿用同一条 M 记录","Use the same M log"),t("筛查可用","Visible")],
      ["RR",t("回放原经验","Replay source"),t("沿 R 自己的轨迹","Follow R experience"),t("复核才可用","Audit only")]
    ];
    const formula=`<h3>${t("首字母看写入，第二个字母看经验来源","First letter for the write, second for the experience")}</h3>
      <p>${t("两种写入都付模拟费。干预后走 128 步，再冻结策略，从地图起点计算成功率。",
        "Each write pays for one simulation. After 128 steps, freeze the policy and compute success from the map start.")}</p>
      ${table([t("成功率","Success"),t("首次写入","Initial update"),t("128 步","128 steps"),t("何时可见","Availability")],readout)}
      <p>${t("筛查看起来差不到 1 个百分点，真正复核却差了至少 5 个百分点，就算找到一例真漏报。两个门槛都看绝对值。",
        "A target looks less than 1 percentage point apart under replay but differs by at least 5 points online. Both tests use absolute gaps.")}</p>
      <div class="twoText"><div>
      <h3>${t("先看标记","First check the flag")}</h3>
      <p>${t("在同一条 M 经验上，分别回放两种写入。当 |MM − RM| < 1 个百分点时才进入候选池。已见 M 动作若存在兼容随机数能使另一臂选别的动作，就记为有标记。",
      "Replay both writes on M’s experience. A position enters the pool only if |MM − RM| is below 1 percentage point. The flag marks a possible action difference under draws compatible with M.")}</p>
      <p>${t("原规则按旧样本真例数 / 候选数乘标记排序。分数相同按匿名签，包括所有零分。","The old score is the historical target rate among all candidates times the flag. All ties, including zeros, follow the common ticket.")}</p>
      </div><div><h3>${t("新名额逐席递减","Diminishing priorities")}</h3>
      <p class="equation">w [1 + λ (m + 1 − 2j) / (m + 1)]</p>
      <p>${t("m 是本块该场景的标记数，j 从 1 数到 m。用 021 至 023 的真例数 T 和标记数 P 得 w = (T + 1) / (P + 16)，",
      "m counts flags in this scene and block. j runs from 1 to m. With T targets and P flags in studies 021–023, w = (T + 1) / (P + 16). ")}λ ≈ ${number(real(state.w.slope),6)}${t("。",".")}
      ${t("正标记耗尽再按匿名票序补位。","When flags run out, fill by ticket.")}</p></div></div>
      <p>${t("优先级相同先看场景签。此块顺序为","Scene ticket for equal priorities in this block")} ${state.scenes.map(i=>f.small(i)).join(" → ")}</p>
      <p>${range} ${t("5% 逐条执行 R，2% 和 10% 只按封存队列取前缀。","R is purchased separately at 5%. The 2% and 10% views use prefixes only.")}</p>`;
    return {text,formula,hint,context,legend,grid:matrix(state,v,f,part)};
  }
  function square(state,v,f) {
    const {t,rule,small}=f, results=state.observations, hits=ids=>ids.filter(i=>results[i].target).length;
    function row(key) {
      const ids=S.chosen(state,key,v.rate);
      const dots=ids.map(i=>{
        const r=state.rows[i], found=results&&results[i].target;
        const same=key.endsWith("_p") && !S.chosen(state,key.replace("_p","_flag"),v.rate).includes(i);
        const title=S.slot(i)+" · "+small(r.scene)+(same?t(" · 精排换入"," · moved in"):"");
        return `<button type="button" class="pick${same?" changed":""}${found?" hit":""}" data-ticket="${i}"
          data-method="${key}" title="${title}" aria-label="${title}" aria-pressed="${key===v.rule && v.focus===i}">
          ${S.slot(i)}${found?" ✓":""}</button>`;
      }).join("");
      return `<div class="nomination${key===v.rule?" active":""}">
        <button type="button" class="rule" data-rule="${key}" aria-pressed="${key===v.rule}">
          ${rule(key)} ${results?`<b>${hits(ids)} / ${ids.length}</b>`:""}</button>
        <div>${dots||f.dash}</div></div>`;
    }
    return S.four.map(row).join("");
  }
  function filter(state,v) {
    const active=state.decision.orders[v.rule], seen=new Set(S.chosen(state,v.rule,v.rate));
    const outside=state.rows.filter(r=>!r.eligible).map(r=>r.id);
    return [...active,...outside].filter(i=>{
      const r=state.rows[i];
      if (v.scene!=="all" && r.scene!==Number(v.scene)) return false;
      switch (v.scope) {
        case "all": return true;
        case "pool": return r.eligible;
        case "marked": return r.flag;
        case "outside": return !r.eligible;
        case "selected": return seen.has(i);
        case "missed": return !!state.observations?.[i].target && !seen.has(i);
        case "targets": return !!state.observations?.[i].target;
        default: throw Error("quota/filter");
      }
    });
  }
  function menu(state,v,f) {
    const {t,option,rule,scene}=f;
    const choices=[["pool",t("候选","Candidates")],["selected",t("入选","Selected")],
      ["marked",t("有标记","Flagged")],["outside",t("未入池","Ineligible")],["all",t("全部位置","All positions")]];
    if (state.observations) choices.splice(2,0,["targets",t("真例","Targets")],["missed",t("漏查","Missed")]);
    return {rules:Q.rules.map(key=>option(key,rule(key),v.rule)).join(""),
      scenes:option("all",t("全部场景","All scenes"),v.scene)+S.range(9).map(s=>option(String(s),scene(s),v.scene)).join(""),
      scopes:choices.map(([tag,name])=>option(tag,name,v.scope)).join("")};
  }
  function list(state,v,f) {
    const {t,p,small,gap}=f, results=state.observations;
    const ids=filter(state,v),count=ids.length;
    const pages=Math.max(1,Math.ceil(count/size));
    const page=Math.max(0,Math.min(v.page,pages-1)), active=ids.slice(page*size,(page+1)*size);
    const focus=active.includes(v.focus)?v.focus:active[0];
    const headers=[t("序","Rank"),t("匿名签","Ticket"),t("场景","Scene"),t("标记","Flag"),t("单流差","M gap"),"p"];
    if (results) headers.push(t("在线差","Online"),t("真例","Target"));
    const rows=active.map(i=>{
      const detail=S.inspect(state,v.rule,v.rate,i), r=state.rows[i];
      const selected=detail.selected, found=results && results[i].target;
      return `<tr data-row="${i}" class="${focus===i?"focused":""}${selected?" paid":""}">
        <td>${r.eligible?detail.rank+1:f.dash}</td>
        <th scope="row"><button type="button" aria-pressed="${focus===i}" data-ticket="${i}"
          class="ticket">${S.slot(i)}${selected?" ◆":""}</button></th>
        <td>${small(r.scene)}</td>
        <td>${!r.eligible?f.dash:r.flag?t("有","Yes"):t("无","No")}</td>
        <td>${gap(r.gap,r)}</td><td>${r.eligible?p(state.p[i]):f.dash}</td>
        ${!results?"":`<td>${gap(results[i].online,r)}</td><td>${!r.eligible?f.dash:found?
          (selected?`<b class="positive">${t("命中","Hit")}</b>`:`<b class="negative">${t("漏查","Miss")}</b>`):
          t("否","No")}</td>`}</tr>`;
    }).join("");
    const items=count?`<div class="tableWrap" tabindex="0"><table class="casesTable">
      <thead><tr>${headers.map(x=>`<th scope="col">${x}</th>`).join("")}</tr></thead>
      <tbody>${rows}</tbody></table></div>`:
      `<p class="empty">${t("当前筛选没有位置。可改选场景或范围。","No positions here. Change the scene or filter.")}</p>`;
    return {items,count,page,pages,focus};
  }
  function describe(state,v,f,id) {
    const {t,dl,table,rule,detail,p,gap,scene}=f;
    if (id===undefined) return `<p>${t("选择一项查看入选依据。","Select a row for the decision details.")}</p>`;
    const pick=S.inspect(state,v.rule,v.rate,id);
    const r=pick.row,result=state.observations?.[id];
    const members=state.decision.orders[v.rule].filter(i=>state.rows[i].scene===r.scene);
    const seats=S.chosen(state,v.rule,v.rate).filter(i=>state.rows[i].scene===r.scene);
    const rows=[[t("场景","Scene"),scene(r.scene)],[t("单流差","M gap"),gap(r.gap,r)+t(" 点"," pp")]];
    if (r.eligible) {
      rows.push([t("规则","Rule"),rule(v.rule)],[t("队列位置","Rank"),String(pick.rank+1)],
        [t("场景名额 / 候选","Seats / scene size"),seats.length+" / "+members.length],
        [t("同标记组中排","Within flag cell"),(pick.cellPosition+1)+" / "+pick.cellSize],
        [t("分歧概率 p","Split score p"),p(state.p[id])]);
    }
    if (result) {
      rows.push([t("在线差","Online gap"),gap(result.online,r)+t(" 点"," pp")],
        [t("首次动作不同","First split"),result.first?"h = "+result.first:f.dash],
        [t("本规则 5% 实查","This rule at 5%"),S.chosen(state,v.rule,5).includes(id)?t("是","Yes"):t("否","No")],
        [t("任一规则 5% 实查","Any rule at 5%"),result.audited?t("是","Yes"):t("否","No")]);
    }
    const steps=r.eligible?r.choices.map(event=>{
      const [lag,w,m,alt,a]=event;
      const {common,compatible}=base.count(r.step,event,false);
      const mask=x=>S.range(w).filter(j=>x&(1<<j)).join(",");
      return [lag,mask(m),mask(alt),a,p([compatible-common,compatible])];
    }):[];
    const formula=r.eligible?
      `<p>${t("给定已见的 M 动作，至少一次分歧的概率。每行列出两个最佳动作集合、所选动作和该步分歧概率。动作从 0 编号，h 从 1 计步。",
        "The chance of at least one split given M’s observed actions. The rows show two greedy sets, the observed action and the conditional split probability at that step. Actions start at index 0 and h starts at step 1.")}</p>
      ${steps.length?table(["h","MM","RM",t("选","Act"),t("分歧","Split")],steps):
        `<p>${t("128 步内没有不同菜单。","No changed menu over 128 steps.")}</p>`}
      <p class="fraction">p = ${S.ratio(state.p[id])}</p>`:"";
    const exact=[`MM − RM = ${S.ratio([r.gap,r.denominator])}`];
    if (result) exact.push(`MM − RR = ${S.ratio([result.online,r.denominator])}`);
    const status=!r.eligible?t("未入池","Outside pool"):pick.selected?t("入选","Selected"):t("未入选","Not selected");
    let verdict="";
    if (!r.eligible) verdict=t("单流差绝对值达到 1 点，排在抽查池外。","The absolute M gap reached 1 pp. This position is outside the pool.");
    else if (result) verdict=result.target?
      (pick.selected?t("这次命中了真漏报。","A missed effect was found."):t("这条规则错过了真漏报。","This rule missed a target.")):
      t("该位置在线绝对差未达到 5 点。","The absolute online gap is below 5 pp.");
    else if (S.four.includes(v.rule)) verdict=t(
      `标记状态相同的这一组有 ${pick.cellSeats} 席。精排只在这组内按 p 换人。`,
      `This scene and flag group has ${pick.cellSeats} ${pick.cellSeats===1?"seat":"seats"}. Refinement reorders only this group by p.`);
    else verdict=t("名额按当前对照规则的完整队列取前缀。","The selected control uses a prefix of its committed order.");
    return `<div class="sceneHead"><h3>${t("匿名签 ","Ticket ")}${S.slot(id)}</h3><strong>${status}</strong></div>
      ${dl(rows)}<p class="explain">${verdict}</p>
      ${detail(t("精确值与动作菜单","Exact values and menus"),formula+exact.map(x=>`<p class="fraction">${x}</p>`).join(""))}`;
  }
  function movements(state,v,f) {
    Q.check(state.observations && state.decision,"outcomes required");
    const {t,dash,small,table,rule,sign}=f;
    const target=i=>state.observations[i].target;
    const seats=S.four.map(name=>S.chosen(state,name,v.rate));
    const old=seats[0], fresh=seats[3];
    const targets=state.rows.filter(r=>target(r.id)).map(r=>r.id);
    const gained=targets.filter(i=>fresh.includes(i) && !old.includes(i)).length;
    const lost=targets.filter(i=>!fresh.includes(i) && old.includes(i)).length;
    const union=Array.from(new Set([...targets,...seats.flat()])).sort((a,b)=>Number(target(b))-Number(target(a))||a-b);
    const heading=t(`本块 ${v.rate}% · 真例 ${targets.length}，增获 ${gained}，丢失 ${lost}`,
      `This block at ${v.rate}% · ${targets.length} targets, ${gained} gained, ${lost} lost`);
    function explain(i) {
      if (!target(i)) return dash;
      if (fresh.includes(i)) return t("命中","Hit");
      if (!fresh.length) return t("本块无席","No seat in block");
      const row=state.rows[i];
      const scene=fresh.filter(j=>state.rows[j].scene===row.scene);
      if (!scene.length) return t("场景无席","No seat in scene");
      const group=scene.filter(j=>state.rows[j].flag===row.flag);
      if (!group.length) return t("同组无席","No seat in group");
      if (group.every(target)) return t("同组席全命中","All group picks hit");
      return t("同组可换人","Swap possible in group");
    }
    const rows=union.map(i=>{
      const button=`<button type="button" data-ticket="${i}" data-method="${S.primary}" data-change="row"
        class="ticket" aria-pressed="${i===v.focus}">${S.slot(i)}</button>`;
      const choices=seats.map(ids=>ids.includes(i)?target(i)?
        `<b class="positive">${t("命中","Hit")}</b>`:t("选中","Picked"):dash);
      return [button,small(state.rows[i].scene),target(i)?t("是","Yes"):t("否","No"),...choices,explain(i)];
    });
    const desc=t("对照原名额抽签与新名额精排。列出本块全部真例与四种名单的并集。点击匿名签可在新名额精排下定位。",
      "Compare old tickets with new exact ranking. The table includes every target and every pick under the four rules. A ticket opens that position under new exact ranking.");
    const note=t("同组指同一场景且标记相同。若同组已选者全命中，只换顺序也不能增加命中数。这里用揭示后的真值看可改善的空间。",
      "A group has the same scene and flag. If all picks in that group hit, reordering alone cannot increase its hit count. This check uses revealed outcomes.");
    const intro=t("净命中 ","Net hits ")+sign(gained-lost);
    const headers=[t("匿名签","Ticket"),t("场景","Scene"),t("真例","Target"),...S.four.map(rule),t("新名额精排下","Under new exact")];
    const body=rows.length?`<p>${intro} · ${desc}</p>${table(headers,rows)}<p class="caption">${note}</p>`:
      `<p>${t("本块既无真例也无名额。","This block has neither targets nor seats.")}</p>`;
    return {heading,body,targets:targets.length,gained,lost,union};
  }
  function context(v,f) {
    return f.t("同组按匿名签或精确 p 排序。下划线表示精排换入，◆ 表示入选。单流差为 MM − RM，在线差为 MM − RR。单位为百分点，判定用精确值。",
      "Use the common ticket or exact p within each cell. Underlines mark replacements. ◆ means selected. M gap = MM − RM and online gap = MM − RR, in percentage points. Decisions use exact values.");
  }
  return {size,chooseScene,meter,allocation,square,filter,menu,list,describe,movements,context};
};
if (typeof module==="object" && module.exports) module.exports=QuotaDecisions;
