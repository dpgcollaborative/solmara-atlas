// Compare cold phone loads over loopback. Bytes are deterministic, timings are indicative.
// Supply a public build directory and optionally an older build for comparison.
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { createServer } from "node:http";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const [current, previous] = process.argv.slice(2);
if (!current) throw Error("Supply a Maps public build directory");
const browser = await chromium.launch({ channel: "chromium" });
async function run(folder) {
  const sent = [],
    errors = [];
  const assets = new Map();
  for (const path of ["index.html", "maps/tiles/overview.js", "maps-worker.js"]) {
    const file = join(folder, path);
    if (existsSync(file)) assets.set("/atlas/" + path, gzipSync(readFileSync(file)));
  }
  const server = createServer((req, res) => {
    const { pathname } = new URL(req.url, "http://localhost");
    if (pathname === "/favicon.ico") {
      res.writeHead(204);
      res.end();
      return;
    }
    const path = pathname === "/atlas/" ? "/atlas/index.html" : pathname;
    const body = assets.get(path);
    if (!body) {
      errors.push(path);
      res.writeHead(404);
      res.end();
      return;
    }
    sent.push([path, body.length]);
    res.writeHead(200, {
      "Content-Type": path.endsWith(".html") ? "text/html; charset=utf-8" : "application/javascript",
      "Content-Encoding": "gzip",
      "Content-Length": body.length,
      "Cache-Control": "max-age=600",
    });
    res.end(body);
  });
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    reducedMotion: "reduce",
  });
  try {
    await new Promise((r, reject) => server.on("error", reject).listen(0, "127.0.0.1", r));
    const url = "http://127.0.0.1:" + server.address().port + "/atlas/";
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(e.message));
    const client = await context.newCDPSession(page);
    await client.send("Network.enable");
    await client.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 100,
      downloadThroughput: 256 * 1024,
      uploadThroughput: 64 * 1024,
    });
    const start = performance.now();
    await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60000 });
    await page.locator("body[data-ready=true]").waitFor({ timeout: 60000 });
    const elapsed = performance.now() - start;
    if (assets.has("/atlas/maps-worker.js"))
      await page.waitForFunction(async () => !!(await navigator.serviceWorker.getRegistration())?.active);
    await page.waitForTimeout(350);
    assert.deepEqual(errors, []);
    assert.equal(sent.filter(([u]) => u.endsWith("overview.js")).length, 1);
    const bytes = sent.reduce((n, [, b]) => n + b, 0);
    console.log(
      folder === current ? "Current" : "Previous",
      bytes,
      "gzip bytes",
      Math.round(elapsed),
      "ms to usable map",
      sent
    );
    return bytes;
  } finally {
    await context.close();
    server.closeAllConnections();
    await new Promise((r) => server.close(r));
  }
}
try {
  const baseline = previous && (await run(previous));
  const bytes = await run(current);
  assert.ok(bytes < 760000, "Opening map exceeds 760 kB compressed");
  if (previous) console.log("Opening transfer reduced by " + (100 * (1 - bytes / baseline)).toFixed(1) + "%");
} finally {
  await browser.close();
}
