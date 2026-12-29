// The district is one small illustration per visible town. Reuse it while
// moving the camera, including on slow connections, until full data is ready.
const prints = new Map();
// The public starter carries occupied blocks before the street prints.
// Their extent can be wider than the roads, especially in the hills.
const blockExtents = new WeakMap();
const townPrintScale = 0.013;
function useTownBlocks(p) {
  return p.print[1] === null || (scale < townPrintScale && streetOverview(state));
}
function townBounds(p) {
  if (!useTownBlocks(p) || !p.blocks.length) return p.print[4];
  if (!blockExtents.has(p)) {
    let l = Infinity,
      b = Infinity,
      r = -Infinity,
      t = -Infinity;
    for (const [x, y, size] of p.blocks) {
      l = Math.min(l, x);
      b = Math.min(b, y);
      r = Math.max(r, x + size);
      t = Math.max(t, y + size);
    }
    blockExtents.set(p, [l - 75, b - 75, r + 75, t + 75]);
  }
  return blockExtents.get(p);
}

function occupiedGround(g, blocks, x, y, overview) {
  // Overlapping patches describe the occupied area without inventing
  // individual buildings or snapping the settlement edge to a square.
  for (const foreground of [false, true]) {
    g.fillStyle = overview
      ? foreground
        ? "#f5f5f3a6"
        : "#f5f5f39c"
      : foreground
        ? night
          ? "#e1cbb18a"
          : "#995f448c"
        : night
          ? "#b9a38580"
          : "#efcfacb0";
    g.beginPath();
    for (const [u, v, size] of blocks) {
      for (let k = 0; k < 3; k++) {
        const cx = u - x + size * (0.12 + 0.76 * patchNoise(u, v, k));
        const cy = y - v - size * (0.12 + 0.76 * patchNoise(u, v, k + 3));
        const r = size * (0.22 + 0.22 * patchNoise(u, v, k + 6)) * (foreground ? 0.61 : 1.25);
        g.moveTo(cx + r, cy);
        g.arc(cx, cy, r, 0, Math.PI * 2);
      }
    }
    g.fill();
  }
}

// Build up one continuous district tint from the actual roof centres.
// Dense streets converge on the same light ground. Isolated farms and
// the edge of a village pick up only a little colour.
let plotStamp;
function townGround(g, roofs, x, y) {
  if (!plotStamp) {
    plotStamp = document.createElement("canvas");
    plotStamp.width = plotStamp.height = 32;
    const stamp = plotStamp.getContext("2d");
    const wash = stamp.createRadialGradient(16, 16, 0, 16, 16, 16);
    wash.addColorStop(0, "#f6f6f3bd");
    wash.addColorStop(0.73, "#f3f4ef91");
    wash.addColorStop(1, "#e9ecdf00");
    stamp.fillStyle = wash;
    stamp.fillRect(0, 0, 32, 32);
  }
  for (let i = 0; i < roofs.length; i += 4)
    g.drawImage(plotStamp, roofs[i] - x - 47, y - roofs[i + 1] - 47, 94, 94);
}

// The sheet is fixed in metres. Keep the street strokes in screen units
// so small roads stay sharp at fractional zoom and on high-density phones.
function districtLines(roads) {
  const lanes = new Path2D(),
    paths = new Path2D();
  let hasLanes = false;
  for (const [kind, xy] of roads) {
    if (kind === "road" || kind === "trail") continue;
    const p = kind === "lane" || kind === "infill" ? lanes : paths;
    if (p === lanes) hasLanes = true;
    p.moveTo(xy[0] - originX, originY - xy[1]);
    for (let j = 2; j < xy.length; j += 2) p.lineTo(xy[j] - originX, originY - xy[j + 1]);
  }
  return { lanes, paths, hasLanes };
}

function districtStreets(sheet, alpha) {
  // Some village links extend beyond the sheet. Match the canvas clip
  // so they cannot disappear in mid-pan as their town leaves the screen.
  ctx.save();
  ctx.beginPath();
  ctx.rect(sheet.x - originX, originY - sheet.y, sheet.w, sheet.h);
  ctx.clip();
  const opacity = roofOpacity(scale);
  const paving = clamp((scale - 0.24) / 0.16, 0, 1);
  if (opacity) {
    if (!sheet.houses) {
      const { roofs } = sheet;
      sheet.houses = new Path2D();
      for (let i = 0; i < roofs.length; i += 4) {
        const w = roofs[i + 2] * 0.86,
          h = roofs[i + 3] * 0.86;
        sheet.houses.rect(roofs[i] - originX - w / 2, originY - roofs[i + 1] - h / 2, w, h);
      }
    }
    ctx.globalAlpha = alpha * opacity;
    paint(sheet.houses, "#c1a387");
  }
  // In a footpath village the paths are the local network.
  if (!sheet.hasLanes) {
    ctx.globalAlpha = alpha * clamp((scale - 0.014) * 13, 0, 1);
    ink(sheet.paths, "#adbec4", Math.max(0.82, 2.1 * scale));
  } else {
    if (scale > 0.06) {
      ctx.globalAlpha = alpha * clamp((scale - 0.06) * 7, 0, 0.8);
      ink(sheet.paths, "#ced1cc", Math.max(0.65, 1.5 * scale));
    }
    const lane = mapRoadSymbol("lane", scale);
    ctx.globalAlpha = alpha * clamp((scale - 0.012) * 16, 0, 1);
    ink(sheet.lanes, lane.edge, lane.width + 0.9 * paving);
    if (paving) {
      ctx.globalAlpha = alpha * paving;
      ink(sheet.lanes, lane.fill, lane.width);
    }
  }
  ctx.restore();
}

function townSheet(p, unit) {
  const zones = state.mode === "navaro" && !cityClose() && p === navaro && capital.zones;
  const copy = prints.get(p);
  const pending = useTownBlocks(p);
  const overview = streetOverview(state);
  // Keep subpixel lanes legible, then drop the exaggeration before
  // they grow wider than the chart's collectors at the next scale.
  const laneWidth = overview ? 0 : scale < 0.15 ? 7.5 : 5;
  if (
    copy &&
    copy.pending === pending &&
    copy.zones === zones &&
    copy.night === night &&
    copy.unit === unit &&
    copy.laneWidth === laneWidth
  )
    return copy;
  const [x, b, r, y] = townBounds(p),
    w = r - x,
    h = y - b;
  const c = document.createElement("canvas");
  c.width = Math.ceil(w * unit);
  c.height = Math.ceil(h * unit);
  const g = c.getContext("2d");
  g.scale(unit, unit);
  g.lineJoin = g.lineCap = "round";
  const sheet = { zones, c, x, y, w: c.width / unit, h: c.height / unit, night, unit, pending, laneWidth };
  if (pending) {
    occupiedGround(g, p.blocks, x, y, overview);
    prints.set(p, sheet);
    return sheet;
  }
  const { roofs, roads, parks } = readTownPrint(p.print);
  function trace(xy) {
    g.moveTo(xy[0] - x, y - xy[1]);
    for (let i = 2; i < xy.length; i += 2) g.lineTo(xy[i] - x, y - xy[i + 1]);
  }
  // Soften the transition to open ground with individual plots, never a
  // bounding box. Draw small roofs last to keep lanes legible.
  function houses(plots) {
    g.fillStyle = plots ? (night ? "#9c8b746e" : "#efddc785") : night ? "#e1cbb1" : "#996f56";
    for (let i = 0; i < roofs.length; i += 4) {
      if (zones && zones[i / 4] === ".") continue;
      if (zones) g.fillStyle = neighbourhoods[+zones[i / 4]][2] + (plots ? "48" : "");
      const pad = plots ? 9 + patchNoise(roofs[i], roofs[i + 1], 1) * 12 : 0;
      const rw = roofs[i + 2] * 0.86 + pad,
        rh = roofs[i + 3] * 0.86 + pad;
      g.fillRect(roofs[i] - x - rw / 2, y - roofs[i + 1] - rh / 2, rw, rh);
    }
  }
  // Small groups of garden trees merge into the rural canopy at the
  // edge of a settlement. Paint behind the plots, streets and roofs.
  if (overview) {
    townGround(g, roofs, x, y);
    Object.assign(sheet, districtLines(roads), { roofs });
  } else if (!zones) {
    g.fillStyle = night ? "#3873448c" : "#71a76970";
    g.beginPath();
    for (let i = 0; i < roofs.length; i += 4) {
      const u = roofs[i],
        v = roofs[i + 1];
      if (patchNoise(u, v, 11) > 0.27) continue;
      const a = u - x + 42 * (patchNoise(u, v, 12) - 0.5);
      const b = y - v + 42 * (patchNoise(u, v, 13) - 0.5);
      const r = 9 + 13 * patchNoise(u, v, 14);
      g.moveTo(a + r, b);
      g.arc(a, b, r, 0, Math.PI * 2);
      g.moveTo(a + r * 1.39, b + 6);
      g.arc(a + r * 0.8, b + 6, r * 0.59, 0, Math.PI * 2);
    }
    g.fill();
  }
  if (!overview) houses(true);
  for (const { lawn, groves } of previewParks(parks)) {
    g.beginPath();
    g.moveTo(lawn.at(-1)[4] - x, y - lawn.at(-1)[5]);
    for (const [a, b, c, d, e, f] of lawn) g.bezierCurveTo(a - x, y - b, c - x, y - d, e - x, y - f);
    g.fillStyle = night ? "#538251" : overview ? "#bfdfbb" : "#b3d499";
    g.fill();
    g.beginPath();
    for (const [u, v, r] of groves) {
      g.moveTo(u - x + r, y - v);
      g.arc(u - x, y - v, r, 0, Math.PI * 2);
    }
    g.fillStyle = night ? "#336d46" : overview ? "#8fc698" : "#6daf77";
    g.fill();
  }
  if (overview) {
    prints.set(p, sheet);
    return sheet;
  }
  // The chart paints continuous regional roads after all town sheets.
  // Only the smaller streets belong to the six-metre overview here.
  for (const lanes of [false, true]) {
    g.beginPath();
    for (const [kind, xy] of roads) {
      if (kind === "road") continue;
      if ((kind === "lane" || kind === "infill") === lanes) trace(xy);
    }
    g.strokeStyle = night ? (lanes ? "#c5b593" : "#bcac87") : lanes ? "#fffef9" : "#fff4d9";
    g.lineWidth = lanes ? laneWidth : 3.5;
    g.stroke();
  }
  houses(false);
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
    const [l, b, r, t] = townBounds(p);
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
  const streets = [];
  for (const [place, alpha] of towns) {
    const sheet = townSheet(place, unit);
    ctx.globalAlpha = sheet.lanes ? alpha * clamp((0.44 - scale) / 0.18, 0, 1) : alpha;
    ctx.drawImage(sheet.c, sheet.x - originX, originY - sheet.y, sheet.w, sheet.h);
    if (sheet.lanes) streets.push([sheet, alpha]);
  }
  // A neighbouring town's tint must never cover the first town's streets.
  for (const [sheet, alpha] of streets) districtStreets(sheet, alpha);
  ctx.restore();
}

// Each tile covers only a few rows of the 400 m field grid.
const fieldSketches = new Map(),
  meadowRows = new Map();
for (const site of atlas.meadows) {
  const y = site[1] * 400;
  if (!meadowRows.has(y)) meadowRows.set(y, []);
  meadowRows.get(y).push(site);
}

// The camera can move by fractions of a device pixel. Keep the land clip on
// the main canvas, paste to integer edges, and shift the source window within
// a two-pixel gutter. Adjacent tiles share samples without painting twice.
const ruralSheets = new Map();
function ruralPaint() {
  const active = theme === "base" && scale > 0.005;
  const side = 256,
    pad = 2,
    size = side + 2 * pad,
    unit = scale * ratio;
  const dx = Math.round(offsetX * ratio),
    dy = Math.round(offsetY * ratio);
  const left = Math.max(0, Math.floor(-dx / side) * side),
    top = Math.max(0, Math.floor(-dy / side) * side),
    right = Math.min(dem.width * dem.step * unit, canvas.width - dx),
    bottom = Math.min(dem.height * dem.step * unit, canvas.height - dy);
  const count = Math.ceil((right - left) / side) * Math.ceil((bottom - top) / side);
  // At street scale the visible ground is cheap to draw. Give the memory
  // back to the detailed plan. Avoid oversized surfaces on large displays.
  let tiled = active && scale <= streetScale && count * size * size <= 10000000;
  const visible = new Map();
  if (tiled)
    for (let y = top; y < bottom; y += side)
      for (let x = left; x < right; x += side) visible.set([scale, ratio, night, x, y].join("/"), [x, y]);

  // Recycle departing canvases for newly exposed rows and columns.
  const spare = [];
  for (const [key, c] of ruralSheets)
    if (!visible.has(key)) {
      spare.push(c);
      ruralSheets.delete(key);
    }
  for (const [key, [x, y]] of visible) {
    if (ruralSheets.has(key)) continue;
    const c = spare.pop() || document.createElement("canvas");
    if (c.width !== size || c.height !== size) c.width = c.height = size;
    const g = c.getContext("2d");
    if (!g) {
      // A browser can refuse another canvas even below the pixel budget.
      // No tiles have been composited yet, so the vector fallback is safe.
      spare.push(c, ...ruralSheets.values());
      ruralSheets.clear();
      tiled = false;
      break;
    }
    g.clearRect(0, 0, size, size);
    g.save();
    g.setTransform(unit, 0, 0, unit, pad - x, pad - y);
    g.lineJoin = g.lineCap = "round";
    ruralFeatures(g, [
      originX + (x - pad) / unit,
      originY - (y + side + pad) / unit,
      originX + (x + side + pad) / unit,
      originY - (y - pad) / unit,
    ]);
    g.restore();
    ruralSheets.set(key, c);
  }
  for (const c of spare) c.width = 0;
  if (!active) return;
  ctx.save();
  if (tiled) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const sx = pad + dx - offsetX * ratio,
      sy = pad + dy - offsetY * ratio;
    for (const [key, [x, y]] of visible)
      ctx.drawImage(ruralSheets.get(key), sx, sy, side, side, x + dx, y + dy, side, side);
  } else ruralFeatures(ctx, box);
  ctx.restore();
}

// Long cultivated bands follow the dominant side of each ring. Work in
// local metres so the same rows line up after panning or changing style.
// Clip at paint time to handle irregular plots and re-entrant corners.
const plantedRows = new WeakMap();
function parcelRows(xy) {
  let u = 0,
    v = 0,
    length = 0;
  for (let i = 0; i < xy.length; i++) {
    const dx = xy[i][0] - xy.at(i - 1)[0],
      dy = xy[i][1] - xy.at(i - 1)[1];
    const size = dx * dx + dy * dy;
    if (size > length) {
      length = size;
      u = dx;
      v = dy;
    }
  }
  const rows = new Path2D();
  if (!length) return rows;
  u /= Math.sqrt(length);
  v /= Math.sqrt(length);
  const [x, y] = xy[0];
  let start = 0,
    end = 0,
    bottom = 0,
    top = 0;
  for (const [a, b] of xy) {
    const along = (a - x) * u + (b - y) * v;
    const across = (b - y) * u - (a - x) * v;
    start = Math.min(start, along);
    end = Math.max(end, along);
    bottom = Math.min(bottom, across);
    top = Math.max(top, across);
  }
  const spacing = 4.2 + patchNoise(x, y, 36) * 2.9;
  const interval = 4 + Math.floor(patchNoise(x, y, 37) * 6);
  let row = 0;
  for (let d = bottom + 0.5 * spacing; d < top; d += spacing) {
    if (++row % interval === 0) d += 0.42 * spacing;
    if (d >= top) break;
    const a = x - originX - d * v,
      b = originY - y - d * u;
    rows.moveTo(a + start * u, b - start * v);
    rows.lineTo(a + end * u, b - end * v);
  }
  return rows;
}

function fieldPlanting(g, outline, { xy, tone }) {
  if (scale <= 0.16) return;
  if (!plantedRows.has(xy)) plantedRows.set(xy, parcelRows(xy));
  g.save();
  g.clip(outline);
  g.globalAlpha *= clamp((scale - 0.16) * 3.1, 0, 1);
  g.strokeStyle = tone < 2 ? "#97683945" : "#42662546";
  g.lineWidth = 1.3 + patchNoise(...xy[0], 44) * 0.6;
  if (tone === 2 || tone === 5) g.setLineDash([0.6, 2.4]);
  g.stroke(plantedRows.get(xy));
  if (tone === 2 || tone === 5) g.setLineDash([]);
  // Short broken hedge lines and pale headlands remain inside the ring.
  g.strokeStyle = tone < 2 ? "#ffedb089" : "#e6eda075";
  g.lineWidth = 6;
  g.stroke(outline);
  if (tone === 2 || tone === 4) {
    g.strokeStyle = night ? "#30592992" : "#5281378e";
    g.lineWidth = 4.5;
    g.setLineDash([8, 3, 14, 2, 5, 7]);
    g.stroke(outline);
  }
  g.restore();
}

const plotColors = ["#e6d59f", "#e9dfb4", "#c7dba4", "#b7cf9f", "#e4d7aa", "#cdda97"];
const aerialPlotColors = ["#957741", "#abb66a", "#718939", "#687c32", "#bba455", "#769151"];
function drawFarmPlot(f, outline) {
  const fade = clamp((scale - 0.011) * 115, 0, 1);
  ctx.save();
  ctx.globalAlpha *= fade;
  paint(outline, (night ? aerialPlotColors : plotColors)[f.tone]);
  ink(outline, night ? "#465a34" : "#fff6d99e", clamp(1.7 * scale, 0.55, 2.1));
  fieldPlanting(ctx, outline, f);
  ctx.restore();
}

// Keep every silhouette anchored to the exported centre. A different
// rotation and reach for each group of lobes avoids a repeated tree stamp.
function crownShape(crowns, a, b, r, detail, seed) {
  crowns.moveTo(a + r, b);
  crowns.arc(a, b, r, 0, Math.PI * 2);
  if (!detail) return;
  const rotation = seed * Math.PI * 2;
  let dx = Math.cos(rotation),
    dy = Math.sin(rotation);
  for (let j = 0; j < 4; j++) {
    const reach = r * detail * (0.64 + 0.3 * ((seed * (13 + j)) % 1));
    const u = a + dx * reach,
      v = b + dy * reach;
    const previous = dx;
    dx = -dy;
    dy = previous;
    const size = r * (0.43 + 0.26 * ((seed * (21 + j)) % 1));
    crowns.moveTo(u + size, v);
    crowns.arc(u, v, size, 0, Math.PI * 2);
  }
}

function ruralFeatures(g, bounds) {
  const tones = night
    ? ["#bb9652", "#a0914d", "#98aa5b", "#8f9c48", "#748b47", "#afaf65"]
    : ["#e6d49e", "#efe1af", "#d1df99", "#c8db9d", "#b8d099", "#d9dfa9"];
  const fade = clamp((scale - 0.005) * 92, 0, 1);
  g.globalAlpha = fade * (night ? 0.84 : 0.78);
  g.strokeStyle = night ? "#52653693" : "#8598465c";
  g.lineWidth = clamp(scale * 2.6, 0.47, 3) / scale;
  for (const [y, row] of meadowRows) {
    if (y + 500 < bounds[1] || y - 100 > bounds[3]) continue;
    for (const site of row) {
      const [i, j, turn, mask] = site,
        x = i * 400;
      if (x + 500 < bounds[0] || x - 100 > bounds[2]) continue;
      if (!fieldSketches.has(site)) {
        fieldSketches.set(
          site,
          fieldGroup(i, j, turn)
            .filter((_, k) => mask & (1 << k))
            .map((f) => {
              const outline = path(f.xy);
              outline.closePath();
              return [outline, f];
            })
        );
      }
      for (const [outline, field] of fieldSketches.get(site)) {
        g.fillStyle = tones[field.tone];
        g.fill(outline);
        g.stroke(outline);
        fieldPlanting(g, outline, field);
      }
    }
  }
  // Groups of crowns break up the forest tint on the way down to a street.
  // Positions stay anchored to the ground model during a pan or change of style.
  if (scale > 0.028) {
    const x0 = Math.max(0, Math.floor((bounds[0] - originX) / dem.step) - 1);
    const x1 = Math.min(dem.width, Math.ceil((bounds[2] - originX) / dem.step) + 1);
    const y0 = Math.max(0, Math.floor((originY - bounds[3]) / dem.step) - 1);
    const y1 = Math.min(dem.height, Math.ceil((originY - bounds[1]) / dem.step) + 1);
    for (let layer = 0; layer < 2; layer++) {
      const leaf = night ? (layer ? "#9ab452" : "#103f2c") : layer ? "#b9df88" : "#287752";
      const close = scale > 0.23;
      g.globalAlpha = clamp((scale - 0.028) * 8, 0, layer ? 0.27 : night ? 0.46 : 0.39);
      let crowns = new Path2D(),
        tips,
        filled = false;
      function flush() {
        g.fillStyle = leaf;
        g.fill(crowns);
        if (tips) {
          g.fillStyle = night ? "#4c924d" : "#77b878";
          g.fill(tips);
          tips = null;
        }
      }
      for (let y = y0; y < y1; y++)
        for (let x = x0; x < x1; x++) {
          // Use the same groups on both sides of tile seams. Splitting a
          // translucent group at the edge would darken overlapping crowns.
          // Keep paths short even when the lobes of each crown are visible.
          if ((x === x0 || x % (close ? 4 : 16) === 0) && filled) {
            flush();
            crowns = new Path2D();
            filled = false;
          }
          const at = y * dem.width + x;
          if (groundData.wood[at] < 96) continue;
          const n = Math.floor((groundData.wood[at] / 17) * patchNoise(x, y, 7));
          const cx = (x + 0.1 + 0.8 * patchNoise(x, y, 12)) * dem.step,
            cy = (y + 0.1 + 0.8 * patchNoise(x, y, 13)) * dem.step;
          for (let k = 0; k < n; k++) {
            const a = cx + (patchNoise(x, y, 31 + k) - 0.5) * 79 - 3 * layer;
            const b = cy + (patchNoise(x, y, 51 + k) - 0.5) * 79 - 4 * layer;
            const r = 6 + patchNoise(x, y, 71 + k) * 12 - 3 * layer;
            // Both tones use the parent radius. Smaller crowns acquire
            // their lobes later, only when the rim is visible on screen.
            const detail = close ? clamp(((r + layer * 3) * scale - 4.2) / 2, 0, 1) : 0;
            const seed = detail ? patchNoise(x, y, 91 + k) : 0;
            const darker = layer && seed * detail > 0.52;
            if (darker) tips ??= new Path2D();
            crownShape(darker ? tips : crowns, a, b, r, detail, seed);
            filled = true;
          }
        }
      if (filled) flush();
    }
  }
}

const riverInk = {
  map: { bank: "#376e6680", water: "#459fbf" },
  terrain: { bank: "#355c548a", water: "#348fb1" },
  aerial: { bank: "#173f3db8", water: "#4ca3b9" },
};
const solidRiver = [];
function drawRiverNetwork(rivers, at) {
  if (regionalFill()) return;
  const colors = riverInk[state.base];
  // At district scale a narrow strip of bank separates water from the
  // canopy. At street scale shade inside the original bridge opening.
  const rim = clamp((scale - 0.006) * 120, 0, 1) * clamp((streetScale - scale) * 32, 0, 1);
  const inner = clamp((scale - streetScale) * 5, 0, 1);
  ctx.save();
  ctx.setLineDash(solidRiver);
  // Complete every bank before painting the water. A tributary's edge
  // must never cut across the channel it joins. Reuse the chart paths.
  for (let bank = rim || inner ? 1 : 0; bank >= 0; bank--) {
    ctx.strokeStyle = bank ? colors.bank : colors.water;
    for (const f of rivers) {
      if ((scale <= 0.026 && f.area <= 4) || !visible(f.bounds)) continue;
      const w = clamp(Math.sqrt(f.area) / 9, 0.5, 2);
      const width = Math.max(w, Math.min(28, scale * (w * 3 + 2.5)));
      const inset = inner * clamp((width - 1.25) * 0.32, 0, 2.4);
      if (bank && !rim && !inset) continue;
      const water = Math.max(width - inset, 0.5 + 0.24 * rim);
      ctx.lineWidth = (bank ? width + 1.25 * rim : water) / scale;
      ctx.stroke(at(f));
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
