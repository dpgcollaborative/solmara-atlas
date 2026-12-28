// Metres in Marindi's local frame. Bearings are clockwise from north.
globalThis.orchardRoute=function(data){
  const blocks=[],trunks=[];
  const need=(condition,what)=>{if(!condition)throw Error("Check "+what+" against the new Atlas before rebuilding this walk.")};
  need(data.addressVersion && data.home.id==="HH-0000001","the address register");
  // The models use specific edges of these three plans. Vertex order is significant.
  function anchor(name,key,entrance,gate,plan){
    const hits=data.buildings.filter(b=>b.addressId===key || b.label===name);
    const b=hits[0], matches=(p,q)=>p && q && Math.hypot(p[0]-q[0],p[1]-q[1])<.025;
    need(hits.length===1 && b.addressId===key && b.label===name && b.floors===1 && matches(b.entrance,entrance) && matches(b.gate,gate) &&
      b.ring.length===plan.length && plan.every((p,i)=>matches(p,b.ring[i])) && matches(b.path?.[0],b.entrance) && matches(b.path?.[1],b.gate),name);
    if(name.endsWith("Orchard Lane"))need(data.roads.some(r=>r.name==="Orchard Lane" && r.kind==="path" &&
      r.points.length===b.path.length-1 && r.points.every((p,i)=>matches(p,b.path[i+1]))),name+" path");
    return b;
  }
  const four=anchor("4 Orchard Lane",data.home.addressId,[-441.32,-169.78],[-438.36,-168.74],
    [[-440.91,-178.88],[-465.05,-177.46],[-464.52,-168.43],[-439.32,-169.9],[-439.11,-173.02]]);
  const six=anchor("6 Orchard Lane","AD-ST-0516-301454-8857431",[-472.61,-188.04],[-473.97,-187.36],
    [[-450.54,-198.98],[-473.16,-197.65],[-472.61,-188.04],[-449.97,-189.36]]);
  const jade=anchor("38 Jade Way","D-0516-134805",[-443.82,-147.3],[-442.29,-146.94],
    [[-444.87,-142.76],[-443.07,-150.53],[-449.42,-152.01],[-449.93,-149.8],[-454.16,-150.79],[-455.46,-145.22]]);
  for(const [b,id,roof] of [[four,"B-0516-10584","metal"],[six,"B-0516-10571","tile"],[jade,"B-0516-134805","tile"]]){
    if(b.housing||data.housingVersion){
      need(b.housing?.id===id && b.housing.roof===roof && b.housing.form==="gable",b.label+" housing profile");
    }
  }
  // Use contiguous segments in the Atlas. The first stretch is a scenic
  // approach past the facade, along an illustrative paved forecourt.
  function street(name,start,end){
    const edges=data.roads.filter(r=>r.name===name)
      .flatMap(r=>r.points.slice(1).map((b,i)=>[r.points[i],b]));
    const out=[start];
    while(String(out.at(-1))!==String(end)){
      const i=edges.findIndex(e=>e.some(p=>String(p)===String(out.at(-1))));
      need(i>=0,name);
      const e=edges.splice(i,1)[0];
      out.push(String(e[0])===String(out.at(-1))?e[1]:e[0]);
    }
    return out;
  }
  const crossing=[-425.54,-136.38];
  const school=street("School Lane",[-413.5,-316.68],[-442.97,40.84]);
  const market=street("Market Street",[-600,-111.52],[-248.23,-147.44]);
  const lane=[[-474,-165.95],[-449,-164],[-435,-163.2],[-423.83,-162.04]];
  const path6=six.path.slice(1).reverse();
  const join=list=>list.findIndex(p=>String(p)===String(crossing));
  const entry=school.findIndex(p=>String(p)==="-424.03,-159.05");
  need(entry>=0 && join(school)>entry && join(market)>0,"School Lane junction with Market Street");
  const main=explorerPath(market),turn=main.nearest(...path6[0]);
  need(turn.distance<.05 && explorerPath(school).nearest(...four.path.at(-1)).distance<.05,"Orchard Lane path junctions");
  const west=market.slice(0,join(market)).reverse().filter(p=>main.nearest(...p).along>turn.along);
  const through=[...lane,...school.slice(entry,join(school)+1),...west,...path6];
  const trial=explorerPath(through);
  const start=trial.at(trial.length-200);
  need(start.x<-449 && trial.length>200,"walk length");
  const route=explorerPath([[start.x,start.z],...through.slice(1)]);
  const stops=[
    ["Mango tree",[-449,-164]],["Number 4",[-440.6,-163.5]],["School Lane",[-424.6,-151]],
    ["Market Street",[-441,-134]],["Orchard path",[-485,-143]],["Number 6",[-475.55,-183.8]]
  ].map(([label,p])=>({label,metres:route.nearest(...p).along}));
  const {terrain:t}=data;
  function ground(x,z){
    const u=Math.max(0,Math.min(t.cols-1,(x-t.x)/t.step)),v=Math.max(0,Math.min(t.rows-1,(z-t.z)/t.step));
    const i=Math.min(t.cols-2,Math.floor(u)),j=Math.min(t.rows-2,Math.floor(v)),k=i+j*t.cols;
    const row=n=>t.heights[n]*(1-u+i)+t.heights[n+1]*(u-i);
    return row(k)*(1-v+j)+row(k+t.cols)*(v-j);
  }
  const lots=data.buildings.map(b=>{
    const xs=b.ring.map(p=>p[0]),zs=b.ring.map(p=>p[1]);
    return {...b,x0:Math.min(...xs),x1:Math.max(...xs),z0:Math.min(...zs),z1:Math.max(...zs)};
  });
  const metric=(x,z,[u,v],[p,q])=>{
    const dx=p-u,dz=q-v,t=Math.max(0,Math.min(1,((x-u)*dx+(z-v)*dz)/(dx*dx+dz*dz||1)));
    return (x-u-dx*t)**2+(z-v-dz*t)**2;
  };
  function clear(x,z,r=.29){
    for(const b of lots){
      if(x<b.x0-r||x>b.x1+r||z<b.z0-r||z>b.z1+r)continue;
      let inside=false;
      for(let i=0,j=b.ring.length-1;i<b.ring.length;j=i++){
        const [u,v]=b.ring[i],[p,q]=b.ring[j];
        if((v>z)!==(q>z) && x<(p-u)*(z-v)/(q-v)+u)inside=!inside;
        if(metric(x,z,b.ring[i],b.ring[j])<r*r)return false;
      }
      if(inside)return false;
    }
    for(const b of blocks){
      const dx=x-b.x,dz=z-b.z;
      if(Math.abs(dx)+Math.abs(dz)>b.w+b.d+2*r)continue;
      const c=Math.cos(b.yaw),s=Math.sin(b.yaw);
      if(Math.abs(c*dx-s*dz)<b.w/2+r && Math.abs(s*dx+c*dz)<b.d/2+r)return false;
    }
    return trunks.every(t=>(t.x-x)**2+(t.z-z)**2>=(r+t.radius)**2);
  }
  for(let i=0;i<=2000;i++){
    const p=route.at(i*.1);
    need(clear(p.x,p.z),"obstructed route at "+(i*.1).toFixed(1)+" m");
  }
  return {four,six,jade,route,stops,ground,clear,blocks,trunks,school,market,lane};
};

// Keep the A2 fields intact and adapt only the rendering input. The original
// district's simplified generated buildings get richer trim near the walk.
globalThis.orchardSurroundings=function(data,s){
  return data.buildings.filter(b=>![s.four,s.six,s.jade].includes(b)).map(b=>({
    ...b,roof:b.housing?.roof??b.roof,
    generated:b.generated && !b.ring.some(p=>s.route.nearest(...p).distance<37)
  }));
};
