// Illustrated entries in local metres. The registry still owns doors, gates
// and approaches. This layer has no collision surfaces or route graph edges.
globalThis.worldThresholds=function(T,kit,plan,surface,nav,entrances){
  const {data}=plan,{ground}=surface,{min,max,hypot,abs,ceil,floor}=Math;
  const group=new T.Group(),blocks=new Map(),lots=new Map(),width=.68;
  const handled=entrances.thresholds=new Set();
  const stats={flights:0,turns:0,omitted:0,conflicts:{}};
  const cell=(x,z)=>floor(x/20)*10000+floor(z/20);
  function reserve(a,b,r,kind,owner){
    const s={a,b,r,kind,owner};
    const left=min(a[0],b[0])-r,top=min(a[1],b[1])-r;
    for(let x=left;x<=max(a[0],b[0])+r+20;x+=20)for(let z=top;z<=max(a[1],b[1])+r+20;z+=20){
      const k=cell(x,z);
      if(!blocks.has(k))blocks.set(k,[]);
      blocks.get(k).push(s);
    }
    return s;
  }
  function line(points,r,kind,owner){
    for(let i=1;i<points.length;i++)reserve(points[i-1],points[i],r,kind,owner);
  }
  // The register is on a centimetre grid. Index both directions of a
  // shared path just once. Even its first owner must leave it clear.
  const walks=new Map();
  const vertex=([x,z])=>Math.round(x*100)*1000000+Math.round(z*100);
  stats.walkSegments=0;
  for(const b of data.buildings){
    b.ring.forEach((p,i)=>reserve(p,b.ring[(i+1)%b.ring.length],.05,"roof",b));
    for(const d of b.addresses)if(d.path?.length){
      let a=vertex(d.path[0]);
      for(let i=1;i<d.path.length;i++){
        const c=vertex(d.path[i]),lo=min(a,c),hi=max(a,c);
        let links=walks.get(lo);
        if(!links)walks.set(lo,links=new Map());
        const found=links.get(hi);
        if(found){
          if(found.owner!==d)found.owner=null;
        }else{
          links.set(hi,reserve(d.path[i-1],d.path[i],.56,"walk",d));
          stats.walkSegments++;
        }
        a=c;
      }
    }
  }
  walks.clear();
  for(const r of data.roads)line(r.points,r.width/2+(r.width>3?1.66:.12),"street");
  for(const p of nav.obstacles)reserve([p.x,p.z],[p.x,p.z],p.radius,"obstacle");
  for(const m of plan.mounts)reserve([m.x,m.z],[m.x,m.z],2.55,"veranda");

  // The door sits behind the eaves. Resolve its wall from the registered
  // point with the facade's corner tie-break, then project the actual jamb
  // centre out to the porch edge. Never start a stair inside the house.
  function porch(b,e){
    let best=Infinity,front;
    b.ring.forEach(([x,z],i)=>{
      const [u,v]=b.ring[(i+1)%b.ring.length],w=hypot(u-x,v-z);
      if(!w)return;
      const dx=(z-v)/w,dz=(u-x)/w;
      const along=(e.x-x)*dz-(e.z-z)*dx;
      const score=hypot((e.x-x)*dx+(e.z-z)*dz,max(0,-along,along-w))+(w<2.25?2:0)-w*.0001;
      if(score>=best)return;
      const s=(e.doorX-x)*dz-(e.doorZ-z)*dx;
      front={x:x+s*dz,z:z-s*dx,dx,dz,edge:b.ring[i]};
      best=score;
    });
    return front;
  }

  // Clip a clearance segment against both axes of an oriented rectangle.
  // This includes narrow paths that could pass between discrete tread samples.
  function conflict(p,length,half,b,edge,legacy=false){
    const {x,z,dx,dz}=p,u=x+length*dx,v=z+length*dz;
    const pad=half+.04;
    for(let i=min(x,u)-pad;i<=max(x,u)+pad+20;i+=20)for(let j=min(z,v)-pad;j<=max(z,v)+pad+20;j+=20){
      for(const s of blocks.get(cell(i,j))||[]){
        if(s.owner===b.addresses[0] || (s.owner===b && (legacy || s.a===edge)))continue;
        const a=s.a[0]-x,c=s.a[1]-z,f=s.b[0]-s.a[0],g=s.b[1]-s.a[1],r=s.r+.028;
        let lo=0,hi=1;
        const start=a*dx+c*dz,step=f*dx+g*dz;
        if(abs(step)<1e-8){
          if(start< -r || start>length+r)continue;
        }else{
          const l=(-r-start)/step,h=(length+r-start)/step;
          lo=max(0,min(l,h));hi=min(1,max(l,h));
          if(lo>hi)continue;
        }
        const side=a*dz-c*dx,slope=f*dz-g*dx;
        const left=side+lo*slope,right=side+hi*slope;
        if(min(left,right)<=half+r && max(left,right)>=-half-r)return s.kind;
      }
    }
    return null;
  }
  const point=({x,z,dx,dz},s,side=0)=>[x+dx*s+dz*side,z+dz*s-dx*side];
  function flight(b,front,y,turn,compact){
    const depth=turn?1.42:compact?.47:.76;
    if(conflict(front,depth,width,b,front.edge))return;
    const [x,z]=point(front,turn?depth/2:depth,turn*width);
    const run={x,z,dx:turn?turn*front.dz:front.dx,dz:turn?-turn*front.dx:front.dz};
    const tread=compact?.237:.284;
    // Solve against the toe elevation, not the height at the facade. Prefer
    // equal rises. Reject flights too tall for one short residential run.
    for(let n=2;n<=18;n++){
      const length=(n-1)*tread;
      const toe=point(run,length),rise=(y-ground(...toe))/n;
      if(rise>.202)continue;
      if(rise<.093 || surface.water(...toe) || conflict(run,length,width,b,front.edge))return;
      for(let j=0;j<n;j++){
        const s=j*tread;
        for(const lateral of [-width,width]){
          const p=point(run,s,lateral),level=ground(...p);
          if(level>y-j*rise+.045 || surface.water(...p))return;
        }
      }
      return {front,depth,run,y,n,tread,rise,length,timber:b.base==="piers" || b.wall==="timber"};
    }
  }
  function hold(p,length){
    const a=point(p,0,-width),b=point(p,0,width),c=point(p,length,width),d=point(p,length,-width);
    line([a,b,c,d,a],.045,"stairs");
  }
  for(const b of data.buildings){
    const e=entrances.get(b.id);
    if(!e || b.siteId || b.protected || !b.addresses.length || b.entranceGenerated ||
        (abs(e.x)<53 && e.z> -56 && e.z<80) || hypot(e.x+450,e.z+164)<120)continue;
    const front=porch(b,e);
    if(!front)continue;
    const delta=e.y-ground(front.x,front.z);
    const original=(ceil(delta/.184)-1)*.239;
    if(original<=0)continue;
    const clash=conflict(front,original,.807,b,front.edge,true);
    if(clash)stats.conflicts[clash]=(stats.conflicts[clash]||0)+1;
    if(!clash && delta<.42)continue;
    const gate=b.addresses[0].gate || b.addresses[0].path?.[1] || b.entrance;
    const a=gate[0]-front.x,c=gate[1]-front.z;
    const side=a*front.dz-c*front.dx,out=a*front.dx+c*front.dz;
    const turn=side<0?-1:1;
    const order=abs(side)>max(.8,out) ? [turn,0,-turn] : [0,turn,-turn];
    let design;
    for(const direction of order){
      design=flight(b,front,e.y,direction,false) || flight(b,front,e.y,direction,true);
      if(design)break;
    }
    if(!design){
      if(clash){handled.add(b.id);stats.omitted++;}
      continue;
    }
    handled.add(b.id);
    stats.flights++;
    if(design.depth>1)stats.turns++;
    hold(front,design.depth);hold(design.run,design.length);
    const i=floor(front.x/40),j=floor(front.z/40),k=i*10000+j;
    if(!lots.has(k))lots.set(k,{x:i*40+20,z:j*40+20,items:[]});
    lots.get(k).items.push(design);
  }
  blocks.clear();

  function build(items){
    const batch=new T.Group();
    for(const {front,depth,run,y,n,tread,rise,length,timber} of items){
      const cap=timber?0xbd8351:0xe1ceab,side=timber?0x765139:0x9f896a;
      const metal=0x38524d;
      function box(p,s,h,offset,w,height,d,color){
        const [x,z]=point(p,s,offset);
        kit.box(batch,color,x,h,z,w,height,d).rotation.y=Math.atan2(p.dx,p.dz);
      }
      function slab(p,s,d,top){
        const low=min(ground(...point(p,s,-width)),ground(...point(p,s,width)))-.23;
        if(!timber)box(p,s,(top+low-.06)/2,0,1.29,top-low-.06,d,side);
        box(p,s,top-.036,0,1.36,.072,d+.001,cap);
        box(p,s+d/2-.022,top-.011,0,1.359,.022,.038,timber?0x93603d:0xc2a275);
      }
      slab(front,depth/2,depth,y);
      for(let i=1;i<n;i++)slab(run,(i-.5)*tread,tread,y-i*rise);
      for(const sign of [-1,1]){
        const end=(s,h)=>{const [x,z]=point(run,s,sign*.616);return [x,h,z];};
        if(timber){
          const h=ground(...point(front,depth-.08,sign*.56))-.12;
          box(front,depth-.08,(y+h)/2,sign*.56,.109,y-h,.109,side);
          kit.beam(batch,side,end(-.06,y-.118),end(length,ground(...point(run,length))-.075),.091,.163);
        }
        if(n<4)continue;
        const top=s=>y-s/tread*rise+.79;
        const last=length-.09;
        for(let i=0,m=ceil(length/1.26);i<=m;i++){
          const s=.049+(last-.049)*i/m;
          box(run,s,top(s)-.5,.616*sign,.048,1.01,.048,metal);
        }
        kit.beam(batch,metal,end(0,top(0)-.36),end(length,top(length)-.36),.029);
        kit.beam(batch,0x714931,end(-.04,top(-.04)),end(length,top(length)),.072,.061);
      }
    }
    return kit.finish(batch).children[0];
  }
  function update(x,z,height){
    for(const lot of lots.values()){
      const distance=hypot(x-lot.x,z-lot.z,height);
      if(distance<99 && !lot.mesh){
        lot.mesh=build(lot.items);group.add(lot.mesh);
      }else if(distance>111 && lot.mesh){
        group.remove(lot.mesh);lot.mesh.geometry.dispose();lot.mesh=null;
      }
    }
  }
  function height(x,z){
    const base=ground(x,z);
    for(let i=floor((x-7)/40);i<=floor((x+7)/40);i++)for(let j=floor((z-7)/40);j<=floor((z+7)/40);j++){
      const lot=lots.get(i*10000+j);
      if(!lot)continue;
      for(const {front,depth,run,y,length,n,rise} of lot.items){
        for(const p of [front,run]){
          const a=x-p.x,b=z-p.z,s=a*p.dx+b*p.dz,side=abs(a*p.dz-b*p.dx);
          if(s<0 || side>width || s>(p===front?depth:length))continue;
          // A continuous grade prevents bobbing between individual treads.
          // The turning edge is an opening onto the stair, not a drop.
          const top=p===front?y:y-rise*n*s/length;
          const turn=p===front && depth>1 && a*run.dx+b*run.dz>0;
          return base+max(0,top-base)*(turn?1:min(1,(width-side)/.2));
        }
      }
    }
    return base;
  }
  return {group,update,height,stats};
};
