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

function localStreets(d, roads) {
  const roadsByWidth = [];
  for (const kind of ["link", "path", "jetty", "trail", "lane", "road"]) {
    const road = roads.get(kind);
    if (!road) continue;
    const { width: w, edge, motor, urban } = streetProfile(d.fabric.style, kind);
    const arterial = kind === "road",
      pier = kind === "jetty";
    const weight = Math.max(w * scale, motor ? (arterial ? 1.5 : clamp(6 * scale, 0.62, 1.5)) : 1);
    if (scale < 0.34 && !motor) continue;
    roadsByWidth.push({ road, arterial, pier, motor, urban, weight, border: edge * scale * 2 });
  }
  ctx.save();
  ctx.globalAlpha = clamp(0.35 + scale * 2.5, 0.5, 1);
  // Each pass joins neighbouring segments before the kerbs and surface
  // are filled. Preserve breaks and pedestrian links in the source graph.
  for (const { road, weight, border, motor } of roadsByWidth) {
    if (motor && scale > 1.3) ink(road, night ? "#211f1844" : "#89623b30", weight + border + scale * 0.85);
    ink(road, night ? "#534d3c" : "#a69878", weight + border + 0.62);
  }
  for (const { road, weight, border, motor, urban } of roadsByWidth)
    if (motor) {
      ink(road, night ? "#b6a38c" : urban ? "#f5e5c7" : "#ead7ad", weight + border);
      if (urban && scale > 4) {
        ctx.lineCap = "butt";
        ink(road, "#9f856e45", weight + border, [0.064 * scale, 1.58 * scale]);
        ctx.lineCap = "round";
      }
    }
  for (const { road, weight, motor } of roadsByWidth)
    if (motor && scale > 1.2) ink(road, night ? "#534938" : "#918570", weight + 0.33 * scale);
  for (const { road, weight, motor, urban, arterial, pier } of roadsByWidth) {
    const surface = night
      ? motor
        ? arterial
          ? "#827d74"
          : urban
            ? "#a59f92"
            : "#b9a98c"
        : pier
          ? "#b9885c"
          : "#ddc799"
      : motor
        ? arterial
          ? scale < 0.88
            ? "#f7d8a2"
            : urban
              ? "#c5bcab"
              : "#d7c5a4"
          : urban
            ? "#ded9ca"
            : "#f1e4c8"
        : pier
          ? "#c18a57"
          : urban
            ? "#f5dfb6"
            : "#efd8a7";
    ink(road, surface, weight);
    if (motor && scale > 1.6) {
      ink(road, night ? "#615b5326" : "#664e3714", weight - 0.44 * scale);
      ink(road, night ? "#fffefa10" : "#fffdfa29", weight - 0.79 * scale);
    }
    if (!motor && scale > 2.65) {
      ctx.lineCap = "butt";
      ink(road, pier ? "#3e2e226e" : "#97734741", weight * 0.89, [
        0.08 * scale,
        (pier ? 0.42 : 1.04) * scale,
      ]);
      ctx.lineCap = "round";
    }
  }
  for (const { road, arterial } of roadsByWidth)
    if (arterial && scale > 1.42)
      ink(road, night ? "#f7ebbe" : "#fffcec", Math.max(1, 0.15 * scale), [2.52 * scale, 2.88 * scale]);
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
