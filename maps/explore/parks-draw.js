// Cached ground paths use the same local origin as roads and fields.
function parkPaths(d) {
  const grass = new Path2D(),
    shade = new Path2D(),
    stands = new Path2D();
  function add(path, curves) {
    const [, , , , x, y] = curves.at(-1);
    path.moveTo(x - originX, originY - y);
    for (const [a, b, c, e, f, g] of curves)
      path.bezierCurveTo(a - originX, originY - b, c - originX, originY - e, f - originX, originY - g);
    path.closePath();
  }
  for (const { lawn, beds, groves } of parkPlanting(d)) {
    add(grass, lawn);
    for (const bed of beds) add(shade, bed);
    for (const [x, y, r] of groves) {
      stands.moveTo(x - originX + r, originY - y);
      stands.arc(x - originX, originY - y, r, 0, Math.PI * 2);
    }
  }
  return { grass, shade, stands };
}

function drawParks({ grass, shade, stands }) {
  // At close range individual trees take over from the canopy tint.
  const alpha = Math.min(1, Math.max(0, (scale - 0.18) / 0.82));
  function opacity(value) {
    return Math.round(value * 255)
      .toString(16)
      .padStart(2, "0");
  }
  paint(grass, (night ? "#416c46" : "#a5cb89") + opacity(0.43 + 0.37 * alpha));
  paint(shade, night ? "#29574047" : "#73ac783b");
  paint(stands, (night ? "#225841" : "#63a578") + opacity(0.71 - 0.49 * alpha));
}
