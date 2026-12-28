// Run from the Atlas checkout. The optional second argument is a preview folder.
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { pathToFileURL } from "node:url";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const file = resolve(process.argv[2] || "data/partner-demos/index.html");
assert(existsSync(file), "Build the partner demos first");
const url = pathToFileURL(file).href;
const previews = process.argv[3];
const browser = await chromium.launch({ channel: process.env.SOLMARA_BROWSER_CHANNEL });
try {
  for (const width of [1440, 768, 390, 320]) {
    const page = await browser.newPage({
      viewport: { width, height: width > 500 ? 960 : 840 },
      offline: true,
      acceptDownloads: true,
    });
    page.setDefaultTimeout(4000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("request", (r) => {
      if (/^https?:/.test(r.url())) errors.push(r.url());
    });
    const body = () => page.locator("main").innerText();
    const click = async (selector) => {
      await page.locator(selector).click();
    };
    const fits = async (name) => {
      assert.deepEqual(errors, []);
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        name + " overflows at " + width,
      );
      if (previews && [1440, 390].includes(width))
        await page.screenshot({ path: resolve(previews, `demo-${name}-${width}.png`), fullPage: true });
    };
    const download = async (button, name) => {
      const event = page.waitForEvent("download");
      await click(button);
      const d = await event;
      assert.equal(d.suggestedFilename(), name);
      return readFileSync(await d.path());
    };
    await page.goto(url);
    assert.match(await body(), /1 Jan/);
    assert.doesNotMatch(await page.locator("#roles").innerText(), /Nela|BIRTH-01|E-014|March Intake/);
    await fits("opening");
    for (let i = 1; i <= 3; i++) await click("#next");
    assert.match(await body(), /16 Mar/);
    assert.match(await page.locator("#roles").innerText(), /Receipt unknown/i);
    const snapshot = JSON.parse(await download("#save", "marindi-2026-03-16.json"));
    assert.equal(snapshot.dhis2.births, 1);
    assert.equal(snapshot.opencrvs.registered, null);
    assert.equal(snapshot.openspp.members, 4);
    assert(!JSON.stringify(snapshot).includes("E-014"));
    assert.equal(await page.locator("#answer").count(), 0);
    await click("#next");
    assert.match(await page.locator("#roles").innerText(), /PS-002/);
    await click("#next");
    assert.match(await page.locator("#roles").innerText(), /5 members/);
    await page.locator("#answer").selectOption("unavailable");
    assert.deepEqual(JSON.parse(await page.locator("#reply").textContent()), { status: "unavailable" });
    for (const key of ["unmatched", "refused", "matched", "fifth_birthday"]) {
      await page.locator("#answer").selectOption(key);
      const result = JSON.parse(await page.locator("#reply").textContent());
      if (key === "matched" || key === "fifth_birthday") assert.equal(result.under_five, key === "matched");
      else assert.deepEqual(result, { status: key });
    }
    await fits("march");
    await click("#next");
    assert.match(await page.locator("#roles").innerText(), /vaccination/);
    assert.equal(await page.locator("#answer").count(), 0, "March check should not leak into April");
    assert(await page.locator("#next").isDisabled());
    await click("nav a[href='#dhis2']");
    await page.locator("#health").waitFor();
    assert.match(await body(), /938/);
    const hospital = await page
      .locator("#health tbody tr")
      .evaluateAll((trs) => trs.map((tr) => [...tr.cells].map((c) => c.textContent)));
    assert.deepEqual(
      hospital.filter((row) => row[0] === "1 Jan 2026"),
      [
        ["1 Jan 2026", "Installed beds", "115"],
        ["1 Jan 2026", "Midwives in directory", "20"],
        ["1 Jan 2026", "Nurses in directory", "113"],
        ["1 Jan 2026", "Desk slots per staffed day", "24"],
      ],
    );
    assert.deepEqual(
      hospital.filter((row) => row[0].includes("Aug 2025")),
      [
        ["4 Aug 2025", "Desk slots per staffed day", "16"],
        ["18 Aug 2025", "Desk slots per staffed day", "24"],
      ],
    );
    await click("[data-mode=school]");
    await page.locator("#year").selectOption("2023");
    assert.match(await body(), /210/);
    await page.locator("#year").selectOption("2024");
    assert.match(await body(), /180/);
    await click("[data-mode=storm]");
    assert.match(await page.locator("#HF-173").innerText(), /Closed/);
    await click("[data-report='1']");
    assert.match(await page.locator("#HF-173").innerText(), /Open/);
    assert.match(await page.locator("#HF-175").innerText(), /Unknown/);
    await fits("cyclone");
    await click("[data-report='2']");
    assert.match(await page.locator("#HF-173").innerText(), /Late/);
    await click("[data-mode=climate]");
    assert.match(await body(), /1995.2014/);
    assert.match(await body(), /271.404/);
    assert.match(await body(), /27.783/);
    assert.match(await body(), /E-157/);
    assert.match(await body(), /E-164/);
    await page.locator("#month").selectOption("7");
    assert.doesNotMatch(await body(), /271.404/);
    await fits("climate");
    await click("[data-mode=care]");
    assert.match(await body(), /S540ecc6347/);
    await page.locator("#file").selectOption("dhis2/tracker-02-birth.json");
    const actual = await download("#get", "tracker-02-birth.json");
    const original = resolve(dirname(file), "dhis2/tracker-02-birth.json");
    if (existsSync(original)) assert.deepEqual(actual, readFileSync(original));
    assert(actual.toString().includes("S540ecc6347"));
    await page.goto(url + "#opencrvs");
    await page.locator("[data-mode=pyr]").waitFor();
    assert.match(await body(), /HF-002/);
    await click("[data-mode=directory]");
    assert.equal(await page.locator("#office option").count(), 286);
    const selection = () => page.locator("#match").innerText();
    assert.match(await selection(), /S80e815435e/);
    await page.locator("#office").selectOption("PS-008");
    assert.match(await selection(), /PS-004/);
    assert.match(await selection(), /XS-030310/);
    assert.match(await selection(), /No permanent/);
    await page.locator("#office").selectOption("PS-004");
    assert.match(await selection(), /XS-030303/);
    await page.locator("#office").selectOption("HF-173");
    assert.match(await selection(), /proxy/);
    await fits("directory");
    await click("[data-mode=pyr]");
    for (let i = 1; i < 7; i++) {
      await click("#forward");
      assert.match(await body(), /1 declaration/);
      if (i === 3) assert.match(await body(), /denied/);
      if (i === 4) assert.match(await body(), /Leora/);
    }
    assert(await page.locator("#forward").isDisabled());
    await fits("pyr");
    await click("nav a[href='#openspp']");
    await page.locator("#intake").waitFor();
    assert.match(await body(), /24 people/);
    const roster = () => page.locator("#roster").innerText();
    assert.doesNotMatch(await roster(), /Nela/);
    assert.equal(await page.locator("#roster tbody tr").count(), 4);
    await page.locator("#family").selectOption("HH-0000009");
    assert.match(await roster(), /Ivo Venn/);
    assert.match(await roster(), /Lydessa/);
    await click("#intake");
    assert.equal(await page.locator("#roster tbody tr").count(), 5);
    assert.match(await roster(), /Nela Corgan/);
    const firstIntake = await roster();
    await click("#intake");
    assert.equal(await roster(), firstIntake);
    assert.match(await body(), /Same draft reopened/);
    assert.match(await body(), /25 people/);
    assert.match(await body(), /1\s+draft/i);
    assert.match(await body(), /0\s+payments/);
    await fits("intake");
    await click("#restart");
    assert.match(await body(), /24 people/);
    assert.deepEqual(errors, []);
    await page.goto(url + "#marindi/2026-03-24");
    await page.locator("#answer").waitFor();
    assert.match(await page.locator("#roles").innerText(), /5 members/);
    await page.goto(url + "#opencrvs/pyr");
    await page.locator("#forward").waitFor();
    await page.goto(url + "#dhis2/climate");
    await page.locator("#month").waitFor();
    await click("[data-month='6']");
    assert.equal(await page.locator("#month").inputValue(), "6");
    assert.deepEqual(errors, []);
    await page.close();
    console.log("Offline partner demos passed at", width);
  }
} finally {
  await browser.close();
}
