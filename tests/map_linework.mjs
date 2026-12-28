import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
const entry=resolve(process.argv[2]||"data/cartography/Linework.html");
await stat(entry);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch();
const errors=[];
const shots=process.env.SOLMARA_VIEWS;
try{
  const page=await browser.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
  page.setDefaultTimeout(7500);
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("requestfailed",r=>errors.push(r.url()));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  const el=id=>page.locator("#"+id);
  const scene=s=>page.locator('[data-place="'+s+'"]');
  async function stable(){
    await page.waitForFunction(()=>{const c=document.querySelector("#map");return c?.dataset.ready==="yes"&&
      c.width===Math.round(c.clientWidth*devicePixelRatio)&&c.height===Math.round(c.clientHeight*devicePixelRatio)});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  }
  async function save(s){
    await stable();
    const m=await el("map").boundingBox();
    assert.ok(m.width>300&&m.height>340);
    assert.ok(await el("distance").innerText());
    const pixels=await el("map").evaluate(el=>{
      const c=el.getContext("2d"),a=c.getImageData(0,0,el.width,el.height).data;
      let dark=0;
      for(let k=0;k<a.length;k+=40)if(a[k]<128&&a[k+1]<142&&a[k+2]<135)dark++;
      return dark;
    });
    assert.ok(pixels>28,"Expected visible land and linework in "+s+" but counted "+pixels+" dark samples");
    if(shots)await page.screenshot({path:resolve(shots,s+".png"),fullPage:true});
  }
  await page.goto(pathToFileURL(entry).href);
  await save("coast");
  assert.deepEqual(errors,[]);
  assert.equal(await page.locator("#find option:not([disabled])").count(),415);
  assert.match(await page.locator("#find option:checked").innerText({timeout:800}),/415 places/);
  await el("compare").click();
  await save("compare");
  const box=await el("divider").boundingBox();
  await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
  await page.mouse.down();await page.mouse.move(870,360,{steps:5});await page.mouse.up();await stable();
  assert.ok(Math.abs(parseInt(await el("divider").getAttribute("aria-valuenow"))-60)<=2);
  await el("divider").press("ArrowLeft");await stable();
  assert.ok(+await el("divider").getAttribute("aria-valuenow")<60);
  await el("reference").click();
  await save("reference");
  const before=await el("map").screenshot();
  await el("refined").click();await stable();
  assert.equal(before.equals(await el("map").screenshot()),false);
  for(const key of ["nor","pyr","marindi","valley","orvan","country"]){
    await scene(key).click();
    assert.equal(await scene(key).getAttribute("aria-pressed"),"true");
    await save(key);
    if(key==="nor"||key==="marindi"){
      await el("compare").click();
      await save(key+"-split");
      await el("refined").click();await stable();
    }
  }
  const scale=await el("distance").innerText();
  await el("plus").click();await el("plus").click();await el("plus").click();await stable();
  assert.notEqual(await el("distance").innerText(),scale);
  await el("layers").click();
  await el("borders").check();
  await el("roads").uncheck();await el("rivers").uncheck();
  await el("layers").click();
  await scene("country").click();await save("borders");
  await el("layers").click();
  await el("find").selectOption("ST-0516");
  await stable();await save("marindi-centre");
  assert.equal(await el("sceneTitle").innerText(),"Marindi");
  const location=await el("location").innerText();
  await el("map").press("ArrowLeft");await stable();
  assert.notEqual(await el("location").innerText(),location);
  await el("map").press("ArrowRight");await stable();
  assert.equal(await el("location").innerText(),location);
  await el("notes").click();
  assert.ok(await page.locator("dialog").isVisible());
  await page.keyboard.press("Escape");
  await el("layers").click();
  await el("borders").uncheck();await el("roads").check();await el("rivers").check();
  await el("layers").click();await save("marindi-streets");
  await el("layers").click();await el("tracing").check();
  await el("layers").click();
  await scene("nor").click();await save("trace");
  await el("layers").click();await el("tracing").uncheck();await el("layers").click();
  await page.setViewportSize({width:390,height:844});await stable();
  await page.goto(pathToFileURL(entry).href+"#pyr");
  await page.waitForFunction(()=>document.querySelector('[data-place=pyr]').getAttribute("aria-pressed")==="true");
  await el("compare").click();
  await save("pyr-phone");
  await el("layers").click();
  await save("phone-settings");
  assert.deepEqual(errors,[]);
  console.log("Verified the 415-place index, scene navigation, reference, refined and swipe modes, layers, zoom and phone resize without web requests.");
}finally{await browser.close()}
