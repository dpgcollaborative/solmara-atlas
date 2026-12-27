import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {stat} from "node:fs/promises";
const entry=resolve(process.argv[2]||"data/cartography/changes/Changes.html");
await stat(entry);
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch();
const errors=[];
try {
  const page=await browser.newPage({viewport:{width:1250,height:940}});
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("requestfailed",r=>errors.push(r.url()));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  await page.goto(pathToFileURL(entry).href);
  assert.match(await page.locator("header").innerText(),/1,176/);
  assert.equal(await page.locator("svg").count(),6);
  assert.equal(await page.locator("a").getAttribute("href"),"changes.csv");
  const save=async(name,subject=page)=>{
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    if(process.env.SOLMARA_VIEWS)await subject.screenshot({path:resolve(process.env.SOLMARA_VIEWS,name+".png"),...(subject===page?{fullPage:true}:{})});
  };
  await save("comparison");
  for(const [i,name] of ["shore","path","yard"].entries()){
    const section=page.locator("section").nth(i);
    const maps=section.locator("svg");
    const a=await maps.first().screenshot();
    const b=await maps.last().screenshot();
    assert.equal(a.equals(b),false);
    const [left,right]=await maps.evaluateAll(items=>items.map(e=>({width:e.getBoundingClientRect().width,paths:[...e.querySelectorAll("path")].map(p=>p.getAttribute("d"))})));
    assert(left.width>500 && left.width===right.width);
    assert.deepEqual(left.paths.slice(1,6),right.paths.slice(1,6));
    assert.notDeepEqual(left.paths,right.paths);
    await save(name,section);
  }
  await page.setViewportSize({width:390,height:844});
  await save("comparison-phone");
  const [a,b]=await page.locator("section").first().locator("svg").evaluateAll(items=>items.map(e=>e.getBoundingClientRect().y));
  assert(b>a);
  assert.deepEqual(errors,[]);
  console.log("Verified matched map pairs offline on desktop and phone.");
} finally {
  await browser.close();
}
