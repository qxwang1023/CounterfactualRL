/* Post-decision examples. The navigator uses only replayed, recorded steps. */
const QuotaExamples=(Q,S,R,world)=>{
  "use strict";
  const head=(key,t)=>({
    quota:t("名额不足","Scene shortage"),ordering:t("层内排序","Within-cell miss"),
    largest_primary:t("新规则最大漏报","Largest new miss"),largest_control:t("原规则最大漏报","Largest old miss")
  }[key]);
  const meaning=(key,t)=>({
    quota:t("只看新规则。这个场景的真例比席位多，已选者全部命中，或一席也没有。",
      "Under the new rule, targets outnumber seats in this scene. Either all chosen candidates were targets or none were chosen."),
    ordering:t("只看新规则。同一场景的正标记名额足以覆盖本组真例，却仍漏掉了这个位置。",
      "Under the new rule, the flagged group had enough seats for its targets, yet a target was missed."),
    largest_primary:t("新名额加精排遗漏的真例中，在线绝对差最大的一个。",
      "The largest absolute online gap missed by new quotas with exact ranking."),
    largest_control:t("原名额抽签遗漏的真例中，在线绝对差最大的一个。",
      "The largest absolute online gap missed by the historical rule.")
  }[key]);
  const action=(a,t)=>({N:t("向北","North"),S:t("向南","South"),W:t("向西","West"),E:t("向东","East"),
    WAIT:t("等待","Wait"),PICK:t("取钥匙","Pick up"),OPEN:t("开门","Open")}[a]??"—");
  const status=(s,t)=>({live:t("进行中","Live"),won:t("到达终点","Goal"),jammed:t("卡锁","Jammed"),
    timeout:t("超时","Timeout")}[s]??"—");
  function read(after,input,v) {
    const card=after.examples.cards[v.example];
    if (!card) return null;
    const view=R.join(Q.rank(Q.assign(input,card.block)),after.blocks[card.block]);
    const role=v.role==="witness" && card.witness!==null?"witness":"missed";
    const position=card[role];
    const recording=after.examples.traces[card.block+"/"+position];
    return {card,view,role,position,recording,board:after.boards[recording.map]};
  }
  function positionTable(data,f) {
    const {card,view,role}=data, {t,p,gap,scene}=f;
    return ["missed","witness"].map(type=>{
      const j=card[type];
      const title=type==="missed"?t("漏掉的真例","Missed target"):t("已选对照","Selected witness");
      if (j===null) return `<div class="empty">${t("该块没有可对照的入选者。","No selected witness in this block.")}</div>`;
      const r=view.rows[j], y=view.observations[j], rank=view.decision.orders[card.rule].indexOf(j)+1;
      return `<button type="button" class="casePosition" data-role="${type}" aria-pressed="${type===role}">
        <span class="roleTitle">${title}<b>${S.slot(j)}</b></span>
        <strong>${scene(r.scene)}</strong>
        <span>${t("队列第 ","Rank ")}${rank} · p ${p(view.p[j])}</span>
        <span>${t("单流差","M gap")} ${gap(r.gap,r)} · ${t("在线差","Online")} ${gap(y.online,r)} ${t("点","pp")}</span>
        <span class="switchHint">${type===role?t("下方正在查看","Showing below"):t("查看轨迹 →","View path →")}</span>
      </button>`;
    }).join("");
  }
  function grid(board,before,after,arm,actionName,t) {
    const cell=27, mid=v=>v*cell+16;
    const tiles=[];
    for (const [y,line] of board.grid.entries()) for (const [x,symbol] of Array.from(line).entries()) {
      if (symbol==="#") continue;
      const cx=mid(x), cy=mid(y);
      const color=symbol==="G"?"#ddf2e6":symbol==="D"?"#fae9c8":symbol==="A"||symbol==="B"?"#faeddd":"#fefefe";
      const label=symbol==="."?"":symbol==="D"&&before.door?"✓":symbol;
      tiles.push(`<rect x="${cx-12.5}" y="${cy-12.5}" width="25" height="25" rx="4" fill="${color}" stroke="#c2ced4"/>
        <text x="${cx}" y="${cy+4}" text-anchor="middle" font-size="12" font-weight="700" fill="#435e67">${label}</text>`);
    }
    const x=mid(before.x), y=mid(before.y), a=mid(after.x), b=mid(after.y);
    const color=arm==="M"?"#08665e":"#b1431e";
    const moved=x!==a || y!==b;
    const previous=moved?`<path d="M${x} ${y} L${a} ${b}" stroke="${color}" stroke-width="3" stroke-linecap="round"/>
      <circle cx="${x}" cy="${y}" r="5.5" stroke="${color}" stroke-width="2.5" fill="white"/>`:"";
    const alt=arm+" · "+actionName+` (${before.x}, ${before.y}) → (${after.x}, ${after.y})`;
    return `<svg class="keyMap" viewBox="0 0 194 194" role="img" aria-label="${alt}">
      <rect width="194" height="194" rx="9" fill="#e6eef1"/>${tiles.join("")}${previous}
      <circle cx="${a}" cy="${b}" r="10" fill="${color}"/>
      <text x="${a}" y="${b+4}" text-anchor="middle" font-size="12" font-weight="700" fill="white">${arm}</text></svg>`;
  }
  function armPanel(data,f,arm,lag) {
    const {recording,board}=data,{t,safe}=f;
    const frame=lag?recording.frames[arm][lag-1]:null;
    const [start,a,reward,end]=frame?frame[0]:[recording.source.resume,null,null,recording.source.resume];
    const before=R.decode(start), after=R.decode(end);
    const acted=lag?action(a,t):t("写入后","After write");
    const simulated=action(lag?frame[3]:recording.source[arm==="M"?"proposed":"original"][1],t);
    const info=lag?t("模拟动作","Simulated"):arm==="M"?t("写答案","Write answer"):t("回放原经验","Replay source");
    return `<article class="arm arm${arm}">${grid(board,before,after,arm,acted,t)}
      <div><h4>${arm} · ${acted}</h4>
      <p>${t("钥匙","Key")} ${safe(after.key||"—")} · ${t("余步","Steps left")} ${after.left}</p>
      <p>${t("门","Door")} ${after.door?t("开","open"):t("关","closed")} · ${status(after.status,t)}</p>
      ${lag?`<p>${t("奖励","Reward")} ${f.number(reward,2)}</p>`:""}
      <p>${info} · ${simulated}</p></div></article>`;
  }
  function timeline(data,f,lag) {
    const {t,table,detail,number}=f;
    const rows=data.recording.timeline, den=Q.denominators[data.view.rows[data.position].map];
    const values=rows.map(([h,m,mr,rm,r])=>[h,f.p([BigInt(m),den]),f.p([BigInt(mr),den]),
      f.p([BigInt(rm),den]),f.p([BigInt(r),den]),f.precise([BigInt(m)-BigInt(r),den])]);
    return detail(t("复算时点的四格成功率","Four success rates at measured checkpoints"),
      table(["h","MM","MR","RM","RR",t("在线差 · 点","Online · pp")],values)+
      f.note(t("首字母是分叉时写入的更新，第二字母是提供后续经验的一臂。各时点冻结后从地图起点以 ε = 0.02 评估。只有 h = 128 用于主结果。",
        "The first letter selects the update and the second supplies subsequent experience. Evaluate a frozen policy from the start at ε = 0.02. Only h = 128 enters the primary result."))+
      `<p class="fraction">${t("轨迹摘要","Trajectory digest")} · ${data.recording.trajectory}</p>`);
  }
  function frame(data,f,lag) {
    const {recording,board}=data,{t}=f;
    const changed=lag>0 && recording.frames.M[lag-1][0][1]!==recording.frames.R[lag-1][0][1];
    const description=!lag?t("干预写入刚完成","Immediately after intervention"):
      lag===recording.first?t("动作首次不同","First different action"):
      changed?t("本步动作不同","Actions differ"):t("本步动作相同","Same action");
    const measured=recording.timeline.find(v=>v[0]===lag);
    const den=Q.denominators[data.view.rows[data.position].map];
    const value=measured?t("本时点在线差 ","Online gap ")+
      f.precise([BigInt(measured[1])-BigInt(measured[4]),den])+t(" 点"," pp"):
      t("此时点未评估成功率","No success-rate measurement here");
    return `<div class="lagLabel"><b>h = ${lag}</b><span class="${changed?"negative":""}">${description}</span><span>${value}</span></div>
      <div class="arms">${armPanel(data,f,"M",lag)}${armPanel(data,f,"R",lag)}</div>`;
  }
  function path(data,f,lag) {
    const {t}=f,{recording}=data;
    const low=recording.first;
    const state=low?t(`首次分歧 h = ${low}`,`First split h = ${low}`):
      t("128 步内动作相同","No action split in 128 steps");
    const marks=recording.frames.M.map((v,j)=>{
      const changed=v[0][1]!==recording.frames.R[j][0][1];
      return `<i class="${changed?"diverged":""}"></i>`;
    }).join("");
    const jumps=recording.timeline.map(([h])=>
      `<button type="button" data-lag="${h}" aria-pressed="${h===lag}">${h}</button>`).join("");
    return `<div class="pathControl">
      <div class="panelHead"><h3>${S.slot(data.position)} · ${t("干预后的 128 步","128 steps after the write")}</h3>
        <span class="firstTag">${state}</span></div>
      <div class="traceScrub">
        <button type="button" id="lagPrev" data-shift="-1" aria-label="${t("上一步","Previous step")}">−</button>
        <div class="track"><div aria-hidden="true" class="actionTrack">${marks}</div>
          <input type="range" id="lag" min="0" max="128" step="1" value="${lag}" aria-label="${t("干预后步数","Steps after intervention")}"></div>
        <button type="button" id="lagNext" data-shift="1" aria-label="${t("下一步","Next step")}">+</button>
      </div>
      <div class="jumps actionMarks"><small>${t("已评估的 h","Measured h")}</small>${jumps}
        ${low?`<button type="button" data-lag="${low}" class="jumpSplit">${t("回到首次分歧","First split")}</button>`:""}
      </div>
      <div id="currentFrame" aria-live="polite">${frame(data,f,lag)}</div>
      <p class="caption">${t("橙色刻度表示动作不同。空心点是移动前，字母圆点是移动后。每次终局的下一步重新从 S 出发。",
        "Orange ticks mark action differences. The open dot precedes a move and the letter marks the destination. A new episode starts at S after each terminal step.")}
        ${t("门 D 需要钥匙 ","Door D requires key ")}${data.board.target}${t("。G 是终点。",". G is the goal.")}</p>
      ${timeline(data,f,lag)}</div>`;
  }
  function render(after,input,v,f) {
    const {t,n,rule,dl}=f, cards=after.examples.cards;
    const title=`<div class="panelHead"><div>
      <div class="eyebrow">${t("5% · 普查后选例","5% · POST-CENSUS EXAMPLES")}</div>
      <h2>${t("为什么漏掉它？","Why was it missed?")}</h2></div>
      <a href="#overview">${t("主结果","Main result")}</a></div>
      <p>${t("各类取在线绝对差最大的例子。并列时按块号和原位置取最早者。一处可能出现在多个类别。",
      "Each category takes the largest absolute online gap. Break ties by block, then original position. A case can appear twice.")}</p>
      <div class="segments caseTabs">${R.cases.map(tag=>`<button type="button" data-example="${tag}"
        aria-pressed="${tag===v.example}">${head(tag,t)}${cards[tag]?"":t(" · 无"," · none")}</button>`).join("")}</div>
      <p class="caseReason">${meaning(v.example,t)}</p>`;
    const data=read(after,input,v);
    if (!data) return title+`<p class="empty">${t("本样本没有符合该定义的漏报。","No miss in this sample meets this definition.")}</p>`;
    const {card}=data;
    const dist=card.witness===null?"":card.same_cell?t("入选者来自同场景同标记组。","The witness is from the same flagged cell."):
        t("入选者来自其他组。若名额不同，仅更改组内排序不能实现这次交换。","The witness is from another cell. A cross-cell swap would change quotas.");
    const swap=card.witness===null?"":card.direct_swap_net?
      t("事后直接交换能多命中 1 例。","This exchange would gain one hit in hindsight."):
      t("入选者也是真例，直接交换不会增加命中。","The witness is also a target. Exchanging them would leave the count unchanged.");
    const lag=v.lag??data.recording.first??0;
    return title+`<div class="exampleFacts">
      <p><b>${t("块 ","Block ")}${S.block(card.block)}</b> · ${rule(card.rule)} · ${n(card.seats)} ${t("席","seats")}</p>
      <button type="button" id="goCase">${t("在名单中定位 →","Show in queue →")}</button></div>
      <div class="casePicks">${positionTable(data,f)}</div>
      <div class="caseCounts">${dl([[t("此场景席位 / 真例","Scene seats / targets"),card.scene_seats+" / "+card.scene_targets],
        [t("正标记席位 / 真例","Flagged seats / targets"),card.cell_seats+" / "+card.cell_targets],
        [t("场景内排名","Rank in scene"),card.scene_rank]])}</div>
      <p class="caption">${dist} ${swap} ${t("对照优先取同组最后一个未命中者，其次取其他场景最后一个未命中者，否则取最后一席。","Choose the last non-target in the same cell, then the last non-target from another scene, then the final pick.")}</p>
      ${path(data,f,lag)}`;
  }
  return {read,frame,render,head,meaning};
};
if (typeof module==="object" && module.exports) module.exports=QuotaExamples;
