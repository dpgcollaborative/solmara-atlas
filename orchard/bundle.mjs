import {readFileSync,writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
const read=(path,encoding="utf8")=>readFileSync(new URL(path,import.meta.url),encoding);
export function bundle(){
  const scripts=[];
  const shell=read("index.html")
    .replace(/<script defer src="([^"]+)"><\/script>/g,(_,src)=>{
      scripts.push("<script>"+read(src).replace(/<\/script/gi,"<\\/script")+"</script>");
      return "";
    })
    .replace('<link rel="stylesheet" href="screen.css">',()=>"<style>"+read("screen.css")+"</style>")
    .replace(/src="([^"]+\.(mp3|webp))"/g,(_,file,ext)=>
      'src="data:'+(ext==="mp3"?"audio/mpeg":"image/webp")+";base64,"+read(file,"base64")+'"');
  const credits=["../LICENSE","../licenses/Azgaar-MIT.txt","../miniature/vendor/three/LICENSE"]
    .map(p=>read(p)).join("\n").replaceAll("&","&amp;").replaceAll("<","&lt;");
  return shell.replace("</body>",()=>'<pre hidden>'+credits+"</pre>\n"+scripts.join("\n")+"\n</body>");
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  if(process.argv.length!==3)throw Error("Supply a new HTML filename");
  writeFileSync(process.argv[2],bundle(),{flag:"wx"});
}
