// A fictional outdoor mobile scenario. Service at communities comes from the
// Atlas. Representative masts and reception between communities are estimates.
// This does not model traffic, buildings, power, backhaul or facility access.
globalThis.solmaraSignal = function (grid, context, roads = []) {
  const { size, step, coord, index, project, coast, metres, elevation } = grid;
  const classes = [null, "none", "voice-only", "patchy-4g", "reliable-4g"];
  const authored = new Uint8Array(coast.length);
  const proposed = new Uint8Array(coast.length);
  function category(mobile) {
    const level=classes.indexOf(mobile);
    if (level<1) throw new Error("Unknown mobile category: "+mobile);
    return level;
  }

  // Keep unshaded land and water distinct from explicit no-signal zones.
  for (const { geometry, properties } of context.coverage.features) {
    const level = category(properties.mobile);
    solmaraRaster(grid,geometry,k=>{
      if (coast[k]>0) authored[k]=level;
    });
  }

  // Assume 30 m masts, 1.5 m phones and a 900 MHz carrier. Approximate the
  // dominant obstruction with the single knife-edge in ITU-R P.526-16 §4.1
  // (26,31). The service ranges are fictional, not ITU thresholds. Equivalent
  // range scales by 10^(loss/20) relative to a clear free-space path.
  function reception(from,to) {
    // Measure in cells first. Subtracting projected coordinates can change
    // the sample count by one through rounding, missing a narrow ridge.
    const a=from%size, b=Math.floor(from/size);
    const dx=to%size-a, dz=Math.floor(to/size)-b;
    const cells=Math.hypot(dx,dz), distance=cells*step;
    if (distance>16) return 1;
    const count=Math.ceil(cells), tx=metres[from]+30, rx=metres[to]+1.5;
    let v=-Infinity;
    for (let i=1; i<count; i++) {
      const t=i/count;
      const obstruction=elevation(coord(a+dx*t),coord(b+dz*t))-(tx+(rx-tx)*t);
      const wavelength=1/3;
      v=Math.max(v, obstruction*Math.sqrt(2/(wavelength*distance*1000*t*(1-t))));
    }
    const loss=v<=-.78 ? 0 : 6.9+20*Math.log10(Math.hypot(v-.1,1)+v-.1);
    const range=distance * 10**(loss/20);
    return range<=6 ? 4 : range<=11 ? 3 : range<=16 ? 2 : 1;
  }

  // A coastal point can round just outside its zone (South Cape). The
  // settlement record takes precedence at its one land sample.
  const communities=context.communities.features.map(({ properties, geometry })=>{
    const centre=index(...project(geometry.coordinates));
    const level=category(properties.mobile);
    if (!(coast[centre]>0)) throw new Error("Mobile site off land: "+properties.settlementName);
    authored[centre]=level;
    return {centre,origin:project(geometry.coordinates),level,id:properties.settlementId,name:properties.settlementName};
  });

  // Take the best available path without exceeding either site's capability
  // or local scenario. Preserve explicit dead spots and unknown areas.
  const towers=[], targets=[];
  for (let k=0; k<authored.length; k++) {
    if (authored[k]) proposed[k]=1;
    if (authored[k]>1) targets.push(k);
  }
  function addSite(site,level,id,name) {
    towers.push({id,name,mobile:classes[level],x:coord(site%size),z:coord(Math.floor(site/size))});
    for (const k of targets) {
      const cap=Math.min(level,authored[k]);
      if (proposed[k]<cap) proposed[k]=Math.max(proposed[k],Math.min(cap,reception(site,k)));
    }
  }
  function rise(k) {
    return Math.max(...[-1,1,-size,size].map(d=>Math.abs(metres[k]-metres[k+d])));
  }
  // A signal can cross water. Site a village mast where the short approach
  // from its settlement does not itself need a bridge or boat.
  const xy=k=>[coord(k%size),coord(Math.floor(k/size))];
  const streams=(grid.water?.rivers??[]).flatMap(line=>line.slice(1).map((p,i)=>[line[i],p]));
  function bank([x,z],[a,b],[u,v]) {
    return (a-x)*(v-z)-(b-z)*(u-x);
  }
  function dryApproach(centre,a,b,origin) {
    const n=Math.max(Math.abs(a),Math.abs(b));
    if (!n && grid.water?.channel[centre]) return false;
    for (let i=1; i<=n; i++) {
      const k=centre+Math.round(a*i/n)+size*Math.round(b*i/n);
      if (coast[k]<=0 || grid.water?.channel[k]) return false;
    }
    // A diagonal channel can pass between adjacent sample centres.
    const dest=xy(centre+a+size*b);
    for(const start of [origin,xy(centre)]) {
      for(const [p,q] of streams) {
        if(Math.abs(p[0]-dest[0])>2.5 || Math.abs(p[1]-dest[1])>2.5) continue;
        if(bank(start,dest,p)*bank(start,dest,q)<0 && bank(p,q,start)*bank(p,q,dest)<0)
          return false;
      }
    }
    return true;
  }
  for (const {centre,level,id,name,origin} of communities) {
    if (level===1) continue;

    // Prefer nearby high ground set back from the shore. Discount sites
    // on grades over 12% and keep the mast off channels and within reach.
    let site, best=-Infinity;
    for (let a=-3; a<=3; a++) for (let b=-3; b<=3; b++) {
      const k=centre+a+size*b;
      if (a*a+b*b>9 || authored[k]!==level || !dryApproach(centre,a,b,origin) || reception(k,centre)<level) continue;
      const steep=Math.max(0,rise(k)-.12*1000*step);
      const score=metres[k]-3*steep+20*Math.min(1,coast[k])-3*Math.hypot(a,b);
      if (score>best) { best=score; site=k; }
    }
    if (site===undefined) throw new Error("No suitable mobile site for "+name);
    addSite(site,level,id,name);
  }

  // Fill the widest gaps on main roads inside reliable 4G corridors.
  // A relay must serve at least ~2 km of distinct additional road samples.
  const corridor=new Set();
  for (const {points,class:kind} of roads) {
    if (kind!=="main road") continue;
    for (let i=1; i<points.length; i++) {
      const [x,z]=points[i-1], [u,v]=points[i];
      const n=Math.ceil(Math.hypot(u-x,v-z)/step);
      for (let j=0; j<=n; j++) {
        const k=index(x+(u-x)*j/n,z+(v-z)*j/n);
        if (authored[k]===4) corridor.add(k);
      }
    }
  }
  const gaps=[...corridor].filter(k=>proposed[k]<4);
  const candidates=[];
  for (const site of corridor) {
    if (grid.water?.channel[site] || rise(site)>.20*1000*step) continue;
    const reach=gaps.filter(k=>reception(site,k)===4);
    if (reach.length*step>=2) candidates.push({site,reach});
  }
  while (true) {
    let best=0, relay;
    for (const {site,reach} of candidates) {
      const gain=reach.filter(k=>proposed[k]<4).length;
      if (gain>best) { best=gain; relay=site; }
    }
    if (best*step<2) break;
    addSite(relay,4,"relay-"+relay,"Main road relay");
  }

  function at(x,z) {
    if (Math.min(x,z)<coord(0) || Math.max(x,z)>coord(size-1)) return {authored:0,proposed:0};
    const k=index(x,z);
    return {authored:authored[k],proposed:proposed[k]};
  }
  return { authored, proposed, towers, at, classes };
};
