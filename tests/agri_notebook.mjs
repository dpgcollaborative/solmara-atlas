import assert from "node:assert/strict";
import {stat} from "node:fs/promises";
import {pathToFileURL} from "node:url";

const entry = process.argv[2] ? pathToFileURL(process.argv[2]) : new URL("../data/agriculture/index.html",import.meta.url);
await stat(entry);
const {chromium} = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch();
const out = process.env.SOLMARA_VIEWS;
try {
  const page = await browser.newPage({viewport:{width:1440,height:940},reducedMotion:"reduce",offline:true});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("requestfailed", r => errors.push(r.url()));
  page.on("request", r => {if (!r.url().startsWith("file:")) errors.push(r.url());});
  await page.goto(entry.href);
  const check=async (id,match) => {
    await page.waitForFunction(([id,str])=>document.querySelector("#case").dataset.key===id &&
      document.querySelector("#case").textContent.includes(str),[id,match],{timeout:4000});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  };
  const show=async id=>page.locator('[data-case="'+id+'"]').click();
  const shot=async name=>{ if(out) await page.screenshot({path:out+"/"+name+".png",fullPage:true}); };
  const settled=()=>page.waitForFunction(()=>document.querySelector("canvas").width===Math.round(document.querySelector("canvas").clientWidth*devicePixelRatio));
  await check("challenge","C06");
  await settled();
  assert.match(await page.locator("#legend").innerText(),/Seasonal/);
  const old=await page.locator("canvas").evaluate(el=>el.toDataURL().length);
  await page.locator("#plus").click();
  assert.notEqual(await page.locator("canvas").evaluate(el=>el.toDataURL().length),old);
  await page.locator("#minus").click();
  await shot("Galel");
  await page.locator("#early").click();
  await check("challenge","C05");
  assert.doesNotMatch(await page.locator("#case").innerText(),/C06|18 Dec/);
  await show("amendment");await check("amendment","10,500");
  await page.locator("#current").click();await check("amendment","11,500");
  await show("harvest");await check("harvest","2,640");
  await shot("Felindi");
  await show("fallow");await check("fallow","shortage");
  await show("extent");await check("extent","283");
  await show("transfer");await check("transfer","F03");
  await show("osnor");await check("osnor","B-002");
  await page.locator("#later").click();await check("osnor","E-016");
  await shot("Osnor");
  await page.locator("#place").selectOption("ST-0325");
  await check("place","Osnor");
  await page.locator("#place").selectOption("LC-020207-02");
  await check("place","107");
  assert.equal(await page.locator("#place option").count(),416);
  await page.locator("#field").selectOption("MV-0140");
  await check("field","trail");
  assert.equal(await page.locator("#field option").count(),845);
  await page.locator("#field").selectOption("NAGDI-PARCEL-000006");
  await check("field","NAGDI-PARCEL-000006");
  await page.goto(entry.href+"#challenge");await check("challenge","C06");
  for (const width of [768,390,320]) {
    await page.setViewportSize({width,height:844});await settled();
    await check("challenge","C06");
    if (width===390) await shot("Phone");
    for (const [id,label] of [["harvest","2,640"],["osnor","B-002"],["challenge","C06"]]){
      await show(id); await check(id,label);
    }
  }
  assert.deepEqual(errors,[]);
  console.log("Seven cases, knowledge dates, 844 field options, 415 places, three narrow widths and offline checks passed.");
} finally { await browser.close(); }
