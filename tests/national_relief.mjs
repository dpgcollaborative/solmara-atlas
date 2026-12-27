// Validate the national terrain explorer offline using the same browser as the Atlas.
import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";
const file=resolve(process.argv[2]||"data/national/Relief.html");
await stat(file);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch();
const errors=[];
try {
  const page=await browser.newPage({viewport:{width:1440,height:940},reducedMotion:"reduce"});
  page.on("pageerror",e=>errors.push(e.message));
  page.on("requestfailed",r=>errors.push(r.url()));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
  page.setDefaultTimeout(16000);
  await page.goto(pathToFileURL(file).href);
  const el=id=>page.locator("#"+id);
  const select=(id,v)=>el(id).selectOption(v);
  const shot=async name=>{
    if(process.env.SOLMARA_VIEWS) await page.screenshot({path:resolve(process.env.SOLMARA_VIEWS,"relief-"+name+".png"),fullPage:true});
  };
  const rendered=async scene=>{
    await page.waitForFunction(s=>document.querySelector("#surface").dataset.scene===s,scene);
    await page.evaluate(()=>new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(()=>res()))));
    assert.deepEqual(errors,[]);
  };
  await rendered("national");
  await shot("country");
  await el("top").click();
  await rendered("national");
  await shot("plan");
  await el("home").click();
  await select("scene","marindi");
  await rendered("marindi");
  await select("anchor","MK-001");
  await rendered("marindi");
  assert.match(await el("elevation").innerText(),/\d/);
  await shot("market");
  await select("scene","orvan");
  await rendered("orvan");
  await select("anchor","ST-0904");
  await rendered("orvan");
  await shot("uplands");
  await el("exaggeration").focus();
  await page.keyboard.press("Home");
  assert.equal(await el("exaggeration").inputValue(),"1");
  await el("zoomIn").click();
  await el("zoomOut").click();
  for(const name of ["water","labels"]){
    const checked=await el(name).isChecked();
    await el(name).setChecked(!checked);
    await el(name).setChecked(checked);
  }
  await el("home").click();
  await rendered("orvan");
  const box=await el("surface").boundingBox();
  await page.mouse.click(box.x+box.width*.5,box.y+box.height*.48);
  await rendered("orvan");
  assert.match(await el("elevation").innerText(),/\d/);
  await page.setViewportSize({width:390,height:844});
  await rendered("orvan");
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
  await shot("phone");
  assert.deepEqual(errors,[]);
  console.log("Relief meshes, terrain controls, labels, anchors and responsive layout passed offline");
}finally{await browser.close()}
