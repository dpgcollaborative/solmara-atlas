// Adjust the regional alignment only. The Atlas still owns access, timetable,
// ferry geometry and the graph of connections between settlements.
globalThis.solmaraAccess = function (grid,atlas,water) {
  const {size,step,coord,metres,coast,project}=grid;
  const origin=coord(0), snap=.02; // 20 m travel-network junction tolerance
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const mix=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
  function station(a,b,p) {
    const dx=b[0]-a[0], dz=b[1]-a[1];
    return Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dz)/(dx*dx+dz*dz)));
  }
  const geographic=([x,z])=>[79.6+x/109.45,-10.4-z/110.61];

  function sample(field,x,z) {
    const i=(x-origin)/step, j=(z-origin)/step;
    const a=Math.floor(i), b=Math.floor(j), k=a+size*b, u=i-a, v=j-b;
    return u+v<=1
      ? field[k]*(1-u-v)+field[k+1]*u+field[k+size]*v
      : field[k+size+1]*(u+v-1)+field[k+1]*(1-v)+field[k+size]*(1-u);
  }

  // Position along ab at its intersection with cd. Include shared vertices,
  // then collapse duplicate bridge symbols at river bends or confluences.
  function intersection(a,b,c,d) {
    const x=b[0]-a[0], z=b[1]-a[1], u=d[0]-c[0], v=d[1]-c[1];
    const det=x*v-z*u;
    if (Math.abs(det)<1e-12) return null;
    const dx=c[0]-a[0], dz=c[1]-a[1];
    const t=(dx*v-dz*u)/det, s=(dx*z-dz*x)/det;
    return t>=-1e-9 && t<=1+1e-9 && s>=-1e-9 && s<=1+1e-9 ? t : null;
  }

  const rivers=water.rivers.flatMap((points,r)=>points.slice(1).map((d,i)=>({
    c:points[i], d, area:water.riverAreas?.[r]?.[i] ?? 1
  })));
  // Raster shoreline cells can miss narrow inlets, especially on the western
  // coast. Keep the corresponding vector edges in the routing cost too.
  const shores=[atlas.land,atlas.lakes].flatMap(layer=>(layer?.features || []).flatMap(f=>{
    const ring=f.geometry.coordinates[0].map(project);
    return ring.slice(1).map((d,i)=>({c:ring[i],d}));
  }));
  const roads=[], edges=[], crossings=[], legs=new Map();
  // Only vehicles lose Osnor–Lydessa in rain. Keep the walking route.
  const places=new Map(atlas.settlements.features.map(f=>[String(f.geometry.coordinates),f.properties.id]));
  // Keep the dense street intersections around Marindi market and Navaro
  // hospital in place when fitting the regional roads outside town.
  const urban=atlas.settlements.features.filter(f=>["ST-0516","ST-0649"].includes(f.properties.id))
    .map(f=>project(f.geometry.coordinates));
  const terminals=[];
  for (const [feature,{geometry,properties}] of atlas.roads.features.entries()) {
    const segments=geometry.type==="LineString" ? [geometry.coordinates] : geometry.coordinates;
    for (const [part,line] of segments.entries()) {
      const ends=[places.get(String(line[0])),places.get(String(line.at(-1)))];
      const closedInRain=properties.class==="local road" && ends.includes("ST-0325") && ends.includes("ST-0238");
      const road={feature,part,class:properties.class,closedInRain,points:[project(line[0])]};
      roads.push(road);
      const stations=line.map(project);
      terminals.push(stations[0],stations.at(-1));
      // Round the Orivale–Sarga spur on the southern shelf instead of
      // climbing to the original bend between the two coastal villages.
      if (line.length===3 && ends.includes("ST-0107") && ends.includes("ST-0102")) {
        stations[1]=[2.05,43.85];
      }
      for (let i=1;i<line.length;i++) {
        const start=line[i-1], end=line[i];
        edges.push({road,start,end,a:stations[i-1],b:stations[i]});
      }
    }
  }

  // Fit a path through a sequence of cross-sections between the anchors.
  // Follow contours with less leeway for steep stretches on vehicle roads.
  // Grade preferences and crossing costs are illustrative, not design limits.
  function alignment(a,b,road,streams,banks) {
    const trail=road.class==="trail";
    const length=distance(a,b), count=Math.ceil(length/(trail ? step*.6 : step));
    const scale=trail ? .125 : road.class==="main road" ? .07 : .10;
    const reach=trail ? 4 : 3, spacing=trail ? .12 : .16;
    const dx=(b[0]-a[0])/length, dz=(b[1]-a[1])/length;
    let previous=[{p:a,cost:0,offset:0,turn:0}];
    for (let i=1;i<=count;i++) {
      const centre=mix(a,b,i/count), next=[];
      const width=urban.some(p=>distance(p,centre)<1) ? 0
        : Math.min(trail ? 9 : 7,reach*i,reach*(count-i));
      for (let n=-width;n<=width;n++) {
        const offset=n*spacing;
        const p=i===count ? b : [centre[0]-dz*offset,centre[1]+dx*offset];
        const node={p,offset,cost:Infinity};
        for (const from of previous) {
          if (Math.abs(from.offset-offset)>spacing*reach+1e-8) continue;
          const q=from.p, run=distance(q,p);
          const turn=(offset-from.offset)/run;
          let cost=from.cost+run*(1+.35*offset*offset)+.16*(turn-from.turn)**2;
          if (i===count) cost+=.16*turn*turn;
          if (cost>=node.cost) continue;
          // Sample within each section too, so a short cliff or channel
          // cannot disappear between two points at similar elevation.
          let last=sample(metres,...q);
          for (let j=1;j<=4;j++) {
            const x=q[0]+(p[0]-q[0])*j/4, z=q[1]+(p[1]-q[1])*j/4;
            const h=sample(metres,x,z);
            const grade=Math.abs(h-last)*4/(run*1000);
            const shore=sample(coast,x,z);
            cost+=run/4*(.45*(grade/scale)**2 + 5*Math.max(0,grade/scale-1)**2
              + (trail ? 18*Math.max(0,grade/.18-1)**2 : 0)
              + (shore<0 ? 500 : Math.max(0,.35-shore)*2));
            last=h;
          }
          if (cost>=node.cost) continue;
          for (const {c,d} of banks) {
            if (intersection(q,p,c,d)!==null) cost+=1000;
          }
          for (const {c,d,area} of streams) {
            if (intersection(q,p,c,d)===null) continue;
            // Minimise repeated crossings and long diagonal spans.
            const sine=Math.abs((p[0]-q[0])*(d[1]-c[1])-(p[1]-q[1])*(d[0]-c[0]))/(run*distance(c,d));
            cost+=(.28+.03*Math.sqrt(area))/Math.max(.2,sine);
          }
          if (cost<node.cost) {
            node.cost=cost;
            node.from=from;
            node.turn=turn;
          }
        }
        next.push(node);
      }
      previous=next;
    }
    const points=[];
    for (let n=previous[0];n;n=n.from) points.push(n.p);
    return points.reverse();
  }

  for (const edge of edges) {
    const {road,a,b,start,end}=edge;
    const metadata={feature:road.feature,part:road.part,class:road.class};
    // Local candidates fit inside a 1.12 km corridor on either side.
    const nearby=(c,d,margin)=>[0,1].every(k=>Math.min(c[k],d[k])<=Math.max(a[k],b[k])+margin
      && Math.max(c[k],d[k])>=Math.min(a[k],b[k])-margin);
    const streams=rivers.filter(({c,d})=>nearby(c,d,1.13));
    let path=[a,b];
    if (road.class!=="causeway") {
      // A neighbouring road may have moved towards this one too.
      const others=edges.filter(e=>e!==edge && nearby(e.a,e.b,2.26));
      const intersects=(p,q)=>others.some(e=>{
        const pts=e.path || [e.a,e.b];
        for (let j=1;j<pts.length;j++) {
          const t=intersection(p,q,pts[j-1],pts[j]);
          if (t!==null && t>1e-8 && t<1-1e-8) return true;
        }
        return false;
      });
      // Pin the original junctions between vertices, including the 20 m
      // endpoint tolerance used to connect roads in the travel network.
      const pins=new Set([1]);
      for (const e of others) {
        const t=intersection(a,b,e.a,e.b);
        if (t>1e-8 && t<1-1e-8) pins.add(t);
      }
      for (const p of terminals) {
        const t=station(a,b,p);
        if (t>1e-8 && t<1-1e-8 && distance(p,mix(a,b,t))<=snap) pins.add(t);
      }
      const banks=shores.filter(({c,d})=>nearby(c,d,1.13));
      path=[a];
      for (const t of [...pins].sort((a,b)=>a-b)) {
        const q=t===1 ? b : mix(a,b,t);
        const fit=alignment(path.at(-1),q,road,streams,banks);
        if (fit.slice(1).some((p,i)=>intersects(fit[i],p))) path.push(q);
        else path.push(...fit.slice(1));
      }
    }
    edge.path=path;
    road.points.push(...path.slice(1));
    const ll=path.map(geographic);
    if (distance(project(start),a)===0) ll[0]=start;
    if (distance(project(end),b)===0) ll[ll.length-1]=end;
    legs.set(start+"/"+end,ll);

    if (road.class==="causeway") continue;
    for (let i=1;i<path.length;i++) {
      const p=path[i-1], q=path[i];
      for (const {c,d} of streams) {
        const t=intersection(p,q,c,d);
        if (t===null) continue;
        const point=mix(p,q,t);
        if (crossings.some(x=>distance(point,x.point)<1e-5)) continue;
        crossings.push({...metadata,point,angle:Math.atan2(p[1]-q[1],q[0]-p[0]),
          kind:road.class==="trail"?"footbridge":"bridge"});
      }
    }
  }
  for (const {points,feature,part,class:type} of roads) {
    if (type!=="causeway") continue;
    // A bent causeway's midpoint must lie on its actual alignment.
    let remaining=points.slice(1).reduce((s,p,i)=>s+distance(points[i],p),0)/2;
    for (let i=1;i<points.length;i++) {
      const a=points[i-1], b=points[i], length=distance(a,b);
      if (remaining<=length) {
        crossings.push({feature,part,class:type,kind:type,point:mix(a,b,remaining/length),
          angle:Math.atan2(a[1]-b[1],b[0]-a[0])});
        break;
      }
      remaining-=length;
    }
  }

  // Match a published leg by its original endpoints, in either direction.
  function leg(start,end) {
    const known=legs.get(start+"/"+end) ?? legs.get(end+"/"+start)?.slice().reverse();
    if (known) return known;
    const p=project(start), q=project(end);
    if (distance(p,q)<=snap) return [start,end];

    // Some travel lines split a road between its vertices. Recover the
    // corresponding section by distance along its original axis, preserving
    // the same 20 m tolerance as the network. Ferries pass through unchanged.
    for (const {a,b,path} of edges) {
      const s=station(a,b,p), t=station(a,b,q);
      if (distance(p,mix(a,b,s))>snap || distance(q,mix(a,b,t))>snap) continue;
      const marks=path.map(v=>station(a,b,v));
      function at(u,source) {
        const i=Math.max(1,marks.findIndex(m=>m>=u));
        const v=mix(path[i-1],path[i],(u-marks[i-1])/(marks[i]-marks[i-1]));
        return distance(v,project(source))<=snap ? source : geographic(v);
      }
      const first=at(s,start), last=at(t,end);
      // Published coordinates are rounded to six decimal places.
      const inside=path.filter((v,i)=>marks[i]>Math.min(s,t) && marks[i]<Math.max(s,t)
        && distance(v,project(first))>.0001 && distance(v,project(last))>.0001);
      if (s>t) inside.reverse();
      const line=[first,...inside.map(geographic),last];
      legs.set(start+"/"+end,line);
      return line;
    }
    return [start,end];
  }
  return {roads,crossings,leg};
};
