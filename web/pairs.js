/* Saved evaluation counts only. AUC numerators stay integral through all map and seed sums. */
"use strict";
const LabPairs = (() => {
  const axes=["real","total"];
  const levels={all:"三图平均",short:"短延迟",medium:"中延迟",long:"长延迟"};
  const format=n=>n.toLocaleString("zh-CN");
  const signed=x=>(x<0?"−":x>0?"+":"")+Math.abs(x).toFixed(4);
  const names={A:"真实",B:"回放",C:"分支",D:"误差优先",M:"多步",R:"逆序"};
  const method=m=>m+" "+names[m[0]];
  function requirePair(valid,message) {
    if (!valid) throw Error("配对数据不完整 · "+message);
  }
  function create(study) {
    const {seeds,maps,episodes,intervals,budget}=study.config;
    const index=new Map();
    const key=(axis,method,map,seed)=>[axis,method,map,seed].join("/");
    requirePair(seeds.length>1 && new Set(seeds).size===seeds.length &&
      maps.length && new Set(maps).size===maps.length,"地图和种子");
    for (const r of study.observations) {
      const id=key(r.axis,r.method,r.map,r.seed);
      requirePair(!index.has(id) && r.curve.length===intervals+1,id);
      let score=0;
      for (const [i,rate] of r.curve.entries()) {
        const wins=rate*episodes;
        requirePair(Number.isInteger(wins) && wins>=0 && wins<=episodes,id);
        score+=wins*(i===0 || i===intervals?1:2);
      }
      requirePair(Math.abs(r.auc-score/(2*intervals*episodes))<1e-12,id);
      index.set(id,{score,raw:r.raw_method,real:r.real,sim:r.sim,replay:r.replay,updates:r.updates});
    }
    return function compare(pair,level) {
      const [a,b]=pair.split("-");
      const layouts=level==="all"?maps:[level], unit=2*intervals*episodes;
      requirePair(layouts.every(m=>maps.includes(m)),level);
      const denominator=unit*layouts.length, costs={}, summary={};
      const points=seeds.map(seed=>({seed}));
      for (const axis of axes) {
        costs[axis]={};
        const saved=study.views[axis][level].pairs[pair];
        requirePair(saved && saved.n===seeds.length,pair);
        function cell(m,map,seed) {
          const id=key(axis,m,map,seed), row=index.get(id);
          requirePair(row,id);
          const {score,...counts}=row;
          const cost=costs[axis][m] ??= counts;
          requirePair(Object.keys(cost).every(k=>cost[k]===counts[k]),id);
          return score;
        }
        let left=0,right=0,positive=0,negative=0;
        const gaps=[];
        for (const p of points) {
          const byMap=layouts.map(map=>({map,left:cell(a,map,p.seed),right:cell(b,map,p.seed)}));
          const x=byMap.reduce((sum,r)=>sum+r.left,0),y=byMap.reduce((sum,r)=>sum+r.right,0);
          gaps.push(x-y);
          left+=x; right+=y; positive+=x>y; negative+=x<y;
          p[axis]={left:x/denominator,right:y/denominator,gap:(x-y)/denominator,byMap};
        }
        const total=left-right,n=points.length;
        const leaveOut=gap=>(total-gap)/(denominator*(n-1));
        const gap=total/(denominator*n);
        requirePair(Math.abs(gap-saved.mean)<1e-12 && positive===saved.positive &&
          negative===saved.negative,axis+" "+pair);
        summary[axis]={left:left/(denominator*n),right:right/(denominator*n),gap,
          positive,tied:n-positive-negative,negative,interval95:[saved.low,saved.high],
          leaveOneOut:[leaveOut(Math.max(...gaps)),leaveOut(Math.min(...gaps))]};
      }
      return {schema:"counterfactualrl.pairs/1",run:study.run,signature:study.signature,
        level,maps:layouts,left:a,right:b,budget,episodes,intervals,unitsPerMap:unit,
        byMapUnit:"sum of endpoint wins plus twice each interior win count divided by unitsPerMap gives normalized area",
        costs,summary,points};
    };
  }
  function setup(document,study,download) {
    const $=id=>document.getElementById(id);
    const compare=create(study);
    const select=$("pairSelect"),chart=$("seedChart"),reset=$("allSeeds");
    let current,selected=null,level,axis;
    function detail() {
      const {left,right,points,summary}=current;
      const item=points.find(p=>p.seed===selected);
      const {real,total}=item || summary;
      const row=(label,k)=>{
        const show=k==="gap"?signed:v=>v.toFixed(4);
        return "<tr><th scope=\"row\">"+label+"</th><td>"+show(real[k])+"</td><td>"+
          show(total[k])+"</td><td>"+signed(total[k]-real[k])+"</td></tr>";
      };
      $("seedTitle").textContent=item?"种子 "+item.seed+" · "+levels[level]:points.length+" 个种子的均值 · "+levels[level];
      $("seedRows").innerHTML=row(left,"left")+row(right,"right")+row(left+" − "+right,"gap");
      $("seedNote").innerHTML=item?
        '<b>各图面积差 · 真实步 → 总转移</b>'+real.byMap.map((r,i)=>{
          const t=total.byMap[i];
          return "<span>"+levels[r.map]+"　"+signed((r.left-r.right)/current.unitsPerMap)+" → "+
            signed((t.left-t.right)/current.unitsPerMap)+"</span>";
        }).join(""):
        "每次去掉一个种子，观察平均面积差的变动范围。"+
        axes.map(key=>'<span class="'+(key===axis?"active":"")+'">'+(key==="real"?"真实步":"总转移")+
          "　"+summary[key].leaveOneOut.map(signed).join(" 至 ")+"</span>").join("");
      reset.disabled=!item;
      for (const button of chart.querySelectorAll("button")) {
        button.setAttribute("aria-pressed",String(Number(button.dataset.seed)===selected));
        button.tabIndex=Number(button.dataset.seed)===(selected ?? points[0].seed)?0:-1;
      }
    }
    function seedButton(p,max) {
      const y=v=>(68-58*v/max).toFixed(2);
      const x=y(p.real.gap),z=y(p.total.gap);
      const label="种子 "+p.seed+"，固定真实步 "+signed(p.real.gap)+"，固定总转移 "+signed(p.total.gap);
      return '<button type="button" data-seed="'+p.seed+'" title="'+label+'" aria-label="'+label+
        '"><svg viewBox="0 0 22 136" width="22" height="136" aria-hidden="true">'+
        '<path d="M7 '+x+' L15 '+z+'" stroke="#91a6b8" stroke-width="1.6"/>'+
        '<circle cx="7" cy="'+x+'" r="4" fill="#2b55bd"/>'+
        '<path transform="translate(15 '+z+')" d="M0 -5 5 0 0 5 -5 0Z" fill="#00715a"/>'+
        '</svg>'+p.seed+'</button>';
    }
    function draw() {
      current=compare(select.value,level);
      const {left,right,costs,summary,points}=current;
      const max=Math.max(.01,Math.ceil(100*Math.max(...points.flatMap(p=>
        [Math.abs(p.real.gap),Math.abs(p.total.gap)])))/100);
      const result=(key,label)=>{
        const s=summary[key];
        return '<div class="seed-count '+key+'"><strong>'+label+'　'+signed(s.gap)+'</strong><span>'+
          left+' 更高 '+s.positive+'　持平 '+s.tied+'　'+right+' 更高 '+s.negative+'</span></div>';
      };
      $("pairCounts").innerHTML=result("real","固定真实步")+result("total","固定总转移");
      $("seedGuide").textContent=levels[level]+" · "+left+" 减 "+right+" 的归一化面积差。中线是 0，纵轴上下限为 ±"+
        max.toFixed(2)+"。点击种子或聚焦后用左右键切换，查看两种计费下的变化。";
      $("seedScale").textContent="+"+max.toFixed(2)+"\n0\n−"+max.toFixed(2);
      chart.innerHTML=points.map(p=>seedButton(p,max)).join("");
      const schedule=m=>{
        const a=costs.real[m],b=costs.total[m];
        const ticks=k=>a[k]===b[k]?format(a[k]):format(a[k])+" → "+format(b[k]);
        return m+" 真实步 "+ticks("real")+"，"+(a.sim?"模拟 "+ticks("sim"):"回放 "+ticks("replay"))+
          "，Q 更新 "+ticks("updates")+"。";
      };
      $("pairCosts").innerHTML="<span>"+schedule(left)+"</span><span>"+schedule(right)+"</span>";
      detail();
    }
    function render(view,map,k,active) {
      axis=view;
      level=map;
      const names=["C"+k+"-B"+k,"D"+k+"-C"+k,"R4-B4","M4-C4","R4-M4","C"+k+"-A","B1-A"]
        .filter(key=>key.split("-").every(m=>active.includes(m)) && study.views[axis][level].pairs[key]);
      const old=select.value;
      select.innerHTML=names.map(key=>'<option value="'+key+'">'+key.split("-").map(method).join(" − ")+'</option>').join("");
      select.value=names.includes(old)?old:names[0];
      draw();
    }
    select.onchange=draw;
    chart.onclick=e=>{
      const btn=e.target.closest("[data-seed]");
      if (!btn) return;
      const seed=Number(btn.dataset.seed);
      selected=seed===selected?null:seed;
      detail();
    };
    chart.onkeydown=e=>{
      const target=e.target.closest("[data-seed]");
      if (!target || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
      const buttons=[...chart.querySelectorAll("button")],i=buttons.indexOf(target);
      const to={ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:buttons.length-1}[e.key];
      if (!Number.isInteger(to)) return;
      e.preventDefault();
      const next=buttons[Math.max(0,Math.min(to,buttons.length-1))];
      selected=Number(next.dataset.seed);
      detail();
      next.focus();
    };
    reset.onclick=()=>{
      selected=null;
      detail();
      select.focus({preventScroll:true});
    };
    $("savePair").onclick=()=>download(["pairs",current.run,level,current.left,current.right].join("-")+".json",current);
    return {render};
  }
  return {create,setup};
})();
if (typeof module!=="undefined" && module.exports) module.exports=LabPairs;
