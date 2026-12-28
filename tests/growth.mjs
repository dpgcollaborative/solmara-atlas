import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {readFile} from "node:fs/promises";
import {runInNewContext,Script} from "node:vm";

const source=await readFile(new URL("../scripts/growth_view.html",import.meta.url),"utf8");
const clock=source.match(/<script id="clock">([\s\S]*?)<\/script>/)[1];
new Script(clock+"\n"+source.match(/<script>([\s\S]*?)<\/script>/)[1]);
const {state,roadState,matchPlace,routeLength,historySummary,roofKey}=runInNewContext(clock+";({state,roadState,matchPlace,routeLength,historySummary,roofKey})");
assert.equal(state(1950,1960,1949),"absent");
assert.equal(state(1949,1979,1949),"earlier");
assert.equal(state(1949,1979,1979),"standing");
assert.equal(roadState("lane",1970,1990,1969),"absent");
assert.equal(roadState("lane",1970,1990,1979),"path");
assert.equal(roadState("lane",1970,1990,1990),"lane");
assert.equal(roadState("path",1970,null,2026),"path");
assert.equal(source.split("/*GROWTH_CATALOG*/null").length,2);
const luryr={name:"Luryr",district:"Brenholm",commune:"Fenyr"};
for(const query of ["","  lUryR ","LC-010304-05","fenyr","Brenholm"])assert.ok(matchPlace("LC-010304-05",luryr,query));
assert.ok(!matchPlace("LC-010304-05",luryr,"ST-0907"));
assert.equal(routeLength(0),"0 m");
assert.equal(routeLength(34.85),"35 m");
assert.equal(routeLength(1234),"1.2 km");
const plots=[
 ["home",[],null,1962,1995,null,"home",1,null,0,"anchor",null],
 ["store",[],null,1996,1996,null,"store",1,null,0,"anchor",null],
 ["neighbour",[],null,2018,2018,null,"home",1,null,0,"court",0]
];
assert.match(historySummary(plots,1949,null,true),/first site.*1962/);
assert.match(historySummary(plots,1979,1949,true),/1 earlier site/);
assert.match(historySummary(plots,1999,1979,true),/1 standing building\b/);
assert.match(historySummary(plots,2014,1999,false),/No new sites/);
assert.match(historySummary(plots,2026,2014,true),/1 later yard\b/);
assert.match(historySummary(plots,2026,2014,true),/foot/i);
const scene=[[...plots[0].slice(0,8),"metal",0,"anchor",null,[],"thatch",2010]];
assert.equal(roofKey(scene,1949).earlier,false);
assert.equal(roofKey(scene,1979).earlier,true);
assert.equal(roofKey(scene,1979).materials.size,0);
assert.deepEqual([...roofKey(scene,1999).materials],["thatch"]);
assert.deepEqual([...roofKey(scene,2026).materials],["metal"]);
assert.deepEqual([...roofKey(scene,2026).built],[1995]);
console.log("Site succession, routes, place filters and sparse histories checked");
if(process.argv[2]==="--unit")process.exit(0);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch();
try {
 const page=await browser.newPage({offline:true,viewport:{width:1440,height:940}});
 const errors=[];
 page.on("pageerror",e=>errors.push(e.message));
 page.on("request",r=>{if(r.resourceType()!=="document"||!r.url().startsWith("file:"))errors.push(r.url())});
 page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
 const el=id=>page.locator("#"+id);
 const save=async name=>{
   await page.waitForFunction(()=>!drawing);
   if(process.env.SOLMARA_VIEWS) await page.screenshot({path:resolve(process.env.SOLMARA_VIEWS,name+".png")});
 };
 const ready=async id=>page.waitForFunction(id=>document.body.dataset.ready===id&&!drawing,id);
 const file=pathToFileURL(resolve(process.argv[2])).href;
 await page.goto(file+"#ST-0012/2026/B-0012-05456");
 await ready("ST-0012");
 const national=await page.locator("#place option").count()===415;
 if(national){
 assert.equal(await page.locator("#place optgroup").count(),12);
 assert.equal(await page.locator("#place option").count(),415);
 assert.equal(new Set(await page.locator("#place option").evaluateAll(els=>els.map(e=>e.value))).size,415);
 assert.match(await el("era").innerText(),/G2/);
 }else{
   assert.equal(await page.locator("#place option").count(),6);
   assert.match(await el("era").innerText(),/G1/);
 }
 assert.equal(await el("name").textContent(),"B-0012-05456");
 assert.equal(await el("card").isVisible(),true);
 await el("close").click();
 assert.ok(page.url().endsWith("#ST-0012/2026"));
 for(const [id,name,count] of [["ST-0907","Marovel",824],["ST-0904","Orvan",186],["ST-0739","Pyr",752],["ST-0516","Marindi",10099],["ST-0649","Navaro",36484],["ST-0012","Eastmere",15063]]){
   await el("place").selectOption(id);
   await ready(id);
   await save(name);
   let last=0;
   for(const year of [1949,1979,1999,2014,2026]){
     await el("y"+year).click();
     const n=Number((await el("sites").innerText()).replaceAll(",",""));
     assert.ok(n>last,name+" "+year);
     last=n;
     if(name==="Marovel"&&year===1949)await save("Founding");
     if(year===1949||year===2014&&name==="Marindi"){
       assert.match(await el("legend").innerText(),/Earlier site/);
       await el("colour").click();
       assert.match(await el("legend").innerText(),/Earlier site/);
       await el("colour").click();
     }
   }
   assert.equal(last,count);
   if(name==="Eastmere"){
      await el("search").fill("B-0012-05456");
      await page.locator("#hits button").first().click();
      assert.ok(page.url().endsWith("#ST-0012/2026/B-0012-05456"));
      assert.equal(await page.evaluate(()=>data.plots[selected][2]!==null),true,"The new office should differ from its clipped predecessor");
      await el("minus").click();
      await el("minus").click();
      await save("BayStreet");
      await el("close").click();
   }
   assert.equal(await el("uplands").isVisible(),name==="Orvan");
   if(name==="Orvan"){
     await el("uplands").locator("summary").click();
     await el("night").fill("11");
     assert.match(await el("distribution").innerText(),/4 in the village.*1 at the field house/);
     await el("movement").selectOption("shift");
     await el("night").fill("17");
     assert.match(await el("distribution").innerText(),/1 at the old site.*21 at the new site/);
     assert.match(await el("gardens").innerText(),/2 cultivated.*1 recorded/);
     await save("Uplands");
     await el("y2014").click();
     assert.ok(await el("uplands").isHidden());
     await el("y2026").click();
     await el("uplands").locator("summary").click();
   }
   await el("compare").click();
   await el("swipe").waitFor();
   if(name==="Marovel")await save("Compare");
   await el("compare").click();
   await el("example").click();
   await el("card").waitFor();
   if(name==="Marovel"){
     await el("colour").click();
     await save("Yard");
     await el("colour").click();
   }
   await el("showWalk").click();
   assert.match(await el("card").innerText(),/network/);
   await el("fit").click();
   await el("near").click();
   if(name==="Orvan")await save("Detail");
 }
 const filter=el("placeFilter");
 if(national){
 await filter.fill("no-such-settlement");
 assert.ok(await el("place").isDisabled());
 assert.match(await el("matchCount").innerText(),/No matches/);
 await filter.press("Escape");
 assert.equal(await el("place").inputValue(),"ST-0012");
 for(const [id,name,count] of [["ST-0272","Vestrel",6426],["ST-0692","Odrena",1155],["LC-010304-05","Luryr",4]]){
   await filter.fill(id==="ST-0692"?"odrEna":id.toLowerCase());
   await filter.press("Enter");
   await ready(id);
   assert.equal(await filter.inputValue(),"");
   assert.equal(await el("place").inputValue(),id);
   assert.match(await el("title").innerText(),new RegExp(name));
   assert.match(await el("context").innerText(),/2026.*residents.*households/);
   assert.equal(await el("headline").innerText(),await page.evaluate(()=>catalog[key].style));
   assert.equal(Number((await el("sites").innerText()).replaceAll(",","")),count);
   const current=await el("story").innerText();
   await save(name);
   await el("y1949").click();
   assert.notEqual(await el("story").innerText(),current);
   assert.equal(await el("empty").isVisible(),await el("sites").innerText()==="0");
   await el("y2026").click();
   await el("near").click();
   assert.ok(await page.evaluate(()=>data.plots.some(p=>Math.abs(X(center(p.box)[0])-width/2)<width/2&&Math.abs(Y(center(p.box)[1])-height/2)<height/2)));
   await el("fit").click();
   assert.equal(await el("example").isVisible(),await page.evaluate(()=>data.plots.some(p=>p[6]!=="store"&&p[11]!=null)));
   if(await page.evaluate(()=>catalog[key].foot))assert.doesNotMatch(await el("legend").innerText(),/Lane/);
 }
 const building=await page.evaluate(()=>data.plots.find(p=>p.visit)[0]);
 await page.goto(file+"#LC-010304-05/2026/"+building);
 await page.waitForFunction(b=>document.querySelector("#name").textContent===b&&document.body.dataset.ready==="LC-010304-05",building);
 assert.equal(await el("card").isVisible(),true);
 await el("showWalk").click();
 assert.match(await el("card").innerText(),/network/);
 }
 await el("place").selectOption("ST-0516");await ready("ST-0516");
 await el("search").fill("6 Orchard Lane");
 assert.equal(await page.locator("#hits button").count(),1);
 await page.locator("#hits button").first().click();
 assert.match(await el("card").innerText(),/6 Orchard Lane/);
 await el("y1949").click();
 assert.ok(await el("showWalk").isHidden());
 await el("play").click();
 await page.waitForFunction(()=>document.querySelector("#y1979").getAttribute("aria-pressed")==="true");
 await el("play").click();
 assert.equal(await el("play").getAttribute("aria-label"),"Play history");
 await page.setViewportSize({width:390,height:844});
 if(national){
 await filter.fill("Fenyr");
 await el("place").selectOption("LC-010304-05");await ready("LC-010304-05");
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
 assert.equal(await page.locator("#place option").count(),415);
 assert.equal(await el("card").isHidden(),true);
 }
 await el("place").selectOption("ST-0904");await ready("ST-0904");
 await el("y1999").click();await save("Mobile");
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
 await page.reload();await ready("ST-0904");
 assert.equal(await el("y1999").getAttribute("aria-pressed"),"true");
 if(national){
   const checked=await page.evaluate(async()=>{
     let count=0;
     for(const id of Object.keys(catalog)){
       await load(id,2026);
       if(document.body.dataset.ready!==id||!data.bounds.every(Number.isFinite)||!data.visits.length)throw Error(id);
       for(const y of years){
         chooseYear(y);draw();
         if(!Number.isFinite(zoom)||zoom<=0||!document.querySelector("#sites").textContent)throw Error(id+"/"+y);
         count++;
       }
     }
     return count;
   });
   assert.equal(checked,2075);
   console.log("415 choices, 2,075 snapshots, sparse histories and place filters passed");
 }
 assert.deepEqual(errors,[]);
 console.log("Pilot histories, comparisons, routes, deep links, mobile and reload passed offline");
} finally {await browser.close()}
