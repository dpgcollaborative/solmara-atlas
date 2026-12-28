// The national Atlas remains usable on its own between address editions.
globalThis.explorerDistrict=function(source){
  return {...source,buildings:source.buildings.concat(source.additionalBuildings||[]),
    roads:source.roads.concat(source.lanes||[])};
};

// Local east / south in metres. Bearings start at north and increase clockwise.
globalThis.explorerPath = function(points) {
  const edges=[];
  let length=0;
  for(let i=1;i<points.length;i++){
    const [x,z]=points[i-1],[a,b]=points[i];
    const d=Math.hypot(a-x,b-z);
    if(!d)continue;
    edges.push({x,z,dx:(a-x)/d,dz:(b-z)/d,start:length,length:d,yaw:Math.atan2(a-x,z-b)});
    length+=d;
  }
  if(!length)throw Error("A path needs a positive length");
  function along(e,t) {
    return {x:e.x+e.dx*t,z:e.z+e.dz*t,yaw:e.yaw};
  }
  function at(t) {
    const s=Math.max(0,Math.min(length,t));
    const e=edges.find(e=>e.start+e.length>=s)||edges.at(-1);
    return along(e,s-e.start);
  }
  function nearest(x,z) {
    let edge,distance=Infinity,offset;
    for(const e of edges){
      const t=Math.max(0,Math.min(e.length,(x-e.x)*e.dx+(z-e.z)*e.dz));
      const d=(x-e.x-t*e.dx)**2+(z-e.z-t*e.dz)**2;
      if(d<distance){distance=d;offset=t;edge=e;}
    }
    return {...along(edge,offset),along:edge.start+offset,distance:Math.sqrt(distance)};
  }
  return {length,points,at,nearest};
};

globalThis.explorerNavigation = function(data,surface,visible) {
  const limit=500;
  const bridge=data.bridges.find(b=>data.journeys.closed.closed.includes(b.id));
  const inside=(x,z)=>Math.max(Math.abs(x),Math.abs(z))<=limit;
  const inSquare=(x,z)=>Math.abs(x)<36 && z>-40 && z<64;
  const perimeter={name:"Market Square",width:10,points:[[-41,-45],[41,-45],[41,69],[-41,69],[-41,-45]]};
  const roads=[perimeter,...data.roads].filter(r=>r.width>=4).map(r=>({...r,path:explorerPath(r.points)}));
  const doors=[], cells=new Map();
  function index(x,z) {return Math.floor(x/20)+":"+Math.floor(z/20);}
  for(const b of data.buildings){
    for(const a of b.addresses){
      const [x,z]=a.entrance;
      if(inside(x,z))doors.push({x,z,id:a.addressId,siteId:a.siteId,title:a.name||a.label||a.address,
        address:a.address,building:b,register:a.label,doorId:a.doorId,gate:a.gate,path:a.path,
        search:[a.name,a.label,a.address,a.addressId,a.doorId,a.siteId].filter(Boolean).join(" ").toLowerCase()});
    }
    if(!visible(b))continue;
    const xs=b.ring.map(v=>v[0]),zs=b.ring.map(v=>v[1]);
    for(let x=Math.min(...xs)-1;x<=Math.max(...xs)+21;x+=20){
      for(let z=Math.min(...zs)-1;z<=Math.max(...zs)+21;z+=20){
        const id=index(x,z);
        if(!cells.has(id))cells.set(id,[]);
        cells.get(id).push(b);
      }
    }
  }
  function search(query){
    const q=query.toLowerCase().trim().replace(/\s+/g," ");
    const rank=d=>Math.min(...[d.address,d.title,d.register].filter(Boolean).map(s=>{
      const field=s.toLowerCase();
      return field===q?0:field.startsWith(q)?1:2;
    }));
    return doors.filter(d=>d.search.includes(q)).sort((a,b)=>rank(a)-rank(b)||a.search.localeCompare(b.search));
  }
  function pick(x,z,pad=0){
    if(Math.abs(x)<=13 && Math.abs(z)<=18)return doors.find(d=>d.siteId==="MK-001");
    for(const b of cells.get(index(x,z))||[]){
      const ring=b.ring;
      let hit=false;
      for(let i=0,j=ring.length-1;i<ring.length;j=i++){
        const [u,v]=ring[i],[a,c]=ring[j];
        if((v>z)!==(c>z) && x<(a-u)*(z-v)/(c-v)+u)hit=!hit;
        if(pad){
          const dx=a-u,dz=c-v;
          const t=Math.max(0,Math.min(1,((x-u)*dx+(z-v)*dz)/(dx*dx+dz*dz||1)));
          if((x-u-dx*t)**2+(z-v-dz*t)**2<pad*pad)return b;
        }
      }
      if(hit)return pad?b:doors.find(d=>d.building===b);
    }
  }
  function road(x,z) {
    let best;
    for(const r of roads){
      const near=r.path.nearest(x,z);
      if(r!==roads[0] && inSquare(near.x,near.z))continue;
      if(!best||near.distance<best.distance)best={...near,road:r};
    }
    return best;
  }
  function blocked(x,z) {
    return Math.hypot(x-bridge.x,z-bridge.z)<24;
  }
  function marketObstacle(x,z){
    const ax=Math.abs(x);
    
    const passage=x>0 && ((z>1.8 && z<11.4) || (z>22.2 && z<42));
    if(!passage && ax>23.6 && ax<35.8 && z>-29 && z<63)return true;
    if((ax>0.6 && ax<22 && z>-39 && z<-24.5)||(ax>5.8 && ax<27 && z>49.5 && z<64))return true;
    if(Math.abs(z)<18.3 && (ax>3.9 && ax<12.9 || z< -16.8 && ax<=4))return true;
    if(ax<2.15 && z< -8.35 && z> -11.9)return true;
    if(Math.abs(x-7.7)<2.6 && Math.abs(z-31)<2.65)return true;
    if(Math.abs(ax-17)<1.9 && [-18,-3,10,22,44].some(i=>Math.abs(i-z)<1.9))return true;
    if(Math.abs(ax-9.5)<1.9 && Math.abs(z-36)<1.9)return true;
    return [[-8.1,21.5],[-9.5,28],[10,20.8],[13,40],[19.9,14]]
      .some(([a,b])=>Math.abs(x-a)<1.1 && Math.abs(z-b)<1.5);
  }
  const obstacles=[];
  function can(x,z,mode,closed=false){
    if(!inside(x,z))return false;
    if(mode==="fly")return true;
    if((closed && blocked(x,z)) || surface.water(x,z))return false;
    if(inSquare(x,z))return mode==="walk" && !marketObstacle(x,z);
    if(pick(x,z,mode==="drive"?1.1:.4))return false;
    if(mode==="drive"){
      const near=road(x,z);
      return near.distance<=near.road.width/2-.55;
    }
    return !obstacles.some(p=>Math.abs(x-p.x)<1.2 && (x-p.x)**2+(z-p.z)**2<p.radius**2);
  }
  function arrival(door,facade) {
    const {x,z,building}=door;
    const mid=i=>building.ring.reduce((s,v)=>s+v[i],0)/building.ring.length;
    const normal=Math.atan2(x-mid(0),mid(1)-z);
    if(facade){
      for(const d of [5.4,4,3,2]){
        const yaw=facade.yaw,a=facade.x-d*Math.sin(yaw),b=facade.z+d*Math.cos(yaw);
        if(can(a,b,"walk"))return {x:a,z:b,yaw};
      }
    }
    for(const d of [6,4,2,8,10])for(const offset of [0,.38,-.38,.8,-.8,1.3,-1.3]){
      const yaw=normal+Math.PI+offset;
      const a=x-d*Math.sin(yaw),b=z+d*Math.cos(yaw);
      if(can(a,b,"walk"))return {x:a,z:b,yaw};
    }
    const p=road(x,z);
    return {x:p.x,z:p.z,yaw:Math.atan2(x-p.x,p.z-z)};
  }
  function tick(p,input,dt,closed=false) {
    const {forward=0,turn=0,side=0,fast=false,brake=false,rise=0}=input;
    const drive=p.mode==="drive",fly=p.mode==="fly";
    const speed=fly?Math.max(14,p.height*.56):fast?5.3:1.75;
    if(drive){
      const decel=dt*(brake?14:3.2);
      p.speed=brake||!forward?Math.sign(p.speed)*Math.max(0,Math.abs(p.speed)-decel):
        Math.min(fast?19:12,Math.max(-5,p.speed+forward*dt*(p.speed*forward<0?10:4.7)));
      if(Math.abs(p.speed)<.001)p.speed=0;
    }else p.speed=forward*speed;
    p.yaw+=dt*turn*(drive?Math.max(-1,Math.min(1,p.speed*.37))*1.13:1.82);
    if(fly)p.height=Math.max(18,Math.min(470,p.height+rise*dt*speed*1.25));
    const dx=Math.sin(p.yaw)*p.speed+(drive?0:Math.cos(p.yaw)*side*speed);
    const dz=-Math.cos(p.yaw)*p.speed+(drive?0:Math.sin(p.yaw)*side*speed);
    if(!dx&&!dz)return;
    const steps=Math.max(1,Math.ceil(dt*Math.hypot(dx,dz)/(fly?15:.38)));
    for(let i=0;i<steps;i++){
      const x=p.x+dx*dt/steps,z=p.z+dz*dt/steps;
      if(can(x,z,p.mode,closed)){p.x=x;p.z=z;}
      else if(drive){p.speed=0;break;}
      else if(can(x,p.z,p.mode,closed))p.x=x;
      else if(can(p.x,z,p.mode,closed))p.z=z;
    }
  }
  return {inside,doors,search,pick,can,road,roads,arrival,tick,obstacles,bridge,blocked,inSquare};
};
