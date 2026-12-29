import assert from "node:assert/strict";
import { test } from "node:test";
import { createHash } from "node:crypto";
import { runInNewContext } from "node:vm";
import { cacheFiles } from "./cache-build.mjs";
import { cachedTile, startMapCache } from "./cache-runtime.mjs";

const url = "https://host.test/project/maps/tiles/overview.js?v=public-v3-a";
const hash = (text) => createHash("sha256").update(text).digest("hex").slice(0, 16);
const tile = 'solmaraTile("overview",{"name":"Navaro"},"public-v3-a");\n';
const args = [url, "overview", "public-v3-a"];
function store() {
  const entries = new Map();
  return {
    match: async (key) => entries.get(key)?.clone(),
    put: async (key, response) => entries.set(key, response),
  };
}

test("a first visit saves only the requested tile and repeat views need no network", async (t) => {
  const cache = store();
  const get = t.mock.method(globalThis, "fetch", async () => new Response(tile));
  const load = () => cachedTile(...args, cache, assert.fail, hash(tile));
  assert.deepEqual(await load(), { name: "Navaro" });
  assert.deepEqual(await load(), { name: "Navaro" });
  assert.deepEqual(
    get.mock.calls.map((call) => call.arguments[0]),
    [url]
  );
  assert.equal(await cache.match(url + "0"), undefined);
});

test("invalid, mixed and failed tiles are never saved, stale cache entries can recover", async (t) => {
  const cache = store();
  const get = t.mock.method(globalThis, "fetch");
  const load = () => cachedTile(...args, cache, () => {}, hash(tile));
  for (const bad of [
    new Response(tile, { status: 404 }),
    new Response(tile.replace("overview", "addresses")),
    new Response(tile.replace("public-v3-a", "public-v3-b")),
    new Response(tile + "console.error(1)"),
    new Response("solmaraTile();"),
  ]) {
    get.mock.mockImplementation(async () => bad);
    await assert.rejects(load(), /Cannot read|Mixed map/);
    assert.equal(await cache.match(url), undefined);
  }
  await cache.put(url, new Response("not a tile"));
  get.mock.mockImplementation(async () => new Response(tile));
  assert.deepEqual(await load(), { name: "Navaro" });
});

test("browser storage errors still allow the online map to open", async (t) => {
  const fail = async () => {
    throw Error("storage full");
  };
  t.mock.method(globalThis, "fetch", async () => new Response(tile));
  const failed = t.mock.fn();
  assert.deepEqual(await cachedTile(...args, { match: fail, put: fail }, failed, hash(tile)), {
    name: "Navaro",
  });
  assert.ok(failed.mock.callCount());
});

const shell = "/*cache-start*/ function readTile() { /*cache-loader*/ }";
const root = "https://host.test/project/";
function release(html = shell) {
  return Object.fromEntries(cacheFiles(html, "abcdef0123456789", { "maps/tiles/overview.js": hash(tile) }));
}

test("a deterministic worker pins the matching page, including UI-only updates", () => {
  const files = release();
  assert.deepEqual(files, release());
  const html = files["index.html"],
    worker = files["maps-worker.js"];
  assert.ok(worker.includes("sha256-" + createHash("sha256").update(html).digest("base64")));
  assert.notEqual(worker, release(shell + "new feature")["maps-worker.js"]);
  assert.doesNotMatch(worker, /skipWaiting|\.claim\(/);
  assert.doesNotMatch(html, /\/\*cache-(?:start|loader)\*\//);
});

test("only navigation to the Pages map can fall back to its own shell", async () => {
  const listeners = {};
  const page = new Response("saved page");
  const self = {
    registration: { scope: root },
    addEventListener: (event, handler) => {
      listeners[event] = handler;
    },
  };
  runInNewContext(release()["maps-worker.js"], {
    self,
    URL,
    Request,
    Response,
    caches: { open: async () => ({ match: async () => page }) },
    fetch: async () => {
      throw Error("offline");
    },
  });
  const navigate = (path, mode = "navigate", method = "GET") => {
    let reply;
    listeners.fetch({
      request: { url: new URL(path, root).href, mode, method },
      respondWith: (value) => {
        reply = value;
      },
    });
    return reply;
  };
  for (const path of ["./", "index.html", "./?view=marindi"]) assert.equal(await navigate(path), page);
  for (const path of [
    "../",
    "other.html",
    "maps/tiles/a.js",
    "data/solmara-qgis.zip?v=x",
    "https://else.test/project/",
  ])
    assert.equal(navigate(path), undefined);
  assert.equal(navigate("./", "cors"), undefined);
  assert.equal(navigate("./", "navigate", "POST"), undefined);
});
test("installation reuses the opening URL and removes only superseded Maps caches at activation", async () => {
  const listeners = {},
    calls = [],
    removed = [];
  const prefix = "solmara-maps " + root + " ";
  const response = new Response("opening page");
  const current = prefix + "tiles abcdef0123456789";
  const stale = prefix + "tiles 0000000000000000";
  const other = "solmara-maps " + root + "subproject/ tiles 0000000000000000";
  let installed;
  const self = {
    registration: { scope: root },
    clients: { matchAll: async () => [{ url: root + "index.html#marindi/1" }] },
    addEventListener: (type, callback) => {
      listeners[type] = callback;
    },
  };
  const caches = {
    open: async (name) => ({
      put: async (key, res) => {
        assert.equal(key, root);
        assert.equal(res, response);
        installed = name;
      },
    }),
    keys: async () => [stale, current, installed, other, "some-other-project"],
    delete: async (name) => removed.push(name),
  };
  const fetch = async (url, options) => {
    calls.push([url.href, options]);
    return response;
  };
  runInNewContext(release()["maps-worker.js"], { self, URL, caches, fetch });
  function trigger(event) {
    let pending;
    listeners[event]({
      waitUntil: (p) => {
        pending = p;
      },
    });
    return pending;
  }
  await trigger("install");
  assert.equal(calls.length, 1);
  const [[url, options]] = calls;
  assert.equal(url, root + "index.html");
  assert.equal(options.cache, "force-cache");
  assert.ok(installed.endsWith(options.integrity));
  assert.deepEqual(removed, []);
  await trigger("activate");
  assert.deepEqual(removed, [stale]);
  self.registration.active = {};
  await trigger("install");
  assert.equal(calls[1][1].cache, "no-cache");
});

test("local files and blocked service workers keep the built-in script loader", () => {
  const context = {
    location: new URL("file:///folder/index.html"),
    URL,
    navigator: {
      get serviceWorker() {
        throw Error("browser storage disabled");
      },
    },
    window: { caches: {}, addEventListener() {} },
    document: { querySelector: () => ({ addEventListener() {} }) },
  };
  const start = () => runInNewContext("(" + startMapCache + ")('abc')", context);
  assert.equal(start(), null);
  context.location = new URL(root);
  assert.equal(start(), null);
});

test("a corrupt compressed body in a valid callback is never persisted or reused", async (t) => {
  const cache = store();
  const source = 'solmaraTile("history-timeline","H4sIAAAAAAAAA6uuBQBDv6ajAgAAAA==","history-v1");\n';
  const corrupt = source.replace(/H4s[^"]+/, "AAAA");
  const path = root + "maps/history/timeline.js?v=history-v1";
  const load = () => cachedTile(path, "history-timeline", "history-v1", cache, assert.fail, hash(source));
  const get = t.mock.method(globalThis, "fetch", async () => new Response(corrupt));
  await assert.rejects(load(), /Cannot read|Mixed map/);
  assert.equal(await cache.match(path), undefined);
  await cache.put(path, new Response(corrupt));
  get.mock.mockImplementation(async () => new Response(source));
  assert.equal(await load(), "H4sIAAAAAAAAA6uuBQBDv6ajAgAAAA==");
  assert.equal(get.mock.calls[1].arguments[1].cache, "reload");
  assert.equal(await (await cache.match(path)).text(), source);
  assert.equal(await load(), "H4sIAAAAAAAAA6uuBQBDv6ajAgAAAA==");
  assert.equal(get.mock.callCount(), 2);
});

test("a file-only change updates the worker, and unrelated assets cannot enter the manifest", () => {
  const build = (hashes) => Object.fromEntries(cacheFiles(shell, "abcdef0123456789", hashes));
  const overview = { "maps/tiles/overview.js": hash(tile) };
  const files = build({ ...overview, "maps/history/timeline.js": hash("changed") });
  assert.notEqual(files["maps-worker.js"], build(overview)["maps-worker.js"]);
  assert.throws(() => build({ ...overview, "data/solmara-qgis.zip": hash("zip") }));
});
