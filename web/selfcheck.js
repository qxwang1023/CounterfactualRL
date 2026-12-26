/* Isolated replay controls shared by the in-memory check and user-selected file review. */
"use strict";
const LabSelfCheck = (() => {
  const kinds=["original","suffix","plan"];
  const labels=["原轨迹","照旧回放","重新规划"];
  const outcomes={jammed:"卡门",won:"成功",timeout:"超时",live:"未完成"};
  const requireCheck=(ok,reason,info)=>{ if (!ok) throw Object.assign(Error(reason),info); };

  async function equalBytes(bytes,second) {
    if (bytes.byteLength!==second.size) return false;
    const a=new Uint8Array(bytes), b=new Uint8Array(await second.arrayBuffer());
    return a.length===b.length && a.every((byte,i)=>byte===b[i]);
  }
  async function sameBytes(first,second) {
    requireCheck(await equalBytes(await first.arrayBuffer(),second),"两次导出内容不一致");
  }
  function isolate(document,data,W,mount,layout) {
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

    function checkTrack(tr,i,frame,label=labels[i]) {
      const n=Math.min(frame,tr.actions.length), s=tr.states[n];
      const step=(n<frame?"停在":"")+"第 "+n+" 步";
      const door=s.status==="jammed"?"卡住":s.door?"已开":"关闭";
      const pose="第 "+(s.y+1)+" 行第 "+(s.x+1)+" 列，钥匙 "+(s.key||"无")+"，门"+door+"，剩 "+s.left+" 步";
      const map=$("map"+i).querySelector("svg")?.getAttribute("aria-label");
      requireCheck($("live"+i).textContent.startsWith(step+" · ") && map?.includes(pose),
        label+"在第 "+frame+" 帧未同步",{frame});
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
    // The argument is the actual selected File, or an in-memory File for the built-in check.
    async function load(file) {
      $("notice").textContent="";
      await $("file").onchange({target:{files:[file]}});
      return $("notice").textContent;
    }
    async function verifyReload(file,tr,hash) {
      // A success notice alone must never pass, even when the original trace is already open.
      input("scrub",0,"input");
      requireCheck($("scrub").value==="0" && $("live0").textContent.startsWith("第 0 步"),"载入前无法归零");
      const message=await load(file);
      requireCheck(message.startsWith("已核验 "+tr.states.length+" 个快照") && !$("notice").hidden,
        message || "载入后缺少核验提示");
      // Single-file imports reopen a known preset, or locate the last critical decision.
      const match=data.cases.find(c=>W.same(c.trace,tr));
      const expectedStep=match?.t ?? W.diagnose(tr,W.graphFor(tr.board))
        .reduce((last,row)=>row.kind==="critical"?row.t:last,1);
      requireCheck($("example").value===(match?.id ?? "import"),"载入后未切换到预期案例");
      const loaded=Number($("scrub").value);
      requireCheck(loaded===expectedStep && selected("tape")?.t===String(expectedStep),
        "载入后应定位到第 "+expectedStep+" 步",{step:expectedStep,observedStep:loaded});
      if (match) requireCheck(selected("choices")?.a===match.alt,"载入后未恢复案例的预设替代动作");
      checkTrack(tr,0,loaded,"载入的轨迹");
      for (let frame=0; frame<tr.states.length; frame++) {
        input("scrub",frame,"input");
        requireCheck($("counter").textContent.startsWith(frame+" / "),"重新载入后第 "+frame+" 帧进度不符",{frame});
        checkTrack(tr,0,frame,"载入的轨迹");
      }
      const outcome=outcomes[tr.states[tr.actions.length].status]+" · "+tr.actions.length+" 步";
      requireCheck($("outcome0").textContent===outcome,"载入后的结局应为"+outcome);
      const saved=capture(0,true);
      requireCheck(W.same(JSON.parse(await saved.text()),tr),"重新载入后导出的轨迹内容不符");
      // Compare and fingerprint the very same bytes. Only user-selected, successfully
      // reloaded traces receive a digest, and the buffer never enters the report.
      const bytes=await file.arrayBuffer();
      const exact=await equalBytes(bytes,saved);
      return {outcome,exact,...(hash?{sha256:await hash(bytes)}:{})};
    }
    return {$,replay,selected,click,input,checkTrack,capture,load,verifyReload,
      get tick(){return tick;},get delay(){return delay;}};
  }

  function trial(document,data,W,mount,sample) {
    const {trace,t,alt,layout}=sample;
    const branches=data.selfCheck?.[sample.id];
    requireCheck(branches?.length===2,"缺少分支基准，请重新生成报告");
    const expected=[trace,...branches];
    const end=Math.max(...expected.map(tr=>tr.actions.length));
    const box=isolate(document,data,W,mount,layout);
    const {$,replay,selected,click,input,checkTrack,capture}=box;
    function checkFrame(frame) {
      requireCheck($("scrub").value===String(frame) && $("scrub").max===String(end) &&
        $("counter").textContent===frame+" / "+end+" 步","进度不符，应为第 "+frame+" 步",{frame});
      requireCheck($("next").disabled===(frame===end) && $("back").disabled===(frame===0),
        "单步按钮在第 "+frame+" 步的状态不符",{frame});
      requireCheck(selected("tape")?.t===String(t) && selected("choices")?.a===alt,
        "移动时间轴改变了分叉步或替代动作",{frame,step:t});
      expected.forEach((tr,i)=>checkTrack(tr,i,frame));
    }

    function timeline() {
      click("play"); click("beforeFork"); checkFrame(t-1);
      requireCheck(!box.tick,"分叉前定位没有暂停播放");
      click("afterFork"); checkFrame(t);
      if (end>t) { click("endFrame"); checkFrame(end); }
      click("reset"); checkFrame(0);
      click("next"); checkFrame(1);
      click("back"); checkFrame(0);
      input("speed",1400,"change"); click("play");
      requireCheck(box.tick && box.delay===1400 && $("play").getAttribute("aria-label")==="暂停","无法开始播放");
      box.tick(); checkFrame(1); click("play");
      requireCheck(!box.tick && $("play").getAttribute("aria-label")==="播放","暂停后仍在播放");
      click("play"); input("scrub",end,"input"); checkFrame(end);
      requireCheck(!box.tick,"拖动时间轴后仍在播放");
      click("play"); checkFrame(0);
      input("speed",350,"change");
      requireCheck(box.tick && box.delay===350,"倍速切换未生效");
      for (let frame=1; frame<=end; frame++) {
        requireCheck(box.tick,"未到末帧就停止播放");
        box.tick(); checkFrame(frame);
      }
      requireCheck(!box.tick && $("play").getAttribute("aria-label")==="播放","末帧没有自动暂停");
      return (end+1)+" 帧同步 · 重置、单步、播放、暂停、拖动与倍速";
    }

    async function replace() {
      const original=trace.actions[t-1], other=t===1 ? 2 : 1;
      click("tape",'[data-t="'+other+'"]');
      requireCheck(selected("tape")?.t===String(other),"未切换分叉步",{step:other});
      click("tape",'[data-t="'+t+'"]');
      click("choices",'[data-a="'+original+'"]');
      requireCheck(selected("choices")?.a===original && $("divergence").textContent==="照旧轨迹完全相同",
        "无法恢复原动作",{step:t});
      await sameBytes(capture(0),capture(1));
      click("choices",'[data-a="'+alt+'"]');
      checkFrame(t);
      const suffix=JSON.parse(await capture(1).text());
      requireCheck(suffix.actions[t-1]===alt && W.same(suffix.states.slice(0,t),trace.states.slice(0,t)) &&
        W.same(suffix.states[t],expected[1].states[t]),"替换前的共同前缀或替换后的状态不符",{step:t});
      return "第 "+t+" 步 · "+$("replacement").textContent+" · 原动作复验一致";
    }
    function memoryFile(blob,name) {
      requireCheck(typeof File==="function","此浏览器无法创建内存文件，请使用新版 Edge");
      return new File([blob],name,{type:blob.type});
    }
    async function roundTrip(i) {
      const blob=capture(i), name="trace-"+layout+"-"+kinds[i]+".json", tr=expected[i];
      await sameBytes(blob,capture(i,true));
      const parsed=JSON.parse(await blob.text());
      const mismatch=tr.states.findIndex((s,n)=>!W.same(s,parsed?.states?.[n]));
      if (mismatch!==-1) {
        const fields=W.differingFields(tr.states[mismatch],parsed?.states?.[mismatch]);
        throw Object.assign(Error("第 "+mismatch+" 步快照与 Python 基准不符 · "+name),{step:mismatch,fields});
      }
      requireCheck(W.same(parsed,tr),"导出的地图、种子、动作或格式与基准不符 · "+name);
      const {outcome,exact}=await box.verifyReload(memoryFile(blob,name),tr);
      requireCheck(exact,"两次导出内容不一致");
      return outcome+" · "+tr.states.length+" 个快照 · "+name+" 回读一致";
    }
    async function rejectCorrupt() {
      const before=capture(0), damaged=JSON.parse(await before.text());
      damaged.states[t].left++;
      const blob=new Blob([JSON.stringify(damaged)],{type:"application/json"});
      const message=await box.load(memoryFile(blob,"invalid.json"));
      requireCheck(message.startsWith("未载入。快照"),"未能识别被改写的快照");
      await sameBytes(before,capture(0));
      return "已拒绝第 "+t+" 步剩余步数错误的文件，保留原轨迹";
    }
    const tasks=[["timeline","时间轴",timeline],["replacement","动作替换",replace],
      ...labels.map((label,i)=>[kinds[i],label,()=>roundTrip(i)]),["corrupt","异常文件",rejectCorrupt]];
    return tasks.map(([id,title,check])=>[id,title,async()=>{
      replay.chooseCase(sample.id);
      try { return await check(); }
      finally { replay.pause(); }
    }]);
  }

  function setup(document,data,W,mount,acceptance) {
    const $=id=>document.getElementById(id);
    const button=$("selfCheck"), panel=$("checkPanel"), rows=$("checkRows"), status=$("checkStatus");
    let running=false;
    function result(attempt,id,title,passed,details) {
      const {message}=details;
      attempt.items.push({id,title,status:passed?"passed":"failed",...details});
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
      const current=data.cases.find(c=>c.id===$("example").value);
      const sample=current || data.cases.find(c=>c.id===data.initial);
      const attempt=acceptance.begin("selfCheck",{example:sample,t:sample.t,alt:sample.alt},
        {source:current?"preset":"default",passed:0,total:6,snapshots:0,items:[]});
      try {
        const mode=document.location?.protocol==="file:" ? "本地文件 · " : "";
        $("checkCase").textContent=mode+(current?"内置案例":"默认案例")+" · "+sample.name+
          " · 预设分叉第 "+sample.t+" 步";
        const tasks=trial(document,data,W,mount,sample);
        const traces=[sample.trace,...data.selfCheck[sample.id]];
        for (const [id,title,check] of tasks) {
          try {
            const details={message:await check()};
            if (kinds.includes(id)) {
              details.snapshots=traces[kinds.indexOf(id)].states.length;
              attempt.snapshots+=details.snapshots;
            }
            result(attempt,id,title,true,details);
            attempt.passed++;
          } catch (error) { result(attempt,id,title,false,acceptance.detail(error)); }
        }
        const ok=attempt.passed===tasks.length;
        status.className=ok?"ok":"bad";
        status.textContent=attempt.passed+" / "+tasks.length+" 项通过"+
          (ok?" · 3 条轨迹，"+attempt.snapshots+" 个快照一致":"，请查看失败项");
      } catch (error) {
        result(attempt,"init","初始化",false,acceptance.detail(error));
        status.className="bad";
        status.textContent="自检未完成，请刷新页面后重试";
      } finally {
        acceptance.finish(attempt,attempt.passed===attempt.total?"passed":"failed",status.textContent);
        rows.setAttribute("aria-busy","false");
        button.removeAttribute("aria-disabled");
        running=false;
      }
    };
  }
  return {setup,isolate};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabSelfCheck;
