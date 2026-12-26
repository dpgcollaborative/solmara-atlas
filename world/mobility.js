// Local metres, +x east and +z south. Yaw is clockwise from north.
// The host supplies dry bridge decks via surface.water and may append trunks.
globalThis.worldMobility=function(data,surface,local){
  const roads=data.roads.map(r=>({...r,path:explorerPath(r.points)}));
  const obstacles=[];
  const half=data.region?.half??500;
  const inside=(x,z)=>Math.abs(x)<=half && Math.abs(z)<=half;
  const square=(x,z)=>Math.abs(x)<36 && z>-40 && z<64;
  const kiosks=[[-8.1,21.5],[-9.5,28],[10,20.8],[13,40],[19.9,14]];
  function market(x,z){
    const a=Math.abs(x);
    // Keep both east passages of the field square open to their A3 doors.
    const passage=x>0 && ((z>1.8 && z<11.4) || (z>22.2 && z<42));
    if(!passage && a>23.6 && a<35.8 && z>-29 && z<63)return true;
    if((a>.6 && a<22 && z>-39 && z<-24.5)||(a>5.8 && a<27 && z>49.5 && z<64))return true;
    if(a<13 && Math.abs(z)<18.3 && (a>2.5 || z< -5.8))return !(x>=12.94 && Math.abs(z-6.75)<.6);
    if(Math.abs(x-7.7)<2.6 && Math.abs(z-31)<2.65)return true;
    if(Math.abs(a-17)<1.9 && [-18,-3,10,22,44].some(i=>Math.abs(i-z)<1.9))return true;
    if(Math.abs(a-9.5)<1.9 && Math.abs(z-36)<1.9)return true;
    return kiosks.some(([u,v])=>Math.abs(x-u)<1.1 && Math.abs(z-v)<1.5);
  }

  // Only gameplay cells are queryable. Objects extending into the rendering
  // halo still contribute to boundary cells, without aliasing another row.
  const size=20,cell=x=>Math.floor(x/size),limit=Math.ceil(half/size),stride=limit*2+1;
  function grid(){
    const map=new Map();
    const at=(i,j)=>map.get(i*stride+j)||[];
    function each(left,top,right,bottom,fn){
      for(let i=Math.max(-limit,cell(left));i<=Math.min(limit,cell(right));i++){
        for(let j=Math.max(-limit,cell(top));j<=Math.min(limit,cell(bottom));j++)fn(i*stride+j);
      }
    }
    function add(item,left,top,right=left,bottom=top){
      each(left,top,right,bottom,k=>{
        if(!map.has(k))map.set(k,[]);
        map.get(k).push(item);
      });
    }
    function visit(left,top,right,bottom,fn){
      each(left,top,right,bottom,k=>map.get(k)?.forEach(fn));
    }
    return {add,visit,at,near:(x,z)=>at(cell(x),cell(z)),clear:()=>map.clear()};
  }
  const buildings=grid(),trunks=grid(),streets=grid(),edges=grid();
  for(const b of data.buildings){
    if(b.siteId==="MK-001")continue;
    const xs=b.ring.map(p=>p[0]),zs=b.ring.map(p=>p[1]);
    buildings.add(b.ring,Math.min(...xs)-2,Math.min(...zs)-2,Math.max(...xs)+2,Math.max(...zs)+2);
  }
  function occupied(x,z,pad){
    for(const ring of buildings.near(x,z)){
      let hit=false;
      for(let i=0,j=ring.length-1;i<ring.length;j=i++){
        const [u,v]=ring[i],[a,b]=ring[j],dx=a-u,dz=b-v;
        if((v>z)!==(b>z) && x<u+dx*(z-v)/dz)hit=!hit;
        const t=Math.max(0,Math.min(1,((x-u)*dx+(z-v)*dz)/(dx*dx+dz*dz||1)));
        if((x-u-t*dx)**2+(z-v-t*dz)**2<pad*pad)return true;
      }
      if(hit)return true;
    }
    return false;
  }
  // Trees, poles and veranda sockets are appended in separate batches.
  let indexed=0;
  function blocked(x,z){
    if(indexed>obstacles.length){trunks.clear();indexed=0;}
    while(indexed<obstacles.length){
      const p=obstacles[indexed++],r=p.radius;
      trunks.add(p,p.x-r,p.z-r,p.x+r,p.z+r);
    }
    return trunks.near(x,z).some(p=>(x-p.x)**2+(z-p.z)**2<p.radius**2);
  }
  function free(x,z,mode){
    if(!inside(x,z) || surface.water(x,z))return false;
    if(local && Math.hypot(x+450,z+164)<119 && !local.clear(x,z,.29))return false;
    if(square(x,z) && (mode!=="walk" || market(x,z)))return false;
    if(occupied(x,z,mode==="drive"?1.1:.35))return false;
    if(blocked(x,z))return false;
    return mode!=="drive" || streets.near(x,z).some(r=>r.path.nearest(x,z).distance<=r.width/2-1);
  }
  // A free spot can still put a different house between a visitor and the
  // entrance. Test the view right up to the face of the registered wall.
  function sight(x,z,u,v){
    const length=Math.hypot(x-u,z-v);
    for(let d=0;d<length-.07;d+=.075){
      const a=x+(u-x)*d/length,b=z+(v-z)*d/length;
      if(occupied(a,b,.015)||blocked(a,b))return false;
    }
    return true;
  }
  function move(x,z,dx,dz,mode){
    // Limit the sweep to less than the clearance around a wall or trunk.
    const steps=Math.ceil(Math.hypot(dx,dz)/.16);
    for(let i=0;i<steps;i++){
      const u=x+dx/steps,v=z+dz/steps;
      if(free(u,v,mode)){x=u;z=v;}
      else if(dx && free(u,z,mode))x=u;
      else if(dz && free(x,v,mode))z=v;
      else break;
    }
    return {x,z};
  }

  // The regional roads are already noded. Split at address lane junctions and
  // at-grade road crossings, including links ending mid-segment. The lane
  // version of the square duplicates its nine surveyed street legs.
  const nodes=new Map();
  function node(x,z){
    const key=x+","+z;
    if(!nodes.has(key))nodes.set(key,{x,z,links:[]});
    return nodes.get(key);
  }
  const network=roads.filter(r=>r.kind!=="lane" || r.name!=="Market Square");
  const ends=grid(),crossings=grid();
  // The field bake rounds to centimetres. Prefer the actual junction over
  // a nearly coincident intersection that would kink the road tangent.
  const tolerance=.012,tolerance2=tolerance**2;
  function junction(x,z){
    if(!inside(x,z))return;
    if(!ends.near(x,z).some(([u,v])=>(x-u)**2+(z-v)**2<=tolerance2))
      ends.add([x,z],x-tolerance,z-tolerance,x+tolerance,z+tolerance);
  }
  for(const r of network){
    junction(...r.points[0]);
    junction(...r.points.at(-1));
  }
  for(const road of network)for(let i=1;i<road.points.length;i++){
    const [u,v]=road.points[i];
    const [x,z]=road.points[i-1];
    const a={road,x,z,dx:u-x,dz:v-z,left:Math.min(x,u),right:Math.max(x,u),
      top:Math.min(z,v),bottom:Math.max(z,v)};
    if(road.width>=4){
      const pad=road.width/2;
      streets.add(road,a.left-pad,a.top-pad,a.right+pad,a.bottom+pad);
    }
    crossings.visit(a.left,a.top,a.right,a.bottom,b=>{
      if(b.seen===a || a.road===b.road)return;
      b.seen=a;
      const det=a.dx*b.dz-a.dz*b.dx;
      if(!det)return;
      const x=b.x-a.x,z=b.z-a.z;
      const t=(x*b.dz-z*b.dx)/det,s=(x*a.dz-z*a.dx)/det;
      if(t>0 && t<1 && s>0 && s<1)junction(a.x+t*a.dx,a.z+t*a.dz);
    });
    crossings.add(a,a.left,a.top,a.right,a.bottom);
  }
  function segment(a,b,road){
    const [x,z]=a,dx=b[0]-x,dz=b[1]-z;
    const length=Math.hypot(dx,dz);
    if(!length)return;
    let lo=0,hi=1;
    for(const [u,d] of [[x,dx],[z,dz]]){
      if(!d){if(Math.abs(u)>half)return;continue;}
      lo=Math.max(lo,(-half*Math.sign(d)-u)/d);
      hi=Math.min(hi,(half*Math.sign(d)-u)/d);
    }
    if(hi<=lo)return;
    const clamp=u=>Math.max(-half,Math.min(half,u));
    const at=t=>node(clamp(x+t*dx),clamp(z+t*dz));
    const cuts=[{t:lo,n:lo===0?node(...a):at(lo)},{t:hi,n:hi===1?node(...b):at(hi)}];
    ends.visit(Math.min(x,b[0]),Math.min(z,b[1]),Math.max(x,b[0]),Math.max(z,b[1]),([u,v])=>{
      const t=((u-x)*dx+(v-z)*dz)/(length*length);
      if(t<=lo || t>=hi || (x+t*dx-u)**2+(z+t*dz-v)**2>tolerance2)return;
      cuts.push({t,n:node(u,v)});
    });
    cuts.sort((p,q)=>p.t-q.t);
    for(let i=1;i<cuts.length;i++){
      const p=cuts[i-1].n,q=cuts[i].n;
      if(p===q)continue;
      const path=explorerPath([[p.x,p.z],[q.x,q.z]]);
      // A few very narrow address connectors graze private walls. Never
      // offer a route the player cannot follow, even on an invisible tile.
      let clear=true;
      for(let m=0;m<path.length+.2;m+=.2){
        const s=path.at(m);
        if(!free(s.x,s.z,"walk")){clear=false;break;}
      }
      if(!clear)continue;
      const e={p,q,path,drive:road.width>=4,walkOnly:square(p.x,p.z)||square(q.x,q.z)};
      edges.add(e,Math.min(p.x,q.x),Math.min(p.z,q.z),Math.max(p.x,q.x),Math.max(p.z,q.z));
      p.links.push(e);
      q.links.push(e);
    }
  }
  for(const r of network){
    for(let i=1;i<r.points.length;i++)segment(r.points[i-1],r.points[i],r);
  }
  crossings.clear();
  ends.clear();
  nodes.clear();
  function allows(e,mode){
    return mode==="drive"?e.drive:mode==="walk"||!e.walkOnly;
  }
  let search=0;
  function nearest(x,z,mode){
    if(surface.water(x,z))return null;
    // Mode switches start on open ground. A lookup can also start on a
    // registered door inside its own clearance envelope.
    const outside=!occupied(x,z,.35);
    function reachable(p){
      for(let d=.25;d<p.distance;d+=.5){
        const f=d/p.distance;
        const u=x+(p.x-x)*f,v=z+(p.z-z)*f;
        if(surface.water(u,v) || (outside && occupied(u,v,.25)))return false;
      }
      return true;
    }
    // Visit each edge at most once, expanding until no unvisited cell
    // could contain a closer point. Long roads can span dozens of cells.
    const id=++search,ix=cell(Math.max(-half,Math.min(x,half))),iz=cell(Math.max(-half,Math.min(z,half)));
    let best;
    function scan(i,j){
      if(Math.abs(i)>limit || Math.abs(j)>limit)return;
      for(const e of edges.at(i,j)){
        if(e.seen===id || !allows(e,mode))continue;
        e.seen=id;
        const p=e.path.nearest(x,z);
        if((!best||p.distance<best.distance) && free(p.x,p.z,mode) && reachable(p))best={...p,e};
      }
    }
    scan(ix,iz);
    for(let r=1;r<=2*limit && (!best || best.distance>(r-1)*size);r++){
      for(let k=-r;k<r;k++){
        scan(ix+k,iz-r);
        scan(ix+r,iz+k);
        scan(ix-k,iz+r);
        scan(ix-r,iz-k);
      }
    }
    return best;
  }
  function snap(x,z,mode){
    const p=nearest(x,z,mode);
    return p && {x:p.x,z:p.z,yaw:p.yaw};
  }

  // Route between two projections. Seed both directions of the first edge
  // and stop at the nearer end of the last, including the remaining metres.
  function route(start,end,mode){
    const a=nearest(start.x,start.z,mode),b=nearest(end.x,end.z,mode);
    if(!a || !b || Math.hypot(a.x-b.x,a.z-b.z)<1e-6)return null;
    const cost=new Map(),prev=new Map(),open=new Set();
    function visit(n,d,parent){
      if(d>=(cost.get(n)??Infinity))return;
      cost.set(n,d);
      prev.set(n,parent);
      open.add(n);
    }
    visit(a.e.p,a.along,a);
    visit(a.e.q,a.e.path.length-a.along,a);
    if(a.e===b.e)visit(b,Math.abs(a.along-b.along),a);
    while(open.size){
      let n;
      for(const v of open)if(!n || cost.get(v)<cost.get(n))n=v;
      if(n===b){
        const points=[];
        for(let p=b;p;p=prev.get(p)){
          if(!points.length || p.x!==points.at(-1)[0] || p.z!==points.at(-1)[1])points.push([p.x,p.z]);
        }
        return explorerPath(points.reverse());
      }
      open.delete(n);
      const d=cost.get(n);
      if(n===b.e.p)visit(b,d+b.along,n);
      if(n===b.e.q)visit(b,d+b.e.path.length-b.along,n);
      for(const e of n.links){
        if(allows(e,mode))visit(n===e.p?e.q:e.p,d+e.path.length,n);
      }
    }
    return null;
  }

  // Salvet to Island Road over both bridges, returning from the island to
  // the eastern ring. The ride leaves the Orchard stop, as does the A3 walk.
  const walk=explorerPath(data.journeys.walk.points);
  const island={x:470,z:396},salvet={x:-230,z:400};
  const [x,z]=walk.points.at(-3);
  const ring={x,z};
  const paths={walk,drive:route(salvet,island,"drive"),crossing:route(island,ring,"drive"),
    ride:route(walk.at(0),island,"bike")};
  if(half>500){
    // Begin at the first in-bounds point of the registered inbound journey.
    const start=data.journeys.open.points.find(p=>inside(...p));
    if(start)paths.valley=route({x:start[0],z:start[1]},ring,"drive");
    const contact=data.buildings.find(b=>b.siteId==="HF-002")?.path?.at(-1);
    if(contact)paths.hospital=route(walk.at(0),{x:contact[0],z:contact[1]},"bike");
  }
  return {move,free,snap,route,sight,roads,obstacles,paths};
};
