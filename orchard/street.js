// The Atlas supplies routes. Surface finishes, utilities and garden walls
// are illustrative. +Y is up. Bands and kerbs use metres from the centreline.
globalThis.orchardStreet=function(T,kit,data,s){
  const group=new T.Group(),details=new T.Group(),random=kit.random(38118);
  const {ground,blocks}=s,{box}=kit;
  const asphalt=[],earth=[],paths=[],lines=[],wear=[];
  const sides=[-1,1];
  function band(points,half,walk,finish,kind){
    const path=explorerPath(points);
    lines.push({path,half,walk,kind});
    for(let i=1;i<points.length;i++){
      const a=points[i-1],b=points[i];
      const length=Math.hypot(b[0]-a[0],b[1]-a[1]);
      if(length<.001)continue;
      const dx=(b[0]-a[0])/length,dz=(b[1]-a[1])/length;
      const point=(m,v)=>[a[0]+m*dx-v*dz,a[1]+m*dz+v*dx];
      const top=(m,v,h)=>{const [x,z]=point(m,v);return [x,ground(x,z)+h,z]};
      const seg={point,top,length,half,walk,kind,yaw:-Math.atan2(dz,dx)};
      const step=Math.ceil(length/1.5);
      const h=finish===earth?-.029:finish===paths?-.012:0;
      for(let j=0;j<step;j++){
        const m=j*length/step-(j?0:.14),n=(j+1)*length/step+(j===step-1?.14:0);
        const w=half+(finish===paths?.07:0);
        const p=top(m,-w,h),q=top(n,-w,h),u=top(m,w,h),v=top(n,w,h);
        finish.push(...p,...u,...q,...q,...u,...v);
        if(finish===asphalt)wear.push(-w,m,w,m,-w,n,-w,n,w,m,w,n);
      }
      if(walk)kerbs.push(seg);
    }
  }
  const kerbs=[];
  band(s.school,3,1.52,asphalt,"school");
  band(s.market,3,1.52,asphalt,"market");
  const forecourt=[[-473,-165.224],[-444,-163.3],[-424,-161.973]];
  band(forecourt,2.2,2.15,asphalt,"apron");
  band([[-479.5,-166.75],[-472.87,-165.95]],1.35,0,earth,"path");
  // The spur beside Kite Way and the Orchard approach are distinct.
  for(const r of data.roads){
    if(r.name==="HH-0000007")band(r.points,2.33,0,asphalt,"spur");
    if(r.class!=="trail" || !r.points.some(([x,z])=>Math.abs(x+447)<94 && Math.abs(z+155)<102))continue;
    const foot=r.kind==="path";
    band(r.points,foot?.65:r.width*.43,0,foot?paths:earth,"path");
  }
  for(const b of [s.four,s.six,s.jade])band(b.path.slice(0,2),.61,0,paths,"path");
  function curbside(seg,m,side){
    const [x,z]=seg.point(m,side*(seg.half+.49));
    if(seg.kind==="apron" && (x> -428 || x< -465.5))return false;
    return !lines.some(l=>l.kind!==seg.kind && l.kind!=="path" &&
      l.path.nearest(x,z).distance<l.half+.8);
  }
  function slab(seg,m,v,y,w,h,d,c){
    const [x,z]=seg.point(m,v);
    const o=box(details,c,x,ground(x,z)+y,z,w,h,d);
    o.rotation.y=seg.yaw;
    return o;
  }
  function kerb(seg,side){
    const n=Math.ceil(seg.length/.89);
    const step=seg.length/n;
    const apron=seg.kind==="apron";
    for(let i=0;i<n;i++){
      const m=(i+.5)*step;
      if(!curbside(seg,m,side))continue;
      const [x,z]=seg.point(m,side*seg.half);
      if(Math.abs(x+445)>100||Math.abs(z+162)>114)continue;
      const open=apron && side<0 && x> -455 && x< -431 && Math.abs(x+438)>1.3;
      const width=apron?Math.max(.9,side<0?z+168.06:-159.04-z):seg.walk;
      const muted=()=>["#948e7d","#8c8677","#a19383","#ada797","#968f81","#a79c8a"][Math.floor(random()*6)];
      const gap=open?.41:0;
      const h=.109+random()*.006;
      slab(seg,m,side*(seg.half+.085),.042,step-.012,.139,.166,muted());
      if(open){
        slab(seg,m,side*(seg.half+.37),-.012,step+.009,.05,.43,"#293935");
        slab(seg,m,side*(seg.half+.585),.035,step-.01,.154,.133,"#656451");
        if(i%5===1)for(let k=-3;k<=3;k++)slab(seg,m+k*.058,side*(seg.half+.37),.1,.029,.024,.44,"#403e36");
      }
      const start=.17+gap+(open?.07:0),count=apron?3:2;
      for(let k=0;k<count;k++){
        const w=(width-start)/count;
        slab(seg,m,side*(seg.half+start+(k+.5)*w),h-.075,step-.009,.15,w-.008,muted());
      }
    }
  }
  for(const seg of kerbs)for(const side of sides)kerb(seg,side);
  function floor(x,z){
    if(x> -464.52 && x< -439.32 && z<= -168.03 && z>=-168.43-(x+464.52)*.058)return ground(x,z)+.11;
    let h=0;
    for(const l of lines){
      if(!l.walk)continue;
      const {distance}=l.path.nearest(x,z);
      if(distance<l.half)return ground(x,z);
      if(l.kind==="apron"){
        if(x> -428||x< -465.5||z> -159||z< -168.15)continue;
        if(distance<l.half+3.15)h=.11;
      }else if(distance<l.half+l.walk)h=.11;
    }
    return ground(x,z)+h;
  }
  const platform=new T.PlaneGeometry(590,590,224,224).rotateX(-Math.PI/2).translate(-447,0,-154);
  const pos=platform.attributes.position;
  for(let i=0;i<pos.count;i++)pos.setY(i,ground(pos.getX(i),pos.getZ(i))-.057);
  platform.computeVertexNormals();
  function surface(points,color,role){
    const g=points.isBufferGeometry?points:new T.BufferGeometry();
    if(!points.isBufferGeometry)g.setAttribute("position",new T.Float32BufferAttribute(points,3));
    if(points===asphalt)g.setAttribute("uv",new T.Float32BufferAttribute(wear,2));
    g.computeVertexNormals();
    const o=kit.mesh(group,new T.MeshStandardMaterial({color,roughness:.93,side:T.DoubleSide}),g);
    o.castShadow=false;
    o.name=role;
  }
  surface(platform,"#899053","soil");
  surface(earth,"#ad8b61","earth");
  surface(paths,"#bf9f77","path");
  surface(asphalt,"#74716e","asphalt");
  const reserved=data.buildings.flatMap(b=>b.addresses.filter(a=>a.path?.length>1).map(a=>explorerPath(a.path)));
  function free(x,z,r=.25){
    if(!s.clear(x,z,r) || s.route.nearest(x,z).distance<r+1.25)return false;
    if(!lines.every(l=>l.path.nearest(x,z).distance>r+l.half+l.walk))return false;
    return reserved.every(p=>p.nearest(x,z).distance>r+.6);
  }
  // Grass tufts run alongside footpaths with a second, coarser scatter in yards.
  const blades=[],colours=[],leaf=new T.Color();
  const grass=kit.random(682664);
  function tuft(x,z,scale){
    const base=ground(x,z)-.059;
    const hue=grass()*.054+.183;
    const light=.18+grass()*.12;
    for(let i=0;i<6;i++){
      const a=grass()*6.28,dx=Math.sin(a),dz=Math.cos(a),r=grass()*scale*.41;
      const u=x+dx*r,v=z+dz*r,h=scale*(.43+.75*grass()),w=.013+scale*.063;
      const bend=h*(.27+grass()*.86);
      blades.push(u-dz*w,base,v+dx*w,u+dz*w,base,v-dx*w,u+dx*bend,base+h,v+dz*bend);
      leaf.setHSL(hue,.33,.063);
      colours.push(leaf.r,leaf.g,leaf.b,leaf.r,leaf.g,leaf.b);
      leaf.setHSL(hue,.42,light+grass()*.083);
      colours.push(leaf.r,leaf.g,leaf.b);
    }
  }
  for(const l of lines){
    for(let m=.4;m<l.path.length;m+=.13+grass()*.29){
      const p=l.path.at(m);
      if(Math.abs(p.x+450)>72 || Math.abs(p.z+160)>72)continue;
      for(const side of sides){
        const edge=l.walk?l.half+l.walk+.2:l.half+.06;
        const d=(edge+grass()*.57)*side;
        const x=p.x+Math.cos(p.yaw)*d,z=p.z+Math.sin(p.yaw)*d;
        if(!free(x,z,.035))continue;
        tuft(x,z,.1+grass()*.17);
      }
    }
  }
  for(let i=0;i<2000;i++){
    const x=-502+grass()*98,z=-197+grass()*88;
    if(free(x,z,.23))tuft(x,z,.1+grass()*.24);
  }
  const verge=new T.BufferGeometry();
  verge.setAttribute("position",new T.Float32BufferAttribute(blades,3));
  verge.setAttribute("color",new T.Float32BufferAttribute(colours,3));
  verge.computeVertexNormals();
  const cover=kit.mesh(group,new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide}),verge);
  cover.name="verge";cover.castShadow=false;
  group.add(kit.finish(details));
  return {group,blocks,lines,free,floor};
};
