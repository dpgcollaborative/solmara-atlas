// A 6 m preview can collapse consecutive corners. Keep viable outlines
// and reuse the detailed planting rule without choosing a street frontage.
export function previewParks(rings) {
  const parks = [];
  for (const xy of rings) {
    const ring = [];
    for (let i = 0; i < xy.length; i += 2)
      if (xy.at(i - 2) !== xy[i] || xy.at(i - 1) !== xy[i + 1]) ring.push(xy[i], xy[i + 1]);
    if (ring.length >= 6) parks.push(ring);
  }
  return parkPlanting({ lines: [], fabric: { parks } });
}

// The registered reserve stays intact. Only the planted ground is inset.
// Rings and cubic controls use absolute metres, streets use local centimetres.
export function parkPlanting(d) {
  if (!d.fabric.parks.length) return [];
  const streets = new Map();
  const cell = (x) => Math.floor(x / 90);
  for (const [kind, , flat] of d.lines) {
    if (kind !== "road" && kind !== "lane" && kind !== "infill") continue;
    let a;
    for (let j = 0; j < flat.length; j += 2) {
      const b = [d.origin[0] + flat[j] / 100, d.origin[1] + flat[j + 1] / 100];
      if (a) {
        const segment = [a, b];
        for (let x = cell(Math.min(a[0], b[0]) - 30); x <= cell(Math.max(a[0], b[0]) + 30); x++)
          for (let y = cell(Math.min(a[1], b[1]) - 30); y <= cell(Math.max(a[1], b[1]) + 30); y++) {
            const key = x + "," + y;
            if (!streets.has(key)) streets.set(key, []);
            streets.get(key).push(segment);
          }
      }
      a = b;
    }
  }
  return d.fabric.parks.map((ring) => {
    let seed = Math.imul(Math.round(ring[0] * 100), 73856093) ^ Math.round(ring[1] * 100);
    function random() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    const vertices = [];
    for (let i = 0; i < ring.length; i += 2) vertices.push([ring[i], ring[i + 1]]);
    const edges = vertices.map((a, i) => [a, vertices[(i + 1) % vertices.length]]);
    const sign = Math.sign(edges.reduce((area, [[x, y], [a, b]]) => area + (x - a) * (b + y), 0));
    // Keep a straight frontage facing the nearest road. Avoid choosing a tiny sliver.
    let front = -1,
      best = 30;
    for (const [i, [a, b]] of edges.entries()) {
      if (Math.hypot(a[0] - b[0], a[1] - b[1]) < 10) continue;
      const [x, y] = mix(a, b, 0.5);
      for (const [u, v] of streets.get(cell(x) + "," + cell(y)) || []) {
        const gap = distance(x, y, u, v);
        if (gap < best) {
          front = i;
          best = gap;
        }
      }
    }

    // Bound each rounded corner by the distance to the next unrelated
    // boundary. Sharp re-entrant corners stay pinned to the original notch.
    const corners = vertices.map((p, i) => {
      const a = vertices.at(i - 1),
        b = edges[i][1];
      const turn = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0]);
      if (turn * sign <= 0) return [p, p];
      const previous = Math.hypot(p[0] - a[0], p[1] - a[1]),
        next = Math.hypot(p[0] - b[0], p[1] - b[1]);
      let room = Math.min(previous, next);
      for (const [u, v] of edges) if (u !== p && v !== p) room = Math.min(room, distance(...p, u, v));
      const cut = room * (0.14 + random() * 0.32);
      return [mix(p, a, cut / previous), mix(p, b, cut / next)];
    });

    const lawn = [],
      beds = [];
    for (const [i, [p, q]] of edges.entries()) {
      const [start, a] = corners[i],
        b = corners[(i + 1) % corners.length][0];
      lawn.push([...mix(start, p, 0.62), ...mix(a, p, 0.62), ...a]);
      const dx = q[0] - p[0],
        dy = q[1] - p[1],
        length = Math.hypot(dx, dy);
      // A notch may reach between the two controls, even though both
      // control points have ample clearance.
      let width = length;
      for (const v of vertices) if (v !== p && v !== q) width = Math.min(width, distance(...v, p, q));
      const bend = (t) => {
        const [x, y] = mix(a, b, t);
        let room = width;
        for (const [u, v] of edges) if (u !== p) room = Math.min(room, distance(x, y, u, v));
        return (depth) => [
          x - ((sign * dy) / length) * depth * room,
          y + ((sign * dx) / length) * depth * room,
        ];
      };
      const left = bend(0.23 + random() * 0.2),
        right = bend(0.57 + random() * 0.2);
      const depth = i === front ? 0 : 0.14 + random() * 0.31;
      const l = left(depth * random()),
        r = right(depth);
      // Joining at the control midpoint gives the two arcs a common
      // tangent. Both outer ends run parallel to the street.
      const first = mix(a, b, 0.17),
        last = mix(a, b, 0.83);
      const edge = [
        [...first, ...l, ...mix(l, r, 0.5)],
        [...r, ...last, ...b],
      ];
      lawn.push(...edge);
      if (length > 20 && width > 1 && i !== front && random() < 0.65) {
        const innerL = left(0.54),
          innerR = right(depth + 0.07);
        beds.push([...edge, [...last, ...innerR, ...mix(innerL, innerR, 0.5)], [...innerL, ...first, ...a]]);
      }
    }
    // At district scale the recognisable edge is the canopy. Lay out
    // overlapping stands under the same seed as the lawn, leaving open
    // clearings. Test the whole crown against the nearest reserve edge,
    // including the concave pockets along streets.
    const groves = [];
    const x0 = Math.min(...vertices.map((p) => p[0])),
      y0 = Math.min(...vertices.map((p) => p[1])),
      w = Math.max(...vertices.map((p) => p[0])) - x0,
      h = Math.max(...vertices.map((p) => p[1])) - y0;
    function roomAt(x, y) {
      let inside = false,
        room = Infinity;
      for (const [a, b] of edges) {
        if (a[1] > y !== b[1] > y && x < a[0] + ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]))
          inside = !inside;
        room = Math.min(room, distance(x, y, a, b));
      }
      return inside ? room : 0;
    }
    const size = Math.min(w, h);
    const density = random();
    const count = Math.floor(2 + density * 6);
    for (let i = 0; i < 32 && groves.length < count * 10; i++) {
      const x = x0 + w * (0.1 + 0.8 * random()),
        y = y0 + h * (0.1 + 0.8 * random());
      const radius = Math.min(roomAt(x, y) * 0.94, size * (0.11 + random() * 0.16));
      if (radius < Math.max(3, size * 0.095)) continue;
      groves.push([x, y, radius]);
      for (let j = 0; j < 9; j++) {
        const angle = ((j + random()) * Math.PI * 2) / 9;
        const offset = radius * (0.64 + random() * 0.57);
        const u = x + offset * Math.cos(angle),
          v = y + offset * Math.sin(angle);
        const r = Math.min(roomAt(u, v) * 0.93, radius * (0.39 + 0.45 * random()));
        if (r > 1.8) groves.push([u, v, r]);
      }
    }
    return { lawn, beds, groves };
  });

  function mix(a, b, t) {
    return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])];
  }

  function distance(x, y, [a, b], [c, e]) {
    const dx = c - a,
      dy = e - b;
    const t = Math.max(0, Math.min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(x - a - t * dx, y - b - t * dy);
  }
}
