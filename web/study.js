"use strict";
const LabStudy = (() => {
  const $ = id => document.getElementById(id);
  const colors={A:"#455e78",B:"#995f0b",C:"#2b55bd",D:"#00715a",M:"#bd394c",R:"#803ba5"};
  const styles={A:"4 4",B:"",C:"",D:"8 4",M:"4 3",R:""};
  const label={A:"真实",B:"回放",C:"分支",D:"误差优先",M:"多步",R:"逆序"};
  const layouts={all:"三图平均",short:"短延迟",medium:"中延迟",long:"长延迟"};
  const fmt = x => x.toLocaleString("zh-CN",{maximumFractionDigits:1});
  const pct = x => (100*x).toFixed(1)+"%";
  const area = x => x>0 && x<0.001 ? x.toPrecision(2) : x.toFixed(3);
  const sign = x => (x>0 ? "+" : x<0 ? "−" : "")+area(Math.abs(x));
  const dot = k => '<i class="swatch" style="--line-color:'+colors[k[0]]+'"></i>';
  const shortName = m => m+" "+label[m[0]];
  const number = (v,sd,format) => format(v)+(sd === null ? "" : '<small>± '+format(sd)+'</small>');
  function setup(study,download,goTo,seedView) {
    const cfg=study.config;
    let axis="real", level="all", k=1, probe=cfg.intervals;
    const hidden=new Set();
    let active=[], block, left=50, usable=620;
    $("studyCaption").textContent=cfg.seeds.length+" 个配对训练种子，每张图单独训练，每个预算点冻结评估 "+
      cfg.episodes+" 次。横轴始终使用当前选择的预算。";
    $("downloadResults").onclick=() => download("metrics-"+study.run+".json",study);
    for (const item of Object.keys(study.views.real)) $("layout").add(new Option(layouts[item],item));
    for (const n of [1,2,4]) if (study.views.real.all.rows["C"+n])
      $("count").add(new Option(n+" 次",String(n)));
    function render() {
      block=study.views[axis][level];
      const rows=block.rows;
      active=["A","B"+k,"C"+k,"D"+k,...(k===4?["M4","R4"]:[])].filter(m => rows[m]);
      if (active.every(m=>hidden.has(m))) hidden.clear();
      document.querySelectorAll("[data-axis]").forEach(btn => {
        btn.setAttribute("aria-pressed",String(btn.dataset.axis===axis));
      });
      $("chartTitle").textContent=layouts[level]+"的学习曲线";
      $("series").innerHTML=active.map(m =>
        '<button type="button" data-curve="'+m+'" aria-pressed="'+!hidden.has(m)+'">'+
        dot(m)+shortName(m)+'</button>').join("");
      $("metricNote").textContent="预算上限为 "+fmt(cfg.budget)+
        (axis==="real" ? " 个真实步。模拟另计。" : " 次训练转移。模型组实际走 "+fmt(cfg.budget/(k+1))+" 步。")+
        "相邻评估点相隔 "+fmt(cfg.budget/cfg.intervals)+" 个预算单位。";
      document.querySelector("#performance tbody").innerHTML=active.map(m => {
        const r=rows[m];
        return '<tr><td>'+dot(m)+' '+shortName(m)+'</td><td>'+number(r.rate,r.rate_sd,pct)+'</td><td>'+
          number(r.auc,r.auc_sd,area)+'</td><td>'+r.reached+" / "+r.n+
          '</td><td>'+r.end_reached+" / "+r.n+'</td><td>'+
          (r.median_first===null ? "未达标" : fmt(r.median_first))+'</td><td>'+
          number(r.error,r.error_sd,pct)+'</td></tr>';
      }).join("");
      document.querySelector("#costs tbody").innerHTML=active.map(m => {
        const r=rows[m];
        return '<tr><td>'+shortName(m)+'</td>'+["real","sim","replay","updates","eval_steps","nodes"]
          .map(key=>'<td>'+fmt(r[key])+'</td>').join("")+
          '<td>'+r.training_s.toFixed(3)+'</td><td>'+r.measured_s.toFixed(3)+'</td></tr>';
      }).join("");
      const pairs=["C"+k+"-B"+k,"D"+k+"-C"+k,...(k===4 ? ["M4-C4","R4-M4"] : ["C"+k+"-A"])];
      $("comparison").innerHTML=pairs.filter(name=>block.pairs[name]).map(name => {
        const delta=block.pairs[name], uncertain=delta.low<=0 && delta.high>=0;
        return '<div><strong>'+name.replace("-"," 减 ")+'　面积差 '+sign(delta.mean)+'</strong><p>'+
          "95% 区间 ["+sign(delta.low)+", "+sign(delta.high)+"]"+(uncertain?"，尚不能区分。":"。")+"</p></div>";
      }).join("");
      seedView.render(axis,level,k,active);
      chart();
    }
    function chart() {
      const w=Math.max(210,$("chart").clientWidth), h=w<560 ? 285 : 322;
      const top=29, bottom=h-53;
      left=49; usable=w-left-24;
      const x=i=>left+usable*i/cfg.intervals, y=v=>bottom-(bottom-top)*v;
      const axisName=axis==="real" ? "真实环境步数" : "真实与模拟转移总数";
      const text=(px,py,s,anchor="middle",fill="#526981",size=12) =>
        '<text x="'+px+'" y="'+py+'" text-anchor="'+anchor+'" font-size="'+size+'" fill="'+fill+'">'+s+'</text>';
      let graphics=text(0,13,"成功率","start","#314f6b",13);
      for (let mark=0; mark<=5; mark++) {
        const py=y(mark/5), highlight=mark===4;
        graphics+=text(left-9,py+4,mark*20+"%","end");
        graphics+='<path d="M'+left+' '+py+'h'+usable+'" stroke="'+(highlight?"#859cb3":"#dbe5ee")+
          '" stroke-dasharray="'+(highlight?"4 4":"none")+'"/>';
      }
      const nTicks=Math.min(cfg.intervals,w<335 ? 2 : w<520 ? 4 : 5);
      for (let i=0; i<=nTicks; i++) {
        const index=Math.round(i*cfg.intervals/nTicks);
        graphics+='<g data-probe="'+index+'">'+
          text(x(index),bottom+20,fmt(index*cfg.budget/cfg.intervals))+'</g>';
      }
      graphics+=text(left+usable/2,h-5,axisName,"middle","#314f6b",13);
      graphics+='<path d="M'+x(probe)+' '+top+'V'+bottom+'" stroke="#7290aa" stroke-width="1.3"/>';
      const visible=active.filter(m=>!hidden.has(m));
      for (const m of visible) {
        const line=block.rows[m].curve.map((v,i)=>x(i).toFixed(2)+","+y(v).toFixed(2)).join(" ");
        graphics+='<polyline points="'+line+'" fill="none" stroke="'+colors[m[0]]+'" stroke-width="2.6" '+
          'stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="'+styles[m[0]]+'"/>';
      }
      for (const m of visible) {
        const py=y(block.rows[m].curve[probe]);
        graphics+='<circle cx="'+x(probe)+'" cy="'+py+'" r="4.3" fill="'+colors[m[0]]+'" stroke="white" stroke-width="1.6"/>';
      }
      $("chart").innerHTML='<svg role="img" viewBox="0 0 '+w+' '+h+'" aria-label="横轴为'+axisName+
        '，纵轴为成功率，可使用下方滑杆读出各点">'+graphics+'</svg>';
      $("probeLabel").textContent="预算 "+fmt(probe*cfg.budget/cfg.intervals);
      $("probeText").innerHTML=visible.map(m=>'<span>'+dot(m)+' '+m+' <b>'+
        pct(block.rows[m].curve[probe])+'</b></span>').join("");
      $("probe").value=String(probe);
    }
    $("budget").onclick=e=>{
      const btn=e.target.closest("[data-axis]");
      if (btn) { axis=btn.dataset.axis; render(); }
    };
    $("layout").onchange=e=>{level=e.target.value; render();};
    $("count").onchange=e=>{k=Number(e.target.value); hidden.clear(); render();};
    $("series").onclick=e=>{
      const btn=e.target.closest("[data-curve]");
      if (!btn) return;
      const m=btn.dataset.curve;
      if (hidden.has(m)) hidden.delete(m);
      else if (active.filter(v=>!hidden.has(v)).length>1) hidden.add(m);
      btn.setAttribute("aria-pressed",String(!hidden.has(m))); chart();
    };
    $("probe").max=String(cfg.intervals);
    $("probe").oninput=e=>{probe=Number(e.target.value); chart();};
    function point(e) {
      // A whole tick label points to one sample, even on a tightly spaced axis.
      const tick=e.target.closest("[data-probe]");
      const px=e.clientX-$("chart").getBoundingClientRect().left;
      const i=tick ? Number(tick.dataset.probe) :
        Math.max(0,Math.min(cfg.intervals,Math.round((px-left)*cfg.intervals/usable)));
      if (probe!==i) {probe=i; chart();}
    }
    $("chart").onpointerdown=point;
    $("chart").onpointermove=e=>{ if (e.pointerType==="mouse") point(e); };
    window.addEventListener("resize",()=>{if (!$("study").hidden) chart();});
    const fail=study.failure;
    if (fail) {
      $("failure").innerHTML='<h2>固定总转移下的最大退步</h2><p>在 C1 减 B1 的全部 '+
        fail.count+' 个地图与种子组合中，'+layouts[fail.map]+'的种子 '+fail.seed+' 面积差为 '+sign(fail.delta)+
        '。末端成功次数分别为 '+fail.cwins+' / '+cfg.episodes+' 和 '+fail.bwins+' / '+cfg.episodes+
        '。此处特意展示最差组合，不能代表平均表现。</p>'+
        (fail.example ? '<button class="subtle" id="showFailure" type="button">回放学得的失败案例</button>' : "");
      if (fail.example) $("showFailure").onclick=()=>goTo(fail.example);
    }
    if (study.checks?.length)
      $("sensitivity").innerHTML='<h2>改变输入或时钟表示</h2>'+
        study.checks.map(message=>'<p>'+message+'</p>').join("");
    return {render};
  }
  return {setup};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabStudy;
