"use strict";
const LabArt = (() => {
  const paths = {
    N:"M12 20V4M5 11l7-7 7 7", E:"M4 12h16m-7-7 7 7-7 7",
    S:"M12 4v16m-7-7 7 7 7-7", W:"M20 12H4m7-7-7 7 7 7",
    PICK:"M14 5a4 4 0 1 1 5 5 4 4 0 0 1-5-5ZM14 10 4 20m2-2 3 3m0-6 2 2",
    OPEN:"M6 10h12v11H6zm3 0V7a4 4 0 0 1 8 0m-5 8v2",
    WAIT:"M12 3a9 9 0 1 0 .01 0M12 7v6l4 2",
    upload:"M4 16v4h16v-4M12 16V4m-5 5 5-5 5 5",
    download:"M4 16v4h16v-4M12 4v12m-5-5 5 5 5-5",
    verify:"M12 2 4 5v6c0 5 3 8 8 11 5-3 8-6 8-11V5zM8 12l3 3 5-6",
    files:"M6 17H4V3h11v2M8 7h8l4 4v10H8zM16 7v4h4M11 15l2 2 4-4",
    report:"M14 3H5v18h14V8l-5-5v5h5M8 12h8M8 16h5",
    inspect:"M18 9V7l-4-4H5v18h6M13 3v5h5M8 8h2M8 12h2M18 18l4 4M19 15a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
    prev:"M5 5v14M19 5l-10 7 10 7z", next:"M19 5v14M5 5l10 7-10 7z",
    reset:"M3 10a9 9 0 1 1 1 7M3 4v6h6",
    play:"M6 4l13 8-13 8z", pause:"M7 5v14m10-14v14", close:"M6 6l12 12M6 18 18 6"
  };
  const icon = (name, size=17) => '<svg viewBox="0 0 24 24" width="'+size+'" height="'+size+
    '" fill="'+(name === "play" ? "currentColor" : "none")+
    '" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+
    (name === "pause" ? 4 : 1.95)+'" aria-hidden="true"><path d="'+paths[name]+'"/></svg>';
  const cell = 44;
  const center = n => n*cell + 22;
  function symbol(c, s, b, occupied=false) {
    if (c === "S") return '<circle r="12" fill="#dbe5f0" stroke="#93aac4" stroke-width="1.5"/>'+
      '<text fill="#344f6a" y="5" text-anchor="middle" font-weight="700" font-size="13">起</text>';
    if (c === "J") return s.latch ?
      '<path d="M-12 -12L12 12M-12 12L12 -12" fill="none" stroke="#9cafc1" stroke-width="3.5" stroke-linecap="round"/>' :
      '<path d="M-13 0H0V-13M-5 -8L0 -13 5 -8M0 0V13M-5 8L0 13 5 8" fill="none" stroke="#6c89a6" stroke-width="2.3" stroke-linejoin="round"/>';
    if (c === "T") return '<path d="M-14 -14V14M-9 -14V14" fill="none" stroke="'+
      (s.key ? "#88b5af" : "#879eb5")+'" stroke-width="2.5" stroke-linecap="round"/>'+
      '<path d="M-3 0H11M5 -6L11 0 5 6" fill="none" stroke="#6991a4" stroke-width="2"/>';
    if (c === "G" && occupied)
      return '<g transform="translate(7 -7) scale(.73)">'+symbol(c,s,b)+'</g>';
    if (c === "G") return '<path d="M-8 13V-14" stroke="#1b6459" stroke-width="3" stroke-linecap="round"/>'+
      '<path d="M-7 -14Q-2 -18 5 -14Q9 -11 15 -14V2Q9 5 4 2Q-1 -1 -7 2Z" fill="#16866d"/>'+
      '<path d="M-14 13H-2" stroke="#1b6459" stroke-width="3" stroke-linecap="round"/>';
    if (c === "A" || c === "B") {
      const picked = s.key === c;
      const dark = c === "A" ? "#895003" : "#205699";
      const light = c === "A" ? "#ffca5c" : "#8bc6fc";
      const size = occupied ? "translate(10 -9) scale(.62)" : "translate(2 1)";
      return '<g opacity="'+(picked && !occupied ? ".56" : "1")+'"><text font-size="13" fill="'+dark+
        '" font-weight="800" text-anchor="middle" x="-12" y="-6">'+c+'</text>' +
        '<g transform="'+size+'">'+
        (picked ? '<path d="M-5 4L0 9 10 -2" fill="none" stroke="'+dark+'" stroke-width="2.4"/>' :
          '<g transform="rotate(42)" stroke="'+dark+'" stroke-width="1.8" stroke-linejoin="round">'+
          '<path d="M-3 -2V16H5V12H2V9H6V5H2V-2Z" fill="'+light+'"/>'+
          '<circle cy="-7" r="8" fill="'+light+'"/><circle cy="-7" r="3" fill="white"/></g>')+'</g></g>';
    }
    if (c === "D") {
      if (s.door) return '<path d="M-12 14V-14H12V14" fill="none" stroke="#189377" stroke-width="3"/>'+
        '<path d="M-11 -13L-2 -9V16L-11 13Z" fill="#81d3b7" stroke="#14886f" stroke-width="1.5"/>';
      const jam = s.status === "jammed";
      return '<rect x="-13" y="-15" width="26" height="31" rx="3" fill="'+(jam ? "#ffdfd8" : "#f2daac")+
        '" stroke="'+(jam ? "#b33b36" : "#926326")+'" stroke-width="2"/>'+
        '<path d="M-9 13V-11H9V13" fill="none" stroke="#a67531" stroke-width="1.3"/>'+
        '<circle cx="7" cy="4" r="1.7" fill="#735328"/><text x="-2" y="6" font-size="13" font-weight="800" text-anchor="middle" fill="#634116">'+b.target+'</text>'+
        (jam ? '<path d="M-15 -14L15 14M-15 14L15 -14" stroke="#ba3329" stroke-width="3.5" stroke-linecap="round"/>' : "");
    }
    return "";
  }

  function atlas() {
    const labels = {S:"起点",J:"单向路口",A:"钥匙 A",B:"钥匙 B",T:"持钥闸口",D:"门",G:"终点"};
    return Object.entries(labels).map(([c,label]) =>
      '<span><svg viewBox="-22 -22 44 44" aria-hidden="true">'+symbol(c,{},{target:"A"})+
      '</svg>'+label+'</span>').join("");
  }
  function path(states, start, end, color, width, dash="", opacity=1) {
    if (end <= start) return "";
    const points = states.slice(start,end+1).map(s => center(s.x)+","+center(s.y)).join(" ");
    return '<polyline fill="none" points="'+points+'" stroke="'+color+'" stroke-width="'+width+
      '" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="'+dash+'" opacity="'+opacity+'"/>';
  }
  function draw(trace, index, fork, label) {
    const b = trace.board, states = trace.states, s = states[index];
    let blocks="", marks="", first=b.grid.length, last=-1;
    b.grid.forEach((row,y) => [...row].forEach((c,x) => {
      const wall = c === "#";
      if (!wall) { first=Math.min(first,y); last=Math.max(last,y); }
      const fill = wall ? "#d0ddeb" : c==="G" ? "#e2f5ed" : "white";
      blocks += '<g transform="translate('+x*cell+' '+y*cell+')">'+
        '<rect x="1.3" y="2.5" width="41.4" height="40.8" rx="5" fill="'+(wall ? "#bdcedf" : "#d5e2ed")+'"/>'+
        '<rect x="1.3" y="0.8" width="41.4" height="40.5" rx="5" fill="'+fill+'"/>'+
        (wall ? '<path d="M8 6H35" stroke="#dce7f2" stroke-width="1.6" stroke-linecap="round"/>' : "")+'</g>';
      if (!wall && c !== ".") marks += '<g transform="translate('+center(x)+' '+center(y)+')">'+
        symbol(c,s,b,s.x===x && s.y===y)+'</g>';
    }));
    const top=first*cell-18, height=(last-first+1)*cell+36;
    const split = Math.min(fork-1,states.length-1), at=states[split];
    const shared=path(states,0,Math.min(index,split),"#3e5774",5);
    const future=path(states,index,states.length-1,"var(--tone)",3.5,"5 7",.65);
    const past=path(states,split,index,"var(--tone)",5);
    const ring='<circle cx="'+center(at.x)+'" cy="'+center(at.y)+'" r="16.2" fill="none" stroke="#ae7407" stroke-width="3.7"/>'+
      '<circle cx="'+center(at.x)+'" cy="'+center(at.y)+'" r="16.2" fill="none" stroke="#ffcc60" stroke-width="2.3"/>';
    const small = "ABG".includes(b.grid[s.y][s.x]) ? " translate(-4 6) scale(.82)" : "";
    const player='<g transform="translate('+center(s.x)+' '+center(s.y)+')'+small+'">'+
      '<circle r="13.5" fill="white" stroke="var(--tone)" stroke-width="1.2"/>'+
      '<circle r="10.7" fill="var(--tone)"/><rect x="-7" y="-5" width="14" height="9" rx="4.5" fill="#fff"/>'+
      '<path d="M-3 -1.8V1M3 -1.8V1" stroke="var(--tone)" stroke-width="2" stroke-linecap="round"/></g>';
    return '<svg class="grid-art" role="img" aria-label="'+label+'" viewBox="-7 '+top+' '+
      (b.grid[0].length*cell+14)+' '+height+'" xmlns="http://www.w3.org/2000/svg">'+
      blocks+future+shared+past+marks+ring+player+'</svg>';
  }
  return {icon, atlas, draw};
})();
if (typeof module !== "undefined" && module.exports) module.exports=LabArt;
