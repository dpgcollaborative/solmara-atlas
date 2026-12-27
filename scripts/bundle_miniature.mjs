// Bundle local scripts after the document so they run in deferred source order.
import {readFileSync,writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
const read=file=>readFileSync(new URL("../miniature/"+file,import.meta.url),"utf8");

export function bundle() {
  const scripts=[];
  const html=read("index.html")
    .replace(/<script defer src="([^"]+)"><\/script>/g,(_,src)=>{
      scripts.push("<script>"+read(src).replace(/<\/script/gi,"<\\/script")+"</script>");
      return "";
    })
    .replace('<link rel="stylesheet" href="style.css">',()=>"<style>"+read("style.css")+"</style>")
    .replaceAll('href="../index.html"','href="./web/index.html"');
  const credits=["../LICENSE","../licenses/Azgaar-MIT.txt","vendor/three/LICENSE"]
    .map(read).join("\n").replaceAll("&","&amp;").replaceAll("<","&lt;");
  return html.replace("</body>",()=>'<pre hidden>'+credits+"</pre>\n"+scripts.join("\n")+"\n</body>");
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  if(process.argv.length!==3) throw Error("Supply a new HTML filename");
  writeFileSync(process.argv[2],bundle(),{flag:"wx"});
}
