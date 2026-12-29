import { historyYear } from "./history.mjs";
import { climateState } from "./climate.mjs";

export function dayLabel(s) {
  return new Date(s + "T12:00Z")
    .toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })
    .replace(/^0/, "");
}
export function normalize(s) {
  return s
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}
export function lookup(index, input, limit = 8, names = index) {
  const query = normalize(input);
  const tokens = query.split(" ").filter(Boolean);
  if (!tokens.length) return [];
  const result = [];
  for (let i = 0; i < names.length && result.length < limit; i++)
    if (normalize(names[i]) === query) result.push(i);
  for (let i = 0; i < index.length && result.length < limit; i++) {
    if (result.includes(i)) continue;
    const words = normalize(index[i]).split(" ");
    if (tokens.every((t) => words.some((w) => (/^\d+$/.test(t) ? t === w : w.startsWith(t))))) result.push(i);
  }
  return result;
}
export function entrance({ origin: [e, n] }, [, , path]) {
  return [(Math.round(e * 100) + path[0]) / 100, (Math.round(n * 100) + path[1]) / 100];
}
export const townKeys = { eastmere: "0012", marindi: "0516", odrena: "0692", orvan: "0904" };
export function villageMode(mode) {
  return mode === "pyr" || mode === "fenyr" || Object.hasOwn(townKeys, mode);
}
export function storyState(url) {
  const [chapter, query] = url.replace(/^#/, "").split("?");
  const [raw, num] = chapter.split("/");
  const q = new URLSearchParams(query);
  function choice(key, options) {
    return options.includes(q.get(key)) ? q.get(key) : options[0];
  }
  const village = villageMode(raw);
  const mode = village || ["nela", "halvi", "navaro"].includes(raw) ? raw : "explore";
  const step =
    Math.max(
      0,
      Math.min(
        Object.hasOwn(townKeys, mode)
          ? 2
          : village || mode === "halvi"
            ? 4
            : mode === "nela"
              ? 6
              : mode === "navaro"
                ? 7
                : 0,
        (Number(num) || 1) - 1
      )
    ) | 0;
  if (village) {
    for (const k of ["layer", "measure", "retry", "check", "delay", "phase"]) q.delete(k);
    if (Object.hasOwn(townKeys, mode)) q.delete("weather");
    const code = townKeys[mode] || (mode === "pyr" ? "0739" : "0901");
    const door = new RegExp("^D-" + code + "-\\d+" + (mode === "marindi" ? "X?" : "") + "$");
    const islander = mode === "pyr" && step === 0 && /^(ST-0739|LC-030310-0[1-7])$/.test(q.get("pick"));
    if (!islander && !door.test(q.get("pick"))) q.delete("pick");
  } else if (mode === "navaro") {
    for (const k of ["layer", "view", "measure", "retry", "check", "delay", "weather"]) q.delete(k);
  } else {
    q.delete("phase");
    if (mode !== "explore" || (q.has("layer") && q.get("layer") !== "places")) q.delete("buildings");
  }
  const topic =
    mode === "explore" && q.get("layer") === "history"
      ? choice("topic", ["population", "urban", "infrastructure"])
      : "population";
  const access = mode === "explore" && q.get("layer") === "access";
  const guide = mode === "navaro" && step !== 3 && step !== 5;
  const extent =
    mode === "navaro" && step === 0 && !q.get("pick")
      ? choice("extent", ["city", "commune", "district"])
      : "city";
  const block =
    guide && step === 0 && extent === "city"
      ? choice("block", ["", "olive", "quay", "civic", "garden", "court", "hill"])
      : "";
  // A local comparison belongs to one selected entrance. Following a
  // guide, selecting another place or opening a layer starts afresh.
  const entranceView = village
    ? q.get("pick")?.startsWith("D-")
    : mode === "explore" &&
      (!q.has("layer") || q.get("layer") === "places") &&
      /^(?:ST-\d{4}|LC-\d{6}-\d{2})\.\d+$/.test(q.get("pick"));
  const layout =
    (guide && extent === "city") || entranceView
      ? choice(
          "layout",
          block && !q.get("pick") ? ["proposed", "register", "compare"] : ["proposed", "register"]
        )
      : "proposed";
  return {
    mode,
    step,
    extent,
    block,
    layout,
    base: choice("base", ["map", "terrain", "aerial"]),
    weather: choice("weather", access ? ["rain", "dry"] : ["dry", "rain"]),
    check: choice("check", ["matched", "unmatched", "unavailable", "refused"]),
    retry: q.get("retry") === "1",
    layer: choice("layer", [
      "places",
      "health",
      "civil",
      "cash",
      "markets",
      "schools",
      "access",
      "older",
      "climate",
      "history",
    ]),
    topic,
    at: historyYear(topic, mode === "explore" && q.get("layer") === "history" ? q.get("at") : null),
    ...climateState(mode === "explore" && q.get("layer") === "climate" ? q : new URLSearchParams()),
    measure: choice("measure", ["share", "people"]),
    view: village
      ? mode === "pyr" && step === 1 && !q.get("pick")
        ? choice("view", ["auto", "landing"])
        : "auto"
      : mode === "explore" &&
          (!q.has("layer") || q.get("layer") === "places") &&
          /^(ST-\d{4}|LC-\d{6}-\d{2})$/.test(q.get("pick"))
        ? choice("view", ["auto", "times", "streets"])
        : choice("view", ["auto", "times"]),
    delay: q.get("delay") === "1",
    buildings: choice("buildings", ["raised", "flat"]),
    phase: choice("phase", ["initial", "recovery", "closed", "baseline"]),
    pick: q.get("pick") || "",
  };
}
export function linkFor(s) {
  const q = new URLSearchParams();
  const defaults = storyState("");
  if (s.mode === "explore" && s.layer === "access") defaults.weather = "rain";
  if (s.layer === "climate")
    defaults.metric = climateState(new URLSearchParams({ climate: s.climate })).metric;
  for (const key of [
    "weather",
    "base",
    "check",
    "retry",
    "layer",
    "measure",
    "view",
    "delay",
    "buildings",
    "phase",
    "extent",
    "block",
    "layout",
    "pick",
    ...(s.mode === "explore" && s.layer === "history" ? ["topic", "at"] : []),
    ...(s.mode === "explore" && s.layer === "climate"
      ? Object.keys(climateState(new URLSearchParams()))
      : []),
  ]) {
    if (s[key] !== defaults[key]) q.set(key, s[key] === true ? "1" : s[key]);
  }
  return "#" + s.mode + "/" + (s.step + 1) + (q.size ? "?" + q : "");
}

// Iterative line simplification, in metres. Only used for distant drawings.
export function outline(xy, tolerance) {
  if (xy.length < 3) return xy;
  const keep = new Uint8Array(xy.length);
  const stack = [[0, xy.length - 1]];
  while (stack.length) {
    const [a, b] = stack.pop();
    keep[a] = keep[b] = 1;
    const [x, y] = xy[a],
      dx = xy[b][0] - x,
      dy = xy[b][1] - y;
    let best = tolerance * tolerance,
      split;
    for (let i = a + 1; i < b; i++) {
      const px = xy[i][0] - x,
        py = xy[i][1] - y;
      const t = Math.max(0, Math.min(1, (px * dx + py * dy) / (dx * dx + dy * dy || 1)));
      const d = (px - t * dx) ** 2 + (py - t * dy) ** 2;
      if (d > best) {
        split = i;
        best = d;
      }
    }
    if (split) stack.push([a, split], [split, b]);
  }
  return xy.filter((_, i) => keep[i]);
}

// A building can be mapped even when the offer at its door is hypothetical.
export function serviceStatus(site) {
  if (site.source !== "scenario") return "";
  if (site.door) return "Candidate";
  return site.service === "markets" ? "Proposed" : "Scenario";
}

export function serviceLabel(site) {
  const status = serviceStatus(site);
  const kind = site.kind.replaceAll("-", " ");
  if (status) return status + " " + kind + (site.door ? "" : " · settlement proxy");
  return kind + (site.service?.includes("outreach") ? " · visiting" : "");
}
