import { features } from "./atlas.mjs";
import { fits } from "./capital-greens.mjs";
import { clearings } from "./village-greens.mjs";

const settings = {
  "ST-0012": ["Port approaches", 2600],
  "ST-0516": ["Market streets", 1900],
  "ST-0692": ["Irrigated plots", 850],
  "ST-0904": ["Hillside paths", 310],
};
let crossings;

// These are static scale cues. Only A4 roads carry motor vehicles. Use a
// separate index of street segments so each candidate can ignore its own
// segment without also ignoring a junction partway along it.
function segments(lines) {
  const cells = new Map(),
    list = [];
  const key = (x, y) => Math.floor(x / 40) * 1e6 + Math.floor(y / 40);
  for (const [kind, , line] of lines) {
    for (let i = 2; i < line.length; i += 2) {
      const flat = line.slice(i - 2, i + 2);
      const [x, y, a, b] = flat;
      list.push({ kind, flat });
      const n = Math.max(1, Math.ceil(Math.hypot(x - a, y - b) / 30));
      for (let j = 0; j <= n; j++) {
        const cell = key(x + ((a - x) * j) / n, y + ((b - y) * j) / n);
        if (!cells.has(cell)) cells.set(cell, new Set());
        cells.get(cell).add(flat);
      }
    }
  }
  function junction(x, y, own, r) {
    const k = key(x, y);
    for (const dx of [-1e6, 0, 1e6])
      for (const dy of [-1, 0, 1])
        for (const other of cells.get(k + dx + dy) || [])
          if (other !== own && !fits(other, x, y, r + 4.5)) return true;
    return false;
  }
  return { list, junction };
}

export function streetLife(tile, raw, chart, style, fabric) {
  const setting = settings[tile.id];
  if (!setting) return [];
  if (setting[0] !== style || tile.id !== raw.id) throw Error("Review streets for " + tile.id);
  const hill = style === "Hillside paths";
  const eligible = ([k]) => (hill ? k === "trail" : k === "road" || k === "lane");
  const { list, junction } = segments(raw.lines.filter(eligible));
  const { clear, reserve } = clearings(
    { ...raw, lines: raw.lines.filter((l) => !eligible(l)) },
    { ...chart, roads: [] },
    tile.origin,
    setting[1],
    3.2
  );
  crossings ??= ["crossings", "street_crossings", "net_crossings"].flatMap((layer) =>
    features("reference/solmara.gpkg", layer, "-t_srs", "EPSG:32744").map((f) => f.geometry.coordinates)
  );
  for (const [x, y] of crossings) reserve([x, y, x, y], 20);
  for (const [k, , ring] of raw.areas) if (k === "lake") reserve(ring, 2, "outside");
  if (fabric.quay) reserve(fabric.quay.apron.flat(), 1, "outside");
  for (const [x, y, r] of fabric.trees) reserve([x, y, x, y], r);

  let seed = Number(tile.id.slice(3));
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };
  const life = [];
  const cargo = style === "Port approaches" || style === "Irrigated plots";
  const roadSpacing = style === "Irrigated plots" ? 57 : 42;
  for (const { kind, flat } of list) {
    const [a, b, e, n] = flat;
    const length = Math.hypot(e - a, n - b);
    if (length < 16) continue;
    const quay = fabric.quay?.boats && Math.hypot(a - fabric.quay.centre[0], b - fabric.quay.centre[1]) < 160;
    const main = kind === "road";
    const interval = main ? roadSpacing : hill ? 51 : quay ? 30 : 440;
    for (let t = 8 + random() * Math.min(interval, length - 16); t < length - 8; t += interval) {
      if (!main && !hill && !quay && random() > length / interval) continue;
      const roll = random();
      let type;
      if (hill) type = "walk";
      else if (!main || roll < 0.21) type = random() < 0.55 ? "walk" : "cycle";
      else type = roll < (cargo ? 0.56 : 0.36) ? "truck" : "car";
      const r = { car: 2.5, truck: 3.2, cycle: 1.1, walk: 0.6 }[type];
      const side = random() < 0.5 ? 1 : -1;
      const offset = side * (main ? (type === "walk" ? 3.1 : type === "cycle" ? 2.6 : 1.7) : hill ? 0.4 : 1);
      const dx = (e - a) / length,
        dy = (n - b) / length;
      const x = Math.round((a + dx * t + dy * offset) * 100) / 100;
      const y = Math.round((b + dy * t - dx * offset) * 100) / 100;
      if (junction(x, y, flat, r) || !clear(x, y, r)) continue;
      life.push([x, y, +Math.atan2(-dy * side, dx * side).toFixed(4), type, Math.floor(random() * 6)]);
      reserve([x, y, x, y], 11);
    }
  }
  return life;
}
