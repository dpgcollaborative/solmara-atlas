// The same masks, illumination and parcel corners serve all three basemaps.
// Coordinates in this module are north-up national grid metres.
export function printOpacity(scale, loaded, detailed) {
  if (loaded && detailed) return 0;
  return Math.min(1, Math.max(0, (scale - 0.003) / 0.01));
}

// At the scale of a whole town, use one style for the country chart,
// compact town prints and complete streets. Keep the special guide
// colours, analytical overlays and the other basemaps independent.
export function streetOverview(state) {
  return (
    state.mode === "explore" &&
    state.layer === "places" &&
    state.base === "map" &&
    state.layout === "proposed"
  );
}

export function roofOpacity(scale) {
  const t = Math.min(1, Math.max(0, (scale - 0.245) / 0.41));
  return t * t * (3 - 2 * t);
}

// Widths in CSS pixels. The distance between streets sets the limit on
// how bold a small lane can be, especially in the capital.
export function mapRoadSymbol(kind, scale) {
  const main = kind === "main";
  if (main || kind === "road") {
    return main
      ? { width: Math.max(Math.min(3.1, 1.9 + scale * 12), 7.2 * scale), edge: "#b68542", fill: "#ffda95" }
      : { width: Math.max(Math.min(2.35, 1.55 + scale * 7), 5.9 * scale), edge: "#718b9e", fill: "#c4d6e4" };
  }
  const width = Math.max(Math.min(1.15, 0.42 + 4 * scale), (kind === "infill" ? 5.25 : 4.2) * scale);
  return { width, edge: "#afc1cb", fill: "#fffef9" };
}

export function patchNoise(x, y, k = 0) {
  let n = Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(k, 83492791);
  n = Math.imul(n ^ (n >>> 16), 0x7feb352d);
  n = Math.imul(n ^ (n >>> 15), 0x846ca68b);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

export function groundModel(dem, h, cover, settlements = []) {
  const wood = new Uint8ClampedArray(h.length),
    rock = new Uint8ClampedArray(h.length);
  const light = new Int8Array(h.length);
  const { width: w, height: rows } = dem;
  const stride = dem.step / cover.step;
  const kinds = Uint8Array.from(cover.grid, Number);
  function weight(id, p, q, a, b, jitter) {
    const top = (kinds[p] === id ? 1 - a : 0) + (kinds[p + 1] === id ? a : 0);
    const bottom = (kinds[q] === id ? 1 - a : 0) + (kinds[q + 1] === id ? a : 0);
    return (top * (1 - b) + bottom * b + jitter - 0.22) * 460;
  }
  function sample(i, centre) {
    return h[i] >= 0 ? h[i] : centre;
  }
  for (let i = 0; i < h.length; i++) {
    if (h[i] < 0) continue;
    const x = i % w,
      y = (i - x) / w;
    // Northwest sun at two scales. Curvature also catches ridge crests
    // and recesses that would disappear with directional light alone.
    // Normalise by cell size so the coarser overview has the same exposure.
    const z = h[i];
    const east = sample(x < w - 1 ? i + 1 : i, z),
      west = sample(x ? i - 1 : i, z),
      south = sample(i + w, z),
      north = sample(i - w, z);
    const east4 = sample(x < w - 4 ? i + 4 : i, z),
      west4 = sample(x >= 4 ? i - 4 : i, z),
      south4 = sample(i + 4 * w, z),
      north4 = sample(i - 4 * w, z);
    const exposure =
      0.93 * (east - west + 0.16 * (east4 - west4)) + 0.7 * (south - north + 0.16 * (south4 - north4));
    const convexity = 4 * z - east - west - north - south + 0.2 * (4 * z - east4 - west4 - north4 - south4);
    const ridge = Math.min(26, Math.max(-26, (convexity * 24) / dem.step));
    light[i] = Math.round(91 * Math.tanh(exposure / dem.step) + ridge);
    // Interpolate binary class membership, never class numbers. Vary only
    // the boundary of each patch so large woodland masses stay contiguous.
    const u = Math.max(0, Math.min(cover.width - 1, (x + 0.5) * stride - 0.5)),
      v = (y + 0.5) * stride - 0.5;
    const col = Math.floor(u),
      row = Math.floor(v),
      a = u - col,
      b = v - row;
    const p = row * cover.width + col,
      q = p + cover.width;
    const jitter = (patchNoise(x, y, 5) - 0.5) * 0.26;
    wood[i] = weight(5, p, q, a, b, jitter);
    // Leave rock inside its source mask. Fade to the underlying elevation
    // colours on its fringe and down gullies, bringing out the spurs.
    const bare = weight(6, p, q, a, b, jitter);
    if (bare > 0) {
      const depth = Math.max(0, -ridge / 26);
      const edge = Math.min(1, bare / 305);
      rock[i] = Math.min(255, bare) * (0.42 + 0.58 * edge - 0.38 * depth);
    }
  }
  // Broad woodland predates the address edition. Soften its tint beneath
  // inhabited blocks without painting a rectangular settlement boundary.
  for (const p of settlements) {
    for (const [x, y, size] of p.blocks) {
      const l = Math.floor((x - dem.left) / dem.step),
        r = Math.ceil((x + size - dem.left) / dem.step);
      const t = Math.floor((dem.top - y - size) / dem.step),
        b = Math.ceil((dem.top - y) / dem.step);
      for (let j = Math.max(0, t); j < Math.min(rows, b); j++)
        for (let i = Math.max(0, l); i < Math.min(w, r); i++) wood[j * w + i] = Math.min(wood[j * w + i], 32);
    }
  }
  // Keep the QGIS canopy mask exact. Use a separate wash for the
  // backdrop, feathering the edge of clearings into the surrounding trees.
  const woodTint = new Uint8ClampedArray(h.length);
  for (let i = 0; i < wood.length; i++) {
    if (!wood[i]) continue;
    const x = i % w,
      y = (i - x) / w;
    const edge = Math.min(
      x ? wood[i - 1] : wood[i],
      x < w - 1 ? wood[i + 1] : wood[i],
      y ? wood[i - w] : wood[i],
      y < rows - 1 ? wood[i + w] : wood[i]
    );
    const density = 0.76 + 0.24 * patchNoise(x, y, 18);
    woodTint[i] = Math.min(wood[i], wood[i] * 0.7 + edge * 0.3) * density;
  }
  return { wood, woodTint, rock, light };
}

// Shared corners let adjoining groups meet. Subdivide along the gentler
// direction with a staggered headland, so fields follow the hillside.
export function fieldGroup(x, y, turn) {
  const random = (k) => patchNoise(x, y, k);
  const corner = (u, v) => [
    400 * (u + 0.46 * (patchNoise(u, v, 1) - 0.5)),
    400 * (v + 0.46 * (patchNoise(u, v, 2) - 0.5)),
  ];
  const a = corner(x, y),
    c = corner(x + 1, y + 1);
  let b = corner(x + 1, y),
    d = corner(x, y + 1);
  if (turn) [b, d] = [d, b];
  function point(u, v) {
    return a.map((n, i) => (n * (1 - u) + b[i] * u) * (1 - v) + (d[i] * (1 - u) + c[i] * u) * v);
  }
  const fields = [];
  const bend = 0.27 + random(3) * 0.46,
    tilt = (random(4) - 0.5) * 0.29;
  for (let j = 0; j < 2; j++) {
    const n = 2 + Math.floor(random(5 + j) * 4);
    const edge = (t) => bend + (t - 0.5) * tilt;
    let r = 0;
    for (let i = 0; i < n; i++) {
      const l = r;
      r = i === n - 1 ? 1 : (i + 1 + (random(12 + i + j * 5) - 0.5) * 0.65) / n;
      const p = point(edge(l), l),
        q = point(edge(r), r);
      const xy = j === 0 ? [point(0, l), p, q, point(0, r)] : [p, point(1, l), point(1, r), q];
      fields.push({ xy, tone: Math.floor(random(23 + i + j * 5) * 6) });
    }
  }
  return fields;
}
