// Exercise both portable entry points and all table-backed detail cards offline.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {mkdir} from "node:fs/promises";
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch();
const full=pathToFileURL(resolve(process.argv[2]||"data/reconciled","index.html")).href;
const atlas=pathToFileURL(resolve(process.argv[3]||".","index.html")).href;
const output=process.argv[4];
if(output)await mkdir(output,{recursive:true});
try {
  const page=await browser.newPage({offline:true,viewport:{width:1460,height:940}});
  const failures=[];
  page.on("pageerror",e=>failures.push(e.message));
  page.on("requestfailed",r=>failures.push(r.url()));
  page.on("request",r=>{if(/^https?:/.test(r.url()))failures.push(r.url())});
  page.setDefaultTimeout(4500);
  await page.goto(atlas);
  await page.locator('a[href="data/reconciled/index.html"]').click();
  assert.equal(await page.inputValue("#area"),"XS-040204");
  await page.locator('#directory a').click();
  await page.locator("#actions").waitFor();
  await page.goto(full);
  const seen=await page.evaluate(()=>{
    let cards=0;
    for(const s of Object.values(d.sites)){
      const html=detail(s);
      if(!html.includes(s.site_id)||/NaN|undefined/.test(html))throw Error(s.site_id);
      if(s.refers_to&&!html.includes(s.refers_to))throw Error(s.refers_to);
    }
    const original={...state};
    for(const r of Object.values(all)){
      const content=people(r)+civil(r);
      if(/NaN|undefined/.test(content))throw Error(r.code);
      for(const service of Object.keys(kinds)){
        for(const season of ["dry","rainy"])for(const delay of ["0","1"]){
          Object.assign(state,{mode:"access",service,season,delay});
          const html=access(r);
          if(/NaN|undefined/.test(html))throw Error(r.code+" "+service);
          cards++;
        }
      }
    }
    Object.assign(state,original);
    return cards;
  });
  assert.equal(seen,498*16);
  for(const [name,hash] of Object.entries({
      Registration:"area=XS-040204&mode=civil",Hospitals:"area=XS&mode=access",Population:"area=XS&mode=people",
      Handoff:"site=HF-002",CivilCounters:"area=XS&mode=access&service=civilOffices",
  })){
    await page.goto(full+"#"+hash);
    const params=new URLSearchParams(hash);
    await page.waitForFunction(([k,value])=>document.getElementById(k).value===value,[...params.entries()][0]);
    if(name==="CivilCounters")await page.locator("#operations summary").click();
    await page.evaluate(()=>window.scrollTo(0,0));
    if(output)await page.screenshot({path:output+"/"+name+".png"});
  }
  await page.locator('a[href="journeys/index.html"]').click();
  await page.locator("#example").waitFor();
  await page.goto(full);
  await page.locator("#directory a").click();
  await page.locator("#actions").waitFor();
  assert.deepEqual(failures,[]);
  console.log("Both bundles link correctly. 283 sites, 498 population and registration areas and",seen,"access cards passed.");
} finally {await browser.close()}
