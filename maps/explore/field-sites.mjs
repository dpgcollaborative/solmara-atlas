// Bake a small set of hints for the illustrator. One bit per strip in
// fieldGroup, with no crop, tenure or production attributes. Never used by
// the register, accessibility engine or farm study.
import { fieldGroup, patchNoise } from "./landscape.mjs";
import { readTownPrint } from "./town-print.mjs";

export function fieldSites(chart, dem, h) {
  const { left, top, step, width: w, height: rows } = dem;
  const { cover } = chart,
    blocked = new Uint8Array(h.length);
  const col = (x) => Math.floor((x - left) / step),
    row = (y) => Math.floor((top - y) / step);
  function cells(x0, y0, x1, y1, mark) {
    for (let i = row(y1); i <= row(y0); i++) {
      for (let j = col(x0); j <= col(x1); j++) {
        if (i < 0 || j < 0 || i >= rows || j >= w) return false;
        if (mark) blocked[i * w + j] = 1;
        else if (blocked[i * w + j]) return false;
      }
    }
    return true;
  }
  function extent(xy, mark) {
    const xs = xy.map((p) => p[0]),
      ys = xy.map((p) => p[1]);
    return cells(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), mark);
  }
  // Existing boundaries and every road or stream take precedence. Reserve
  // whole 100 m cells, including those between widely spaced line vertices.
  for (const f of [...chart.fields, ...chart.lakes]) extent(f.xy, true);
  function segment(x, y, u, v) {
    const n = Math.max(1, Math.ceil(Math.max(Math.abs(x - u), Math.abs(y - v)) / step));
    for (let j = 0; j < n; j++) {
      const a = x + ((u - x) * j) / n,
        b = y + ((v - y) * j) / n;
      const c = x + ((u - x) * (j + 1)) / n,
        d = y + ((v - y) * (j + 1)) / n;
      cells(Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d), true);
    }
  }
  for (const f of [...chart.roads, ...chart.rivers])
    for (let i = 1; i < f.xy.length; i++) segment(...f.xy[i - 1], ...f.xy[i]);
  for (const p of chart.places) {
    for (const [x, y, size] of p.blocks) cells(x, y, x + size, y + size, true);
    const { roofs, roads, parks } = readTownPrint(p.print);
    for (let i = 0; i < roofs.length; i += 4) {
      const x = roofs[i],
        y = roofs[i + 1],
        dx = roofs[i + 2] / 2 + 8,
        dy = roofs[i + 3] / 2 + 8;
      cells(x - dx, y - dy, x + dx, y + dy, true);
    }
    for (const [, line] of roads)
      for (let i = 2; i < line.length; i += 2) segment(line[i - 2], line[i - 1], line[i], line[i + 1]);
    for (const park of parks)
      extent(
        Array.from({ length: park.length / 2 }, (_, i) => park.slice(2 * i, 2 * i + 2)),
        true
      );
  }
  const coverAt = (i, j) =>
    cover.grid[Math.floor((i * step) / cover.step) * cover.width + Math.floor((j * step) / cover.step)];
  for (let i = 0; i < rows; i++) {
    for (let j = 0; j < w; j++) {
      const n = i * w + j,
        k = coverAt(i, j);
      if (
        (k !== "4" && k !== "3") ||
        h[n] < 0 ||
        h[n] > 900 ||
        !j ||
        i === 0 ||
        j === w - 1 ||
        i === rows - 1 ||
        Math.max(
          Math.abs(h[n] - h[n - w]),
          Math.abs(h[n] - h[n + w]),
          Math.abs(h[n] - h[n + 1]),
          Math.abs(h[n] - h[n - 1])
        ) >
          step * 0.16
      )
        blocked[n] = 1;
    }
  }
  const out = [];
  for (let i = 2; i < rows - 2; i += 4)
    for (let j = 2; j < w - 2; j += 4) {
      const x = (left + j * step) / 400 - 0.5,
        y = (top - i * step) / 400 - 0.5;
      const n = i * w + j;
      // More continuous smallholdings on the cultivated plain. On other
      // gentle open ground draw occasional paddocks, grouped by neighbourhood.
      const density = patchNoise(Math.floor(x / 5), Math.floor(y / 5), 42);
      if (coverAt(i, j) !== "3" && (h[n] > 470 || patchNoise(x, y, 9) > density * density * 0.8)) continue;
      const sx = (h[n + 1] - h[n - 1]) / (2 * step),
        sy = (h[n - w] - h[n + w]) / (2 * step);
      if (Math.hypot(sx, sy) > 0.16) continue;
      const turn = Number(Math.abs(sx) > Math.abs(sy));
      let mask = 0;
      for (const [k, f] of fieldGroup(x, y, turn).entries()) if (extent(f.xy, false)) mask |= 1 << k;
      if (mask) out.push([x, y, turn, mask]);
    }
  return out;
}
