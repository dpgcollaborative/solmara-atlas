import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {seconds,streetTrack} from "../orchard/render.mjs";
const url=process.argv[2]?pathToFileURL(process.argv[2]):new URL("../orchard/index.html",import.meta.url);
await stat(url);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const failures=[];
async function run(mobile){
  const viewport=mobile?{width:390,height:844}:{width:1440,height:900};
  const page=await browser.newPage({viewport,hasTouch:mobile,isMobile:mobile});
  await page.addInitScript(()=>{
    // Measure the rendered positional mix separately from the weather elements.
    const connect=AudioNode.prototype.connect;
    AudioNode.prototype.connect=function(destination,...ports){
      if(destination===this.context.destination && this.context instanceof AudioContext){
        const meter=this.context.createAnalyser();
        connect.call(this,meter);
        window.mixMeter=meter;
      }
      return connect.call(this,destination,...ports);
    };
  });
  page.on("pageerror",e=>failures.push(e.message));
  page.on("requestfailed",r=>failures.push(r.url().slice(0,120)));
  page.on("request",r=>{if(/^https?:/.test(r.url()))failures.push("remote request")});
  page.on("console",m=>{if(m.type()==="error")failures.push(m.text())});
  page.setDefaultTimeout(16000);
  const el=id=>page.locator("#"+id);
  const shot=async label=>{
    if(process.env.SOLMARA_VIEWS)await page.screenshot({path:process.env.SOLMARA_VIEWS+"/"+(mobile?"phone-":"")+label+".png"});
  };
  const time=Date.now();
  await page.goto(url.href);
  await page.locator("#world[data-ready]").waitFor();
  console.log(mobile?"Touch":"Desktop","ready in",Date.now()-time,"ms");
  await shot("home");
  assert.deepEqual(failures,[]);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  const move=async action=>{
    const old=await el("world").getAttribute("data-position");
    await action();
    await page.waitForFunction(old=>document.querySelector("#world").dataset.position!==old,old);
  };
  assert.equal(await page.evaluate(()=>!!window.mixMeter),false);
  if(!mobile){
    const pcm=await streetTrack(page);
    assert.equal(pcm.length,seconds*48000*2*2);
    const level=(a,b)=>{
      let sum=0;
      for(let i=a*48000*4;i<b*48000*4;i+=2)sum+=(pcm.readInt16LE(i)/32768)**2;
      return Math.sqrt(sum/((b-a)*48000*2));
    };
    assert.ok(level(0,4)>.004,"conversation at the mango tree");
    // Keep the featured engine above the day loop (roughly -34 dB RMS)
    // and leave headroom for the birds and voices in the final mix.
    const rideDb=20*Math.log10(level(11,14));
    assert.ok(rideDb > -29 && rideDb < -20,"courier level in dB "+rideDb);
    assert.ok(level(15,18)<level(11,14)*.08,"quiet at number 6");
    assert.ok(level(19,23)>.003,"voices return under the umbrella");
    assert.equal(await page.evaluate(()=>!!window.mixMeter),false);
  }
  const hearing=()=>page.waitForFunction(()=>{
    if(window.mixMeter?.context.state!=="running")return false;
    const samples=new Float32Array(mixMeter.fftSize);
    mixMeter.getFloatTimeDomainData(samples);
    return samples.some(v=>Math.abs(v)>.001);
  },null,{timeout:5000});
  await el("sound").click();
  await page.waitForFunction(()=>[...document.querySelectorAll("audio")].some(a=>!a.paused && a.currentTime>0));
  await hearing();
  await el("rain").click();
  await page.waitForFunction(()=>document.querySelector("#rain").ariaPressed==="true" && document.querySelector("#shower").currentTime>0);
  await hearing();
  await shot("rain");
  await el("sound").click();
  await page.waitForFunction(()=>mixMeter.context.state==="suspended" && Array.from(document.querySelectorAll("audio")).every(a=>a.paused));
  await el("sound").click();
  await hearing();
  await el("sound").click();
  await el("sun").click();
  await move(()=>el("play").click());
  await el("play").click();
  await el("progress").fill("88");
  await shot("street");
  await el("progress").fill("199");
  await el("play").click();
  await page.waitForFunction(()=>document.querySelector("#progress").value==="200");
  if(mobile)await el("end").click();
  await el("previous").click();
  assert.equal(await el("label").textContent(),"Orchard path");
  assert.ok(Number(await el("progress").inputValue())<200);
  await el("next").click();
  await el("compare").click();
  await el("divider").fill("75");
  await shot("compare");
  await el("closeCompare").click();
  await el("map").click();
  await el("atlas").waitFor();
  await shot("map");
  await page.locator("#places button").nth(2).click();
  assert.equal(await el("label").textContent(),"School Lane");
  await el("map").click();
  await el("plan").click({position:{x:52,y:44}});
  await el("atlas").waitFor({state:"hidden"});
  await el("help").click();
  await el("instructions").waitFor();
  await el("closeHelp").click();
  await el("home").click();
  if(mobile){
    const cdp=await page.context().newCDPSession(page);
    const p=await el("forward").boundingBox();
    await move(()=>cdp.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:p.x+p.width/2,y:p.y+p.height/2}]}));
    await cdp.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  }else{
    await move(()=>page.keyboard.down("w"));
    await page.keyboard.up("w");
    await page.keyboard.press("h");
    await el("home").waitFor({state:"hidden"});
    await page.keyboard.press("h");
    await el("home").waitFor();
  }
  assert.deepEqual(failures,[]);
  await page.close();
}
try{await run(false);await run(true)}finally{await browser.close()}
