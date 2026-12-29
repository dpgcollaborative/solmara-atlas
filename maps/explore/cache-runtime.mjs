// This module is inlined only in the public page. The same validated tile
// URLs used by readTile remain the cache keys, including their edition query.
export async function cachedTile(url, id, version, cache, storageError, expected) {
  const unreadable = "Cannot read " + id + ". Reload the map and try again.";
  if (!expected) throw Error(unreadable);
  async function decode(response) {
    if (response.status !== 200 || response.redirected) throw Error(unreadable);
    // A correct callback and edition can still contain a truncated gzip.
    // Check the published bytes before parsing or retaining the payload.
    const body = await response.arrayBuffer();
    const digest = await crypto.subtle.digest("SHA-256", body);
    const hash = Array.from(new Uint8Array(digest, 0, 8), (n) => n.toString(16).padStart(2, "0")).join("");
    if (hash !== expected) throw Error("Mixed map data. Reload the map to get the current edition.");
    const text = new TextDecoder().decode(body).trimEnd();
    if (!text.startsWith("solmaraTile(") || !text.endsWith(");")) throw Error(unreadable);
    let parts;
    try {
      parts = JSON.parse("[" + text.slice(12, -2) + "]");
    } catch {
      throw Error(unreadable);
    }
    if (parts.length !== 3 || parts[0] !== id) throw Error(unreadable);
    if (parts[2] !== version) throw Error("Mixed map editions. Reload the map to get the current edition.");
    return parts[1];
  }
  const saved = await cache?.match(url).catch(storageError);
  if (saved) {
    try {
      return await decode(saved);
    } catch {
      // Replace an unreadable entry with a freshly validated copy.
    }
  }
  const response = await fetch(url, { mode: "same-origin", cache: saved ? "reload" : "no-cache" }).catch(
    () => {
      throw Error(unreadable);
    }
  );
  const copy = cache && response.clone();
  const value = await decode(response);
  if (copy) cache.put(url, copy).catch(storageError);
  return value;
}

export function startMapCache(edition, hashes) {
  if (!/^https?:$/.test(location.protocol)) return null;
  // Preferences can block access to the API itself. Keep the usual loader
  // in that case and never wait for the worker before opening the map.
  let registration;
  try {
    if (!window.caches || !navigator.serviceWorker || !window.crypto?.subtle) return null;
    registration = navigator.serviceWorker.register("./maps-worker.js", { scope: "./" });
  } catch {
    return null;
  }
  const root = new URL("./", location.href).href;
  const name = "solmara-maps " + root + " tiles " + edition;
  const status = document.querySelector("#cacheStatus");
  let failed = false;
  const unavailable = () => {
    failed = true;
    describe();
  };
  async function open() {
    try {
      return await caches.open(name);
    } catch {
      unavailable();
      return null;
    }
  }
  function describe() {
    if (navigator.onLine === false)
      status.textContent = "Offline. Only previously saved areas and layers are available.";
    else if (failed) status.textContent = "This browser could not save the map. Keep a connection available.";
    else status.textContent = "This browser saves map data as you explore, while space permits.";
  }
  document.querySelector("#mapCache").hidden = false;
  describe();
  let cache = open();
  window.addEventListener("online", describe);
  window.addEventListener("offline", describe);
  document.querySelector("#clearMapCache").addEventListener("click", async () => {
    try {
      await caches.delete(name);
      cache = open();
      status.textContent = "Saved data cleared. New areas will be saved as you explore.";
    } catch {
      status.textContent = "Could not clear saved data. Check your browser’s storage settings.";
    }
  });
  registration.catch(() => {
    if (navigator.onLine !== false) unavailable();
  });
  return async (url, id, version) => cachedTile(url, id, version, await cache, unavailable, hashes[id]);
}
