// The same zoom levels drive geography, its hit targets, and the panel key.
const areas = new Map(atlas.regions.map((r) => [r.id, r]));
const levels = {
  district: atlas.regions.filter((r) => r.level === "district"),
  commune: atlas.regions.filter((r) => r.level === "commune"),
  settlement: bySize,
  street: bySize,
};
const areaPaths = new Map();
for (const area of atlas.regions) {
  const shape = new Path2D();
  for (const ring of area.rings) {
    shape.addPath(path(ring));
  }
  areaPaths.set(area.id, shape);
}
const blocks = new Map();
function inhabited(p) {
  if (!blocks.has(p.id)) {
    const shape = new Path2D();
    for (const [x, y, size] of p.blocks) {
      shape.rect(x - originX, originY - y - size, size, size);
    }
    blocks.set(p.id, shape);
  }
  return blocks.get(p.id);
}
const stopPoints = new Map(
  atlas.reach.stops.map((stop) => {
    const id = "stop." + stop.sites[0];
    return [
      id,
      {
        ...stop,
        id,
        name: stop.proxy ? "Settlement proxy" : "Hospital stop",
        place: sites.get(stop.sites[0]).place,
      },
    ];
  })
);
const runsByKey = { dry: 0, rain: 1, delay: 2 };
const timePaths = new Map();
function roadStrips() {
  const run = runsByKey[accessKey()];
  if (!timePaths.has(run)) {
    timePaths.set(
      run,
      atlas.reach.roads.map((road) => ({
        bounds: boundsOf(road.xy),
        pieces: travelBands(road.xy, road.times[run]).map((strip) => ({
          band: strip.band,
          path: path(strip.xy),
        })),
      }))
    );
  }
  return timePaths.get(run);
}
const directoryColors = {
  health: "#b44135",
  civil: "#654b8e",
  cash: "#006d65",
  markets: "#a84d14",
  schools: "#1b6290",
};
const directoryGroups = new Map();
function registrations(layer, level) {
  const key = layer + "/" + level;
  if (!directoryGroups.has(key)) {
    const items = atlas.sites.filter((s) => categories[layer].test(s.service));
    directoryGroups.set(key, listings(items, places, level));
  }
  return directoryGroups.get(key);
}
let currentLevel = "district",
  theme = "base",
  highlight = "",
  clusters = [];
const broad = () => currentLevel === "district" || currentLevel === "commune";
const regionalFill = () =>
  broad() &&
  ((theme === "history" && state.topic === "population") ||
    theme === "access" ||
    theme === "older" ||
    (theme === "climate" && !(state.climate === "storm" && state.metric === "crossings")));
const rateOf = (p) => (state.layer === "access" ? p[accessKey()] : p.older) / p.residents;
const percent = (n) => (100 * n).toFixed(1) + "%";
const gainFor = (level) => (level === "district" ? (small ? 0.7 : 1) : level === "commune" ? 1.2 : 1.75);
const peopleInk = "#0d666f";
function syncTheme() {
  const delta = map.getZoom() - locationFrame(true)[2];
  currentLevel = mapLevel(delta, scale);
  // A particularly large commune can fill the frame before the nominal
  // transition. Show its settlements when framed, keeping the whole area in view.
  if (
    selected?.level === "commune" &&
    currentLevel === "commune" &&
    map.getZoom() >= locationFrame()[2] - 0.05
  )
    currentLevel = "settlement";
  theme = styleFor(state, currentLevel);
  if (theme === "history" && state.topic === "population" && !broad()) currentLevel = "commune";
  document.body.dataset.level = currentLevel;
  document.body.dataset.theme = theme;
  clusters = [];
  syncKey();
}
function zoomVisible(step) {
  cancelAnimationFrame(motion);
  const [l, t, r, b] = range();
  map.setZoomAround(L.point((l + r) / 2, (t + b) / 2), map.getZoom() + step, { animate: false });
}
function focusGroup(index) {
  const members = clusters[index]?.members;
  if (!members?.length) return;
  const [x, y, z] = target(
    members.map((p) => p.xy),
    75,
    map.getZoom() + 0.85
  );
  cancelAnimationFrame(motion);
  map.setView([y, x], z, { animate: false });
}

// Clip administrative joins and the occupied grid to the cartographic coast.
// Inland water is drawn after this pass. Aggregate fills leave relief visible.
function areaPaint() {
  const capitalArea = cityRegion();
  if (capitalArea) {
    const outline = areaPaths.get(capitalArea.id);
    ctx.save();
    const outside = new Path2D(outline);
    outside.rect(east - originX, originY - north, width / scale, height / scale);
    ctx.fillStyle = night ? "#192d38a8" : "#fffef2ac";
    ctx.fill(outside, "evenodd");
    ctx.fillStyle = night ? "#00988627" : "#00a98c22";
    ctx.fill(outline, "evenodd");
    ctx.restore();
    return;
  }
  if (theme === "base") return;
  if (theme === "climate") return climatePaint();
  if (theme === "history") return historyPaint();
  ctx.save();
  if (!regionalFill()) {
    // Tone down base colours where they compete with a quantitative layer.
    ctx.globalAlpha = theme === "older" ? (night ? 0.36 : 0.61) : theme === "times" ? 0.24 : 0.12;
    ctx.fillStyle = night ? "#273639" : "#fbfaf0";
    ctx.fillRect(east - originX, originY - north, width / scale, height / scale);
  }
  if (regionalFill()) {
    for (const r of levels[currentLevel]) {
      if (!visible(r.bounds)) continue;
      ctx.globalAlpha = state.base === "terrain" ? 0.78 : 0.9;
      ctx.fillStyle = rateColor(state.layer, rateOf(r));
      ctx.fill(areaPaths.get(r.id), "evenodd");
    }
  }
  if (theme === "older" && !broad()) {
    for (const p of bySize) {
      if (!visible(p.bounds)) continue;
      ctx.globalAlpha = currentLevel === "street" ? 0.37 : highlight && highlight !== p.id ? 0.7 : 0.94;
      paint(inhabited(p), rateColor("older", rateOf(p)));
    }
  }
  if (broad() && theme !== "times") {
    ctx.globalAlpha = 1;
    for (const r of levels[currentLevel]) {
      if (!visible(r.bounds)) continue;
      const weight = currentLevel === "district" ? 1.5 : 0.95;
      ink(areaPaths.get(r.id), regionalFill() ? "#fffffbee" : night ? "#fffff2b0" : "#3f596763", weight);
    }
    if (currentLevel === "commune")
      for (const r of levels.district)
        if (visible(r.bounds)) ink(areaPaths.get(r.id), regionalFill() ? "#fffefa" : "#38435177", 2);
  }
  for (const id of [selected?.id, highlight]) {
    if (!id) continue;
    const edge = areaPaths.get(id);
    if (edge) {
      ctx.globalAlpha = 1;
      ink(edge, "#fffdf4", 4);
      ink(edge, "#143f52", 2.3);
    }
  }
  ctx.restore();
}
function networkPaint() {
  const roads = roadStrips().filter((f) => visible(f.bounds));
  const size = clamp(2 + scale * 46, small ? 1.95 : 2.55, 5.8);
  for (const edge of [true, false]) {
    for (const road of roads)
      for (const part of road.pieces) {
        ink(part.path, edge ? "#fffdf2e8" : bandColors[part.band], size + (edge ? 1.8 : 0));
      }
  }
}
function markerButton(p, x, y, title, action = "pick") {
  markers.push(
    '<button aria-label="' +
      esc(title) +
      '" data-' +
      action +
      '="' +
      esc(String(p.id)) +
      '" style="left:' +
      Math.round(x - 19) +
      "px;top:" +
      Math.round(y - 19) +
      'px"></button>'
  );
}
function areaName(p) {
  return p.level ? p.name + " " + p.level : p.name;
}
function layerLabels() {
  if (theme === "climate") return climateLabels();
  if (theme === "history") return historyLabels();
  if (theme === "directory") return serviceGroups();
  if (theme === "times") return stopLabels();
  if (currentLevel === "street") return;
  const people = theme === "people",
    district = currentLevel === "district";
  const values = levels[currentLevel]
    .filter((p) => onScreen(pixel(p.xy), 8))
    .sort((a, b) => b.residents - a.residents);
  if (people) {
    // Draw by magnitude, then label in a second pass so smaller neighbours
    // are not hidden by larger symbols.
    for (const p of [...values].sort((a, b) => b.older - a.older)) {
      const [x, y] = pixel(p.xy),
        radius = radiusFor(p.older) * gainFor(currentLevel);
      if (!radius) continue;
      circle(x, y, radius, peopleInk + "d6", "#fffffc", radius > 6 ? 1.55 : 0.75);
      if (highlight === p.id) circle(x, y, radius + 2, "transparent", "#d17d2a", 2);
      hits.push({ x, y, w: radius + 3, h: radius + 3, kind: "pick", value: p.id });
    }
  }
  for (const p of values) {
    const [x, y] = pixel(p.xy);
    if (p === selected && !p.level) continue;
    const size = district
      ? scale < 0.0019
        ? 10
        : small || scale < 0.0033
          ? 11
          : 13
      : broad()
        ? small
          ? 10.5
          : 12
        : p.residents > 8000
          ? 14
          : 11.5;
    const r = people ? radiusFor(p.older) * gainFor(currentLevel) : 0;
    const content = people ? count(p.older) : percent(rateOf(p));
    const labelY = people ? y - r - 15 : broad() ? y : y - 15;
    ctx.font = "650 " + size + "px Arial";
    const textWidth = Math.max(ctx.measureText(p.name).width, ctx.measureText(content).width);
    const pos = labelPosition(x, labelY, textWidth, size, district);
    if (!pos) continue;
    const [tx, ty, compact] = pos;
    if (Math.hypot(x - tx, labelY - ty) > 13) leader(x, labelY, tx, ty);
    if (!compact) label(p.name, tx, ty - size * 0.56, size, 650, "#183c42", "#fffef4fa");
    label(
      content,
      tx,
      ty + (compact ? 0 : size * 0.58),
      size + 0.25,
      700,
      people ? "#034d58" : "#0e3341",
      "#fffff7"
    );
    hits.push({ x: tx, y: ty, w: textWidth / 2 + 3, h: size + 4, kind: "pick", value: p.id });
    markerButton(p, tx, ty, areaName(p) + " · " + content);
  }
}
function leader(x, y, u, v) {
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(u, v);
  ctx.strokeStyle = "#fffef4";
  ctx.lineWidth = 2.8;
  ctx.stroke();
  ctx.strokeStyle = "#3b6373";
  ctx.lineWidth = 1;
  ctx.stroke();
  circle(x, y, 1.9, "#254f60", "#fffef4", 0.9);
  ctx.restore();
}
function labelPosition(x, y, w, size, district) {
  // Tiny coastal districts can borrow label space over the sea.
  const positions = [[0, 0]];
  if (district)
    positions.push(
      [-10, 0],
      [10, 0],
      [0, -10],
      [0, 10],
      [-21, 0],
      [21, 0],
      [0, -25],
      [0, 25],
      [-25, -22],
      [25, -22],
      [-25, 22],
      [25, 22]
    );
  for (const [dx, dy] of positions) {
    const u = x + dx,
      v = y + dy;
    if (u < w / 2 + 2 || u > width - w / 2 - 2 || v < size + 3 || v > height - size - 3) continue;
    if (reserve(u, v, w + 1, size * 2 + 2)) return [u, v, false];
  }
  if (district && reserve(x, y, size * 2.7, size + 2)) return [x, y, true];
}
function stopLabels() {
  const placed = [];
  const r = broad() ? (small ? 6.5 : 8.5) : 11;
  for (const p of stopPoints.values()) {
    const [u, v] = pixel(p.xy);
    if (!onScreen([u, v]) || p === selected) continue;
    let x = u,
      y = v;
    // Keep distinct travel stops clickable in a dense harbour. Only the
    // display symbol moves and its leader points back to the mapped stop.
    for (const prev of placed) {
      const dx = x - prev.x,
        dy = y - prev.y,
        d = Math.hypot(dx, dy);
      if (d < 2 * r + 7) {
        const dist = 2 * r + 8;
        x = prev.x + (d ? dx / d : 1) * dist;
        y = prev.y + (d ? dy / d : 0) * dist;
      }
    }
    placed.push({ x, y });
    if (x !== u || y !== v) leader(u, v, x, y);
    const color = p.proxy ? "#693870" : "#153c58";
    circle(x, y, r + 2, "#fffffc", color, 1.1);
    circle(x, y, r, p.proxy ? "#fffafd" : color, p.proxy ? color : "transparent", 1.3);
    ctx.fillStyle = p.proxy ? color : "#ffffff";
    ctx.fillRect(x - 1.3, y - r * 0.64, 2.6, r * 1.28);
    ctx.fillRect(x - r * 0.64, y - 1.3, r * 1.28, 2.6);
    reserve(x, y, 2 * r + 5, 2 * r + 5, true);
    hits.push({ x, y, w: r + 5, h: r + 5, kind: "pick", value: p.id });
    markerButton(p, x, y, p.name + " · " + places.get(p.place).name);
  }
}

// Preserve totals as points crowd together. A cluster of distinct positions
// zooms in, a shared position opens the directory entries at that position.
function serviceGroups() {
  const groups = registrations(state.layer, currentLevel);
  const color = directoryColors[state.layer];
  const street = currentLevel === "street";
  const spacing = small ? 29 : 34;
  for (const [id, items] of groups) {
    const p = street ? items[0] : areas.get(id) || places.get(id);
    const [x, y] = pixel(p.xy);
    if (!onScreen([x, y]) || (p === selected && !p.level)) continue;
    const near = clusters.find((g) => Math.hypot(g.x - x, g.y - y) < spacing);
    if (near) {
      near.members.push(p);
      near.total += items.length;
    } else clusters.push({ x, y, total: items.length, members: [p] });
  }
  for (const [index, g] of clusters.entries()) {
    const { x, y, total, members } = g;
    const p = members[0],
      multiple = members.length > 1;
    const combine = multiple && map.getZoom() < map.getMaxZoom() - 0.05;
    const id = combine ? index : p.id,
      kind = combine ? "expand" : "pick";
    const text = String(total);
    const r = street && total === 1 ? 7 : (small ? 11.8 : 13.9) + (text.length > 2 ? 2 : 0);
    if (multiple) circle(x, y, r + 3.4, "#fffdf9", color, 1.3);
    circle(x, y, r, color, "#fffdf9", 1.9);
    if (r > 7) {
      ctx.font = "700 " + (small ? 10.6 : 12) + "px Arial";
      ctx.fillStyle = "white";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(text, x, y + 0.5);
    }
    reserve(x, y, r * 2 + 2, r * 2 + 1, true);
    hits.push({ x, y, w: r + 4, h: r + 4, kind, value: id });
    const name = combine ? members.length + " nearby locations" : areaName(p);
    markerButton({ id }, x, y, name + " · " + total + " " + keyName(state.layer), kind);
  }
  for (const { x, y, members, total } of clusters) {
    if (members.length > 1) continue;
    const p = members[0];
    const title = street
      ? [serviceStatus(p), p.name.replace(places.get(p.place).name + " ", "")].filter(Boolean).join(" · ")
      : p.name;
    const yText = y - (street && total === 1 ? 22 : 30);
    if (reserve(x, yText, title.length * 6.6, 15))
      label(title, x, yText, small ? 11 : 12, 600, night ? "white" : "#213e44");
  }
}
function areaHit(point) {
  if (theme === "history" && state.topic !== "population") return;
  if (theme === "base" || theme === "times" || (!broad() && theme !== "older" && theme !== "climate")) return;
  const x = (point.x - offsetX) / scale,
    y = (point.y - offsetY) / scale;
  const contains = (p) => ctx.isPointInPath(p, x, y, "evenodd");
  ctx.save();
  ctx.resetTransform();
  try {
    const shore = (f) => visible(f.bounds) && contains(scale < 0.039 ? f.far : f.near);
    if (!atlas.islands.some(shore) || atlas.lakes.some(shore)) return;
    const p = levels[currentLevel].find(
      (p) => visible(p.bounds) && contains(p.level ? areaPaths.get(p.id) : inhabited(p))
    );
    if (!p || (theme === "directory" && !registrations(state.layer, currentLevel).has(p.id))) return;
    return { kind: "pick", value: p.id };
  } finally {
    ctx.restore();
  }
}
function highlightArea(id) {
  if (highlight === id) return;
  highlight = id;
  drawSoon();
}
function pointerDetail(item, point) {
  const tip = $("#mapTip");
  tip.hidden = true;
  const expanding = item?.kind === "expand";
  const p =
    item &&
    item.kind === "pick" &&
    (areas.get(item.value) || places.get(item.value) || stopPoints.get(item.value) || sites.get(item.value));
  if (!point || (!item?.block && (theme === "base" || (!p && !expanding)))) {
    highlightArea("");
    return;
  }
  let title = "",
    line = "";
  if (item.block) {
    const { label, type, floors } = item.block;
    title = label;
    line = floors + (floors === 1 ? " storey" : " storeys") + " · " + type;
  } else if (expanding) {
    const c = clusters[item.value];
    title = count(c.total) + " directory entries";
    line = "Zoom to " + c.members.length + " locations";
  } else if (p.sites) {
    title = p.name + " · " + places.get(p.place).name;
    line = p.sites.map((id) => sites.get(id).name).join(" · ");
  } else if (p.residents) {
    title = areaName(p);
    if (theme === "history") line = historyTip(p);
    else if (theme === "climate") line = climateTip(p);
    else if (theme === "directory") {
      const n = registrations(state.layer, p.level || "settlement").get(p.id)?.length || 0;
      line = count(n) + " " + keyName(state.layer).toLowerCase() + " " + (n === 1 ? "entry" : "entries");
    } else {
      line =
        percent(rateOf(p)) +
        " · " +
        count(state.layer === "older" ? p.older : p[accessKey()]) +
        " of " +
        count(p.residents) +
        (state.layer === "older" ? " aged 65+" : " within 60 min");
    }
  } else {
    title = p.name;
    line = serviceLabel(p);
  }
  highlightArea(p?.residents ? p.id : "");
  tip.innerHTML = "<b>" + esc(title) + "</b><span>" + esc(line) + "</span>";
  tip.hidden = false;
  tip.style.left = clamp(point.x + 15, 6, width - tip.offsetWidth - 8) + "px";
  tip.style.top = (point.y < tip.offsetHeight + 17 ? point.y + 18 : point.y - tip.offsetHeight - 10) + "px";
}
