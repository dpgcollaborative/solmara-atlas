import assert from "node:assert/strict";
import {access, readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";

const file = resolve(process.argv[2] || "emergency/index.html");
await access(file);
const {chromium} = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({channel: process.env.SOLMARA_BROWSER_CHANNEL || "chromium"});
const failures = [];
try {
  const page = await browser.newPage({offline:true});
  page.setDefaultTimeout(4000);
  page.on("pageerror", e => failures.push(e.message));
  page.on("console", m => { if (m.type() === "error") failures.push(m.text()); });
  page.on("requestfailed", r => failures.push(r.url()));
  page.on("request", r => { if (/^https?:/.test(r.url())) failures.push(r.url()); });
  const el = s => page.locator(s);
  const click = s => el(s).click();
  await page.goto(pathToFileURL(resolve("scripts/emergency_view.html")).href);
  assert.deepEqual(failures, []);
  await page.waitForURL("**/emergency/index.html");
  assert.equal(await el("#choice0").count(), 1);
  const shot = async name => {
    const overflow = await page.evaluate(() => [...document.querySelectorAll("body *")]
      .filter(n => n.getBoundingClientRect().right > innerWidth+1 && !n.closest("svg,.scroll"))
      .map(n=>[n.id || n.tagName,n.parentElement.id,n.getBoundingClientRect().right,n.checkVisibility()]));
    assert.deepEqual(overflow, [], name);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, name);
    assert.ok(await el("#outcomes td:not(:first-child)").evaluateAll(cells=>cells.every(cell=>{
      const range=document.createRange();
      range.selectNodeContents(cell);
      return range.getClientRects().length<=1;
    })), "keep amounts on one line");
    assert.deepEqual(failures, []);
    if (process.env.SOLMARA_VIEWS) await page.screenshot({
      path: resolve(process.env.SOLMARA_VIEWS, name + ".png"), fullPage:true
    });
  };
  const walk = async (bits, width) => {
    await page.setViewportSize({width,height:900});
    await page.goto(pathToFileURL(file).href);
    assert.equal(await el("#map [data-place]").count(), 6);
    assert.doesNotMatch(await el("body").innerText(),/9,750|64 delayed|285 households/);
    await shot("brief-" + width);
    await click('[data-place="LC-040105-03"]');
    assert.match(await el("#location").innerText(), /Fioreta/);
    assert.doesNotMatch(await el("#location").innerText(),/165.3/);
    for (let i=0; i<5; i++) {
      if (i===1) {
        assert.match(await el("#location").innerText(), /165.3/);
        assert.equal(await el(".cut").count(),5);
        await click("#back");
        await click("#choice" + bits[0]);
      }
      if (i===2) {
        assert.match(await el("#receipt").innerText(),bits[1]==="1" ? /285/ : /221/);
        await shot("appeal-" + width);
      }
      await click("#choice" + bits[i]);
    }
    assert.equal(await el("#run").innerText(),bits);
    assert.equal(await el("#compare").inputValue(),bits==="11111"?"11110":"00010");
    assert.equal(await el("#usable").innerText(), bits==="11111" ? "153" : "70");
    await shot("close-" + width);
    await el("#compare").selectOption("11110");
    assert.equal(await el("#usable-peer").innerText(),"82");
    await click("#audit summary");
    assert.equal(await el("#audit tbody tr").count(),16);
    await shot("trace-" + width);
    const ready = page.waitForEvent("download");
    await click("#save");
    const result = JSON.parse(await readFile(await (await ready).path(),"utf8"));
    assert.equal(result.selected.run,bits);
    assert.equal(result.comparison.run,"11110");
    assert.equal(result.comparison.totals.usable,82);
    assert.equal(result.selected.ledger.length,16);
    assert.equal(result.geography.edition,"2026.8-G2");
    await click("#again");
    assert.equal(await el("#choice0").count(),1);
    assert.equal(await el("#run").isVisible(),false);
    assert.doesNotMatch(await el("body").innerText(),/9,750|285 households/);
  };
  await walk("11111",1320);
  await walk("00000",375);
  await walk("11111",320);
  const home=pathToFileURL(file).href;
  for (const [slug,stops,key] of [["drought",4,"service_days"],["ash",2,"waiting"],["slope",3,"gap_nights"]]) {
    await click(`#exercises a[href="#${slug}"]`);
    await page.waitForSelector("#exercises [aria-current=page][href='#"+slug+"']");
    assert.equal(await el("#map [data-place]").count(),stops);
    await shot(slug+"-320");
    await page.setViewportSize({width:1250,height:950});
    await page.reload();
    assert.equal(page.url(),home+"#"+slug);
    assert.doesNotMatch(await el("body").innerText(),/Olvessa|Eastmere district|storm ·|XSL 90 million/i);
    await shot(slug+"-1250");
    for(let i=0;i<32;i++){
      const code=i.toString(2).padStart(5,"0");
      for (const bit of code) await el("#choice"+bit).press("Enter");
      assert.equal(await el("#run").innerText(),code);
      assert.equal(await el("#compare option").count(),31);
      const peer=await el("#compare").inputValue();
      assert.equal([...peer].filter((b,j)=>b!==code[j]).length,1);
      if(i===31){
        await click("#audit summary");
        await shot(slug+"-debrief");
        const ready=page.waitForEvent("download");
        await click("#save");
        const result=JSON.parse(await readFile(await (await ready).path(),"utf8"));
        assert.equal(result.incident.id,slug);
        assert.equal(result.selected.run,code);
        assert.equal(result.comparison.run,peer);
        assert.equal(result.selected.totals[key],Number((await el("#"+key).innerText()).replaceAll(",","")));
        assert.equal(await el("#audit tbody tr").count(),result.incident.batches.length);
        assert.equal(await el("#evidence a").count(),result.incident.sources.length);
        assert.deepEqual(await el("#evidence a").evaluateAll(links=>links.map(a=>a.getAttribute("href"))),
          result.incident.sources.map(s=>s.url));
        await click("#decisions summary");
        assert.deepEqual(await el("#trace li p").allTextContents(),[...result.selected.receipts,result.selected.summary]);
        await click("footer summary");
        assert.ok(await el("#evidence a").first().isVisible());
        await shot(slug+"-reports");
        assert.ok(!("grant" in result));
        await page.setViewportSize({width:320,height:680});
        await shot(slug+"-debrief-320");
      }
      await el("#again").press("Enter");
    }
  }
  await click('#exercises a[href="#cyclone"]');
  await page.waitForSelector('#exercises [aria-current=page][href="#cyclone"]');
  for (let i=0; i<32; i++) {
    const code=i.toString(2).padStart(5,"0");
    for (const bit of code) await el("#choice"+bit).press("Enter");
    assert.equal(await el("#run").innerText(),code);
    assert.equal(await el("#compare option").count(),31);
    assert.equal(await el("#packs_at_route_gap").innerText(),i<16?"0":"60");
    await el("#again").press("Enter");
  }
  await page.setViewportSize({width:320,height:680});
  await el("#choice1").focus();
  await page.keyboard.press("Enter");
  await shot("keyboard");
  assert.equal(await el("#heading").evaluate(h=>h===document.activeElement),true);
  await click("#exploreAccess");
  assert.equal(await el("#accessPanel").isVisible(),true);
  await click("#resumeStory");
  assert.equal(await el("#back").isVisible(),true);
  for (const slug of ["cyclone","drought","ash","slope"]) {
    await page.goto(home+"#"+slug+"/access");
    await page.waitForSelector("#accessPanel:not([hidden])");
    await page.waitForSelector('#exercises [aria-current=page][href="#'+slug+'/access"]');
    for(const width of [1280,320]) {
      await page.setViewportSize({width,height:860});
      await el("#traveller").selectOption("walk");
      await el("#timing").selectOption("base");
      assert.equal(await el("#journeys button").count(),4);
      assert.equal(await el("#routeMap path.route").count()>0,true);
      assert.equal(await el("#weights tbody tr").count(),5);
      assert.ok(await el("#accessDecisions th:not(:first-child)").evaluateAll(cells=>cells.every(c=>{
        const range=document.createRange();
        range.selectNodeContents(c);
        return range.getClientRects().length===1;
      })),"Keep five-digit run IDs on one line");
      await shot(slug+"-access-"+width);
      await click("#routeDetails summary");
      await shot(slug+"-limits-"+width);
      await click("#routeDetails summary");
      await click("#stage-shock");
      if(slug==="ash"){
        assert.ok(await el("#routeMap").evaluate(svg=>{
          const line=svg.querySelector('path.route[stroke="#ac411c"]');
          const mark=svg.querySelector('circle[r="9"]');
          const mid=line.getPointAtLength(line.getTotalLength()/2);
          return Math.hypot(mark.cx.baseVal.value-mid.x,mark.cy.baseVal.value-mid.y)<.01;
        }),"Ferry closure sits on the route");
      }
      if(slug==="cyclone"){
        await click("#stage-before");
        assert.equal(await el("#walkEvidence").isVisible(),false);
        assert.match(await el("#trip").innerText(),/less than 30 min/i);
        await click("#stage-shock");
      }
      if(slug!=="drought") assert.match(await el("#trip").innerText(),/No connection/);
      await el("#traveller").selectOption("chair");
      await click("#stage-works");
      if(slug==="drought") assert.match(await el("#trip").innerText(),/09:44/);
      await click("#stage-response");
      if(slug==="ash") assert.match(await el("#trip").innerText(),/D-0739-16145/);
      await el("#traveller").selectOption("walk");
      await el("#timing").selectOption("alt");
      if(slug==="ash"){
        assert.match(await el("#trip").innerText(),/No return/);
        assert.match(await el("#trip").innerText(),/Last return check-in/);
      }
      assert.equal(await el("#walkEvidence").isVisible(),slug==="cyclone");
      if (slug==="cyclone") assert.match(await el("#walkReview").getAttribute("href"),/#walk\/response\/walk\/alt$/);
      await shot(slug+"-timing-"+width);
    }
    const download=page.waitForEvent("download");
    await click("#saveAccess");
    const obj=JSON.parse(await readFile(await (await download).path(),"utf8"));
    assert.equal(obj.exercise,slug);
    assert.equal(obj.walk_review.conflict,slug==="cyclone");
    assert.equal(obj.selected.stage,"response");
    assert.equal(obj.selected.variant,"alt");
    assert.equal(obj.runs.length,2);
    assert.equal(await el("#accessDecisions tbody tr").count(),2);
    await click("#reviewPair");
    assert.equal(await el("#run").innerText(),obj.access.run);
    assert.equal(await el("#compare").inputValue(),obj.runs.find(r=>r.run!==obj.access.run).run);
    await click("#again");
    await click("#exploreAccess");
    await click("#resumeStory");
    for(const bit of "11111") await el("#choice"+bit).press("Enter");
    await click("#viewAccess");
    assert.match(await el("#accessDecisions").innerText(),/11111/);
    await click("#resumeStory");
    assert.equal(await el("#run").innerText(),"11111");
  }
  assert.deepEqual(failures,[]);
  for (const slug of ["ash","cyclone","drought","slope"]){
    await page.goto(home+"#"+slug+"/costs");
    await page.waitForSelector('#exercises [aria-current=page][href="#'+slug+'/costs"]');
    assert.equal(await el("#costPanel").isVisible(),true);
    assert.equal(await el("#costTarget").isVisible(),slug==="slope");
    await page.setViewportSize({width:1300,height:900});
    if(slug==="slope"){
      await el("#timing").selectOption("alt");
      assert.match(await el("#costHeadline").innerText(),/activation/i);
      assert.equal(await el("#budgetTable").isVisible(),false);
      await click("#tryHarbour");
      assert.equal(await el("#costTarget").inputValue(),"stop");
      assert.match(await el("#costHeadline").innerText(),/230/);
    }
    assert.equal(await el("#budgetTable tbody tr").count(),4);
    assert.equal(await el("#policyTable tbody tr").count(),5);
    await shot(slug+"-costs-1300");
    if(slug==="ash"){
      assert.match(await el("#costHeadline").innerText(),/290/);
      await el("#policyTable button").filter({hasText:"Refund at home"}).press("Enter");
      assert.equal(await el("#support").inputValue(),"refund");
      await el("#budgetTable button").filter({hasText:"Higher bills"}).press("Enter");
      assert.equal(await el("#means").inputValue(),"tight");
      assert.match(await el("#costHeadline").innerText(),/20 short at month-end/);
      await el("#means").selectOption("limited");
      await el("#support").selectOption("refund");
      assert.match(await el("#costHeadline").innerText(),/290/);
      assert.match(await el("#expenses").innerText(),/720/);
      await el("#support").selectOption("voucher");
      assert.match(await el("#costHeadline").innerText(),/fits/i);
      await el("#party").selectOption("pair");
      assert.match(await el("#costHeadline").innerText(),/430/);
      assert.match(await el("#costHeadline").innerText(),/80/);
      await el("#party").selectOption("solo");
    }
    if(slug==="drought"){
      assert.match(await el("#costHeadline").innerText(),/12/);
      await el("#traveller").selectOption("chair");
      await click("#stage-works");
      assert.match(await el("#costTiming").innerText(),/excludes a helper/);
      await el("#traveller").selectOption("walk");
      await click("#stage-response");
      await el("#support").selectOption("voucher");
      assert.match(await el("#costHeadline").innerText(),/fits/i);
      await click("#stage-shock");
      assert.match(await el("#expenses").innerText(),/300/);
    }
    if(slug==="cyclone"){
      await el("#support").selectOption("host");
      assert.match(await el("#costHeadline").innerText(),/fits/i);
      await el("#means").selectOption("tight");
      assert.match(await el("#costHeadline").innerText(),/month/i);
    }
    await page.setViewportSize({width:320,height:860});
    await el("#cashTrace").evaluate(el=>el.open=true);
    await shot(slug+"-costs-320");
    const download=page.waitForEvent("download");
    await click("#saveCost");
    const obj=JSON.parse(await readFile(await (await download).path(),"utf8"));
    assert.equal(obj.exercise,slug);
    assert.equal(obj.walk_review.conflict,slug==="cyclone");
    assert.equal(obj.input.prices.collection,"none");
    assert.ok(!("household" in obj.input));
    assert.equal(obj.result.status,"complete");
    if(slug==="slope")assert.ok(obj.input.route.to && !obj.input.route.site);
    if(process.env.SOLMARA_ACCESS_LINKS==="1"){
      const {make}=await import(pathToFileURL(resolve("data/journey-costs/query.cjs")).href);
      const result=make().run(obj.input);
      for(const key of ["need","net","lost","total","balance","gap"])
        assert.equal(result.cost[key],obj.result[key],key);
    }
    if(slug!=="drought"){
      await click("#stage-shock");
      assert.equal(await el("#policyTable").isVisible(),false);
      assert.equal(await el("#expenses").isVisible(),false);
      assert.match(await el("#costHeadline").innerText(),/no connection/i);
      const absent=page.waitForEvent("download");
      await click("#saveCost");
      const noPrice=JSON.parse(await readFile(await (await absent).path(),"utf8"));
      assert.equal(noPrice.result.test,"unpriced");
      assert.equal(noPrice.comparisons,null);
      for (const key of ["balance","total","need","gap","outward"]) assert.equal(noPrice.result[key],null);
      await shot(slug+"-unpriced-320");
    }
    await click("#exploreAccess");
    assert.equal(await el("#costPanel").isVisible(),false);
    await click("#resumeStory");
    await click("#choice1");
    await click("#exploreCost");
    await click("#resumeStory");
    assert.equal(await el("#back").isVisible(),true);
  }
  console.log("All four affordability comparisons, mobile layouts, cash shortfalls and K1 exports passed.");
  if (process.env.SOLMARA_ACCESS_LINKS==="1") {
    await page.goto(pathToFileURL(resolve("data/journey-costs/index.html")).href+"#galel");
    await page.waitForSelector('body[data-ready="galel"]',{timeout:12000});
    const guide=await readFile(resolve("EMERGENCY-ACCESS.md"),"utf8");
    const destinations=[...guide.matchAll(/\]\((data\/(mobility-national|service-journeys|regional-access)\/index\.html)#([^)]+)\)/g)];
    assert.equal(destinations.length,5);
    for(const [,path,model,hash] of destinations){
      const parts=hash.split("/");
      const params=new URLSearchParams(hash);
      const target=model==="regional-access"?params.get("site"):model==="service-journeys"?parts[2]:parts[0];
      await page.goto("about:blank");
      await page.goto(pathToFileURL(resolve(path)).href+"#"+hash);
      await page.waitForSelector('body[data-ready="'+target+'"]',{timeout:12000});
      if(model==="mobility-national")assert.equal(new URL(page.url()).hash,"#"+hash);
      if(model==="service-journeys")assert.ok((await el("#home").textContent()).includes(parts[1]));
      if(model==="regional-access"){
        assert.equal(await el("#origin").textContent(),params.get("door"));
        assert.equal(await el("#departure").inputValue(),params.get("departure"));
        if(target==="BK-006")assert.match(await el("body").innerText(), /19:39/);
      }
    }
    assert.deepEqual(failures,[]);
    console.log("Verified all five companion bookmarks offline.");
  }
  console.log("All 128 offline replays, four access views, template handoff, deep links, maps, keyboard, ledgers, comparisons and exports passed.");
} finally {
  await browser.close();
}
