// Run with --unit for the lookup checks alone or pass a built Addresses.html.
import assert from "node:assert/strict";
import {readFile, stat} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {runInNewContext} from "node:vm";

const source = await readFile(new URL("../scripts/address_view.html", import.meta.url), "utf8");
const logic = source.match(/<script id="lookup">([\s\S]+?)<\/script>/)[1];
const {makeLookup, metres, inside, clearance, noise, firstDoor} = runInNewContext(
  logic + "\n({makeLookup, metres, inside, clearance, noise, firstDoor})");
const doors = [
  {id:"D-001",b:0,label:"16 Orchard Lane",aliases:["16 Grove Road"]},
  {id:"D-002",b:1,label:"6 Orchard Lane",refs:["PR-007"]},
  {id:"D-003",b:2,label:"1 Marché Square",units:["Stall 12","Stall 121","Locker 7"],site:"MK-001",refs:["PR-006"],unitRefs:{"PR-006":"Locker 7"}},
  {id:"D-004",b:3,label:"By the tamarind tree",postal:"PO Box 64"},
  {id:"D-005",b:4,label:"12 Square Road",units:["Stall 121"]}
];
const lookup = makeLookup(doors, doors.map((_,i)=>["BL-" + i]));
assert.equal(lookup("6 orchard").length, 1);
assert.equal(lookup("6 orchard")[0].door, doors[1]);
assert.equal(lookup("orchard lane").length, 2);
assert.equal(lookup("PR-007")[0].door, doors[1]);
assert.equal(lookup("16 grove road")[0].match, "16 Grove Road");
assert.equal(lookup("marche, stall 12").length, 1);
assert.equal(lookup("MK-001 Stall 12")[0].unit, "Stall 12");
assert.equal(lookup("Stall 12").length, 1);
assert.equal(lookup("Stall").length, 3);
assert.equal(lookup("PR-006")[0].unit, "Locker 7");
assert.equal(lookup("PR-006 Stall 12").length, 0);
assert.equal(lookup("locker 12").length, 0);
assert.equal(lookup("po box 64")[0].door,undefined);
assert.equal(lookup("P.O. Box 64")[0].postal,"PO Box 64");
assert.equal(lookup("64")[0].postal,"PO Box 64");
assert.equal(lookup("TAMArind")[0].door, doors[3]);
assert.equal(lookup("by the unknown tree").length, 0);
assert.equal(lookup(" ").length, 0);
const nearby=makeLookup([{id:"D-007",b:0,label:"6 West Lane",neighbourhood:"Orchard quarter",
  aliases:["6 Former Way"],refs:["PR-009"],units:["Flat 23"]}], [["B-10"]]);
for(const query of ["6 Orchard Lane","6 Former Lane","PR-007","23","West 23"]) {
  assert.equal(nearby(query).length,0,query);
}
assert.equal(nearby("6 West Lane Flat 23")[0].unit,"Flat 23");
assert.equal(nearby("6 West Lane Orchard quarter").length,1);
assert.equal(metres([]), 0);
assert.equal(metres([10,2,13,6,13,11]), 10);
assert.ok(inside(2,2,[0,0,4,0,4,4,0,4]));
assert.ok(!inside(5,2,[0,0,4,0,4,4,0,4]));
const house=[0,0,8,0,8,10,0,10];
assert.equal(clearance(5,4,house,true),0);
assert.equal(clearance(-2,4,house,true),2);
assert.equal(clearance(4,4,[0,0,8,8]),0);
assert.equal(clearance(11,14,[8,10,8,10]),5);
assert.equal(noise(312,78),noise(312,78));
assert.notEqual(noise(312,78),noise(78,312));
assert.ok(noise(312,78)>=0 && noise(312,78)<1);
const orvan=[{id:"A"},{id:"B",case:"A home without a street number"}];
assert.equal(firstDoor("ST-0904",orvan).id,"B");
assert.equal(firstDoor("ST-0012",orvan).id,"A");
assert.equal(firstDoor("ST-0904",doors),doors[0]);
console.log("Address matching, shared units, aliases and map geometry passed");
if (process.argv[2] === "--unit") process.exit(0);

const file = resolve(process.argv[2] || "data/addresses/Addresses.html");
await stat(file);
const {chromium} = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const standalone=file.endsWith("/Solmara-addresses.html");
const browser = await chromium.launch();
try {
  const page = await browser.newPage({viewport:{width:1440,height:940},reducedMotion:"reduce",offline:true});
  const errors = [], loaded = [];
  page.on("pageerror", e=>errors.push(e.message));
  page.on("requestfailed", r=>errors.push(r.url()));
  page.on("request", r=>{
    if (!r.url().startsWith("file:")) errors.push(r.url());
    if (standalone && r.resourceType()!=="document") errors.push(r.url());
    if (r.url().includes("/places/")) loaded.push(r.url());
  });
  page.on("console", m=>{if (m.type()==="error") errors.push(m.text());});
  page.setDefaultTimeout(7500);
  const el = id=>page.locator("#"+id);
  const text = id=>el(id).innerText();
  const capture = async name=>{
    if (process.env.SOLMARA_VIEWS) await page.screenshot({path:resolve(process.env.SOLMARA_VIEWS,"address-"+name+".png"),fullPage:true});
  };
  const ready = id=>page.locator('#record[data-place="'+id+'"]').waitFor();
  const search = async q=>{
    await el("query").fill(q);
    await el("results").waitFor();
    return page.locator("#results button");
  };
  await page.goto(pathToFileURL(file).href);
  await ready("ST-0516");
  assert.equal(await page.locator("#place option").count(),415);
  assert.equal(loaded.length,standalone?0:1);
  assert.match(await text("record"),/1 Market Square/);
  assert.match(await text("record"),/020205/);
  assert.match(await text("record"),/residence/i);
  assert.ok(await page.locator("#unit option").count()>=4);
  await capture("market");
  await el("route").click();
  assert.equal(await text("route"),"Show door");
  await el("route").click();
  assert.equal(await text("route"),"Show path");
  await el("sheet").press("ArrowLeft");
  await el("sheet").press("Home");
  const scale = await text("scale");
  await el("overview").click();
  await page.waitForFunction(value=>document.getElementById("scale").innerText!==value,scale);
  await el("locate").click();
  await el("layers").click();
  await el("paths").uncheck();
  await el("key").waitFor({state:"hidden"});
  await el("paths").check();
  await el("parcels").uncheck();
  await el("parcels").check();
  await el("layers").click();
  const stall = await search("MK-001 stall 12");
  assert.equal(await stall.count(),1);
  await el("query").press("Enter");
  assert.equal(await el("unit").inputValue(),"Stall 12");
  await el("unit").selectOption("Locker 7");
  assert.equal(await el("unit").inputValue(),"Locker 7");
  assert.equal(await el("written").textContent(),"Locker 7\n1 Market Square\nMarindi\nMarindi 020205\nMarindi District\nSOLMARA");
  await (await search("PR-001")).first().click();
  assert.equal(await el("unit").inputValue(),"Stall 12");
  await (await search("PR-006")).first().click();
  assert.equal(await el("unit").inputValue(),"Locker 7");
  const choices = await search("Orchard Lane");
  assert.ok(await choices.count()>=2);
  await el("query").press("Enter");
  assert.match(await text("record"),/1 Market Square/);
  assert.equal(await (await search("6 Orchard Lane")).count(),1);
  await (await search("PR-007")).click();
  assert.match(await text("record"),/6 Orchard Lane/);
  await capture("orchard");
  await search("xx-no-address-like-this");
  assert.match(await text("results"),/No match/i);
  await el("query").press("Escape");
  assert.ok(await el("results").isHidden());
  await el("example").selectOption("navaro");
  await ready("ST-0649");
  assert.match(await text("record"),/2 Port Avenue/);
  await capture("navaro");
  const disputed=await search("7 Customs Lane");
  assert.equal(await disputed.count(),2);
  await disputed.first().click();
  assert.match(await text("notes"),/Two doors/);
  await (await search("PO Box 417")).first().click();
  assert.match(await text("mail"),/letters only/);
  assert.ok(await el("record").isHidden());
  assert.ok(!page.url().includes("D-0649-"));
  await el("example").selectOption({label:"Navaro · One meter, two households"});
  assert.match(await text("notes"),/meter/i);
  await el("example").selectOption("orvan");
  await ready("ST-0904");
  assert.match(await text("record"),/Orvan/);
  assert.match(await text("notes"),/Field directions/);
  await capture("orvan");
  await el("place").selectOption("ST-0907");
  await ready("ST-0907");
  await (await search("D-0907-16613")).first().click();
  assert.match(await text("record"),/Marovel/);
  const position=async (x,y,scale)=>{
    await page.evaluate(([x,y,scale])=>{
      cx=x;cy=y;zoom=scale;changeMode("free");
    },[x,y,scale]);
    await page.waitForFunction(()=>!frame);
  };
  await position(374193,8907316,9);
  await capture("east-terrace");
  await (await search("D-0907-101774")).first().click();
  assert.match(await text("record"),/net racks/);
  await position(374705,8907446,2.7);
  await capture("marovel");
  assert.ok(await page.evaluate(()=>data.lines.some(([kind,name,coords])=>{
    if(kind!=="lane" || name!=="Fern Terrace") return false;
    const xs=coords.filter((_,i)=>!(i%2));
    return Math.min(...xs)<374170 && Math.max(...xs)>374217;
  })),"Fern Terrace must continue past the old yard");
  await page.setViewportSize({width:390,height:844});
  await el("example").selectOption("pyr");
  await ready("ST-0739");
  assert.match(await text("record"),/1 Landing Road/);
  await capture("pyr-phone");
  await el("landing").click();
  await page.waitForFunction(()=>document.getElementById("scale").innerText.includes("km"));
  await capture("pyr-landing");
  await el("landing").click();
  await page.waitForFunction(()=>!document.getElementById("scale").innerText.includes("km"));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
  await el("place").selectOption("ST-0012");
  await ready("ST-0012");
  assert.match(await text("record"),/Eastmere/);
  await el("example").selectOption("market");
  await ready("ST-0516");
  await (await search("AT-002")).first().click();
  assert.match(await text("record"),/ATM/i);
  await capture("atm-phone");
  await page.goto(pathToFileURL(file).href+"#ST-0516/PR-007");
  await page.getByRole("heading",{name:"6 Orchard Lane"}).waitFor();
  await page.goto(pathToFileURL(file).href+"#ST-0739/ID-004");
  await ready("ST-0739");
  assert.match(await text("record"),/1 Landing Road/);
  {
    await el("example").selectOption("market");
    await ready("ST-0516");
    await el("unit").selectOption("Locker 7");
    await el("siteVisit").click();
    await el("leave").click();
    assert.equal(await el("unit").inputValue(),"Locker 7");
    await page.setViewportSize({width:1440,height:940});
    assert.equal(await page.locator("#example option[value^='site-']").count(),9);
    for(const [sample,match] of [["tower",/Apartments/],["fringe",/Patched/i],["coast",/Piers/i],["ridge",/Stone/i],["island",/Thatch/i],["farm",/Farmhouse/i]]) {
      await el("example").selectOption(sample);
      await page.waitForFunction(()=>!pending && !frame);
      assert.match(await text("fabric"),match);
      if (sample==="island") assert.match(await text("fabric"),/Open sides · Piers/);
      assert.ok(await page.evaluate(()=>{
        const boxes=[],roof=bounds(data.buildings[selected.b][1]);
        callout(boxes,selected.label,X(selected.x),Y(selected.y));
        redraw();
        return boxes.length===1 && (boxes[0].top<Y(roof.top) || boxes[0].bottom>Y(roof.bottom));
      }),sample+" label obscures its roof");
      await page.waitForFunction(()=>!frame);
      await capture("home-"+sample);
    }
    await el("example").selectOption("site-ST-0649");
    await el("exercise").waitFor();
    assert.match(await text("exercise"),/12 shelters/);
    assert.ok(await el("record").isHidden());
    await capture("camp");
    assert.equal(await page.evaluate(()=>[...data.canopies.values()].flat()
      .filter(([x,y,r])=>clearance(x,y,data.site.outline,true)<r).length),0);
    const point=await page.evaluate(()=>{
      const {ring}=activePads[0];
      return {x:X((ring[0]+ring[4])/2),y:Y((ring[1]+ring[5])/2)};
    });
    await el("sheet").click({position:point});
    assert.match(await text("exercise"),/Water point/i);
    await el("phase").selectOption("recovery");
    assert.match(await text("exercise"),/6 shelters/);
    await capture("recovery");
    await el("phase").selectOption("closed");
    assert.match(await text("exercise"),/0 shelters/);
    assert.ok(await el("pad").isHidden());
    await el("phase").selectOption("baseline");
    assert.equal(await page.evaluate(()=>selected),null);
    await el("phase").selectOption("initial");
    await page.reload();
    await el("exercise").waitFor();
    assert.match(await text("exercise"),/12 shelters/);
    await el("leave").click();
    await ready("ST-0649");
    assert.ok(await el("exercise").isHidden());
    await page.setViewportSize({width:390,height:844});
    await el("example").selectOption("site-ST-0904");
    await el("exercise").waitFor();
    assert.match(await text("exercise"),/3 shelters/);
    await capture("shelter-phone");
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
    await el("place").selectOption("LC-010203-06");
    await ready("LC-010203-06");
    assert.equal(await (await search("45 m south-east of the net drying racks")).count(),0);
    await (await search("45 m south-east of the net racks")).first().click();
    assert.match(await text("address"),/drying racks/);
    assert.ok(await el("exercise").isHidden());
  }
  assert.deepEqual(errors,[]);
  console.log("Offline settlement switching, market units, ambiguity, examples and phone layout passed");
} finally {
  await browser.close();
}
