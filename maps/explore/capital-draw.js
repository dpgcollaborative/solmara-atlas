// The camera uses address bounds, not the longer country roads in the tile.
// Bounding paths are in the same east/north metres as the base map.
function cityFrame() {
  const region = cityRegion();
  if (region) {
    const [l, b, r, t] = region.bounds;
    const m = Math.max(r - l, t - b) * 0.065;
    return target([
      [l - m, b - m],
      [r + m, t + m],
    ]);
  }
  if (buildingVisit) {
    const tile = localCache.get(villageMode(state.mode) ? bundle.villages[state.mode].id : capital.id);
    const d = cityPlanEnabled(state) ? proposedCity(tile) : tile;
    const ring = d?.buildings[buildingVisit.b][0];
    const xy = ring ? cityMetres(d, ring) : [buildingVisit.xy];
    xy.push(buildingVisit.xy);
    const [l, b, r, t] = boundsOf(xy);
    return target(
      [
        [l - 7, b - 9],
        [r + 8, t + buildingVisit.floors * 2.7 + 6],
      ],
      small ? 68 : 104,
      -9.6,
      4.2
    );
  }
  if (state.block) {
    const [l, t, r, b] = range();
    const available = Math.min(r - l, (b - t) / 0.65);
    const view = streetFrame(cityStudySites[state.block], Math.max(120, available));
    return target([view.xy], view.span);
  }
  const a = capital.anchors,
    points = (...keys) => keys.map((k) => a[k].xy);
  const buffer = (xy, m, minimum) => {
    const [l, b, r, t] = boundsOf(xy);
    return target(
      [
        [l - m, b - m],
        [r + m, t + m],
      ],
      minimum
    );
  };
  switch (state.step) {
    case 1:
      return buffer(points("station", "myrtle", "office", "bank"), small ? 45 : 62, 465);
    case 2:
      return buffer(points("registry", "identity", "welfare"), small ? 42 : 70, 530);
    case 3:
      return buffer(capital.walk.xy, small ? 57 : 94, 920);
    case 4:
      return buffer(points("hospital", "university"), small ? 118 : 160, 1640);
    case 5:
      return buffer(cityPairs(capital.shelter.outline), small ? 9 : 17, small ? 95 : 138);
    case 6:
      return buffer(points("coast", "moor"), small ? 21 : 40, 250);
    case 7:
      return buffer(points("garden", "elm"), small ? 21 : 45, 240);
    default: {
      const [l, b, r, t] = capital.bounds;
      return target([
        [l - 285, b - 280],
        [r + 310, t + 240],
      ]);
    }
  }
}
function cityPairs(flat) {
  const points = [];
  for (let i = 0; i < flat.length; i += 2) points.push([flat[i], flat[i + 1]]);
  return points;
}
function cityMetres(d, flat) {
  return cityPairs(flat).map(([x, y]) => [d.origin[0] + x / 100, d.origin[1] + y / 100]);
}
function cityClose() {
  return state.mode === "navaro" && (state.step || state.block || buildingVisit);
}
function cityContext() {
  return (
    state.mode === "navaro" || (state.mode === "explore" && state.layer === "places" && selected === navaro)
  );
}

function cityRoute() {
  const walk = capital.walk;
  const route = path(walk.xy);
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  ink(route, "#13423970", 10);
  ink(route, "#fffdf5", 8);
  ink(route, "#056e69", 5);
  ctx.restore();
  // Arrows on the route show the direction even before starting playback.
  const length = walk.metres * scale;
  const spacing = Math.max(0.028, 79 / length);
  for (let f = spacing; f < 0.995; f += spacing) {
    const [x, y] = pixel(routePoint(walk.xy, f));
    if (!onScreen([x, y])) continue;
    const [u, v] = pixel(routePoint(walk.xy, Math.min(f + 6 / length, 1)));
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(Math.atan2(v - y, u - x));
    ctx.beginPath();
    ctx.moveTo(-2, -3);
    ctx.lineTo(1, 0);
    ctx.lineTo(-2, 3);
    ctx.strokeStyle = "#fffbe4";
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();
  }
  if (walkProgress > 0 && walkProgress < 1) {
    const [x, y] = pixel(routePoint(walk.xy, walkProgress));
    circle(x, y, 14, "#d2672344");
    circle(x, y, 8, "#cb541a", "#fffefa", 3);
  }
}

function cityShelter() {
  const s = capital.shelter;
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  const edge = path(cityPairs(s.outline));
  edge.closePath();
  paint(edge, "#fff8dd8a");
  ink(edge, "#8a6537", 1.6, [5, 3]);
  const { items } = shelterPhase(s, state.phase);
  if (items.length) ink(path(cityPairs(s.path)), "#f7f2de", Math.max(1.3, 1.1 * scale));
  for (const [kind, flat] of items) {
    const points = cityPairs(flat);
    const pad = path(points);
    pad.closePath();
    const tone = kind === "water" ? "#1674a9" : kind === "wash" ? "#5963a3" : "#c7662f";
    paint(pad, kind === "core" ? "#738b8e" : tone);
    ink(pad, kind === "core" ? tone : "#fffdf4", kind === "core" ? 2.4 : 1.5);
    ctx.beginPath();
    if (kind === "core" || kind === "tent" || kind === "tarp") {
      const mid = (a, b) => a.map((v, i) => (v + b[i]) / 2);
      const m = mid(points[0], points[1]),
        n = mid(points[2], points[3]);
      paint(
        path([m, points[1], points[2], n]),
        kind === "core" ? "#adbebc" : kind === "tent" ? "#f4bd6f" : "#ec8e49"
      );
      ink(path([m, n]), "#fce7bf", 1.15);
    }
  }
  ctx.restore();
}

// Collision boxes, pointer hits and keyboard targets stay on the same centre.
function cityLabel(point, text, sub, tone, kind, value, prefer = [0, 0], priority = false) {
  const [x, y] = pixel(point);
  if (!onScreen([x, y], -3)) return;
  const [left, top, right, bottom] = range();
  const tiny = small || width < 960;
  const desktop = !tiny;
  const font = tiny ? 11.5 : 14;
  ctx.save();
  ctx.font = "650 " + font + "px Arial";
  let w = Math.ceil(ctx.measureText(text).width) + (tiny ? 23 : 32);
  if (desktop && sub && villageMode(state.mode)) {
    ctx.font = "500 11.5px Arial";
    w = Math.max(w, Math.ceil(ctx.measureText(sub).width) + 32);
    ctx.font = "650 " + font + "px Arial";
  }
  const h = sub && desktop ? 47 : tiny ? 26 : 33;
  const pad = tiny ? 4 : 9;
  const l = left - (small ? 14 : 22),
    r = right + (small ? -7 : 12),
    t = top - (small ? 8 : 28),
    b = bottom + (small ? 14 : 10);
  // A label can move around its dot, but cannot cross the panel or run off screen.
  const fallback = [
    [0, -1],
    [0, 1],
    [1, 0],
    [-1, 0],
  ];
  if (!priority && (x < l || x > r + 22 || y < t - 5 || y > b + 9)) {
    ctx.restore();
    return;
  }
  const put = ([dx, dy]) => {
    const u = clamp(x + dx * (w * 0.5 + pad + 4), l + w * 0.5, r - w * 0.5);
    const v = clamp(y + dy * (h * 0.5 + pad + 4), t + h * 0.5, b - h * 0.5);
    // Do not clamp a pin's label back over its own dot on a narrow phone.
    if (kind === "door" && Math.abs(x - u) < w * 0.5 + 6 && Math.abs(y - v) < h * 0.5 + 6) return false;
    if (w > r - l || h > b - t || Math.hypot(u - x, v - y) > w / 2 + 57 || !reserve(u, v, w, h)) return false;
    const tx = u - w / 2,
      ty = v - h / 2,
      offset = Math.hypot(u - x, v - y);
    ctx.save();
    if (offset > h * 0.55) {
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(u, v);
      ctx.strokeStyle = "#fffef9";
      ctx.lineWidth = 3.5;
      ctx.stroke();
      ctx.strokeStyle = tone;
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }
    ctx.shadowColor = "#102d3540";
    ctx.shadowOffsetY = 3;
    ctx.shadowBlur = 8;
    ctx.beginPath();
    ctx.roundRect(tx, ty, w, h, h > 35 ? 11 : 8);
    ctx.fillStyle = "#fffffcf7";
    ctx.fill();
    ctx.restore();
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#15333d";
    ctx.fillText(text, tx + (tiny ? 15 : 21), v + (sub && desktop ? -7 : 0.6));
    if (sub && desktop) {
      ctx.fillStyle = "#4a646c";
      ctx.font = "500 11.5px Arial";
      ctx.fillText(sub, tx + 21, v + 9, w - 25);
    }
    circle(tx + (tiny ? 7 : 10.5), v, tiny ? 3 : 4, tone);
    hits.push({ x: u, y: v, w: w / 2, h: h / 2, kind, value });
    markers.push(
      '<button aria-label="' +
        esc(text + (sub ? " · " + sub : "")) +
        '" data-' +
        kind +
        '="' +
        esc(value) +
        '" style="left:' +
        Math.round(tx) +
        "px;top:" +
        Math.round(ty) +
        "px;width:" +
        w +
        "px;height:" +
        h +
        'px"></button>'
    );
    return true;
  };
  const ok = [prefer, ...fallback].some(put);
  if (kind === "door" || !ok) {
    if (reserve(x, y, 9, 9, priority)) {
      circle(x, y, tiny ? 4.6 : 6, tone, "#fffdf3", 2);
      hits.push({ x, y, w: 10, h: 10, kind, value });
    }
  }
  ctx.restore();
}

function cityRegion() {
  if (state.mode !== "navaro" || state.extent === "city" || state.step || buildingVisit) return null;
  return areas.get(capital.registration[state.extent].id);
}
function cityBoundary(region) {
  const edge = areaPaths.get(region.id);
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  if (region.level === "district") {
    for (const c of levels.commune)
      if (c.parent === region.id) ink(areaPaths.get(c.id), night ? "#dcebd4b0" : "#16565590", 1.3, [5, 4]);
  }
  ink(edge, "#fffdf3", 5);
  ink(edge, night ? "#00615d" : "#007566", 2.4);
  ctx.restore();
  cityLabel(navaro.xy, "Navaro city", count(navaro.residents), "#006c62", "city", 0, [0, 0], true);
}
function cityPins() {
  const region = cityRegion();
  if (region) return cityBoundary(region);
  if (scale < 0.013 || (state.block && !buildingVisit)) return;
  // A short phone can fit the full walk below the usual street scale.
  if (!cityClose() || scale < Math.min(0.163, 2 ** cityFrame()[2] * 0.76)) {
    const offsets =
      small && width < 445
        ? [
            [0.62, 0.12],
            [-0.65, -0.95],
            [0.42, -0.95],
            [-0.18, 0.54],
            [-0.38, 0.05],
          ]
        : null;
    for (const i of [0, 1, 2, 3, 4]) {
      const a = capital.areas[i];
      const [, step, tone] = neighbourhoods[i];
      cityLabel(a.xy, a.name, count(a.people), tone, "city", step, offsets?.[i] || [0, 0]);
    }
    return;
  }
  if (buildingVisit) {
    cityLabel(buildingVisit.xy, "Entrance", "", "#9d4418", "door", buildingVisit.door, [0, 1], true);
    return;
  }
  if (state.step === 3) cityRoute();
  const a = capital.anchors;
  for (const [i, key] of cityChapter[state.step].stops.entries()) {
    if (state.step === 5) continue;
    const d = a[key];
    const direction = {
      office: [-1, 0],
      myrtle: [1, 0],
      station: [-1, 0],
      bank: state.step === 3 ? [1, 0] : [-1, 0],
      identity: [0, -1],
      home: [-1, 0],
      hospital: [1, 0],
      university: [-1, 0],
      coast: [1, 0],
      moor: [1, 0],
      garden: [-1, 0],
      elm: [1, 0],
    };
    const sub =
      key === "myrtle" || key === "coast" || key === "moor"
        ? d.flats + " flats"
        : state.step === 7 && capital.claims.includes(key)
          ? "Door " + String.fromCharCode(65 + i)
          : "";
    cityLabel(
      d.xy,
      (small &&
        {
          home: "Home",
          bank: "Bank",
          hospital: "Referral hospital",
          university: "University",
          myrtle: "50 Old Myrtle Grove",
        }[key]) ||
        cityStops[key][0],
      sub,
      i === 0 ? "#a84e1d" : "#04685e",
      "door",
      d.id,
      direction[key] || [0, 1],
      i === 0
    );
  }
}
