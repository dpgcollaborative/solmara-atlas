// All dimensions are illustrative metres. A4 polygons omit the closing vertex.
// Test the entire crown, including inside/outside for concave lots and roofs.
function fits(flat, x, y, radius, side) {
  let inside = false;
  for (let i = side ? 0 : 2; i < flat.length; i += 2) {
    const j = (i || flat.length) - 2;
    const a = flat[j],
      b = flat[j + 1],
      dx = flat[i] - a,
      dy = flat[i + 1] - b;
    if (b > y !== flat[i + 1] > y && x < a + ((y - b) * dx) / dy) inside = !inside;
    const t = Math.max(0, Math.min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
    if ((x - a - t * dx) ** 2 + (y - b - t * dy) ** 2 <= radius ** 2) return false;
  }
  return !side || inside === (side === "inside");
}

function bounds(flat) {
  const x = flat.filter((_, i) => i % 2 === 0),
    y = flat.filter((_, i) => i % 2);
  return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
}

export function cityTrees({ buildings, lines, areas, doors, nodes, site }, chart) {
  // Index exclusions once. Padding by the largest crown makes one cell lookup
  // sufficient for a candidate, even if its centre is across a cell boundary.
  const cells = new Map(),
    cell = (n) => Math.floor(n / 24);
  function reserve(flat, gap, side) {
    const [l, b, r, t] = bounds(flat),
      pad = gap + 4;
    const exclusion = { flat, gap, side };
    for (let u = cell(l - pad); u <= cell(r + pad); u++) {
      for (let v = cell(b - pad); v <= cell(t + pad); v++) {
        const key = u + "," + v;
        if (!cells.has(key)) cells.set(key, []);
        cells.get(key).push(exclusion);
      }
    }
  }
  for (const [, roof] of buildings) reserve(roof, 0.18, "outside");
  for (const [kind, , line] of lines)
    if (kind !== "contour") reserve(line, { road: 4, lane: 3, river: 14 }[kind] ?? 1.5);
  for (const d of doors) {
    reserve(d.path, 1.2);
    if (d.tail != null) reserve([d.gx, d.gy, ...nodes[d.tail].slice(0, 2)], 1.2);
  }
  for (const [x, y, next] of nodes) if (next != null) reserve([x, y, ...nodes[next].slice(0, 2)], 1.2);
  reserve(site.outline, 2, "outside");
  reserve(site.path, 1.5);
  for (const [, , , pad] of site.pads) reserve(pad, 1, "outside");

  const trees = [],
    land = areas.find(([kind]) => kind === "land")[2];
  let seed = 649;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  }
  const round = (v) => Math.round(v * 10) / 10;
  function clear(x, y, r) {
    for (const { flat, gap, side } of cells.get(cell(x) + "," + cell(y)) || [])
      if (!fits(flat, x, y, r + gap, side)) return false;
    return true;
  }
  function plant(plot, east, north, size) {
    const x = round(east),
      y = round(north),
      r = round(size);
    if (!fits(plot, x, y, r, "inside") || !clear(x, y, r)) return false;
    if (!fits(land, x, y, r, "inside")) return false;
    trees.push([x, y, r]);
    reserve([x, y, x, y], r);
    return true;
  }

  // Park groves have a few smaller companions around a mature tree. Open
  // lawns remain between groves. Small yards get at most one pair.
  for (const [kind, , park] of areas) {
    if (kind !== "park") continue;
    const [l, b, r, t] = bounds(park);
    for (let i = 0; i < ((r - l) * (t - b)) / 500; i++) {
      const x = l + random() * (r - l),
        y = b + random() * (t - b);
      if (plant(park, x, y, 2.4 + random() * 1.6))
        for (let k = 0; k < 4; k++)
          plant(park, x + random() * 20 - 10, y + random() * 20 - 10, 1.4 + random() * 1.6);
    }
  }
  for (const [, , yard, use] of buildings) {
    if ((use !== "housing" && use !== "mixed") || random() < 0.08) continue;
    const [l, b, r, t] = bounds(yard);
    let remaining = random() < 0.4 ? 2 : 1;
    // A dense block may have only a narrow strip free beside the house.
    for (let i = 0; i < 84 && remaining; i++)
      if (plant(yard, l + random() * (r - l), b + random() * (t - b), 0.8 + random() ** 2 * 1.4)) remaining--;
  }
  if (!chart || !trees.length) return trees;

  // A4 simplifies the shoreline and omits some regional roads. Apply the
  // displayed chart as a final veto without moving any other trees.
  cells.clear();
  const [l, b, r, t] = bounds(trees.flatMap(([x, y]) => [x, y]));
  function side([x, y]) {
    if (x < l - 20) return "west";
    if (x > r + 20) return "east";
    if (y < b - 20) return "south";
    if (y > t + 20) return "north";
  }
  for (const [features, gap] of [
    [chart.roads, 4],
    [chart.rivers, 14],
  ]) {
    for (const { xy } of features) {
      for (let i = 1; i < xy.length; i++) {
        const a = xy[i - 1],
          z = xy[i];
        if (!side(a) || side(a) !== side(z)) reserve([...a, ...z], gap);
      }
    }
  }
  // Keep the first and last vertex of each distant run. The chord stays
  // entirely on the same side of the window as the coast it replaces.
  function shore({ xy }) {
    return xy
      .filter((p, i) => {
        const s = side(p);
        return !s || !i || i === xy.length - 1 || s !== side(xy[i - 1]) || s !== side(xy[i + 1]);
      })
      .flat();
  }
  const islands = chart.islands.map(shore),
    lakes = chart.lakes.map(shore);
  return trees.filter(
    ([x, y, radius]) =>
      islands.some((f) => fits(f, x, y, radius, "inside")) &&
      lakes.every((f) => fits(f, x, y, radius, "outside")) &&
      clear(x, y, radius)
  );
}

export { fits, bounds };
