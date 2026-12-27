// Pass the complete reference folder. Run with the network disabled.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";

const root=resolve(process.argv[2]||"data/reference");
const base=resolve(root,"addresses");
const url=pathToFileURL(resolve(base,"Addresses.html")).href;
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const errors=[];
try {
  const page=await browser.newPage({viewport:{width:1440,height:940},offline:true});
  page.setDefaultTimeout(20000);
  page.on("pageerror",error=>errors.push(error.message));
  page.on("requestfailed",request=>errors.push(request.url()));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
  const el=sel=>page.locator(sel);
  async function visit(place,door) {
    await page.goto(url+"#"+place+"/"+door);
    await page.waitForFunction(([place,door])=>document.querySelector("#record").dataset.place===place &&
      document.querySelector("#entrance").value===door,[place,door]);
    assert.deepEqual(errors,[]);
  }
  await page.goto(url);
  await page.waitForFunction(()=>document.querySelector("#unit").value==="Stall 12");
  assert.match(await page.title(),/2026\.8-A4.*2026\.8-H3/);
  assert.equal(await el("#place option").count(),415);
  assert.match(await el("#stepsNote").innerText(),/Steps on local lanes are unknown/);
  await el("#route").click();
  assert.ok(await el("#key").isVisible());
  await el("#example").selectOption("orchard");
  await page.waitForFunction(()=>document.querySelector("#address").textContent==="6 Orchard Lane");
  const sites=JSON.parse(await readFile(resolve(root,"terraces/terraces.json"),"utf8"));
  for (const [building,info] of Object.entries(sites.sites)) {
    await visit(info.place_id,info.door_id);
    const notes=await el("#notes").innerText();
    assert.match(notes,/Modelled terrace/);
    const split=sites.split?.[building];
    if (split) {
      assert.ok(notes.includes(split.internal_risers+" internal steps"));
      assert.ok(notes.includes(split.rear_m.toFixed(2)+" m"));
      assert.doesNotMatch(notes,/on a level pad/);
    } else assert.match(notes,/on a level pad/);
  }
  const place="ST-0516";
  const packed=(await readFile(resolve(base,"places",place+".js"),"utf8")).split('"')[3];
  const {doors}=JSON.parse(gunzipSync(Buffer.from(packed,"base64")));
  const labels=new Set(doors.map(d=>d.label));
  const door=doors.find(d=>d.historic?.some(a=>!labels.has(a)&&/^\d+ /.test(a)));
  assert.ok(door,"Marindi should have a historic numbered address");
  const old=door.historic.find(a=>!labels.has(a)&&/^\d+ /.test(a));
  await visit(place,door.id);
  await page.setViewportSize({width:390,height:844});
  await el("#query").fill(old);
  const hits=el("#results button").filter({hasText:door.label}).filter({hasText:"Historic"});
  await hits.first().click();
  assert.equal(await el("#address").innerText(),door.label);
  assert.match(await el("#notes").innerText(),/Historic/);
  assert.ok((await el("#notes").innerText()).includes(old));
  assert.ok(!(await el("#written").textContent()).split("\n").includes(old));
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.setViewportSize({width:1440,height:940});
  await page.goto(pathToFileURL(resolve(root,"Growth.html")).href+"#ST-0516/2026");
  await page.waitForFunction(()=>document.body.dataset.ready==="ST-0516");
  await el("#search").fill("D-0516-10936");
  await el("#hits button").first().click();
  assert.match(await el("#card").innerText(),/31 m to the network/);
  assert.equal(await el("#currentDoor").getAttribute("href"),"addresses/Addresses.html#ST-0516/D-0516-10936");
  await el("#currentDoor").click();
  await page.waitForFunction(()=>document.querySelector("#entrance")?.value==="D-0516-10936");
  assert.match(await el("#distance").innerText(),/31 m/);
  assert.match(await el("#technical").textContent(),/100 m grid/);
  await visit("ST-0904","D-0904-100271");
  assert.match(await el("#technical").textContent(),/25 m grid/);
  await el("#example").selectOption("site-ST-0904");
  await el("#exercise").waitFor();
  assert.equal(await el("#pad option").count(),5);
  await el("#phase").selectOption("recovery");
  assert.match(await el("#scope").innerText(),/No residents are assigned/);
  await page.goto(pathToFileURL(resolve(root,"climate/Climate.html")).href);
  await el("#coast").click();
  assert.match(await el("#metric").innerText(),/32,943/);
  assert.match(await el("#rows").innerText(),/32,698/);
  assert.match(await el("#rows").innerText(),/Low-ground estimate from covered samples/);
  assert.match(await el("#rows").innerText(),/without sample coverage/);
  await el("#place").selectOption("ST-0649");
  assert.match(await el("#metric").innerText(),/8,113/);
  await el("#place").selectOption("all");
  await el("#storms").click();
  assert.match(await el("#metricLabel").innerText(),/hospital route/);
  await el("#climate").click();
  await page.setViewportSize({width:390,height:844});
  await page.waitForFunction(()=>document.querySelector("canvas").dataset.ready==="yes" && document.documentElement.scrollWidth<=innerWidth+1);
  assert.deepEqual(errors,[]);
  console.log("Offline A4, Market Square, Orchard Lane, S1, G2 address link, H3 shelter and C3 passed.");
} finally {
  await browser.close();
}
