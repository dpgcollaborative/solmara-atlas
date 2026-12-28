// Standalone offline export. Preserve the deferred scripts' order on file://.
import {readFileSync,writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
const read=(path,encoding="utf8")=>readFileSync(new URL(path,import.meta.url),encoding);
export function bundle() {
  const sources=[];
  const shell=read("index.html")
    .replace(/<script defer src="([^"]+)"><\/script>/g,(_,src)=>{
      sources.push("<script>"+read(src).replace(/<\/script/gi,"<\\/script")+"</script>");
      return "";
    })
    .replace('<link rel="stylesheet" href="screen.css">',()=>"<style>"+read("screen.css")+"</style>");
  const credits=["../LICENSE","../licenses/Azgaar-MIT.txt","../miniature/vendor/three/LICENSE"]
    .map(path=>read(path)).join("\n").replaceAll("&","&amp;").replaceAll("<","&lt;");
  return shell.replace("</body>",()=>'<pre hidden>'+credits+"</pre>\n"+sources.join("\n")+"\n</body>");
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  if(process.argv.length!==3)throw Error("Supply a new HTML filename");
  writeFileSync(process.argv[2],bundle(),{flag:"wx"});
}
