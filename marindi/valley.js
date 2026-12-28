// The town and the regional model share a projection. At street scale use
// metres rather than the miniature's exaggerated vertical display scale.
globalThis.MarindiGeography=function(country,data,samples,details) {
  const story=country.scenarios.find(s=>s.id==="SCN-01");
  const owner=country.people.find(p=>p.id===story.personId);
  const business=country.businesses.find(b=>b.id===story.businessId);
  const stall=country.premises.find(p=>p.id===story.premisesId);
  const site=country.sites.find(s=>s.id===stall.siteId);
  const consignment=["E-015","E-048","E-016"].map(id=>country.events.find(e=>e.id===id));
  const grid=solmaraLand(data.atlas,samples,data.gazetteer,volcanicRelief);
  const [ox,oz]=grid.project([site.longitude,site.latitude]);
  const localKm=([x,z])=>[(x-ox)*1000,(z-oz)*1000];
  const local=p=>localKm(grid.project(p));
  const base=grid.elevation(ox,oz);
  const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t);
  function ground(x,z) {
    const radius=Math.hypot(x,z);
    if(radius<160)return 0;
    const e=grid.elevation(ox+x/1000,oz+z/1000);
    // Flat paving around the hall, true height at town scale. Accent the
    // distant mountains so the ridge line reads through the morning haze.
    return (e-base)*smooth((radius-160)/740)*(1+1.15*smooth((radius-1800)/4500));
  }
  const roofs=details.roofs.filter(r=>r.id===site.settlementId).map(r=>{
    const [x,z]=local([r.lon,r.lat]);
    return {x,z,angle:r.angle,w:r.width*1000,d:r.depth*1000};
  });
  const fields=details.fields.map(({tone,ring})=>({tone,points:ring.map(local)}));
  // Use the same smoothed shoreline for drawing water and excluding trees.
  function soften(line) {
    const points=[line[0]];
    for(let i=1;i<line.length;i++){
      const [x,z]=line[i-1], [u,v]=line[i];
      for(const f of [.15,.85])points.push([x+(u-x)*f,z+(v-z)*f]);
    }
    return [...points,line.at(-1)];
  }
  const streams=grid.water.rivers.map(line=>line.map(localKm))
    .filter(line=>line.some(([x,z])=>Math.hypot(x,z)<13000)).map(line=>soften(soften(line)));
  const shore=data.atlas.lakes.features.find(f=>f.properties.name==="Lake Indara").geometry.coordinates[0].map(local);
  const lake=soften(soften(shore));
  function onLake(x,z) {
    let wet=false;
    for(let i=1;i<lake.length;i++){
      const [a,b]=lake[i-1],[u,v]=lake[i];
      if((b>z)!==(v>z) && x<a+(z-b)*(u-a)/(v-b))wet=!wet;
    }
    return wet;
  }
  const roads=data.atlas.roads.features.flatMap(f=>f.geometry.type==="LineString"?[f.geometry.coordinates]:f.geometry.coordinates)
    .map(line=>line.map(local)).filter(line=>line.some(([x,z])=>Math.hypot(x,z)<12000));
  const streets=marindiStreets.map(([,points])=>points.map(local));
  const lanes=[];
  for(const [network,margin] of [[streams,24],[streets,5],[roads,9]]){
    for(const line of network)for(let i=1;i<line.length;i++){
      const [x,z]=line[i-1],dx=line[i][0]-x,dz=line[i][1]-z;
      if(dx||dz)lanes.push({x,z,dx,dz,margin});
    }
  }
  function canPlant(x,z,radius) {
    if((Math.abs(x)<40&&z>-43&&z<68) || onLake(x,z))return false;
    for(const l of lanes){
      const a=x-l.x,b=z-l.z,r=radius+l.margin;
      if(Math.abs(a)>Math.abs(l.dx)+r||Math.abs(b)>Math.abs(l.dz)+r)continue;
      const t=Math.max(0,Math.min(1,(a*l.dx+b*l.dz)/(l.dx*l.dx+l.dz*l.dz)));
      if((a-t*l.dx)**2+(b-t*l.dz)**2<r*r)return false;
    }
    return true;
  }
  // Intersect road and channel centre lines. Bridge yaw follows the road.
  const crossings=[];
  for(const road of roads)for(let i=1;i<road.length;i++){
    const [a,b]=road[i-1],dx=road[i][0]-a,dz=road[i][1]-b;
    for(const river of streams)for(let j=1;j<river.length;j++) {
      const [u,v]=river[j-1],rx=river[j][0]-u,rz=river[j][1]-v;
      const det=dx*rz-dz*rx;
      if(!det)continue;
      const s=((u-a)*rz-(v-b)*rx)/det,t=((u-a)*dz-(v-b)*dx)/det;
      if(s<0||s>=1||t<0||t>=1)continue;
      const x=a+s*dx,z=b+s*dz;
      if(Math.hypot(x,z)<900 && !onLake(x,z))crossings.push({x,z,yaw:Math.atan2(dx,dz)});
    }
  }
  return {owner,business,story,site,stall,consignment,local,ground,roofs,fields,streams,roads,streets,lake,onLake,canPlant,crossings,base,grid,ox,oz};
};
