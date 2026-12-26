// Render a short preview directly from the playable world and its audio emitters.
import {spawn} from "node:child_process";
import {once} from "node:events";
import {existsSync,readFileSync,writeFileSync} from "node:fs";
import {fileURLToPath,pathToFileURL} from "node:url";
import {join} from "node:path";
import {source,checkCurrent} from "./export.mjs";
import {adapt,verifyRegion,expand,compact} from "./region-pack.mjs";
const local=name=>fileURLToPath(new URL(name,import.meta.url));
export const rate=30,frames=30*rate;
export function cut(travel,t){
  const shot=(scene,pose,time,weather="day")=>({scene,pose,time,weather});
  const from=(x,duration)=>{const u=(t-x)/duration;return .56*u+.44*u*u*(3-2*u)};
  if(t<5)return shot("river",travel.tour("flight").at(.1+4.75*from(0,5)),t+6);
  if(t<10){
    const u=from(5,5);
    return shot("orchard",{...travel.stops.orchard,x:-449.64+2.7*u,z:-165.42+.4*u,pitch:.037+.02*u,yaw:1.482-.2*u,fov:54-4*u},t-4.9);
  }
  if(t<13.5)return shot("bike",travel.tour("ride").at(10.3+(t-10)*.67),t+3);
  if(t<17.5){
    const pose=travel.tour("crossing").at((207+(t-13.5)*12)/13);
    return shot("bridge",pose,t-4,"sunset");
  }
  if(t<21){
    const u=from(17.5,3.5);
    return shot("shower",{...travel.stops.orchard,x:-449.1+2.35*u,z:-164.49-.11*u,
      height:1.12+.26*u,yaw:1.47-.155*u,pitch:.086-.03*u,fov:55-4*u},t-15.5,"rain");
  }
  if(t<25.5)return shot("hall",travel.tour("flight").at(17.2+5.25*from(21,4.5)),t-18);
  return shot("stall",travel.tour("flight").at(28.8+7.86*from(25.5,4.5)),t-25.5);
}
export function valley(travel,t){
  const shot=(scene,pose,time,weather="day")=>({scene,pose,time,weather});
  if(t<4.5)return shot("bend",travel.tour("flight").at(5.2+t*1.08),t+66);
  if(t<9)return shot("road",travel.tour("valley").at(42.4+(t-4.5)*.87),66+t-4.5);
  if(t<12.5)return shot("crossing",travel.tour("valley").at(115.3+(t-9)*.95),t+32,"sunset");
  const ride=travel.tour("hospital");
  if(t<15.5)return shot("start",ride.at(.2+(t-12.5)*.45),t-12);
  if(t<19.5)return shot("climb",ride.at(129.8+(t-15.5)*.82),t+25);
  if(t<23.5){
    const u=(t-19.5)/4,p=travel.stops.hospital;
    return shot("door",{...p,x:p.x+1.5-2*u,z:p.z+.18-.44*u,yaw:p.yaw+.068*u-.044,fov:54-6*u},t-17);
  }
  const left=Math.max(0,29-t);
  return shot("reception",ride.at(ride.duration-left*Math.min(1,left/1.2)),t-17);
}
async function capture(page,movie,views,region){
  const errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  await page.setContent('<style>body{margin:0}canvas{display:block;width:100vw;height:100vh}</style><canvas></canvas>');
  const html=readFileSync(local("index.html"),"utf8");
  for(const [,name] of html.matchAll(/<script defer src="([^"]+)"><\/script>/g)){
    if(name==="app.js")continue;
    if(region&&name.endsWith("/district.js")){
      const crop=verifyRegion(source(readFileSync(region,"utf8")),checkCurrent());
      await page.addScriptTag({content:"globalThis.marindiDistrict=("+expand+")("+JSON.stringify(compact(crop))+");"});
    }else if(region){
      await page.addScriptTag({content:adapt(name.split("/").at(-1),readFileSync(local(name),"utf8"))});
    }else await page.addScriptTag({path:local(name)});
  }
  await page.addScriptTag({content:"globalThis.cut="+(region?valley:cut).toString()});
  await page.evaluate(()=>{
    const plan=worldPlan(marindiDistrict);
    globalThis.take=worldScene(document.querySelector("canvas"),plan);
    take.resize();
  });
  async function frame(t){
    const bytes=await page.evaluate(t=>{
      const f=cut(take.travel,t);
      take.draw(f.pose,f.time,f.weather);
      if(f.scene!==globalThis.lastShot){
        let passes=0;
        while(take.stats.pending&&passes++<50)take.draw(f.pose,f.time,f.weather);
        globalThis.lastShot=f.scene;
      }
      return take.renderer.domElement.toDataURL("image/jpeg",.97).split(",")[1];
    },t);
    if(bytes.length<18000)throw Error("Empty image at "+t);
    if(errors.length)throw Error(errors.join("\n"));
    return Buffer.from(bytes,"base64");
  }
  if(views){
    for(const t of (region?[.5,2,4,6,7,10,11,13,16,19,21,24,27,29]:[2,6,11,15,19,22,26,29])){
      writeFileSync(join(views,"frame-"+t+".jpg"),await frame(t),{flag:"wx"});
    }
    return;
  }
  const bytes=await page.evaluate(async({frames,rate,clips,region})=>{
    const ctx=new OfflineAudioContext(2,48000*frames/rate,48000),sound=await orchardSound(ctx);
    const wheel=worldWheel(ctx);
    for(const [i,uri] of clips.entries()){
      const buffer=await ctx.decodeAudioData(Uint8Array.from(atob(uri),c=>c.charCodeAt(0)).buffer);
      const player=ctx.createBufferSource(),gain=ctx.createGain();
      player.loop=true;player.buffer=buffer;player.connect(gain);gain.connect(ctx.destination);
      const levels=region?[[0,.55],[4.3,.5],[5.2,.43],[12,.43],[12.6,.68],[22,.55],[28,.32]]:
        [[0,.5],[4.8,.5],[5.3,.72],[17,.68],[17.6,0],[20.6,0],[21.4,.46],[30,.52]];
      for(const [s,v] of levels){
        gain.gain.linearRampToValueAtTime(i?Math.max(0,.82-v*2):v,s);
      }
      player.start(0);
    }
    for(let i=0;i<frames;i++){
      const {pose,time,weather}=cut(take.travel,i/rate);
      const sources=take.sources(pose,time,weather==="rain");
      if(region)sources.family=sources.neighbours={x:10000,z:10000};
      sound.update(pose,sources,i/rate);
      wheel(pose,i/rate);
    }
    const audio=await ctx.startRendering();
    const pcm=new DataView(new ArrayBuffer(audio.length*4));
    for(let side=0;side<2;side++){
      const channel=audio.getChannelData(side);
      for(let i=0;i<channel.length;i++){
        const s=channel[i];
        if(!Number.isFinite(s))throw Error("Invalid audio sample");
        pcm.setInt16(i*4+side*2,Math.round(Math.max(-1,Math.min(1,s))*32767),true);
      }
    }
    let body="";
    const bytes=new Uint8Array(pcm.buffer);
    for(let i=0;i<bytes.length;i+=32768)body+=String.fromCharCode(...bytes.subarray(i,i+32768));
    return btoa(body);
  },{frames,rate,region:!!region,clips:["day","shower"].map(name=>readFileSync(local("../orchard/"+name+".mp3"),"base64"))});
  const encoder=spawn("ffmpeg",["-n","-loglevel","error","-f","image2pipe","-framerate",String(rate),"-vcodec","mjpeg","-i","pipe:0",
    "-f","s16le","-ar","48000","-ac","2","-i","pipe:3","-af","afade=in:st=0:d=0.3,afade=out:st=29.1:d=0.9",
    "-vf","scale=1600:900:flags=lanczos:in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-c:v","libx264","-preset","fast","-crf","17","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",
    "-c:a","aac","-b:a","160k","-movflags","+faststart",movie],{stdio:["pipe","ignore","inherit","pipe"]});
  const finished=once(encoder,"close");
  encoder.stdio[3].end(Buffer.from(bytes,"base64"));
  try{
    for(let i=0;i<frames;i++){
      const buffer=await frame(i/rate);
      await new Promise((ok,fail)=>encoder.stdin.write(buffer,e=>e?fail(e):ok()));
      if(i%150===0)console.log("Rendering frame",i+1,"of",frames);
    }
  }finally{
    encoder.stdin.end();
    const [code]=await finished;
    if(code!==0)throw Error("FFmpeg failed with exit code "+code);
  }
  console.log("Rendered",frames,"frames");
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  const args=process.argv.slice(2);
  const region=args[0]==="--region"?args.splice(0,2)[1]:undefined;
  const [movie,views]=args;
  if(!movie?.endsWith(".mp4")||existsSync(movie))throw Error("Provide a new MP4 filename");
  const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
  const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
  try{
    const viewport=views?{width:960,height:540}:{width:1920,height:1080};
    await capture(await browser.newPage({viewport}),movie,views,region);
  }finally{await browser.close()}
}
