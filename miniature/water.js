// Condition the proposed DEM in metres. Only the proposal runs this step.
// Rivers follow the actual facets of the miniature, including their diagonals.
globalThis.solmaraWater = function(grid,atlas) {
  const {size,step,coord,coast,metres,index,project}=grid;
  const count=metres.length;
  const xy=k=>[coord(k%size),coord(Math.floor(k/size))];
  const edges=[-1,1,-size,size,1-size,size-1];
  const neighbours=[...edges,-size-1,size+1];
  const lakeAt=new Uint8Array(count);
  const lakeLevels=new Float32Array(count);
  const lakeEdges=new Map();
  const land=[];
  for (let k=0;k<count;k++) if (coast[k]>0) land.push(k);

  // The atlas shore mask already includes the lake polygons and any protected
  // village sites. Recover each connected basin and estimate its low bank.
  const lakes=atlas.lakes.features.map((f,i)=>{
    const ring=f.geometry.coordinates[0].map(project);
    const mean=d=>ring.reduce((s,p)=>s+p[d],0)/ring.length;
    const seed=index(mean(0),mean(1));
    if (coast[seed]>0) throw new Error("Missing lake basin: "+f.properties.name);
    const cells=new Set([seed]);
    let low=Infinity;
    // Both endpoints can be in water while the intervening segment clips
    // a headland. Retain the vector shoreline on these small lake graphs.
    const side=([x,z],[u,v],[p,q])=>(u-x)*(q-z)-(v-z)*(p-x);
    function crossesBank(a,b) {
      for (let j=1;j<ring.length;j++) {
        const c=ring[j-1],d=ring[j];
        if (side(a,b,c)*side(a,b,d)<0 && side(c,d,a)*side(c,d,b)<0) return true;
      }
      return false;
    }
    for (const k of cells) {
      lakeAt[k]=i+1;
      const links=[];
      for (const d of edges) {
        if (coast[k+d]>0) low=Math.min(low,metres[k+d]);
        else if (!crossesBank(xy(k),xy(k+d))) {
          cells.add(k+d);
          links.push(d);
        }
      }
      lakeEdges.set(k,links);
    }
    const level=Math.max(2,Math.floor(low));
    return {name:f.properties.name,cells:[...cells],level};
  });
  const sea=k=>coast[k]<0 && !lakeAt[k];
  // Suggest existing valleys, but let the new divides redirect their courses.
  // Lower a narrow strip under the authored line, strongest along main stems.
  const guide=new Float32Array(count);
  const inlet=new Float32Array(count);
  for (const f of atlas.rivers.features) {
    const points=f.geometry.coordinates.map(project);
    const strength=f.properties.importance===1 ? 1 : .65;
    const trace=[];
    for (let i=1;i<points.length;i++) {
      const [x,z]=points[i-1],[u,v]=points[i];
      const n=Math.ceil(Math.hypot(u-x,v-z)/(.25*step));
      for (let j=0;j<=n;j++) {
        const a=x+(u-x)*j/n,b=z+(v-z)*j/n,c=index(a,b);
        if (strength===1 && c!==trace.at(-1)) trace.push(c);
        for (let dx=-2;dx<=2;dx++) for (let dz=-2;dz<=2;dz++) {
          const k=c+dx+dz*size,[p,q]=xy(k);
          const w=strength*Math.exp(-((p-a)**2+(q-b)**2)/.22);
          guide[k]=Math.max(guide[k],w);
        }
      }
    }
    // Keep the main approaches to both lakes. In Marindi the river separates
    // the north-bank market and homes from the land to the south.
    const entry=trace.findIndex(k=>lakeAt[k]);
    let distance=0;
    for (let j=entry-1;j>=0;j--) {
      const [a,b]=xy(trace[j]),[x,z]=xy(trace[j+1]);
      distance+=Math.hypot(x-a,z-b);
      if (distance>3) break;
      inlet[trace[j]]=lakes[lakeAt[trace[entry]]-1].level+1+2*distance*distance;
    }
  }
  for (const k of land) {
    metres[k]-=guide[k]*Math.min(48,.45*metres[k]);
    if (inlet[k]) metres[k]=Math.min(metres[k],inlet[k]);
  }
  const sites=new Uint8Array(count);
  // The land model extends a few narrow headlands under coastal villages.
  // Reserve those added cells so streams meet the original shore only once.
  if (atlas.land) {
    for (const k of land) sites[k]=1;
    for (const f of atlas.land.features) solmaraRaster(grid,f.geometry,k=>{sites[k]=0;});
  }
  const places=grid.places ?? atlas.settlements.features.map(f=>project(f.geometry.coordinates));
  for (const [x,z] of places) {
    const centre=index(x,z);
    for (const d of [0,...neighbours]) {
      const [a,b]=xy(centre+d);
      if (Math.hypot(x-a,z-b)<(inlet[centre+d] ? .5 : .85)*step) sites[centre+d]=1;
    }
  }

  // Expand in increasing spill height from the sea. A slight grade resolves
  // flat depressions. Treat a whole lake as one node with a single spillway.
  const downstream=new Int32Array(count).fill(-1);
  function drain() {
    const heap=[], seen=new Uint8Array(count);
    function push(k) {
      let i=heap.length;
      while (i>0) {
        const parent=(i-1)>>1;
        if (metres[heap[parent]]<=metres[k]) break;
        heap[i]=heap[parent];
        i=parent;
      }
      heap[i]=k;
    }
    function pop() {
      const k=heap[0],last=heap.pop();
      if (heap.length) {
        let i=0;
        while (2*i+1<heap.length) {
          let child=2*i+1;
          if (metres[heap[child+1]]<metres[heap[child]]) child++;
          if (metres[last]<=metres[heap[child]]) break;
          heap[i]=heap[child];
          i=child;
        }
        heap[i]=last;
      }
      return k;
    }
    for (const k of land) {
      if (!sites[k] && edges.some(d=>sea(k+d))) {
        seen[k]=1;
        push(k);
      }
    }
    function flood(avoidSites) {
      while (heap.length) {
        const k=pop();
        for (const d of edges) {
          const next=k+d;
          if (seen[next] || sea(next) || (avoidSites && sites[next])) continue;
          seen[next]=1;
          const lake=lakes[lakeAt[next]-1];
          if (lake) {
            lake.level=Math.max(lake.level,metres[k]+.2);
            lake.outlet=next;
            downstream[next]=k;
            lake.cells=[next];
            for (const cell of lake.cells) {
              metres[cell]=lake.level;
              push(cell);
              for (const e of lakeEdges.get(cell)) {
                if (seen[cell+e]) continue;
                downstream[cell+e]=cell;
                seen[cell+e]=1;
                lake.cells.push(cell+e);
              }
            }
          } else {
            metres[next]=Math.max(metres[next],metres[k]+.2+metres[k]*.002);
            push(next);
          }
        }
      }
    }
    // Drain occupied sites into the adjacent valleys after finding bypasses.
    flood(true);
    for (const k of land) {
      if (seen[k]) continue;
      if (edges.some(d=>sea(k+d))) {
        seen[k]=1;
        push(k);
      }
      for (const d of edges) if (seen[k+d]) push(k+d);
    }
    flood(false);

    // Route to the steepest downhill neighbour. Crossing the other mesh
    // diagonal is safe only when its midpoint lies between the two heights.
    for (const k of land) {
      let best=0;
      for (const d of neighbours) {
        const q=k+d;
        if (metres[q]>=metres[k]) continue;
        if (Math.abs(d)===size+1) {
          const sign=Math.sign(d);
          const mid=(metres[k+sign]+metres[k+sign*size])*.5;
          if (mid>=metres[k] || mid<=metres[q] ||
              coast[q]<0 || coast[k+sign]<0 || coast[k+sign*size]<0) continue;
        }
        const length=Math.abs(d)===1 || Math.abs(d)===size ? 1 : Math.SQRT2;
        const slope=(metres[k]-metres[q])/length*(sites[q] ? 1e-8 : 1);
        if (slope>best) {
          downstream[k]=q;
          best=slope;
        }
      }
      if (!best) throw new Error("No outlet for terrain cell "+k);
    }

    // Equal-height lake vertices are listed from the outlet inwards. Reverse
    // them before sorting so inflows are counted exactly once at the outlet.
    const order=land.concat(...lakes.map(l=>l.cells)).reverse().sort((a,b)=>metres[b]-metres[a]);
    const area=new Float64Array(count);
    const runoff=new Float64Array(count);
    for (const k of order) {
      const [x,z]=xy(k),q=downstream[k];
      area[k]+=step*step;
      // Illustrative wet east/southeast and drier leeward catchments.
      runoff[k]+=step*step*(1+.36*Math.tanh((x+.45*z-18)/20));
      area[q]+=area[k];
      runoff[q]+=runoff[k];
    }
    return {area,runoff,order};
  }

  // Share the adjustment between filling each pit and cutting its spillway.
  // Project part of the unfilled depth down the preliminary drainage paths.
  const original=metres.slice();
  const initial=drain();
  const bed=metres.slice();
  for (const k of initial.order) {
    if (coast[k]<0) continue;
    if (metres[k]-original[k]>1) bed[k]=Math.min(bed[k],.38*metres[k]+.62*original[k]);
    if (metres[k]-bed[k]<1) continue;
    const q=downstream[k];
    bed[q]=Math.min(bed[q],bed[k]-.2);
  }
  // Widen the ravines with drainage area, then recompute flow on the cut DEM.
  const cut=new Float32Array(count);
  for (const k of land) {
    const breach=Math.max(0,original[k]-bed[k]);
    cut[k]=Math.max(cut[k],breach);
    if (initial.runoff[k]<2) continue;
    const depth=breach+Math.min(85,33*Math.log1p(initial.runoff[k]/6));
    for (let dx=-3;dx<=3;dx++) for (let dz=-3;dz<=3;dz++) {
      const q=k+dx+dz*size;
      const taper=Math.max(0,Math.min(1,1-(original[q]-original[k])/200));
      cut[q]=Math.max(cut[q],depth*taper*Math.exp(-(dx*dx+dz*dz)/(3+breach/60)));
    }
  }
  for (const k of land) metres[k]=original[k]-Math.min(cut[k],Math.max(0,original[k]-15)*.32);
  const {area,runoff,order}=drain();
  for (const lake of lakes) for (const k of lake.cells) {
    lakeLevels[k]=lake.level;
    for (const d of neighbours) lakeLevels[k+d]=lake.level;
  }

  // The head of a catchment extends up the dominant tributary. This lets
  // even a small steep island show seasonal drainage above its sea mouths.
  const channel=new Uint8Array(count), incoming=new Uint8Array(count);
  const perennial=new Uint8Array(count);
  const dominant=new Int32Array(count);
  for (const k of order) {
    const q=downstream[k];
    if (runoff[k]>runoff[dominant[q]]) dominant[q]=k;
    if (lakeAt[k]) {
      if (lakes[lakeAt[k]-1].outlet!==k) continue;
    } else if (!channel[k]) {
      const threshold=inlet[k] ? 1.5 : Math.min(sea(q) ? 6.5 : 12,12-9*guide[k]);
      if (runoff[k]<threshold) continue;
      let head=k;
      for (let j=0;j<4;j++) {
        const upstream=dominant[head];
        if (runoff[upstream]<1.5 || lakeAt[upstream]) break;
        channel[upstream]=1;
        incoming[head]++;
        head=upstream;
      }
    }
    channel[k]=1;
    if (inlet[k] || lakeAt[k] || runoff[k]>=12 || perennial[k]) {
      perennial[k]=perennial[q]=1;
    }
    if (coast[q]>0) channel[q]=1;
    incoming[q]++;
  }
  // The regional runoff cutoff hides named seasonal gullies, especially
  // on the dry west coast. These additional head cells come from the
  // river name register (source_id to row * 361 + column). Follow only
  // existing receivers. Keep the runoff and persistence rules unchanged.
  if (size===361 && step===.4 && atlas.rivers.features.length===99) {
    const namedHeads={
      47:55358, 55:67672, 56:47798, 57:83938, 69:100190, 71:53552, 82:69381,
      91:43425, 101:32606, 103:54240, 105:70470, 107:55710, 159:43116, 173:45993,
      184:21149, 186:63301, 208:51753, 245:27141, 253:41311, 259:37214, 275:59644,
      276:60713, 278:58916, 279:61069, 302:41905, 303:84046, 305:50941, 306:103130,
      313:39660, 349:65641, 351:43347, 438:56027, 449:21797, 474:38656, 476:22827,
      556:26188, 590:14326, 628:47959, 688:42646, 690:63924, 864:97663, 867:61064,
      868:23047, 1167:63224, 1213:66466,
    };
    for (let k of Object.values(namedHeads)) {
      while (coast[k]>0 && !channel[k]) {
        channel[k]=1;
        k=downstream[k];
        incoming[k]++;
      }
    }
  }
  // Grade can only change at a row, column or diagonal of the triangle mesh.
  // Check every intersection before accepting any sub-cell bend.
  function descends([a,b],[x,z]) {
    const origin=coord(0),cuts=[0,1];
    for (const [u,v] of [[a-origin,x-origin],[b-origin,z-origin],[a+b-2*origin,x+z-2*origin]]) {
      for (let n=Math.floor(Math.min(u,v)/step)+1;n<Math.max(u,v)/step;n++) {
        cuts.push((n*step-u)/(v-u));
      }
    }
    let previous=Infinity;
    for (const t of cuts.sort((p,q)=>p-q)) {
      const h=grid.elevation(a+(x-a)*t,b+(z-b)*t);
      if (h>previous+1e-6) return false;
      previous=h;
    }
    return true;
  }
  function smooth(line) {
    // Introduce gentle lateral variation then round the bends. Leave the
    // stream in the same cells and never move confluences or shorelines.
    for (const amplitude of [.10,0]) for (let i=1;i<line.length-1;i++) {
      const [a,b]=line[i-1],[x,z]=line[i],[u,v]=line[i+1];
      const k=index(x,z);
      if (coast[k]<.6) continue;
      const t=amplitude*Math.sin(x*1.6+z*.65)*Math.sin(z*1.7-x*.88);
      const bend=[x+.24*(a+u-2*x)-t*(v-b),z+.24*(b+v-2*z)+t*(u-a)];
      if (index(...bend)===k && descends(line[i-1],bend) && descends(bend,line[i+1])) {
        line[i]=bend;
      }
    }
  }

  // Split reaches at confluences. Hide lines submerged inside lakes.
  // The threshold marks intermittent streams for illustration. There are no
  // measured flows. Major lake approaches and outlets remain open year-round.
  const rivers=[],riverAreas=[],seasonal=[];
  for (const k of order) {
    if (!channel[k] || (incoming[k]===1 && !lakeAt[k])) continue;
    const line=[xy(k)],areas=[area[k]];
    let q=k, last;
    do {
      last=q;
      q=downstream[q];
      line.push(xy(q));
      areas.push(incoming[q]>1 ? area[last] : area[q]);
    } while (incoming[q]===1 && coast[q]>0);
    if (grid.elevation) smooth(line);
    rivers.push(line);
    riverAreas.push(areas);
    seasonal.push(!perennial[last]);
  }
  return {rivers,riverAreas,seasonal,lakes,lakeLevels,downstream,area,channel};
};
