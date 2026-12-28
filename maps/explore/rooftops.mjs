// Match the existing cityRoof ridge between the midpoints of sides 0 and
// 2. A recessed plan needs all its corners to recover the full roof span.
export function rooftopFrame(points, up, scale) {
  if (points.length < 4) return null;
  const [x, y] = points[0];
  const dx = points[1][0] - x,
    dy = points[1][1] - y;
  const edge = Math.hypot(dx, dy);
  if (edge < scale * 0.1) return null;
  const a = dx / edge,
    b = dy / edge;
  const sign = (points.at(-1)[1] - y) * a < (points.at(-1)[0] - x) * b ? -1 : 1;
  const c = -b * sign,
    d = a * sign;
  let left = 0,
    right = 0,
    top = 0,
    bottom = 0;
  for (const [px, py] of points) {
    const u = (px - x) * a + (py - y) * b;
    const v = (px - x) * c + (py - y) * d;
    left = Math.min(left, u);
    right = Math.max(right, u);
    top = Math.min(top, v);
    bottom = Math.max(bottom, v);
  }
  if (right - left < scale || bottom - top < scale) return null;
  return {
    width: (right - left) / scale,
    depth: (bottom - top) / scale,
    transform: [
      a * scale,
      b * scale,
      c * scale,
      d * scale,
      x + up[0] + left * a + top * c,
      y + up[1] + left * b + top * d,
    ],
    // Project the same down-right cast shadow into the rotated frame.
    shadow: [a * 0.55 + b * 0.83, c * 0.55 + d * 0.83],
  };
}

// A4/H3 fixes the fabric and any recorded rooftop feature. Keep the centre
// and urbanRoof's first corner clear. No change to building or floor data.
export function terracePlan(item, w, h) {
  if (item.form !== "flat" || item.points.length !== 4 || w < 15 || h < 17 || item.floors < 2) return [];
  const seed = item.i * 13 + item.profile[3] * 7 + item.floors;
  const width = Math.min(w * 0.33, 5 + (seed % 4));
  const height = Math.min(h * 0.2, 3 + (seed % 3));
  const left = seed % 2 ? 1.7 : w - width - 1.7;
  const top = h - height - 1.8;
  const plan = [[left, top, width, height, seed % 3 ? "shade" : "access"]];
  if (w >= 21 && h >= 25 && seed % 5) {
    const opposite = seed % 2 ? w - 5.7 : 2;
    plan.push([opposite, seed % 4 === 1 ? 4.5 : h - 6, 3.7, 2.1, "plant"]);
  }
  return plan;
}
