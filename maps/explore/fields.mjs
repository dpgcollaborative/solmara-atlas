import { clearings } from "./village-greens.mjs";
import { groundSample } from "./village-data.mjs";

// Delete only redundant vertices on the far side of the same half-plane.
// Both the original and the replacement edges stay outside the work area.
// This keeps the complete local coast for disk tests even at headlands.
function localShore(xy, centre, extent) {
  for (const axis of [0, 1]) {
    for (const sign of [-1, 1]) {
      const beyond = (p) => (p[axis] - centre[axis]) * sign > extent;
      xy = xy.filter((p, i) => !beyond(p) || !beyond(xy.at(i - 1)) || !beyond(xy[(i + 1) % xy.length]));
    }
  }
  return xy;
}

function farmland(tile, raw, chart, fabric, extent) {
  const centre = tile.origin;
  const islands = chart.islands.map((land) => ({
    ...land,
    xy: localShore(land.xy, centre, extent + 50),
  }));
  const { clear, reserve } = clearings(raw, { ...chart, islands }, centre, extent, 24);
  for (const [kind, , ring] of raw.areas)
    if (kind === "park" || kind === "field") reserve(ring, 1.5, "outside");
  for (const [, flat] of fabric.gardens ?? [])
    reserve(
      flat.map((v, i) => centre[i % 2] + v / 100),
      0.6,
      "outside"
    );
  for (const [x, y, r] of fabric.trees ?? []) reserve([x, y, x, y], r + 0.4);
  // Keep the neighbouring hamlet's entire footprint and approach clear.
  for (const { id, xy } of chart.places) if (id !== tile.id) reserve([...xy, ...xy], 550);
  return { clear, reserve };
}

// Cover the entire quadrilateral between consecutive sections, not only
// the edge samples. Include rounding to the tile's centimetre grid.
function freeSection(clear, points) {
  const x = points.reduce((s, p) => s + p[0], 0) / points.length;
  const y = points.reduce((s, p) => s + p[1], 0) / points.length;
  const r = Math.max(...points.map(([a, b]) => Math.hypot(a - x, b - y))) + 2.45;
  return r <= 24 && clear(x, y, r);
}

// Illustrative only. The 100 m relief determines a patch's bearing, bend
// and width. Its values cannot locate a real wall, crop or water source.
export function fieldLandscape(tile, source, chart, dem, style, fabric = {}) {
  const hill = style === "Hillside paths";
  if (!hill && style !== "Irrigated plots") throw Error("Unknown farm landscape " + style);
  const [east, north] = tile.origin;
  const extent = hill ? 850 : 1500;
  const { clear, reserve } = farmland(tile, source, chart, fabric, extent);
  const strips = [],
    channels = [],
    ponds = [],
    trees = [];
  let seed = 1;
  for (const ch of tile.id) seed = Math.imul(31, seed) + ch.charCodeAt(0);
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  }
  const pack = (ring) => ring.map((v, i) => Math.round((v - tile.origin[i % 2]) * 100));
  // Offshore cells have no land elevation. Avoid estimating a grade there.
  const z = (x, y) => groundSample(dem, [x, y]) ?? NaN;
  function slope(x, y) {
    const d = dem.step * 0.65;
    const dx = (z(x + d, y) - z(x - d, y)) / (2 * d);
    const dy = (z(x, y + d) - z(x, y - d)) / (2 * d);
    return [Math.atan2(-dx, dy), Math.hypot(dx, dy)];
  }

  function group(x, y) {
    if (!clear(x, y, 12)) return;
    const [bearing, grade] = slope(x, y);
    if (!Number.isFinite(grade)) return;
    if (hill ? grade < 0.012 || grade > 0.22 : grade > 0.036) return;
    const angle = grade < 0.003 ? random() * 0.45 - 0.25 : bearing;
    const u = Math.cos(angle),
      v = Math.sin(angle);
    // Compare the contour tangent on either side of the seed. Fit a shared
    // curve so adjacent benches interlock, narrowing on steeper ground.
    const delta = (d) => Math.sin(slope(x + d * u, y + d * v)[0] - angle);
    const bend = hill ? Math.max(-0.65, Math.min(0.65, (delta(70) - delta(-70)) / 2)) : 0;
    if (!Number.isFinite(bend)) return;
    const bow = (random() > 0.5 ? 1 : -1) * (hill ? 5 + random() * 5 : 1 + random() * 1.8);
    const width = hill ? 7 + 10 / (1 + grade * 15) : 14 + random() * 9;
    const depth = 3 + Math.floor(random() * 7);
    const span = (depth * width) / 2;
    const base = random() * Math.PI;
    const colour = Math.floor(random() * 6);
    const bank = [],
      plots = [];
    function xy(d, h) {
      const t = h + (bend * d * d) / 140 + bow * (Math.cos(d / 21 + base) - Math.cos(base));
      // Shear the banks with the fall of the ground, keeping the paired
      // sides on one common curve all the way to the irrigation channel.
      const s = hill ? d : d + 6 * Math.sin(t / 36 + base);
      return [x + u * s - v * t, y + v * s + u * t];
    }
    const reach = [random() * 48 + 48, random() * 48 + 48];
    const step = hill ? 8 : 12;
    for (let i = 0; i < depth; i++) {
      const h = i * width - span;
      if (!hill && !freeSection(clear, [xy(-2, h), xy(2, h), xy(-2, h + width), xy(2, h + width)])) break;
      // Successive plots share a curved boundary with a narrow uncut lip.
      function edge(d, j) {
        return (
          j * width -
          span +
          width * (hill ? 0.2 : 0.18 * Math.min(1, Math.abs(d) / 30)) * Math.sin(base + d / 30 + j * 1.7)
        );
      }
      const sides = [];
      for (const sign of [-1, 1]) {
        const part = [];
        const length = reach[sign > 0 ? 1 : 0] * (0.65 + random() * 0.5);
        for (let s = hill ? 0 : 1.6; s < length; s += step) {
          const d = s * sign;
          const pair = [xy(d, edge(d, i) + 0.65), xy(d, edge(d, i + 1) - 0.65)];
          if (part.length && !freeSection(clear, [...part.at(-1), ...pair])) break;
          part.push(pair);
        }
        sides.push(part);
      }
      if (!hill) {
        if (!bank.length) bank.push(...xy(0, h));
        bank.push(...xy(0, h + width));
      }
      const runs = hill ? [[...sides[0].reverse(), ...sides[1].slice(1)]] : sides;
      for (const run of runs) {
        if (run.length < (hill ? 6 : 4)) continue;
        // Taper the ends of the hillside benches into the surrounding grass.
        if (hill)
          for (const pair of [run[0], run.at(-1)]) {
            const cut = 0.02 + random() * 0.14;
            for (const axis of [0, 1]) {
              const amount = (pair[1][axis] - pair[0][axis]) * cut;
              pair[0][axis] += amount;
              pair[1][axis] -= amount;
            }
          }
        const ring = [...run.map(([p]) => p), ...run.reverse().map(([, p]) => p)].flat();
        plots.push([ring, !hill && (i % 2 === 0 || run.length > 5)]);
      }
    }
    if (plots.length < 3) return;
    if (bank.length) {
      // The last reach ends inside a catchment pond if open land
      // remains above the beds. Test the connector and the entire pool.
      const h = (bank.length / 2) * width - width - span;
      for (const radius of [13, 9, 6]) {
        const c = xy(0, h + radius + 5);
        if (!clear(...c, radius + 2.5) || !freeSection(clear, [bank.slice(-2), c])) continue;
        const pond = [];
        for (let j = 0; j < 17; j++) {
          const a = (j * 2 * Math.PI) / 17;
          const r = radius * (0.85 + 0.09 * Math.sin(3 * a + base) + 0.05 * Math.sin(5 * a));
          pond.push(c[0] + r * Math.cos(a), c[1] + r * Math.sin(a));
        }
        bank.push(...c);
        ponds.push(pack(pond));
        reserve(pond, 1.7, "outside");
        break;
      }
      reserve(bank, 2);
      channels.push(pack(bank));
    }
    for (const [ring, arm] of plots) {
      reserve(ring, 1.1, "outside");
      const tone = random() < 0.37 ? colour : Math.floor(random() * 6);
      strips.push([tone, pack(ring), arm]);
    }
  }

  // Grow groups from open ground beside the settlement, leaving larger
  // gaps between farms towards the edges of the local illustration.
  function sample() {
    const angle = random() * 2 * Math.PI;
    const r = extent * (0.15 + 0.85 * random());
    return [east + r * Math.cos(angle), north + r * Math.sin(angle)];
  }
  for (let i = 0; i < (hill ? 620 : 1300); i++) group(...sample());

  function crown(x, y, kind) {
    const e = Math.round(x * 10) / 10,
      n = Math.round(y * 10) / 10;
    const r = Math.round((hill ? 17 : 14) + random() * 21) / 10;
    if (!clear(e, n, r)) return;
    trees.push([e, n, r, kind]);
    reserve([e, n, e, n], r + 0.1);
  }

  // Small copses take root at the ends of the banks. Use compact groups
  // with a ragged understory, including the spaces between adjacent farms.
  for (const [, ring] of strips) {
    const half = ring.length / 2;
    for (const i of hill ? [0, half - 2] : [half - 2]) {
      if (random() < 0.42) continue;
      const j = ring.length - i - 2;
      const x = east + (ring[i] + ring[j]) / 200,
        y = north + (ring[i + 1] + ring[j + 1]) / 200;
      const kind = hill ? (random() < 0.73 ? "pine" : "shade") : random() < 0.56 ? "palm" : "orchard";
      for (let attempt = 0; attempt < 24; attempt++) {
        const a = random() * Math.PI * 2,
          r = 3 + random() * 15;
        crown(x + Math.cos(a) * r, y + Math.sin(a) * r, kind);
      }
    }
  }

  for (let i = 0; i < (hill ? 340 : 480); i++) {
    const [x, y] = sample();
    const [a, grade] = slope(x, y);
    if (!Number.isFinite(grade)) continue;
    const kind = hill
      ? grade > 0.09 || random() < 0.63
        ? "pine"
        : "shade"
      : random() < 0.35
        ? "orchard"
        : "palm";
    const count = hill ? 20 + grade * 80 : 16;
    for (let j = 0; j < count; j++) {
      const d = (random() - 0.5) * 92,
        h = (random() - 0.5) * 23;
      crown(x + d * Math.cos(a) - h * Math.sin(a), y + d * Math.sin(a) + h * Math.cos(a), kind);
    }
  }
  return { hill, strips, channels, ponds, trees };
}
