// A level is relative to the space left by the panel. Street geometry has
// its own absolute threshold, shared with the building loader.
export const streetScale = 0.115;
export function mapLevel(zoomFromHome, scale) {
  if (scale > streetScale) return "street";
  if (zoomFromHome >= 2.25) return "settlement";
  return zoomFromHome >= 0.72 ? "commune" : "district";
}
export function styleFor(s, level) {
  if (s.mode !== "explore" || s.layer === "places") return "base";
  if (s.layer === "history") return "history";
  if (s.layer === "climate") return "climate";
  if (s.layer === "access")
    return s.view === "times" || level === "settlement" || level === "street" ? "times" : "access";
  if (s.layer === "older") return s.measure === "people" ? "people" : "older";
  return "directory";
}

// Use fixed, equally spaced stops across geographies. The two tails of
// the age scale are explicitly open in the key. Labels show actual values.
export const scales = {
  older: {
    stops: [5.5, 6, 6.5, 7, 7.5, 8],
    colors: ["#fff1c1", "#c9e6a3", "#71c9ac", "#289e9b", "#126586", "#20365e"],
  },
  access: {
    stops: [0, 20, 40, 60, 80, 100],
    colors: ["#9b3949", "#d87247", "#f6b95e", "#f4e3a1", "#65b7a3", "#04696c"],
  },
};
export function rateColor(layer, fraction) {
  const { stops, colors } = scales[layer];
  const n = colors.length - 1;
  const scalePosition = Math.max(0, Math.min(n, ((fraction * 100 - stops[0]) * n) / (stops[n] - stops[0])));
  const a = Math.min(n - 1, Math.floor(scalePosition));
  const channels = [1, 3, 5].map((i) => {
    const v = (j) => Number.parseInt(colors[j].slice(i, i + 2), 16);
    return Math.round(v(a) + (v(a + 1) - v(a)) * (scalePosition - a));
  });
  return "rgb(" + channels.join(",") + ")";
}
export function radiusFor(people) {
  return Math.sqrt(people) / 5;
}

export const bandEdges = [15, 30, 60, 120];
export const bandNames = ["≤15", "15–30", "30–60", "60–120", ">120", "No route"];
export const bandColors = ["#006463", "#2aa993", "#b2cf68", "#f6ae45", "#b93d37", "#787d8b"];
export function timeBand(t) {
  if (t == null) return 5;
  const i = bandEdges.findIndex((limit) => t <= limit);
  return i < 0 ? 4 : i;
}

// A road may approach two different hospitals. Split on both sets of time
// thresholds and test the faster direction inside each interval. Fractions
// follow the length of the polyline, including each bend, in projected metres.
export function travelBands(xy, [a, b, cost]) {
  if (a == null || b == null || cost == null) return [{ band: 5, xy }];
  if (cost === 0) return [{ band: timeBand(Math.min(a, b)), xy }];
  const distances = [0];
  for (let i = 1; i < xy.length; i++) {
    distances.push(distances[i - 1] + Math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1]));
  }
  const total = distances.at(-1);
  if (!total) return [];
  const cuts = bandEdges
    .flatMap((limit) => [(limit - a) / cost, 1 - (limit - b) / cost])
    .filter((f) => f > 0 && f < 1)
    .sort((x, y) => x - y);
  cuts.push(1);
  const parts = [];
  let start = 0,
    previous = xy[0],
    vertex = 1;
  for (const end of cuts) {
    if (end <= start) continue;
    const f = (start + end) / 2;
    const band = timeBand(Math.min(a + f * cost, b + (1 - f) * cost));
    if (parts.at(-1)?.band !== band) parts.push({ band, xy: [previous] });
    const line = parts.at(-1).xy;
    const distance = end * total;
    while (distances[vertex] < distance) {
      if (distances[vertex] > start * total) line.push(xy[vertex]);
      vertex++;
    }
    const t = (distance - distances[vertex - 1]) / (distances[vertex] - distances[vertex - 1]);
    previous = xy[vertex].map((v, i) => xy[vertex - 1][i] + t * (v - xy[vertex - 1][i]));
    line.push(previous);
    start = end;
  }
  return parts;
}
// A visible marker must beat a street address at the exact same entrance.
export function bestHit(hits, point) {
  return hits
    .filter((h) => Math.abs(h.x - point.x) <= h.w && Math.abs(h.y - point.y) <= h.h)
    .sort(
      (a, b) =>
        (b.kind === "step") - (a.kind === "step") ||
        Number(!!a.address) - Number(!!b.address) ||
        Math.hypot(a.x - point.x, a.y - point.y) - Math.hypot(b.x - point.x, b.y - point.y)
    )[0];
}
export function listings(directory, towns, level) {
  const groups = new Map();
  for (const s of directory) {
    const key =
      level === "street" ? s.xy.join() : level === "settlement" ? s.place : towns.get(s.place)[level + "Id"];
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(s);
  }
  return groups;
}
