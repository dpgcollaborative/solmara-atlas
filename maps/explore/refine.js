// Keep the country interactive while a closer view fills in. A short delay
// avoids requesting every district passed through during a camera flight.
const refinements = new Map();
let refineTimer,
  refineKey = "";
function refineView(towns) {
  const wanted = new Set();
  const siteIds = new Set();
  if (theme === "history" && state.topic === "urban" && (scale > 0.045 || (selected && scale > 0.015))) {
    for (const p of bySize) if (visible(p.bounds)) siteIds.add("sites-" + p.districtId.slice(3));
  }
  for (const id of siteIds) wanted.add(id);
  if (mapOnly) {
    if (theme === "times") wanted.add("access");
    if (scale >= townPrintScale) for (const [p] of towns) wanted.add("towns-" + p.districtId.slice(3));
    if (scale > 0.009 && !regionalFill()) wanted.add("relief");
    if (scale >= 0.039) {
      wanted.add("water");
      if (!regionalFill() && theme !== "times") wanted.add("roads");
    }
    const terrain = scale > 0.008 && (state.base === "terrain" || state.mode === "fenyr");
    const hills = state.base === "map" && theme === "base" && scale > 0.024;
    // Skip highland linework when the camera is over the coastal plain.
    if (
      !regionalFill() &&
      (terrain || hills) &&
      bundle.contourBounds.some(([height, ...bounds]) => (terrain || height >= 400) && visible(bounds))
    )
      wanted.add("contours");
  }

  const key = [...wanted].sort().join("/");
  if (key !== refineKey) {
    clearTimeout(refineTimer);
    refineKey = key;
    if (key)
      refineTimer = setTimeout(() => {
        for (const id of wanted) if (!refinements.has(id)) loadRefinement(id);
      }, 140);
  }
  document.body.dataset.refined = String([...wanted].every((id) => refinements.get(id) === "loaded"));
  const failed = [...wanted].some((id) => refinements.get(id) === "failed");
  const pending = (id) => !refinements.has(id) || refinements.get(id) === "pending";
  historyDetail = !siteIds.size
    ? ""
    : [...siteIds].some((id) => refinements.get(id) === "failed")
      ? "failed"
      : [...siteIds].some(pending)
        ? "pending"
        : "ready";
  const loading =
    historyDetail === "pending"
      ? "Loading site locations…"
      : wanted.has("access") && pending("access")
        ? "Loading travel times…"
        : "";
  return { failed, loading };
}

async function loadRefinement(id) {
  refinements.set(id, "pending");
  try {
    const sitesTile = id.startsWith("sites-");
    const part = sitesTile ? await historyFile("history-" + id) : await unpack(readTile("detail-" + id));
    if (sitesTile) {
      for (const [key, points] of Object.entries(decodeHistorySites(part))) historySites.set(key, points);
    } else if (id === "relief") {
      const samples = restoreHeights(await unpack(part.grid, true));
      const model = groundModel(part.dem, samples, atlas.cover, atlas.places);
      dem = part.dem;
      heights = samples;
      groundData = model;
      surfaces.clear();
      ruralSheets.clear();
    } else if (id === "access") {
      atlas.reach.roads = part;
      timePaths.clear();
    } else if (id.startsWith("towns-")) {
      for (const [key, print] of Object.entries(part)) {
        const p = places.get(key);
        p.print = print;
        prints.delete(p);
      }
    } else {
      decodeLines(part);
      for (const [name, lines] of Object.entries(part)) {
        prepareLines(lines);
        atlas[name] = lines;
      }
    }
    refinements.set(id, "loaded");
  } catch (error) {
    refinements.set(id, "failed");
    if (id === "access" && theme === "times") toast("Travel bands unavailable. Retry when connected.");
  }
  drawSoon();
}
