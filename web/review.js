/* Verify a single user-selected set of downloads against the visible intervention. */
"use strict";
const LabFileReview = (() => {
  const kinds=["original","suffix","plan"];
  const labels=["原轨迹","照旧回放","重新规划"];
  const help="保留导出时的案例、分叉步和替代动作，按住 Ctrl 一次选择三份 JSON，顺序不限。";

  async function fingerprint(bytes,host) {
    try {
      const digest=new Uint8Array(await host.crypto.subtle.digest("SHA-256",bytes));
      if (digest.length===32) return Array.from(digest,b=>b.toString(16).padStart(2,"0")).join("");
    } catch { /* A restricted local browser can still verify replay and compare bytes. */ }
    return null;
  }

  function reference(W,data,{example,t,alt}) {
    const original=W.restore(example.trace,data.maps);
    const {suffix,replan}=W.branch(original,t,alt,new W.Graph(original.board));
    const branches=[W.exportTrace(suffix),W.exportTrace(replan)];
    if (t===example.t && alt===example.alt && !W.same(branches,data.selfCheck?.[example.id]))
      throw Error("重算分支与内置 Python 基准不符");
    return [example.trace,...branches];
  }

  // Names disambiguate genuinely identical trajectories, but never substitute for replay.
  async function inspect(row,expected,layout,data,W) {
    const {file}=row;
    const hint=/^trace-(short|medium|long)-(original|suffix|plan)(?: *\(\d+\))*\.json$/i.exec(file.name);
    row.standardName=Boolean(hint);
    row.stage="read";
    if (hint) row.role=kinds.indexOf(hint[2].toLowerCase());
    if (!/\.json$/i.test(file.name)) throw Error("请选择扩展名为 .json 的轨迹");
    const input=await W.readFile(file);
    row.stage="replay";
    const restored=W.restore(input,data.maps);
    row.actionCount=restored.actions.length;
    row.outcomeCode=restored.outcome;
    row.stage="match";
    if (!W.same(input.board,expected[0].board)) throw Error("地图与当前案例不符");
    if (input.seed!==expected[0].seed) throw Error("种子与当前案例不符");
    const matches=[0,1,2].filter(i=>W.same(input,expected[i]));
    if (hint && hint[1].toLowerCase()!==layout) throw Error("文件名中的地图与内容不符");
    if (hint && !matches.includes(row.role)) {
      if (matches.length) throw Error("文件名与内容不符，内容属于"+matches.map(i=>labels[i]).join("或"));
      const actions=expected[row.role].actions;
      const index=actions.findIndex((a,i)=>a!==input.actions[i]);
      if (index!==-1 || input.actions.length!==actions.length) {
        const step=(index===-1?actions.length:index)+1;
        throw Object.assign(Error("与当前"+labels[row.role]+"不符，动作从第 "+step+" 步开始不同"),{step});
      }
    }
    if (!matches.length) throw Error("轨迹不属于当前案例和分叉，请核对步号与替代动作");
    if (matches.length===1) row.role=matches[0];
    row.matches=matches;
  }

  function assignRoles(rows) {
    const claimed=i=>rows.filter(r=>!r.error && r.role===i);
    for (const row of rows) {
      if (row.error || row.role!==undefined) continue;
      const free=row.matches.filter(i=>!claimed(i).length);
      if (free.length===1) row.role=free[0];
      else row.error={message:"多条轨迹内容相同，无法区分。请保留原下载文件名"};
    }
    labels.forEach((label,i)=>{
      const group=claimed(i);
      if (group.length>1) for (const row of group) row.error={message:"重复选择了"+label+"，每类只需一份"};
    });
    rows.sort((a,b)=>(a.role??3)-(b.role??3));
  }

  // Only whitelisted metadata survives the read. Never retain the File or its parsed contents.
  function fileRecord(row) {
    const {file,selectionIndex,standardName,error}=row;
    return {selectionIndex,role:kinds[row.role] || "unknown",
      name:standardName?file.name:"file-"+selectionIndex,nameRedacted:!standardName,sizeBytes:file.size,
      status:error?"failed":row.exact?"passed":"warning",
      actionCount:row.actionCount ?? null,outcome:row.outcomeCode ?? null,snapshots:row.snapshots ?? 0,
      reload:!error?"passed":row.stage==="reload"?"failed":"not_run",
      byteIdentical:row.exact ?? null,...(error?{stage:row.stage,error}:{sha256:row.sha256})};
  }

  function setup(document,data,W,createReplay,acceptance,hash) {
    const $=id=>document.getElementById(id);
    const button=$("reviewDownloads"), picker=$("reviewFiles"), panel=$("reviewPanel");
    const list=$("reviewRows"), status=$("reviewStatus"), note=$("reviewNote");
    let generation=0, selection, pending;

    // The live file picker and a report's independent picker use identical replay checks.
    // Each caller owns cancellation and decides where to publish the results.
    async function verify(files,target,active,publish) {
      const {example}=target;
      const rows=files.map((file,i)=>({file,selectionIndex:i+1}));
      const expected=reference(W,data,target);
      for (const row of rows) {
        try { await inspect(row,expected,example.layout,data,W); }
        catch (error) { row.error=acceptance.detail(error); }
        if (!active()) return;
      }
      assignRoles(rows);
      let box;
      for (const row of rows) {
        if (!row.error) {
          row.stage="reload";
          try {
            if (!box) {
              box=createReplay(example.layout);
              box.replay.chooseCase(data.initial);
            }
            const trace=expected[row.role];
            const result=await box.verifyReload(row.file,trace,hash);
            Object.assign(row,result,{snapshots:trace.states.length});
          } catch (error) {
            row.error=acceptance.detail(error);
            row.error.message="重新载入复核失败 · "+row.error.message;
          }
        }
        if (!active()) return;
        publish(row,fileRecord(row),expected[row.role]);
      }
      return rows;
    }
    function clear() {
      generation++;
      if (pending?.status==="running") acceptance.finish(pending,"cancelled","复核完成前已收起面板或切换分叉");
      pending=null;
      panel.hidden=true;
      button.setAttribute("aria-expanded","false");
      list.setAttribute("aria-busy","false");
      list.replaceChildren();
      status.textContent="";
      note.textContent="";
    }
    function show(row) {
      const li=document.createElement("li");
      const state=row.error?"失败":row.exact?"通过":"注意";
      li.className=row.error?"bad":row.exact?"ok":"warn";
      const text=row.error?.message || row.outcome+" · "+row.snapshots+" 个快照 · 重新载入一致 · "+
        (row.exact?"字节一致":"导出字节不同");
      for (const [tag,value] of [["b",state],["strong",labels[row.role]||"未识别"],
                                 ["span",row.file.name+" · "+text]]) {
        const node=document.createElement(tag);
        node.textContent=value;
        li.append(node);
      }
      list.append(li);
    }
    function summarize(rows) {
      const valid=rows.filter(r=>!r.error), exact=valid.filter(r=>r.exact).length;
      if (valid.length!==3) {
        status.className="bad";
        const missing=labels.filter((_,i)=>!rows.some(row=>row.role===i));
        status.textContent=valid.length+" / 3 条重新载入一致"+(missing.length?" · 缺少"+missing.join("、"):" · 请查看失败项");
        note.textContent=help;
        return;
      }
      const total=valid.reduce((sum,r)=>sum+r.snapshots,0);
      status.className=exact===3?"ok":"warn";
      status.textContent="3 / 3 条重新载入一致 · "+total+" 个快照 · "+exact+" / 3 份字节一致";
      note.textContent=exact===3?"已逐帧重放并对比重新导出的文件。当前回放未被替换。":
        "轨迹数据相同，但文件字节有差异。请检查缩进、字段顺序或换行，或直接选择未编辑的下载文件。";
      note.textContent+=valid.every(row=>row.sha256)?" 验收报告会记录三份文件的 SHA-256 摘要。":
        " 未能生成全部文件摘要，已保留重载与字节比较结果。";
    }
    button.onclick=()=>picker.click();
    $("closeReview").onclick=()=>{clear(); button.focus();};
    picker.onchange=async event=>{
      const chosen=event.target.files;
      if (!chosen?.length) return;
      const count=chosen.length;
      // FileList is live. Retain the File objects before clearing for a same-file retry.
      const files=count===3?Array.from(chosen):[];
      picker.value="";
      const ticket=++generation;
      const target=selection;
      const attempt=acceptance.begin("fileReview",target,{source:"selected_files",selectedCount:count,
        reloaded:0,byteMatches:0,snapshots:0,files:[]});
      pending=attempt;
      panel.hidden=false;
      button.setAttribute("aria-expanded","true");
      list.replaceChildren();
      list.setAttribute("aria-busy","true");
      status.className="";
      status.textContent="正在复核下载文件…";
      note.textContent="文件仅在本机读取，不会上传或覆盖。";
      try {
        const {example,t,action}=target;
        $("reviewCase").textContent=example.name+" · 第 "+t+" 步 · "+action+" · 种子 "+example.trace.seed;
        if (count!==3) throw Error("选中了 "+count+" 个文件，需要恰好 3 个 JSON 文件");
        const rows=await verify(files,target,()=>ticket===generation,(row,record)=>{
          attempt.files.push(record);
          if (!row.error) {
            attempt.reloaded++;
            attempt.snapshots+=row.snapshots;
            if (row.exact) attempt.byteMatches++;
          }
          show(row);
        });
        if (ticket!==generation) return;
        summarize(rows);
      } catch (error) {
        if (ticket!==generation) return;
        status.className="bad";
        attempt.error=acceptance.detail(error);
        status.textContent=attempt.error.message;
        note.textContent=help;
      } finally {
        if (ticket===generation) {
          const state=attempt.error || attempt.reloaded!==3?"failed":attempt.byteMatches===3?"passed":"warning";
          acceptance.finish(attempt,state,status.textContent);
          pending=null;
          list.setAttribute("aria-busy","false");
        }
      }
    };
    function select(target) {
      if (selection?.example===target.example && selection.t===target.t && selection.alt===target.alt) return;
      clear();
      selection=target;
    }
    return {select,verify};
  }
  return {setup,fingerprint};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabFileReview;
