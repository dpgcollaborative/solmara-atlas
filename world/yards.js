// Fixed, fully open dressing for a local model kit. No simulated household
// boundaries or gate state are added to the register.
globalThis.worldGatePose=function(id,variant,lod,scene){
  if(id!=="homes-fold-gate")return;
  const left=scene.getObjectByName("narrowLeaf"),right=scene.getObjectByName("wideLeaf");
  if(!left||!right)throw Error("Missing steel gate hinges in "+id+"/"+variant+"/"+lod);
  const latch=scene.getObjectByName("slideLatch"),bolt=scene.getObjectByName("footBolt");
  if(latch)latch.position.x=-.08;
  if(bolt)bolt.position.y=.086;
  left.rotation.y=Math.PI/2;
  right.rotation.y=-Math.PI/2;
  scene.updateMatrixWorld(true);
};

globalThis.worldYards=function({plan,surface,green,nav,travel,buildings,models={},place}){
  const wall="homes-render-wall-end",steel="homes-fold-gate",timber="homes-yard-wicket-open";
  const stats={yards:0,walls:0,wickets:0,gates:0};
  if(!models[wall])return {stats};
  const {min,max,abs,hypot,floor,ceil,atan2,PI}=Math;
  const {clear,ground,shadeGround,beds,plots}=green.planting;
  const entries=buildings.group.userData.entrances;
  const cells=new Map(),cell=(x,z)=>floor(x/12)*10000+floor(z/12);
  function reserve(x,z,r){
    for(let i=x-r-1;i<x+r+13;i+=12)for(let j=z-r-1;j<z+r+13;j+=12){
      const k=cell(i,j);
      if(!cells.has(k))cells.set(k,[]);
      cells.get(k).push({x,z,r});
    }
  }
  for(const p of nav.obstacles)reserve(p.x,p.z,p.radius+.46);
  for(const p of beds)reserve(p.x,p.z,p.radius);
  for(const p of plots())reserve(p.x,p.z,hypot(p.w,p.d)/2+4);
  for(const p of Object.values(travel.stops))reserve(p.x,p.z,17);
  for(const d of plan.doors){
    const e=entries.get(d.building.id);
    // Keep out of the landing and the full run of any downhill flight.
    reserve(d.x,d.z,e&&e.y-surface.ground(d.x,d.z)>.38?7:1.55);
  }
  // Posts flanking the entrance can fall inside the generic planting
  // exclusion. Allow only the narrower clearance to this one walk.
  const walks=new Map();
  for(const d of plan.doors)if(d.gate&&hypot(d.gate[0]-d.x,d.gate[1]-d.z)>3.65)walks.set(cell(...d.gate),[]);
  function index(path,r){
    for(let i=1;i<path.length;i++){
      const [x,z]=path[i-1],[u,v]=path[i],pad=r+3;
      for(let a=min(x,u)-pad;a<max(x,u)+pad+12;a+=12)for(let b=min(z,v)-pad;b<max(z,v)+pad+12;b+=12){
        walks.get(cell(a,b))?.push({x,z,dx:u-x,dz:v-z,path,r});
      }
    }
  }
  for(const road of plan.data.roads)index(road.points,road.width/2+(road.width>3?1.66:.2));
  for(const b of plan.data.buildings)for(const d of b.addresses)if(d.path)index(d.path,.82);
  function openingClear(p,door){
    for(const {x,z,dx,dz,path,r} of walks.get(cell(...door.gate))){
      const t=max(0,min(1,((p.x-x)*dx+(p.z-z)*dz)/(dx*dx+dz*dz||1)));
      const margin=path===door.path ? .32 : r;
      if(hypot(p.x-x-dx*t,p.z-z-dz*t)<p.radius+margin)return false;
    }
    return true;
  }
  const styles=models[wall].variants;
  let best=-Infinity;
  for(const d of plan.doors){
    const b=d.building;
    if(b.kind!=="housing"||b.protected||!d.gate||!d.path||!entries.has(b.id)||
        b.base!=="slab"||max(abs(d.x),abs(d.z))>plan.half-12||
        hypot(d.x,d.z)<115||hypot(d.x+450,d.z+164)<160||surface.sampleBank(d.x,d.z)<35)continue;
    const dx=d.gate[0]-d.x,dz=d.gate[1]-d.z,len=hypot(dx,dz);
    if(len<2.45)continue;
    const nx=dx/len,nz=dz/len,yaw=atan2(nx,nz);
    const seed=abs(Math.round(d.x*137+d.z*547));
    const at=(u,v)=>[d.x+u*nz+v*nx,d.z-u*nx+v*nz];
    const variant=seed%styles.length;
    const {min:lo,max:hi}=styles[variant];
    const width=hi[0]-lo[0],depth=hi[2]-lo[2];
    const options={variant,near:23,aerial:55,far:128,tint:[0xffead0,0xfffcf4,0xe1eee0][(seed>>>3)%3]};
    const gaps=[];
    if(len>3.85&&models[steel]?.variants?.[0]?.min[2]< -1.6)gaps.push([steel,1.83]);
    if(len>3.65&&models[timber]?.variants?.[0]?.min[2]< -1.28)gaps.push([timber,.72]);
    gaps.push([null,1.57+.12*(seed%4)]);
    for(const [gate,gap] of gaps){
      const line=len-(gate ? .46 : .2);
      const points=[];
      function span(a,c,l,r,radius){
        const n=ceil(hypot(a-c,l-r)/.32);
        for(let i=0;i<=n;i++){
          const u=a+(c-a)*i/n,v=l+(r-l)*i/n,[x,z]=at(u,line+v);
          if(cells.get(cell(x,z))?.some(p=>hypot(x-p.x,z-p.z)<p.r+radius))return false;
          const p={x,z,radius};
          if(!clear(x,z,radius)&&(!gate||abs(u)>=1.55||!nav.free(x,z,"walk")||!openingClear(p,d)))return false;
          points.push(p);
        }
        return true;
      }
      const radius=depth/2+.19;
      if(!span(gap,gap+width,0,0,radius)||!span(-gap,-gap-width,0,0,radius))continue;
      if(gate===timber&&(!span(-.625,-.66,0,-1.34,.24)||!span(.625,.625,-.04,.04,.24)))continue;
      if(gate===steel&&(!span(-1.64,-1.45,0,-1.15,.33)||!span(1.64,1.45,0,-1.74,.33)))continue;
      const [x,z]=at(0,line);
      let low=ground(x,z),high=low;
      for(const q of points)for(const side of [-.2,.2]){
        const h=ground(q.x+nx*side,q.z+nz*side);
        low=min(low,h);high=max(high,h);
      }
      if(high-low>(gate ? .044 : .095))continue;
      const y=low-.012;
      for(const side of [-1,1]){
        const [u,v]=at(side*(gap+width/2),line);
        const turn=gate?side<0:side>0;
        place(wall,u,y-lo[1],v,yaw+(turn?PI:0),1,1,1,options);
        stats.walls++;
      }
      if(gate){
        const variant=gate===steel&&models[steel].variants[2]&&seed%2?2:0;
        place(gate,x,y,z,yaw,1,1,1,{variant,near:20,aerial:39,far:65});
        if(gate===timber)stats.wickets++;else stats.gates++;
      }
      for(const q of points){
        nav.obstacles.push(q);
        shadeGround(q.x,q.z,.65,.31);
      }
      stats.yards++;
      reserve(x,z,17);
      const score=(gate?6:0)+Math.cos(yaw+.85)*3+(b.detail==="veranda"?1:0)+min(len,5)*.24;
      if(score>best){
        for(const side of [-1,1]){
          const [a,c]=at(side*2.45,line+7.6);
          if(!nav.free(a,c,"walk")||!nav.sight(a,c,x,z))continue;
          travel.stops.yard={title:d.title,x:a,z:c,mode:"walk",height:1.59,speed:0,
            fov:55,pitch:.055,yaw:atan2(d.x-a,c-d.z)};
          best=score;
          break;
        }
      }
      break;
    }
  }
  return {stats};
};
