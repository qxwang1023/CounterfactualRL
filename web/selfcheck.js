/* User-initiated, in-memory checks. No navigation, disk access or live playback timers. */
"use strict";
const LabSelfCheck = (() => {
  const kinds=["original","suffix","plan"];
  const labels=["原轨迹","照旧回放","重新规划"];
  const outcomes={jammed:"卡门",won:"成功",timeout:"超时",live:"未完成"};
  const requireCheck=(ok,reason)=>{ if (!ok) throw Error(reason); };

  function trial(document,data,W,mount,sample) {
    // Clone the markup only. Install fresh handlers with their own selection, timer and imports.
    const root=document.createDocumentFragment();
    for (const id of ["lab","save","load","file","notice"])
      root.append(document.getElementById(id).cloneNode(true));
    const $=id=>root.getElementById(id);
    $("example").replaceChildren();
    $("lab").hidden=true;
    let tick=null, delay, captured;
    const clock={
      setInterval(fn,ms) {
        requireCheck(!tick,"重复启动了播放计时器");
        tick=fn; delay=ms; return fn;
      },
      clearInterval(fn) { if (tick===fn) tick=null; }
    };
    const replay=mount(root,clock,(name,blob)=>{captured={name,blob};});
    const {trace,t,alt,layout}=sample;
    const branches=data.selfCheck?.[sample.id];
    requireCheck(branches?.length===2,"缺少分支基准，请重新生成报告");
    const expected=[trace,...branches];
    const end=Math.max(...expected.map(tr=>tr.actions.length));
    const selected=id=>$(id).querySelector('[aria-pressed="true"]')?.dataset;
    const click=(id,query)=>{
      const control=query ? $(id).querySelector(query) : $(id);
      requireCheck(control && !control.disabled,"控件不可用 · "+id);
      control.click();
    };
    const input=(id,value,event)=>{
      $(id).value=String(value);
      $(id).dispatchEvent(new Event(event,{bubbles:true}));
    };

    function checkTrack(tr,i,frame) {
      const n=Math.min(frame,tr.actions.length), s=tr.states[n];
      const step=(n<frame?"停在":"")+"第 "+n+" 步";
      const door=s.status==="jammed"?"卡住":s.door?"已开":"关闭";
      const pose="第 "+(s.y+1)+" 行第 "+(s.x+1)+" 列，钥匙 "+(s.key||"无")+"，门"+door+"，剩 "+s.left+" 步";
      const map=$("map"+i).querySelector("svg")?.getAttribute("aria-label");
      requireCheck($("live"+i).textContent.startsWith(step+" · ") && map?.includes(pose),
        labels[i]+"在第 "+frame+" 帧未同步");
    }
    function checkFrame(frame) {
      requireCheck($("scrub").value===String(frame) && $("scrub").max===String(end) &&
        $("counter").textContent===frame+" / "+end+" 步","进度不符，应为第 "+frame+" 步");
      requireCheck($("next").disabled===(frame===end) && $("back").disabled===(frame===0),
        "单步按钮在第 "+frame+" 步的状态不符");
      requireCheck(selected("tape")?.t===String(t) && selected("choices")?.a===alt,
        "移动时间轴改变了分叉步或替代动作");
      expected.forEach((tr,i)=>checkTrack(tr,i,frame));
    }

    function timeline() {
      click("reset"); checkFrame(0);
      click("next"); checkFrame(1);
      click("back"); checkFrame(0);
      input("speed",1400,"change"); click("play");
      requireCheck(tick && delay===1400 && $("play").getAttribute("aria-label")==="暂停","无法开始播放");
      tick(); checkFrame(1); click("play");
      requireCheck(!tick && $("play").getAttribute("aria-label")==="播放","暂停后仍在播放");
      click("play"); input("scrub",end,"input"); checkFrame(end);
      requireCheck(!tick,"拖动时间轴后仍在播放");
      click("play"); checkFrame(0);
      input("speed",350,"change");
      requireCheck(tick && delay===350,"倍速切换未生效");
      for (let frame=1; frame<=end; frame++) {
        requireCheck(tick,"未到末帧就停止播放");
        tick(); checkFrame(frame);
      }
      requireCheck(!tick && $("play").getAttribute("aria-label")==="播放","末帧没有自动暂停");
      return (end+1)+" 帧同步 · 重置、单步、播放、暂停、拖动与倍速";
    }

    function capture(i,compact=false) {
      captured=null;
      if (compact && i===0) click("save");
      else click(compact?"branchDownloads":"tracks",'[data-download="'+i+'"]');
      const name="trace-"+layout+"-"+kinds[i]+".json";
      requireCheck(captured?.name===name && captured.blob.type==="application/json;charset=utf-8",
        "未生成预期的 JSON 文件 "+name);
      return captured.blob;
    }
    async function sameBytes(first,second) {
      const a=new Uint8Array(await first.arrayBuffer()), b=new Uint8Array(await second.arrayBuffer());
      requireCheck(a.length===b.length && a.every((byte,i)=>byte===b[i]),"两次导出内容不一致");
    }
    async function replace() {
      const original=trace.actions[t-1], other=t===1 ? 2 : 1;
      click("tape",'[data-t="'+other+'"]');
      requireCheck(selected("tape")?.t===String(other),"未切换分叉步");
      click("tape",'[data-t="'+t+'"]');
      click("choices",'[data-a="'+original+'"]');
      requireCheck(selected("choices")?.a===original && $("divergence").textContent==="照旧轨迹完全相同",
        "无法恢复原动作");
      await sameBytes(capture(0),capture(1));
      click("choices",'[data-a="'+alt+'"]');
      checkFrame(t);
      const suffix=JSON.parse(await capture(1).text());
      requireCheck(suffix.actions[t-1]===alt && W.same(suffix.states.slice(0,t),trace.states.slice(0,t)) &&
        W.same(suffix.states[t],expected[1].states[t]),"替换前的共同前缀或替换后的状态不符");
      return "第 "+t+" 步 · "+$("replacement").textContent+" · 原动作复验一致";
    }
    // Feed a File into the normal change handler, without opening a native picker.
    async function load(blob,name) {
      requireCheck(typeof File==="function","此浏览器无法创建内存文件，请使用新版 Edge");
      const file=new File([blob],name,{type:blob.type});
      $("notice").textContent="";
      await $("file").onchange({target:{files:[file]}});
      return $("notice").textContent;
    }
    async function roundTrip(i) {
      const blob=capture(i), name=captured.name, tr=expected[i];
      await sameBytes(blob,capture(i,true));
      const parsed=JSON.parse(await blob.text());
      const mismatch=tr.states.findIndex((s,n)=>!W.same(s,parsed?.states?.[n]));
      requireCheck(mismatch===-1,"第 "+mismatch+" 步快照与 Python 基准不符 · "+name);
      requireCheck(W.same(parsed,tr),"导出的地图、种子、动作或格式与基准不符 · "+name);
      // Every successful load selects a decision (at least step 1). Park at zero so a
      // success notice without a real reload cannot pass, even for the original trace.
      input("scrub",0,"input");
      checkTrack(trace,0,0);
      const message=await load(blob,name);
      requireCheck(message.startsWith("已核验 "+tr.states.length+" 个快照") && !$("notice").hidden,
        message || "载入后缺少核验提示");
      const loaded=Number($("scrub").value);
      requireCheck(loaded>0 && loaded<=tr.actions.length && selected("tape")?.t===String(loaded),
        "载入后未定位至新轨迹的分叉步");
      checkTrack(tr,0,loaded);
      input("scrub",tr.actions.length,"input");
      checkTrack(tr,0,tr.actions.length);
      const outcome=outcomes[tr.states[tr.actions.length].status]+" · "+tr.actions.length+" 步";
      requireCheck($("outcome0").textContent===outcome,"载入后的原轨迹应为"+outcome);
      await sameBytes(blob,capture(0,true));
      return outcome+" · "+tr.states.length+" 个快照 · "+name+" 回读一致";
    }
    async function rejectCorrupt() {
      const before=capture(0), damaged=JSON.parse(await before.text());
      damaged.states[t].left++;
      const message=await load(new Blob([JSON.stringify(damaged)],{type:"application/json"}),"invalid.json");
      requireCheck(message.startsWith("未载入。快照"),"未能识别被改写的快照");
      await sameBytes(before,capture(0));
      return "已拒绝第 "+t+" 步剩余步数错误的文件，保留原轨迹";
    }
    const tasks=[["时间轴",timeline],["动作替换",replace],
      ...labels.map((label,i)=>[label,()=>roundTrip(i)]),["异常文件",rejectCorrupt]];
    return tasks.map(([title,check])=>[title,async()=>{
      replay.chooseCase(sample.id);
      try { return await check(); }
      finally { replay.pause(); }
    }]);
  }

  function setup(document,data,W,mount) {
    const $=id=>document.getElementById(id);
    const button=$("selfCheck"), panel=$("checkPanel"), rows=$("checkRows"), status=$("checkStatus");
    let running=false;
    function result(title,passed,message) {
      const li=document.createElement("li");
      li.className=passed?"ok":"bad";
      for (const [tag,text] of [["b",passed?"通过":"失败"],["strong",title],["span",message]]) {
        const node=document.createElement(tag);
        node.textContent=text;
        li.append(node);
      }
      rows.append(li);
    }
    $("closeCheck").onclick=()=>{
      panel.hidden=true;
      button.setAttribute("aria-expanded","false");
      button.focus();
    };
    button.onclick=async()=>{
      if (running) return;
      running=true;
      button.setAttribute("aria-disabled","true");
      button.setAttribute("aria-expanded","true");
      panel.hidden=false;
      rows.replaceChildren();
      rows.setAttribute("aria-busy","true");
      status.className="";
      status.textContent="正在自检…";
      try {
        const current=data.cases.find(c=>c.id===$("example").value);
        const sample=current || data.cases.find(c=>c.id===data.initial);
        const mode=document.location?.protocol==="file:" ? "本地文件 · " : "";
        $("checkCase").textContent=mode+(current?"内置案例":"默认案例")+" · "+sample.name+
          " · 预设分叉第 "+sample.t+" 步";
        const tasks=trial(document,data,W,mount,sample);
        let passed=0;
        for (const [title,check] of tasks) {
          try {
            result(title,true,await check());
            passed++;
          } catch (error) { result(title,false,error.message); }
        }
        const ok=passed===tasks.length;
        status.className=ok?"ok":"bad";
        const snapshots=[sample.trace,...data.selfCheck[sample.id]].reduce((n,tr)=>n+tr.states.length,0);
        status.textContent=passed+" / "+tasks.length+" 项通过"+
          (ok?" · 3 条轨迹，"+snapshots+" 个快照一致":"，请查看失败项");
      } catch (error) {
        result("初始化",false,error.message);
        status.className="bad";
        status.textContent="自检未完成，请刷新页面后重试";
      } finally {
        rows.setAttribute("aria-busy","false");
        button.removeAttribute("aria-disabled");
        running=false;
      }
    };
  }
  return {setup};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabSelfCheck;
