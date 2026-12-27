// The register records two decisions per name: where it begins and where
// it ends. Intermediate junctions always come from the downhill network.
import {readFileSync} from "node:fs";

const register=JSON.parse(readFileSync(new URL("../data/source/river-names.json",import.meta.url),"utf8"));
const project=([lon,lat])=>[(lon-79.6)*109.45,(-10.4-lat)*110.61];
const distance=([x,z],[a,b])=>Math.hypot(x-a,z-b);
const km=n=>+n.toFixed(3);

// Sample the old line by length, rather than counting its unevenly spaced
// vertices. Measure against this named path only, including its lake links.
function compare(original,coordinates) {
  const line=coordinates.map(project);
  const segments=line.slice(1).map(([x,z],i)=>{
    const [a,b]=line[i],u=x-a,v=z-b;
    return {a,b,u,v,d:u*u+v*v};
  });
  const near=(x,z)=>segments.some(({a,b,u,v,d})=>{
    if (!d) return false;
    const t=Math.max(0,Math.min(1,((x-a)*u+(z-b)*v)/d));
    return (x-a-t*u)**2+(z-b-t*v)**2<=.8**2;
  });
  let matched=0,total=0;
  for (const part of original) {
    const source=part.map(project);
    for (let i=1;i<source.length;i++) {
      const [x,z]=source[i-1],[a,b]=source[i];
      const length=distance(source[i-1],source[i]),n=Math.ceil(length/.2);
      total+=length;
      for (let j=0;j<n;j++) {
        const t=(j+.5)/n;
        if (near(x+(a-x)*t,z+(b-z)*t)) matched+=length/n;
      }
    }
  }
  if (!(total>0)) throw Error("Missing original river geometry");
  return {
    support_pct:+(100*matched/total).toFixed(1),
    source_km:km(total),
    head_shift_km:km(distance(project(original[0][0]),line[0])),
    end_shift_km:km(distance(project(original.at(-1).at(-1)),line.at(-1))),
  };
}

// Mutates the reach attributes. Call after splitting vertices at crossings
// so a point on a reach has the same coordinates on the named feature.
export function nameRivers({water_nodes,water_reaches},reference) {
  const original=new Map(reference.map(f=>[f.properties.source_id,f]));
  const next=new Map(water_reaches.map(f=>[f.properties.from_id,f]));
  const kinds=new Map(water_nodes.map(f=>[f.properties.node_id,f.properties.kind]));
  if (original.size!==reference.length || original.size!==Object.keys(register).length)
    throw Error("River identity count does not match the register");
  if (next.size!==water_reaches.length) throw Error("Ambiguous downstream reach");
  const owners=new Map();
  const result=Object.entries(register).map(([key,{name,from,to,note}])=>{
    const source_id=Number(key),source=original.get(source_id);
    if (source?.properties.name!==name) throw Error("River identity changed for "+name);
    const {importance,basin_id:source_basin}=source.properties;
    const from_id="WN-"+from,to_id="WN-"+to,end_kind=kinds.get(to_id);
    const basin_id=next.get(from_id)?.properties.basin_id;
    const coordinates=[];
    let node=from_id,reach_count=0,link_count=0,length=0,links=0;
    while (node!==to_id) {
      const reach=next.get(node);
      if (!reach) throw Error("Missing downstream reach for "+name+" at "+node);
      const p=reach.properties,line=reach.geometry.coordinates;
      if (owners.has(p.reach_id)) throw Error("Duplicate reach for "+name+" at "+p.reach_id);
      if (p.basin_id!==basin_id || (p.kind==="lake_link" ? p.drop_m!==0 : !(p.drop_m>0)))
        throw Error("Invalid drainage for "+name+" at "+p.reach_id);
      if (coordinates.length && distance(coordinates.at(-1),line[0])!==0)
        throw Error("Disconnected geometry for "+name+" at "+node);
      coordinates.push(...line.slice(reach_count ? 1 : 0));
      owners.set(p.reach_id,{river_id:source_id,river_name:name,river_seq:++reach_count});
      length+=p.length_km;
      if (p.kind==="lake_link") {
        links+=p.length_km;
        link_count++;
      }
      node=p.to_id;
    }
    if (!reach_count || !["mouth","lake_inlet","confluence"].includes(end_kind))
      throw Error("Invalid termination for "+name);
    const fit=compare(source.geometry.coordinates,coordinates);
    const assignment=fit.support_pct>=70 ? "retained" : "realigned";
    if (assignment==="realigned" && !note) throw Error("Undocumented river realignment for "+name);
    return {type:"Feature",geometry:{type:"LineString",coordinates},properties:{
      source_id,name,importance,source_basin,basin_id,from_id,to_id,end_kind,
      reach_count,length_km:km(length),link_count,link_km:km(links),
      ...fit,assignment,note:note??null,
    }};
  });
  for (const {properties:p} of water_reaches) {
    Object.assign(p,owners.get(p.reach_id)??{river_id:null,river_name:null,river_seq:null});
  }
  return result;
}
