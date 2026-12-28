// Nominal landscape classes for regional storytelling. The small plot and
// roof symbols are screened independently from the much coarser 400 m grid.
globalThis.solmaraCover=function(grid,details) {
  const {coast,index,size,coord,metres,step,land,project,height,water}=grid;
  const cover=new Uint8Array(coast.length);
  for(let k=0;k<coast.length;k++) {
    if(coast[k]<0) {
      if(water?.lakeLevels[k]) cover[k]=1;
      continue;
    }
    const x=coord(k%size),z=coord(Math.floor(k/size));
    const exposure=Math.tanh((x+.45*z-18)/20);
    const slope=Math.hypot(metres[k+1]-metres[k-1],metres[k+size]-metres[k-size])/(step*2000);
    if(grid.fields[k]) cover[k]=3;
    else if(metres[k]>2220 || slope>.46) cover[k]=6;
    else if(metres[k]>1790 || metres[k]<210-175*exposure+70*Math.sin(.63*x)*Math.cos(.54*z)) cover[k]=4;
    else cover[k]=5;
  }
  for(const p of grid.places) cover[index(...p)]=2;
  const bins=new Map();
  for(const [r,line] of (water?.rivers??[]).entries()) {
    for(let i=1;i<line.length;i++) {
      const [x,z]=line[i-1],[u,v]=line[i],dx=u-x,dz=v-z;
      const width=Math.min(.135,.031+.008*Math.sqrt(water.riverAreas[r][i]));
      for(let a=Math.floor(Math.min(x,u)-.4);a<=Math.floor(Math.max(x,u)+.4);a++) {
        for(let b=Math.floor(Math.min(z,v)-.4);b<=Math.floor(Math.max(z,v)+.4);b++) {
          const key=a+500*b;
          if(!bins.has(key)) bins.set(key,[]);
          bins.get(key).push({x,z,dx,dz,width});
        }
      }
    }
  }
  function dry(x,z,radius) {
    if(!land(x,z)||height(x,z)<.17) return false;
    for(const s of bins.get(Math.floor(x)+500*Math.floor(z))??[]) {
      const a=x-s.x,b=z-s.z;
      const t=Math.max(0,Math.min(1,(a*s.dx+b*s.dz)/(s.dx*s.dx+s.dz*s.dz)));
      if(Math.hypot(a-t*s.dx,b-t*s.dz)<radius+s.width) return false;
    }
    return true;
  }
  const roofs=[];
  for(const roof of details.roofs) {
    const [x,z]=project([roof.lon,roof.lat]);
    if(!dry(x,z,Math.max(.035,roof.width))) continue;
    roofs.push({...roof,x,z});
    cover[index(x,z)]=2;
  }
  const fields=[];
  for(const [source,f] of details.fields.entries()) {
    const ring=f.ring.slice(0,-1).map(project);
    // Keep a 25 m verge beyond the drawn bank, matching the field build.
    if(!ring.every(([x,z])=>dry(x,z,.025))) continue;
    const mean=i=>ring.reduce((s,p)=>s+p[i],0)/ring.length;
    const x=mean(0),z=mean(1),k=index(x,z);
    if(!dry(x,z,.075) || metres[k]>=300) continue;
    if(cover[k]!==2) cover[k]=3;
    fields.push({ring,tone:f.tone,source});
  }
  return {cover,roofs,fields,dry};
};
