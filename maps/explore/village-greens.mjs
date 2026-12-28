import { fits, bounds } from "./capital-greens.mjs";

const round = (value) => Math.round(value * 10) / 10;
const point = (x, y) => [x, y, x, y];

// Use the whole disk, including the space between neighbouring samples of
// a garden strip. Clip long off-map lines to the local index, never the land.
export function clearings(raw, chart, centre, limit, maxRadius = 6) {
  const cells = new Map(),
    cell = (x) => Math.floor(x / 32);
  const [east, north] = centre;
  function reserve(flat, gap, side) {
    const [l, b, r, t] = bounds(flat),
      pad = gap + maxRadius;
    for (let i = cell(Math.max(east - limit, l - pad)); i <= cell(Math.min(east + limit, r + pad)); i++)
      for (let j = cell(Math.max(north - limit, b - pad)); j <= cell(Math.min(north + limit, t + pad)); j++) {
        const key = i + "," + j;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push({ flat, gap, side });
      }
  }
  for (const [, roof, lot] of raw.buildings) {
    reserve(lot, 0.5, "outside");
    reserve(roof, 0.5, "outside");
  }
  for (const [k, , line] of raw.lines)
    if (k !== "contour") reserve(line, { road: 4.5, lane: 3, river: 14 }[k] ?? 1.6);
  for (const door of raw.doors) {
    reserve(door.path, 1.3);
    if (door.tail != null) reserve([door.gx, door.gy, ...raw.nodes[door.tail].slice(0, 2)], 1.3);
  }
  for (const [x, y, next] of raw.nodes)
    if (next != null) reserve([x, y, ...raw.nodes[next].slice(0, 2)], 1.3);
  if (raw.site) {
    reserve(raw.site.outline, 2, "outside");
    reserve(raw.site.path, 1.5);
    for (const [, , , pad] of raw.site.pads) reserve(pad, 1, "outside");
  }
  for (const [, x, y] of raw.stops) reserve(point(x, y), 2.5);
  for (const { xy } of chart.sites) reserve(point(...xy), 3);
  for (const [layer, gap] of [
    [chart.roads, 4.5],
    [chart.rivers, 14],
  ]) {
    for (const { xy } of layer)
      for (let i = 1; i < xy.length; i++) {
        const line = [...xy[i - 1], ...xy[i]];
        if (!fits(line, east, north, limit + gap)) reserve(line, gap);
      }
  }
  for (const { xy } of [...chart.lakes, ...chart.fields]) {
    const ring = xy.flat();
    if (!fits(ring, east, north, limit + 2, "outside")) reserve(ring, 2, "outside");
  }
  const shores = [
    raw.areas.find(([k]) => k === "land")[2],
    chart.islands.find(({ name }) => name === (raw.id === "ST-0739" ? "Pyr" : "Solmara")).xy.flat(),
  ].filter((ring) => !fits(ring, east, north, limit + 2, "inside"));
  function clear(x, y, r) {
    if (Math.hypot(x - east, y - north) + r > limit) return false;
    for (const { flat, gap, side } of cells.get(cell(x) + "," + cell(y)) || [])
      if (!fits(flat, x, y, r + gap, side)) return false;
    return shores.every((ring) => fits(ring, x, y, r + 2, "inside"));
  }
  return { clear, reserve };
}

function contourBearing(raw, x, y) {
  let angle,
    distance = Infinity;
  for (const [kind, , line] of raw.lines) {
    if (kind !== "contour") continue;
    for (let i = 2; i < line.length; i += 2) {
      const a = line[i - 2],
        b = line[i - 1],
        dx = line[i] - a,
        dy = line[i + 1] - b;
      const t = Math.max(0, Math.min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
      const d = (x - a - dx * t) ** 2 + (y - b - dy * t) ** 2;
      if (d < distance) {
        distance = d;
        angle = Math.atan2(dy, dx);
      }
    }
  }
  return angle;
}

// All coordinates are EPSG:32744 metres. These are illustrative groups
// around existing footpaths and plots, without additional land records.
export function villageGreens(raw, chart) {
  if (!["ST-0739", "ST-0901"].includes(raw.id)) throw Error("Review village planting for " + raw.id);
  const island = raw.id === "ST-0739",
    limit = island ? 700 : 450;
  const centre = chart.places.find((p) => p.id === raw.id).xy;
  const { clear, reserve } = clearings(raw, chart, centre, limit);
  let seed = island ? 739 : 901;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  }
  const trees = [],
    gardens = [];
  function plant(x, y, r, kind) {
    x = round(x);
    y = round(y);
    r = round(r);
    if (!clear(x, y, r)) return false;
    trees.push([x, y, r, kind]);
    reserve(point(x, y), r + 0.15);
    return true;
  }
  // The actual landmark, path and nearest gate must remain legible.
  const anchors = raw.stops.filter(([label]) => label.endsWith("tree")).map(([, x, y]) => [x, y]);
  if (!island) anchors.push(centre);
  for (const [x, y] of anchors)
    for (let i = 0; i < 140; i++) {
      const a = i * 2.4,
        d = 8 + i * 0.12;
      if (plant(x + d * Math.cos(a), y + d * Math.sin(a), i < 60 ? 4.7 : 3.6, "shade")) break;
    }

  function strip(x, y, angle, length, width, bow, kind) {
    const u = Math.cos(angle),
      v = Math.sin(angle);
    const xy = (d, h) => [round(x + d * u - h * v), round(y + d * v + h * u)];
    // Each pair of sections makes a trapezoid. A disk around its midpoint
    // encloses its four corners, including the two rounds to decimetres.
    const left = [],
      right = [];
    for (let i = 0; i < 4; i++) {
      const t = i * 0.5 - 1,
        h = bow * (1 - t * t),
        end = bow * (1 - (t + 0.5) ** 2);
      const radius = Math.hypot(length / 8 + 0.15, width / 2 + Math.abs(h - end) / 2 + 0.15);
      if (!clear(...xy(((t + 0.25) * length) / 2, (h + end) / 2), radius)) return;
    }
    for (const t of [-1, -0.5, 0, 0.5, 1]) {
      const inset = width * (Math.abs(t) === 1 ? 0.3 + random() * 0.13 : 0.47 + random() * 0.03);
      const d = (t * length) / 2,
        h = bow * (1 - t * t);
      left.push(...xy(d, h - inset));
      right.unshift(...xy(d, h + inset));
    }
    const ring = [...left, ...right];
    gardens.push([kind, ring]);
    reserve(ring, 0.45, "outside");
  }
  // Kitchen gardens sit beside a dwelling. In the highlands
  // align successive terraces to the nearest mapped contour tangent.
  for (const [, roof, lot, use] of raw.buildings) {
    if (!["housing", "mixed"].includes(use) || random() < 0.18) continue;
    const [w, s, e, n] = bounds(lot),
      x = (w + e) / 2,
      y = (s + n) / 2;
    const angle = island ? Math.atan2(roof[3] - roof[1], roof[2] - roof[0]) : contourBearing(raw, x, y);
    const width = island ? 4 + random() * 3 : 3 + random() * 2;
    const length = island ? 10 + random() * 9 : 15 + random() * 15;
    const bow = (random() - 0.5) * width * 0.6;
    const side = random() < 0.5 ? 1 : -1;
    const count = island ? 3 : 4;
    const before = gardens.length;
    for (const sign of [side, -side]) {
      if (gardens.length > before) break;
      for (let i = 0; i < count; i++) {
        const offset =
          sign *
          ((Math.abs(Math.sin(angle)) * (e - w) + Math.abs(Math.cos(angle)) * (n - s)) / 2 +
            width * 0.5 +
            2 +
            i * (width + 2.6));
        const kind = island ? (random() < 0.2 ? "yard" : "garden") : random() < 0.8 ? "beds" : "garden";
        strip(
          x - offset * Math.sin(angle),
          y + offset * Math.cos(angle),
          angle,
          length * (0.8 + random() * 0.2),
          width,
          bow,
          kind
        );
      }
    }
  }

  function grove(x, y, angle, kind, n) {
    // Broken drifts of palms lean along a common wind. A shorter cross-axis
    // and a little variation keep the fruit trees close to one another.
    const u = Math.cos(angle),
      v = Math.sin(angle);
    for (let i = 0; i < n; i++) {
      const d = (random() - 0.5) * Math.sqrt(n) * 12,
        h = (random() - 0.5) * Math.sqrt(n) * 6;
      const r =
        kind === "palm" ? 1.5 + random() * 1.7 : kind === "pine" ? 1.8 + random() * 2.2 : 2 + random() * 2.3;
      plant(x + d * u - h * v, y + d * v + h * u, r, kind);
    }
  }
  for (const [kind, , line] of raw.lines) {
    if (kind !== "path" && kind !== "trail") continue;
    for (let i = 2; i < line.length; i += 2) {
      const x = line[i],
        y = line[i + 1],
        dx = x - line[i - 2],
        dy = y - line[i - 1];
      if (random() > Math.hypot(dx, dy) / 25) continue;
      const a = Math.atan2(dy, dx),
        offset = random() < 0.5 ? -10 : 10;
      const type = random() < 0.4 ? "orchard" : island ? "palm" : "shade";
      grove(x - offset * Math.sin(a), y + offset * Math.cos(a), type === "palm" ? -0.32 : a, type, 13);
    }
  }
  for (const [kind, , park] of raw.areas) {
    if (kind !== "park") continue;
    const [w, s, e, n] = bounds(park);
    for (let i = 0; i < ((e - w) * (n - s)) / 650; i++) {
      const x = w + random() * (e - w),
        y = s + random() * (n - s);
      if (fits(park, x, y, 6, "inside"))
        grove(x, y, island ? -0.32 : contourBearing(raw, x, y), island ? "shade" : "pine", 12);
    }
  }
  // Beyond the paths, vary the density of larger stands and leave glades.
  for (let i = 0; i < (limit * limit) / 2500; i++) {
    const a = random() * Math.PI * 2,
      d = Math.sqrt(random()) * limit;
    const x = centre[0] + d * Math.cos(a),
      y = centre[1] + d * Math.sin(a);
    const type = random() < 0.26 ? "orchard" : island ? "palm" : "pine";
    const angle = island ? -0.32 + (random() - 0.5) * 0.8 : contourBearing(raw, x, y);
    grove(x, y, angle, type, 12 + Math.floor(random() * 26));
  }
  return { trees, gardens };
}
