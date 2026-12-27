import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const dir=resolve(process.argv[2]||"data/reference");
const read=async path=>JSON.parse(await readFile(resolve(dir,path),"utf8"));
const access=await read("walk.json");
const care=await read("studies/care/summary.json");
const barriers=await read("studies/barriers/audit.json");
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const errors=[];
try {
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:940},reducedMotion:"reduce"});
  page.on("pageerror",error=>errors.push(error.message));
  page.on("requestfailed",r=>errors.push(r.url()));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  page.setDefaultTimeout(7500);
  const el=id=>page.locator("#"+id);
  const text=id=>el(id).innerText();
  const select=(id,value)=>el(id).selectOption(value);
  async function open(path){
    await page.goto(pathToFileURL(resolve(dir,path)).href);
    assert.deepEqual(errors,[]);
  }
  async function expectValue(id,value){
    const s=await text(id);
    assert.ok(s.includes(value.toLocaleString("en-US")),id+" "+s+" expected "+value);
  }
  async function save(label){
    await page.waitForFunction(()=>{const c=document.querySelector("canvas");
      return !c||c.dataset.ready==="yes"&&c.width===Math.round(c.clientWidth*devicePixelRatio)&&c.height===Math.round(c.clientHeight*devicePixelRatio)});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    assert.deepEqual(errors,[]);
    if(process.env.SOLMARA_VIEWS)await page.screenshot({path:resolve(process.env.SOLMARA_VIEWS,label+".png"),fullPage:true});
  }
  await open("Access.html");
  assert.equal(await page.locator("#origin option").count(),415);
  await expectValue("firstMile",access.rainy.national.within60.minutes);
  await save("Weighted");
  await select("scenario","dry_mixed");
  await expectValue("firstMile",access.dry.national.within60.minutes);
  await open("Crossings.html");
  await select("asset","FR-02");
  await expectValue("cut",10218);
  await save("Pyr-ferry");
  await select("asset","FR-01");
  await expectValue("cut",8376);
  for(const name of ["Simulations","cartography/Simulations"]){
    await open(name+".html");
    assert.equal(await page.locator("#place option").count(),415);
    await expectValue("metric",467.6);
    await el("radio").click();
    await expectValue("metric",94);
    await el("water").click();
    await expectValue("metric",83);
    await el("care").click();
    await expectValue("metric",care.results.named.rainy_drive.served);
    await expectValue("foot",barriers.scenarios.named.rainy_drive.screened);
    await select("layout","max_60");
    await expectValue("metric",care.results.max_60.rainy_drive.served);
    await expectValue("insight",care.results.max_60.rainy_drive.allocation_gap);
    await el("routes").click();
    await select("scenario","expanded");
    await expectValue("metric",226848);
    await el("pair").click();
    await expectValue("metric",43911);
    await expectValue("insight",104824);
    await save(name.startsWith("cartography")?"Regional-chart":"Closures");
  }
  console.log("Weighted journeys, ferries and both G2 scenario maps agree with the national tables.");
}finally{await browser.close()}
