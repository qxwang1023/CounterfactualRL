/* View saved C1 experiments. Deliberately independent of the playback and training engines. */
const WriteComparison = (() => {
  "use strict";
  const {abs, min, max} = Math;
  const caption = {
    short: ["短图", "Short"], medium: ["中图", "Medium"], long: ["长图", "Long"], all: ["全部", "All"],
    largest: ["最大偏差", "Largest gap"], opposite: ["方向相反", "Opposite signs"],
    positive: ["在线受益", "Online gain"], zero: ["零效应", "Zero effect"]
  };
  const filters = {
    largest: ["按绝对偏差排序", "By absolute gap"],
    large: ["偏差至少 5 个百分点", "Gaps of at least 5 pp"],
    opposite: ["在线与锁流反向", "Opposite D and F"],
    delayed: ["即时与延后反向", "Opposite now and later"],
    matched: ["两臂行为一直相同", "Same actions so far"],
    zero: ["在线差为零", "Zero online effect"],
    hidden: ["两条锁流均为零，在线有差", "Both locks zero, D nonzero"],
    missM: ["锁 M 漏掉在线差异", "Missed by M data"],
    missR: ["锁 R 漏掉在线差异", "Missed by R data"],
    missF: ["锁流平均漏掉在线差异", "Missed by mean of locks"],
    extraF: ["只有锁流平均达到门槛", "Only F meets threshold"]
  };
  const onset = {
    greedy: ["全表贪心集合", "Greedy set anywhere"],
    at_decision: ["同状态贪心集合", "Greedy set at decision"],
    action: ["实际动作", "Action taken"],
    visit: ["访问状态", "State visited"],
    buffer: ["缓存经验写入", "Experience inserted"],
    entry: ["完整条目含优先级", "Entry incl. priority"],
    source: ["抽到的原经验", "Replay source"],
    model: ["模拟经验", "Simulated sample"],
    end: ["单臂回合结束", "One arm ended"],
    status: ["转移后状态类型", "Outcome status"]
  };
  const esc = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
  const initial = data => ({lang: "zh", key: data.examples.largest, h: data.plan.primary});
  function route(hash, data) {
    if (!hash || hash === "#") return initial(data);
    const [lang, map, seed, t, h, ...tail] = hash.replace(/^#/, "").split("/");
    const key = [map,seed,t].join("/");
    if ((lang === "en" || lang === "zh") && !tail.length && Object.hasOwn(data.events, key) &&
        data.plan.horizons.some(v => String(v) === h)) return {lang, key, h: Number(h)};
    return {...initial(data), lang: lang === "en" ? "en" : "zh", invalid: true};
  }
  const address = view => "#" + view.lang + "/" + view.key + "/" + view.h;
  const different = (a,b,p) => a*b < 0 && min(abs(a), abs(b)) >= p.material;
  const direction = (v,p) => abs(v) <= p.tolerance ? "zero" :
    abs(v) < p.material ? "small" : v > 0 ? "positive" : "negative";
  function contrasts(y) {
    const {MM, MR, RM, RR} = y;
    const D=MM-RR, FM=MM-RM, FR=MR-RR, F=(FM+FR)/2;
    return {D, FM, FR, F, E:D-F, EM:D-FM, ER:D-FR, abs_E:abs(D-F)};
  }
  function inspect(data, view) {
    const {key, h} = view, p=data.plan, record=data.events[key];
    const [map,seed,t]=key.split("/"), i=p.horizons.indexOf(h);
    const y=record.points[i], bill=record.bills[i];
    if (y.h !== h || bill.h !== h) throw new Error("Inconsistent observation horizon");
    const first=Object.fromEntries(Object.entries(record.first).map(([k,v]) => [k,v !== null && v <= h ? v : null]));
    const metrics=contrasts(y), base=contrasts(record.points[0]), {D,F,abs_E}=metrics;
    const alt=record.points[p.horizons.indexOf(p.primary)];
    const reverse=contrasts({...alt, MR:record.reverse.MR, RR:record.reverse.RR});
    return {key, map, seed:Number(seed), t:Number(t), h, record, first, bill, y, base, reverse, ...metrics,
      decision:first.action === null ? null : record.decision,
      flags: {large: abs_E >= p.tail, opposite: different(D,F,p), delayed:different(base.D,D,p),
        zero: abs(D) <= p.tolerance, matched: first.action === null,
        missM: abs(D) >= p.material && abs(metrics.FM) < p.material,
        missR: abs(D) >= p.material && abs(metrics.FR) < p.material,
        missF: abs(D) >= p.material && abs(F) < p.material,
        extraF: abs(D) < p.material && abs(F) >= p.material,
        hidden: abs(D) > p.tolerance && max(abs(metrics.FM), abs(metrics.FR)) <= p.tolerance}};
  }
  function caseFile(data, view) {
    const m=inspect(data,view);
    return {schema:"paid-write-case/1", address:address(view), map:m.map, seed:m.seed, t:m.t, h:m.h,
      units:"success probabilities and differences in fractions; times in real steps",
      selected:{y:m.y, ...contrasts(m.y), flags:m.flags, first:m.first, bill:m.bill, decision:m.decision},
      main_all_horizons:m.record, reverse_at_128:m.reverse, plan:data.plan, layout:data.maps[m.map],
      repeated_futures_at_128:data.repeats ? {schema:data.repeats.schema,
        planned:data.repeats.plannedSeeds.includes(m.seed), repeats:data.repeats.n,
        ...data.repeats.positions[m.key], sha256:data.repeats.sha256} : null,
      post_hoc:data.evidence ? {time:data.evidence.time.positions[m.key],
        conditional:data.evidence.conditional.positions[m.key] || null,
        point_order:["h","MM","MR","RM","RR"],conditional_n:data.evidence.conditional.n,
        paired_sha256:data.evidence.conditional.paired_sha256,
        sha256:data.evidence.sha256} : null,
      design:data.signature, view_sha256:data.sha256, reference:data.audit, sources:data.sources};
  }
  function ranked(data, h, filter) {
    return Object.keys(data.events).map(key => inspect(data, {key,h}))
      .filter(e => filter === "largest" || e.flags[filter])
      .sort((a,b) => b.abs_E-a.abs_E || a.seed-b.seed ||
        data.plan.maps.indexOf(a.map)-data.plan.maps.indexOf(b.map) || a.t-b.t);
  }
  function mount(doc, win) {
    const $ = id => doc.getElementById(id);
    const html = (id, text) => { $(id).innerHTML = text; };
    const put = (id,text) => { $(id).textContent = text; };
    const data=JSON.parse($("records").textContent), p=data.plan;
    let view=route(win.location.hash,data), page=0, filter="largest";
    const byPage=8;
    const tr = (zh,en) => view.lang === "zh" ? zh : en;
    const label = k => tr(...caption[k]);
    const none = () => tr("无","none");
    const blank = () => tr("未见","unseen");
    const unit = () => tr(" 个百分点"," pp");
    const norm = v => abs(v) <= p.tolerance ? 0 : v;
    const sign = v => v<0 ? "−" : v>0 ? "+" : "";
    const qnum = (v, places=6) => (v<0?"−":"")+abs(v).toFixed(places);
    function pp(x, digits=2, signed=true) {
      const v=norm(x)*100;
      const small=v!==0 && abs(v)<10**(-digits);
      return ((signed || v<0)?sign(v):"") +
        (small?abs(v).toExponential(1).replace("e-","e−"):abs(v).toFixed(digits));
    }
    const rate = v => (v>0 && v<.00005 ? "<0.01" : (v*100).toFixed(2))+"%";
    const formatCI = CI => "["+CI.map(v => pp(v,3,false)).join(", ")+"]";
    const colored = v => norm(v)>0 ? "positive" : norm(v)<0 ? "negative" : "";
    const number = (v, signed=true) => '<span class="'+colored(v)+'" title="'+esc(v*100)+'">'+esc(pp(v,2,signed))+'</span>';
    const track = v => '<span class="track" aria-hidden="true"><i style="width:'+max(0,min(100,v*100))+'%"></i></span>';
    const msg = values => values.map(text => "<p>"+esc(text)+"</p>").join("");
    const head = texts => "<thead><tr>"+texts.map(text => '<th scope="col">'+esc(text)+"</th>").join("")+"</tr></thead>";
    const row = (head,body,cls="") => '<tr class="'+cls+'"><th scope="row">'+head+"</th>"+body.map(x=>"<td>"+x+"</td>").join("")+"</tr>";
    function options(id, values, name, selected) {
      const node=$(id);
      node.replaceChildren(...values.map(v => new win.Option(name(v),String(v))));
      node.value=String(selected);
    }
    function jump(id) {
      const target=$(id);
      target.focus({preventScroll:true});
      target.scrollIntoView({block:"start"});
    }
    function localized() {
      doc.documentElement.lang=tr("zh-CN","en");
      doc.title="CounterfactualRL · "+tr("一次更新的四格对照","One update, four outcomes");
      doc.querySelectorAll("[data-zh]").forEach(el => { el.textContent=el.dataset[view.lang]; });
      put("language",tr("English","中文"));
      $("language").lang=tr("en","zh-CN");
      $("home").setAttribute("aria-label",tr("CounterfactualRL · 返回三轨回放","CounterfactualRL · Return to the three-track replay"));
      $("home").title=$("home").getAttribute("aria-label");
      doc.querySelector("nav").setAttribute("aria-label",tr("本页导航","On this page"));
      options("map",p.maps,label,"");
      options("seed",data.seeds,String,"");
      options("time",p.interventions,String,"");
      options("filter",Object.keys(filters),k=>tr(...filters[k]),filter);
      $("examples").setAttribute("role","group");
      $("examples").setAttribute("aria-label",tr("事后选择的 128 步示例","Post-selected examples at 128 steps"));
      html("examples",["largest","opposite","positive","zero"].filter(k=>data.examples[k])
        .map(k=>'<button type="button" data-example="'+k+'">'+label(k)+'</button>').join(""));
      const g=data.groups[p.primary].all;
      const ci=g.ci95.abs_E;
      const reading=ci[0] > p.attention
        ? tr("区间高于关注线，宜用在线分叉校准。","The interval is above the practical threshold. Calibrate with online forks.")
        : ci[1] < p.attention ? tr("区间低于关注线，仍须查看尾部。","The interval is below the threshold. Check the tail.")
        : tr("区间覆盖 1 个百分点，平均误差是否超过关注线仍不确定。",
             "The interval covers 1 pp. The average gap could fall on either side.");
      html("headline","<b>"+tr(g.n+" 颗种子 · 128 步平均绝对偏差",g.n+" seeds · Mean absolute gap at 128 steps")+"</b>"+
        '<div class="interval"><span><strong>'+esc(pp(g.mean.abs_E,3,false))+"</strong>"+unit()+"</span>"+
        "<span>"+tr("95% 区间 ","95% CI ")+esc(formatCI(ci))+"</span></div><p>"+reading+"</p>");
      put("evaluation","ε = "+p.epsilon);
      put("procedure",tr("按训练种子做 "+p.bootstrap.draws+" 次整组重采样，三张图和三个干预时点始终同行。零值按绝对值 ≤ 10⁻¹² 计，取绝对值和求均值前保留原始精度。",
        "The "+p.bootstrap.draws+" bootstrap draws move all maps and times with their training seed. Zero means magnitude ≤ 10⁻¹². Averages and absolute values use unrounded data."));
    }

    function matrix(m) {
      const source = {M:tr("用模拟答案","Use answer"),R:tr("回放原经验","Replay source")};
      const describe = {
        MM:tr("M 写入，M 后续经验，在线","M write, M data, online"),
        MR:tr("M 写入，R 后续经验，交叉回放","M write, R data, cross-replay"),
        RM:tr("R 写入，M 后续经验，交叉回放","R write, M data, cross-replay"),
        RR:tr("R 写入，R 后续经验，在线","R write, R data, online")
      };
      function tile(code) {
        const y=m.y[code], online=code[0]===code[1];
        const cls=online ? "online-"+code[0].toLowerCase() : "cross";
        return '<td class="'+cls+'" data-cell="'+code+'" title="'+esc(describe[code]+" · "+(y*100)+"%")+'">'+
          "<div><b>"+code+"</b><span>"+(online?tr("在线","Online"):tr("交叉","Cross"))+"</span></div>"+
          '<strong>'+esc(rate(y).slice(0,-1))+'<small>%</small></strong>'+track(y)+"</td>";
      }
      html("matrix",head([tr("首次写入","First write"),tr("M 的后续经验","Data from M"),tr("R 的后续经验","Data from R")])+
        "<tbody>"+["M","R"].map(letter => '<tr><th scope="row" class="'+letter.toLowerCase()+'">'+letter+
          "<span>"+source[letter]+"</span></th>"+tile(letter+"M")+tile(letter+"R")+"</tr>").join("")+"</tbody>");
      const effects=[
        ["D","D",tr("在线差","Online"),"MM − RR"],
        ["FM","F<sub>M</sub>",tr("锁定 M 流","Lock M"),"MM − RM"],
        ["FR","F<sub>R</sub>",tr("锁定 R 流","Lock R"),"MR − RR"],
        ["F","F",tr("两流平均","Mean of locks"),"(F_M + F_R) / 2"]
      ];
      html("impact",effects.map(([key,tag,title,definition])=>{
        const v=m[key], offset=50+50*min(0,v);
        return '<div class="effect '+(key==="F"?"main-effect":"")+'" data-effect="'+key+'" title="'+definition+'">'+
          "<span><b>"+tag+"</b>"+title+"</span>"+
          '<div class="scale" aria-hidden="true"><i class="'+(v<0?"minus":"")+'" style="left:'+offset+
          "%;width:"+(50*abs(v))+'%"></i></div><strong>'+number(v)+"</strong></div>";
      }).join(""));
      html("difference",'<div><small>'+tr("有符号差 D − F","Signed gap D − F")+'</small><strong id="signedGap">'+
           number(m.E)+'</strong></div><div><small>'+tr("绝对偏差 |D − F|","Absolute gap |D − F|")+
           '</small><strong id="absoluteGap" title="'+(m.abs_E*100)+'">'+esc(pp(m.abs_E,2,false))+"</strong></div>");
      let note;
      if (!m.h) {
        note=tr("首笔写入刚结算，还没有后续经验。每行的两格相同，因此固定记录与在线差一致。",
                "The first write has just settled. There is no later data. Each row is identical across columns, so F equals D.");
      } else if (m.flags.opposite) {
        note=tr("在线与两条锁流的平均值方向相反，且两者的绝对值都达到 1 个百分点。",
                "The online and average fixed-record contrasts point in opposite directions. Both reach 1 pp in magnitude.");
      } else if (m.flags.hidden) {
        note=tr("分别固定任一条后续记录都会得到零差。允许训练行为改变后，M 的成功率比 R "+
                 (m.D>0?"高":"低")+pp(abs(m.D),2,false)+unit()+"。",
                 "Fixing either training record gives zero contrast. Online, M finishes "+pp(abs(m.D),2,false)+
                 " pp "+(m.D>0?"above":"below")+" R.");
      } else if (m.flags.matched) {
        note=tr("观察窗内两臂采取了相同动作，后续训练经验相同。固定记录与在线差一致。",
                "Both arms took the same actions through this horizon. With identical later experience, F agrees with D.");
      } else if (norm(m.E)===0) {
        note=tr("两臂已经采取过不同动作，但在这个观察时距，D 与 F 的差落在零值容差内。",
                "The arms have already taken different actions. At this horizon D and F agree within the zero tolerance.");
      } else {
        note=tr("在这个位置，锁流平均值比在线差"+(m.F>m.D?"高":"低")+pp(m.abs_E,2,false)+unit()+"。",
                "Here the average fixed-record contrast is "+pp(m.abs_E,2,false)+" pp "+(m.F>m.D?"above":"below")+" D.");
      }
      if (m.flags.delayed) note+=tr(" 即时与此时的在线差也发生了实质反向。"," The online effect also changed material direction since h = 0.");
      put("reading",note);
      html("overTime",head(["h","D","F","D − F","|D − F|"])+"<tbody>"+
        m.record.points.map(y=>{
          const x=contrasts(y);
          return row('<button type="button" data-time="'+y.h+'" aria-pressed="'+(y.h===m.h)+'">'+y.h+"</button>",
            [number(x.D),number(x.F),number(x.E),esc(pp(x.abs_E,2,false))],y.h===m.h?"selected":"");
        }).join("")+"</tbody>");
    }
    function divergences(m) {
      put("whenNote",tr("从干预后第 0 步起，只显示到 h = "+m.h+" 的首次差异。“未见”表示本窗口没有观察到。",
        "First differences from h = 0 through h = "+m.h+". Unseen means no occurrence within this window."));
      html("divergence",Object.entries(onset).map(([key,text])=>{
        const v=m.first[key];
        return "<div><dt>"+tr(...text)+'</dt><dd data-first="'+key+'">'+(v===null?blank():"h = "+v)+"</dd></div>";
      }).join(""));
      const d=m.decision;
      if (!d) {
        put("decision",tr("本窗口没有实际动作分歧。表内偏好可能改变，却没有被后续行动采纳。",
          "No action split in this window. A changed table preference need not affect the actions taken."));
      } else {
        const state=stateText(d.state);
        html("decision",msg([
          tr("第 "+d.real+" 个真实步，在同一状态首次采取不同动作。","At real step "+d.real+", the first different actions occurred at the same state."),
          state, ["M","R"].map(s=>s+" → "+d[s]+"  "+tr("贪心集合 ","greedy set ")+"{"+d["best_"+s].join(", ")+"}").join("  ·  ")
        ]));
      }
    }
    function stateText(s) {
      const [x,y,key,door,latch,left,outcome]=s;
      const status={live:tr("进行中","active"),won:tr("成功","goal"),timeout:tr("超时","timeout"),jammed:tr("卡死","jammed")};
      return ["("+x+", "+y+")", tr("剩余 "+left+" 步",left+" left"),tr("钥匙 ","key ")+(key||none()),
        tr("路线 ","latch ")+(latch||none()), door?tr("门开","door open"):tr("门关","door closed"),status[outcome]].join(" · ");
    }
    function source(m) {
      const src=m.record.source, grid=data.maps[m.map], state=src.original[0];
      put("writeLabel",label(m.map)+" · "+m.seed+" · t = "+m.t);
      put("sourceMeta",tr("真实步 "+src.inserted+" 存入，物理槽位 "+src.slot+"，从 0 起编号。",
        "Inserted at real step "+src.inserted+" in zero-based slot "+src.slot+"."));
      const desc=tr("红框标出来源状态。","The red outline marks the source. ");
      $("board").setAttribute("aria-label",label(m.map)+" · "+stateText(state)+" · "+tr("所需钥匙 ","Required key ")+grid.target);
      html("board",grid.grid.map((line,y)=>[...line].map((c,x)=>{
        const cls=c==="#"?"wall":c==="G"?"goal":"AB".includes(c)?"key":"";
        const here=x===state[0] && y===state[1];
        return '<span class="'+cls+(here?" here":"")+'">'+(c==="#" || c==="."?"":esc(c))+"</span>";
      }).join("")).join(""));
      html("sourceState",msg([
        desc+tr("左上角为 (0, 0)。","Top left is (0, 0)."),
        stateText(state),
        tr("需要钥匙 "+grid.target+"，限 "+grid.limit+" 步。S 为起点，D 为门，G 为终点。",
           "Key "+grid.target+", limit "+grid.limit+". S starts, D is the door, G the goal.")
      ]));
      const names={M:tr("模拟写入","Simulated"),R:tr("原样回放","Replayed")};
      const acts=[["M",src.proposed],["R",src.original]];
      html("choices",acts.map(([side,s])=>'<div class="choice"><strong class="'+side.toLowerCase()+'">'+side+" · "+names[side]+
        "</strong><span>"+esc(s[1]+" → ("+s[3][0]+", "+s[3][1]+") · "+tr("奖励 ","reward ")+s[2]+" · "+s[3][6]+" · "+s[3][5]+tr(" 步余"," left"))+
        "</span></div>").join(""));
      html("tick",msg([tr("该步的真实更新与缓存写入先完成，抽取来源可能来自更早的真实步。",
        "The real update and insertion precede the draw. The source may be from an earlier step."),
        stateText(src.real[0])+" → "+src.real[1]+" → "+stateText(src.real[3]),
        (src.reset?tr("回合已重置。下个状态为 ","Episode reset. Next state "):tr("回合继续。下个状态为 ","Episode continues. Next state "))+stateText(src.resume)]));
      const {alpha,gamma}=p.learning;
      put("qNote",tr("下划线标出实际写入项。学习率 "+alpha+"，折扣 "+gamma+"。每臂只改一个动作。",
        "Underlines mark the writes. Learning rate "+alpha+", discount "+gamma+". Each arm updates one action."));
      html("qTable",head([tr("动作","Action"),tr("更新前","Before"),tr("M 后","After M"),tr("R 后","After R")])+
        "<tbody>"+Object.keys(src.before).map(a=>'<tr><th scope="row">'+esc(a)+'</th><td title="'+src.before[a]+'">'+qnum(src.before[a])+
          "</td>"+acts.map(([side,s])=>{
            const changed=a===s[1], result=src[side][a];
            const attr=changed ? ' aria-label="'+esc(tr("写入值 ","Written value ")+result)+'"' : "";
            return '<td title="'+result+'" class="'+(changed?"changed "+side.toLowerCase():"")+'"'+attr+'>'+qnum(result)+"</td>";
          }).join("")+"</tr>").join("")+"</tbody>");
      const calculations=acts.map(([side,s])=>{
        const v=src.bootstrap[side], target=s[2]+gamma*(v??0), a=s[1];
        return {side,action:a,reward:s[2],bootstrap:v,target,before:src.before[a],after:src[side][a]};
      });
      html("targets",msg([tr("TD 目标 = 奖励 + 折扣 × 下个状态的最大 Q。终局只取奖励。",
                             "TD target = reward + discount × max next Q. A terminal target equals its reward."),
        ...calculations.map(c=>c.side+" · "+c.action+tr(" 的目标 "," target ")+qnum(c.target)+
          tr("，改变量 "," · ΔQ ")+qnum(c.after-c.before,8))]));
      put("rawQ",JSON.stringify({alpha,gamma,updates:calculations},null,2));
      put("billNote",tr("截至真实步 "+(m.t+m.h)+"，含共同前缀。两臂都为干预时的模拟付费。",
        "Through real step "+(m.t+m.h)+", including the shared prefix. Both arms paid for the intervention query."));
      const items = {real:tr("真实步","Real steps"), charged:tr("计费模拟调用","Paid simulator calls"),
        used:tr("使用答案","Answers used"),discarded:tr("丢弃答案","Answers discarded"),
        replay_writes:tr("原经验回放写入","Replay writes"),updates:tr("Q 更新合计","Total Q updates")};
      html("bills",head([tr("累计","Cumulative"),"M","R"])+"<tbody>"+
        Object.entries(items).map(([k,v])=>row(v,[m.bill.M[k],m.bill.R[k]])).join("")+"</tbody>");
      const w=data.work;
      const thousands=v=>v.toLocaleString("en-US");
      html("work",msg([
        tr("未干预锚点共 "+thousands(w.anchor_real)+" 个真实步和同量模拟步。另执行 "+w.snapshot_real+" 次真实更新来截取前缀。",
           "Factual anchors used "+thousands(w.anchor_real)+" real steps and as many calls. Snapshot copies added "+w.snapshot_real+" real updates."),
        tr("全部在线分叉副本另走 "+thousands(w.branch_real)+" 个真实步、调用 "+thousands(w.branch_sim)+" 次模拟、更新 Q "+thousands(w.branch_updates)+" 次。",
           "Branch copies added "+thousands(w.branch_real)+" real steps, "+thousands(w.branch_sim)+" simulator calls and "+thousands(w.branch_updates)+" Q updates."),
        tr("自回放和交叉回放各更新 "+thousands(w.cross_replay_updates)+" 次。前向与反向各评估 "+thousands(w.forward)+" 格。",
           "Self and cross replays each made "+thousands(w.cross_replay_updates)+" updates. Forward and backward evaluation each covered "+thousands(w.forward)+" cells.")
      ]));
    }

    function robustness(m) {
      const primary=contrasts(m.record.points[p.horizons.indexOf(p.primary)]);
      const rev=m.reverse;
      const detail=tr("同一写入固定到 h = 128 比较。保留 M，只有候选动作列表不同时才反向配对 R。两种配对都保持各臂的抽样分布。",
        "Compared at h = 128 for the same first write. Keep M and reverse R’s choice index only for differing menus. Both pairings preserve marginal action distributions.");
      let rows=head([tr("配对方式","Pairing"),"D","F","|D − F|"])+"<tbody>";
      for (const [title,x] of [[tr("主配对","Primary"),primary],[tr("次配对","Alternate"),rev]]) {
        rows+=row(title,[number(x.D),number(x.F),esc(pp(x.abs_E,2,false))]);
      }
      let content=msg([detail])+'<table aria-label="'+tr("128 步配对敏感性，百分点","128-step sensitivity in pp")+'">'+rows+"</tbody></table>";
      const g=data.reverse.group;
      content+=msg([tr("全部位置的次配对平均绝对偏差为 "+pp(g.mean.abs_E,3,false)+unit()+"，95% 区间 "+formatCI(g.ci95.abs_E)+"。主结果始终使用原配对。",
        "Across all positions the alternate mean absolute gap is "+pp(g.mean.abs_E,3,false)+" pp, 95% CI "+formatCI(g.ci95.abs_E)+". The primary result retains the original pairing.")]);
      if (data.repeats) {
        const f=data.repeats, item=f.positions[view.key], planned=f.plannedSeeds.includes(m.seed);
        const part=planned?tr("本位置在预先抽定的子集中，扩展复算时重复编号只计一次。","This position was in the planned subset. Overlapping trials are counted once."):
          tr("本位置来自查看主表后补做的扩展。","This position was included in the exploratory extension after the primary results were known.");
        content+='<div class="inset">'+msg([
          tr("保持首笔写入不变，为本位置重抽 "+f.n+" 对后续随机路径，仍看 128 步。"+part,
            "Holding this first write fixed, redraw "+f.n+" paired futures through 128 steps. "+part),
          tr("按主配对逐条取绝对值再平均为 "+pp(item.abs_E,3,false)+unit()+"。先平均 E 再取绝对值为 "+pp(item.abs_mean_E,3,false)+unit()+"。",
            "For the primary pairing, mean |E| is "+pp(item.abs_E,3,false)+" pp. Taking the absolute value after averaging gives "+pp(item.abs_mean_E,3,false)+" pp."),
          tr("D 达到 +1 个百分点的有 "+item.positive+" 条，达到 −1 个百分点的有 "+item.negative+" 条。其余为小变化或数值零。",
            "D reached at least +1 pp on "+item.positive+" paths and at most −1 pp on "+item.negative+". Other paths were small or zero."),
          tr("这些随机路径共用一个前缀，不增加独立训练种子数。",
            "All these paths share a prefix. The number of independent training seeds stays fixed.")
        ])+"</div>";
      }
      if (data.evidence) {
        const extra=data.evidence.conditional, result=extra.positions[view.key];
        if (result) {
          const a=result.means, c=result.counts, n=extra.n.toLocaleString("en-US");
          content+='<div class="inset">'+msg([
            tr("另对四个事后例子增加精度。本例共 "+n+" 对未来，包含上面的 "+data.repeats.n+" 对。",
               "Four post-selected examples received additional draws. Here the "+n+" paired paths include the "+data.repeats.n+" pairs above."),
            tr("条件平均 D 为 "+pp(a.D,3)+"，F 为 "+pp(a.F,3)+"。逐路径平均 |E| 为 "+pp(a.abs_E,3,false)+"，|平均 E| 为 "+pp(a.abs_mean_E,3,false)+unit()+"。",
               "Conditional mean D is "+pp(a.D,3)+" pp and F is "+pp(a.F,3)+" pp. Mean |E| is "+pp(a.abs_E,3,false)+" pp, while |mean E| is "+pp(a.abs_mean_E,3,false)+" pp."),
            tr("D 实质正向 "+c.positive_D+" 条，实质负向 "+c.negative_D+" 条。大偏差 "+c.large+" 条，D 和 F 实质反向 "+c.opposite+" 条。",
               "D is materially positive on "+c.positive_D+" paths and materially negative on "+c.negative_D+". Large gaps occur on "+c.large+" paths and opposite directions on "+c.opposite+"."),
            tr("平均 D 的蒙特卡洛标准误为 "+pp(result.se.D,3,false)+unit()+"，只衡量该前缀下的抽样波动。",
               "The Monte Carlo standard error of mean D is "+pp(result.se.D,3,false)+" pp, conditional on this particular prefix.")
          ])+"</div>";
          const paired=result.paired_D, blocks=result.blocks;
          const title=tr("两种配对下的平均 D，百分点","Mean D under each pairing, in pp");
          const fixed=(v,signed=true)=>'<span title="'+esc(v*100)+'">'+esc(pp(v,3,signed))+"</span>";
          const groups=[["first",1],["added",paired.first.n+1],["all",1]];
          content+='<table id="casePairs"><caption>'+esc(title)+'</caption>'+
            head([tr("未来编号","Future IDs"),tr("主配对","Primary"),tr("次配对","Alternate"),tr("差的标准误","SE of gap")])+
            "<tbody>"+groups.map(([key,lo])=>{
              const cell=paired[key];
              return row(lo+"–"+(lo+cell.n-1),[fixed(cell.primary.mean),fixed(cell.reverse.mean),
                fixed(cell.delta.se,false)],key==="added"?"selected":"");
            }).join("")+"</tbody></table>";
          const change=pp(paired.added.delta.mean,3);
          content+=msg([tr("仅看新增编号，次配对减主配对为 "+change+" 个百分点。标准误按同一编号成对计算。将新增编号每 "+
             blocks.size+" 条分组，"+blocks.n+" 组中有 "+blocks.opposite+" 组的两个平均 D 幅度均达 1 个百分点且方向相反。",
             "On the additional IDs alone, alternate minus primary is "+change+" pp. The standard error pairs outcomes by ID. In "+
             blocks.opposite+" of "+blocks.n+" new groups of "+blocks.size+", both mean contrasts reached 1 pp in magnitude with opposite signs.")]);
        }
      }
      html("robust",content);
    }
    function timeline(m) {
      if (!data.evidence) return;
      $("window").hidden=false;
      const block=data.evidence.time.positions[m.key], span=block.primary_spell;
      const lines=[tr("每个完整真实步都已结算该步的模拟写入。以下是原轨迹的事后追踪，覆盖完整的 512 步。",
                      "A complete real step includes its associated simulator update. This post hoc check covers all 512 steps of the original continuations.")];
      if (block.first_any) {
        const at=block.first_any;
        lines.push(tr("首次超过零值容差发生在 h = "+at.h+(at.stage==="real"?" 的真实写入后。":" 的模拟写入后。"),
          "The gap first exceeded numerical tolerance at h = "+at.h+" after the "+(at.stage==="real"?"real":"simulated")+" update."));
      } else {
        lines.push(tr("所有中间检查点均未发现超过零值容差的偏差。",
                      "The gap stayed within the zero tolerance at every intermediate check."));
      }
      if (block.large_steps>0) {
        lines.push(tr("完整步中有 "+block.large_steps+" 步的绝对偏差至少 5 个百分点，分布在 "+block.large_spells+" 个连续区段中。首次在 h = "+block.first_large+"，最后一次在 h = "+block.last_large+"。",
                      "The gap reached 5 pp at "+block.large_steps+" complete steps across "+block.large_spells+" runs. First at h = "+block.first_large+", last at h = "+block.last_large+"."));
        if (span) lines.push(tr("覆盖第 128 步的连续区段为 h = "+span[0]+" 至 "+span[1]+"。",
                               "The run containing step 128 extends from h = "+span[0]+" to "+span[1]+"."));
      } else {
        lines.push(tr("没有完整步达到 5 个百分点的偏差。","No complete step reached a 5 pp gap."));
      }
      lines.push(tr("第 127、128、129 步的 D − F 依次为 ","D − F at steps 127, 128 and 129, respectively, is ")+
        block.neighborhood.map(v=>pp(v,3)).join(" / ")+unit()+tr("。","."));
      let content=msg(lines);
      if (block.points) {
        content+='<table aria-label="'+tr("代表性时刻的差值，百分点","Selected moments in pp")+'">'+
          head(["h","D","F","D − F"])+"<tbody>"+block.points.map(([h,MM,MR,RM,RR])=>{
            const q=contrasts({MM,MR,RM,RR});
            return row(h,[number(q.D),number(q.F),number(q.E)],h===p.primary?"selected":"");
          }).join("")+"</tbody></table>";
      }
      html("timeDetail",content);
      const steps=block.nextWrites;
      $("nextWrites").hidden=!steps;
      if (!steps) {
        html("nextWrites","");
        return;
      }
      const at128=m.record.points.find(pt=>pt.h===p.primary);
      const codes=["MM","MR","RM","RR"];
      const magnitude=k=>abs(steps[1].values[k]-at128[k]);
      const strongest=codes.reduce((a,b)=>magnitude(b)>magnitude(a)?b:a);
      const titles=tr("第 129 步的两次写入","The two updates at step 129");
      const readout=tr("每格依次列出第 128 步结束、下一次真实写入、随后模拟写入的成功率。展开查看动作值和贪心集合。",
        "Read each cell from the end of step 128 through the next real update and then the simulator update. Expand to inspect action values and greedy sets.");
      function updateLine(record,cell) {
        const v=record.updates[cell], before=v.best_before.join(", "), after=v.best_after.join(", ");
        const kind=record.stage==="real"?tr("真实写入","Real update"):tr("模拟写入","Model update");
        const q=tr("目标 ","Target ")+qnum(v.target,8)+" · Q "+qnum(v.old,8)+" → "+qnum(v.new,8);
        const label=tr("贪心集合 ","Greedy set ");
        const pref=before===after ? "{"+before+"} · "+tr("未改变","unchanged") :
          "<em>"+esc("{"+before+"} → {"+after+"}")+"</em>";
        return '<div class="trace-step" data-stage="'+record.stage+'"><strong>'+
          esc(kind+" #"+v.update_number+" · "+v.action)+"</strong><span>"+esc(stateText(v.s))+
          "</span><span>"+esc(q)+"</span><span>"+esc(label)+(before===after?esc(pref):pref)+"</span></div>";
      }
      const info=codes.map(k=>{
        const probabilities=[at128[k],...steps.map(frame=>frame.values[k])];
        return '<details data-trace-cell="'+k+'"'+(k===strongest?" open":"")+'><summary><b>'+k+
          "</b>"+esc(probabilities.map(rate).join(" → "))+"</summary>"+
          steps.map(step=>updateLine(step,k)).join("")+"</details>";
      });
      html("nextWrites","<strong>"+esc(titles)+"</strong><p>"+esc(readout)+"</p>"+info.join(""));
    }
    function population(m) {
      const stats=data.groups[m.h], g=stats.all, n=g.events, l=g.largest, c=g.counts;
      put("sampleSize",tr(g.n+" 颗种子 · "+n+" 个位置",g.n+" seeds · "+n+" positions"));
      put("sampleIntro",tr("h = "+m.h+"。九个相关位置随每颗种子一起移动。平均 D 为 "+pp(g.mean.D,3)+unit()+"，平均 F 为 "+pp(g.mean.F,3)+
        unit()+"，平均 D − F 为 "+pp(g.mean.E,3)+unit()+"。",
        "At h = "+m.h+", each seed contributes nine related positions. Mean D is "+pp(g.mean.D,3)+" pp, mean F is "+pp(g.mean.F,3)+
        " pp, and mean D − F is "+pp(g.mean.E,3)+" pp."));
      html("byMap",head([tr("地图","Map"),tr("均值","Mean"),tr("95% 区间","95% CI"),tr("≥5 点","≥5 pp")])+"<tbody>"+
        ["all",...p.maps].map(k=>{
          const a=stats[k];
          return row(label(k),[esc(pp(a.mean.abs_E,3,false)),esc(formatCI(a.ci95.abs_E)),a.counts.large+" / "+a.events],k===m.map?"selected":"");
        }).join("")+"</tbody>");
      put("leaveOne",l.share === null ? tr("全部位置的误差都是零，无最大贡献占比。","Every gap is zero. No contribution share is defined.") :
        tr("贡献最大的种子 "+l.seed+" 占绝对误差总和的 "+rate(l.share)+"。只作敏感性检查，去掉它后均值为 "+pp(l.without,3,false)+unit()+"。",
        "Seed "+l.seed+" contributes "+rate(l.share)+" of the total absolute gap. Omitting it for sensitivity alone gives "+pp(l.without,3,false)+" pp."));
      const q=g.quantiles.event_q;
      put("tailNote",tr("分母为全部位置。|D − F| 中位数为 "+pp(q["0.5"],3,false)+"，第 99 百分位为 "+pp(q["0.99"],3,false)+unit()+"。",
        "Denominator is all positions. Median |D − F| is "+pp(q["0.5"],3,false)+" pp and its 99th percentile is "+pp(q["0.99"],3,false)+" pp."));
      const lines=[
        [tr("在线差为零","Zero online contrast"),c.zero_D],
        [tr("锁流偏差为零","Zero gap"),c.zero_E],
        [tr("偏差 ≥ 5 个百分点","Gap ≥ 5 pp"),c.large],
        [tr("在线与锁流反向","Opposite D and F"),c.opposite],
        [tr("即时与延后反向","Opposite now and later"),c.opposite_now]
      ];
      html("tail",lines.map(([title,k])=>'<div class="tally"><span>'+title+"</span>"+track(k/n)+'<strong title="'+rate(k/n)+'">'+k+" / "+n+"</strong></div>").join(""));
      put("eligible",tr("反向须异号且两侧都至少 1 个百分点。D 与 F 同时达到门槛的有 "+c.eligible+" 个位置。各项可能重叠。",
        "Opposite requires different signs and at least 1 pp on both sides. D and F both meet that threshold in "+c.eligible+" positions. Categories can overlap."));
      const online=g.signs.D.positive+g.signs.D.negative;
      put("thresholdNote",tr("在线差的绝对值达到 1 个百分点的有 "+online+" 个。漏掉指在线达到门槛而锁流未达到，反之记为多报。平均绝对误差以百分点计。下方可逐个筛选。",
        "At "+online+" positions |D| reaches 1 pp. Missed means only the online contrast reaches 1 pp. Extra means only the fixed record does. Mean absolute errors are in pp. Use the filters below to inspect cases."));
      html("screen",head([tr("固定方式","Lock"),tr("平均绝对误差","Mean abs. error"),tr("漏掉","Missed"),tr("多报","Extra"),tr("反向","Opposite")])+
        "<tbody>"+[["FM","_M","abs_EM"],["FR","_R","abs_ER"],["F","","abs_E"]].map(([k,suffix,gap])=>{
          const both=c["eligible"+suffix], locked=g.signs[k].positive+g.signs[k].negative;
          return row(suffix ? "F<sub>"+suffix.slice(-1)+"</sub>" : "F",
            [esc(pp(g.mean[gap],3,false)),online-both,locked-both,c["opposite"+suffix]]);
        }).join("")+"</tbody>");
      if (data.evidence) {
        $("draws").hidden=false;
        const a=data.evidence.planned, n=data.repeats.n;
        const series=Object.entries(data.evidence.census);
        html("drawsText",msg([
          tr("固定首次写入，在同一位置重抽 "+n+" 对未来。先逐条取绝对值保留每条路径的误差。先在位置内平均有符号差，再取绝对值，方向相反的误差会抵消。单位都是百分点。",
            "Redraw "+n+" paired futures at each fixed first write. Mean |E| keeps each path’s error magnitude. For |mean E| the signs can cancel within a position before taking its absolute value. Both are in pp."),
          tr("预先抽定 "+a.seeds+" 颗种子、"+a.events+" 个位置。128 步时，这两项依次为 "+pp(a.mean.abs_E,3,false)+" 和 "+pp(a.mean.abs_mean_E,3,false)+"。下表是扩展到全部 "+g.n+" 颗种子的探索结果，重叠路径只计一次。",
            "For the planned "+a.seeds+" seeds and "+a.events+" positions at 128 steps, the estimates are "+pp(a.mean.abs_E,3,false)+" and "+pp(a.mean.abs_mean_E,3,false)+" pp, respectively. The exploratory table covers all "+g.n+" seeds and counts overlapping paths once.")
        ]));
        html("drawsTable",head(["h",tr("逐条平均 |E|","Mean |E|"),tr("逐位置 |平均 E|","Avg. |mean E|"),tr("次配对平均 |E|","Alt. mean |E|")])+
          "<tbody>"+series.map(([h,b])=>row(h,[b.primary.mean.abs_E,b.primary.mean.abs_mean_E,b.reverse.mean.abs_E].map(v=>
            '<span title="'+esc(v*100)+'">'+esc(pp(v,3,false))+"</span>"),Number(h)===m.h?"selected":"")).join("")+"</tbody>");
        put("drawsNote",tr("复验共用原训练前缀。有限次重抽仍有噪声，无法消除训练种子的不确定性。主指标使用原来每个位置的一条配对路径。",
          "These checks reuse the original training prefixes. Finite draws introduce noise and leave uncertainty across training seeds. The primary estimate uses the original paired path for each position."));
      }
      atlas();
    }
    function atlas() {
      const records=ranked(data,view.h,filter), total=records.length, pages=Math.ceil(total/byPage);
      page=max(0,min(pages-1,page));
      put("atlasNote",tr("h = "+view.h+"，符合条件 "+total+" 个。选择种子和步数组合可在上方查看。所有差值均为百分点。",
        "At h = "+view.h+", "+total+" positions match. Choose a seed and step to inspect the case above. Differences are in pp."));
      const fields=[
        [tr("种子 · 步","Seed · step"),""],[tr("地图","Map"),""],["D",""],["F",""],
        ["D − F","secondary"],["|D − F|",""],[tr("首次动作分歧","First action split"),"optional"]
      ];
      const thead="<thead><tr>"+fields.map(([name,cls])=>'<th scope="col" class="'+cls+'">'+name+"</th>").join("")+"</tr></thead>";
      const body=records.slice(page*byPage,(page+1)*byPage).map(m=>{
        const selected=m.key===view.key;
        return '<tr class="'+(selected?"selected":"")+'"><th scope="row"><button type="button" data-open="'+esc(m.key)+
          '" aria-label="'+esc(label(m.map)+" · "+m.seed+" · t = "+m.t)+'" aria-pressed="'+selected+'">'+m.seed+
          " · "+m.t+"</button></th><td>"+label(m.map)+"</td><td>"+number(m.D)+"</td><td>"+number(m.F)+
          '</td><td class="secondary">'+number(m.E)+'</td><td>'+esc(pp(m.abs_E,2,false))+
          '</td><td class="optional">'+(m.first.action===null?blank():"h = "+m.first.action)+"</td></tr>";
      }).join("");
      html("atlas",total ? '<table aria-labelledby="atlasTitle" aria-describedby="atlasNote">'+thead+"<tbody>"+body+"</tbody></table>" :
        msg([tr("该时距没有符合条件的位置。","No positions match at this horizon.")]));
      $("pager").hidden=pages<=1;
      if (pages>1) {
        put("prev",tr("上一页","Previous")); put("next",tr("下一页","Next"));
        put("page", (page+1)+" / "+pages);
        $("prev").disabled=!page; $("next").disabled=page+1===pages;
      }
    }
    function identities(m) {
      const file="main-"+m.seed+"-"+m.map+".json";
      const info=[
        "config/write-plan.json · config/write-lock.json",
        "runs/012/cells/"+file+"   t="+m.t+"   h="+m.h,
        "runs/014/cells/"+file,
        "runs/012/analysis/main.csv",
        "design SHA-256   "+data.signature,
        "cell SHA-256     "+m.record.science,
        "M tape SHA-256   "+m.record.tapes.M,
        "R tape SHA-256   "+m.record.tapes.R,
        "view SHA-256     "+data.sha256
      ];
      html("identities",msg([tr("记录的四格顺序为 MM、MR、RM、RR。下方经验流摘要覆盖全部 512 步。下载可查看未舍入读数及全部时距。",
        "Cell order is MM, MR, RM, RR. Tape hashes cover all 512 steps. The case download contains unrounded observations at every horizon.")])+
        "<pre>"+esc(info.join("\n"))+"</pre>"+
        msg([tr("第一条命令只检查页面。第二条需本机完整的研究单元。第三条明确启动独立整数复算，浏览本页不会执行。",
          "The first command checks this page. The second requires the full local study. Only the third explicitly runs the independent integer reconstruction.")])+
        "<pre>python tools/build_write_view.py --check-page\npython tools/build_write_view.py --verify\npython tools/check_write_reference.py main --fresh --seed "+m.seed+"</pre>");
    }
    function render(localize=false) {
      if (localize) localized();
      const m=inspect(data,view);
      $("map").value=m.map; $("seed").value=m.seed; $("time").value=m.t;
      $("h"+m.h).checked=true;
      for (const button of $("examples").querySelectorAll("button")) {
        button.setAttribute("aria-pressed",String(m.key===data.examples[button.dataset.example] && m.h===p.primary));
      }
      const marker=Object.keys(data.examples).find(k=>m.key===data.examples[k]);
      const prefix=view.invalid ? tr("未识别地址，已回到默认个例。","Unrecognized address. Showing the default case. ") : "";
      const selection=[label(m.map),tr("种子 ","seed ")+m.seed,"t = "+m.t,"h = "+m.h,
        "D "+pp(m.D)+unit(),"F "+pp(m.F)+unit()];
      if (marker && m.h===p.primary) selection.push(tr("事后选例","post-selected")+" · "+label(marker));
      put("selection",prefix+selection.join("  /  "));
      matrix(m); divergences(m); source(m); robustness(m); timeline(m); population(m); identities(m);
    }
    function replace(next) {
      const localize=next.lang!==view.lang;
      if (next.h!==view.h) page=0;
      view={lang:next.lang,key:next.key,h:next.h};
      const hash=address(view);
      if (win.location.hash!==hash) {
        try { win.history.replaceState(null,"",hash); }
        catch { win.location.replace(hash); }
      }
      render(localize);
    }
    function save() {
      const rec=caseFile(data,view), content=JSON.stringify(rec,null,2)+"\n";
      const blob=new win.Blob([content],{type:"application/json;charset=utf-8"});
      const a=doc.createElement("a");
      a.href=win.URL.createObjectURL(blob);
      a.download=["C1",rec.map,rec.seed,rec.t,rec.h].join("-")+".json";
      doc.body.append(a); a.click(); a.remove();
      win.setTimeout(()=>win.URL.revokeObjectURL(a.href),1500);
    }
    html("horizons",p.horizons.map(h=>'<label><input id="h'+h+'" type="radio" name="h" value="'+h+'"><span>'+h+"</span></label>").join(""));
    html("pager",'<button id="prev" type="button"></button><span id="page" aria-live="polite"></span><button id="next" type="button"></button>');
    doc.addEventListener("click",event=>{
      const button=event.target.closest("button,[data-jump]");
      if (!button) return;
      const {jump:target,example,time,open}=button.dataset;
      if (target) { event.preventDefault(); jump(target); }
      else if (example) replace({...view,key:data.examples[example],h:p.primary});
      else if (time) {
        replace({...view,h:Number(time)});
        $("overTime").querySelector('[data-time="'+time+'"]').focus({preventScroll:true});
      } else if (open) { replace({...view,key:open}); jump("selector"); }
      else if (button.id==="language") replace({...view,lang:tr("en","zh")});
      else if (button.id==="save") save();
      else if (button.id==="prev" || button.id==="next") {
        page+=button.id==="prev"?-1:1; atlas();
        if (button.disabled) $(button.id==="prev"?"next":"prev").focus({preventScroll:true});
      }
    });
    for (const id of ["map","seed","time"]) $(id).addEventListener("change",()=>{
      replace({...view,key:["map","seed","time"].map(id=>$(id).value).join("/")});
    });
    $("horizons").addEventListener("change",event=>replace({...view,h:Number(event.target.value)}));
    $("filter").addEventListener("change",()=>{filter=$("filter").value; page=0; atlas();});
    win.addEventListener("hashchange",()=>{
      const next=route(win.location.hash,data), change=next.lang!==view.lang;
      page=0; view=next; render(change);
    });
    render(true);
  }
  return {initial, route, address, contrasts, direction, inspect, caseFile, ranked, mount};
})();
if (typeof module !== "undefined" && module.exports) module.exports=WriteComparison;
else WriteComparison.mount(document,window);
