/* Ordered budget categories, with an exact count table and keyboard controls. */
const AuditCurve = (Q,dom,stats,api) => {
  "use strict";
  const {node, p, get, title, control, table, section} = dom;
  const rates = Q.rates;
  const rows = rates.map(r=>stats.curve[r]);
  const dimensions = ["hits","yield_per100"];
  let field = dimensions[0];

  function svg(tag,attrs,label) {
    const e=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [k,v] of Object.entries(attrs)) e.setAttribute(k,String(v));
    if (label != null) e.textContent = label;
    return e;
  }

  function marks(curves,index,L,fmt,label) {
    const W=640, H=278, left=66, right=30, top=20, bottom=42;
    const dx=(W-left-right)/(rates.length-1), height=H-top-bottom;
    const x=i=>left+dx*i;
    const max=Math.max(1,...curves.flatMap(u=>u.values.filter(v=>v!==null)));
    const power=Math.pow(10,Math.floor(Math.log10(max/4)));
    const step=power*[1,2,2.5,5,10].find(v=>v*power>=max/4);
    const n=Math.ceil(max/step), y=v=>top+height*(1-v/(n*step));
    const root=svg("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":label});
    root.append(svg("title",{},label));
    root.append(svg("rect",{x:x(index)-dx*.42,y:top-7,width:dx*.84,height:height+35,rx:8,fill:"#eaf1fa"}));
    for (let j=0;j<=n;j++) {
      const z=y(step*j);
      root.append(svg("line",{x1:left-11,x2:W-right+12,y1:z,y2:z,class:"guide"}));
      root.append(svg("text",{x:left-19,y:z+6,"text-anchor":"end"},fmt(step*j,Number.isInteger(step) ? 0 : 2)));
    }
    for (let j=0;j<rates.length;j++) {
      root.append(svg("text",{x:x(j),y:H-12,"text-anchor":"middle",class:j===index ? "highlight" : ""},rates[j]+"%"));
    }
    for (const c of curves.slice().reverse()) {
      const points=c.values.map((v,j)=>v===null ? null : [x(j),y(v)]).filter(Boolean);
      if (!points.length) continue;
      const g=svg("g",{class:c.key});
      g.append(svg("polyline",{points:points.map(pair=>pair.join(",")).join(" "),fill:"none"}));
      for (const [a,b] of points) {
        if (c.key==="base") g.append(svg("rect",{x:a-5,y:b-5,width:10,height:10}));
        if (c.key==="alternate") g.append(svg("path",{d:"M"+a+" "+(b-7)+"l7 12h-14Z"}));
        if (c.key==="main") g.append(svg("circle",{cx:a,cy:b,r:a===x(index) ? 7 : 4.5}));
      }
      root.append(g);
    }
    return root;
  }

  function render(view,words) {
    const {L,rule,fmt,signed}=words;
    const {rate,rule:key}=view, index=rates.indexOf(rate);
    const header=node("div",null,"chartHead");
    const label=field==="hits" ? L("找到的目标数","Targets found") : L("每百次审计找到的目标数","Targets per 100 audits");
    header.append(title(label));
    const switcher=node("div",null,"metric");
    for (const choice of dimensions) {
      const b=control(choice==="hits" ? L("总数","Total") : L("每百次","Per 100"),"chart-"+choice,()=>{
        field=choice;
        render(view,words);
        get("chart-"+choice).focus({preventScroll:true});
      });
      b.setAttribute("aria-pressed",String(field===choice));
      switcher.append(b);
    }
    header.append(switcher);
    const alternative=key==="weighted" ? "weighted_flag" : key;
    const series=[
      {key:"main",label:L("主规则","Primary"),values:rows.map(u=>u[field])},
      {key:"alternate",label:rule(alternative),values:rows.map(u=>u.controls[alternative][field])},
      {key:"base",label:L("均匀随机期望","Uniform expectation"),values:rows.map(u=>u.controls.uniform[field])}
    ];
    const legend=node("div",null,"curveKeys");
    series.forEach((s,j)=>{
      const entry=node("span",["● ","▲ ","■ "][j]+s.label+"  ",s.key);
      entry.append(node("strong",fmt(s.values[index],field==="hits" && j<2 ? 0 : 2)));
      legend.append(entry);
    });
    const caption=p(L("图例显示 "+rate+"% 档。各预算等距排列。只有 10% 档是主比较。",
      "Legend at "+rate+"%. Budgets are equally spaced categories. Only 10% is confirmatory."),"small");
    const graphic=node("figure",marks(series,index,L,fmt,label),"plot");
    graphic.append(node("figcaption",caption));
    const columns=node("div",null,"graphData");
    const picker=node("div",null,"rates");
    picker.setAttribute("role","group");
    picker.setAttribute("aria-label",L("切换预算","Change budget"));
    for (const r of rates) {
      const b=control(r+"%","rate-"+r,()=>{
        api.change({rate:r});
        get("rate-"+r).focus({preventScroll:true});
      });
      b.setAttribute("aria-pressed",String(r===rate));
      picker.append(b);
    }
    const u=rows[index];
    const choice=key==="weighted" ? u : u.controls[key];
    const diff=u.audits ? 100*(choice.hits-u.controls.uniform.hits)/u.audits : null;
    const covered=u.targets ? 100*choice.hits/u.targets : null;
    const details=node("div",null,"picked");
    details.append(p(rule(key)+"  ·  "+rate+"%","small"),
      p(L("找到 "+choice.hits+" / "+u.targets+" 处","Found "+choice.hits+" of "+u.targets),"total"),
      p(L("查了 "+u.audits+" 处，剩余 "+(u.targets-choice.hits)+" 处目标。",
        "Audited "+u.audits+" positions. "+(u.targets-choice.hits)+" targets remain.")),
      p(L("覆盖率 ","Coverage ")+(covered===null ? "—" : fmt(covered)+"%")),
      p(L("每百次相对均匀随机 ","Per 100 versus uniform ")+signed(diff)));
    if (!u.audits) details.append(p(L("本档没有审计，每百次收益无定义。","No audits. Yields per 100 are undefined."),"small"));
    columns.append(graphic,details);
    const body=rows.map((z,i)=>{
      const k=rates[i];
      const ci=stats.descriptive_intervals.budget[k];
      return [k+"%",z.audits,z.hits,z.missed,z.coverage_percent===null ? "—" : fmt(z.coverage_percent)+"%",
        fmt(z.controls.uniform.hits),signed(z.controls.uniform.additional_per100),
        ci.valid ? fmt(ci.low)+" … "+fmt(ci.high) : "—"];
    });
    const tableRows=section(L("各档计数与配对区间","Counts and paired intervals by budget"),
      table(L("主规则相对均匀随机","Primary versus uniform"),
        [L("名义","Rate"),L("审计","Audits"),L("查到","Found"),L("漏掉","Missed"),
          L("覆盖","Coverage"),L("随机期望","Expected"),L("增量 / 百次","Extra / 100"),L("95% 区间","95% interval")],
        body,index),
      p(L("每档沿原顺序取前缀，分块向下取整。破折号表示分母为零。",
        "Use prefixes of the same queues, rounded down per block. A dash marks an undefined ratio."),"small"));
    const wasOpen=get("curve").querySelector("details")?.open;
    tableRows.open=Boolean(wasOpen);
    get("curve").replaceChildren(header,legend,columns,picker,tableRows);
  }
  return {render};
};
