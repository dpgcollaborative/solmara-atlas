const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const { halvi: H, nela: N, dem } = bundle;
const narrow = () =>
  matchMedia("(max-width:740px) and (orientation:portrait)").matches ||
  (innerWidth <= 740 && innerHeight > 520);
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const clamp = (x, l, h) => Math.max(l, Math.min(x, h));
const count = (n) => n.toLocaleString("en-US");
const unpack = async (source, raw = false) => {
  const str = await source;
  const bin = Uint8Array.fromBase64
    ? Uint8Array.fromBase64(str)
    : Uint8Array.from(atob(str), (ch) => ch.charCodeAt(0));
  const stream = new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"));
  return raw ? new Int16Array(await new Response(stream).arrayBuffer()) : new Response(stream).json();
};
const [atlas, heights] = await Promise.all([unpack(bundle.overview), unpack(bundle.grid, true)]);
const places = new Map(atlas.places.map((p) => [p.id, p]));
const sites = new Map(atlas.sites.map((s) => [s.id, s]));
const bySize = [...atlas.places].sort((a, b) => b.residents - a.residents);
const townServices = new Map();
for (const s of atlas.sites) {
  if (!townServices.has(s.place)) townServices.set(s.place, []);
  townServices.get(s.place).push(s);
}
const categories = {
  health: /^(hospitals|healthCentres|nursingStations|health-outreach)$/,
  civil:
    /^(civilOffices|welfareOffices|idCentres|outreach|permit-office|post-office|civil-registration-outreach|welfare-outreach|id-outreach)$/,
  cash: /^(bankBranches|moneyAgents|atms)$/,
  markets: /^markets$/,
  schools: /Schools|technical-college|university/,
};
function accessKey() {
  return state.weather === "dry" ? "dry" : state.delay ? "delay" : "rain";
}

let state = storyState(location.hash),
  selected = null,
  collapsed = false;
const canvas = $("#surface"),
  ctx = canvas.getContext("2d", { alpha: false });
const originX = dem.left,
  originY = dem.top;
const chartGroups = ["islands", "rivers", "lakes", "contours", "roads", "boundaries", "fields"];
function boundsOf(points) {
  let a = Infinity,
    b = Infinity,
    c = -Infinity,
    d = -Infinity;
  for (const [x, y] of points) {
    if (x < a) a = x;
    if (x > c) c = x;
    if (y < b) b = y;
    if (y > d) d = y;
  }
  return [a, b, c, d];
}
function path(points) {
  const p = new Path2D();
  for (const [x, y] of points) p.lineTo(x - originX, originY - y);
  return p;
}
for (const group of chartGroups)
  for (const f of atlas[group]) {
    f.bounds = boundsOf(f.xy);
    f.far = path(outline(f.xy, 18));
    f.near = path(f.xy);
  }
for (const weather of [H.dry, H.rain])
  for (const leg of [...weather.out, ...weather.home]) leg.route = path(leg.xy);

// One small texture for each style, hillshaded from the projected ground samples.
// Ocean and land still use the vector coastline, including tiny headlands.
function terrain(style) {
  const { width: w, height: h } = dem;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d"),
    image = g.createImageData(w, h);
  const ramp =
    style === "map"
      ? [
          [249, 244, 218],
          [218, 231, 190],
          [187, 219, 176],
          [160, 203, 159],
          [145, 189, 160],
          [234, 234, 203],
        ]
      : style === "terrain"
        ? [
            [238, 237, 196],
            [182, 219, 150],
            [127, 187, 133],
            [161, 183, 116],
            [207, 183, 133],
            [248, 244, 219],
          ]
        : [
            [156, 162, 100],
            [120, 146, 83],
            [71, 124, 80],
            [47, 103, 71],
            [70, 97, 76],
            [147, 141, 117],
          ];
  const stops = [0, 55, 180, 430, 850, 1470];
  let seed = 373;
  for (let i = 0; i < heights.length; i++) {
    const z = Math.max(0, heights[i]);
    let band = 0;
    while (band < 4 && z > stops[band + 1]) band++;
    const t = Math.min(1, (z - stops[band]) / (stops[band + 1] - stops[band]));
    const east = (heights[i + 1] < 0 ? z : heights[i + 1]) - (heights[i - 1] < 0 ? z : heights[i - 1]);
    const south = (heights[i + w] < 0 ? z : heights[i + w]) - (heights[i - w] < 0 ? z : heights[i - w]);
    seed = (1664525 * seed + 1013904223) >>> 0;
    const shade =
      clamp((east + south) * 0.006, -0.78, 0.74) * (style === "map" ? 53 : 110) +
      (seed / 4294967296 - 0.5) * (style === "aerial" ? 32 : 6);
    for (let k = 0; k < 3; k++)
      image.data[4 * i + k] = ramp[band][k] * (1 - t) + ramp[band + 1][k] * t + shade;
    image.data[4 * i + 3] = 255;
  }
  g.putImageData(image, 0, 0);
  return c;
}
// Two overlapping seamless textures suggest ground cover in the illustrative
// aerial style. Their scale is fixed in metres and the same vector coast clips
// both. Roads, fields, roofs and water are painted over the texture.
function makeGround() {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 768;
  const g = tile.getContext("2d");
  let seed = 814;
  const rand = () => {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < 320; i++) {
    const x = rand() * 768,
      y = rand() * 768,
      spread = rand() * 64 + 9;
    const hue = rand() > 0.42 ? "#375d3e" : "#a39958";
    for (let j = 0; j < 90; j++) {
      const px = (768 + x + (rand() + rand() - 1) * spread) % 768;
      const py = (768 + y + (rand() + rand() - 1) * spread) % 768;
      const r = rand() * 5 + 3;
      g.beginPath();
      g.arc(px + 2, py + 3, r, 0, Math.PI * 2);
      g.fillStyle = "#2334266c";
      g.fill();
      g.beginPath();
      g.arc(px, py, r, 0, Math.PI * 2);
      g.fillStyle = hue;
      g.fill();
      g.beginPath();
      g.arc(px - 1.6, py - 1.6, r * 0.67, 0, Math.PI * 2);
      g.fillStyle = rand() > 0.5 ? "#a8c77d66" : "#74884777";
      g.fill();
    }
  }
  return ctx.createPattern(tile, "repeat");
}
const ground = makeGround();
const surfaces = Object.fromEntries(["map", "terrain", "aerial"].map((key) => [key, terrain(key)]));
const sea = { map: "#a9d8e6", terrain: "#a4d5e0", aerial: "#194f68" };
function thumbnails() {
  for (const thumb of $$("#layers canvas")) {
    const key = thumb.parentElement.dataset.base;
    thumb.width = 160;
    thumb.height = 105;
    const g = thumb.getContext("2d");
    g.fillStyle = sea[key];
    g.fillRect(0, 0, 160, 105);
    g.setTransform(0.004, 0, 0, 0.004, -220, -247);
    g.save();
    g.clip(atlas.islands[0].far);
    g.drawImage(surfaces[key], 0, 0, 132000, 120000);
    g.restore();
    for (const r of key === "terrain" ? atlas.contours : atlas.roads) {
      if (key !== "terrain" && r.type !== "main road") continue;
      g.lineWidth = key === "map" ? 640 : 230;
      g.strokeStyle = key === "map" ? "#fffdf4" : key === "terrain" ? "#65412e70" : "#e6dcb7";
      g.stroke(r.far);
    }
  }
}

const map = L.map("map", {
  crs: L.CRS.Simple,
  // The layout handler reframes after the panel settles on rotation.
  trackResize: false,
  zoomControl: false,
  attributionControl: false,
  zoomAnimation: false,
  fadeAnimation: false,
  maxBoundsViscosity: 1,
  minZoom: -9.6,
  maxZoom: 4.6,
  keyboard: false,
  zoomSnap: 0,
  zoomDelta: 0.75,
  wheelPxPerZoomLevel: 115,
  inertia: true,
  // Leave room for the bottom sheet even at the country zoom on short phones.
  maxBounds: [
    [8540000, 30000],
    [9160000, 662000],
  ],
});
const localCache = new Map(),
  pending = new Map();
async function details(id) {
  if (localCache.has(id)) return localCache.get(id);
  if (!pending.has(id))
    pending.set(
      id,
      unpack(bundle.chunks?.[id] ?? readTile(id))
        .then((d) => {
          if (d.id !== id) throw Error("Wrong street data for " + id);
          localCache.set(id, d);
          // A new story may need the same district as a discarded address lookup.
          drawSoon();
          return d;
        })
        .finally(() => pending.delete(id))
    );
  return pending.get(id);
}
let hits = [],
  markers = [],
  reservations = [],
  frame = 0,
  motion = 0;
let width, height, scale, east, north, box, night, small, offsetX, offsetY;
const pixel = ([x, y]) => [(x - east) * scale, (north - y) * scale];
const onScreen = ([x, y], pad = 0) => x >= -pad && x <= width + pad && y >= -pad && y <= height + pad;
const visible = ([w, s, e, n]) => e >= box[0] && w <= box[2] && s <= box[3] && n >= box[1];
function drawSoon() {
  if (!frame) frame = requestAnimationFrame(draw);
}
function range() {
  const rect = $("#panel").getBoundingClientRect();
  const top = small ? 65 : 54,
    bottom = small ? (rect.height || 33) + 54 : 75;
  let left = small ? 18 : (rect.right || 32) + 30;
  if (left > width - 200) left = 18;
  return [left, top, width - (small ? 44 : 80), Math.max(top + 84, height - bottom)];
}
function target(points, minimum = 100, floor = -9.6, ceiling = 4.6) {
  const [a, b, c, d] = boundsOf(points);
  const [left, top, right, bottom] = range();
  const w = Math.max(120, right - left),
    h = Math.max(80, bottom - top);
  const zoom = clamp(
    Math.log2(Math.min(w / Math.max(minimum, c - a), h / Math.max(minimum * 0.65, d - b))),
    Math.min(4.6, floor),
    Math.min(4.6, ceiling)
  );
  return [
    (a + c) / 2 - (left + right - width) / 2 / 2 ** zoom,
    (b + d) / 2 + (top + bottom - height) / 2 / 2 ** zoom,
    zoom,
  ];
}
function locationFrame(whole = false) {
  if (whole || (state.mode === "explore" && !selected))
    return target([
      [278000, 8787000],
      [415000, 8914000],
    ]);
  const approach = buildingVisit?.detail || selected?.detail;
  if (approach?.showPath && (villageMode(state.mode) || state.layer === "places"))
    return target(frameApproach([...approach.route, ...approach.plot]), 68);
  if (villageMode(state.mode)) return buildingVisit ? cityFrame() : villageFrame();
  if (state.mode === "navaro") return cityFrame();
  if (selected) {
    if (selected.level === "district") {
      const home = locationFrame(true)[2];
      return target([selected.bounds.slice(0, 2), selected.bounds.slice(2)], 1400, home + 0.76, home + 2.18);
    }
    if (selected.residents && state.view === "streets") return target([selected.xy], small ? 202 : 248);
    if (selected.residents) return target([selected.bounds.slice(0, 2), selected.bounds.slice(2)], 1400);
    return target([selected.xy], selected.position === "point" ? 1500 : Math.min(390, width * 0.36));
  }
  if (state.mode === "halvi") {
    const a = H.anchors;
    if (state.step === 1) return target([a.home, a.village], small ? 590 : 890);
    if (state.step === 3) return target([a.port, a.bank], small ? 480 : 790);
    if (state.step === 2) return target(H.dry.out[1].xy.concat([a.home, a.jetty]), small ? 7800 : 6800);
    const [w, s, e, n] = boundsOf(H.dry.out.flatMap((l) => l.xy));
    return target([
      [w - 4100, s - 2800],
      [e + 2800, n + 2300],
    ]);
  }
  const point = N.sites[N.days[state.step].site].xy;
  return state.step === 0
    ? target(
        Object.values(N.sites).map((v) => v.xy),
        small ? 1480 : 2050
      )
    : target([point], small ? 430 : 760);
}
function focus(whole = false, instant = false, frameTarget = null) {
  width = canvas.clientWidth;
  height = canvas.clientHeight;
  small = narrow();
  cancelAnimationFrame(motion);
  const [x, y, z] = frameTarget || locationFrame(whole);
  const set = (x, y, z) => map.setView([y, x], z, { animate: false });
  if (instant || reduceMotion.matches || !map.getBounds().isValid()) {
    set(x, y, z);
    drawSoon();
    return;
  }
  const start = performance.now(),
    from = map.getCenter(),
    zoom = map.getZoom();
  // Pull back before travelling between settlements.
  const distance = Math.hypot(x - from.lng, y - from.lat);
  const wide = Math.min(z, zoom, Math.log2(Math.min(width, height) / Math.max(1, distance)));
  const duration = distance > 4000 ? 740 : 450;
  const ease = (t) => t * t * (3 - 2 * t);
  function step(now) {
    const t = clamp((now - start) / duration, 0, 1),
      k = ease(clamp((t - 0.18) / 0.64, 0, 1));
    const a = ease(Math.min(t * 2, 1)),
      b = ease(Math.max(0, t * 2 - 1));
    set(
      from.lng + (x - from.lng) * k,
      from.lat + (y - from.lat) * k,
      zoom + (wide - zoom) * a + (z - wide) * b
    );
    if (t < 1) motion = requestAnimationFrame(step);
    else drawSoon();
  }
  motion = requestAnimationFrame(step);
}

function ink(p, color, weight, dash = []) {
  ctx.strokeStyle = color;
  ctx.lineWidth = weight / scale;
  ctx.setLineDash(dash.map((d) => d / scale));
  ctx.stroke(p);
}
function paint(p, color) {
  ctx.fillStyle = color;
  ctx.fill(p);
}
function circle(x, y, r, fill, border, line = 1) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
  if (border) {
    ctx.lineWidth = line;
    ctx.strokeStyle = border;
    ctx.stroke();
  }
}
function geography() {
  const style = state.base,
    shade = style === "terrain";
  const water = sea[style];
  const sky = ctx.createLinearGradient(0, 0, width * 0.7, height);
  sky.addColorStop(0, night ? "#123f54" : "#bbdfe8");
  sky.addColorStop(0.58, water);
  sky.addColorStop(1, night ? "#173f59" : "#95ccdf");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, width, height);
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  const at = (f) => (scale < 0.039 ? f.far : f.near);
  $("#mapCaption").classList.toggle("dark", night);
  for (const f of atlas.islands.filter((f) => visible(f.bounds))) {
    const p = at(f);
    for (const [weight, color] of [
      [85, "#dcffff28"],
      [49, "#ccfff939"],
      [24, "#b8f1e7a6"],
      [8, "#f8f2d5"],
    ])
      ink(p, night ? "#62b6ab38" : color, weight);
    ctx.save();
    ctx.clip(p);
    ctx.fillStyle = "#eef0d3";
    ctx.fillRect(0, 0, 132000, 120000);
    ctx.drawImage(surfaces[style], 0, 0, 132000, 120000);
    // Reuse the national relief for extra contrast at the guide overview.
    // Always fade it out before opening the register at street level.
    if (villageMode(state.mode) && style === "map" && scale < 0.48) {
      ctx.globalAlpha = clamp((0.48 - scale) * 3, 0, 0.68);
      ctx.drawImage(surfaces.terrain, 0, 0, 132000, 120000);
      ctx.globalAlpha = 1;
    }
    const vicinity = localSetting();
    if (night && scale > 0.045) {
      ctx.fillStyle = ground;
      for (const size of [1.71, 0.48]) {
        ground.setTransform(new DOMMatrix().scale(size));
        ctx.globalAlpha = Math.min(size > 1 ? 0.25 : 0.63, scale * 1.6) * (vicinity ? 0.34 : 1);
        ctx.fillRect(east - originX, originY - north, width / scale, height / scale);
      }
    }
    if (vicinity) groundWash(vicinity);
    areaPaint();
    ctx.restore();
    ink(p, night ? "#dde6bf" : "#6c9e91", 1);
  }
  if (!regionalFill() && theme !== "times" && theme !== "older" && scale > 0.011)
    for (const f of atlas.fields)
      if (visible(f.bounds)) {
        const field = night
          ? ["#957741", "#abb66a", "#718939", "#687c32", "#bba455", "#769151"]
          : ["#e6d59f", "#e9dfb4", "#c7dba4", "#b7cf9f", "#e4d7aa", "#cdda97"];
        paint(at(f), field[f.tone]);
        ink(at(f), night ? "#465a34" : "#fdf2dca0", 0.7);
      }
  if ((shade || (state.mode === "fenyr" && !night && scale < 0.36)) && !regionalFill() && scale > 0.008)
    for (const f of atlas.contours)
      if (visible(f.bounds)) ink(at(f), f.height % 500 === 0 ? "#69542c7a" : "#69542c40", 0.85);
  for (const f of atlas.rivers)
    if (!regionalFill() && visible(f.bounds) && (scale > 0.026 || f.area > 4)) {
      const w = clamp(Math.sqrt(f.area) / 9, 0.5, 2);
      ink(at(f), night ? "#438c9f" : "#68b7cc", Math.max(w, Math.min(28, scale * (w * 3 + 2.5))));
    }
  for (const f of atlas.lakes) if (visible(f.bounds)) paint(at(f), water);
  if (!night && (!broad() || theme === "base") && scale < 0.55)
    for (const f of atlas.boundaries)
      if (f.level <= (scale < 0.018 ? 1 : 2) && visible(f.bounds)) ink(at(f), "#65527169", 1, [4, 4]);
  const roads = atlas.roads.filter((f) => visible(f.bounds));
  for (const f of roads) {
    if (f.type === "ferry") ink(at(f), night ? "#dbefefa6" : "#448faa", 1.3, [5, 6]);
    if (!regionalFill() && theme !== "times" && f.type === "trail" && scale > 0.012)
      ink(at(f), night ? "#e1cf9c9c" : "#906b468f", scale > 0.043 ? 1.5 : 1, [3, 3]);
  }
  if (theme !== "times" && !regionalFill())
    for (const main of [false, true])
      for (const edge of [true, false])
        for (const f of roads) {
          if (["trail", "ferry"].includes(f.type) || (f.type === "main road") !== main) continue;
          const w = main ? clamp(2 + scale * 21, 2.1, 5.3) : clamp(1 + scale * 13, 0.9, 3.8);
          const color = night ? "#cfbb98" : main ? "#f9d18c" : "#fffef3";
          ink(
            at(f),
            edge ? (main ? "#ba925dde" : "#a4998177") : color,
            Math.max(scale * (main ? 6 : 4), w) + (edge ? 1.45 : 0)
          );
        }
  ctx.restore();
}
let streets = [],
  numbers = [],
  ratio = 1;
function localLayer(d) {
  const [ox, oy] = pixel(d.origin),
    unit = scale / 100;
  const near = (flat, margin) =>
    ox + unit * flat[0] >= -margin &&
    ox + unit * flat[0] <= width + margin &&
    oy - unit * flat[1] >= -margin &&
    oy - unit * flat[1] <= height + margin;
  const selectedDoor =
    selected?.door ||
    (state.mode === "nela"
      ? N.sites[N.days[state.step].site].door
      : state.mode === "halvi"
        ? state.step === 3
          ? "D-0271-08137"
          : "D-0739-16230"
        : null);
  function trace(flat, dx = 0, dy = 0) {
    ctx.beginPath();
    for (let i = 0; i < flat.length; i += 2)
      ctx.lineTo(ox + unit * flat[i] + dx, oy - unit * flat[i + 1] + dy);
  }
  ctx.save();
  const names = new Map();
  for (const edge of [true, false])
    for (const [kind, name, line] of d.lines) {
      const minor = ["path", "link", "trail"].includes(kind);
      if (minor && scale < 0.4) continue;
      const weight = Math.max(minor ? 1 : 1.6, scale * (minor ? 1.5 : kind === "road" ? 5.9 : 4.1));
      ctx.strokeStyle = edge
        ? night
          ? "#594d3d88"
          : "#c3b9a2"
        : night
          ? minor
            ? "#c5b07f"
            : "#b3aea2"
          : minor
            ? "#fcf5dd"
            : "#fffef8";
      ctx.lineWidth = weight + (edge ? 1.5 : 0);
      trace(line);
      ctx.stroke();
      if (edge || !name || scale < 0.55 || minor) continue;
      for (let i = 2; i < line.length; i += 2) {
        const dx = unit * (line[i] - line[i - 2]),
          dy = unit * (line[i - 1] - line[i + 1]);
        const x = ox + unit * line[i] - dx / 2,
          y = oy - unit * line[i + 1] - dy / 2;
        if (!onScreen([x, y]) || Math.hypot(dx, dy) < 32) continue;
        const score = Math.hypot(dx, dy) - Math.hypot(x - width / 2, y - height / 2) * 0.1;
        if (!names.has(name) || names.get(name).score < score)
          names.set(name, { x, y, name, angle: Math.atan2(dy, dx) + (dx < 0 ? Math.PI : 0), score });
      }
    }
  streets.push(...names.values());
  let active = -1;
  const timeByBuilding = theme === "times" ? new Map() : null;
  for (let i = 0; i < d.doors.length; i++) {
    const door = d.doors[i],
      [label, b, flat, , id, tail] = door;
    if (id === selectedDoor) active = b;
    if (timeByBuilding && d.bands[i]) timeByBuilding.set(b, d.bands[i][runsByKey[accessKey()]]);
    if (!near(flat, 70 * scale)) continue;
    const lit = id === selectedDoor;
    if (lit || scale > 1.8) {
      trace(flat);
      if (lit && selected) {
        let j = tail;
        while (j !== null) {
          const [e, n, k] = d.nodes[j];
          ctx.lineTo(ox + unit * e, oy - unit * n);
          j = k;
        }
      }
      ctx.strokeStyle = lit ? "#bf6d35" : night ? "#dfd5ba99" : "#cfbea4";
      ctx.lineWidth = lit ? 3 : Math.max(1.2, scale * 0.65);
      ctx.stroke();
    }
    const p = [ox + unit * flat[0], oy - unit * flat[1]];
    if (scale > 0.72 || (timeByBuilding && scale > 0.34)) {
      const r = clamp(5 * scale, 8, 36);
      hits.push({ x: p[0], y: p[1], w: r, h: r, kind: "pick", value: d.id + "." + i, address: true });
    }
    const number = houseNumber(label);
    if (number && scale > 2.65) numbers.push([number, p]);
  }
  for (let i = 0; i < d.buildings.length; i++) {
    const [ring, use, floors, , colour, form] = d.buildings[i];
    if (!near(ring, 100 * scale)) continue;
    const shadow = Math.min(18, scale * (0.95 + floors * 0.58));
    if (shadow > 0.38) {
      trace(ring, shadow * 0.74, shadow);
      ctx.fillStyle = night ? "#0d251b80" : "#5f574133";
      ctx.fill();
    }
    trace(ring);
    ctx.closePath();
    const lit = active === i;
    ctx.fillStyle = timeByBuilding
      ? bandColors[timeByBuilding.get(i)] || "#e0dfd7"
      : lit
        ? "#e4914c"
        : night
          ? colour
          : use === "housing"
            ? state.base === "terrain"
              ? "#dbc5ab"
              : "#e6d2b8"
            : use === "market"
              ? "#e7aa65"
              : use === "service"
                ? "#98c4bd"
                : "#d6b7a3";
    ctx.fill();
    if (scale > 0.64 || lit) {
      ctx.lineWidth = lit ? 2.5 : 0.85;
      ctx.strokeStyle = lit ? "#883c12" : night ? "#3f504e" : "#a79582";
      ctx.stroke();
    }
    if (scale > 1.1 && form !== "flat" && ring.length >= 8) {
      ctx.save();
      ctx.clip();
      const cx = ox + (unit * (ring[0] + ring[4])) / 2,
        cy = oy - (unit * (ring[1] + ring[5])) / 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      for (let j = 2; j <= 6; j += 2) ctx.lineTo(ox + unit * ring[j], oy - unit * ring[j + 1]);
      ctx.fillStyle = night ? "#142a3b38" : "#61433124";
      ctx.fill();
      ctx.restore();
    }
  }
  ctx.restore();
}
function reserve(x, y, w, h, always = false) {
  if (
    !always &&
    reservations.some((a) => Math.abs(a.x - x) < (a.w + w) / 2 + 4 && Math.abs(a.y - y) < (a.h + h) / 2 + 4)
  )
    return false;
  reservations.push({ x, y, w, h });
  return true;
}
function label(name, x, y, size, weight, fill, halo = night ? "#173442" : "#fffef4", family = "Arial") {
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = weight + " " + size + "px " + family;
  ctx.lineWidth = size < 12 ? 2.7 : 3.9;
  ctx.strokeStyle = halo;
  ctx.strokeText(name, x, y);
  ctx.fillStyle = fill;
  ctx.fillText(name, x, y);
}
function pin(point, title, sub, iconName, color, kind, value, prefer = 1, force = true) {
  const [x, y] = pixel(point);
  if (!onScreen([x, y], -9)) return;
  const r = small ? 15 : 19;
  ctx.save();
  ctx.font = "600 " + (small ? 12 : 14) + "px Arial";
  const tw = title ? Math.max(ctx.measureText(title).width, ctx.measureText(sub).width * 0.87) + 26 : 0;
  let dir = prefer,
    h = sub ? (small ? 43 : 48) : 31;
  if (dir === 1 && x + tw + r + 10 > width - 4) dir = -1;
  const leftEdge = small ? 0 : $("#panel").getBoundingClientRect().right;
  if (dir === -1 && x - tw - r - 10 < leftEdge && x + tw + r < width) dir = 1;
  const tx = x + dir * (r + 6 + tw / 2),
    ty = clamp(y, small ? 71 : 30, height - (small ? $("#panel").offsetHeight + 28 : 34));
  const ok = title && Math.abs(ty - y) < 40 && reserve(tx, ty, tw, h, force);
  if (!reserve(x, y, r * 2, r * 2, force) && !ok) {
    ctx.restore();
    return;
  }
  ctx.shadowColor = "#112e3840";
  ctx.shadowBlur = 8;
  ctx.shadowOffsetY = 3;
  if (ok) {
    ctx.beginPath();
    ctx.roundRect(tx - tw / 2, ty - h / 2, tw, h, 10);
    ctx.fillStyle = "#fffffc";
    ctx.fill();
    hits.push({ x: tx, y: ty, w: tw / 2, h: h / 2, kind, value });
  }
  circle(x, y, r + 3, "white");
  ctx.shadowColor = "transparent";
  circle(x, y, r, color);
  if (ok) {
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#163543";
    ctx.fillText(title, tx, ty - (sub ? 8 : 0));
    if (sub) {
      ctx.font = (small ? "10.5" : "12") + "px Arial";
      ctx.fillStyle = "#49636b";
      ctx.fillText(sub, tx, ty + 9);
    }
  }
  ctx.translate(x, y);
  const factor = small ? 0.74 : 0.93;
  ctx.scale(factor, factor);
  ctx.translate(-12, -12);
  ctx.lineWidth = 2;
  ctx.strokeStyle = "#fff";
  ctx.stroke(new Path2D(shapes[iconName] || shapes.pin));
  hits.push({ x, y, w: r + 4, h: r + 4, kind, value });
  if (title)
    markers.push(
      '<button aria-label="' +
        esc(title + " " + sub) +
        '" data-' +
        kind +
        '="' +
        esc(value) +
        '" style="left:' +
        Math.round(x - 19) +
        "px;top:" +
        Math.round(y - 19) +
        'px"></button>'
    );
  ctx.restore();
}
function journey() {
  const a = H.anchors,
    t = H[state.weather],
    returning = state.step === 4;
  const legs = returning ? t.home : t.out;
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  for (const outer of [true, false])
    for (const leg of legs) {
      const boat = leg.kind === "ferry";
      ink(
        leg.route,
        outer ? "#ffffffed" : boat ? "#146bb4" : "#c87423",
        outer ? 8 : 4.9,
        boat && !outer ? [10, 8] : []
      );
    }
  ctx.restore();
  const big = scale > 0.06,
    street = scale > 0.4;
  const day = returning && t.nights ? "Wed " : "Tue ";
  if (big || state.step === 2) {
    for (const leg of legs.slice(1)) circle(...pixel(leg.xy[0]), 4, "#fff", "#bb6a22", 2);
    pin(
      a.jetty,
      "Pyr jetty",
      day + (returning ? legs[2].land + " arrival" : legs[2].depart + " · FR-02"),
      "ferry",
      "#116da9",
      "step",
      2,
      1
    );
  }
  if (street || state.step === 3)
    pin(
      a.port,
      "Carrowen pier",
      returning ? day + legs[2].cutoff + " check-in" : t.cutoff + " check-in",
      "ferry",
      "#116da9",
      "step",
      3,
      1
    );
  pin(
    a.home,
    big ? "Halvi’s home" : "Pyr Village",
    returning ? (t.nights ? "Wed " : "Tue ") + t.returnAt : "Home · " + t.out[0].start,
    "home",
    "#087162",
    "step",
    1,
    -1
  );
  pin(
    a.bank,
    big ? "National Bank" : "Carrowen Harbour",
    returning ? day + legs[0].start + " return" : big ? t.arrival + " arrival" : "Bank · " + t.arrival,
    "bank",
    "#12445d",
    "step",
    3,
    -1
  );
  const route = legs[2];
  let total = 0;
  for (let i = 1; i < route.xy.length; i++) {
    const [x, y] = route.xy[i - 1],
      [u, v] = route.xy[i],
      length = Math.hypot(x - u, y - v);
    if (total + length >= route.metres / 2) {
      const f = (route.metres / 2 - total) / length;
      pin(
        [x + f * (u - x), y + f * (v - y)],
        small ? "FR-02" : "Ferry FR-02",
        (route.metres / 1000).toFixed(1) + " km",
        "ferry",
        "#176caf",
        "step",
        2,
        1
      );
      break;
    }
    total += length;
  }
}
function storyPins() {
  const view = buildingVisit || selected;
  if (view?.detail?.showPath && (villageMode(state.mode) || state.layer === "places"))
    return approachPins(view);

  if (villageMode(state.mode)) return villagePins();
  if (state.mode === "navaro") return cityPins();
  if (state.mode === "halvi") journey();
  else if (state.mode === "nela") {
    const chapter = [
      ["HH-0000001", 0, "Home", "home"],
      ["HC-001", 1, "Health centre", "heart"],
      ["HF-002", 2, "District hospital", "hospital"],
      ["PS-002", 4, "Civil registration", "file"],
      ["SW-001", 5, "Social welfare", "people"],
    ];
    const active = N.days[state.step].site;
    for (const [id, index, title, key] of chapter.sort((a, b) => (b[0] === active) - (a[0] === active))) {
      const s = N.sites[id],
        current = id === active;
      const detailed = current || (!small && scale > 0.36);
      pin(
        s.xy,
        detailed ? title : "",
        current ? dayLabel(N.days[state.step].date) : "",
        key,
        current ? "#b65c24" : "#176e68",
        "step",
        current ? state.step : index,
        id === "HC-001" ? -1 : 1,
        current
      );
    }
  }
  if (selected && !selected.level && state.view !== "streets")
    pin(
      selected.xy,
      selected.name.length > 26 ? selected.name.slice(0, 24) + "…" : selected.name,
      selected.sites
        ? places.get(selected.place).name
        : selected.source === "scenario"
          ? serviceStatus(selected) + (selected.door ? "" : " · proxy")
          : selected.door
            ? "Entrance"
            : selected.residents
              ? "Settlement"
              : "Service point",
      "pin",
      "#b15c26",
      "pick",
      selected.id
    );
}
function labels() {
  const region = cityRegion();
  const active = state.mode === "explore";
  const tint = night ? "#fffbe6" : "#223f42";
  if (active && theme !== "base") layerLabels();
  if (theme === "base" || theme === "times")
    for (const p of bySize) {
      const [x, y] = pixel(p.xy);
      if (
        !onScreen([x, y]) ||
        p === selected ||
        (state.mode === "pyr" && bundle.villages.pyr.island.places.includes(p.id)) ||
        (villageMode(state.mode) && p.id === bundle.villages[state.mode].id) ||
        (region && p[region.level + "Id"] !== region.id) ||
        (state.mode === "navaro" && p === navaro && (region || scale >= 0.013)) ||
        (state.mode === "halvi" && ["ST-0739", "ST-0271"].includes(p.id))
      )
        continue;
      if (!region && scale < 0.008 && p.residents < 1500) continue;
      if (scale > 0.46) continue;
      const city = p.residents >= 13000,
        major = p.residents >= 4500;
      const size = city ? (scale > 0.025 ? 18 : 15) : major ? 13 : scale > 0.04 ? 12 : 11;
      const r = city ? 4 : major ? 3.2 : 2.4;
      const w = p.name.length * size * 0.57;
      const above = y - (r + 9);
      if (!reserve(x, above, w + (scale < 0.03 ? 20 : 5), size + 9)) continue;
      circle(x, y, r, night ? "#fbe09b" : "#47665e", "#fbfcf1", 1.5);
      label(p.name, x, above, size, city ? 700 : major ? 600 : 500, tint);
      hits.push({ x, y: above + 6, w: w / 2 + 6, h: 16, kind: "pick", value: p.id });
    }
  for (const { x, y, name, angle } of streets) {
    const [w, h] = labelExtent(name.length * 6.3 + 6, 19, angle);
    if (!reserve(x, y, w, h)) continue;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    label(name, 0, 0, 11.5, 500, night ? "white" : "#526065", night ? "#323626" : "#fffff9");
    ctx.restore();
  }
  for (const [str, [x, y]] of numbers)
    if (reserve(x, y, str.length * 6, 12)) label(str, x, y, 10, 500, night ? "#fff" : "#6c685b");
}
function draw() {
  frame = 0;
  if (resizing) return;
  width = canvas.clientWidth;
  height = canvas.clientHeight;
  small = narrow();
  night = state.base === "aerial";
  ratio = Math.min(2, devicePixelRatio);
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  scale = 2 ** map.getZoom();
  const nw = map.containerPointToLatLng([0, 0]);
  east = nw.lng;
  north = nw.lat;
  box = [east, north - height / scale, east + width / scale, north];
  [offsetX, offsetY] = pixel([originX, originY]);
  reservations = [];
  hits = [];
  markers = [];
  blockTargets = [];
  streets = [];
  numbers = [];
  syncTheme();
  geography();
  syncStreetControls();
  const showing = new Set();
  const showCity = cityContext() && scale >= 0.013;
  const village = villageMode(state.mode) && scale >= 0.012 && bundle.villages[state.mode].id;
  const islandPlaces =
    village && state.mode === "pyr" && state.step === 0 ? bundle.villages.pyr.island.places : [];
  if (scale > streetScale || showCity || village)
    for (const p of atlas.places)
      if (
        visible(p.bounds) &&
        (scale > streetScale || (showCity && p === navaro) || p.id === village || islandPlaces.includes(p.id))
      ) {
        showing.add(p.id);
        if (localCache.has(p.id)) {
          const d = localCache.get(p.id);
          if (p === navaro && showCity) compareBlocks(d);
          else if (
            p.id === village ||
            (state.mode === "explore" && state.layer === "places" && p !== navaro && scale > 0.2)
          )
            cityBlocks(d);
          else localLayer(d);
        } else if (!pending.has(p.id))
          details(p.id).catch((error) => toast("Street data failed. " + error.message));
      }
  if (localCache.size > 12)
    for (const key of localCache.keys()) if (!showing.has(key)) localCache.delete(key);
  if (theme === "times") {
    // The local streets share many G2 segments. Their opaque line fill must
    // sit behind the regional travel bands, even at building scale.
    ctx.save();
    ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
    networkPaint();
    ctx.restore();
  }
  storyPins();
  villageHeights();
  labels();
  const markerHTML = markers.join("");
  if ($("#markers").innerHTML !== markerHTML) $("#markers").innerHTML = markerHTML;
  const length =
    [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000]
      .filter((n) => n * scale < (small ? 84 : 120))
      .at(-1) || 1;
  $("#scale").style.width = Math.max(26, length * scale) + "px";
  $("#scale").textContent = length >= 1000 ? length / 1000 + " km" : length + " m";
  $("#caption").textContent = villageMode(state.mode)
    ? villageCaption()
    : state.mode === "navaro"
      ? cityCaption()
      : night
        ? "Synthetic aerial · G2"
        : state.base === "terrain"
          ? "Modelled relief · 100 m · G2"
          : small
            ? "G2 / P2 · Fictional"
            : "Solmara Atlas · G2 / P2" + (state.mode === "halvi" ? " · K1 journey" : "") + " · Fictional";
  document.body.dataset.detail = String(showing.size > 0 && [...showing].every((id) => localCache.has(id)));
  document.body.dataset.ready = String(!showing.size || document.body.dataset.detail === "true");
}
function hit(point) {
  return bestHit(hits, point) || blockHit(point) || areaHit(point);
}
