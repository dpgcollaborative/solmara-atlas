import { proposedCity } from "./urban.mjs";

// A six-metre grid is about one pixel at the closest overview zoom.
// Morton order keeps successive positions close, even on a diagonal street.
function spread(v) {
  v = (v | (v << 8)) & 0x00ff00ff;
  v = (v | (v << 4)) & 0x0f0f0f0f;
  v = (v | (v << 2)) & 0x33333333;
  return (v | (v << 1)) & 0x55555555;
}

// Simplify within each junction pair before snapping to the common grid.
function simplify(line) {
  const out = [line[0], line[1]];
  function visit(a, b) {
    const x = line[a],
      y = line[a + 1],
      dx = line[b] - x,
      dy = line[b + 1] - y;
    const square = dx * dx + dy * dy || 1;
    let far = 500 ** 2,
      split;
    for (let i = a + 2; i < b; i += 2) {
      const u = line[i] - x,
        v = line[i + 1] - y;
      const t = Math.max(0, Math.min(1, (u * dx + v * dy) / square));
      const distance = (u - t * dx) ** 2 + (v - t * dy) ** 2;
      if (distance > far) {
        far = distance;
        split = i;
      }
    }
    if (split) {
      visit(a, split);
      visit(split, b);
    } else out.push(line[b], line[b + 1]);
  }
  visit(0, line.length - 2);
  return out;
}

// JSON-safe integers. One character for 0..63, otherwise use continuation
// digits with four low bits each. Skip the backslash in the ASCII range.
function encode(n) {
  let result = "";
  while (n >= 64) {
    result += String.fromCharCode(100 + (n & 15));
    n >>>= 4;
  }
  return result + String.fromCharCode(35 + n + (n >= 57));
}

const kinds = ["road", "lane", "infill", "path", "trail", "link", "passage", "jetty"];

export function townPrint(raw, zones) {
  const d = proposedCity(raw);
  const bounds = [Infinity, Infinity, -Infinity, -Infinity];
  function snap(value, axis) {
    const v = Math.round(value / 6) * 6;
    bounds[axis] = Math.min(bounds[axis], v);
    bounds[axis + 2] = Math.max(bounds[axis + 2], v);
    return v / 6;
  }
  function position(v, i) {
    return snap(d.origin[i % 2] + v / 100, i % 2);
  }
  const roofs = d.buildings.map(([ring], i) => {
    const x = ring.filter((_, i) => !(i % 2)),
      y = ring.filter((_, i) => i % 2);
    const left = Math.min(...x),
      bottom = Math.min(...y);
    const w = Math.max(...x) - left,
      h = Math.max(...y) - bottom;
    return [
      position(left + w / 2, 0),
      position(bottom + h / 2, 1),
      Math.round(w / 500),
      Math.round(h / 500),
      i,
    ];
  });
  // National roads can run kilometres past the last home. Keep a second
  // extent for the town image, including planted reserves and the fringe.
  const parks = d.fabric.parks.map((ring) => [kinds.length, ring.map((v, i) => snap(v, i % 2))]);
  const town = bounds.map((v, i) => v + (i < 2 ? -75 : 75));
  const lines = [];
  // Join adjoining segments without losing junctions or changing kind.
  const tails = new Map(),
    seen = new Set();
  for (const [kind, , path] of d.lines) {
    const k = kinds.indexOf(kind);
    if (k < 0) throw Error("Unknown street type " + kind);
    const xy = simplify(path).map(position);
    if (xy.length === 4 && xy[0] === xy[2] && xy[1] === xy[3]) continue;
    const key = [k, ...xy].join();
    if (seen.has(key)) continue;
    seen.add(key);
    const start = [k, xy[0], xy[1]].join();
    const tail = tails.get(start);
    if (tail) {
      tail.push(...xy.slice(2));
      tails.delete(start);
    } else lines.push([k, xy]);
    tails.set([k, xy.at(-2), xy.at(-1)].join(), tail || xy);
  }
  const left = bounds[0] / 6,
    bottom = bounds[1] / 6;
  function order([x, y]) {
    return spread(x - left) | (spread(y - bottom) << 1);
  }
  let previous = 0;
  let centres = "",
    sizes = "",
    streets = "";
  for (const roof of roofs.sort((a, b) => order(a) - order(b))) {
    if (zones) zones.push(d.fabric.profiles[roof[4]][0]);
    const code = order(roof);
    centres += encode(code - previous);
    previous = code;
    sizes += encode(roof[2]) + encode(roof[3]);
  }
  lines.sort((a, b) => order(a[1]) - order(b[1]));
  const last = [left, bottom];
  for (const [kind, xy] of lines.concat(parks)) {
    streets += encode(kind) + encode(xy.length / 2);
    for (let i = 0; i < xy.length; i++) {
      const delta = xy[i] - last[i % 2];
      streets += encode(delta < 0 ? -2 * delta - 1 : 2 * delta);
      last[i % 2] = xy[i];
    }
  }
  return [bounds, centres, sizes, streets, town];
}

// Embedded by the map builder, with no imports in the offline viewer.
export function readTownPrint([bounds, centres, sizes, streets]) {
  const kinds = ["road", "lane", "infill", "path", "trail", "link", "passage", "jetty"];
  const roofs = [],
    roads = [],
    parks = [];
  let x = bounds[0],
    y = bounds[1],
    i = 0;
  function read(s) {
    let c = s.charCodeAt(i++),
      n = 0,
      shift = 0;
    while (c >= 100) {
      n |= (c - 100) << shift;
      shift += 4;
      c = s.charCodeAt(i++);
    }
    return n | ((c - 35 - (c > 92)) << shift);
  }
  function compact(v) {
    v &= 0x55555555;
    v = (v | (v >>> 1)) & 0x33333333;
    v = (v | (v >>> 2)) & 0x0f0f0f0f;
    v = (v | (v >>> 4)) & 0x00ff00ff;
    return (v | (v >>> 8)) & 0xffff;
  }
  let code = 0;
  while (i < centres.length) {
    code += read(centres);
    roofs.push(x + 6 * compact(code), y + 6 * compact(code >>> 1), 0, 0);
  }
  i = 0;
  for (let j = 0; j < roofs.length; j += 4) {
    roofs[j + 2] = 5 * read(sizes) || 2;
    roofs[j + 3] = 5 * read(sizes) || 2;
  }
  function delta() {
    const n = read(streets);
    return 6 * ((n >>> 1) ^ -(n & 1));
  }
  i = 0;
  while (i < streets.length) {
    const k = read(streets),
      count = read(streets),
      xy = [];
    for (let j = 0; j < count; j++) {
      x += delta();
      y += delta();
      xy.push(x, y);
    }
    if (k === kinds.length) parks.push(xy);
    else roads.push([kinds[k], xy]);
  }
  return { bounds, roofs, roads, parks };
}
