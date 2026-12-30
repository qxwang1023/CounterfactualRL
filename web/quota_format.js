/* Shared labels and display-only rounding for the quota reader. */
const QuotaFormat = (Q,S,language) => {
  "use strict";
  const zh=language==="zh-CN";
  const t=(cn,en)=>zh?cn:en;
  const safe=s=>String(s).replace(/[&<>"']/g,k=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[k]);
  const dash="—";
  const locale=zh?"zh-CN":"en-US";
  const integer=new Intl.NumberFormat(locale);
  const n=x=>x===null || x===undefined?dash:integer.format(x);
  function number(x,d=2) {
    if (!Number.isFinite(x)) return dash;
    const magnitude=Math.abs(x);
    if (x!==0 && magnitude*10**d<0.5) return (x<0?"> −":"< ")+(10**(-d)).toFixed(d);
    // A binary64 value can be exactly halfway at this decimal place only
    // when multiplying it by 2^(d+1) gives an odd integer. Match Python's
    // ties-to-even notation on the identical serialized float.
    const twice=magnitude*2**(d+1);
    let digits=magnitude.toFixed(d);
    if (Number.isSafeInteger(twice) && twice%4===1) {
      const even=String(BigInt(twice)*5n**BigInt(d)/2n).padStart(d+1,"0");
      digits=d?even.slice(0,-d)+"."+even.slice(-d):even;
    }
    return (x<0?"−":"")+digits;
  }
  const signed=(x,d=2)=>{
    const result=number(x,d);
    return x>0 && result!==dash && !result.startsWith("<")?"+"+result:result;
  };
  const percent=(x,d=1)=>typeof x==="number" && Number.isFinite(x)?number(x,d)+"%":dash;
  const duration=(v,unit=1000000,d=2)=>v===null?dash:number(v/unit,d);
  function fraction(x) {
    if (Array.isArray(x)) return x;
    const parts=String(x).split("/");
    return [BigInt(parts[0]),BigInt(parts[1]??1)];
  }
  function real(x,d=9) {
    if (typeof x==="number" || x==null) return x;
    const [a,b]=fraction(x), factor=10n**BigInt(d);
    return Number((a*factor)/b)/Number(factor);
  }
  function precise(x,times=100,d=3) {
    if (x===null || x===undefined) return dash;
    const [a,b]=fraction(x), num=(a<0n?-a:a)*BigInt(times);
    if (!num) return "0";
    const scale=10n**BigInt(d), one=scale*BigInt(times);
    const full=scale*num, units=full/b, rest=2n*(full%b);
    const value=units+BigInt(rest>b || (rest===b && units%2n===1n));
    if (!value) return (a>0n?"< ":" > −")+number(1/Number(scale),d);
    const sign=a>0n?"":"−";
    if (value===one && num<b*BigInt(times))
      return (a>0n?"> ":"< −")+number(times-1/Number(scale),d);
    return sign+number(Number(value)/Number(scale),d);
  }
  const p=pair=>pair?precise(pair)+"%":dash;
  function gap(v,row) {
    const den=row.denominator, size=v<0n?-v:v;
    // Never round a one-count miss onto either decision boundary.
    for (const cut of [1n,5n]) {
      const difference=100n*size-cut*den;
      if (!difference || (difference<0n?-difference:difference)*2000n>den) continue;
      const below=v<0n?difference>0n:difference<0n;
      return (below?"< ":"> ")+(v<0n?"−":"")+number(Number(cut),3);
    }
    return precise([v,den]);
  }
  const map=i=>[t("短图","Short"),t("中图","Medium"),t("长图","Long")][i];
  const short=i=>[t("短","S"),t("中","M"),t("长","L")][i];
  const step=i=>[1500,3000,4500][i%3];
  const scene=i=>map(Math.floor(i/3))+" · "+step(i);
  const small=i=>short(Math.floor(i/3))+" "+step(i);
  const ruleNames={
    history_flag:t("原名额 · 抽签","Old · ticket"),
    history_p:t("原名额 · 精排","Old · exact"),
    quota_flag:t("新名额 · 抽签","New · ticket"),
    quota_p:t("新名额 · 精排","New · exact"),
    updated_flag:t("更新历史率 · 抽签","Updated rate · ticket"),
    updated_p:t("更新历史率 · 精排","Updated rate · exact"),
    smooth_flag:t("平滑率 · 抽签","Smoothed rate · ticket"),
    smooth_p:t("平滑率 · 精排","Smoothed rate · exact"),
    weighted_flag:t("旧权重 × 标记","Old weight × flag"),
    weighted:t("旧权重 × p","Old weight × p"),
    history_scene_p:t("只固定原场景 · 精排","Old scene only · exact"),
    within:t("新场景内均匀","Uniform in new scenes"),
    random:t("全池均匀","Uniform in pool"),
    quota_lazy:t("新名额 · 延迟精排","New · deferred scores")
  };
  const rule=id=>ruleNames[id] || dash;
  const badge=id=>`<span class="methodTag">${safe(id)}</span>`;
  const tooltip=(text,title)=>`<span title="${safe(title)}">${safe(text)}</span>`;
  const level=(rate)=>rate===5?t("主比较","Primary"):t("辅助前缀","Secondary prefix");
  const classes=(value)=>value>0?"positive":value<0?"negative":"";
  const sign=(x,d=0)=>`<span class="${classes(x)}">${signed(x,d)}</span>`;
  const escRows=rows=>rows.map(v=>`<li>${v}</li>`).join("");
  function table(headers,rows,caption="",style="") {
    return `<div class="tableWrap" tabindex="0"><table class="${style}">${caption?`<caption>${caption}</caption>`:""}
      <thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(cells=>`<tr><th scope="row">${cells[0]}</th>${cells.slice(1).map(v=>`<td>${v}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>`;
  }
  function detail(title,content,expanded=false) {
    return `<details${expanded?" open":""}><summary>${title}</summary><div class="detailsBody">${content}</div></details>`;
  }
  const stat=(label,value,extra="")=>`<div class="stat"><span>${label}</span><strong>${value}</strong>${extra?`<small>${extra}</small>`:""}</div>`;
  const note=message=>`<p class="note">${message}</p>`;
  const pairText=(key,v)=>`<div><dt>${key}</dt><dd>${v}</dd></div>`;
  const dl=items=>`<dl class="pairs">${items.map(v=>pairText(...v)).join("")}</dl>`;
  const option=(v,text,selected)=>`<option value="${safe(v)}"${v===selected?" selected":""}>${safe(text)}</option>`;
  const direction=name=>({
    positive:t("支持正向增益","Positive gain supported"),negative:t("支持反向差异","Reverse difference supported"),
    inconclusive:t("未能区分","Inconclusive"),undefined:t("无法估计","Undefined")
  }[name]??dash);
  const interval=(ci,d=2)=>ci?.limits?`[${number(ci.limits[0],d)}, ${number(ci.limits[1],d)}]`:dash;
  return {zh,t,safe,dash,n,number,signed,percent,duration,fraction,real,precise,p,gap,map,short,step,scene,small,
    rule,ruleNames,badge,tooltip,level,classes,sign,escRows,table,detail,stat,note,dl,option,direction,interval};
};
if (typeof module==="object" && module.exports) module.exports=QuotaFormat;
