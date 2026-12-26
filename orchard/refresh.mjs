// Read the JSON payload only. No district input is executed.
import {readFileSync,writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
import "../explorer/navigation.js";
import "./route.js";

export function parse(script){
  return JSON.parse(script.trim().replace(/^globalThis\.(marindi|orchard)District = /,"").replace(/;$/,""));
}
export function crop(source){
  const {version,addressVersion,housingVersion,center,home,terrain,horizon}=source;
  const near=([x,z])=>Math.abs(x+447)<155 && Math.abs(z+154)<152;
  const {buildings,roads}=explorerDistrict(source);
  return {version,addressVersion,housingVersion,center,home,terrain,horizon,
    buildings:buildings.filter(b=>b.ring.some(near)),
    roads:roads.filter(r=>r.points.some(near))};
}
function index(data,key){
  const map=new Map();
  for(const row of data[key]){
    if(map.has(row.id))throw Error("Duplicate "+key+" ID "+row.id);
    map.set(row.id,row);
  }
  return map;
}
export function compare(before,after){
  const diff=[];
  const check=(a,b,key)=>{if(JSON.stringify(a)!==JSON.stringify(b))diff.push(key)};
  for(const field of ["version","addressVersion","housingVersion","center","home","terrain","horizon"])check(before[field],after[field],field);
  for(const key of ["buildings","roads"]){
    const a=index(before,key),b=index(after,key);
    for(const id of new Set([...a.keys(),...b.keys()])){
      const item=b.get(id)||a.get(id);
      check(a.get(id),b.get(id),(item.label||item.name||key)+" "+id);
    }
  }
  return diff;
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  const [action,file]=process.argv.slice(2);
  if(!file || !["--check","--write"].includes(action))throw Error("Use --check or --write followed by a district export");
  const next=crop(parse(readFileSync(file==="-"?0:file,"utf8")));
  const target=new URL("district.js",import.meta.url);
  if(action==="--check"){
    const changes=compare(parse(readFileSync(target,"utf8")),next);
    if(changes.length){console.error("Changed Atlas records\n"+changes.join("\n"));process.exitCode=1}
  }else{
    for(const key of ["buildings","roads"])index(next,key);
  }
  orchardRoute(next);
  if(action==="--write")writeFileSync(target,"globalThis.orchardDistrict = "+JSON.stringify(next)+";\n");
  else if(!process.exitCode)console.log(next.version,next.addressVersion,next.housingVersion||"(no housing)","Orchard Lane matches the supplied district.");
}
