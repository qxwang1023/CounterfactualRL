/* Post-census verification only. Start with a map and the supplied integer seed.
 * No queues, outcomes, Python training code or stored transition tapes enter here.
 */
"use strict";
const {createHash}=require("node:crypto");
const W=require("../web/engine.js");
const {keyed}=require("../web/quota_bootstrap.js");
const names=["short","medium","long"], steps=[1500,3000,4500];
const cells=["MM","MR","RM","RR"];
const check=(ok,label)=>{if(!ok) throw Error("mirror: "+label);};
const hash=text=>createHash("sha256").update(text,"utf8").digest("hex");
const pack=JSON.stringify;
const setBits=Array.from({length:16},(_,v)=>[0,1,2,3].filter(i=>v&(1<<i)));

function fromSeed(seed,label) {
  check(Number.isSafeInteger(seed) && seed>=0,"integer seed");
  const code=hash(String(seed)+"|"+label), words=[];
  for (let j=64;j>0;j-=8) words.push(parseInt(code.slice(j-8,j),16));
  while (words.length>1 && !words.at(-1)) words.pop();
  const {word}=keyed(words);
  const probability=()=>((word()>>>5)*67108864+(word()>>>6))/9007199254740992;
  const uniform=n=>{
    const shift=Math.clz32(n);
    let sample;
    do {sample=word()>>>shift;} while (sample>=n);
    return sample;
  };
  return {word,probability,uniform};
}

// Diagnostic hashes distinguish 0 from the binary64 value 0.0. Preserve the
// shortest round-trip digits but use Python's exponent boundary and padding.
function decimal(x) {
  check(Number.isFinite(x),"finite table");
  if (Object.is(x,-0)) return "-0.0";
  if ((x!==0 && Math.abs(x)<0.0001) || Math.abs(x)>=1e16) {
    const [mantissa,exponent]=x.toExponential().split("e");
    return mantissa+"e"+exponent[0]+exponent.slice(1).padStart(2,"0");
  }
  return String(x)+(Number.isInteger(x)?".0":"");
}
class Real {
  constructor(value) {this.value=decimal(value);}
}
function encode(x) {
  if (x instanceof Real) return x.value;
  if (typeof x==="bigint") return x.toString();
  if (Array.isArray(x)) return "["+x.map(encode).join(",")+"]";
  if (x && typeof x==="object")
    return "{"+Object.keys(x).sort().map(k=>pack(k)+":"+encode(x[k])).join(",")+"}";
  check(x!==undefined,"missing field");
  return pack(x);
}
const fingerprint=record=>hash(encode(record));
const tuple=s=>[s.x,s.y,s.key,s.door,s.latch,s.left,s.status];
const compare=(a,b)=>a<b?-1:a>b?1:0;

class Board {
  constructor(board) {
    this.limit=board.limit;
    this.d=Array.from({length:board.limit+1},(_,i)=>600n**BigInt(i));
    this.rows=[];
    const ids=new Map(), states=[];
    const next=s=>{
      if (s.status!=="live") return -1;
      const key=W.stateKey(s);
      if (!ids.has(key)) {
        ids.set(key,states.length);
        states.push(s);
      }
      return ids.get(key);
    };
    this.start=next(W.initial(board));
    for (let i=0;i<states.length;i++) {
      const s=states[i], state=tuple(s), edges=[];
      for (const name of W.actions) {
        const {after,event,reward}=W.step(board,s,name);
        if (event==="invalid") continue;
        const index=edges.length, to=next(after);
        check(to===-1 || to>i,"time must decrease");
        edges.push({from:i,to,index,address:i*4+index,name,reward,won:after.status==="won",
          next:to===-1?0:to,status:after.status,record:[state,name,reward,tuple(after)]});
      }
      check(edges.length>=2 && edges.length<=4,"action count");
      const sorted=edges.slice().sort((x,y)=>compare(x.name,y.name));
      const row={state,edges,sorted,left:s.left,head:pack(state.slice(0,6)).slice(0,-1)+","};
      this.rows.push(row);
    }
    this.sorted=states.map((_,i)=>i).sort((a,b)=>{
      for (let i=0;i<6;i++) {
        const order=compare(this.rows[a].state[i],this.rows[b].state[i]);
        if (order) return order;
      }
      return 0;
    });
  }
}

class Values {
  constructor(board,old=null) {
    this.board=board;
    this.q=old?old.q.slice():new Float64Array(4*board.rows.length);
    this.used=old?old.used.slice():new Uint8Array(board.rows.length);
  }
  clone() {return new Values(this.board,this);}
  mask(id) {
    const n=this.board.rows[id].edges.length;
    let best=-Infinity,bits=0;
    for (let i=0;i<n;i++) {
      const x=this.q[id*4+i];
      if (x>best) {best=x;bits=1<<i;}
      else if (x===best) bits|=1<<i;
    }
    return bits;
  }
  best(id) {
    const edges=this.board.rows[id].edges;
    return setBits[this.mask(id)].map(j=>edges[j].name);
  }
  maximum(id) {
    if (id<0) return null;
    const n=this.board.rows[id].edges.length;
    let peak=this.q[id*4];
    for (let j=1;j<n;j++) peak=Math.max(peak,this.q[id*4+j]);
    return peak;
  }
  act(id,explore,fraction) {
    const edges=this.board.rows[id].edges;
    if (explore) return edges[Math.floor(fraction*edges.length)];
    const top=setBits[this.mask(id)];
    return edges[top[Math.floor(fraction*top.length)]];
  }
  learn(edge) {
    const value=this.q[edge.address];
    const next=this.maximum(edge.to);
    const target=next===null?edge.reward:edge.reward+0.97*next;
    const error=target-value;
    this.q[edge.address]=value+0.45*error;
    this.used[edge.from]=1;
    return error;
  }
  row(id) {
    const pairs=this.board.rows[id].sorted.map(e=>[e.name,new Real(this.q[e.address])]);
    return Object.fromEntries(pairs);
  }
  signature() {
    const records=[];
    for (const i of this.board.sorted) if (this.used[i]) {
      const row=this.board.rows[i];
      const pairs=row.sorted.map(e=>"["+pack(e.name)+","+decimal(this.q[e.address])+"]");
      records.push(row.head+"["+pairs.join(",")+"]]");
    }
    return hash("["+records.join(",")+"]");
  }
  policy() {
    const rows=[];
    for (const i of this.board.sorted) if (this.used[i])
      rows.push([...this.board.rows[i].state.slice(0,6),this.best(i)]);
    return hash(pack({clock:"exact",rows}));
  }
  frozen() {
    // Propagate exact probability mass forward. Success on the last step counts.
    const {rows,d,limit}=this.board, mass=Array(rows.length).fill(0n);
    mass[0]=1n;
    let won=0n,lost=0n;
    for (let i=0;i<rows.length;i++) {
      const row=rows[i], bits=this.mask(i), high=setBits[bits].length;
      const explore=12/row.edges.length, bonus=588/high;
      for (const edge of row.edges) {
        const share=mass[i]*BigInt(explore+((bits&(1<<edge.index))?bonus:0));
        if (edge.to!==-1) mass[edge.to]+=share;
        else if (edge.won) won+=share*d[row.left-1];
        else lost+=share*d[row.left-1];
      }
    }
    check(won+lost===d[limit],"probability mass");
    return won;
  }
}


function proposal(board,source,prefix,stream) {
  const edges=board.rows[source.from].edges, n=edges.length-1;
  const shift=Math.clz32(n);
  let tried=0, spill=0;
  while (true) {
    let word;
    if (prefix && tried<prefix.length) word=prefix[tried];
    else {
      word=stream.word();
      spill++;
    }
    tried++;
    const j=word>>>shift;
    if (j<n) return {edge:edges[j+Number(j>=source.index)],spill};
  }
}

function history(board,seed,guard) {
  // Each tick writes a real record into a physical slot before the query.
  const behavior=fromSeed(seed,"behavior"), address=fromSeed(seed,"source");
  const alternatives=fromSeed(seed,"alternative"), q=new Values(board);
  const slots=Array(2048), prefix=new Map(), covered=new Set(), tape=[null];
  let state=board.start;
  const counts={real:6000,simulated:6000,replayed:0,updates:12000,covered:0,
    train_episodes:0,train_wins:0,branch_starts:6000,sim_terminals:0,sim_wins:0};
  for (let n=1;n<=6000;n++) {
    if (n%500===0) guard();
    const explore=behavior.probability()<Math.max(0.04,0.28/(1+(n-1)/2000));
    const fraction=behavior.probability(),real=q.act(state,explore,fraction);
    q.learn(real);
    covered.add(real.address);
    slots[(n-1)%2048]={real,n};
    const slot=address.uniform(Math.min(n,2048)), retrieved=slots[slot], source=retrieved.real;
    const attempts=[];
    const draw={word:()=>{
      const word=alternatives.word();
      attempts.push(word);
      return word;
    }};
    const model=proposal(board,source,null,draw).edge;
    if (steps.includes(n)) prefix.set(n,q.clone());
    q.learn(model);
    covered.add(model.address);
    tape.push({real,source,model,slot,inserted:retrieved.n,attempts,explore,fraction});
    counts.train_episodes+=Number(real.to<0);
    counts.train_wins+=Number(real.won);
    counts.sim_terminals+=Number(model.to<0);
    counts.sim_wins+=Number(model.won);
    state=real.next;
  }
  counts.covered=covered.size;
  const anchor=fingerprint({counts,q:q.signature(),policy:q.policy()});
  return {anchor,tape,prefix,counts};
}
const frame=(n,tick,real,src,sim)=>[n,2*n-1,2*n,(n-1)%2048,real.record,tick.slot,tick.inserted,
  src.record,sim.record];
const payment=(t,h)=>{
  const n=t+h;
  const common={real:n,charged:n,updates:2*n};
  return {h,M:{...common,used:n,discarded:0,replay_writes:0},
            R:{...common,used:n-1,discarded:1,replay_writes:1}};
};
function origin(board,before,tick) {
  const {real,source,model,inserted,slot}=tick,id=source.from;
  const left=before.clone(), right=before.clone();
  left.learn(model);
  right.learn(source);
  const next=edge=>edge.to<0?null:new Real(before.maximum(edge.to));
  const sourceInfo={real:real.record,slot,inserted,original:source.record,proposed:model.record,
    reset:real.to<0,resume:board.rows[real.next].state,before:before.row(id),M:left.row(id),R:right.row(id),
    bootstrap:{M:next(model),R:next(source)}};
  return {sourceInfo,mm:left,mr:left.clone(),rm:right.clone(),rr:right};
}
function intervene(board,name,seed,t,reference,trace) {
  const {tape,prefix}=reference;
  const tick=tape[t],before=prefix.get(t);
  const {sourceInfo,mm,mr,rm,rr}=origin(board,before,tick);
  const spill=fromSeed(seed,"paid-write|"+name+"|"+t+"|0|overflow");
  const first={greedy:null,at_decision:null,action:null,buffer:null,entry:null,
    source:null,model:null,end:null,status:null,visit:null};
  const observe=(name,condition,h)=>{if (condition && first[name]===null) first[name]=h;};
  observe("greedy",mm.mask(tick.source.from)!==rr.mask(tick.source.from),0);
  let decision=null,extra=0,state=tick.real.next,apart=0,rejoined=null;
  let realDiff=0,simDiff=0,sourceDiff=0,resetM=0,resetR=0;
  const rightHistory=[],changes=[],frames={M:[],R:[]},timeline=[];
  const wanted=new Set(trace?[0,1,8,16,32,64,96,128]:[128]);
  const sample=h=>{
    if (!timeline.length || timeline.at(-1)[0]!==h)
      timeline.push([h,mm.frozen(),mr.frozen(),rm.frozen(),rr.frozen()]);
  };
  if (trace) sample(0);
  for (let h=1;h<=128;h++) {
    const n=t+h,left=tape[n],a=left.real,b=rr.act(state,left.explore,left.fraction);
    rightHistory[h]=b;
    const src=left.inserted<=t?left.source:rightHistory[left.inserted-t];
    const other=proposal(board,src,left.attempts,spill), simulated=other.edge;
    extra+=other.spill;
    frames.M.push(frame(n,left,a,left.source,left.model));
    frames.R.push(frame(n,left,b,src,simulated));
    const m=mm.mask(a.from), r=rm.mask(a.from);
    if (m!==r) changes.push([h,board.rows[a.from].edges.length,m,r,a.index]);
    observe("visit",a.from!==b.from,h);
    observe("at_decision",a.from===b.from && m!==rr.mask(b.from),h);
    observe("action",a.name!==b.name,h);
    observe("buffer",a!==b,h);
    observe("source",left.source!==src,h);
    observe("model",left.model!==simulated,h);
    observe("status",a.status!==b.status,h);
    observe("end",(a.to<0)!==(b.to<0),h);
    if (first.action===h) {
      check(a.from===b.from,"first incompatible states");
      decision={h,real:n,state:board.rows[a.from].state,M:a.name,R:b.name,
        best_M:mm.best(a.from),best_R:rr.best(b.from)};
      if (trace) {
        sample(h-1);
        wanted.add(h);
        wanted.add(h+1);
      }
    }
    for (const [x,y,isReal] of [[a,b,true],[left.model,simulated,false]]) {
      const mError=mm.learn(x), rError=rr.learn(y);
      mr.learn(y);
      rm.learn(x);
      if (isReal) observe("entry",a!==b || Math.abs(mError)!==Math.abs(rError),h);
      if (first.greedy===null) observe("greedy",mm.mask(x.from)!==rr.mask(x.from) ||
        mm.mask(y.from)!==rr.mask(y.from),h);
    }
    state=b.next;
    if (state!==a.next) apart++;
    else if (apart && rejoined===null) rejoined=h;
    realDiff+=Number(a!==b);
    simDiff+=Number(left.model!==simulated);
    sourceDiff+=Number(left.source!==src);
    resetM+=Number(a.to<0);
    resetR+=Number(b.to<0);
    if (wanted.has(h)) sample(h);
  }
  const end_q={MM:mm.signature(),MR:mr.signature(),RM:rm.signature(),RR:rr.signature()};
  const tapes={M:hash(pack(frames.M)),R:hash(pack(frames.R))};
  const bills=[payment(t,0),payment(t,128)];
  const proof=fingerprint([t,sourceInfo,first,decision,tapes,end_q,bills]);
  const intervention=frame(t,tick,tick.real,tick.source,tick.model);
  const column=hash(pack([intervention,frames.M,before.signature(),end_q.MM,end_q.RM]));
  check(timeline.at(-1)[0]===128,"horizon");
  const row={values:timeline.at(-1).slice(1),first:first.action,proof,column,resets:[resetM,resetR]};
  const diagnostics={choices:changes,path:[apart,rejoined,realDiff,simDiff,sourceDiff],extra,q:end_q.RR};
  const recording=trace?{map:name,step:t,denominator:board.d[board.limit],trajectory:proof,frames,timeline,
    event:{t,source:sourceInfo,first,decision,tapes,end_q,bills}}:null;
  return {row,diagnostics,recording};
}


function prepare(maps) {
  check(W.version==="keys/1","map version");
  return names.map((name,j)=>{
    check(maps[name].limit===[16,20,25][j],"horizon");
    return new Board(maps[name]);
  });
}
function recover(boards,task,guard=()=>{}) {
  check(task && Object.keys(task).sort().join(",")==="index,seed,trace","task fields");
  const {index,seed,trace}=task;
  check(Number.isInteger(index) && index>=0 && index<8 && Number.isSafeInteger(seed) && seed>=0,"seed slot");
  check(Array.isArray(trace) && trace.every(i=>Number.isInteger(i) && Math.floor(i/9)===index)
    && trace.length===new Set(trace).size,"trace slots");
  const anchors=[],positions=[],traces=[],details=[];
  for (let j=0;j<3;j++) {
    guard();
    const board=boards[j], left=history(board,seed,guard);
    anchors.push(left.anchor);
    for (const t of steps) {
      const slot=9*index+positions.length;
      const {row,diagnostics,recording}=intervene(board,names[j],seed,t,left,trace.includes(slot));
      positions.push(row);
      details.push(diagnostics);
      if (recording) traces.push({slot,...recording});
    }
  }
  return {record:{index,anchors,positions,traces},details};
}
async function main() {
  const fs=require("node:fs"), path=require("node:path"), readline=require("node:readline");
  const root=path.resolve(__dirname,"..");
  const guard=()=>check(!fs.existsSync(path.join(root,"STOP_REQUESTED")),"stop");
  guard();
  check(process.argv.length===3 && process.argv[2]==="--pipe","use the post-census checker");
  const boards=prepare(JSON.parse(fs.readFileSync(path.resolve(root,"config","maps.json"),"utf8")));
  const stream=readline.createInterface({input:process.stdin,terminal:false,crlfDelay:Infinity});
  for await (const line of stream) {
    guard();
    check(line.length<=2048,"input size");
    const value=recover(boards,JSON.parse(line),guard);
    guard();
    process.stdout.write(encode(value)+"\n");
  }
}
if (require.main===module) main().catch(e=>{console.error(e);process.exitCode=1;});
module.exports={names,steps,cells,decimal,Board,Values,fromSeed,history,intervene,prepare,recover,encode};
