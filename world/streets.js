// Choose the fittings before the verge batches are built. Without a long
// outreach keep the complete local fixture including its bracket and lens.
globalThis.worldStreetLighting=function(models,ground){
  if(!models?.["land-lamp"]?.variants?.[1])return;
  // The through pole faces the road on -X. Both wire eyes are 165 mm
  // forward of its centre, at +/- 800 mm across the arm.
  function wireEye(p,side){
    const c=Math.cos(p.yaw),s=Math.sin(p.yaw);
    return [p.x+side*.8*c-.165*s,p.z-side*.8*s-.165*c];
  }
  return {ground,reach:2.2,far:485,wireEye:models["land-power-pole"]?wireEye:null};
};

// The road, paving, dropped kerbs and paint stay with the surveyed network.
// This optional kit shares the scene's planting exclusions and utility rows.
globalThis.worldStreets=function({kit,plan,surface,nav,travel,green,verge,place,models={}}){
  const stats={trees:0,lamps:0,poles:0};
  const {sin,cos,hypot,abs,max,floor,PI}=Math;
  if(verge.lighting){
    // Keep the 6.45 m light centre and 8.23 m wire datum of the original
    // row. The arm origin is below the lens. The pole origin is underground.
    const sy=8.23/(8.95-1.35);
    const {far}=verge.lighting;
    for(const {x,y,z,yaw,live} of verge.posts){
      if(live && verge.lighting.wireEye){
        place("land-power-pole",x,y-1.35*sy,z,yaw+PI,1,sy,1,{near:32,aerial:115,far});
        stats.poles++;
      }
      place("land-lamp",x,y+6.45-.655,z,yaw+PI/2,1,1,1,{variant:1,near:31,aerial:95,far});
      stats.lamps++;
    }
  }
  const shade="land-street-shade";
  if(!models[shade])return {stats};
  const {clear,shadeGround,ground}=green.planting;
  const random=kit.random(64930),cells=new Map();
  const key=(x,z)=>floor(x/12)*10000+floor(z/12);
  function reserve(x,z,r){
    for(let i=x-r;i<=x+r+12;i+=12)for(let j=z-r;j<=z+r+12;j+=12){
      const k=key(i,j);
      if(!cells.has(k))cells.set(k,[]);
      cells.get(k).push({x,z,r});
    }
  }
  for(const p of nav.obstacles)reserve(p.x,p.z,max(4.5,p.radius*7+1));
  // Leave the entire cable corridor open, including the space between poles.
  for(const {a,b,d} of verge.spans){
    for(let t=0;t<d;t+=2)reserve(a.x+(b.x-a.x)*t/d,a.z+(b.z-a.z)*t/d,5);
  }
  for(const road of nav.roads){
    const {name,path,width,kind}=road;
    if(!name || name==="Market Square" || width<4 || !["alignment","street"].includes(kind))continue;
    const count=Math.round(path.length/13);
    for(const side of [-1,1])for(let i=0;i<count;i++){
      const along=path.length*(i+.5)/count;
      for(const delta of [0,-2,2,-4,4]){
        const t=along+delta;
        if(t<6 || t>path.length-6)continue;
        const p=path.at(t),u=side*cos(p.yaw),v=side*sin(p.yaw);
        const edge=width/2+3.45,x=p.x+u*edge,z=p.z+v*edge;
        if(max(abs(x),abs(z))>plan.half-5 || hypot(x+450,z+164)<124)continue;
        if(cells.get(key(x,z))?.some(q=>(q.x-x)**2+(q.z-z)**2<q.r*q.r))continue;
        // The clipped face (+Z) looks towards the lane. The broad inland
        // crown needs its own setback from the roofs and veranda sockets.
        if(!clear(x,z,1.3) || !clear(x+u*2.35,z+v*2.35,3.96) || surface.sampleBank(x,z)<33)continue;
        const variant=models[shade].variants?.[1] && random()>.38?1:0;
        const h=.9+.14*random(),yaw=-side*PI/2-p.yaw;
        place(shade,x,ground(x,z)-.028,z,yaw,h,h,h,{variant,near:22,aerial:66,far:180,sway:.12});
        shadeGround(x+u,z+v,h*5.6,.59);
        nav.obstacles.push({x,z,radius:.52});
        reserve(x,z,9.1);
        stats.trees++;
        break;
      }
    }
  }
  // Look downhill from the north footway of Island Road, between the
  // moving pedestrians and the first pair of utility spans.
  for(const road of nav.roads){
    if(road.name!=="Island Road" || road.kind!=="alignment")continue;
    const p=road.path.nearest(839,708);
    if(p.distance>5)continue;
    const yaw=sin(p.yaw)<0?p.yaw:p.yaw+PI,edge=road.width/2+.8;
    const x=p.x+cos(yaw)*edge,z=p.z+sin(yaw)*edge;
    if(!nav.free(x,z,"walk"))continue;
    travel.stops.boulevard={x,z,mode:"walk",height:1.75,speed:0,fov:64,
      yaw:yaw-.18,pitch:.015,title:road.name};
    break;
  }
  return {stats};
};
