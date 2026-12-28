// The outer district uses the same survey, materials and coordinate system as
// the sealed centre. All changes to the renderer are local to the new bundle.
export function verifyRegion(raw,ref){
  const r=raw.region;
  if(!r||r.half!==1500||r.halo!==125||r.edition!==ref.edition||r.manifest_sha256!==ref.sha||
     r.district_sha256!==ref.district||r.addresses!==ref.addresses||r.housing!==ref.housing||
     r.edition!==raw.version||r.addresses!==raw.addressVersion||r.housing!==raw.housingVersion)
    throw Error("The region does not match the current district and reference edition");
  for(const grid of [raw.terrain,raw.mobile]){
    const {cols,rows,step,x,z}=grid;
    if(!(step>0&&x<=-r.half&&z<=-r.half&&x+step*(cols-1)>=r.half&&z+step*(rows-1)>=r.half))
      throw Error("Missing terrain or mobile coverage at the edge");
  }
  if(raw.river[0][0]<r.half||raw.river.at(-1)[0]>-r.half||
    raw.river.some(([x],i)=>i&&x>=raw.river[i-1][0]))throw Error("Review channel coverage and flow direction");
  return raw;
}

// Store every unique tail of a registered walk once. This works even when
// unrelated walks share a single point before separating again. No rounding.
export function compact(raw){
  const links=[],ids=new Map();
  function encode(path){
    let next=-1;
    for(let i=path.length-1;i>=0;i--){
      const k=path[i]+"/"+next;
      if(!ids.has(k)){
        ids.set(k,links.length);
        links.push([...path[i],next]);
      }
      next=ids.get(k);
    }
    return next;
  }
  function encodeBuilding(b){
    const first=b.addresses[0];
    const record={...b};
    const keys=[];
    if(first)for(const k of Object.keys(first)){
      if(Object.hasOwn(b,k)&&JSON.stringify(b[k])===JSON.stringify(first[k])){
        keys.push(k);delete record[k];
      }
    }
    // A bit mask refers to the order preserved in each JSON address.
    record.shared=keys.reduce((bits,k)=>bits|(1<<Object.keys(first).indexOf(k)),0);
    record.addresses=b.addresses.map(a=>a.path?{...a,path:encode(a.path)}:a);
    return record;
  }
  return {...raw,buildings:raw.buildings.map(encodeBuilding),
    additionalBuildings:raw.additionalBuildings.map(encodeBuilding),links};
}

// Self-contained for direct use in a file:// document.
export function expand(packed){
  const {links,...data}=packed;
  function decode(index){
    const path=[];
    while(index!==-1){
      const [x,z,next]=links[index];
      if(!(next<index))throw Error("Invalid walk index");
      path.push([x,z]);index=next;
    }
    return path;
  }
  for(const list of [data.buildings,data.additionalBuildings])for(const b of list){
    for(const a of b.addresses)if(Number.isInteger(a.path))a.path=decode(a.path);
    if(b.shared)Object.keys(b.addresses[0]).forEach((k,i)=>{
      if(b.shared&(1<<i))b[k]=b.addresses[0][k];
    });
    delete b.shared;
  }
  return data;
}

export function adapt(name,text){
  function replace(from,to){
    if(text.split(from).length!==2)throw Error("Review the regional renderer against "+name+" near "+from);
    text=text.replace(from,()=>to);
  }
  if(name==="surface.js"){
    // Continue the sampled grade through the whole halo. The old synthetic
    // horizon begins only beyond the new cut. The channel follows the DEM.
    replace("smoothstep(r,600,1300)","smoothstep(r,1625,2450)");
    replace("const level=x=>elevation(clamp(x,-600,600),riverZ(x))-3.2;",`// Correct centimetre-scale reverse steps in the sampled surface water only.
  const stages=[];
  for(let x=-1625;x<=1625;x++)
    stages.push(Math.max(stages.at(-1)??-Infinity,elevation(x,riverZ(x))-3.2));
  function level(x){
    const u=clamp(x+1625,0,3250),i=Math.min(Math.floor(u),3249);
    return lerp(stages[i],stages[i+1],u-i);
  }`);
    replace("x=-640;x<=640","x=-1664;x<=1664");
    replace("x=700;x<2500","x=1720;x<2500");
    replace("z<=1024;z+=8","z<=2272;z+=8");
    replace("if(z<=408)","if(z<=1456)");
    replace("z<=2400;z+=64)offsets.push(-1024-z,408+z)","z<=1728;z+=64)offsets.push(-2272-z,1456+z)");
    replace("Math.abs(z)),465,740)","Math.abs(z)),1590,1850)");
    replace("rand()*1200-600","rand()*3260-1630");
    replace("roughness:1}),1450","roughness:1}),3800");
    // Millimetre segments in the register may collapse to one centimetre.
    replace("const length=Math.hypot(u-x,v-z);","const length=Math.hypot(u-x,v-z)||1e-8;");
    // The hospital has a separate registered walk. Do not pave the straight
    // line from its doorway to the vehicle stop on the adjoining parcel.
    replace("if(!target)continue;","if(!target||b.siteId==='HF-002')continue;");
  }
  if(name==="atmosphere.js")replace("smoothstep(r,750,2100)","smoothstep(r,1750,3100)");
  // The school circuit's first timber post grazed the approach from 33
  // Jade Way. Move the post and its wire anchor together along the verge.
  if(name==="public.js")replace("[-414.26,-235,Math.PI]","[-414.16,-236.44,Math.PI]");
  return text;
}
