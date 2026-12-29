import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { cachedTile, startMapCache } from "./cache-runtime.mjs";

// The worker owns only navigation. It never handles tile requests, downloads
// or other entries on a Pages host. Allow open tabs to finish before cleanup.
function mapWorker(integrity, edition) {
  const root = self.registration.scope;
  const prefix = "solmara-maps " + root + " ";
  const shell = prefix + "shell " + integrity;
  const tiles = prefix + "tiles " + edition;
  function page(url) {
    const { origin, pathname } = new URL(url);
    return origin + pathname === root || origin + pathname === root + "index.html";
  }
  async function install() {
    // On first use, reuse the HTTP cache at the exact URL that opened the
    // map. A partial deploy cannot install a different edition's page.
    const tabs = await self.clients.matchAll({ includeUncontrolled: true });
    const url = new URL(tabs.find((tab) => page(tab.url))?.url ?? root);
    url.hash = "";
    const response = await fetch(url, {
      cache: self.registration.active ? "no-cache" : "force-cache",
      integrity,
      redirect: "error",
    });
    if (response.status !== 200) throw Error("Map unavailable");
    await (await caches.open(shell)).put(root, response);
  }
  async function activate() {
    for (const name of await caches.keys()) {
      if (name.startsWith(prefix) && name !== shell && name !== tiles) await caches.delete(name);
    }
  }
  self.addEventListener("install", (event) => event.waitUntil(install()));
  self.addEventListener("activate", (event) => event.waitUntil(activate()));
  self.addEventListener("fetch", (event) => {
    const { request } = event;
    if (request.method !== "GET" || request.mode !== "navigate" || !page(request.url)) return;
    event.respondWith(fetch(request).catch(async () => (await caches.open(shell)).match(root)));
  });
}

export function cacheFiles(html, edition, hashes) {
  assert.match(edition, /^[0-9a-f]{16}$/);
  for (const marker of ["/*cache-start*/", "/*cache-loader*/"]) assert.equal(html.split(marker).length, 2);
  // Index by the callback ID already validated in readTile. Avoid repeating
  // the path, extension and edition for every street window on the first page.
  const ids = {};
  for (const [path, hash] of Object.entries(hashes)) {
    const match = /^maps\/(tiles|street|climate|history)\/([a-zA-Z0-9-]+)\.js$/.exec(path);
    assert.ok(match, "Unexpected tile path " + path);
    assert.match(hash, /^[a-f0-9]{16}$/);
    const [, folder, key] = match;
    const id = folder === "tiles" ? key : folder + "-" + key;
    assert.ok(!Object.hasOwn(ids, id), "Duplicate tile " + id);
    ids[id] = hash;
  }
  assert.ok(ids.overview, "Missing overview checksum");
  const start = `const savedTile = startMapCache(tileEdition, ${JSON.stringify(ids)});`;
  const page = html
    .replace("/*cache-start*/", () => [cachedTile, startMapCache, start].join("\n"))
    .replace(
      "/*cache-loader*/",
      () => `if (savedTile) {
            savedTile(script.src, id, tileVersion(id)).then(request.resolve, request.reject);
            return request.promise;
          }`
    );
  const integrity = "sha256-" + createHash("sha256").update(page).digest("base64");
  return [
    ["index.html", page],
    ["maps-worker.js", `(${mapWorker})("${integrity}", "${edition}");\n`],
  ];
}
