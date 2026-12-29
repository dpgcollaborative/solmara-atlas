// The optional climate series are independent of navigation and street data.
function climateData(key) {
  return unpack(climatePayload?.[key] ?? readTile(key));
}

// A public street window is only for drawing. Keep it separate from the
// complete settlement used by register queries and address comparison.
const streetCache = new Map(),
  streetPending = new Map(),
  streetWindows = new Map();
const failedWindows = new Set(),
  failedStreets = new Set(),
  frameStreets = new Map();
document.querySelector("#retryStreet").addEventListener("click", () => {
  for (const [id, status] of refinements) if (status === "failed") refinements.delete(id);
  refineKey = "";
  failedStreets.clear();
  failedWindows.clear();
  drawSoon();
});
function streetPart(name) {
  if (streetCache.has(name)) {
    const hit = streetCache.get(name);
    streetCache.delete(name);
    streetCache.set(name, hit);
    return hit;
  }
  if (!streetPending.has(name) && !failedWindows.has(name)) {
    streetPending.set(
      name,
      unpack(readTile("street-" + name))
        .then((data) => {
          streetCache.set(name, data);
        })
        .catch(() => {
          failedWindows.add(name);
        })
        .finally(() => {
          streetPending.delete(name);
          drawSoon();
        })
    );
  }
}
function windowFor(p) {
  const keys = [p.id + "-base"];
  const [l, b, r, t] = box;
  // Include adjoining lots, paths and roof overhangs at tile boundaries.
  for (const [i, [x, y, u, v]] of bundle.streets[p.id].entries()) {
    if (x <= r + 100 && y <= t + 100 && u >= l - 100 && v >= b - 100) keys.push(p.id + "-" + i);
  }
  const key = keys.join("/");
  const previous = streetWindows.get(p.id);
  if (previous?.key === key) return previous.data;
  if (keys.some((name) => failedWindows.has(name))) return null;
  const [base, ...pieces] = keys.map(streetPart);
  if (!base || pieces.includes(undefined)) return;
  const data = streetWindow(base, pieces);
  streetWindows.set(p.id, { key, data });
  return data;
}

function streetScene(browsing, preview, showCity, village, islandPlaces) {
  const towns = [],
    missingWindows = new Set(),
    showing = new Set();
  frameStreets.clear();
  const designed =
    preview || (state.layout === "proposed" && (village || (showCity && cityPlanEnabled(state, mapOnly))));
  const overview = streetOverview(state);
  const detail = scale > streetScale || (browsing && !preview && selected?.door && scale > 0.052);
  for (const p of atlas.places) {
    const guide = (showCity && p === navaro) || p.id === village || islandPlaces.includes(p.id);
    const nearby = p.print && visible(townBounds(p));
    const split = designed && bundle.streets?.[p.id];
    // At district zoom the overview already carries all roads and roofs.
    // Avoid acquiring an entire city's street windows while zooming through.
    const level = split || overview ? scale > 0.4 : detail || guide;
    const wants =
      theme !== "climate" &&
      theme !== "history" &&
      level &&
      (visible(p.bounds) || (designed && nearby) || (p.edge && (browsing || guide) && visible(p.edge)));
    if (wants) {
      showing.add(p.id);
      if (localCache.has(p.id)) frameStreets.set(p.id, localCache.get(p.id));
      else if (split) {
        const window = windowFor(p);
        if (window === null) missingWindows.add(p.id);
        else if (window) frameStreets.set(p.id, window);
      } else if (!pending.has(p.id) && !failedStreets.has(p.id)) {
        details(p.id).catch(() => {
          failedStreets.add(p.id);
          drawSoon();
        });
      }
    }
    if (designed && nearby && scale > 0.003) {
      const opacity = printOpacity(scale, frameStreets.has(p.id), wants);
      if (opacity) towns.push([p, opacity]);
    }
  }
  for (const id of streetWindows.keys()) if (!showing.has(id)) streetWindows.delete(id);
  // Trim only between complete frames. In-flight cells must be able to
  // finish together on large displays, even if they exceed the cache budget.
  if (!streetPending.size && showing.size === frameStreets.size + missingWindows.size)
    while (streetCache.size > 48) streetCache.delete(streetCache.keys().next().value);
  return { towns, showing, missingWindows };
}
