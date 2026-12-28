function hillsideGrid({ size, delta }) {
  const bytes = Uint8Array.fromBase64
    ? Uint8Array.fromBase64(delta)
    : Uint8Array.from(atob(delta), (c) => c.charCodeAt(0));
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const grid = new Float32Array(size * size);
  for (let j = 0; j < size; j++) {
    let height = 40000;
    for (let i = 0; i < size; i++) {
      const index = j * size + i;
      height += view.getInt16(index * 2, true);
      grid[index] = height / 50;
    }
  }
  return grid;
}

// East and south are positive in the canvas. A rising surface towards
// the lower right catches the light from the upper left.
function hillsideLight(east, south, radius) {
  const sun = (0.8 * east + 0.6 * south) / Math.hypot(0.055, east, south);
  const t = Math.max(0, Math.min(1, (1 - radius) / 0.28));
  const fade = t * t * (3 - 2 * t);
  return sun > 0
    ? [246, 236, 133, Math.round(155 * sun * fade)]
    : [18, 67, 62, Math.round(-139 * sun * fade)];
}

function hillsideSurface(data) {
  const { left, top, size, step } = data;
  const grid = hillsideGrid(data);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d");
  const pixels = context.createImageData(size, size);
  const major = new Path2D(),
    minor = new Path2D();
  const centre = (size - 1) / 2;
  for (let j = 1; j < size - 1; j++) {
    for (let i = 1; i < size - 1; i++) {
      const radius = Math.hypot(i - centre, j - centre) / centre;
      if (radius >= 1) continue;
      const k = j * size + i;
      const east = (grid[k + 1] - grid[k - 1]) / (step * 2);
      const south = (grid[k + size] - grid[k - size]) / (step * 2);
      pixels.data.set(hillsideLight(east, south, radius), 4 * k);
      // Split each cell into triangles. At a saddle each triangle still has
      // an unambiguous intersection with a given two-metre contour.
      const x = left - originX + (i + 0.5) * step;
      const y = originY - top + (j + 0.5) * step;
      const a = [x, y, grid[k]],
        b = [x + step, y, grid[k + 1]];
      const c = [x + step, y + step, grid[k + size + 1]],
        d = [x, y + step, grid[k + size]];
      contour(a, b, c);
      contour(a, c, d);
    }
  }
  function contour(a, b, c) {
    const lo = Math.min(a[2], b[2], c[2]);
    const hi = Math.max(a[2], b[2], c[2]);
    for (let z = Math.ceil(lo / 2) * 2; z < hi; z += 2) {
      const shape = z % 10 ? minor : major;
      let first = true;
      for (const [p, q] of [
        [a, b],
        [b, c],
        [c, a],
      ]) {
        if (p[2] > z === q[2] > z) continue;
        const t = (z - p[2]) / (q[2] - p[2]);
        const x = p[0] + t * (q[0] - p[0]),
          y = p[1] + t * (q[1] - p[1]);
        if (first) shape.moveTo(x, y);
        else shape.lineTo(x, y);
        first = false;
      }
    }
  }
  context.putImageData(pixels, 0, 0);
  return { canvas, major, minor };
}

const hillsideCache = new WeakMap();
function drawHillside(d) {
  const data = d?.fabric?.relief;
  if (!data || scale < 0.035) return;
  if (!hillsideCache.has(data)) hillsideCache.set(data, hillsideSurface(data));
  const { canvas, major, minor } = hillsideCache.get(data);
  const x = data.left - originX,
    y = originY - data.top;
  const width = data.size * data.step;
  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.globalAlpha = night ? 0.68 : 1;
  ctx.drawImage(canvas, x, y, width, width);
  function stroke(shape, colour, weight) {
    const u = x + width / 2,
      v = y + width / 2;
    const gradient = ctx.createRadialGradient(u, v, width * 0.36, u, v, width * 0.49);
    gradient.addColorStop(0, colour);
    gradient.addColorStop(1, "transparent");
    ink(shape, gradient, weight);
  }
  if (scale > 0.12) stroke(major, night ? "#f8e9ae82" : "#384d2e99", 1.24);
  if (scale > 0.56) stroke(minor, night ? "#fbefbb5a" : "#435b3580", 0.86);
  ctx.restore();
}
