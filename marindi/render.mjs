// Re-render the flight directly from the viewer, independently of monitor speed.
import {spawn} from "node:child_process";
import {once} from "node:events";
import {existsSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

export function frameTimes(duration,fps) {
  const count=Math.round(duration*fps);
  return Array.from({length:count},(_,i)=>duration*i/(count-1));
}

// This function runs inside the local viewer. Copy the WebGL framebuffer in
// the same task as the seek, before the browser recycles its contents.
function sample(t) {
  const slider=document.getElementById("time");
  slider.step="any";
  slider.value=t;
  slider.dispatchEvent(new Event("input"));
  const view=document.getElementById("view");
  const plate=window.filmPlate??=document.createElement("canvas");
  if(plate.width!==view.width){
    plate.width=view.width;
    plate.height=view.height;
  }
  const ctx=plate.getContext("2d",{alpha:false});
  ctx.drawImage(view,0,0);
  const end=t>+slider.max-5;
  const opacity=Math.max(0,Math.min(1,end?t-(+slider.max-5):4.5-t));
  if(opacity){
    ctx.save();
    ctx.scale(plate.width/1920,plate.height/1080);
    ctx.globalAlpha=opacity;
    const gradient=ctx.createLinearGradient(0,end?734:580,0,1080);
    gradient.addColorStop(0,"#09293300");
    gradient.addColorStop(1,"#07232ee0");
    ctx.fillStyle=gradient;
    ctx.fillRect(0,0,1920,1080);
    const y=end?1006:948;
    ctx.fillStyle="#ffcf85";
    ctx.fillRect(94,y-(end?81:111),48,2);
    ctx.font="bold 20px -apple-system, sans-serif";
    ctx.letterSpacing="4px";
    ctx.fillText(end?"MARINDI MARKET HALL   /   STALL 12":"SOLMARA ATLAS",160,y-(end?74:104));
    ctx.fillStyle="#fff9e9";
    ctx.font=(end?"68":"98")+"px Georgia, serif";
    ctx.letterSpacing="-2px";
    ctx.fillText(document.querySelector("h1").textContent,92,y);
    ctx.restore();
  }
  return plate.toDataURL("image/jpeg",.965).split(",")[1];
}

async function render(output,source) {
  if(!output?.endsWith(".mp4")||existsSync(output))throw Error("Supply a new MP4 filename");
  const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
  const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
  try {
    const page=await browser.newPage({viewport:{width:2560,height:1440}});
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("console",msg=>{if(msg.type()==="error")errors.push(msg.text())});
    const url=source?pathToFileURL(source):new URL("index.html",import.meta.url);
    await page.goto(url.href);
    await page.locator("canvas[data-ready]").waitFor();
    const fps=30;
    const duration=Number(await page.locator("#time").getAttribute("max"));
    const frames=frameTimes(duration,fps);
    const encoder=spawn("ffmpeg",[
      "-n","-loglevel","error","-f","image2pipe","-framerate",String(fps),"-vcodec","mjpeg","-i","pipe:0",
      "-vf","scale=1920:1080:flags=lanczos:in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
      "-c:v","libx264","-preset","fast","-crf","16","-g","60","-threads","6","-colorspace","bt709",
      "-color_trc","bt709","-color_primaries","bt709","-movflags","+faststart","-an",resolve(output)
    ],{stdio:["pipe","ignore","inherit"]});
    const finished=once(encoder,"close");
    try {
      for(const [i,t] of frames.entries()){
        const jpeg=await page.evaluate(sample,t);
        if(errors.length)throw Error(errors.join("\n"));
        await new Promise((ok,fail)=>encoder.stdin.write(Buffer.from(jpeg,"base64"),error=>error?fail(error):ok()));
        if(i%150===0)console.log("Rendering frame",i+1,"of",frames.length);
      }
    } finally {
      encoder.stdin.end();
      const [code]=await finished;
      if(code!==0)throw Error("FFmpeg failed with exit code "+code);
    }
    console.log("Rendered",frames.length,"frames to",output);
  } finally {
    await browser.close();
  }
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  await render(process.argv[2],process.argv[3]);
