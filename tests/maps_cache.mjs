// Exercise the generated Pages folder over loopback with the network cut.
// Pass a site directory, never the checkout or a production URL.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { join } from "node:path";

const [folder] = process.argv.slice(2);
if (!folder) throw Error("Supply a generated public site directory");
const html = readFileSync(join(folder, "index.html"), "utf8");
const worker = readFileSync(join(folder, "maps-worker.js"), "utf8");
const changed = html.replace("<html ", '<html data-update="yes" ');
const digest = (s) => "sha256-" + createHash("sha256").update(s).digest("base64");
const updatedWorker = worker.replace(digest(html), digest(changed));
assert.notEqual(worker, updatedWorker);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const traffic = [],
  errors = [];
let offline = false,
  updated = false,
  corruptProjection = false;
const server = createServer((req, res) => {
  if (offline) return req.socket.destroy();
  traffic.push(req.url);
  const path = new URL(req.url, "http://localhost").pathname;
  if (["/atlas/", "/atlas/index.html"].includes(path)) {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "max-age=600" });
    return res.end(updated ? changed : html);
  }
  if (path === "/atlas/maps-worker.js" || /^\/atlas\/maps\/[a-z]+\/[A-Za-z0-9-]+\.js$/.test(path)) {
    res.writeHead(200, { "Content-Type": "application/javascript", "Cache-Control": "no-store" });
    if (path === "/atlas/maps-worker.js") return res.end(updated ? updatedWorker : worker);
    if (corruptProjection && path === "/atlas/maps/climate/projection.js")
      return res.end('solmaraTile("climate-projection","AAAA","climate-v1");\n');
    return res.end(readFileSync(join(folder, path.slice("/atlas/".length))));
  }
  res.writeHead(404);
  res.end();
});
try {
  await new Promise((resolve, reject) => server.on("error", reject).listen(0, "127.0.0.1", resolve));
  const root = "http://127.0.0.1:" + server.address().port + "/atlas/";
  const context = await browser.newContext({ reducedMotion: "reduce" });
  context.setDefaultTimeout(15000);
  context.on("page", (page) => page.on("pageerror", (e) => errors.push(e.message)));
  const page = await context.newPage();
  const ready = (p) => p.locator("body[data-ready=true]").waitFor();
  await page.goto(root);
  await ready(page);
  await page.waitForFunction(async () => (await navigator.serviceWorker.getRegistration())?.active);
  assert.ok(
    !traffic.some((path) => /\.zip|\/street\/|\/climate\/|\/history\/|addresses\.js/.test(path)),
    traffic
  );
  assert.equal(traffic.filter((path) => path === "/atlas/").length, 1, "Re-use the first page response");
  await page.locator(".choice [data-layer=climate]").first().click();
  const climate = "body[data-climate=climate-history]";
  await page.locator(climate).waitFor();
  await page.waitForFunction(async () => {
    const key = (await caches.keys()).find((k) => k.includes(" tiles "));
    return key && (await (await caches.open(key)).keys()).some((r) => r.url.includes("/climate/history.js?"));
  });
  const bookmark = "#explore/1?layer=history&topic=urban&at=1979&pick=ST-0649";
  const climateLink = new URL(page.url()).hash;
  const complete = "body[data-refined=true][data-ready=true][data-theme=history]";
  await page.goto(root + bookmark);
  await page.locator(complete).waitFor();
  assert.equal(await page.innerText("#historyCount"), "11,486");
  await page.waitForFunction(async () => {
    const key = (await caches.keys()).find((k) => k.includes(" tiles "));
    const requests = await (await caches.open(key)).keys();
    return requests.some((r) => r.url.includes("/history/sites-0402.js?"));
  });
  await page.evaluate(() => caches.open("another-pages-project").then(() => true));
  const count = traffic.filter((path) => path.includes("/maps/")).length;
  offline = true;
  await context.setOffline(true);
  await page.goto(root + "index.html" + bookmark);
  await page.locator(complete).waitFor();
  await page.press("#historyYear", "Home");
  assert.equal(await page.innerText("#historyCount"), "1,245");
  await page.goto(root + "index.html" + climateLink);
  await page.locator(climate).waitFor();
  await ready(page);
  await page.locator("#climate-climate").selectOption("projection");
  await page.locator("#climateRetry").waitFor();
  offline = false;
  await context.setOffline(false);
  await page.goto(root + "#explore/1?layer=climate");
  await page.locator(climate).waitFor();
  assert.equal(traffic.filter((path) => path.includes("/maps/")).length, count, "Repeat data transfer");
  corruptProjection = true;
  await page.locator("#climate-climate").selectOption("projection");
  await page.locator("#climateRetry").waitFor();
  assert.equal(
    await page.evaluate(async () => {
      const key = (await caches.keys()).find((k) => k.includes(" tiles "));
      return (await (await caches.open(key)).keys()).some((r) => r.url.includes("/climate/projection.js?"));
    }),
    false,
    "Corrupt data must not persist across retries"
  );
  corruptProjection = false;
  await page.locator("#climateRetry").click();
  await page.locator("body[data-climate=climate-projection]").waitFor();
  assert.equal(traffic.filter((path) => path.includes("/projection.js?")).length, 2);

  // A shell-only change must wait for old tabs to close and reuse their tiles.
  updated = true;
  await page.evaluate(async () => (await navigator.serviceWorker.ready).update().then(() => true));
  await page.waitForFunction(async () => !!(await navigator.serviceWorker.getRegistration())?.waiting);
  assert.equal(await page.locator("html").getAttribute("data-update"), null);
  await page.close();
  const next = await context.newPage();
  await next.goto(root + "?fresh#explore/1?layer=climate");
  await next.locator("html[data-update=yes] " + climate).waitFor();
  await next.waitForFunction(async () => {
    const names = await caches.keys();
    return (
      names.filter((k) => k.includes(" shell ")).length === 1 &&
      !(await navigator.serviceWorker.getRegistration())?.waiting
    );
  });
  offline = true;
  await context.setOffline(true);
  await next.goto(root + "index.html?fresh#explore/1?layer=climate");
  await next.locator("html[data-update=yes] " + climate).waitFor();
  await next.locator("#info").click();
  await next.locator("#clearMapCache").click();
  await next.locator("#cacheStatus").filter({ hasText: "cleared" }).waitFor();
  const names = await next.evaluate(async () => {
    const names = await caches.keys();
    for (const key of names.filter((k) => k.includes(" tiles ")))
      if ((await (await caches.open(key)).keys()).length) throw Error("Map data still cached");
    return names;
  });
  assert.ok(names.includes("another-pages-project"));
  assert.ok(!traffic.some((path) => path.includes(".zip")));
  assert.deepEqual(errors, []);
  console.log(
    "Passed first visit, offline settlement history and climate, recovery, repeat use, shell update and scoped clearing"
  );
} finally {
  await browser.close();
  server.close();
}
