import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const [file = "index.html", shots] = process.argv.slice(2).filter((s) => s !== "--all");
const url = pathToFileURL(resolve(file)).href;
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const errors = [];
try {
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 1440, height: 910 },
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(7500);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) errors.push(m.text());
  });
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) errors.push("Network request");
  });
  async function settle() {
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))
    );
    assert.deepEqual(errors, []);
    await page.locator('body[data-ready="true"]').waitFor();
  }
  const go = async (h) => {
    await page.goto(url + h);
    await settle();
  };
  const tap = async (sel) => {
    await page.locator(sel).first().click();
    await settle();
  };
  const shot = async (n) => {
    if (shots) await page.screenshot({ path: resolve(shots, n + ".png") });
  };
  const current = () => new URL(page.url()).hash;
  const guides = {
    eastmere: "The working quay",
    marindi: "Market Square",
    odrena: "Water between the fields",
    orvan: "The western terraces",
  };
  await go("");
  for (const [name, title] of Object.entries(guides)) {
    const button = '#panel [data-mode="' + name + '"]';
    assert.equal(await page.locator(button).count(), 1, name);
    await tap(button);
    assert.ok((await page.locator("#panel").textContent()).includes(title));
    for (let i = 1; i <= 3; i++) {
      assert.equal(current(), "#" + name + "/" + i);
      assert.equal(await page.locator("#foot [data-step]").count(), 3);
      await shot(name + i);
      const door = page.locator("#panel [data-door]").first();
      if (await door.count()) {
        const id = await door.getAttribute("data-door");
        await tap("#panel [data-door]");
        assert.ok(current().includes("pick=" + id));
        assert.ok((await page.locator("#panel").textContent()).includes(id));
        await tap("#villageReturn");
      }
      await tap("#next");
    }
    assert.equal(current(), "#" + name + "/1");
    await tap('[data-base="aerial"]');
    await shot(name + "-air");
    await tap('[data-base="map"]');
    await tap("nav [data-mode=explore]");
  }
  // Sample a real address from each of the national settlement patterns.
  for (const [place, style] of [
    ["LC-010101-03", "Inland gardens"],
    ["LC-010201-01", "Market streets"],
    ["LC-010202-01", "Farm tracks"],
    ["LC-010304-01", "Hillside paths"],
    ["LC-020101-01", "Island footpaths"],
    ["LC-020201-01", "Port approaches"],
    ["LC-020201-02", "Industrial streets"],
    ["LC-020203-01", "Irrigated plots"],
    ["LC-040102-01", "Outer neighbourhoods"],
    ["LC-040204-01", "Urban infill"],
  ]) {
    await go("#explore/1?pick=" + place + ".0");
    await page.locator("[data-address-detail]").filter({ hasText: style }).waitFor();
    await tap("[data-approach]");
    assert.equal(current(), "#explore/1?pick=" + place + ".0");
  }
  await go("#explore/1?pick=LC-010101-01");
  await tap("[data-streets]");
  assert.equal(current(), "#explore/1?view=streets&pick=LC-010101-01");
  await tap('[data-buildings="flat"]');
  await page.reload();
  await settle();
  assert.equal(current(), "#explore/1?view=streets&buildings=flat&pick=LC-010101-01");
  await shot("streets");
  await tap('nav [data-mode="halvi"]');
  assert.equal(current(), "#halvi/1");
  await go("#explore/1?pick=LC-010101-01.0");
  await page.locator("#panel [data-address-detail]").waitFor();
  const address = await page.locator("#panel").textContent();
  for (const s of [
    "Little Cedar House",
    "coastal house",
    "7 m · Designed approach",
    "115 m",
    "Shoreline lanes",
  ])
    assert.ok(address.includes(s), s);
  await tap('[data-buildings="flat"]');
  await shot("falem-plan");
  await tap('[data-buildings="raised"]');
  await shot("falem");
  await tap('[data-layout="register"]');
  assert.equal(current(), "#explore/1?layout=register&pick=LC-010101-01.0");
  await page.reload();
  await settle();
  assert.match(await page.locator("[data-approach]").textContent(), /115 m · Mapped/);
  assert.equal(await page.locator("body").getAttribute("data-map-layout"), "register");
  await tap("[data-approach]");
  await page.locator('#markers [aria-label="Path end"]').waitFor();
  await shot("falem-path");
  await tap("[data-approach]");
  await tap('[data-layout="proposed"]');
  assert.match(await page.locator("[data-approach]").textContent(), /7 m · Designed/);
  assert.equal(await page.locator('#markers [aria-label="Path end"]').count(), 0);
  assert.equal(current(), "#explore/1?pick=LC-010101-01.0");
  await go("#marindi/1");
  assert.equal(await page.locator("#panel [data-door]").count(), 2);
  const atm = page.locator('#markers [data-door="D-0516-10948X"]');
  const box = await atm.boundingBox();
  assert.ok(box);
  await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await settle();
  assert.ok(current().includes("pick=D-0516-10948X"));
  await tap('#panel [data-door="D-0516-10948"]');
  assert.ok(current().endsWith("pick=D-0516-10948"));
  await shot("south-door");
  await tap("[data-approach]");
  await shot("south-path");
  await go("#marindi/1?pick=D-0516-10948X");
  assert.ok((await page.locator("#panel").textContent()).includes("D-0516-10948X"));
  await tap('[data-buildings="flat"]');
  await page.reload();
  await settle();
  assert.ok(current().includes("buildings=flat"));
  await tap("#villageReturn");
  await shot("market-plan");
  await tap('#panel [data-door="D-0516-10948"]');
  await page.keyboard.press("Escape");
  await settle();
  assert.equal(current(), "#marindi/1?buildings=flat");
  await go("#explore/1?view=streets&pick=ST-0516");
  // Marindi's registered centre lies inside MK-001. Click the roof.
  const surface = await page.locator("#surface").boundingBox(),
    panel = await page.locator("#panel").boundingBox();
  await page.mouse.click(
    (panel.x + panel.width + surface.width - 50) * 0.5,
    surface.y + surface.height * 0.5 - 20
  );
  await settle();
  assert.ok((await page.locator("#panel").textContent()).includes("D-0516-10948"));
  await go("#explore/1?pick=ST-0012");
  await tap('#panel [data-mode="eastmere"]');
  assert.equal(current(), "#eastmere/1");
  await page.fill("#search", "Hospital access in rain");
  await tap('#results [data-layer="access"]');
  assert.equal(current(), "#explore/1?layer=access");
  if (process.argv.includes("--all")) {
    // Exercise every country link, including the capital's dedicated tour.
    // The test reads the checkout's tile names, never any research-only data.
    const all = readdirSync(new URL("../maps/tiles/", import.meta.url)).filter((f) =>
      /^(ST|LC)-.*\.js$/.test(f)
    );
    assert.equal(all.length, 415);
    for (const [index, name] of all.entries()) {
      const id = name.slice(0, -3);
      const h = "#explore/1?view=streets&pick=" + id;
      await go(h);
      await page.locator("body[data-detail=true]").waitFor();
      assert.equal(current(), h);
      assert.match(await page.locator("#panel [data-streets]").textContent(), /Whole settlement/);
      assert.equal(await page.locator("#panel [data-buildings]").count(), 2);
      assert.equal(await page.locator("body").getAttribute("data-map-layout"), "proposed");
      if ((index + 1) % 100 === 0) console.log("Opened", index + 1, "settlements offline");
    }
    console.log("All", all.length, "settlements reached street scale.");
  }
  for (const [w, h] of [
    [390, 844],
    [690, 989],
    [844, 390],
    [340, 720],
  ]) {
    await page.setViewportSize({ width: w, height: h });
    if (w === 390) {
      await go("#eastmere/2?pick=D-0012-179826");
      assert.match(await page.locator("[data-approach]").textContent(), /5 m · Designed/);
      await tap('[data-layout="register"]');
      assert.match(await page.locator("[data-approach]").textContent(), /2,229 m · Mapped/);
      await tap("[data-approach]");
      const end = page.locator('#markers [aria-label="Path end"]');
      await end.waitFor();
      await tap("#frame");
      await end.waitFor();
      const rect = await end.boundingBox();
      const sheet = await page.locator("#panel").boundingBox();
      assert.ok(rect.x >= 0 && rect.y > 48 && rect.x + rect.width <= w && rect.y + rect.height < sheet.y);
      await shot("long-walk-phone");
      await end.press("Enter");
      await settle();
      assert.equal(await page.locator('#markers [aria-label="Entrance"]').count(), 0);
      await tap("#frame");
      await end.waitFor();
    }
    for (const name of Object.keys(guides))
      for (let i = 1; i <= 3; i++) {
        await go("#" + name + "/" + i);
        const fit = await page.evaluate(() => {
          const body = document.querySelector("#body"),
            foot = document.querySelector("#foot");
          return (
            document.documentElement.scrollWidth <= innerWidth &&
            body.scrollWidth <= body.clientWidth + 1 &&
            foot.scrollWidth <= foot.clientWidth + 1 &&
            foot.getBoundingClientRect().bottom <= innerHeight + 1
          );
        });
        assert.ok(fit, w + "px " + current());
        if (w === 390) await shot(name + i + "-phone");
      }
  }
  assert.deepEqual(errors, []);
  console.log(
    "Four places, 12 stops, A4 entrances, aerials and weather search passed offline on five layouts."
  );
} finally {
  await browser.close();
}
