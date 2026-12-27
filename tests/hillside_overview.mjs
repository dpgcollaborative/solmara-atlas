import assert from "node:assert/strict";
import {resolve} from "node:path";
import {readFile,stat} from "node:fs/promises";
import {pathToFileURL,fileURLToPath} from "node:url";
const root=resolve(process.argv[2]||"data/hillside");
const url=pathToFileURL(resolve(root,"Country.html")).href;
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const sources=await readFile(resolve(root,"walks/places.csv"),"utf8");
const [fields,...rows]=sources.trim().split(/\r?\n/).map(l=>l.split(","));
const places=rows.map(row=>Object.fromEntries(fields.map((f,i)=>[f,row[i]])));
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const failures=[];
try {
 const p=await browser.newPage({viewport:{width:1480,height:990}});
 p.setDefaultTimeout(7500);
 p.on("pageerror",e=>failures.push(e.message));
 p.on("requestfailed",r=>failures.push(r.url()));
 p.on("request",r=>{if(/^https?:/.test(r.url()))failures.push(r.url())});
 p.on("console",m=>{if(m.type()==="error")failures.push(m.text())});
 const el=s=>p.locator(s);
 const shot=async label=>{
   await p.evaluate(async()=>{
     await document.fonts.ready;
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   });
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   assert.deepEqual(failures,[]);
   if(process.env.SOLMARA_VIEWS)await p.screenshot({path:resolve(process.env.SOLMARA_VIEWS,label+".png"),animations:"disabled",fullPage:true});
 };
 const count=async sel=>Number((await el("#"+sel).innerText()).replaceAll(",",""));
 await p.goto(url);
 assert.equal(await el("#map circle[data-id]").count(),415);
 assert.equal(await el("#place option").count(),416);
 assert.equal(await count("residents"),1318200);
 assert.equal(await count("dry"),823028);
 assert.equal(await count("rainy"),549522);
 await shot("Country");
 for (const link of await el("a[href]").evaluateAll(anchors=>anchors.map(a=>a.href))){
   const file=fileURLToPath(link);
   assert.ok(file.startsWith(root+"/"),link);
   await stat(file);
 }
 const series=await p.evaluate(()=>{
   return JSON.parse(document.querySelector("#data").textContent).places.map(r=>[r.id,r.residents,r.dry,r.rainy]);
 });
 const expect=places.map(r=>[r.place_id,+r.residents,+r.dry_within_hour,+r.rainy_within_hour]);
 assert.deepEqual(series.sort(),expect.sort());
 for (const id of ["ST-0516","ST-0739","ST-0012","ST-0649","ST-0907","ST-0904"]){
    await el("#place").selectOption(id);
    await p.waitForFunction(id=>document.querySelector("#addresses").getAttribute("href")==="addresses/Addresses.html#"+id,id);
    const row=places.find(t=>t.place_id===id);
    assert.equal(await count("dry"),+row.dry_within_hour);
    assert.equal(await count("rainy"),+row.rainy_within_hour);
 }
 await p.goto(url+"#ST-0516");
 await p.waitForFunction(()=>document.querySelector("#place").value==="ST-0516");
 await el("#reset").click();
 await p.waitForFunction(()=>document.querySelector("#place").value==="");
 assert.equal(await count("residents"),1318200);
 await el("#search").fill("Orvan");
 assert.ok(await el("#place option").count()<416);
 await el("#place").selectOption("ST-0904");
 await p.waitForFunction(()=>document.querySelector("#name").textContent==="Orvan");
 await shot("Orvan");
 await el("#browse").click();
 assert.equal(new URL(p.url()).hash,"#ST-0904");
 assert.equal(await el("#place").inputValue(),"ST-0904");
 await el("#reset").click();
 await el('#map circle[data-id="ST-0739"]').click();
 await p.waitForFunction(()=>document.querySelector("#place").value==="ST-0739");
 await p.setViewportSize({width:390,height:844});
 await shot("Phone-Pyr");
 await el("#reset").click();
 await shot("Phone-Country");
 await p.goto(url+"#LC-040303-01");
 await p.waitForFunction(()=>document.querySelector("#place").value==="LC-040303-01");
 assert.match(await el("#name").textContent(),/Alvindi/);
 await el("#addresses").click();
 await p.waitForURL(/Addresses.html#LC-040303-01/);
 assert.deepEqual(failures,[]);
 console.log("Country overview offline, 415 population and route joins, map selection, search, reset, deep links, mobile.");
} finally {await browser.close()}
