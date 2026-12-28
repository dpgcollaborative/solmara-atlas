// The same masks, illumination and parcel corners serve all three basemaps.
// Coordinates in this module are north-up national grid metres.
export function printOpacity(scale, loaded, detailed) {
  if (loaded && detailed) return 0;
  return Math.min(1, Math.max(0, (scale - 0.003) / 0.01));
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
  function slope(i, a, b) {
    return (h[i + a] >= 0 ? h[i + a] : h[i]) - (h[i - b] >= 0 ? h[i - b] : h[i]);
  }
  for (let i = 0; i < h.length; i++) {
    if (h[i] < 0) continue;
    const x = i % w,
      y = (i - x) / w;
    // Northwest sun at two scales. Ignore nodata on coastal slopes.
    const short = slope(i, x < w - 1 ? 1 : 0, x ? 1 : 0) + slope(i, w, w);
    const long = slope(i, x < w - 4 ? 4 : 0, x >= 4 ? 4 : 0) + slope(i, 4 * w, 4 * w);
    light[i] = Math.round(95 * Math.tanh((short + long * 0.16) / 119));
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
    rock[i] = weight(6, p, q, a, b, jitter);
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
  return { wood, rock, light };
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
