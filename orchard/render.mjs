// Render five camera moves directly from the walk at a fixed frame rate.
import {spawn} from "node:child_process";
import {once} from "node:events";
import {readFileSync,writeFileSync,existsSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";

export const seconds=24;
const fps=30;
const local=name=>fileURLToPath(new URL(name,import.meta.url));

// The camera travels in local metres. The actor clock is set separately so
// the third shot can follow the delivery rider and the last can revisit No. 4.
export const shotAt=t=>{
 const shot=(dt,seconds,initial,a,b,rain=false,tracking=false)=>{
   const k=dt/seconds;
   const f=tracking?k:.28*k*k*(3-2*k)+.72*k;
   const [x,z,height,yaw,pitch,fov]=a.map((v,i)=>v+(b[i]-v)*f);
   return {pose:{x,z,height,yaw,pitch,fov},t:initial+dt,rain};
 };
 if(t<6.5)return shot(t,6.5,.4,[-449.64,-165.42,1.56,1.482,.037,54],[-447.1,-165.18,1.43,1.35,.052,50]);
 if(t<10.5)return shot(t-6.5,4,9,[-445.65,-165.37,1.34,.4,.042,47],[-443.46,-165.68,1.35,.45,.044,47]);
 if(t<14)return shot(t-10.5,3.5,9.3,[-447,-136.82,1.13,-2.46,.045,42],[-430,-139.72,1.09,-2.53,.036,42],false,true);
 if(t<18)return shot(t-14,4,14,[-478.55,-181.57,1.51,.79,.084,54],[-476.68,-182.96,1.56,.794,.08,55]);
 return shot(t-18,6,1.5,[-450.17,-164.61,1.02,1.46,.11,56],[-447.31,-164.91,1.41,1.31,.052,51],true);
};

async function capture(page,frame,png=false){
  const bytes=await page.evaluate(([frame,png])=>{
    const scene=globalThis.take;
    scene.draw(frame.pose,frame.t,frame.rain);
    return scene.renderer.domElement.toDataURL(png?"image/png":"image/jpeg",.966).split(",")[1];
  },[frame,png]);
  if(bytes.length<18000)throw Error("Empty frame at "+frame.t);
  return Buffer.from(bytes,"base64");
}

// Schedule the same emitter positions and filters on the film clock. Only
// the horizontal positions affect the mix, so no terrain or GPU pass is needed.
export async function streetTrack(page){
  const frames=Array.from({length:seconds*fps},(_,i)=>shotAt(i/fps));
  const data=await page.evaluate(async({frames,fps,seconds})=>{
    const ctx=new OfflineAudioContext(2,seconds*48000,48000);
    const sound=await orchardSound(ctx);
    const actors=orchardLife(THREE,MarindiKit(THREE),orchardDistrict,()=>0);
    for(const [i,{pose,t,rain}] of frames.entries()){
      actors.update(t,rain);
      sound.update(pose,actors.sources(),i/fps);
    }
    const audio=await ctx.startRendering();
    const pcm=new DataView(new ArrayBuffer(audio.length*4));
    for(let side=0;side<2;side++){
      const channel=audio.getChannelData(side);
      for(let i=0;i<channel.length;i++){
        if(!(Math.abs(channel[i])<=1))throw Error("Invalid street sound level");
        pcm.setInt16(i*4+side*2,Math.round(channel[i]*32767),true);
      }
    }
    const bytes=new Uint8Array(pcm.buffer);
    let text="";
    for(let i=0;i<bytes.length;i+=32768)text+=String.fromCharCode(...bytes.subarray(i,i+32768));
    return btoa(text);
  },{frames,fps,seconds});
  return Buffer.from(data,"base64");
}

async function render(movie,poster){
  if(!movie?.endsWith(".mp4")||existsSync(movie))throw Error("Supply a new MP4 filename");
  if(poster && (!poster.endsWith(".png")||existsSync(poster)))throw Error("Supply a new PNG filename");
  const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
  const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
  try {
    const page=await browser.newPage({viewport:{width:1920,height:1080}});
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
    await page.setContent('<canvas id="world"></canvas>');
    // Load the same dependencies as the walk, with no interactive animation clock.
    const html=readFileSync(local("index.html"),"utf8");
    for(const [,name] of html.matchAll(/<script defer src="([^"]+)"><\/script>/g)){
      if(name!=="app.js")await page.addScriptTag({path:local(name)});
    }
    await page.evaluate(()=>{globalThis.take=orchardWorld(document.querySelector("#world"),orchardDistrict)});
    if(poster)writeFileSync(poster,await capture(page,shotAt(0),true),{flag:"wx"});
    const street=await streetTrack(page);
    const encoder=spawn("ffmpeg",[
      "-n","-loglevel","error","-f","image2pipe","-framerate",String(fps),"-vcodec","mjpeg","-i","pipe:0",
      "-i",local("day.mp3"),"-i",local("shower.mp3"),
      "-f","s16le","-ar","48000","-ac","2","-i","pipe:3","-filter_complex",
      "[1:a]atrim=0:18.5,asetpts=PTS-STARTPTS[birds];[2:a]atrim=0:6.5,asetpts=PTS-STARTPTS[roof];"+
      "[birds][roof]acrossfade=d=1:c1=qsin:c2=qsin[bed];"+
      "[bed][3:a]amix=inputs=2:normalize=0,afade=in:st=0:d=0.2,afade=out:st=23:d=1[sound]",
      "-map","0:v","-map","[sound]","-c:a","aac","-b:a","160k",
      "-vf","scale=1600:900:flags=lanczos:in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
      "-c:v","libx264","-preset","fast","-crf","17","-threads","6","-g","60","-colorspace","bt709",
      "-color_trc","bt709","-color_primaries","bt709","-movflags","+faststart",resolve(movie)
    ],{stdio:["pipe","ignore","inherit","pipe"]});
    const finished=once(encoder,"close");
    encoder.stdio[3].end(street);
    try {
      for(let i=0;i<seconds*fps;i++){
        const frame=await capture(page,shotAt(i/fps));
        if(errors.length)throw Error(errors.join("\n"));
        await new Promise((ok,fail)=>encoder.stdin.write(frame,e=>e?fail(e):ok()));
        if(i%150===0)console.log("Rendering frame",i+1,"of",seconds*fps);
      }
    } finally {
      encoder.stdin.end();
      const [code]=await finished;
      if(code!==0)throw Error("FFmpeg failed with exit code "+code);
    }
    console.log("Rendered",seconds*fps,"frames to",movie);
  } finally {
    await browser.close();
  }
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  await render(process.argv[2],process.argv[3]);
