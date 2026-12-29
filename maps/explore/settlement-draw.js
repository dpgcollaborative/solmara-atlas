// At street scale let the same ground, shade and planting continue out
// past the last lot. The national relief and shoreline stay underneath.
function localSetting() {
  if (scale <= 0.2) return;
  const guide = villageMode(state.mode) ? bundle.villages[state.mode].id : null;
  if (!guide && (state.mode !== "explore" || state.layer !== "places")) return;
  const tiles = [];
  for (const p of atlas.places) {
    if (!p.street || !frameStreets.has(p.id) || (guide && p.id !== guide)) continue;
    const [x, y] = p.xy,
      r = p.street.radius;
    if (visible([x - r, y - r, x + r, y + r])) tiles.push(p);
  }
  if (tiles.length) return tiles;
}

// A small wrapping texture, fixed to map coordinates. Each octave is
// interpolated before the next so close views don't resolve into squares.
function groundTexture() {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 512;
  const g = tile.getContext("2d");
  let seed = 127;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const image = g.createImageData(512, 512);
  const values = new Float32Array(512 * 512);
  for (const n of [4, 8, 16, 32, 64, 256, 512]) {
    const points = Float32Array.from({ length: n * n }, () => random() - 0.5);
    const amplitude = 155 / Math.pow(n, 0.28);
    const at = (i, j) => points[(j % n) * n + (i % n)];
    for (let y = 0; y < 512; y++) {
      const j = Math.floor((y * n) / 512),
        b = (y * n) / 512 - j;
      for (let x = 0; x < 512; x++) {
        const i = Math.floor((x * n) / 512),
          a = (x * n) / 512 - i;
        const top = at(i, j) * (1 - a) + at(i + 1, j) * a;
        const low = at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a;
        values[y * 512 + x] += amplitude * (top * (1 - b) + low * b);
      }
    }
  }
  for (const [i, v] of values.entries())
    image.data.set(v > 0 ? [79, 119, 51, Math.abs(v)] : [255, 237, 182, Math.abs(v)], i * 4);
  g.putImageData(image, 0, 0);
  return ctx.createPattern(tile, "repeat");
}
let undergrowth;
function groundWash(tiles) {
  const fade = clamp((scale - 0.2) * 2.8, 0, 1);
  const area = [east - originX, originY - north, width / scale, height / scale];
  ctx.save();
  for (const p of tiles) {
    const [x, y] = p.xy,
      r = p.street.radius;
    const { ground: land, urban } = landscape(p.street.style);
    const colour = ctx.createRadialGradient(x - originX, originY - y, r * 0.61, x - originX, originY - y, r);
    colour.addColorStop(0, land);
    colour.addColorStop(1, land + "00");
    ctx.globalAlpha =
      fade * (night ? (urban ? 0.37 : 0.11) : state.base === "terrain" ? 0.25 : urban ? 0.57 : 0.45);
    ctx.fillStyle = colour;
    ctx.fillRect(...area);
  }
  undergrowth ??= groundTexture();
  ctx.fillStyle = undergrowth;
  for (const ratio of [0.56, 0.073]) {
    ctx.globalAlpha = fade * (ratio > 0.2 ? 0.65 : 0.42);
    undergrowth.setTransform(new DOMMatrix().scale(ratio));
    ctx.fillRect(...area);
  }
  ctx.restore();
  for (const p of tiles) {
    const d = frameStreets.get(p.id);
    if (d.fabric.relief) drawHillside(d);
  }
}

// Distances in centimetres along the road. Use the same intersections to
// divide shared lines between towns and to break the painted centre line.
function streetJunctions(xy, arms) {
  const cuts = [],
    distance = [0];
  for (let i = 2; i < xy.length; i += 2) {
    const x = xy[i - 2],
      y = xy[i - 1],
      dx = xy[i] - x,
      dy = xy[i + 1] - y;
    const length = Math.hypot(dx, dy);
    distance.push(distance.at(-1) + length);
    if (!length) continue;
    // Allow one centimetre of rounding at a T junction. Leave parallel
    // streets and nearby dead ends alone.
    const l = Math.min(x, x + dx) - 1,
      r = Math.max(x, x + dx) + 1;
    const b = Math.min(y, y + dy) - 1,
      t = Math.max(y, y + dy) + 1;
    for (const [other, , p] of arms) {
      if (p === xy) continue;
      for (let j = 2; j < p.length; j += 2) {
        const a = p[j - 2],
          c = p[j - 1],
          u = p[j],
          v = p[j + 1];
        if ((a < l && u < l) || (a > r && u > r) || (c < b && v < b) || (c > t && v > t)) continue;
        const det = dx * (v - c) - dy * (u - a);
        if (!det) continue;
        const along = ((a - x) * (v - c) - (c - y) * (u - a)) / det;
        const across = ((a - x) * dy - (c - y) * dx) / det;
        const reach = Math.hypot(u - a, v - c);
        if (along < -1 / length || along > 1 + 1 / length || across < -1 / reach || across > 1 + 1 / reach)
          continue;
        const station = distance[i / 2 - 1] + along * length;
        const half = other === "lane" ? 320 : other === "infill" ? 370 : 480;
        const gap = Math.min(800, (half * length * reach) / Math.abs(det));
        cuts.push([station - gap, station + gap]);
      }
    }
  }
  return { cuts, distance };
}

function streetSection(xy, distance, start, stop) {
  const line = [];
  for (let i = 1; i < distance.length && distance[i - 1] < stop; i++) {
    const a = distance[i - 1],
      b = distance[i],
      j = 2 * i;
    if (b <= start || a === b) continue;
    const x = xy[j - 2],
      y = xy[j - 1],
      dx = xy[j] - x,
      dy = xy[j + 1] - y;
    const from = (Math.max(a, start) - a) / (b - a),
      to = (Math.min(b, stop) - a) / (b - a);
    if (!line.length) line.push(x + from * dx, y + from * dy);
    line.push(x + to * dx, y + to * dy);
  }
  return line;
}

// Cache by linework, shared by successive windows of the same town.
const streetDividers = new WeakMap();
function streetDivider(d) {
  if (streetDividers.has(d.lines)) return streetDividers.get(d.lines);
  const marks = new Path2D();
  const x0 = d.origin[0] - originX,
    y0 = originY - d.origin[1];
  const arms = d.lines.filter(([k]) => k === "road" || k === "lane" || k === "infill" || k === "main");
  for (const [kind, , xy] of arms) {
    if ((kind !== "road" && kind !== "main") || !streetKind(d, kind, xy)) continue;
    const { cuts, distance } = streetJunctions(xy, arms);
    // Leave the ends of a road clear where the next arm belongs to a
    // different tile. Draw each uninterrupted length as one dashed path.
    const end = distance.at(-1) - 350;
    cuts.sort((a, b) => a[0] - b[0]);
    cuts.push([end, Infinity]);
    let start = 350;
    for (const [left, right] of cuts) {
      const stop = Math.min(end, left);
      if (stop - start >= 250) {
        const line = streetSection(xy, distance, start, stop);
        marks.moveTo(x0 + line[0] / 100, y0 - line[1] / 100);
        for (let j = 2; j < line.length; j += 2) marks.lineTo(x0 + line[j] / 100, y0 - line[j + 1] / 100);
      }
      start = Math.max(start, right);
      if (start >= end) break;
    }
  }
  streetDividers.set(d.lines, marks);
  return marks;
}

function localStreets(d, roads) {
  const style = d.fabric.style || (d.fabric.village ? "Island footpaths" : "Urban infill");
  const close = scale > 0.88;
  const overview = !close && streetOverview(state);
  const layers = [];
  for (const kind of ["link", "passage", "path", "trail", "jetty", "lane", "infill", "road", "main"]) {
    const road = roads.get(kind);
    if (!road) continue;
    const main = kind === "main",
      arterial = main || kind === "road",
      pier = kind === "jetty";
    if (pier && state.view === "landing" && scale >= 0.7) continue;
    const profile = streetProfile(style, main ? "road" : kind === "infill" ? "lane" : kind);
    const { motor, urban } = profile;
    if (!motor && scale < 0.34 && !d.fabric.village) continue;
    const w = kind === "road" ? 5.9 : kind === "infill" ? 5.25 : pier ? 3.8 : profile.width;
    const minimum = main ? 1.9 : arterial ? 1.2 : motor ? 0.95 : kind === "trail" || pier ? 0.75 : 0.55;
    const symbol = overview && motor ? mapRoadSymbol(kind, scale) : null;
    const weight = symbol?.width ?? Math.max(w * scale, minimum);
    const border = close ? profile.edge * scale * 2 : 0;
    layers.push({ road, symbol, kind, main, arterial, pier, motor, urban, weight, border });
  }
  ctx.save();
  ctx.globalAlpha = clamp(0.35 + scale * 2.5, 0.5, 1);
  // Complete each layer across every street before moving inward. The next
  // pass opens the kerbs around side streets, even across road classes.
  if (scale > 1.3) {
    ctx.save();
    ctx.translate(0.25, 0.32);
    for (const { road, weight, border, motor } of layers)
      if (motor) ink(road, night ? "#211f1844" : "#71512e38", weight + border + scale * 0.55);
    ctx.restore();
  }
  for (const { road, symbol, main, motor, weight, border } of layers) {
    const rim = night ? "#604b34a6" : main ? "#b48e59cc" : motor ? "#a4998199" : "#a5865b99";
    ink(road, symbol?.edge ?? rim, weight + border + (motor ? 0.9 : 0.55));
  }
  if (close) {
    for (const { road, weight, border, motor, urban } of layers)
      if (motor) ink(road, night ? "#b6a38c" : urban ? "#f5e5c7" : "#ead7ad", weight + border);
    for (const { road, weight, motor } of layers)
      if (motor) ink(road, night ? "#534938" : "#918570", weight + 0.28 * scale);
  }
  for (const { road, symbol, kind, main, arterial, pier, weight, motor, urban } of layers) {
    let surface;
    if (symbol) surface = symbol.fill;
    else if (pier) surface = night ? "#b9885c" : "#c89762";
    else if (!motor) surface = night ? "#d8c394" : kind === "trail" ? "#efd8a7" : "#fff1d1";
    else if (!close)
      surface = night ? (main ? "#cfbb98" : "#c5b593") : main ? "#ffda95" : arterial ? "#fff8e1" : "#fffef9";
    else if (night) surface = main ? "#81796c" : arterial ? "#928c80" : urban ? "#aaa498" : "#b9a98c";
    else surface = main ? "#d3b98f" : arterial ? "#c9c2b4" : urban ? "#e0dbce" : "#f1e4c8";
    ink(road, surface, weight);
    if (motor && scale > 1.6) ink(road, night ? "#fffefa12" : "#fffdfa21", weight - 0.7 * scale);
    if (kind === "trail" && scale > 2.65) ink(road, "#9e753931", weight * 0.4);
    if (pier && scale > 1.2) {
      ctx.lineCap = "butt";
      ink(road, "#68472f91", weight, [scale * 0.12, scale * 0.52]);
      ctx.lineCap = "round";
    }
  }
  if (scale > 1.42 && (roads.has("main") || roads.has("road"))) {
    ctx.lineCap = "butt";
    ink(streetDivider(d), night ? "#f7ebbe" : "#fffdf4", Math.max(0.8, 0.15 * scale), [
      2.52 * scale,
      2.88 * scale,
    ]);
  }
  ctx.restore();
}

// Paint a small set of transparent crowns once per view palette. A
// silhouette and dappled light survive on the smallest street thumbnails.
const crownSprites = new Map();
function makeCrown(kind, index) {
  const key = kind + index + night;
  if (crownSprites.has(key)) return crownSprites.get(key);
  const tile = document.createElement("canvas");
  tile.width = tile.height = 160;
  const g = tile.getContext("2d");
  g.translate(60, 60);
  g.scale(50, 50);
  const colours = {
    shade: ["#214938", "#437646", "#699347", "#a0b754", "#c0c568"],
    orchard: ["#3e5a2e", "#518034", "#7c9f39", "#afbb53", "#e8e184"],
    pine: ["#143e37", "#245840", "#41795a", "#68a161", "#9eb774"],
    palm: ["#164434", "#287252", "#5ca359", "#91be56", "#c8dc7e"],
  }[kind];
  const parts = crownRecipe(kind, index);
  const fan = kind === "palm" || kind === "pine";
  function dab(x, y, r, colour) {
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.fillStyle = colour;
    g.fill();
  }
  function leaf(x, y, r, colour) {
    if (!fan) return dab(x, y, r, colour);
    g.save();
    g.rotate(Math.atan2(y, x));
    const end = Math.hypot(x, y) + r;
    g.beginPath();
    g.moveTo(-0.08, 0);
    g.quadraticCurveTo(0.47, -r * 2.7, end, -r * 0.23);
    g.quadraticCurveTo(0.48, r * 0.92, -0.08, 0);
    g.fillStyle = colour;
    g.fill();
    g.restore();
  }
  const silhouette = () => {
    const p = new Path2D();
    for (const [x, y, r] of parts) {
      const c = new Path2D();
      if (fan) {
        c.ellipse(x * 0.62, y * 0.62, Math.hypot(x, y) * 0.57, r, Math.atan2(y, x), 0, Math.PI * 2);
      } else c.arc(x, y, r, 0, Math.PI * 2);
      p.addPath(c);
    }
    return p;
  };
  const shape = silhouette();
  g.save();
  g.translate(0.49, 0.58);
  g.fillStyle = night ? "#0c231992" : "#34472e56";
  g.fill(shape);
  g.restore();
  dab(0, 0, fan ? 0.29 : 0.56, colours[0]);
  for (const [x, y, r] of parts) leaf(x, y, r, colours[0]);
  for (const [k, [x, y, r]] of parts.entries()) {
    const sun = x + y * 0.81;
    const level = sun > 0.5 ? 1 : sun < -0.22 ? 3 : 2;
    leaf(x * 0.94 - 0.022, y * 0.94 - 0.022, r * 0.92, colours[level]);
    if (fan) {
      leaf(x * 0.78, y * 0.78, r * 0.27, colours[Math.min(4, level + 1)]);
    } else {
      dab(x - 0.084, y - 0.072, r * (0.49 + (k % 4) * 0.056), colours[Math.min(4, level + 1)]);
      dab(x + r * 0.31, y - 0.08, r * 0.32, "#f8ee903b");
    }
  }
  if (!fan) {
    for (let k = 0; k < 8; k++) {
      const r = 0.33 + 0.08 * Math.sin(k * 7.5);
      const x = r * Math.cos(k * 2.4),
        y = r * Math.sin(k * 2.4);
      dab(x, y, 0.23, colours[x + y > 0 ? 1 : 2]);
      dab(x - 0.04, y - 0.06, 0.16, colours[x + y > 0 ? 2 : 3]);
      if (kind === "orchard" && index % 3 === 0) dab(x - 0.07, y - 0.03, 0.055, "#f6b146");
    }
  }
  dab(-0.04, -0.05, fan ? 0.1 : 0.22, colours[3]);
  if (night || index % 2 === 0) {
    g.globalCompositeOperation = "source-atop";
    g.fillStyle = night ? "#13281935" : "#08444a24";
    g.fillRect(-1, -1, 3, 3);
  }
  crownSprites.set(key, tile);
  return tile;
}

function localCanopy(d, geo) {
  if (!geo.groves) {
    const groves = new Map();
    for (const [i, t] of d.fabric.trees.entries()) {
      const key = Math.floor(t[0] / 220) + "," + Math.floor(t[1] / 220);
      if (!groves.has(key)) groves.set(key, []);
      groves.get(key).push(i);
    }
    geo.groves = groves;
  }
  const [l, b, r, t] = box;
  for (let i = Math.floor((l - 10) / 220); i <= Math.floor((r + 10) / 220); i++)
    for (let j = Math.floor((b - 10) / 220); j <= Math.floor((t + 10) / 220); j++) {
      const indices = geo.groves.get(i + "," + j);
      if (!indices) continue;
      for (const index of indices) {
        const [a, c, radius, kind] = d.fabric.trees[index];
        if (a < l - 9 || a > r + 9 || c < b - 9 || c > t + 9) continue;
        const [x, y] = pixel([a, c]);
        const source = d.treeIds?.[index] ?? index;
        const size = Math.max(0.7, radius * scale);
        if (size < 2.32) {
          circle(x, y, size, kind === "pine" ? "#367955" : source % 2 ? "#789c4a" : "#568550");
          continue;
        }
        ctx.drawImage(makeCrown(kind, source % 8), x - 1.2 * size, y - 1.2 * size, size * 3.2, size * 3.2);
      }
    }
}

function yardBorders(d, paths, outlines) {
  ctx.save();
  const { urban } = landscape(d.fabric.style);
  ctx.lineWidth = Math.min(9, scale * (urban ? 0.39 : 0.49));
  ctx.strokeStyle = night ? "#262f2382" : urban ? "#99705152" : "#53733052";
  ctx.stroke(outlines);
  ctx.translate(-0.09 * scale, -0.11 * scale);
  ctx.strokeStyle = night ? "#d4c59178" : urban ? "#fff0c7" : "#bcce77";
  ctx.lineWidth = Math.max(0.61, scale * 0.15);
  ctx.stroke(outlines);
  if (scale > 3.1) {
    // Occasional planted strips, inset into the plot. Entrances and walks
    // are laid over them, so no illustrated edging cuts across a path.
    for (const i of [0, 2]) {
      ctx.save();
      ctx.clip(paths[i]);
      ctx.strokeStyle = i === 0 ? "#52833e86" : "#637a4188";
      ctx.lineWidth = 1.16 * scale;
      ctx.stroke(paths[i]);
      ctx.strokeStyle = i === 0 ? "#acd476a8" : "#aec97690";
      ctx.lineWidth = 1.04 * scale;
      ctx.setLineDash([0.18 * scale, 0.82 * scale]);
      ctx.stroke(paths[i]);
      ctx.restore();
    }
  }
  ctx.restore();
}

// A long approach can extend beyond the zoom where buildings are drawn.
// Keep its endpoints and trace visible independently of tile load order.
function approachPins(view) {
  const route = view.detail.route;
  const p = new Path2D();
  for (const xy of route) p.lineTo(...pixel(xy));
  ctx.save();
  ctx.strokeStyle = "#fff8da";
  ctx.lineWidth = 7.6;
  ctx.stroke(p);
  ctx.strokeStyle = "#aa4519";
  ctx.lineWidth = 4.2;
  ctx.stroke(p);
  ctx.restore();
  const guide = !!buildingVisit;
  const action = guide ? "door" : "pick",
    id = guide ? view.door : view.id;
  const first = route[0],
    last = route.at(-1);
  const [a, b] = pixel(first),
    [x, y] = pixel(last);
  const vertical = Math.abs(y - b) > Math.abs(x - a);
  const dx = vertical ? 1 : 0,
    dy = vertical ? 0 : 1;
  if (Math.hypot(x - a, y - b) > 70)
    cityLabel(last, "Path end", "", "#006d63", "endpoint", id, [dx, dy], true);
  cityLabel(first, "Entrance", "", "#9d4418", action, id, [-dx, -dy], true);
  if (Math.hypot(x - a, y - b) > 70) {
    circle(x, y, 5, "#006d63", "#fff3df", 2);
    hits.push({ x, y, w: 10, h: 10, kind: "endpoint", value: id });
  }
  if (!guide) {
    circle(a, b, 5, "#9d4418", "#fff3df", 2);
  }
}

function inspectEnd() {
  const view = buildingVisit || selected;
  if (view?.detail?.showPath) focus(false, false, target([view.detail.route.at(-1)], small ? 62 : 118));
}
