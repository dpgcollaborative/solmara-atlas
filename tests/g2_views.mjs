import assert from "node:assert/strict";
import {readFile,stat} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";

const root=resolve(process.argv[2]||"data/reference");
const read=name=>readFile(resolve(root,name),"utf8");
const {sites,split}=JSON.parse(await read("terraces/terraces.json"));
const [fields,...rows]=(await read("walks/places.csv")).trim().split(/\r?\n/).map(s=>s.split(","));
const places=rows.map(row=>Object.fromEntries(fields.map((f,i)=>[f,row[i]])));
const {chromium}=await import(process.env.SOLMARA_PLAYWRIGHT||"playwright");
const browser=await chromium.launch({channel:process.env.SOLMARA_BROWSER_CHANNEL||"chromium"});
const failures=[];
try {
  const p=await browser.newPage({offline:true});
  p.setDefaultTimeout(15000);
  p.on("pageerror",e=>failures.push(e.message));
  p.on("requestfailed",r=>failures.push(r.url()));
  p.on("request",r=>{if(/^https?:/.test(r.url()))failures.push(r.url())});
  p.on("console",m=>{if(m.type()==="error")failures.push(m.text())});
  const el=s=>p.locator(s);
  const href=s=>el(s).getAttribute("href");
  const count=async s=>Number((await el(s).innerText()).replaceAll(",",""));
  const home=pathToFileURL(resolve(root,"index.html")).href;
  const checkLinks=async()=>{
    for(const url of await el("a[href]").evaluateAll(anchors=>anchors.map(a=>a.href))){
      const file=fileURLToPath(url);
      assert.ok(file.startsWith(root+"/"),url);
      // Seal metadata is written only once the interactive checks pass.
      if(process.argv.includes("--before-seal")&&["reference.json","REFERENCE.md"].some(name=>file===resolve(root,name)))continue;
      assert.ok((await stat(file)).isFile(),file);
    }
  };
  const shot=async label=>{
    await p.evaluate(async()=>{
      await document.fonts.ready;
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    });
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,label);
    assert.deepEqual(failures,[]);
    if(process.env.SOLMARA_VIEWS)await p.screenshot({
      path:resolve(process.env.SOLMARA_VIEWS,label+"-"+p.viewportSize().width+".png"),
      animations:"disabled",fullPage:true
    });
  };
  const selectPlace=async id=>{
    await el("#place").selectOption(id);
    await p.waitForFunction(key=>document.querySelector("#code").textContent===key,id);
    const row=places.find(t=>t.place_id===id);
    for(const season of ["dry","rainy"])assert.equal(await count("#"+season),+row[season+"_within_hour"]);
    assert.equal(await href("#addresses"),"addresses/Addresses.html#"+id);
    assert.equal(await href("#growth"),"Growth.html#"+id+"/2026");
  };
  for(const width of [1480,390]){
    await p.setViewportSize({width,height:width>400?1000:844});
    await p.goto(home);
    assert.match(await el("header").innerText(),/2026\.8-G2/);
    assert.equal(await el("#map circle[data-id]").count(),415);
    assert.equal(await el("#place option").count(),416);
    assert.deepEqual(await Promise.all(["#residents","#dry","#rainy"].map(count)),[1318200,812756,539177]);
    await shot("Country");
    if(width===1480){
      await checkLinks();
      const series=await el("#data").evaluate(node=>JSON.parse(node.textContent).places.map(r=>[r.id,r.residents,r.dry,r.rainy]));
      assert.deepEqual(series.sort(),places.map(r=>[r.place_id,+r.residents,+r.dry_within_hour,+r.rainy_within_hour]).sort());
      for(const id of ["ST-0516","ST-0012","ST-0649","ST-0907"])await selectPlace(id);
    }
    await el("#search").fill("Orvan");
    assert.ok(await el("#place option").count()<416);
    await selectPlace("ST-0904");
    await shot("Orvan");
    await el("#browse").click();
    assert.equal(new URL(p.url()).hash,"#ST-0904");
    await el("#reset").click();
    await p.waitForFunction(()=>document.querySelector("#place").value==="");
    assert.equal(await count("#rainy"),539177);
    await el('#map circle[data-id="ST-0739"]').click();
    await p.waitForFunction(()=>document.querySelector("#place").value==="ST-0739");
    await shot("Pyr");

    await el('a[href="Field.html"]').click();
    await el("#map svg").waitFor();
    assert.match(await el(".release").textContent(),/2026\.8-G2/);
    assert.equal(await el("#map .ring").count(),9);
    assert.match(await el("#details").innerText(),/11\.5 min/);
    assert.equal(await href("#growth"),"Growth.html#ST-0516/2026");
    if(width===1480)await checkLinks();
    await shot("Market");
    await el("#compare").click();
    assert.equal(await el("#map .old").count(),11);
    await el("#rainy").click();
    assert.match(await el("#details").innerText(),/15\.9 min/);
    await el("#landmarks").click();
    assert.equal(await el("#choose option").count(),72);
    assert.match(await el("#details").innerText(),/drying racks|tool shed/i);
    assert.ok(await el("#entry option").count()>0);
    assert.match(await href("#door"),/^addresses\/Addresses\.html#.+\/D-/);
    await shot("Landmark");

    await el("#terraces").click();
    assert.equal(await el("#choose option").count(),26);
    const seen=new Set();
    let revised=0,outside=0;
    for(let i=0;i<26;i++){
      await el("#choose").selectOption(String(i));
      const key=(await el("#kicker").textContent()).split("/").at(-1).trim();
      const s=split[key],r=sites[key];
      assert.ok(r&&!seen.has(key),key);
      seen.add(key);
      const door="addresses/Addresses.html#"+r.place_id+"/"+r.door_id;
      assert.equal(await href("#door"),door);
      assert.equal(await href("#growth"),"Growth.html#"+r.place_id+"/2026/"+key);
      const steps=await el("#map .outdoor-riser").count();
      assert.equal(steps,r.steps,key);
      outside+=steps;
      const details=await el("#details").innerText();
      assert.ok(details.includes(r.length_m.toFixed(1)+" m"),key);
      if(!s){
        assert.equal(await el("#section").count(),0,key);
        continue;
      }
      revised++;
      assert.equal(await el("#map .seam").count(),1,key);
      assert.equal(await el("#map .flight").count(),1,key);
      assert.ok(details.includes(s.internal_risers+" internal"),key);
      const preview=i===0?"Alvindi":key==="B-0115-103252"?"Onvera":null;
      if(preview)await shot(preview+"-plan");
      await el("#section").click();
      assert.equal(await el("#section").getAttribute("aria-pressed"),"true");
      assert.equal(await el("#map .rise").count(),s.internal_risers,key);
      const text=await el("#map").textContent();
      for(const z of [s.entry_m,s.rear_m])assert.ok(text.includes(z.toFixed(2)),key);
      const clipped=await el("#map").evaluate(map=>{
        const box=map.getBoundingClientRect();
        return [...map.querySelectorAll("text")].filter(t=>{
          const b=t.getBoundingClientRect();
          return b.left<box.left||b.right>box.right||b.top<box.top||b.bottom>box.bottom;
        }).map(t=>t.textContent);
      });
      assert.deepEqual(clipped,[],key);
      if(preview)await shot(preview+"-section");
      await el("#section").click();
      assert.equal(await el("#map .seam").count(),1,key);
      if(width===1480){
        if(i===0){
          await el("#growth").click();
          await p.waitForFunction(id=>document.body.dataset.ready===id,r.place_id,{timeout:45000});
          assert.equal(await el("#name").textContent(),key);
          assert.equal(await href("#currentDoor"),door);
          await el("#currentDoor").click();
        }else await el("#door").click();
        await p.waitForFunction(()=>document.querySelector("#notes")?.textContent.includes("Modelled terrace"));
        const notes=await el("#notes").innerText();
        for(const value of [s.rear_m.toFixed(2),s.internal_risers+" internal",r.max_wall_m.toFixed(2)])assert.ok(notes.includes(value),key);
        if(i===0)await shot("Register");
        await p.goto(new URL("Field.html#terraces/"+i,home).href);
      }
    }
    assert.deepEqual([revised,outside],[13,97]);
    await el('a[href="index.html"]').click();
    await el("#place").waitFor();
    assert.equal(await count("#dry"),812756);
  }
  assert.deepEqual(failures,[]);
  console.log("G2 offline maps passed for 415 places, Market Square, landmarks, 26 sites at both widths, 13 address joins and a growth deep link.");
} finally {await browser.close()}
