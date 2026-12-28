/* All data are embedded in this page. No remote assets or scripts are needed. */
(() => {
  "use strict";
  const R = Replication;
  const $ = id => document.getElementById(id);
  const html = (id, s) => { $(id).innerHTML = s; };
  const text = (id, s) => { $(id).textContent = s; };
  const escape = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;")
    .replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
  const data = JSON.parse($("replicationData").textContent);
  const plan = data.plan;
  const {abs, max, min, ceil} = Math;
  let view = R.route(data, location.hash);
  let current, rows, filtered, page = 0, lastWidth = -1;
  const perPage = 8;
  const L = (zh,en) => view.lang === "zh" ? zh : en;
  const sample = () => data.cohorts[view.cohort];
  const primary = () => sample().tables[plan.primary];
  const fixed = (v, n=2) => {
    const number = Math.round(abs(v)*10**n) ? v : 0;
    return number.toFixed(n).replace("-", "−");
  };
  const pp = (v, n=2) => fixed(v*100,n);
  const signed = (v,n=2) => (v*100 >= 0.5*10**(-n) ? "+" : "") + pp(v,n);
  const pct = (v,n=1) => v == null ? "—" : fixed(v*100,n)+"%";
  const num = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g,",");
  const unit = () => L("百分点","pp");
  const cut = v => abs(v) <= plan.tolerance ? "0" : abs(v)*100 < .0005 ? "≈0" : signed(v,3);
  const ci = (bounds,n=3) => bounds ? "["+bounds.map(v => pp(v,n)).join(", ")+"]" : "—";
  const count = (n,d) => d ? num(n)+" / "+num(d) : L("无分母","Undefined");
  const label = {
    short:["短图","Short"], medium:["中图","Medium"], long:["长图","Long"], all:["合计","All"],
    largest:["最大误差","Largest gap"], miss:["漏报大差异","Large online miss"],
    blind:["双流都为零","Both locks zero"], reversal:["方向相反","Opposite signs"],
    zero:["零差例","Null case"], hidden:["四点漏检","Missed by all four"],
    most_loss:["峰值损失最大","Most peak loss"],
    sparse:["仅四个时距","Four checks only"], planned:["预选密集子集","Preselected path"],
    archive:["021 历史轨迹","Historical 021 path"], illustration:["仅供举例的补图","Case-only path"],
    same:["双方达线且同向","Both material, same sign"],
    neither:["双方都不到 1 点","Both under 1 pp"], false_alarm:["只有锁流达到 1 点","Only the fixed estimate reaches 1 pp"],
    below:["区间上界低于 1 点。","The upper limit is below 1 pp."],
    above:["区间下界高于 1 点。","The lower limit is above 1 pp."],
    uncertain:["区间包含 1 点，均值是否超过它仍不确定。","The interval includes 1 pp. Which side the mean lies on remains uncertain."]
  };
  const name = k => L(...label[k]);
  const mapName = key => name(key.split("/")[0]);
  const screen = s => s === "miss" ? L("锁流漏报","Missed by fixed record") :
    s === "reversal" ? L("双方达线且反向","Both material, opposite signs") : name(s);
  const describe = key => {
    const [m,seed,t] = key.split("/");
    return name(m)+" · "+seed+" · t = "+t;
  };
  const chips = (options, selected) => options.map(([id,value]) =>
    '<option value="'+escape(id)+'"'+(id === selected ? " selected" : "")+'>'+escape(value)+'</option>').join("");
  const button = (name, val, title, active=false) =>
    '<button type="button" data-'+name+'="'+escape(val)+'" aria-pressed="'+active+'">'+escape(title)+'</button>';
  const card = (v,s) => '<div class="metric"><strong>'+v+'</strong><span>'+s+'</span></div>';
  const table = (headers, body, title, cls="") => '<table class="'+cls+'"><caption class="sr">'+
    escape(title)+'</caption><thead><tr>'+headers.map(s => '<th scope="col">'+s+'</th>').join("")+
    '</tr></thead><tbody>'+body.map(row => '<tr><th scope="row">'+row[0]+'</th>'+row.slice(1)
      .map(s => '<td>'+s+'</td>').join("")+'</tr>').join("")+'</tbody></table>';
  const dash = (v) => v == null ? "—" : v;

  function translate() {
    document.documentElement.lang = L("zh-CN","en");
    document.title = "CounterfactualRL · "+L("固定后续经验的误差","Error from fixing later experience");
    for (const el of document.querySelectorAll("[data-zh]")) el.textContent = el.dataset[view.lang];
    document.querySelector("nav").setAttribute("aria-label", L("章节","Sections"));
    $("cohorts").setAttribute("aria-label", L("训练样本","Training sample"));
    $("back").setAttribute("aria-label", L("上一个观测步","Previous observed step"));
    $("forward").setAttribute("aria-label", L("下一个观测步","Next observed step"));
    text("language", L("English","中文"));
    $("language").lang = L("en","zh-CN");
    for (const b of $("cohorts").children) {
      const id = b.dataset.cohort, size = data.cohorts[id].seeds.length;
      b.textContent = id+L(id==="022" ? " 新样本" : " 历史",id==="022" ? " New" : " Prior")+" · "+size;
      b.setAttribute("aria-pressed",id === view.cohort);
    }
    $("error").hidden = !view.invalid;
    text("error",view.invalid ? L("链接中没有可用的观测值，已显示新样本的最大误差个例。","No observation matches the link. Showing the largest new gap.") : "");
  }

  function headline() {
    const dataRow = primary(), all = dataRow.overall;
    const limits = dataRow.intervals.abs_E.ci, old = view.cohort === "021";
    html("headline",'<p class="overline">'+view.cohort+'　/　'+L("第 128 步 · 平均绝对误差","h = 128 · Mean absolute error")+
      '</p><div class="value">'+pp(all.mean.abs_E,3)+' <span>'+unit()+'</span></div>'+
      '<p class="bounds">95% '+L("配对区间","paired interval")+'　'+ci(limits)+'</p>'+
      '<p class="conclusion">'+(old ? L("这是历史对照。判断 1 点线只用 022 的新样本。","Historical comparison. Only the new 022 sample is judged against 1 pp.") : name(dataRow.decision))+
      '</p>');
    const both = ["022","021"].map(id => data.cohorts[id].tables[128]);
    const upper = max(1.2,...both.map(r => r.intervals.abs_E.ci[1]*100));
    const end = ceil(upper*2)/2;
    const x = v => (10000*v/end).toFixed(4)+"%";
    const labels = both.map((r,i) => {
      const [a,b] = r.intervals.abs_E.ci;
      const v = r.overall.mean.abs_E;
      const id = i===0 ? "022" : "021";
      return '<div class="forest-row'+(id === view.cohort ? " selected" : "")+'"><span>'+id+'</span>'+
        '<div class="track"><i class="line" style="left:'+x(.01)+'"></i><i class="segmentbar" style="left:'+x(a)+
        ';width:'+x(b-a)+'"></i><i class="dot" style="left:'+x(v)+'"></i></div>'+
        '<span class="estimate">'+pp(v,3)+' <small>'+ci([a,b])+ '</small></span></div>';
    });
    html("intervals",'<h3>'+L("均值与整种子 95% 区间","Means and whole-seed 95% intervals")+'</h3>'+
      '<p class="caption">'+L("两组样本分别计算。虚线标记 1 个百分点。","Cohorts are estimated separately. The dashed line marks 1 pp.")+'</p>'+
      '<div class="forest">'+labels.join("")+'<div class="forest-row axis"><span></span><div class="track"><span>0</span>'+
      '<span style="left:'+x(.01)+'">1</span><span>'+fixed(end,1)+'</span></div><span>'+unit()+'</span></div></div>');
    html("distribution",'<h3>'+L("哪些位置拉高了平均值？","Where does the average come from?")+'</h3>'+
      '<p class="caption">'+L(dataRow.seeds+" 颗独立训练种子，"+num(all.n)+" 个位置。",dataRow.seeds+" independent seeds across "+num(all.n)+" positions.")+'</p>'+
      '<div class="metrics">'+card(count(all.tail,all.n),L("|误差| ≥ 5 点","|Error| ≥ 5 pp"))+
      card(count(dataRow.tail_seeds,dataRow.seeds),L("有大误差的种子","Seeds with large errors"))+'</div>'+
      '<p class="small">'+L("贡献最大的是种子 ","Top seed ")+dataRow.influence.seed+
      L("，占总绝对误差的 "," contributed ")+pct(dataRow.influence.share,2)+L("。任意留一颗后范围为 "," of total absolute error. Leave-one-seed means range over ")+
      ci(dataRow.influence.limits)+" "+unit()+L("。",".")+'</p>');
    const tags = {
      D:L("在线差","Online"), FM:L("固定 M 流","Fix M"), FR:L("固定 R 流","Fix R"), F:L("对称锁流","Symmetric"),
      E:L("有符号误差","Signed error"), abs_EM:"|D − Fₘ|", abs_ER:"|D − Fᵣ|", abs_E:"|D − F|"
    };
    const tableRows = R.effects.map(k => [
      (k.startsWith("abs") ? "" : k+" · ")+tags[k],
      k.startsWith("abs") ? pp(all.mean[k],3) : signed(all.mean[k],3),
      ci(dataRow.intervals[k].ci)
    ]);
    html("signed",table([view.cohort+" · h = 128",L("均值","Mean"),L("95% 区间","95% limits")],
      tableRows,L("各估计量，单位为百分点","Estimates in percentage points"),"limits")+
      '<p class="small">'+L("全部以百分点表示。E = D − F。正负误差可以相互抵消。","In percentage points. E = D − F. Signed errors can cancel.")+'</p>');
  }

  function selection() {
    const [map,seed,t] = view.key.split("/");
    html("map",chips(plan.maps.map(m => [m,name(m)]),map));
    html("seed",chips(sample().seeds.map(s => [s,s]),Number(seed)));
    html("time",chips(plan.interventions.map(s => [s,s]),Number(t)));
    const shortcuts = Object.entries(sample().examples);
    if (view.cohort === "022") shortcuts.push(...Object.entries(data.dense.examples));
    const order = ["largest","miss","blind","reversal","hidden","most_loss","zero"];
    shortcuts.sort((a,b) => order.indexOf(a[0])-order.indexOf(b[0]));
    const unique = new Map();
    for (const [tag,key] of shortcuts) {
      if (!key) continue;
      if (!unique.has(key)) unique.set(key,[]);
      unique.get(key).push(tag);
    }
    html("examples",Array.from(unique,([key,[tag]]) =>
      button("example",tag,name(tag),view.key === key)).join(""));
    const otherLabels = unique.get(view.key)?.slice(1) ?? [];
    $("sharedExample").hidden = !otherLabels.length;
    text("sharedExample",otherLabels.length
      ? L("第 128 步，这个位置也属于"+otherLabels.map(tag => "「"+name(tag)+"」").join("和")+"。",
          "At h = 128, this case also matches "+otherLabels.map(tag => "“"+name(tag)+"”").join(" and ")+".")
      : "");
    text("scope",name(current.scope));
    const note = current.scope === "sparse"
      ? L("只保留四个观测点，点与点之间没有观测。滑块依次选择四个时距。","Four observations only. Nothing is inferred between them. The slider visits the four horizons.")
      : current.scope === "illustration"
        ? L("仅为解释选中个例补算，不进入预选轨迹的统计。","Restored for this illustration only. Excluded from the timing estimates.")
        : current.scope === "archive"
          ? L("从 021 的历史轨迹复原，未计入 022。","Restored from historical 021 records. Excluded from 022.")
          : L("按预选名单记录 0 到 512 的每个完整步。","Every complete step from 0 to 512 for a preselected seed.");
    text("pathNote",note+L(" 纵轴为 E，虚线标出 ±5 个百分点。"," The vertical axis shows E. Dashed lines mark ±5 pp."));
    $("scrub").max = current.times.length-1;
    const jumps = [];
    if (current.path) {
      const path = current.path, action = current.event.first[data.fields.first.indexOf("action")];
      if (action != null) jumps.push([action,L("首次行动分歧","First action split")]);
      if (path.state.rejoin != null) jumps.push([path.state.rejoin,L("首次状态重合","First state return")]);
      if (path.bouts.length) jumps.push([path.bouts[0][0],L("首次达 5 点","First 5 pp gap")]);
      jumps.push([path.peak,L("绝对峰值","Peak magnitude")]);
    }
    html("timeActions",jumps.map(([h,s]) => button("jump",h,s+" · "+h,h === view.h)).join(""));
    showDuration();
    describeSource();
  }

  function currentStep() {
    const i = current.times.indexOf(view.h);
    const row = current.rows[i];
    const {y, metrics:s, screens} = row;
    const titles = [L("M 后续经验","M record"),L("R 后续经验","R record")];
    const cell = j => '<td class="'+([0,3].includes(j) ? "online" : "locked")+'"><span>'+R.cells[j]+'</span>'+
      '<strong>'+pct(y[j],3)+'</strong></td>';
    html("matrix",'<table><caption class="sr">'+L("首笔写入与后续经验的四格概率","Four probabilities by write and record")+
      '</caption><thead><tr><th scope="col">'+L("写入","Write")+'</th><th scope="col">'+titles[0]+'</th><th scope="col">'+titles[1]+
      '</th></tr></thead><tbody><tr><th scope="row">'+L("M 答案","M answer")+'</th>'+cell(0)+cell(1)+
      '</tr><tr><th scope="row">'+L("R 原经验","R original")+'</th>'+cell(2)+cell(3)+'</tr></tbody></table>');
    const details = [
      ["D",L("在线差","Online"),"MM − RR",s.D],
      ["Fₘ",L("固定 M 流","Fix M"),"MM − RM",s.FM],
      ["Fᵣ",L("固定 R 流","Fix R"),"MR − RR",s.FR],
      ["F",L("对称锁流","Symmetric"),"(Fₘ + Fᵣ) / 2",s.F],
      ["E",L("误差","Error"),"D − F",s.E]
    ];
    html("effects",'<dl>'+details.map(([id,title,formula,value]) =>
      '<div><dt><b>'+id+'</b> '+title+'</dt><dd>'+formula+'</dd><dd>'+cut(value)+'</dd></div>').join("")+
      '</dl><p class="verdict'+(row.large ? " large" : "")+'">'+screen(screens[0])+
      ' · |E| = '+cut(s.abs_E).replace(/^\+/,"")+" "+unit()+'</p>'+
      (details.some(row => cut(row[3])==="≈0")
        ? '<p class="small">'+L("≈0 表示差异超过数值容差，绝对值小于 0.0005 点。导出文件保留原值。",
          "≈0 means above tolerance but below 0.0005 pp in magnitude. Exports keep the original values.")+'</p>' : ""));
    text("selection",view.cohort+"　/　"+describe(view.key)+" · h = "+view.h+
      (row.scheduled ? "" : L(" · 补充时距"," · Extra horizon")));
    if (!$("horizons").childElementCount) {
      html("horizons",plan.horizons.map(h => button("jump",h,h,h === view.h)).join(""));
    }
    for (const b of document.querySelectorAll("[data-jump]")) b.setAttribute("aria-pressed",Number(b.dataset.jump) === view.h);
    $("scrub").value = i;
    $("scrub").setAttribute("aria-valuetext","h = "+view.h+", E = "+cut(s.E)+" "+unit());
    $("back").disabled = i === 0;
    $("forward").disabled = i+1 === current.times.length;
    text("h","h = "+view.h);
    renderCost();
    renderComponents();
    drawTimeline();
  }

  function line(x,y,a,b,kind="gridline") {
    return '<line x1="'+x+'" x2="'+a+'" y1="'+y+'" y2="'+b+'" class="'+kind+'"/>';
  }
  function legend(x,y,s,align="middle") {
    return '<text x="'+x+'" y="'+y+'" text-anchor="'+align+'">'+escape(s)+'</text>';
  }
  function svg(width,height,caption,contents) {
    return '<svg role="img" aria-label="'+escape(caption)+'" viewBox="0 0 '+width+' '+height+
      '" xmlns="http://www.w3.org/2000/svg">'+contents+'</svg>';
  }

  function drawTimeline() {
    const w = max(230, $("timeline").clientWidth), H = 238;
    const left = 42, right = w-14, top = 29, bottom = H-33;
    const points = current.rows;
    const at = points[current.times.indexOf(view.h)];
    const maxY = max(10,ceil(max(...points.map(r => r.metrics.abs_E*100))/10)*10);
    const x = h => left+(right-left)*h/512;
    const y = v => (top+bottom)/2-v*(bottom-top)/(2*maxY);
    const tick = v => (v>0 ? "+" : "")+v;
    const xy = r => [x(r.h).toFixed(2),y(r.metrics.E*100).toFixed(2)];
    const timeline = [];
    for (const level of [-maxY,0,maxY]) {
      timeline.push(line(left,y(level),right,y(level),level ? "gridline" : "zero"));
      timeline.push(legend(left-7,y(level)+4,tick(level),"end"));
    }
    for (const level of [-5,5]) {
      timeline.push(line(left,y(level),right,y(level),"threshold"));
      if (abs(y(level)-y(0)) >= 15) timeline.push(legend(left-7,y(level)+4,tick(level),"end"));
    }
    for (const h of [0,128,256,384,512]) {
      timeline.push(legend(x(h),H-11,h));
    }
    for (const h of plan.horizons) timeline.push(line(x(h),top,x(h),bottom,"checkpoint"));
    if (current.path) {
      for (const [a,b] of current.path.bouts) {
        const wide = max(1.3,x(min(512,b+.5))-x(max(0,a-.5)));
        timeline.push('<rect x="'+x(max(0,a-.5))+'" y="'+top+'" width="'+wide+'" height="'+
          (bottom-top)+'" class="shade"/>');
      }
      const steps = points.map((r,i) => {
        const [px,py] = xy(r);
        return i ? "H"+px+"V"+py : "M"+px+" "+py;
      }).join("");
      timeline.push('<path d="'+steps+'" class="series"/>');
    }
    for (const r of points.filter(r => r.scheduled)) {
      const [px,py] = xy(r);
      timeline.push('<circle cx="'+px+'" cy="'+py+'" r="4" class="observed"/>');
    }
    const [px,py] = xy(at);
    timeline.push(line(px,top,px,bottom,"cursor"));
    timeline.push('<circle cx="'+px+'" cy="'+py+'" r="5" class="now"/>');
    timeline.push(legend(min(right-33,max(left+9,Number(px))),16,"h = "+view.h));
    html("timeline",svg(w,H,L("有符号误差","Signed error")+" · h = "+view.h+" · E = "+
      cut(at.metrics.E)+" "+unit(),timeline.join("")));
  }

  function showDuration() {
    const p = current.path;
    if (!p) {
      html("duration",'<p class="small">'+
        L("缺少其他时距，无法确定整个窗口的峰值或持续时长。","Other steps are unobserved. The full-window peak and duration are unknown.")+'</p>');
      return;
    }
    const peak = current.rows[p.peak].metrics.abs_E;
    const observed = current.rows[p.sparse].metrics.abs_E;
    const n = p.bouts.reduce((total, [a,b]) => total+b-a+1, 0);
    const status = !n ? L("窗口内没有达到 5 点。","The gap never reached 5 pp.") :
      R.caught(p,plan) ? L("四点检查捕获过大误差。","A scheduled check caught a large gap.") :
        L("四个时距都漏掉了大误差。","All four checks missed the large gap.");
    const tags = p.bouts.map(([a,b]) => button("jump",a,(a===b ? a : a+"–"+b)+(b===512 ? " +" : ""))).join("");
    const censored = p.bouts.some(pair => pair[1]===512);
    html("duration",'<div class="metrics">'+card(pp(peak,3),L("最大 |E|，点","Peak |E|, pp"))+
      card(pp(observed,3),L("四点最大值，点","Four-check max, pp"))+
      card(pp(max(0,peak-observed),3),L("漏掉的幅度，点","Peak loss, pp"))+
      card(n+" / 513",L("达线观测步","Steps ≥ 5 pp"))+'</div><p class="small">'+status+
      (n ? " "+L("以下为达线区段，点选可跳到首步。","Select a spell below to visit its first step.") : "")+
      (censored ? " "+L("加号表示第 512 步仍在持续。","A plus means the gap still reached 5 pp at step 512.") : "")+
      '</p><div class="chips">'+tags+'</div>');
  }

  function describeSource() {
    const [m] = view.key.split("/");
    const event = current.event, source = event.ticket, q = event.q;
    const board = data.maps[m];
    const [slot,inserted,x,y,key,door,latch,left,orig,alt,reset] = source;
    const cells = [];
    for (const [j,row] of board.grid.entries()) {
      for (const [i,char] of [...row].entries()) {
        const cx = i*24, cy = j*24;
        const origin = i === x && j === y;
        cells.push('<rect x="'+cx+'" y="'+cy+'" width="22" height="22" rx="3" class="'+
          (origin ? "mark" : char==="#" ? "wall" : "floor")+'"/>');
        if (!"#.".includes(char)) cells.push(legend(cx+11,cy+15,char));
        if (origin) cells.push('<circle cx="'+(cx+11)+'" cy="'+(cy+11)+'" r="10" class="ring"/>');
        if (event.decision && i===event.decision[0] && j===event.decision[1]) {
          cells.push('<path d="M'+(cx+5)+' '+(cy+19)+'h12" class="decision"/>');
        }
      }
    }
    const desc = mapName(view.key)+L("，目标钥匙 "," · Goal key ")+board.target;
    html("board",'<h3>'+desc+'</h3>'+svg(166,166,desc,cells.join(""))+
      '<p class="small">'+L("圆圈标记模拟来源，横线标记首次动作分歧。","Ring = source. Underline = first action split.")+'</p>');
    const qs = [["M",alt,q[2],q[3]],["R",orig,q[0],q[1]]].map(([arm,a,b,c]) =>
      [arm,escape(a),fixed(b,5),fixed(c,5)]);
    html("write",'<h3>'+L("物理槽位 ","Buffer slot ")+slot+'</h3><p class="small">'+
      L("写入于真实步 ","Inserted at real step ")+inserted+" · (x, y) = ("+x+", "+y+") · "+
      L("剩余步数 ","Steps left ")+left+'<br>'+L("钥匙 ","Key ")+escape(key || "—")+
      " · "+L("门 ","Door ")+(door ? L("开","open") : L("关","closed"))+" · "+L("锁存 ","Latch ")+escape(latch || "—")+'</p>'+
      table([L("写入","Write"),L("动作","Action"),L("Q 之前","Q before"),L("Q 之后","Q after")],
        qs,L("首次 Q 更新","First Q update"))+
      '<p class="small">'+L("最优动作集合","Greedy sets")+" · "+L("写前 ","Before ")+escape(q[4].join("/"))+
      " · M "+escape(q[5].join("/"))+" · R "+escape(q[6].join("/"))+'<br>'+
      (reset ? L("本次真实转移结束回合，随后重置。","The intervention step ended the episode. Both arms reset.") :
        L("本次真实转移没有结束回合。","The intervention step did not end the episode."))+'</p>');
    const names = [L("全表偏好","Greedy set, any state"),L("同一决策状态下的偏好","Greedy set at decision"),
      L("实际动作","Action"),L("缓存转移","Buffer transition"),L("完整条目","Entry incl. priority"),
      L("抽到的来源","Source sample"),L("模拟转移","Model sample"),L("回合结束","Episode ending"),
      L("终局类型","Outcome status"),L("访问状态","Visited state")];
    const events = event.first.map((v,i) => [names[i],dash(v)]);
    if (current.path) {
      events.push([L("下个决策状态分开","Next states split"),dash(current.path.state.split)]);
      events.push([L("首次重新重合","First state return"),dash(current.path.state.rejoin)]);
    }
    const d = event.decision;
    html("divergence",'<h3>'+L("首次分歧 · h","First splits · h")+'</h3>'+
      (d ? '<p class="small">('+d[0]+", "+d[1]+") · M "+escape(d[3])+" / R "+escape(d[4])+'</p>' : "")+
      '<dl>'+events.map(([key,h]) => '<div><dt>'+key+'</dt><dd>'+h+'</dd></div>').join("")+'</dl>'+
      '<p class="small">'+L("横杠表示至 512 步未观察到该事件。","A dash means the event was not observed through h = 512.")+'</p>');
  }

  function renderCost() {
    const n = Number(view.key.split("/")[2])+view.h;
    html("cost",'<h3>'+L("截至所选时距的在线费用","Online budget through this horizon")+'</h3>'+
      '<p class="small">'+L("每臂真实步与已付模拟各 ","Each arm has ")+num(n)+
      L(" 次，Q 更新 "," real steps, the same number of charged simulations and ")+num(2*n)+
      L(" 次。R 少采用一个答案，多丢弃一个答案并多回放一次。离线复核另计。"," Q updates. R discards one answer and performs one replay. Offline checks are counted separately.")+'</p>');
    html("command",view.cohort==="022" ?
      '<code>python tools/trace_replication.py --case '+escape(view.key)+' --h '+view.h+'</code>' :
      '<p class="small">'+L("历史编号可在下方的 021 报告中复查。","Inspect historical IDs in the 021 report linked below.")+'</p>');
  }

  function renderComponents() {
    const d = R.diagnostic(data,view);
    $("components").hidden = !d;
    if (!d) {
      html("components","");
      return;
    }
    const main = L("对称替换后续经验 · h = 128","Switching later records · h = 128");
    const real = L("真实经验项","Real experience");
    const model = L("模拟经验项","Simulated experience");
    const notes = L(
      "128 步中，两臂的真实经验有 "+d.real_changes+" 步不同，模拟经验有 "+d.model_changes+
      " 步不同。把两类经验分开替换，按两种顺序取平均。两项加总为 E。这是离线记账，拼接的经验流未必能在线产生。",
      "Over 128 steps the arms differed on "+d.real_changes+" real and "+d.model_changes+
      " simulated transitions. Switch one type at a time and average both orders. The terms sum to E. A mixed record may be impossible online.");
    let state = "";
    if (d.leading) {
      const [x,y,key,door,latch,left] = d.leading.state;
      const where = "("+x+", "+y+") · "+L("剩余 ","remaining ")+left+" · "+L("钥匙 ","key ")+escape(key || "—")+
        " · "+L("门 ","door ")+(door ? L("开","open") : L("关","closed"))+" · "+L("锁存 ","latch ")+escape(latch || "—");
      state = '<p class="small">'+L("另按冻结策略分解，绝对贡献最大的状态为 ","In a separate frozen-policy calculation, the largest absolute term comes from ")+
        where+L("。此项为 ",". Its signed value is ")+cut(d.leading.term)+" "+unit()+
        L("。各状态贡献可以相互抵消。",". Terms from different states can cancel.")+'</p>';
    }
    html("components",'<h3>'+main+'</h3><div class="metrics">'+
      card(cut(d.real)+" "+unit(),real)+card(cut(d.model)+" "+unit(),model)+
      '</div><p class="small">'+notes+'</p>'+state);
  }

  function screening() {
    const results = primary().overall, fs = results.screening;
    const a = data.diagnostics.large_miss;
    const caption = view.cohort === "022" ? '<p id="conditional" class="small">'+
      L("在线差至少 5 点的位置来自 "+a.seeds+" 颗种子。对称锁流漏报比例为 ",
        "The online effects of at least 5 pp in magnitude came from "+a.seeds+" seeds. F missed ")+
      "<strong>"+pct(a.rate)+"</strong>"+L("，整种子重抽的 95% 区间为 "," of them. The 95% whole-seed interval was ")+
      "["+a.ci.map(v => pct(v)).join(", ")+"]"+L("。每次重抽同时更新分子和分母，仅作描述。",
        ". Both counts vary in each draw. This interval is descriptive.")+'</p>' : "";
    const rows = [
      ["miss","online",L("漏报 / 在线达线","Misses / online ≥ 1")],
      ["reversal","eligible",L("反向 / 双方达线","Reversals / both ≥ 1")],
      ["false_alarm","fixed",L("误报 / 锁流达线","False alarms / fixed ≥ 1")],
      ["missed_tail","online_tail",L("漏报 / 在线 ≥ 5","Misses / online ≥ 5")],
      ["zero_tail","online_tail",L("锁流为零 / 在线 ≥ 5","Fixed zero / online ≥ 5")]
    ].map(([k,d,n]) => [n,...["F","FM","FR"].map(v => count(fs[v][k],fs[v][d]))]);
    html("screening",table([view.cohort+" · h = 128","F","Fₘ","Fᵣ"],rows,L("锁流筛查结果","Screening outcomes"),"screen")+
      '<p class="small">'+L("表中门槛均按绝对值计算，数值零的容差为 10⁻¹²。在线差至少 5 点时，两种单流同时为零的有 ","All cutoffs use magnitudes. Zero tolerance is 10⁻¹². Both locks showed zero for ")+
      count(results.both_zero_tail,fs.F.online_tail)+L(" 个位置。"," positions with an online effect of at least 5 pp.")+'</p>'+caption);
    text("showSevere",L("查看 "+fs.F.missed_tail+" 个在线大差异漏报 ↓",
      "Inspect "+fs.F.missed_tail+" missed large effects ↓"));
  }

  function groups() {
    const groups = [...plan.maps, null];
    const times = [...plan.interventions, null];
    const populate = groups.map(m => [name(m ?? "all"),...times.map(t => {
      const r = R.group(rows,m,t);
      const description = name(m ?? "all")+" · "+(t ?? name("all"))+" · "+pp(r.abs_E,3)+" "+unit()+
        " · "+count(r.tail,r.n);
      return '<button type="button" data-key="'+escape(r.top)+'" aria-label="'+escape(description)+
        '" style="--amount:'+min(100,r.abs_E*2000)+'%"><b>'+pp(r.abs_E,3)+'</b><small>'+count(r.tail,r.n)+'</small></button>';
    })]);
    html("groups",'<h3>'+L("按地图与干预步查看","By map and intervention")+'</h3>'+
      '<p class="small">'+L("上行为平均 |E|（百分点），下行为达 5 点的位置数 / 全部位置。单击查看该组最大误差。","Mean |E| in pp above, positions reaching 5 pp / all positions below. Select a group for its largest gap.")+'</p>'+
      table([L("地图 · t","Map · t"),...plan.interventions,name("all")],populate,
        L("按地图和干预时点分组","Map and intervention groups"),"groups"));
  }

  function filter() {
    const choices = {
      all:L("所有位置","All positions"), tail:L("|E| 至少 5 点","|E| at least 5 pp"),
      miss:L("对称锁流漏报","Missed by F"), reversal:L("在线与锁流反向","Opposite D and F"),
      severe:L("在线 ≥ 5 点且 F 漏报","Online ≥ 5 pp, missed by F"),
      blind:L("两流都为零且在线 ≥ 5 点","Both locks zero, online ≥ 5 pp"),
      false_alarm:L("仅对称锁流达到 1 点","Only F reaches 1 pp"),
      missM:L("固定 M 流漏报","Missed by M record"), missR:L("固定 R 流漏报","Missed by R record")
    };
    if (view.cohort==="022") choices.lost = L("整个窗口内四点漏检","Missed by four checks over the window");
    const prior = $("filter").value;
    const chosen = Object.hasOwn(choices,prior) ? prior : "all";
    html("filter",chips(Object.entries(choices),chosen));
    setFilter();
  }

  function setFilter() {
    filtered = R.filterRows(rows,$("filter").value);
    page = 0;
    caseList();
  }

  function caseList() {
    const start = page*perPage;
    const shown = filtered.slice(start,start+perPage);
    const body = shown.map(r => {
      const link = '<button type="button" data-key="'+escape(r.key)+'" data-when="'+
        ($("filter").value === "lost" ? data.curves[r.key].peak : 128)+'">'+
        name(r.map)+" · "+r.seed+'<small>t = '+r.t+'</small></button>';
      return [link,signed(r.metrics.D,3),signed(r.metrics.F,3),pp(r.metrics.abs_E,3)];
    });
    html("cases",body.length ? table([L("位置","Position"),"D","F","|E|"],body,L("第 128 步的误差排序","Ranked gaps at h = 128"),"case-list")+
      '<p class="small">'+L("表内均为第 128 步的百分点。四点漏检个例会跳到密集峰值。","All values are pp at h = 128. Timing misses open at the observed peak.")+'</p>' :
      '<p class="small">'+L("没有符合条件的位置。","No positions match this filter.")+'</p>');
    $("previous").disabled = page === 0;
    $("next").disabled = start+shown.length >= filtered.length;
    $("export").disabled = !shown.length;
    text("range",shown.length ? num(start+1)+"–"+num(start+shown.length)+" / "+num(filtered.length) : "0");
  }

  function drawFrequency() {
    const values = data.dense.steps.map(r => r.high);
    const w = max(236,$("frequency").clientWidth), h = 176, axis = h-25;
    const peak = max(1,...values);
    const x = step => 33+(w-49)*step/512;
    const y = v => axis-(axis-16)*v/peak;
    const shape = values.map((v,i) => i ? "H"+x(i).toFixed(2)+"V"+y(v).toFixed(2) :
      "M"+x(i)+" "+y(v)).join("");
    const extras = [0,peak].map(v => line(33,y(v),w-16,y(v))+legend(26,y(v)+4,v,"end")).join("")+
      [0,128,256,384,512].map(k => legend(x(k),h-5,k)).join("")+
      plan.horizons.map(k => line(x(k),8,x(k),axis,"checkpoint")).join("");
    const title = L("每步达到 5 点的位置数","Positions at or above 5 pp by step");
    html("frequency",'<h3>'+title+'</h3>'+svg(w,h,title,extras+'<path d="'+shape+'" class="series"/>'+
      plan.horizons.map(k => '<circle cx="'+x(k)+'" cy="'+y(values[k])+'" r="3.5" class="observed"/>').join(""))+
      '<p class="small">'+L("原四个时距的位置数依次为 ","Counts at the four original checks are ")+
      plan.horizons.map(k => values[k]).join(" / ")+L("。同一位置可在多步达线。",". One position can reach 5 pp at several steps.")+'</p>');
  }

  function spacing() {
    const {overall:v,seeds,examples,peak_h,recovery:r} = data.dense;
    const limits = data.dense.intervals.capture;
    html("captured",'<h3>'+L("四点检出比例","Four-check capture")+'</h3><div class="capture">'+
      pct(v.capture)+' <small>'+count(v.caught,v.ever)+'</small></div><p class="bounds">'+L("整种子 95% 区间 ","Whole-seed 95% interval ")+
      (limits.ci ? limits.ci.map(x => pct(x)).join(" – ") : "—")+'</p><p class="small">'+
      L("预选 "+seeds+" 颗种子，共 "+num(v.n)+" 个位置。其中 "+v.ever+" 个曾达 5 点，漏掉 "+v.missed+" 个。",
        "Across "+seeds+" preselected seeds and "+num(v.n)+" positions, "+v.ever+" reached 5 pp at least once. Four checks missed "+v.missed+".")+'</p>');
    drawFrequency();
    const key = examples.hidden;
    const supports = key ?
      '<button type="button" class="open" data-key="'+escape(key)+'" data-when="'+peak_h[key]+'">'+
      L("查看漏检峰值","Inspect a missed peak")+" · "+describe(key)+" · h = "+peak_h[key]+' ↗</button>' : "";
    html("hidden",'<div class="metrics">'+card(dash(v.duration.n),L("连续达线区段","Spells ≥ 5 pp"))+
      card(dash(v.duration.median),L("区段长度中位数，步","Median spell, steps"))+
      card(v.censored,L("到末步仍未结束","Open at step 512"))+
      card(v.missed_peak.n ? pp(v.missed_peak.maximum,2) : "—",L("漏检最大峰值，点","Largest missed peak, pp"))+
      '</div><p class="small">'+L("每个区段都计入已观测的完整步，两端都计。窗口末仍在持续的区段可能更长。","Spell lengths include both endpoints. Spells still active at step 512 could last longer.")+'</p>'+supports);
    const review = data.schedules;
    const times = ["registered","even_four","stride_128","stride_64","stride_32","stride_16","stride_8","stride_4","stride_2","stride_1"];
    const compare = times.map(id => {
      const s = review.grids[id];
      const label = id==="registered" ? "0, 16, 128, 512" : id==="even_four" ? "0, 171, 341, 512" :
        L("步长 ","Stride ")+id.split("_")[1];
      return [label,s.checks,count(s.caught,review.ever),pct(s.capture)];
    });
    html("schedules",'<p class="small">'+L("方案锁定后的补充比较。所有方案使用同一批轨迹。","Supplementary comparison after registration. Every schedule uses the same paths.")+'</p>'+
      table([L("时距","Schedule"),L("次数","Checks"),L("检出 / 曾达线","Caught / ever"),L("比例","Rate")],compare,
        L("不同检查安排捕获的位置比例","Capture by inspection schedule"),"spacing")+
      '<p class="small">'+L("保留两端，从中间 511 步里等概率选两个不同的时距。遍历 "+num(review.schedules)+" 种安排时，预期检出比例为 ",
        "Keep both endpoints and sample two different interior steps uniformly. The expected rate over "+num(review.schedules)+" schedules is ")+pct(review.expected_rate)+L("。",".")+'</p>');
    html("recovery",'<div class="metrics">'+card(count(r.action,r.n),L("行动曾不同","Different actions"))+
      card(count(r.split,r.n),L("决策状态曾分开","States split"))+
      card(count(r.rejoined,r.split),L("状态再重合 / 曾分开","Rejoined / split"))+
      card(count(r.first_large_ended,v.ever),L("首次达线后降回线下","First spell ended"))+
      '</div><p class="small">'+L("状态指完成终止重置后的下一决策状态。两个状态相同，缓存和 Q 表仍可能不同。首次出现大误差时，已有 "+
        r.first_large_after_rejoin+" 个位置发生过状态重合。","States are compared after terminal resets. Buffers and Q values may differ when states match. In "+
        r.first_large_after_rejoin+" cases the first large error came at or after the first state return.")+'</p>');
  }

  function interpretation() {
    const future = data.future, m = future.means, anchor = data.anchor, a = anchor.tables[128];
    const title = L("后续随机数怎样配对，会影响逐位置差值","How later randomness is paired matters");
    const comparisons = [
      [L("原配对，逐次取绝对值","Matched, absolute first"),m.abs_E,"abs_E"],
      [L("先平均，再取绝对值","Matched, average first"),m.abs_mean_E,"abs_mean_E"],
      [L("候选表不同时反向取样","Reverse unequal lists"),m.reverse,"reverse"],
      [L("在同一位置错配不同未来","Different future IDs"),m.unpaired,"unpaired"]
    ].map(([tag,v,id]) => [tag,pp(v,3),ci(future.intervals[id].ci)]);
    html("coupling",'<h3>'+title+'</h3><p>'+
      L("在 022 的 "+anchor.seeds+" 颗种子上交换随机锚点，从 M 决定共享字数改为 R 决定。第 128 步平均 |E| 从 ",
        "Switching the source of shared random words from M to R on "+anchor.seeds+" seeds from 022 changes mean |E| at h = 128 from ")+
      pp(a.primary,7)+L(" 点变为 "," pp to ")+pp(a.switched,7)+L(" 点。"," pp.")+
      L("在 "+anchor.n+" 个位置中，E 的变化超过数值容差的有 "+a.changed+" 个。第 512 步有 "+anchor.tables[512].changed+" 个。",
        "At h = 128 the change in E exceeds numerical tolerance at "+a.changed+" of "+anchor.n+" positions. At h = 512 it does so at "+anchor.tables[512].changed+".")+'</p><p>'+
      L("另对 "+future.seeds+" 颗种子的 "+future.n+" 个位置各重抽 "+future.draws+" 对未来。以下为同一子集的描述性比较，单位为百分点。",
        "For "+future.seeds+" seeds, draw "+future.draws+" matched futures at each of "+future.n+" positions. Descriptive comparisons below use those same positions, in pp.")+
      '</p>'+table(["022 · h = 128",L("均值","Mean"),L("95% 区间","95% limits")],comparisons,title,"limits")+
      '<p class="small">'+L("错配时保留同一首笔写入，遍历未来编号不同的组合。它会打破分叉后的共同随机性，无法用来替换主结果。先平均只用了有限次未来，仍有抽样噪声。",
      "Different-ID pairs hold the first write fixed and break shared randomness thereafter. They diagnose pairing and cannot replace the primary estimate. Averaging a finite number of futures leaves sampling noise.")+'</p>'+
      '<p class="small">'+L("补充核验只重排每个位置已有的两组后续流。平均有符号误差不变，平均绝对误差可从 ",
        "A supplementary check rearranges only observed streams within each position. Mean signed error stays fixed. Mean absolute error can range from ")+
        pp(m.min_abs,3)+L(" 到 "," to ")+pp(m.max_abs,3)+L(" 点。达 5 点的次数最少为 "," pp. Counts reaching 5 pp range from ")+
        future.pairing.min_tail+L("，最多为 "," to ")+future.pairing.max_tail+L("，总共 "," out of ")+num(future.matched)+
        L(" 对。各自取极值，这些范围只适用于已观测的流。",". Each range applies separately to this finite set.")+'</p>');
    html("provenance",'<p>'+L("独立整数核算器使用公开的四格证据与预选轨迹。单个位置的 JSON 和轨迹 CSV 均以 0 至 1 的概率为单位。稀疏轨迹只有四行。",
      "The independent integer audit uses published cells and preselected paths. Case JSON and CSV use probabilities from 0 to 1. Sparse paths have four rows.")+
      '</p><code>python tools/audit_replication.py</code><p>022 · SHA-256</p><code>'+escape(data.signature)+
      '</code><p>'+L("汇总","Summary")+' · SHA-256</p><code>'+escape(data.summary)+'</code>');
  }

  function destination(id) {
    const target = $(id);
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"start"});
  }

  function syncURL() {
    const hash = R.address(view);
    if (hash !== location.hash) {
      try { history.replaceState(null, "", hash); }
      catch { location.replace(hash); }
    }
  }

  function display(all=false) {
    if (all) {
      rows = R.cohortRows(data,view.cohort);
      translate();
      headline();
      screening();
      groups();
      filter();
      spacing();
      interpretation();
    }
    current = R.track(data,view);
    selection();
    currentStep();
    if (!view.invalid) syncURL();
    lastWidth = $("timeline").clientWidth;
  }

  function jump(h) {
    if (!current.times.includes(h)) return;
    view.h = h;
    view.invalid = false;
    $("error").hidden = true;
    currentStep();
    syncURL();
  }

  function open(key,h=128) {
    if (!Object.hasOwn(sample().events,key)) return;
    view.key = key;
    view.h = data.curves[key] || plan.horizons.includes(h) ? h : plan.primary;
    view.invalid = false;
    $("error").hidden = true;
    display();
  }

  function download(label,content,csv=false,cohort=view.cohort) {
    const type = csv ? "text/csv;charset=utf-8" : "application/json;charset=utf-8";
    const blob = new Blob([content],{type});
    const a = document.createElement("a");
    const url = URL.createObjectURL(blob);
    a.href = url;
    a.download = "C1-"+cohort+"-"+label+(csv ? ".csv" : ".json");
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url),1500);
  }

  $("language").addEventListener("click",() => {
    view.lang = view.lang === "zh" ? "en" : "zh";
    display(true);
  });
  $("cohorts").addEventListener("click",e => {
    const target = e.target.closest("[data-cohort]");
    if (!target || view.cohort === target.dataset.cohort) return;
    view = R.initial(data,view.lang,target.dataset.cohort);
    $("filter").value = "all";
    display(true);
  });
  $("examples").addEventListener("click",e => {
    const node = e.target.closest("[data-example]");
    if (!node) return;
    const tag = node.dataset.example;
    if (tag === "hidden" || tag === "most_loss") {
      const key = data.dense.examples[tag];
      open(key,data.dense.peak_h[key]);
    } else open(sample().examples[tag]);
    $("examples").querySelector('[data-example="'+tag+'"]').focus({preventScroll:true});
  });
  for (const id of ["map","seed","time"]) {
    $(id).addEventListener("change",() => {
      open([$("map").value,$("seed").value,$("time").value].join("/"),view.h);
    });
  }
  $("scrub").addEventListener("input",e => jump(current.times[Number(e.target.value)]));
  $("timeline").addEventListener("click",e => {
    const box = $("timeline").getBoundingClientRect();
    const at = 512*(e.clientX-box.left-42)/(box.width-56);
    const nearest = current.times.reduce((best,h) => abs(h-at)<abs(best-at) ? h : best);
    jump(nearest);
  });
  $("back").addEventListener("click",() => jump(current.times[current.times.indexOf(view.h)-1]));
  $("forward").addEventListener("click",() => jump(current.times[current.times.indexOf(view.h)+1]));
  $("filter").addEventListener("change",setFilter);
  $("showSevere").addEventListener("click",() => {
    $("catalog").open = true;
    $("filter").value = "severe";
    setFilter();
    $("filter").focus({preventScroll:true});
    $("catalog").scrollIntoView({block:"start"});
  });
  $("previous").addEventListener("click",() => { if (page>0) { page--; caseList(); } });
  $("next").addEventListener("click",() => { if ((page+1)*perPage<filtered.length) { page++; caseList(); } });
  $("save").addEventListener("click",() => {
    download(view.key.replaceAll("/","-")+"-h"+view.h,JSON.stringify(R.exportCase(data,view,current),null,2)+"\n");
  });
  $("csv").addEventListener("click",() => {
    const rows = current.rows.map(r => ({...r,key:view.key,scope:current.scope}));
    download(view.key.replaceAll("/","-")+"-path",R.exportRows(view.cohort,rows),true);
  });
  $("export").addEventListener("click",() => {
    download("h128-"+$("filter").value,R.exportRows(view.cohort,filtered),true);
  });
  $("timingCSV").addEventListener("click",() => {
    download("timing",R.exportTiming(data),true,"022");
  });
  document.addEventListener("click",e => {
    const a = e.target.closest('a[href^="#"]');
    if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      destination(a.getAttribute("href").slice(1));
      return;
    }
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.jump != null) jump(Number(b.dataset.jump));
    if (b.dataset.key) {
      open(b.dataset.key,Number(b.dataset.when ?? 128));
      destination("case");
    }
  });
  window.addEventListener("hashchange",() => {
    const from = R.route(data,location.hash);
    if (R.address(view) === R.address(from) && !from.invalid && !view.invalid) return;
    view = from;
    display(true);
    if (!view.invalid) destination("case");
  });
  window.addEventListener("resize",() => {
    if (lastWidth !== $("timeline").clientWidth) {
      drawTimeline();
      drawFrequency();
      lastWidth = $("timeline").clientWidth;
    }
  });
  const direct = !!location.hash && location.hash !== "#" && !view.invalid;
  display(true);
  if (direct) destination("case");
})();
