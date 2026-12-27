// Use a local Playwright installation with its matching Chromium browser.
import assert from "node:assert/strict";

const {chromium} = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const url = process.argv[2] || new URL("../stories.html", import.meta.url).href;
const browser = await chromium.launch();
try {
  const page = await browser.newPage({viewport:{width:1400,height:950}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("requestfailed", request => errors.push(request.url()));
  page.setDefaultTimeout(4000);
  await page.goto(url);
  assert.equal(await page.locator(".ce-grid input:checked").count(),8);
  assert.equal(await page.locator("#ce-homes").isChecked(),false);
  assert.ok(await page.locator('.ce-marker[aria-label^="Nearby places · "]').count());
  const streams = page.locator(".leaflet-water-pane .stream");
  assert.equal(await streams.count(), await page.evaluate(()=>solmara.atlas.rivers.features.length));
  const main = page.locator(".leaflet-water-pane .stream.principal").first();
  const minor = page.locator(".leaflet-water-pane .stream.minor").first();
  assert.ok(Number(await main.getAttribute("stroke-width"))>Number(await minor.getAttribute("stroke-width")));
  assert.ok(await page.locator(".stream[stroke-dasharray]").count()>50);
  const collisions=await page.evaluate(()=>{
    const pins=[...document.querySelectorAll(".ce-marker")].map(pin=>pin.getBoundingClientRect());
    return [...document.querySelectorAll(".settlement-label")].filter(label=>{
      const box=label.getBoundingClientRect();
      return pins.some(pin=>box.left<pin.right && box.right>pin.left && box.top<pin.bottom && box.bottom>pin.top);
    }).map(label=>label.textContent);
  });
  assert.deepEqual(collisions,[]);
  assert.equal(await page.locator(".town-block,.town-roof").count(),0);
  await page.locator('[data-view="marindi"]').click();
  assert.ok(await page.locator(".town-block").count());
  assert.ok(await page.locator(".town-roof").count());
  await page.locator('input[value="farmland"]').uncheck();
  assert.equal(await page.locator(".valley-field").count(),0);
  await page.locator('input[value="farmland"]').check();
  if (process.env.SOLMARA_VALLEY) {
    await page.locator("#map").screenshot({path:process.env.SOLMARA_VALLEY});
  }
  const network=page.locator('input[value="healthNetwork"]');
  assert.equal(await page.locator(".health-facility").count(),0);
  await page.locator('[data-view="country"]').click();
  await network.check();
  assert.equal(await page.locator(".health-facility").count(),261);
  assert.ok(await page.locator(".health-key").isVisible());
  if (process.env.SOLMARA_HEALTH) {
    await page.locator("#ce-none, .ce-actions button:last-child").first().click();
    await page.locator("#map").screenshot({path:process.env.SOLMARA_HEALTH});
    await page.locator(".ce-actions button:first-child").click();
    await page.locator("#ce-homes").uncheck();
  }
  await page.evaluate(()=>{
    const hospitals=[...document.querySelectorAll(".health-facility")].slice(-14);
    for (const one of hospitals) {
      one.dispatchEvent(new MouseEvent("click",{bubbles:true}));
      const popup=[...document.querySelectorAll(".leaflet-popup-content")].at(-1).innerText;
      if (popup.includes("HF-187")) return;
    }
    throw new Error("No popup for Eastmere District Hospital");
  });
  assert.match(await page.locator(".leaflet-popup-content").last().innerText(),/Beds · 70[\s\S]*Grid with backup[\s\S]*Piped[\s\S]*Steady[\s\S]*Navaro National Referral Hospital/);
  await network.uncheck();
  assert.equal(await page.locator(".health-facility").count(),0);
  const registry=page.locator('input[value="registrationOffices"]');
  assert.equal(await page.locator(".registration-office").count(),0);
  await registry.check();
  assert.equal(await page.locator(".registration-office").count(),22);
  await page.locator('.registration-office[title="Varen Civil Registration Office"]').dispatchEvent("click");
  assert.match(await page.locator(".leaflet-popup-content").last().innerText(),/Varen · CR-008[\s\S]*District · Marindi[\s\S]*3,504[\s\S]*91\.7%/);
  await registry.uncheck();
  await page.locator('[data-view="marindi"]').click();
  // Compare living conditions in the town itself, including over opaque roofs.
  const depth = pane => page.locator(".leaflet-"+pane+"-pane").evaluate(el=>Number(getComputedStyle(el).zIndex));
  const landDepth = await depth("land-use");
  assert.ok(await depth("shade") < landDepth, "default relief should sit behind the town");
  await page.selectOption("#shading","population");
  assert.ok(await depth("shade") > landDepth, "population shading hidden by the town");
  await page.selectOption("#ce-theme","poverty");
  assert.ok(await depth("country-shading") > landDepth, "poverty shading hidden by the town");
  assert.ok(await depth("country-shading") < await depth("transport"));
  await page.selectOption("#shading","relief");
  assert.ok(await depth("shade") < landDepth);
  await page.locator('input[value="farmland"]').uncheck();
  await page.selectOption("#shading","zones");
  await page.selectOption("#atlas-language","fr");
  await page.locator('html[lang="fr"] [data-view="marindi"][aria-pressed="true"]').waitFor();
  assert.ok(await page.locator(".town-roof").count());
  assert.equal(await page.inputValue("#shading"),"zones");
  assert.equal(await page.locator('input[value="farmland"]').isChecked(),false);
  await page.locator('input[value="farmland"]').check();
  await page.selectOption("#shading","relief");
  await page.selectOption("#atlas-language","en");
  await page.locator('html[lang="en"] .town-roof').first().waitFor({state:"attached"});
  await page.locator(".leaflet-control-zoom-in").click();
  await page.locator('[data-view="marindi"][aria-pressed="false"]').waitFor();
  const scale=page.locator(".leaflet-control-scale-line");
  const previousScale=await scale.innerText();
  await page.selectOption("#atlas-language","fr");
  await page.locator('html[lang="fr"] .town-roof').first().waitFor({state:"attached"});
  assert.equal(await scale.innerText(),previousScale);
  await page.selectOption("#atlas-language","en");
  await page.locator('html[lang="en"] .town-roof').first().waitFor({state:"attached"});
  await page.locator('[data-view="country"]').click();
  if (process.env.SOLMARA_OVERVIEW) {
    await page.locator(".explorer").evaluate(el=>el.scrollIntoView({block:"start"}));
    await page.screenshot({path:process.env.SOLMARA_OVERVIEW});
  }
  await page.locator('input[value="serviceLinks"]').check();
  assert.equal(await page.locator(".service-link").count(),14);
  await page.locator('input[value="serviceLinks"]').uncheck();
  await page.locator("#find-area").selectOption("XS-0202");
  assert.match(await page.locator("#ce-details").innerText(), /Mobile money agents/);
  assert.match(await page.locator("#ce-details").innerText(), /194,400/);
  await page.getByRole("button",{name:"All islands"}).click();
  await page.locator("#ce-place").selectOption("ST-0516");
  const detail = page.locator("#ce-details");
  assert.match(await detail.innerText(), /62,800/);
  assert.equal(await detail.locator("[data-site]").count(),12);
  const destination=page.locator("#ce-destination");
  const mode=page.locator("#ce-mode");
  const season=key=>page.locator('[data-season="'+key+'"]');
  const route=page.locator(".ce-route");
  async function checkWalk(origin,site) {
    assert.equal(await destination.inputValue(),site);
    assert.equal(await mode.inputValue(),"foot");
    for (const key of ["dry","rainy"]) {
      const trip=await page.evaluate(key=>globalThis.solmaraTravel.trips[key],origin+"/"+site+"/"+key+"/foot");
      assert.equal(trip.status,"reachable");
      const label=await season(key).innerText();
      assert.ok(label.includes(trip.minutes.toLocaleString("en")+" min"),label);
      const distance=trip.metres<1000 ? trip.metres+" m" : (trip.metres/1000).toLocaleString("en",{maximumFractionDigits:2})+" km";
      assert.ok(label.includes(distance),label);
    }
    assert.equal(await route.count(),1);
    assert.equal(await page.locator(".ce-endpoint").count(),2);
  }
  assert.equal(await destination.locator("option:not([value=''])").count(),70);
  await destination.selectOption("HF-002");
  await checkWalk("ST-0516","HF-002");
  await detail.getByText("Elvessa Corgan", {exact:true}).click();
  assert.match(await detail.innerText(), /11,250/);
  assert.match(await detail.innerText(), /Nela/);
  assert.match(await detail.innerText(), /Esperanto/);
  const eventCount=await page.evaluate(()=>globalThis.solmaraCountry.events.length);
  assert.ok(eventCount>20);
  assert.equal(await page.locator("#ce-timeline li").count(),eventCount);
  assert.ok(await page.locator(".ce-caption").count() >= 5);
  // Leaflet fades the old labels out while changing the focus.
  await page.waitForFunction(()=>[...document.querySelectorAll(".ce-caption")]
    .filter(label=>label.textContent==="Home area").length===1);
  assert.match(await detail.innerText(), /Estimated travel from home/);
  await checkWalk("HH-0000001","HF-002");
  await page.uncheck("#ce-education");
  assert.equal(await page.inputValue("#ce-person"),"P-001");
  assert.equal(await page.locator('.ce-marker[title="Marindi Primary"]').count(),0);
  await page.uncheck("#ce-health");
  assert.equal(await page.locator('.ce-marker[title="Marindi District Hospital"]').count(),1);
  await checkWalk("HH-0000001","HF-002");
  await page.check("#ce-health");
  await page.check("#ce-education");
  assert.equal(await page.locator('.ce-marker[title="Marindi Primary"]').count(),1);
  assert.equal(await page.locator(".ce-story").count(),0);
  await page.locator("#ce-show-story").click();
  assert.equal(await route.count(),0);
  assert.equal(await page.locator(".ce-story").count(),6);
  await page.uncheck("#ce-education");
  assert.equal(await page.locator(".ce-story").count(),5);
  await page.check("#ce-education");
  await destination.selectOption("SC-001");
  await mode.selectOption("mixed");
  await season("rainy").click();
  await page.uncheck("#ce-government");
  assert.equal(await page.locator(".ce-route-rainy").count(),1);
  assert.equal(await page.locator(".ce-story").count(),0);
  await page.locator("#atlas-language").selectOption("fr");
  await page.locator('html[lang="fr"]').waitFor();
  assert.equal(await page.locator("#ce-person").inputValue(),"P-001");
  assert.equal(await destination.inputValue(),"SC-001");
  assert.equal(await mode.inputValue(),"mixed");
  assert.equal(await page.isChecked("#ce-government"),false);
  await page.check("#ce-government");
  assert.equal(await season("rainy").getAttribute("aria-pressed"),"true");
  assert.match(await season("rainy").innerText(),/pluies/);
  assert.match(await detail.innerText(), /consultation prénatale/);
  await page.locator("#atlas-language").selectOption("en");
  await page.locator('html[lang="en"] #ce-details .ce-trip').waitFor();
  for (const id of ["MK-001","SC-001","HC-001","HF-002","PS-002","SW-001"]) {
    assert.equal(await detail.locator('[data-site="'+id+'"]').count(),1);
  }
  await detail.locator('[data-site="HF-002"]').click();
  assert.match(await page.locator(".leaflet-popup").innerText(),/Navaro National Referral Hospital/);
  await page.locator("#ce-person").selectOption("P-003");
  await checkWalk("HH-0000001","SC-001");
  assert.ok(await page.locator(".built-residential").count()>0);
  assert.ok(await page.locator(".town-block").count()>0);
  assert.ok(await page.locator(".town-roof").count()>0);
  assert.equal(await page.locator(".valley-field").evaluateAll(els=>new Set(els.map(e=>e.getAttribute("fill"))).size),6);
  assert.ok(await page.locator(".local-street").count()>0);
  await page.locator('input[value="built"]').uncheck();
  assert.equal(await page.locator(".built-residential").count(),0);
  assert.equal(await page.locator(".town-block,.town-roof").count(),0);
  await page.locator('input[value="built"]').check();
  await page.locator("#travel summary").click();
  await route.waitFor({state:"detached"});
  await page.selectOption("#travel-from","ST-0516");
  await page.selectOption("#travel-mode","foot");
  assert.match(await page.innerText("#travel-result"),/Same settlement/);
  await page.selectOption("#travel-from","ST-0012");
  assert.match(await page.innerText("#travel-result"),/Same settlement · Eastmere District Hospital/);
  await page.selectOption("#travel-from","ST-0703");
  await page.selectOption("#travel-to","office");
  assert.match(await page.innerText("#travel-result"),/Same settlement · South Cape Civil Registration Office/);
  await page.selectOption("#travel-to","hospital");
  await page.selectOption("#travel-from","ST-0516");
  assert.doesNotMatch(await page.innerText("#travel-result"),/0 min/);
  await page.locator("#ce-person").selectOption("P-003");
  assert.equal(await page.locator("#travel").evaluate(el=>el.open),false);
  await destination.selectOption("HF-012");
  assert.match(await season("dry").innerText(),/No route/);
  assert.doesNotMatch(await season("dry").innerText(),/0 min|0 km/);
  assert.equal(await route.count(),0);
  await mode.selectOption("mixed");
  assert.match(await season("dry").innerText(),/25 min ferry wait/);
  assert.match(await season("rainy").innerText(),/65 min ferry wait/);
  assert.equal(await route.count(),1);
  await page.locator("#ce-place").selectOption("ST-0737");
  await destination.selectOption("SC-001");
  assert.match(await season("dry").innerText(),/Outside the mapped network/);
  assert.equal(await route.count(),0);
  await page.locator("#ce-place").selectOption("ST-0516");
  await destination.selectOption("MK-001");
  assert.match(await season("dry").innerText(),/Same location/);
  assert.equal(await route.count(),0);
  await page.locator("#ce-reset").click();
  assert.equal(await route.count(),0);
  for (const kind of ["education","finance","welfare","economy","emergency","transport","government","health","homes"]) {
    await page.locator('#ce-'+kind).check();
  }
  for (const theme of ["accounts","poverty","livelihoods","cyclone"]) {
    await page.locator("#ce-theme").selectOption(theme);
    assert.ok(await page.locator("#ce-legend").innerText());
  }
  await page.locator("#ce-person").selectOption("P-010");
  assert.match(await detail.innerText(), /Pyr/);
  assert.equal(await page.locator("#ce-person option").count(),25);
  assert.equal(await page.locator("#ce-site option").count(),71);
  assert.equal(await page.locator("#ce-place option").count(),67);
  if (process.env.SOLMARA_CAPTURE) {
    await page.locator("#ce-person").selectOption("P-001");
    await page.locator("#ce-theme").selectOption("");
    await page.locator(".explorer").evaluate(el=>el.scrollIntoView({block:"start"}));
    await page.waitForFunction(()=>document.fonts.status==="loaded");
    await page.screenshot({path:process.env.SOLMARA_CAPTURE});
    if (process.env.SOLMARA_SCHOOL) {
      await page.locator("#ce-person").selectOption("P-003");
      await season("rainy").click();
      await page.screenshot({path:process.env.SOLMARA_SCHOOL});
    }
  }
  const picker=page.getByRole("combobox",{name:"Explore a service story"});
  await picker.selectOption("SCN-04");
  assert.equal(await page.inputValue("#ce-person"),"P-012");
  assert.match(await detail.innerText(),/Register a lunch counter/);
  assert.match(await detail.innerText(),/Santos Lunch Counter Ltd/);
  assert.ok(await detail.evaluate(panel=>panel.scrollHeight<=panel.clientHeight+1),
    "A service story should be readable with the page scrollbar alone");
  await detail.getByRole("button",{name:"Marindi Santos"}).click();
  assert.equal(await picker.inputValue(),"");
  await detail.locator('[data-scenario="SCN-05"]').press("Enter");
  assert.equal(await picker.inputValue(),"SCN-05");
  assert.match(await detail.innerText(),/Counter 4/);
  assert.ok(await picker.evaluate(el=>el===document.activeElement));
  await page.selectOption("#atlas-language","fr");
  await page.locator('html[lang="fr"] #ce-scenario').waitFor();
  assert.equal(await page.inputValue("#ce-scenario"),"SCN-05");
  await page.locator("#ce-reset").click();
  assert.equal(await page.inputValue("#ce-scenario"),"");
  await page.selectOption("#atlas-language","en");
  await page.locator('html[lang="en"] #ce-scenario').waitFor();
  await picker.selectOption("SCN-01");
  await checkWalk("HH-0000001","MK-001");
  await page.selectOption("#ce-scenario","SCN-08");
  assert.match(await detail.innerText(),/Lydessa Hill Pharmacy/);
  assert.match(await detail.innerText(),/This address has no map marker/);
  assert.equal(await destination.count(),0);
  assert.equal(await route.count(),0);
  assert.equal(await page.locator(".ce-endpoint").count(),0);
  for (const lang of ["fr","eo","ar","en"]) {
    const target=new URL(url);
    target.searchParams.set("lang",lang);
    target.searchParams.set("scenario","SCN-01");
    await page.goto(target.href);
    assert.equal(await page.inputValue("#ce-person"),"P-001");
    assert.equal(await destination.inputValue(),"MK-001");
    const stories=await page.evaluate(lang=>{
      const {scenarios,events,caseSteps,staff,businesses,premises,translations}=globalThis.solmaraCountry;
      const translated=value=>lang==="en" ? value : translations[value][lang];
      return scenarios.map(s=>{
        const steps=caseSteps.filter(step=>step.scenarioId===s.id).map(step=>{
          const event=events.find(e=>e.id===step.eventId);
          const worker=staff.find(p=>p.id===step.staffId);
          const fields=[event.date,translated(event.event)];
          if (worker) fields.push(worker.name,translated(worker.role));
          return fields;
        });
        const site=premises.find(p=>p.id===s.premisesId);
        const business=businesses.find(b=>b.id===s.businessId);
        return {id:s.id,person:s.personId,steps,labels:[translated(s.title),translated(s.initialState),
          site?.name,site?.address,business?.name].filter(Boolean)};
      });
    },lang);
    assert.ok(stories.length>=9);
    for (const story of stories) {
      await page.selectOption("#ce-scenario",story.id);
      assert.equal(await page.inputValue("#ce-person"),story.person);
      const content=await detail.textContent();
      for (const label of story.labels) assert.ok(content.includes(label),label);
      const items=await detail.locator("ol li").allTextContents();
      assert.equal(items.length,story.steps.length);
      story.steps.forEach((step,i)=>{
        for (const field of step) assert.ok(items[i].includes(field),field);
      });
    }
    await page.locator("#ce-person").selectOption("P-001");
    assert.equal(await page.inputValue("#ce-scenario"),"");
    assert.equal(await destination.inputValue(),"HF-002");
    await season("rainy").click();
    assert.equal(await route.count(),1);
    if (lang!=="en") assert.doesNotMatch(await detail.innerText(), /Rainy season|Walking only|Town centre/);
    if (lang!=="en") assert.doesNotMatch(await detail.innerText(), /Market trader|January 2026|Elvessa sells vegetables/);
    await page.locator("#ce-site").selectOption("HF-002");
    const popup=await page.locator(".ce-popup").innerText();
    if (lang!=="en") assert.doesNotMatch(popup,/delivery|birth notification/);
    assert.match(popup,/Marindi District Hospital/);
    const visits=await page.evaluate(()=>{
      const counts={};
      for (const key of ["place","person","site"]) {
        const select=document.getElementById("ce-"+key);
        counts[key]=0;
        for (const option of [...select.options].slice(1)) {
          select.value=option.value;
          select.dispatchEvent(new Event("change"));
          // Closing Leaflet popups briefly remain in the DOM while fading out.
          const content=key==="site" ? [...document.querySelectorAll(".ce-popup")].at(-1) : document.querySelector("#ce-details");
          if (content?.firstElementChild.textContent!==option.text || /undefined|NaN/.test(content.textContent)) {
            throw new Error(key+" failed to display "+option.value);
          }
          counts[key]++;
        }
      }
      return counts;
    });
    assert.deepEqual(visits,{place:66,person:24,site:70});
    assert.equal(await page.locator("html").getAttribute("lang"),lang);
    if (lang==="ar") assert.equal(await page.locator("html").getAttribute("dir"),"rtl");
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),lang);
  }
  // The permit reader can still supply a country snapshot without service stories.
  const embedded=await page.evaluate(()=>{
    const current=globalThis.solmaraCountry;
    const {scenarios,caseSteps,businessRoles,premises,businesses,rules,staff,...legacy}=current;
    globalThis.solmaraCountry=legacy;
    const panel=document.createElement("aside");
    panel.id="public-map";
    const container=document.createElement("div");
    panel.append(container);
    const frame=document.createElement("div");
    frame.style.height="400px";
    document.body.append(frame);
    const map=L.map(frame,{maxZoom:18}).setView([-10,80],10);
    const explorer=mountExplorer({map,L,container,language:"en"});
    globalThis.solmaraCountry=current;
    explorer.restore(new URLSearchParams("scenario=SCN-01&person=P-001"));
    const result=[container.querySelector("#ce-scenario")===null,explorer.state().destination];
    map.remove();
    return result;
  });
  assert.deepEqual(embedded,[true,"HF-002"]);
  assert.deepEqual(errors,[]);
  console.log("Atlas journeys passed in four languages.");
} finally {
  await browser.close();
}
