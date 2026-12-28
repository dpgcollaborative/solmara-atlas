import {createHash} from "node:crypto";
import {readFileSync,writeFileSync,mkdirSync,existsSync} from "node:fs";
import {fileURLToPath,pathToFileURL} from "node:url";
import {resolve} from "node:path";
import "./plan.js";
import {verifyRegion} from "./region-pack.mjs";
const field=fileURLToPath(new URL("../data/field/",import.meta.url));
const hash=data=>createHash("sha256").update(data).digest("hex");
export function source(text=readFileSync(resolve(field,"explorer/district.js"),"utf8")){
  const match=/^globalThis\.marindiDistrict\s*=\s*(\{[\s\S]+\});?$/.exec(text.trim());
  if(!match)throw Error("Expected district JSON");
  return JSON.parse(match[1]);
}
export function verify(base=field){
  const release=JSON.parse(readFileSync(resolve(base,"release.json"),"utf8"));
  const sha=hash(readFileSync(resolve(base,"SHA256SUMS")));
  const district=hash(readFileSync(resolve(base,"explorer/district.js")));
  if(release.edition!=="2026.8"||release.addresses!=="2026.8-A3"||release.housing!=="2026.8-H2"||release.climate!=="2026.8-C2"||
    sha!=="31de66d7fefdabed99630cf9ca2d9cd60fa33f50bfcb672c95fbe3f0072c4a41"||
    district!=="f94e94c719eeb1bb34e359ee17301dbe22c92ce4a4bd1f00596476f0d42413d8")
    throw Error("The field package changed. Review the edition, market graph, building fits and Orchard alignment.");
  return {edition:release.edition,addresses:release.addresses,housing:release.housing,climate:release.climate,sha,district};
}
export function pack(raw){
  const plan=worldPlan(raw),{data}=plan;
  const files=new Map();
  function add(path,value){
    const body=JSON.stringify(value);
    files.set(path,body);
    return {path,digest:hash(body)};
  }
  const tiles=plan.tiles.map(({id,x,z,size,core,buildings})=>{
    const ids=new Set(buildings.map(b=>b.structureId));
    const mounts=plan.mounts.filter(p=>ids.has(p.structureId));
    const records=buildings.map(({structureId,ring,form,floors,roof,wall,base,finish,height_m,detail,housingKind,addresses})=>({
      structureId,ring,form,floors,roof,wall,base,finish,height_m,detail,housingKind,
      doors:addresses.map(({doorId,entrance,gate,path,siteId})=>({doorId,entrance,gate,path,siteId}))
    }));
    return {id,x,z,size,core,...add("tiles/"+id+".json",{buildings:records,mounts})};
  });
  const journeys=Object.fromEntries(Object.entries(data.journeys||{}).map(([id,trip])=>{
    const {mode,season,closed,metres,minutes,points}=trip;
    return [id,{mode,season,closed,metres,minutes,points}];
  }));
  const network=add("network.json",{river:data.river,bridges:data.bridges,journeys,roads:data.roads.map(({id,name,width,points,kind})=>({
    id,name:name.startsWith("HH-")?null:name,width,points,kind}))});
  const terrain=add("terrain.json",data.terrain);
  const h=plan.half;
  const manifest={schema:1,place:"ST-0516",origin:data.center,units:"m",axis:"X east, Y up, Z south",bounds:[-h,-h,h,h],
    version:data.version,addresses:data.addressVersion,housing:data.housingVersion,network,terrain,tiles};
  if(data.region)manifest.reference={edition:data.version,addresses:data.addressVersion,housing:data.housingVersion,
    sha:data.region.manifest_sha256,district:data.region.district_sha256};
  return {manifest,files};
}
function reference(read){
  const base=fileURLToPath(new URL("../data/reference/",import.meta.url));
  const bytes=read(resolve(base,"explorer/district.js"));
  const district=hash(bytes);
  let sums;
  try{
    sums=read(resolve(base,"SHA256SUMS"));
  }catch(error){
    if(error.code!=="ENOENT")throw error;
  }
  if(sums!==undefined){
    const records=sums.toString("utf8").split(/\r?\n/).map(line=>line.split(/\s+\*?/))
      .filter(([,path])=>path==="explorer/district.js");
    if(records.length!==1 || records[0].length!==2 || records[0][0]!==district)
      throw Error("Expected one matching explorer/district.js digest in reference SHA256SUMS");
  }
  const raw=source(bytes.toString("utf8"));
  const {version:edition,addressVersion:addresses,housingVersion:housing}=raw;
  if(edition!=="2026.8-G2" || addresses!=="2026.8-A4" || housing!=="2026.8-H3")
    throw Error("Expected reference edition G2 with A4 and H3");
  const result=pack(raw);
  const sha=sums===undefined?null:hash(sums);
  result.manifest.reference={edition,addresses,housing,sha,district};
  result.summary="Reference "+edition+(sha?" district verified.":" seal pending. District SHA256 "+district+".");
  return result;
}

export function prepare(args,read=readFileSync){
  if(args[0]==="--region"){
    const [,path,target,...rest]=args;
    if(!path||!target||rest.length||(target.startsWith("--")&&target!=="--check"))
      throw Error("Usage: node world/export.mjs --region REGION.js (--check | NEW_DIRECTORY)");
    const raw=verifyRegion(source(read(path,"utf8")),checkCurrent());
    return {...pack(raw),out:target==="--check"?undefined:target,summary:"Marindi region on "+raw.version+"."};
  }
  const useReference=args[0]==="--reference";
  const [target,...extra]=useReference?args.slice(1):args;
  if(extra.length || (useReference && !target) || (target?.startsWith("--") && target!=="--check"))
    throw Error("Usage: node world/export.mjs [--reference] (--check | NEW_DIRECTORY)");
  const out=target==="--check"?undefined:target;
  if(useReference)return {...reference(read),out};
  const {manifest,files}=pack(source());
  manifest.field=verify();
  return {manifest,files,out,summary:"Field "+manifest.field.edition+" verified."};
}

// Draft exports support the next edition's preflight. An offline playable
// copy must match the published reference, including its checksum inventory.
export function checkCurrent(pointer=JSON.parse(readFileSync(new URL("../data/atlas.json",import.meta.url),"utf8"))){
  const {reference:release}=prepare(["--reference","--check"]).manifest;
  if(!release.sha||pointer.current!==release.edition||pointer.root!=="reference"||pointer.manifest_sha256!==release.sha)
    throw Error("Atlas pointer and reference disagree. Review the current edition before bundling.");
  return release;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const {manifest,files,out,summary}=prepare(process.argv.slice(2));
  if(out){
    if(existsSync(out))throw Error("Choose a new directory");
    mkdirSync(resolve(out,"tiles"),{recursive:true});
    for(const [path,body] of files)writeFileSync(resolve(out,path),body,{flag:"wx"});
    writeFileSync(resolve(out,"manifest.json"),JSON.stringify(manifest,null,2),{flag:"wx"});
  }
  console.log(summary,manifest.tiles.length,"tiles including neighbours,",files.size,"resources.");
}
