/* Dependency-free mirror of the documented key world. Tested against the Python engine. */
"use strict";
const KeyWorld = (() => {
  const actions = ["N", "E", "S", "W", "PICK", "OPEN", "WAIT"];
  const moves = {N:[0,-1], E:[1,0], S:[0,1], W:[-1,0]};
  const version = "keys/1";
  function tile(b, x, y) {
    return (b.grid[y] && b.grid[y][x]) || "#";
  }
  function initial(board) {
    const y = board.grid.findIndex(row => row.includes("S"));
    return {x:board.grid[y].indexOf("S"), y, key:"", door:false, latch:"",
      left:board.limit, status:"live"};
  }
  function pose(s) {
    return [s.x, s.y, s.key, +s.door, s.latch].join("/");
  }
  function stateKey(s) {
    return [pose(s), s.left, s.status].join("/");
  }
  function step(b, s, a) {
    if (!actions.includes(a)) throw Error("未知动作");
    if (s.status !== "live") return {after:s, event:"absorbed", reward:0};
    const n = {...s, left:s.left-1};
    let event = "invalid";
    if (moves[a]) {
      const x = s.x + moves[a][0], y = s.y + moves[a][1];
      const c = tile(b, x, y);
      const blocked = c === "#" || (c === "T" && !s.key) || (c === "D" && !s.door)
        || (s.latch && ("JAB".includes(c) || !s.key));
      if (!blocked) {
        n.x = x; n.y = y; event = "move";
        if ("AB".includes(c)) { n.latch = c; event = "commit"; }
        if (c === "G") { n.status = "won"; event = "goal"; }
      }
    } else if (a === "PICK" && !s.key && "AB".includes(tile(b,s.x,s.y))) {
      n.key = s.latch; event = "pick";
    } else if (a === "OPEN" && s.key && !s.door &&
        Object.values(moves).some(([dx,dy]) => tile(b,s.x+dx,s.y+dy) === "D")) {
      if (b.target !== s.key) { n.status = "jammed"; event = "jam"; }
      else { n.door = true; event = "unlock"; }
    } else if (a === "WAIT") event = "wait";
    if (n.left === 0 && n.status === "live") n.status = "timeout";
    const reward = (n.status === "won" ? 1 : n.status === "jammed" ? -1 : 0) - 0.01;
    return {after:n, event, reward};
  }

  class Graph {
    constructor(board) {
      this.board = board;
      this.edges = new Map();
      this.valid = new Map();
      this.distanceByPose = new Map();
      const start = initial(board);
      const seen = new Set([pose(start)]), queue = [start], parents = new Map(), reverse = [];
      for (let i = 0; i < queue.length; i++) {
        const s = {...queue[i], left:2};
        const src = pose(s), edges = [], allowed = [];
        for (const a of actions) {
          const {after:n, event} = step(board,s,a);
          if (event === "invalid") continue;
          allowed.push(a);
          if (n.status === "jammed") continue;
          const dst = pose(n);
          edges.push([a,dst]);
          if (!parents.has(dst)) parents.set(dst, []);
          parents.get(dst).push(src);
          if (n.status === "won") {
            if (!this.distanceByPose.has(dst)) {
              this.distanceByPose.set(dst,0);
              reverse.push(dst);
            }
          } else if (!seen.has(dst)) {
            seen.add(dst); queue.push(n);
          }
        }
        this.edges.set(src,edges);
        this.valid.set(src,allowed);
      }
      for (let i = 0; i < reverse.length; i++) {
        const dst = reverse[i];
        for (const src of parents.get(dst) || []) {
          if (this.distanceByPose.has(src)) continue;
          this.distanceByPose.set(src,this.distanceByPose.get(dst)+1);
          reverse.push(src);
        }
      }
      this.expanded = this.edges.size + this.distanceByPose.size;
    }
    legal(s) {
      return s.status === "live" ? this.valid.get(pose(s)) : [];
    }
    distance(s) {
      if (s.status === "jammed") return null;
      if (s.status === "won") return 0;
      return this.distanceByPose.get(pose(s)) ?? null;
    }
    feasible(s) {
      const d = this.distance(s);
      return s.status === "won" || (s.status === "live" && d !== null && d <= s.left);
    }
    plan(s) {
      if (!this.feasible(s)) return null;
      const out = [];
      let k = pose(s);
      while (this.distanceByPose.get(k) > 0) {
        const shorter = this.distanceByPose.get(k)-1;
        const [a,next] = this.edges.get(k).find(([,q]) => this.distanceByPose.get(q) === shorter);
        out.push(a); k = next;
      }
      return out;
    }
  }

  // Cache only the static topology of an immutable page map. Time, inventory,
  // trajectories and policy evaluation remain inputs to each individual call.
  const pageGraphs=new WeakMap();
  function freezeMaps(maps) {
    for (const board of Object.values(maps)) {
      Object.freeze(board.grid);
      Object.freeze(board);
    }
  }
  function graphFor(board) {
    if (!pageGraphs.has(board)) {
      if (!Object.isFrozen(board) || !Object.isFrozen(board.grid) ||
          !board.grid.every(row=>typeof row==="string")) return new Graph(board);
      const graph=new Graph(board);
      for (const allowed of graph.valid.values()) Object.freeze(allowed);
      // The Maps stay private. plan() always creates a new array.
      pageGraphs.set(board,Object.freeze({board,expanded:graph.expanded,
        legal:graph.legal.bind(graph),distance:graph.distance.bind(graph),
        feasible:graph.feasible.bind(graph),plan:graph.plan.bind(graph)}));
    }
    return pageGraphs.get(board);
  }

  function append(board, seed, states, used, events, rest) {
    for (const action of rest) {
      const before = states[states.length-1];
      if (before.status !== "live") break;
      const change = step(board,before,action);
      states.push(change.after); used.push(action); events.push(change.event);
    }
    const last = states[states.length-1];
    return {board, seed, states, actions:used, events,
      outcome:last.status === "live" ? "unfinished" : last.status};
  }
  function play(board, seq, seed=0) {
    return append(board, seed, [initial(board)], [], [], seq);
  }
  function exportTrace(tr) {
    return {environment:version, board:tr.board, seed:tr.seed, actions:tr.actions, states:tr.states};
  }
  function same(a,b) {
    if (a === b) return true;
    if (!a || !b || typeof a !== "object" || typeof b !== "object" ||
        Array.isArray(a) !== Array.isArray(b)) return false;
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length &&
      keys.every(k => Object.prototype.hasOwnProperty.call(b,k) && same(a[k],b[k]));
  }
  function differingFields(expected,actual) {
    return Object.keys(expected).filter(key=>!same(expected[key],actual?.[key]));
  }
  // Both exported file formats use plain integers. JSON.parse alone discards duplicate
  // keys and can silently round a fractional literal to the exact value under test.
  function parseFileJSON(raw,kind) {
    const source=raw.replace(/^\uFEFF/,"");
    let value;
    try { value=JSON.parse(source); }
    catch { throw Error(kind==="轨迹"?"请选择有效的 JSON 轨迹文件":"JSON 无法解析。请重新选择未修改的验收报告。"); }
    const scopes=[];
    const tokens=/[{}\[\],]|("(?:[^"\\]|\\.)*")(\s*:)?|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
    function fail(scope,reason) {
      const step=scope?.step;
      if (step===undefined) throw Error(kind+reason+"。请重新选择未修改的原件。");
      const error=Error("快照第 "+step+" 步"+reason+"。请重新导出该轨迹。");
      error.step=step;
      if (["x","y","key","door","latch","left","status"].includes(scope.key)) error.fields=[scope.key];
      throw error;
    }
    // Scan validated JSON iteratively. Decoding each key also catches escaped spellings.
    for (const [token,quoted,colon] of source.matchAll(tokens)) {
      const parent=scopes.at(-1);
      if (token==="{") scopes.push({keys:new Set(),step:parent?.index});
      else if (token==="[") {
        const states=kind==="轨迹" && scopes.length===1 && parent.key==="states";
        scopes.push({index:states?0:undefined});
      } else if (token==="}" || token==="]") scopes.pop();
      else if (token===",") {
        if (parent.index!==undefined) parent.index++;
      } else if (colon) {
        const key=JSON.parse(quoted);
        parent.key=key;
        if (parent.keys.has(key)) fail(parent,"含有重复字段");
        parent.keys.add(key);
      } else if (!quoted && /[.eE]/.test(token)) fail(parent,"的数值须使用整数写法");
    }
    return value;
  }
  async function readFile(file) {
    if (file.size>131072) throw Error("文件超过 128 KiB，请选择单条轨迹");
    let text;
    try { text=await file.text(); }
    catch { throw Error("文件读取失败，请确认文件仍可访问"); }
    return parseFileJSON(text,"轨迹");
  }
  function restore(input, maps) {
    if (!input || input.environment !== version || !Number.isSafeInteger(input.seed))
      throw Error("需要 keys/1 版本的轨迹和整数种子");
    const board = Object.values(maps).find(b => same(input.board,b));
    if (!board) throw Error("本页只载入随附的三种地图");
    if (!Array.isArray(input.actions) || !input.actions.length || input.actions.length > board.limit ||
        !input.actions.every(a => actions.includes(a))) throw Error("动作序列为空、超出时限或含有未知动作");
    const trace = play(board,input.actions,input.seed);
    if (trace.actions.length!==input.actions.length)
      throw Error("第 "+trace.actions.length+" 步已终止，之后仍有动作");
    if (!Array.isArray(input.states) || input.states.length!==trace.states.length)
      throw Error("快照数量不符，含起点应有 "+trace.states.length+" 个快照");
    const mismatch=trace.states.findIndex((s,n)=>!same(s,input.states[n]));
    if (mismatch!==-1) {
      const fields=differingFields(trace.states[mismatch],input.states[mismatch]);
      throw Object.assign(Error("快照与重放结果不符，首处差异在第 "+mismatch+" 步"),
        {step:mismatch,fields});
    }
    if (!same(exportTrace(trace),input)) throw Error("轨迹包含不支持的字段");
    return trace;
  }
  function diagnose(tr, graph) {
    return tr.actions.map((action,i) => {
      const s = tr.states[i], after = tr.states[i+1];
      const alternatives = graph.legal(s).filter(a => a !== action && graph.feasible(step(tr.board,s,a).after));
      const d0 = graph.distance(s), d1 = graph.distance(after);
      let kind = "progress";
      if (!graph.feasible(s)) kind = "already_unreachable";
      else if (!graph.feasible(after)) kind = alternatives.length ? "critical" : "no_alternative";
      else if (pose(s) === pose(after)) kind = "neutral";
      else if (d1+1 > d0) kind = "recoverable";
      return {t:i+1,action,kind,left:after.left,before:d0,after:d1,alternatives};
    });
  }
  // Snapshot 0 is the start. Only describe recorded states, including a live
  // last state when the old suffix runs out. An impossible route has no margin.
  function reachability(tr,graph) {
    const frames=tr.states.map((s,i)=>{
      const minimum=graph.distance(s);
      return {frame:i,left:s.left,minimum,margin:minimum===null?null:s.left-minimum,
        feasible:graph.feasible(s),status:s.status};
    });
    const firstLost=frames.find(f=>!f.feasible)?.frame ?? null;
    return {firstLost,frames};
  }
  function branch(tr, t, action, graph) {
    if (!Number.isInteger(t) || t < 1 || t > tr.actions.length) throw Error("无效决策步");
    const after = step(tr.board,tr.states[t-1],action).after;
    const plan = graph.plan(after);
    const extend = rest => append(tr.board, tr.seed, tr.states.slice(0,t), tr.actions.slice(0,t-1),
      tr.events.slice(0,t-1), [action,...rest]);
    return {suffix:extend(tr.actions.slice(t)), replan:extend(plan || []), plan};
  }

  function policy(data) {
    const rows = new Map();
    for (const [x,y,key,door,latch,left,best] of data.rows)
      rows.set(pose({x,y,key,door,latch})+"/"+left,best);
    function preferred(s, allowed) {
      const t = data.clock === "tail4" ? Math.min(s.left,5) : data.clock === "exact" ? s.left : -1;
      return rows.get(pose(s)+"/"+t) || allowed;
    }
    const choose = (s, allowed, epsilon, u, tie) => {
      const options = u < epsilon ? allowed : preferred(s,allowed);
      return options[Math.floor(tie * options.length)];
    };
    choose.preferred=preferred;
    return choose;
  }
  function continuation(graph, act, epsilon) {
    const memo=new Map();
    function value(s) {
      if (s.status!=="live") return s.status==="won" ? 1 : 0;
      const k=stateKey(s);
      if (memo.has(k)) return memo.get(k);
      const legal=graph.legal(s), top=act.preferred(s,legal);
      let p=0;
      for (const a of legal) {
        const mass=epsilon/legal.length+(top.includes(a) ? (1-epsilon)/top.length : 0);
        p+=mass*value(step(graph.board,s,a).after);
      }
      const bounded=Math.min(1,Math.max(0,p));
      memo.set(k,bounded);
      return bounded;
    }
    return value;
  }
  function outcomes(s, graph, act, epsilon, draws) {
    return draws.map(path => {
      let state = s;
      for (const [u,tie] of path) {
        if (state.status !== "live") break;
        const a = act(state,graph.legal(state),epsilon,u,tie);
        state = step(graph.board,state,a).after;
      }
      if (state.status === "live") throw Error("随机序列长度不足");
      return state.status === "won";
    });
  }
  function compare(tr, t, graph, act, epsilon, draws) {
    const s = tr.states[t-1], actual = tr.actions[t-1];
    const cache = new Map(), answers = {};
    for (const a of actions) {
      const n = step(tr.board,s,a).after, k = stateKey(n);
      if (!cache.has(k)) cache.set(k,outcomes(n,graph,act,epsilon,draws));
      answers[a] = {n,k,wins:cache.get(k)};
    }
    const candidates = {};
    for (const a of actions) {
      const {n,k,wins} = answers[a];
      const {suffix,plan} = branch(tr,t,a,graph);
      const old = answers[actual].wins;
      candidates[a] = {legal:graph.legal(s).includes(a), suffix:suffix.outcome,
        changed:suffix.outcome !== tr.outcome, viable:graph.feasible(n), distance:graph.distance(n),
        left:n.left, same_state:k === answers[actual].k, plan, wins:wins.filter(Boolean).length,
        n:wins.length, gains:wins.filter((v,i) => v && !old[i]).length,
        losses:wins.filter((v,i) => !v && old[i]).length};
    }
    return {decision:diagnose(tr,graph)[t-1], candidates};
  }
  return {actions, version, initial, step, Graph, graphFor, freezeMaps, play, exportTrace, parseFileJSON, readFile, restore, diagnose,
          branch, reachability, policy, continuation, compare, same, differingFields, stateKey};
})();
if (typeof module !== "undefined" && module.exports) module.exports = KeyWorld;
