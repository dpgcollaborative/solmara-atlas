import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { features } from "./atlas.mjs";
import { readAddressPlace } from "./local.mjs";
import { bounds, fits } from "./capital-greens.mjs";
import { hillsideRelief } from "./slope.mjs";
import { streetLife } from "./street-life.mjs";
import { quayDetails } from "./quays.mjs";
import { fieldLandscape } from "./fields.mjs";

export function settlementStyles(chart) {
  const file = "growth/national/settlements.csv";
  const bytes = readFileSync(new URL("../../data/" + file, import.meta.url));
  assert.equal(
    createHash("sha256").update(bytes).digest("hex"),
    "d036cca3a2c635e2154b1865b076493d8bd01951aa3cadb0ee1395927955aafa",
    "Review G2 development patterns"
  );
  const rows = features(file).map(({ properties: p }) => [p.place_id, p.style]);
  const styles = new Map(rows);
  assert.equal(rows.length, chart.places.length);
  for (const p of chart.places) assert.ok(styles.has(p.id), p.id);
  return styles;
}

// Index shore edges by latitude. A crown must be wholly on land in both
// the detailed local register and the smaller national chart.
function shore(rings) {
  const rows = new Map(),
    band = (n) => Math.floor(n / 40);
  for (const ring of rings)
    for (let i = 0; i < ring.length; i += 2) {
      const j = (i + 2) % ring.length,
        a = ring[i],
        b = ring[i + 1],
        c = ring[j],
        d = ring[j + 1];
      const edge = [a, b, c, d];
      for (let k = band(Math.min(b, d) - 6); k <= band(Math.max(b, d) + 6); k++) {
        if (!rows.has(k)) rows.set(k, []);
        rows.get(k).push(edge);
      }
    }
  return (x, y, r) => {
    let land = false;
    for (const edge of rows.get(band(y)) || []) {
      const [a, b, c, d] = edge;
      if (b > y !== d > y && x < a + ((c - a) * (y - b)) / (d - b)) land = !land;
      if (x + r >= Math.min(a, c) && x - r <= Math.max(a, c) && !fits(edge, x, y, r)) return false;
    }
    return land;
  };
}

function exclusions(size) {
  const cells = new Map(),
    cell = (v) => Math.floor(v / size);
  function reserve(flat, gap, side, skip) {
    const [l, b, r, t] = bounds(flat),
      pad = gap + 5;
    const feature = { flat, gap, side };
    for (let x = cell(l - pad); x <= cell(r + pad); x++)
      for (let y = cell(b - pad); y <= cell(t + pad); y++) {
        const key = x * 1e6 + y;
        if (skip?.(key)) continue;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push(feature);
      }
  }
  function line(flat, gap, skip) {
    for (let i = 2; i < flat.length; i += 2) {
      const x = flat[i - 2],
        y = flat[i - 1],
        dx = flat[i] - x,
        dy = flat[i + 1] - y;
      const n = Math.max(1, Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)) / size));
      for (let k = 0; k < n; k++)
        reserve(
          [x + (k * dx) / n, y + (k * dy) / n, x + ((k + 1) * dx) / n, y + ((k + 1) * dy) / n],
          gap,
          undefined,
          skip
        );
    }
  }
  function clear(x, y, r) {
    for (const { flat, gap, side } of cells.get(cell(x) * 1e6 + cell(y)) || [])
      if (!fits(flat, x, y, r + gap, side)) return false;
    return true;
  }
  return { reserve, line, clear };
}

// Address chunks include long stretches of the same regional road. A road
// does not establish a settlement boundary. Keep verge trees only in cells
// near this place's roofs, leaving mixed cells by neighbours' doors bare.
const setbacks = { road: 4.5, lane: 3, river: 14 };
function plantingLimits(places) {
  const size = 48,
    cells = new Map(),
    streets = exclusions(size);
  const cell = (v) => Math.floor(v / size);
  function mark(id, x1, y1, x2, y2, roof = false) {
    // The largest crown is 4.3 m. Six metres also clears the approach.
    const pad = roof ? 15 : 6;
    for (let x = cell(Math.min(x1, x2) - pad); x <= cell(Math.max(x1, x2) + pad); x++)
      for (let y = cell(Math.min(y1, y2) - pad); y <= cell(Math.max(y1, y2) + pad); y++) {
        const key = x * 1e6 + y;
        const entry = cells.get(key);
        if (!entry) cells.set(key, { id, roof });
        else if (entry.id !== id) entry.id = null;
        else if (roof) entry.roof = true;
      }
  }
  for (const { id } of places) {
    const raw = readAddressPlace(id);
    for (const [, ring] of raw.buildings) mark(id, ...bounds(ring), true);
    for (const d of raw.doors) {
      mark(id, ...bounds(d.path));
      if (d.tail != null) mark(id, d.gx, d.gy, raw.nodes[d.tail][0], raw.nodes[d.tail][1]);
    }
    for (const [x, y, j] of raw.nodes) if (j != null) mark(id, x, y, raw.nodes[j][0], raw.nodes[j][1]);
    // Distinct towns can include the same road. Keep the actual clearance
    // around its centreline rather than removing trees in its entire cell.
    // The local check already covers this place's cells. If another place
    // later claims one too, the mixed cell will be rejected outright.
    const local = (key) => cells.get(key)?.id === id;
    for (const [kind, , line] of raw.lines)
      if (kind !== "contour") streets.line(line, setbacks[kind] ?? 1.65, local);
  }
  return (id, [x, y, r], verge) => {
    const entry = cells.get(cell(x) * 1e6 + cell(y));
    if (verge && !entry?.roof) return false;
    return (!entry || entry.id === id) && streets.clear(x, y, r);
  };
}

const dot = (x, y) => [x, y, x, y];
export function plantEdges(chart) {
  const local = plantingLimits(chart.places);
  const atlas = exclusions(80),
    land = shore(chart.islands.map((v) => v.xy.flat()));
  for (const f of chart.rivers) atlas.line(f.xy.flat(), 14);
  for (const f of chart.roads) atlas.line(f.xy.flat(), 4.5);
  for (const f of [...chart.lakes, ...chart.fields]) atlas.reserve(f.xy.flat(), 1, "outside");
  for (const s of chart.sites) atlas.reserve(dot(...s.xy), 3);
  return function plant(raw, style, apron, featured = false) {
    const treeLine = shore(raw.areas.filter((a) => a[0] === "land").map((a) => a[2]));
    const { reserve, clear, line } = exclusions(24);
    if (apron) reserve(apron, 1, "outside");
    for (const [, ring] of raw.buildings) reserve(ring, 0.44, "outside");
    for (const [kind, , ring] of raw.areas)
      if (kind === "field" || kind === "lake") reserve(ring, 1, "outside");
    for (const [kind, , way] of raw.lines) if (kind !== "contour") line(way, setbacks[kind] ?? 1.65);
    for (const d of raw.doors) {
      line(d.path, 1.15);
      if (d.tail != null) line([d.gx, d.gy, ...raw.nodes[d.tail].slice(0, 2)], 1.15);
    }
    for (const [x, y, j] of raw.nodes) if (j != null) line([x, y, ...raw.nodes[j].slice(0, 2)], 1.15);
    if (raw.site) {
      reserve(raw.site.outline, 2, "outside");
      line(raw.site.path, 1.5);
      for (const [, , , pad] of raw.site.pads) reserve(pad, 1, "outside");
    }
    for (const [, x, y] of raw.stops) reserve(dot(x, y), 2.5);
    const trees = [];
    let seed = Number(raw.id.replace(/\D/g, ""));
    const random = () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 2 ** 32;
    };
    const coastal = ["Port approaches", "Shoreline lanes", "Island footpaths"].includes(style),
      hill = style === "Hillside paths";
    const garden = ["Farm tracks", "Irrigated plots", "Inland gardens", "Market streets"].includes(style);
    const species = () =>
      coastal && random() < 0.56
        ? "palm"
        : hill && random() < 0.65
          ? "pine"
          : garden && random() < 0.47
            ? "orchard"
            : "shade";
    function seedling(a, b, metres, kind) {
      const x = Math.round(a * 10) / 10,
        y = Math.round(b * 10) / 10,
        r = Math.round(metres * 10) / 10;
      if (!clear(x, y, r) || !atlas.clear(x, y, r) || !land(x, y, r + 0.9) || !treeLine(x, y, r + 0.3))
        return false;
      reserve(dot(x, y), r + 0.14);
      trees.push([x, y, r, kind]);
      return true;
    }
    // Shade the edges of longer stretches, leaving access to every gate.
    for (const [kind, , flat] of raw.lines) {
      if (!["lane", "road", "path", "trail"].includes(kind)) continue;
      const spacing = featured ? 9 : 24,
        side = kind === "road" ? 8 : kind === "lane" ? 6 : 4.5;
      for (let i = 2; i < flat.length; i += 2) {
        const x = flat[i - 2],
          y = flat[i - 1],
          dx = flat[i] - x,
          dy = flat[i + 1] - y;
        const len = Math.hypot(dx, dy);
        for (let d = random() * spacing; d < len; d += spacing) {
          const off = (random() < 0.5 ? 1 : -1) * (side + random() * 1.7);
          seedling(
            x + (d * dx - off * dy) / len,
            y + (d * dy + off * dx) / len,
            1.65 + random() * 1.54,
            species()
          );
        }
      }
    }
    const verges = trees.length;
    for (const [kind, , plot] of raw.areas)
      if (kind === "park") {
        const [l, b, r, t] = bounds(plot);
        for (let n = 0; n < Math.min(350, ((r - l) * (t - b)) / (featured ? 100 : 310)); n++) {
          const x = l + random() * (r - l),
            y = b + random() * (t - b);
          if (fits(plot, x, y, 2, "inside")) seedling(x, y, 2.1 + random() * 2.2, species());
        }
      }
    // A repeated planting rhythm at the back and sides of each house.
    for (const [, , plot, use] of raw.buildings) {
      if (use === "store" || (!featured && random() < 0.32)) continue;
      const [l, b, r, t] = bounds(plot);
      const cx = (l + r) / 2,
        cy = (b + t) / 2;
      let remaining = featured ? (garden || hill ? 4 : 3) : 1;
      const start = Math.floor((random() * plot.length) / 2) * 2;
      for (let i = 0; i < plot.length * 2 && remaining; i += 2) {
        const j = (i + start) % plot.length;
        const weight = i >= plot.length ? 0.87 : 1.28 + random() * 0.31;
        if (
          seedling(
            cx + weight * (plot[j] - cx),
            cy + weight * (plot[j + 1] - cy),
            1 + random() * (featured ? 2.45 : 1.88),
            species()
          )
        )
          remaining--;
      }
    }
    // Clip after seeding so removing an outlier cannot change other gardens.
    return trees.filter((tree, i) => local(raw.id, tree, i < verges));
  };
}

export function settlementTiles(chart, dem) {
  const styles = settlementStyles(chart),
    plant = plantEdges(chart);
  return (d, mode) => {
    const raw = readAddressPlace(d.id),
      style = styles.get(d.id);
    const offset = (ring) => ring.map((v, i) => Math.round((v - d.origin[i % 2]) * 100));
    const fabric = {
      style,
      village: mode,
      gardens: [],
      profiles: raw.buildings.map((row, i) => {
        const p = row[8];
        assert.deepEqual(d.buildings[i][0], offset(row[1]));
        return [0, p[0], p[5], row[6], p[2], p[3]];
      }),
      lots: raw.buildings.map((r) => offset(r[2])),
      parks: raw.areas.filter((a) => a[0] === "park").map((a) => a[2]),
    };
    if (mode === "marindi" || mode === "eastmere") fabric.quay = quayDetails(d, raw, chart, style);
    fabric.trees = plant(raw, style, fabric.quay?.apron.flat(), !!mode);
    if (mode === "odrena" || mode === "orvan") {
      const { trees, ...fields } = fieldLandscape(d, raw, chart, dem, style, fabric);
      fabric.fields = fields;
      fabric.trees.push(...trees);
    }
    if (mode === "orvan") fabric.relief = hillsideRelief(d.id, dem);
    if (mode) fabric.life = streetLife(d, raw, chart, style, fabric);
    return fabric;
  };
}

export function publicStreets(roads) {
  return roads.filter((r) => !r.approach);
}

// Only the buildings set the radius of local colour. An address file also
// includes stretches of highway several kilometres beyond its homes.
export function centralBlock(d) {
  let far = 0;
  for (const [ring] of d.buildings) {
    for (let i = 0; i < ring.length; i += 2) far = Math.max(far, Math.hypot(ring[i], ring[i + 1]));
  }
  return { style: d.fabric.style, radius: Math.ceil(far / 100) + 210 };
}
