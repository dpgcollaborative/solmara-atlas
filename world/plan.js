// The data adapter contains no rendering or browser dependencies.
// Structural IDs own geometry. Door IDs own access. A tile is just a cache key.
globalThis.worldTiles=function(buildings,{size=125,half=500}={}){
  if(!(half>0&&size>0&&Number.isInteger(half/size)))throw Error("Choose a tile size that divides the district radius");
  const tiles=new Map(),limit=half/size;
  function get(i,j){
    const id=i+"_"+j;
    if(!tiles.has(id))tiles.set(id,{id,x:(i+.5)*size,z:(j+.5)*size,size,core:i>=-limit&&i<limit&&j>=-limit&&j<limit,buildings:[]});
    return tiles.get(id);
  }
  for(let i=-limit-1;i<=limit;i++)for(let j=-limit-1;j<=limit;j++)get(i,j);
  const seen=new Set();
  for(const b of buildings){
    if(!b.structureId || b.ring.length<3 || b.ring.some(p=>!p.every(Number.isFinite)))throw Error("Invalid structure key or footprint");
    if(seen.has(b.structureId))throw Error("Duplicate structure "+b.structureId);
    seen.add(b.structureId);
    const cell=k=>Math.floor(b.ring.reduce((sum,p)=>sum+p[k],0)/b.ring.length/size);
    get(cell(0),cell(1)).buildings.push(b);
  }
  for(const t of tiles.values())t.buildings.sort((a,b)=>a.structureId<b.structureId?-1:1);
  return [...tiles.values()].sort((a,b)=>a.x-b.x||a.z-b.z);
};

// Conservative attachment candidates for a 3.8 m bay. Test the actual
// projection against walls, circulation and walking approaches in metres.
function worldMounts(data,doors){
  const paths=[],walls=[],seen=new Set();
  // The workshop fittings were surveyed only in the original square.
  // Shared approach paths often run through several other blocks.
  const inside=x=>Math.abs(x)<=500;
  doors=doors.filter(d=>inside(d.x)&&inside(d.z));
  function line(a,b,width,collection,owner){
    if(data.region){
      for(const i of [0,1])if(Math.min(a[i],b[i])>520||Math.max(a[i],b[i])< -520)return;
      if(collection===paths){
        const key=a+"/"+b+"/"+width;
        if(seen.has(key))return;
        seen.add(key);
      }
    }
    const [x,z]=a,dx=b[0]-x,dz=b[1]-z;
    collection.push({x,z,dx,dz,owner,width,l:dx*dx+dz*dz||1});
  }
  for(const b of data.buildings){
    b.ring.forEach((v,i)=>line(v,b.ring[(i+1)%b.ring.length],0,walls,b));
    for(const a of b.addresses)if(a.path)for(let i=1;i<a.path.length;i++)line(a.path[i-1],a.path[i],.8,paths);
  }
  for(const road of data.roads)for(let i=1;i<road.points.length;i++)line(road.points[i-1],road.points[i],road.width/2+.5,paths);
  function near(p,x,z,pad){
    const a=x-p.x,b=z-p.z,u=Math.max(0,Math.min(1,(a*p.dx+b*p.dz)/p.l));
    return Math.hypot(a-p.dx*u,b-p.dz*u)<p.width+pad;
  }
  const mounts=[];
  for(const e of walls){
    const b=e.owner;
    if(b.detail!=="veranda"||b.floors!==1||!b.entrance||b.ring.length!==4||e.l<55||!near(e,...b.entrance,.15))continue;
    if(b.label==="4 Orchard Lane"||b.label==="6 Orchard Lane"||b.label==="38 Jade Way")continue;
    const length=Math.sqrt(e.l);
    let nx=e.dz/length,nz=-e.dx/length;
    if(b.ring.some(([x,z])=>(x-e.x)*nx+(z-e.z)*nz>.05)){nx=-nx;nz=-nz}
    for(const offset of [.27,.73]){
      const x=e.x+offset*e.dx+1.12*nx,z=e.z+offset*e.dz+1.12*nz;
      if(Math.max(Math.abs(x),Math.abs(z))>495||Math.abs(z-242)<35||Math.hypot(x+450,z+164)<54)continue;
      if(doors.some(d=>Math.hypot(d.x-x,d.z-z)<2.9)||paths.some(p=>near(p,x,z,2.4)))continue;
      if(walls.some(p=>p.owner!==b&&near(p,x,z,2.45)))continue;
      mounts.push({id:"pilot-veranda",structureId:b.structureId,x,z,yaw:Math.atan2(nx,nz)});
      break;
    }
  }
  const sorted=mounts.sort((a,b)=>a.structureId===b.structureId?a.x-b.x||a.z-b.z:a.structureId<b.structureId?-1:1);
  const placed=[];
  for(const m of sorted){
    if(!placed.some(n=>n.structureId===m.structureId||Math.hypot(m.x-n.x,m.z-n.z)<5))placed.push(m);
  }
  return placed;
}
globalThis.worldPlan=function(raw){
  const tuple=[raw.version,raw.addressVersion,raw.housingVersion].join("/");
  if(!["2026.8/2026.8-A3/2026.8-H2","2026.8-G2/2026.8-A4/2026.8-H3"].includes(tuple))
    throw Error("Use a matched edition of the Atlas, addresses and housing");
  const data={...raw,buildings:raw.buildings.concat(raw.additionalBuildings),roads:raw.roads.concat(raw.lanes)};
  if(data.region&&data.version!=="2026.8-G2")throw Error("Regional coverage requires the G2 edition");
  const half=data.region?.half??500;
  const tiles=worldTiles(data.buildings,{half});
  if(new Set(data.roads.map(r=>r.id)).size!==data.roads.length)throw Error("Duplicate road ID");
  const doors=data.buildings.flatMap(b=>b.addresses.map(a=>({
    ...a,x:a.entrance[0],z:a.entrance[1],building:b,
    title:a.name||a.label||a.address,
    words:[a.label,a.address,a.name,a.doorId,a.siteId,a.addressId].filter(Boolean).join(" ").toLowerCase()
  }))).filter(d=>Math.max(Math.abs(d.x),Math.abs(d.z))<=half);
  if(!["MK-001","AT-002"].every(key=>doors.some(d=>d.siteId===key))||data.roads.filter(r=>r.name==="Market Square"&&r.kind==="street").length!==9)
    throw Error("Review market entrances and the nine street segments before updating");
  if(new Set(doors.map(d=>d.doorId)).size!==doors.length)throw Error("Duplicate or missing door key");
  const close=([x,z])=>Math.abs(x+447)<155&&Math.abs(z+154)<152;
  const orchard={...data,roads:data.roads.filter(r=>r.points.some(close)),
    buildings:data.buildings.filter(b=>b.ring.some(close)).map(b=>({...b,housing:{...b,id:b.structureId,kind:b.housingKind}}))};
  function search(query){
    const q=query.toLowerCase().trim().replace(/\s+/g," ");
    const score=d=>d.title.toLowerCase()===q?-2:d.title.toLowerCase().startsWith(q)?-1:d.words.indexOf(q);
    return doors.filter(d=>d.words.includes(q)).sort((a,b)=>score(a)-score(b)||a.title.localeCompare(b.title));
  }
  function signal(x,z){
    const m=data.mobile,i=Math.round((x-m.x)/m.step),j=Math.round((z-m.z)/m.step);
    if(i<0||j<0||i>=m.cols||j>=m.rows)return m.labels[0];
    return m.labels[m.levels[j*m.cols+i]]??m.labels[0];
  }
  const mounts=worldMounts(data,doors);
  function bookmark(hash,stops){
    if(!hash||hash==="#")return {id:"air"};
    const key=hash.slice(1);
    if(Object.hasOwn(stops,key))return {id:key};
    const door=doors.find(d=>key==="door/"+d.doorId||key==="ST-0516/"+d.doorId&&d.doorId.startsWith("D-0516-"));
    return door?{door}:{id:"air",missing:true};
  }
  return {data,tiles,doors,search,orchard,signal,mounts,bookmark,half};
};
