import {readFileSync,writeFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {checkCurrent,source} from "./export.mjs";
import {adapt,verifyRegion,expand,compact} from "./region-pack.mjs";
const read=(path,encoding="utf8")=>readFileSync(new URL(path,import.meta.url),encoding);
const wrap=code=>"<script>"+code.replace(/<\/script/gi,"<\\/script")+"</script>";
// Pass an explicitly reviewed local library to opt in to an additional model.
// External model scripts are executable code. They stay in the local copy.
export function bundle({kit,region}={}){
  const ref=checkCurrent();
  const crop=region&&verifyRegion(typeof region==="string"?source(readFileSync(region,"utf8")):region,ref);
  function content(src){
    if(!crop)return read(src);
    if(src.endsWith("/district.js"))
      return "globalThis.marindiDistrict=("+expand+")("+JSON.stringify(compact(crop))+");";
    return adapt(src.split("/").at(-1),read(src));
  }
  const scripts=[];
  if(kit){
    const pilots=JSON.parse(readFileSync(resolve(kit,"catalog/pilots.json"),"utf8"));
    const {id,variants}=pilots.find(p=>p.id==="pilot-veranda")||{};
    if(!variants?.length)throw Error("No approved veranda in catalog");
    const model=readFileSync(resolve(kit,"assets",id,"model.js"),"utf8");
    scripts.push(wrap(model+"\nglobalThis.worldAssets=[{model:globalThis.SolmaraAsset,variants:"+JSON.stringify(variants)+"}];"));
  }
  const shell=read("index.html")
    .replace(/<script defer src="([^"]+)"><\/script>/g,(_,src)=>{scripts.push(wrap(content(src)));return ""})
    .replace('<link rel="stylesheet" href="screen.css">',()=>"<style>"+read("screen.css")+"</style>")
    .replace(/src="([^"]+\.mp3)"/g,(_,file)=>'src="data:audio/mpeg;base64,'+read(file,"base64")+'"');
  const credits=["../LICENSE","../licenses/Azgaar-MIT.txt","../miniature/vendor/three/LICENSE"]
    .map(p=>read(p)).join("\n").replaceAll("&","&amp;").replaceAll("<","&lt;");
  return shell.replace("</body>",()=>'<pre hidden>'+credits+"</pre>\n"+scripts.join("\n")+"\n</body>");
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  const args=process.argv.slice(2);
  const region=args[0]==="--region"?args.splice(0,2)[1]:undefined;
  if(args.length<1||args.length>2)throw Error("Usage: node bundle.mjs [--region REGION.js] NEW.html [REVIEWED_KIT]");
  writeFileSync(args[0],bundle({region,kit:args[1]}),{flag:"wx"});
}
