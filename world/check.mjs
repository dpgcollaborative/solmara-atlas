import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";
const url=process.argv[2]?pathToFileURL(process.argv[2]):new URL("index.html",import.meta.url);
const extended=process.argv[3]==="--region";
await stat(url);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const failures=[];
async function run(mobile){
  const viewport=mobile?{width:390,height:844}:{width:1440,height:900};
  const page=await browser.newPage({viewport,hasTouch:mobile,isMobile:mobile});
  page.setDefaultTimeout(extended?40000:20000);
  const at=()=>page.evaluate(()=>window.marindiWorld.inspect());
  const profile=async location=>{
    if(!process.env.SOLMARA_PROFILE)return;
    const result=await page.evaluate(async()=>{
      const read=()=>window.marindiWorld.inspect();
      const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
      for(let i=0;i<15;i++)await frame();
      const times=[],initial=read();
      let prev=await frame(),start=prev;
      while(prev-start<2000){
        const now=await frame();
        times.push(now-prev);
        prev=now;
      }
      const final=read();
      times.sort((a,b)=>a-b);
      return {elapsed:Math.round(prev-start),frames:final.frames-initial.frames-1,
        p95:Math.round(times[Math.floor(.95*times.length)]),draws:final.draws,triangles:final.triangles,
        quality:final.quality,nearTiles:final.nearTiles};
    });
    console.log("Profile",mobile?"phone viewport":"desktop",location,JSON.stringify(result));
    assert.ok(result.frames>0);
  };
  const el=id=>page.locator("#"+id);
  page.on("pageerror",e=>{failures.push(e.message);console.error(e.stack?.slice(0,1000))});
  page.on("requestfailed",r=>failures.push(r.url().slice(0,96)));
  page.on("request",r=>{if(/^https?:/.test(r.url()))failures.push("remote request")});
  page.on("console",m=>{if(m.type()==="error"){failures.push(m.text().slice(0,600));console.error(m.text().slice(0,600))}});
  const shot=async label=>{
    if(extended){
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      await page.waitForFunction(()=>marindiWorld.inspect().pending===0);
    }
    if(process.env.SOLMARA_VIEWS)await page.screenshot({path:process.env.SOLMARA_VIEWS+"/"+(mobile?"phone-":"")+label+".png"});
  };
  const time=Date.now();
  await page.goto(url.href);
  await page.waitForFunction(()=>window.marindiWorld?.ready||document.querySelector("#error")?.textContent.length);
  assert.deepEqual(failures,[]);
  assert.equal(await el("error").textContent(),"");
  console.log(mobile?"Phone":"Desktop",Date.now()-time,"ms",JSON.stringify(await at()));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await shot("air");
  await profile("aerial");
  const first=await at();
  assert.ok(["2026.8","2026.8-G2"].includes(first.edition));
  assert.equal(first.doors,extended?8449:first.edition==="2026.8"?895:1050);
  assert.equal(first.buildings,extended?9487:first.edition==="2026.8"?1332:1578);
  if(extended){
    assert.ok(first.x>1100);
    assert.match(await el("district").textContent(),/9 KM²/);
    if(!mobile){
      await page.mouse.click(852,614);
      await page.waitForFunction(()=>!document.getElementById("destination").hidden,{},{timeout:3500});
      assert.match(await el("profile").textContent(),/roof/i);
      assert.ok((await el("endpoint").textContent()).length>3);
      await shot("roof");
      await el("close").click();
    }
    await el("map").click();
    await el("find").fill("HF-002");
    await page.locator("#matches button").first().click();
    assert.equal((await at()).mode,"walk");
    assert.ok((await at()).z< -820);
    await shot("hospital");
    assert.ok((await at()).evicted>0);
    await el("map").click();
    await el("find").fill("4 Orchard Lane");
    await page.locator("#matches .directions").first().click();
    assert.match(await el("marked").textContent(),/gate/i);
    await el("closer").click();
    await shot("directions");
    await el("further").click();
    await page.locator('[data-transport="drive"]').click();
    assert.ok(await el("follow").isEnabled());
    assert.match(await el("marked").textContent(),/street/);
    await page.locator('[data-transport="bike"]').click();
    assert.ok(await el("follow").isEnabled());
    await el("follow").click();
    assert.equal((await at()).mode,"bike");
    assert.equal((await at()).journey,"custom");
    await el("leave").click();
    await el("map").click();
    await page.locator('[data-spot="bend"]').click();
    await shot("bend");
    for(const [name,mode] of [["valley","drive"],["hospital","bike"]]){
      await el("routes").click();
      await page.locator('[data-tour="'+name+'"]').click();
      await el("pause").click();
      const positions=[];
      for(const q of [.02,.37,.69,.97]){
        await el("scrub").evaluate((e,q)=>{e.value=q;e.dispatchEvent(new Event("input"))},q);
        await page.waitForFunction(t=>{const s=marindiWorld.inspect();return !s.pending&&Math.abs(t-s.progress)<.0002},q);
        const s=await at();
        assert.equal(s.mode,name==="hospital"&&q===.97?"walk":mode);
        assert.ok(s.resident>0&&s.resident<=48);
        positions.push(s);
        if(q===.37||q===.97)await shot(name+"-"+Math.round(q*100));
      }
      assert.ok(positions.at(-1).loaded>positions[0].loaded);
      if(name==="valley")assert.ok(positions[0].x>1300&&positions.at(-1).x<130);
      else{
        assert.ok(positions[0].x< -395&&positions.at(-1).z< -750);
        await el("scrub").evaluate(e=>{e.value=1;e.dispatchEvent(new Event("input"))});
        const end=await at();
        assert.ok(Math.hypot(end.x-547.68,end.z+831.82)<.05);
        await shot("arrival");
      }
      if(name==="valley"&&process.env.SOLMARA_PROFILE){
        await el("scrub").evaluate(e=>{e.value=.32;e.dispatchEvent(new Event("input"))});
        await el("pause").click();
        await profile("driving");
        assert.ok((await at()).progress>.33);
      }
      await el("leave").click();
    }
    await page.goto(url.href+"#door/D-0486-09820");
    await page.waitForFunction(()=>marindiWorld.inspect().mode==="walk"&&Math.max(Math.abs(marindiWorld.inspect().x),Math.abs(marindiWorld.inspect().z))>1000);
    await page.goto(url.href+"#air");
    await page.waitForFunction(()=>marindiWorld.inspect().mode==="fly");
  }
  if(process.env.SOLMARA_KIT)assert.equal(first.bays,21);
  await el("tour").click();
  await page.waitForFunction(()=>marindiWorld.inspect().progress>.003);
  await el("pause").click();
  const scrub=async q=>{
    await el("scrub").evaluate((e,q)=>{e.value=q;e.dispatchEvent(new Event("input"))},q);
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
  };
  await scrub(.88);
  assert.ok((await at()).z<20);
  await scrub(1);
  await shot("stall");
  await el("leave").click();
  await el("map").click();
  await el("find").fill("4 Orchard Lane");
  await page.locator("#matches button").first().click();
  await page.waitForFunction(()=>marindiWorld.inspect().x< -430);
  await shot("door");
  await el("sound").click();
  await page.waitForFunction(()=>marindiWorld.inspect().audio==="running");
  await el("sound").click();
  for(const id of ["sunset","rain","day"]){
    await el("weather").click();await el(id).click();
    await page.waitForFunction(id=>marindiWorld.inspect().weather===id,id);
    if(id!=="day")await shot(id);
  }
  await el("map").click();await el("find").fill("");
  await shot("map");
  await page.locator('[data-spot="orchard"]').click();
  await shot("orchard");
  await profile("orchard");
  const start=await at();
  if(!mobile){
    await page.keyboard.down("w");
    await page.waitForFunction(x=>marindiWorld.inspect().x>x+.1,start.x);
    await page.keyboard.up("w");
  }else{
    const box=await el("forward").boundingBox();
    assert.ok(box);
    const cdp=await page.context().newCDPSession(page);
    await cdp.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:box.x+box.width/2,y:box.y+box.height/2}]});
    await page.waitForFunction(x=>marindiWorld.inspect().x>x+.05,start.x);
    await cdp.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    await page.waitForFunction(()=>marindiWorld.inspect().speed===0);
    await cdp.detach();
  }
  for(const mode of ["bike","drive","fly","walk"]){
    await page.locator('[data-mode="'+mode+'"]').click();
    assert.equal((await at()).mode,mode);
  }
  if(!mobile){
    for(const id of ["ride","drive","walk","crossing","orchard"]){
      await el("routes").click();
      await page.locator('[data-tour="'+id+'"]').click();
      await el("pause").click();
      await scrub(.24);
      await shot("route-"+id);
      await el("leave").click();
    }
    for(const id of ["bridge","square","stall",...(first.bays?["bay"]:[]),"air"]){
      await el("map").click();await page.locator('[data-spot="'+id+'"]').click();await shot(id);
      if(id==="square")await profile("square");
    }
    await page.keyboard.press("h");
    await shot("clean");
    await page.keyboard.press("h");
    await el("map").click();
    const box=await el("full").boundingBox();
    await page.mouse.click(box.x+box.width*.5,box.y+box.height*.55);
    assert.ok(await el("follow").isEnabled());
    await el("follow").click();
    assert.equal((await at()).journey,"custom");
    await el("leave").click();
    await el("map").click();
    await page.mouse.click(box.x+box.width*.3,box.y+box.height*.5);
    await el("go").click();
    assert.ok((await at()).x<0);
    await page.goto(url.href+"#orchard");
    await page.waitForFunction(()=>marindiWorld.inspect().x< -449);
    await page.goto(url.href+"#ST-0516/D-0516-10584");
    await page.waitForFunction(()=>document.querySelector("#place").textContent==="4 Orchard Lane");
    assert.ok((await at()).x> -442);
  }
  assert.deepEqual(failures,[]);
  console.log(mobile?"Phone passed":"Desktop passed",JSON.stringify(await at()));
  await page.close();
}
try{await run(false);await run(true)}finally{await browser.close()}
