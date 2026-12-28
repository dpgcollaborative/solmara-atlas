// The scene owns these pedestrians. Their routes stop at the edge of the
// rendered paving and never become obstacles or links in the street graph.
globalThis.worldNeighbours=function({T,kit,plan,surface,nav,travel,scene}){
  const {min,max,sin,cos,hypot,abs,atan2,PI,floor}=Math;
  const group=new T.Group(),routes=[],stats={walks:0,pairs:0,visible:0};
  group.name="Neighbours";
  scene.add(group);

  // The regional renderer partitions the triangle indices but shares the
  // complete vertex buffer. Read each four-vertex slab only once.
  const paving=surface.group.children.find(m=>m.name==="Paving"||m.name.startsWith("Paving "));
  if(!paving)return {group,routes,stats,update(){}};
  const pos=paving.geometry.attributes.position;
  const cell=(x,z,size)=>floor(x/size)*10000+floor(z/size);
  const blocks=new Map();
  function reserve(x,z,r){
    for(let i=x-r;i<=x+r+10;i+=10)for(let j=z-r;j<=z+r+10;j+=10){
      const k=cell(i,j,10);
      if(!blocks.has(k))blocks.set(k,[]);
      blocks.get(k).push({x,z,r});
    }
  }
  // Leave the maximum illustrated entry flight and its landing clear.
  for(const d of plan.doors)reserve(d.x,d.z,6.6);
  for(const p of nav.obstacles)reserve(p.x,p.z,p.radius+.68);
  function clear(x,z){
    return hypot(x+450,z+164)>134&&hypot(x,z)>115&&surface.sampleBank(x,z)>25&&
      !blocks.get(cell(x,z,10))?.some(p=>(p.x-x)**2+(p.z-z)**2<p.r*p.r)&&nav.free(x,z,"walk");
  }
  const ends=new Map(),chains=[];
  const point=i=>[pos.getX(i),pos.getZ(i)];
  for(let i=0;i<pos.count;i+=4){
    const [x,z]=point(i),[u,v]=point(i+1),[a,b]=point(i+2),[c,d]=point(i+3);
    const length=hypot(a-x,b-z),dx=(a-x)/length,dz=(b-z)/length;
    // Leave the cut at a bend empty. The others are straight 1.7 m slabs.
    if(length<.7||abs((u-x)*dx+(v-z)*dz)>.002||hypot(c-u-a+x,d-v-b+z)>.002)continue;
    const px=(x+u)/2,pz=(z+v)/2;
    const h=pos.getY(i),j=pos.getY(i+1),k=pos.getY(i+2),l=pos.getY(i+3);
    if(max(abs(h-k),abs(j-l))>length*.09||max(abs(h-j),abs(k-l))>.13)continue;
    if(!clear(px,pz)||!clear(px+dx*length/2,pz+dz*length/2)||!clear(px+a-x,pz+b-z))continue;
    // Matching both endpoints distinguishes the two sides at a junction.
    const key=x+"/"+z+"/"+u+"/"+v;
    let run=ends.get(key);
    if(!run||run.length+length>38||abs(run.dx-dx)+abs(run.dz-dz)>.002){
      run={px,pz,dx,dz,length:0,slabs:[],side:Math.sign((v-z)*dx-(u-x)*dz)};
      chains.push(run);
    }
    run.slabs.push({h,j,k,l,length,start:run.length});
    run.length+=length;
    ends.set(a+"/"+b+"/"+c+"/"+d,run);
  }
  blocks.clear();
  const roads=nav.roads.filter(r=>r.width>3&&["alignment","street"].includes(r.kind));
  const random=kit.random(5621),grid=new Map();
  const shadowMat=new T.MeshBasicMaterial({transparent:true,opacity:.26,color:0x37291b,depthWrite:false});
  const ellipse=new T.CircleGeometry(.33,12).rotateX(-PI/2);
  function person(seed,walk){
    const actor=MarindiPerson(kit,{seed,walk}),model=actor.group;
    const shade=new T.Mesh(ellipse,shadowMat);
    shade.name="Contact shadow";
    shade.position.y=.006;
    model.add(shade);
    model.name=walk?"Strolling":"Conversation";
    model.traverse(o=>{if(o.isMesh)o.castShadow=false});
    model.visible=false;
    group.add(model);
    return {actor,model,shade};
  }
  // Assign a small wardrobe once. A model cannot be used by two routes
  // within the same view, so moving the camera never swaps a walker's face.
  const walkers=Array.from({length:10},(_,i)=>({actors:[person(101+i,true)],runs:[]}));
  const pairs=Array.from({length:4},(_,i)=>({actors:[person(126+i*2),person(127+i*2)],runs:[]}));
  for(const r of chains){
    if(r.length<9.5)continue;
    const x=r.px+r.dx*r.length/2,z=r.pz+r.dz*r.length/2;
    const street=roads.find(road=>{
      const p=road.path.nearest(x,z);
      return abs(p.distance-road.width/2-.81)<.02&&abs(sin(p.yaw)*r.dx-cos(p.yaw)*r.dz)>.999;
    });
    if(!street)continue;
    const name=street.name;
    // The market, school, river and two outer roads already have walkers.
    if(name==="Market Square"||name==="Market Street"&&x< -255||
        name==="Marindi Primary approach"&&x< -310||name==="River Road"&&x>0&&x<180||
        name==="Island Road"&&x>550||name==="Hospital Road"&&x>250&&x<740)continue;
    if(routes.some(o=>hypot(x-o.x,z-o.z)<(r.length+o.length)/2+4))continue;
    const chat=random()<.23&&!surface.onPath(x,z,1.3);
    const pool=chat?pairs:walkers,start=floor(random()*pool.length);
    let slot;
    for(let i=0;i<pool.length;i++){
      const candidate=pool[(start+i)%pool.length];
      if(!candidate.runs.some(o=>hypot(x-o.x,z-o.z)<165)){slot=candidate;break}
    }
    if(!slot)continue;
    Object.assign(r,{x,z,name,chat,actors:slot.actors,pace:.94+random()*.35,phase:random()*2*r.length});
    slot.runs.push(r);
    routes.push(r);
    if(chat)stats.pairs++;else stats.walks++;
    const key=cell(x,z,96);
    if(!grid.has(key))grid.set(key,[]);
    grid.get(key).push(r);
  }

  // Stand just off the pavement, looking along a residential street. Keep
  // both faces in view even after a jump in the simulation clock.
  const active=roads.filter(r=>["Hospital Road","Island Road","River Road","Market Street",
    "Marindi Primary approach"].includes(r.name));
  let score=-Infinity;
  for(const r of routes){
    if(!r.chat)continue;
    for(const dir of [-1,1]){
      const x=r.x-r.dx*dir*4.2+r.dz*r.side*3.4,z=r.z-r.dz*dir*4.2-r.dx*r.side*3.4;
      if(!nav.free(x,z,"walk")||!nav.sight(x,z,r.x,r.z)||
          active.some(o=>o.path.nearest(x,z).distance<o.width/2+1.1))continue;
      const houses=plan.doors.filter(d=>d.building.kind==="housing"&&hypot(d.x-r.x,d.z-r.z)<28);
      const value=houses.length+4*(r.dx*dir-r.dz*dir)-hypot(x,z)/420;
      if(value<=score)continue;
      const yaw=atan2(r.x-x,z-r.z);
      travel.stops.neighbours={title:r.name,x,z,yaw,pitch:.014,fov:55,height:1.55,speed:0,mode:"walk"};
      score=value;
    }
  }

  const up=new T.Vector3(0,1,0),normal=new T.Vector3();
  function move(r,item,s,offset,yaw,t,p){
    const {actor,model,shade}=item;
    const x=r.px+r.dx*s-r.dz*offset,z=r.pz+r.dz*s+r.dx*offset;
    if((p.mode!=="fly"&&hypot(x-p.x,z-p.z)<1.02)||!nav.free(x,z,"walk"))return;
    // Sample the exact two triangles of this slab, including the crossfall.
    const a=r.slabs.find(v=>s<=v.start+v.length);
    const u=(s-a.start)/a.length,v=.5+r.side*offset/1.7;
    const first=u+v<=1;
    const along=first?a.k-a.h:a.l-a.j,across=first?a.j-a.h:a.l-a.k;
    const y=first?a.h+u*along+v*across:a.l+(u-1)*along+(v-1)*across;
    model.position.set(x,y+.002,z);
    model.rotation.y=yaw;
    const g=along/a.length,q=across*r.side/1.7;
    normal.set(-g*r.dx+q*r.dz,1,-g*r.dz-q*r.dx).applyAxisAngle(up,-yaw);
    shade.quaternion.setFromUnitVectors(up,normal.multiply(model.scale).normalize());
    model.visible=true;
    actor.update(t);
    stats.visible++;
  }
  function update(p,t,wet){
    for(const m of group.children)m.visible=false;
    stats.visible=0;
    if(p.height>65)return;
    const limit=wet?49:62,near=[];
    for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++){
      for(const r of grid.get(cell(p.x,p.z,96)+i*10000+j)||[]){
        const d=hypot(p.x-r.x,p.z-r.z);
        if(d<limit+r.length/2)near.push({r,d});
      }
    }
    near.sort((a,b)=>a.d-b.d);
    for(const {r} of near){
      if(stats.visible+r.actors.length>5)continue;
      const yaw=atan2(r.dx,r.dz);
      if(r.chat){
        for(let i=0;i<2;i++)move(r,r.actors[i],r.length/2+(i? .71:-.71),.12*r.side,
          yaw+(i?PI:0)+(i?-.19:.19)*r.side,t+r.phase,p);
      }else{
        // Ease round a semicircle at either end without leaving the slab.
        const length=r.length-2,lap=length+.47*PI;
        const d=(r.phase+t*r.pace)%(2*lap),leg=d%lap,dir=d<lap?1:-1;
        const angle=max(0,leg-length)/.47;
        const s=1+(dir>0?min(leg,length):max(length-leg,0))+dir*.23*sin(angle);
        move(r,r.actors[0],s,dir*.23*cos(angle),yaw+(dir<0?PI:0)+angle,t*r.pace,p);
      }
    }
  }
  return {stats,routes,group,update};
};
