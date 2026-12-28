import assert from "node:assert/strict";
import {resolve} from "node:path";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
const root=resolve(process.argv[2]||"data/hillside");
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const failures=[];
try {
 const p=await browser.newPage({viewport:{width:1480,height:1000}});
 p.setDefaultTimeout(7500);
 p.on("pageerror",e=>failures.push(e.message));
 p.on("requestfailed",r=>failures.push(r.url()));
 p.on("request",r=>{if(/^https?:/.test(r.url()))failures.push(r.url())});
 p.on("console",m=>{if(m.type()==="error")failures.push(m.text())});
 const shot=async label=>{
   await p.evaluate(async()=>{
     await document.fonts.ready;
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   });
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   assert.deepEqual(failures,[]);
   if(process.env.SOLMARA_VIEWS)await p.screenshot({path:resolve(process.env.SOLMARA_VIEWS,label+".png"),animations:"disabled",fullPage:true});
 };
 const el=s=>p.locator(s);
 const base=pathToFileURL(resolve(root,"index.html")).href;
 await p.goto(base+"#terraces/0");
 assert.match(await el(".release").textContent(),/2026\.8-S1/);
 const reg=JSON.parse(await readFile(resolve(root,"terraces/terraces.json"),"utf8"));
 for (const width of [1480,390]) {
  await p.setViewportSize({width,height:width>400?1000:844});
  let revised=0;
  for(let i=0;i<26;i++){
   await el("#choose").selectOption(String(i));
   const key=(await el("#kicker").textContent()).split("/").at(-1).trim();
   const s=reg.split[key],r=reg.sites[key];
   assert.ok(r,key);
   assert.equal(await el("#map .outdoor-riser").count(),r.steps,key);
   assert.match(await el("#details").innerText(),new RegExp(r.length_m.toFixed(1)+" m"));
   if(!s){
     assert.equal(await el("#section").count(),0);
     continue;
   }
   revised++;
   assert.equal(await el("#map .seam").count(),1,key);
   assert.equal(await el("#map .flight").count(),1,key);
   assert.ok((await el("#details").innerText()).includes(s.internal_risers+" internal"),key);
   if(key==="B-0115-103252")await shot("Plan-"+width);
   await el("#section").click();
   assert.equal(await el("#section").getAttribute("aria-pressed"),"true");
   assert.equal(await el("#map .rise").count(),s.internal_risers);
   const text=await el("#map").textContent();
   for(const z of [s.entry_m,s.rear_m])assert.ok(text.includes(z.toFixed(2)),key);
   const bad=await p.evaluate(()=>{
     const map=document.querySelector("#map").getBoundingClientRect();
     return [...document.querySelectorAll("#map text")].filter(t=>{
       const b=t.getBoundingClientRect();
       return b.left<map.left||b.right>map.right||b.top<map.top||b.bottom>map.bottom;
     }).map(t=>t.textContent);
   });
   assert.deepEqual(bad,[],key);
   if(key==="B-0115-103252"||i===0)await shot((i?"Onvera-":"Alvindi-")+width);
   await el("#section").click();
   assert.equal(await el("#map .seam").count(),1);
   if(width===1480){
     await el("#door").click();
     await p.waitForFunction(()=>document.querySelector("#notes")?.textContent.includes("Modelled terrace"));
     const notes=await el("#notes").innerText();
     assert.ok(notes.includes(s.rear_m.toFixed(2))&&notes.includes(s.internal_risers+" internal"),notes);
     assert.ok(notes.includes(r.max_wall_m.toFixed(2)),notes);
     if(i===0)await shot("Register");
     await p.goBack();
   }
  }
  assert.equal(revised,13);
 }
 assert.deepEqual(failures,[]);
 console.log("26 plans twice, 13 sections twice, 13 register joins, all offline.");
} finally {await browser.close()}
