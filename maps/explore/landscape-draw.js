// The district is one small illustration per visible town. Reuse it while
// moving the camera, including on slow connections, until full data is ready.
const prints = new Map();
function townSheet(p, unit) {
  const copy = prints.get(p);
  if (copy && copy.night === night && copy.unit === unit) return copy;
  const { roofs, roads, parks } = readTownPrint(p.print);
  const [x, b, r, y] = p.print[4],
    w = r - x,
    h = y - b;
  const c = document.createElement("canvas");
  c.width = Math.ceil(w * unit);
  c.height = Math.ceil(h * unit);
  const g = c.getContext("2d");
  g.scale(unit, unit);
  g.lineJoin = g.lineCap = "round";
  function trace(xy) {
    g.moveTo(xy[0] - x, y - xy[1]);
    for (let i = 2; i < xy.length; i += 2) g.lineTo(xy[i] - x, y - xy[i + 1]);
  }
  // Soften the transition to open ground with individual plots, never a
  // bounding box. Draw small roofs last to keep lanes legible.
  function houses(plots) {
    g.fillStyle = plots ? (night ? "#9c8b746e" : "#efddc785") : night ? "#e1cbb1" : "#996f56";
    const pad = plots ? 15 : 0;
    for (let i = 0; i < roofs.length; i += 4) {
      const rw = roofs[i + 2] * 0.86 + pad,
        rh = roofs[i + 3] * 0.86 + pad;
      g.fillRect(roofs[i] - x - rw / 2, y - roofs[i + 1] - rh / 2, rw, rh);
    }
  }
  houses(true);
  for (const { lawn, groves } of previewParks(parks)) {
    g.beginPath();
    g.moveTo(lawn.at(-1)[4] - x, y - lawn.at(-1)[5]);
    for (const [a, b, c, d, e, f] of lawn) g.bezierCurveTo(a - x, y - b, c - x, y - d, e - x, y - f);
    g.fillStyle = night ? "#538251" : "#b3d499";
    g.fill();
    g.beginPath();
    for (const [u, v, r] of groves) {
      g.moveTo(u - x + r, y - v);
      g.arc(u - x, y - v, r, 0, Math.PI * 2);
    }
    g.fillStyle = night ? "#336d46" : "#6daf77";
    g.fill();
  }
  for (const main of [false, true]) {
    g.beginPath();
    for (const [kind, xy] of roads) if ((kind === "road") === main) trace(xy);
    if (main) {
      g.strokeStyle = night ? "#614f38" : "#c89e69";
      g.lineWidth = 16;
      g.stroke();
    }
    g.strokeStyle = night ? "#c5b593" : main ? "#ffdea2" : "#fffef9";
    g.lineWidth = main ? 11 : 5;
    g.stroke();
  }
  houses(false);
  const sheet = { c, x, y, w: c.width / unit, h: c.height / unit, night, unit };
  prints.set(p, sheet);
  return sheet;
}
function districtPaint(towns) {
  if (!towns.length) return;
  // Budget all visible sheets together. A wider viewport or a lower zoom
  // gets smaller sheets. Evict offscreen surfaces before any visible ones.
  let area = 0;
  const here = new Set();
  for (const [p] of towns) {
    const [l, b, r, t] = p.print[4];
    area += (r - l) * (t - b);
    here.add(p);
  }
  let unit = scale < 0.026 ? 0.0625 : scale < 0.06 ? 0.125 : 0.25;
  while (unit * unit * area > 8200000) unit /= 2;
  for (const [p, s] of prints)
    if (!here.has(p) || s.unit !== unit || s.night !== night) {
      s.c.width = 0;
      prints.delete(p);
    }
  ctx.save();
  for (const [place, alpha] of towns) {
    const sheet = townSheet(place, unit);
    ctx.globalAlpha = alpha;
    ctx.drawImage(sheet.c, sheet.x - originX, originY - sheet.y, sheet.w, sheet.h);
  }
  ctx.restore();
}

const fieldSketches = new Map();
function ruralPaint() {
  if (theme !== "base" || scale <= 0.005) return;
  ctx.save();
  const tones = night
    ? ["#bb9652", "#a0914d", "#98aa5b", "#8f9c48", "#748b47", "#afaf65"]
    : ["#e6d49e", "#efe1af", "#d1df99", "#c8db9d", "#b8d099", "#d9dfa9"];
  const fade = clamp((scale - 0.005) * 92, 0, 1);
  ctx.globalAlpha = fade * (night ? 0.84 : 0.78);
  for (const site of atlas.meadows) {
    const [i, j, turn, mask] = site,
      x = i * 400,
      y = j * 400;
    if (x + 500 < box[0] || x - 100 > box[2] || y + 500 < box[1] || y - 100 > box[3]) continue;
    if (!fieldSketches.has(site)) {
      fieldSketches.set(
        site,
        fieldGroup(i, j, turn)
          .filter((_, k) => mask & (1 << k))
          .map((f) => {
            const outline = path(f.xy);
            outline.closePath();
            return [outline, f.tone];
          })
      );
    }
    for (const [outline, tone] of fieldSketches.get(site)) {
      paint(outline, tones[tone]);
      ink(outline, night ? "#52653693" : "#8598465c", clamp(scale * 2.6, 0.47, 3));
    }
  }
  // Groups of crowns break up the forest tint on the way down to a street.
  // Positions stay anchored to the ground model during a pan or change of style.
  if (scale > 0.028) {
    const x0 = Math.max(0, Math.floor((box[0] - originX) / dem.step) - 1);
    const x1 = Math.min(dem.width, Math.ceil((box[2] - originX) / dem.step) + 1);
    const y0 = Math.max(0, Math.floor((originY - box[3]) / dem.step) - 1);
    const y1 = Math.min(dem.height, Math.ceil((originY - box[1]) / dem.step) + 1);
    for (let layer = 0; layer < 2; layer++) {
      ctx.fillStyle = night ? (layer ? "#9ab452" : "#103f2c") : layer ? "#d1e6a8" : "#479769";
      ctx.globalAlpha = clamp((scale - 0.028) * 7, 0, night ? 0.27 : 0.2);
      let crowns = new Path2D(),
        size = 0;
      for (let y = y0; y < y1; y++)
        for (let x = x0; x < x1; x++) {
          const at = y * dem.width + x;
          if (groundData.wood[at] < 96) continue;
          const n = Math.floor((groundData.wood[at] / 17) * patchNoise(x, y, 7));
          const cx = (x + 0.1 + 0.8 * patchNoise(x, y, 12)) * dem.step,
            cy = (y + 0.1 + 0.8 * patchNoise(x, y, 13)) * dem.step;
          for (let k = 0; k < n; k++) {
            const a = cx + (patchNoise(x, y, 31 + k) - 0.5) * 79 - 3 * layer;
            const b = cy + (patchNoise(x, y, 51 + k) - 0.5) * 79 - 4 * layer;
            const r = 6 + patchNoise(x, y, 71 + k) * 12 - 3 * layer;
            crowns.moveTo(a + r, b);
            crowns.arc(a, b, r, 0, Math.PI * 2);
            // Keep the paths small enough for the mobile canvas rasteriser.
            if (++size === 256) {
              ctx.fill(crowns);
              crowns = new Path2D();
              size = 0;
            }
          }
        }
      ctx.fill(crowns);
    }
  }
  ctx.restore();
}

function summitLabels() {
  if (state.mode !== "explore" || theme !== "base" || scale < 0.0055) return;
  for (const [u, v, z] of atlas.peaks) {
    const [x, y] = pixel([u, v]);
    if (!onScreen([x, y]) || !reserve(x, y - 7, 65, 35)) continue;
    const text = night ? "#fffbdd" : "#73533d";
    const halo = night ? "#3e493a" : "#fffdf3";
    ctx.beginPath();
    ctx.moveTo(x, y - 6);
    ctx.lineTo(x - 6, y + 4);
    ctx.lineTo(x + 6, y + 4);
    ctx.closePath();
    ctx.strokeStyle = halo;
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.fillStyle = text;
    ctx.fill();
    label(count(z) + " m", x, y - 15, 12, 700, text, halo);
  }
}
