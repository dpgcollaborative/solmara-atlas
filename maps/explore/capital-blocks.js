// Cache geometry by the lifetime of the loaded settlement tile. Ranges,
// bins and eaves use metres so zooming does not build another city model.
const cityGeometry = new WeakMap();
let blockTargets = [];
function cityCaption() {
  if (cityRegion())
    return (
      (small ? "Navaro " : night ? "Illustrated aerial · Navaro " : "Navaro ") +
      state.extent +
      " · G2 / P2 · Fictional"
    );
  if (state.step !== 3 && state.step !== 5) {
    const layer =
      state.layout === "register" ? "Register" : state.layout === "compare" ? "Street design" : "Proposal";
    return (night && !small ? "Illustrated aerial · " : "Navaro · ") + layer + " · Fictional";
  }
  return mapOnly ? "Navaro · Street design · Fictional" : scenarioCaption();
}
function cacheCity(d) {
  const roads = new Map(),
    greens = parkPaths(d),
    smallRoofs = capital.areas.map(() => new Path2D());
  const cells = new Map();
  const doors = entrancesByBuilding(d.doors);
  for (const [kind, , flat] of d.lines) {
    const type =
      d.fabric.village || d.fabric.style || ["road", "lane", "infill", "passage"].includes(kind)
        ? kind
        : "path";
    if (!roads.has(type)) roads.set(type, new Path2D());
    roads.get(type).addPath(path(cityMetres(d, flat)));
  }
  for (const [i, [ring]] of d.buildings.entries()) {
    const points = cityMetres(d, ring);
    const [l, b, r, t] = boundsOf(points);
    const x = (l + r) / 2,
      y = (b + t) / 2;
    const k = Math.floor(x / 220) + "," + Math.floor(y / 220);
    if (!cells.has(k)) cells.set(k, []);
    const z = d.fabric.profiles[i][0];
    const door = doors.get(i)?.v,
      doorIndex = doors.get(i)?.index;
    cells.get(k).push({ i, x, y, door, doorIndex, other: doors.get(i)?.other });
    if (z < 0) continue;
    const p = smallRoofs[z];
    p.moveTo(points[0][0] - originX, originY - points[0][1]);
    for (let j = 1; j < points.length; j++) p.lineTo(points[j][0] - originX, originY - points[j][1]);
    p.closePath();
  }
  // At district scale the small groups of fruit trees read as orchard
  // cover. Closer in, the ordinary canopy renderer draws each crown.
  const orchards = new Path2D();
  if (d.fabric.landscaped && d.fabric.edge) {
    for (const [x, y, radius] of d.fabric.edge.trees) {
      const px = d.origin[0] + x / 100 - originX,
        py = originY - d.origin[1] - y / 100,
        r = radius / 66;
      orchards.moveTo(px + r, py);
      orchards.arc(px, py, r, 0, Math.PI * 2);
    }
  }
  const geo = { roads, greens, smallRoofs, cells, orchards };
  if (d.fabric.design) {
    geo.lawns = urbanPatches(d, d.fabric.design.lawns);
    geo.courts = urbanPatches(d, d.fabric.design.courts);
  }
  cityGeometry.set(d, geo);
  return geo;
}
function cityGround(d, geo, distant) {
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  if (d.fabric.fields) drawFields(d, geo);
  if (d.fabric.quay) drawQuay(d, geo);
  drawParks(geo.greens);
  if (distant) paint(geo.orchards, night ? "#558f5585" : "#57936085");
  const proposal = !!d.fabric.design;
  const village = d.fabric.village;
  const tracks = village && !d.fabric.style;
  if (tracks) {
    villageGardens(d, geo);
    villageTracks(geo.roads);
  }
  if (d.fabric.style) localStreets(d, geo.roads);
  const roadTypes =
    tracks || d.fabric.style
      ? []
      : scale < 0.21
        ? ["infill", "lane", "road"]
        : ["trail", "link", "jetty", "path", "passage", "infill", "lane", "road"];
  for (const layer of ["edge", "paving", "centre"]) {
    for (const kind of roadTypes) {
      const road = geo.roads.get(kind);
      if (!road) continue;
      const arterial = kind === "road",
        minor = ["path", "passage", "trail", "link", "jetty"].includes(kind);
      const w = arterial
        ? 7.2
        : kind === "trail"
          ? 2.45
          : minor
            ? 1.6
            : kind === "infill"
              ? 5.25
              : proposal
                ? 4.65
                : 4.2;
      ctx.globalAlpha = arterial ? 1 : clamp(scale * 2.25 + 0.32, 0.44, 1);
      if (layer === "edge") {
        if (scale < 0.15 && !arterial) continue;
        ink(
          road,
          night ? "#554e3e" : proposal ? (minor ? "#b9a98b" : "#aaa284") : "#beb89f",
          Math.max(arterial ? 2.75 : 1, scale * (w + (minor ? 0.4 : 1.75))) + 0.9
        );
      } else if (layer === "paving") {
        const c = night
          ? arterial
            ? "#bba991"
            : "#b9b29e"
          : arterial
            ? "#ffdea2"
            : minor
              ? proposal
                ? "#fff3d4"
                : "#f7ecce"
              : "#fffef7";
        if (scale > 1 && !minor)
          ink(road, night ? "#dac8a8" : proposal ? "#eae1ca" : "#fbf5df", scale * (w + 1.55));
        if (proposal && !minor && scale > 2.65) ink(road, night ? "#95866f" : "#c3b9a4", scale * (w + 0.25));
        ink(road, c, Math.max(arterial ? 1.55 : distant ? 0.52 : 1, scale * w));
      } else if (arterial && scale > 1.3)
        ink(road, night ? "#f2dfbe" : "#e7af69", Math.max(0.8, 0.13 * scale), [2.2 * scale, 2.4 * scale]);
    }
  }
  ctx.globalAlpha = 1;
  if (d.fabric.quay) quayEdge(d);
  if (d.fabric.life) drawStreetLife(d);
  if (distant) {
    for (const [i, p] of geo.smallRoofs.entries()) {
      const tone = cityRegion() ? "#18726b" : neighbourhoods[i][2];
      if (state.mode === "navaro" && !cityClose()) {
        ink(p, tone + "48", clamp(scale * 7, 0.38, 1.3));
        paint(p, tone);
      } else paint(p, night ? "#d6c1a8" : "#966f55");
    }
  }
  ctx.restore();
  if (scale < 0.38) return;
  // Only one legible street label per name, biased toward the visible centre.
  const [left, top, right, bottom] = range();
  const names = new Map();
  const [ox, oy] = pixel(d.origin),
    u = scale / 100;
  for (const [kind, name, line] of d.lines) {
    if (
      !name ||
      (kind === "jetty" && state.view === "landing") ||
      (!village && !d.fabric.style && !["road", "lane"].includes(kind))
    )
      continue;
    for (let j = 2; j < line.length; j += 2) {
      const dx = u * (line[j] - line[j - 2]),
        dy = u * (line[j - 1] - line[j + 1]);
      const len = Math.hypot(dx, dy);
      if (len < Math.max(51, 5.6 * name.length)) continue;
      const x = ox + u * line[j] - dx / 2,
        y = oy - u * line[j + 1] - dy / 2;
      if (x < left - 10 || x > right + 16 || y < top - 22 || y > bottom + 32) continue;
      const score =
        Math.min(len, 300) - Math.hypot(x - (left + right) * 0.5, y - (top + bottom) * 0.5) * 0.24;
      if (!names.has(name) || names.get(name).score < score)
        names.set(name, { x, y, name, angle: Math.atan2(dy, dx) + (dx < 0 ? Math.PI : 0), score });
    }
  }
  streets.push(...names.values());
}

function visibleBlocks(geo) {
  const [l, b, r, t] = box;
  const list = [];
  for (let i = Math.floor((l - 55) / 220); i <= Math.floor((r + 55) / 220); i++)
    for (let j = Math.floor((b - 55) / 220); j <= Math.floor((t + 55) / 220); j++) {
      const cell = geo.cells.get(i + "," + j);
      if (cell)
        for (const entry of cell)
          if (entry.x >= l - 55 && entry.x <= r + 55 && entry.y >= b - 55 && entry.y <= t + 55)
            list.push(entry);
    }
  return list.sort((a, b) => b.y - a.y + 0.2 * (a.x - b.x));
}
function blockHit(point) {
  if (!blockTargets.length) return;
  ctx.save();
  ctx.resetTransform();
  try {
    for (let i = blockTargets.length - 1; i >= 0; i--) {
      const { x, y, w, h, body, door, layout } = blockTargets[i];
      if (streetSplit !== null && point.x < streetSplit !== (layout === "register")) continue;
      if (Math.abs(x - point.x) > w || Math.abs(y - point.y) > h) continue;
      if (ctx.isPointInPath(body, point.x, point.y))
        return blockTargets[i].address
          ? { kind: "pick", value: blockTargets[i].address, block: blockTargets[i] }
          : { kind: "door", value: door, block: blockTargets[i] };
    }
  } finally {
    ctx.restore();
  }
}
function polygon(points) {
  const p = new Path2D();
  for (const [x, y] of points) p.lineTo(x, y);
  p.closePath();
  return p;
}

function cityBlocks(d) {
  const geo = cityGeometry.get(d) || cacheCity(d);
  const village = d.fabric.village;
  const distant = scale < (village ? 0.23 : 0.29);
  const list = distant ? [] : visibleBlocks(geo);
  if (geo.lawns && scale > 0.38) {
    ctx.save();
    ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
    paint(geo.lawns, night ? "#508855b8" : "#b3cf95");
    urbanGardens(d, geo);
    urbanCourts(d, geo);
    ctx.restore();
  }
  if (!distant && scale > (village ? 0.53 : 0.81)) cityParcels(d, geo, list);
  cityGround(d, geo, distant);
  if (distant) return;
  const active = state.mode === "navaro" || village === state.mode;
  const explore = state.mode === "explore";
  const lift =
    (active || explore) && state.buildings === "raised"
      ? clamp((scale - 0.53) * 0.94, 0, 1) * 2.34 * scale
      : 0;
  const selectedDoor = explore ? selected?.door : buildingVisit?.door || (village && state.pick);
  const keyDoors =
    !active || selectedDoor
      ? new Set()
      : village
        ? villageDoors(village, bundle.villages[village], state.step)
        : new Set(cityChapter[state.step].stops.map((k) => capital.anchors[k].id));
  const [ox, oy] = pixel(d.origin),
    unit = scale / 100;
  const pt = (x, y) => [ox + x * unit, oy - y * unit];
  const stroke = (p, c, w) => {
    ctx.lineWidth = w;
    ctx.strokeStyle = c;
    ctx.stroke(p);
  };
  const targets = [];
  ctx.save();
  for (const block of list) {
    const { i, x, y, other } = block;
    const doorIndex = other !== undefined && d.doors[other][4] === selectedDoor ? other : block.doorIndex;
    const door = d.doors[doorIndex];
    const [ring, use, floors, material, colour, form] = d.buildings[i];
    const points = cityPairs(ring).map(([x, y]) => pt(x, y));
    const base = polygon(points);
    const lit = door && (keyDoors.has(door[4]) || door[4] === selectedDoor);
    const profile = d.fabric.profiles[i];
    // Shadows and access paths belong on the ground, behind every wall.
    if (scale > 0.73) buildingShadow(points, floors, lift);
    if (door && d.fabric.style) {
      for (const entry of other === undefined ? [doorIndex] : [block.doorIndex, other]) {
        const match = d.doors[entry][4];
        const active = keyDoors.has(match) || match === selectedDoor;
        if (!active && scale < 1.04) continue;
        const flat = active ? mappedApproach(d, entry) : d.doors[entry][2];
        const p = new Path2D();
        for (let j = 0; j < flat.length; j += 2) p.lineTo(...pt(flat[j], flat[j + 1]));
        const w = active ? clamp(0.65 * scale, 3.8, 7.2) : Math.max(1.08, scale * 0.93);
        stroke(p, active ? "#fff6da" : night ? "#65553e" : "#97836494", w + (active ? 3 : scale * 0.26));
        stroke(p, active ? "#ae4f21" : night ? "#ddc69b" : "#fff2d6", w);
        if (active) circle(...pt(flat.at(-2), flat.at(-1)), w * 0.85, "#ae4f21", "#fff7dc", 1.65);
      }
    } else if (door && (lit || scale > (village ? 0.8 : 1.04))) {
      const flat = door[2];
      const p = new Path2D();
      for (let j = 0; j < flat.length; j += 2) p.lineTo(...pt(flat[j], flat[j + 1]));
      if (door[4] === selectedDoor) {
        const more = d.fabric.design?.paths[doorIndex];
        if (more) for (let k = 0; k < more.length; k += 2) p.lineTo(...pt(more[k] / 100, more[k + 1] / 100));
        let j = door[5];
        while (j !== null) {
          const [e, n, k] = d.nodes[j];
          p.lineTo(...pt(e, n));
          j = k;
        }
      }
      if (village && !lit) stroke(p, night ? "#70573f" : "#b39b74", Math.max(1.7, scale * 1.14));
      stroke(
        p,
        lit ? "#af5726" : night ? "#e0cba5" : village ? "#fff2cc" : "#bcad93",
        lit ? 3.5 : Math.max(1.3, scale * 0.73)
      );
    }
    const [sx, sy] = pixel([x, y]);
    const item = {
      points,
      base,
      i,
      sx,
      sy,
      door,
      doorIndex,
      lit,
      profile,
      use,
      floors,
      colour,
      form,
      material,
    };
    item.localRoof = !!d.fabric.style;
    if (village || d.fabric.plan || d.fabric.style) {
      item.village = village;
      item.district = d.fabric.style
        ? localPaint(d.fabric.style)
        : village
          ? village === "pyr"
            ? "port"
            : "hills"
          : cityCharacters[+d.fabric.plan.characters[doorIndex]];
      item.materials = urbanMaterials(item);
      if (door && lift >= 2.9) item.entry = urbanEntrance(ring, door[2]);
    }
    targets.push(item);
  }
  if (d.fabric.style) localCanopy(d, geo);
  else if (village) villageCanopy(d);
  else cityCanopy(d);
  if (!mapOnly && active && state.step === 5) cityShelter();
  for (const item of targets) {
    const { points, base, sx, sy, door, doorIndex, lit, profile, use, floors, colour } = item;
    const up = [-0.2 * lift * floors, -lift * floors];
    const body = new Path2D();
    const roof = lift ? polygon(points.map(([x, y]) => [x + up[0], y + up[1]])) : base;
    if (lift > 0.18) {
      for (const [a, b] of facingWalls(points, up)) cityWall(body, a, b, up, lift, item);
    }
    const tone = lit
      ? "#df864b"
      : night
        ? colour
        : use === "service"
          ? "#80b7b2"
          : use === "mixed"
            ? "#d89d74"
            : use === "office"
              ? "#d39869"
              : scale > 1.35
                ? colour
                : "#d9c0a3";
    paint(roof, item.materials && (village || d.fabric.style || scale > 1.3) ? item.materials.roof : tone);
    if (scale > 0.57 || lit)
      stroke(
        roof,
        lit ? "#993c13" : night ? "#535844" : "#826d5890",
        lit ? 2.1 : Math.min(1.5, 0.65 + scale * 0.085)
      );
    if (scale > (village ? 0.65 : 1.2)) cityRoof(item, roof, up);
    if (item.localRoof) rooftopDetails(d, item, roof, up);
    if (d.fabric.quay) quayRoof(d, item, roof, up);
    if (!door) continue;
    if ((active || explore) && (village || scale > 0.45)) {
      body.addPath(roof);
      const extents = boundsOf(points);
      blockTargets.push({
        x: sx,
        y: sy,
        w: (extents[2] - extents[0]) / 2 + Math.abs(up[0]) + 2,
        h: (extents[3] - extents[1]) / 2 + Math.abs(up[1]) + 2,
        body,
        door: door[4],
        address: explore ? d.id + "." + doorIndex : null,
        label: /^\d+ m /.test(door[0]) ? profile[1][0].toUpperCase() + profile[1].slice(1) : door[0],
        layout: d.fabric.design ? "proposed" : "register",
        floors,
        type: profile[1],
      });
    }
    const number = houseNumber(door[0]);
    if (!d.fabric.design && !lift && number && scale > 4 && !lit)
      numbers.push([number, pt(door[2][0], door[2][1])]);
    if (!lift && selectedDoor === door[4]) stroke(base, "#a84e27", 1.3);
    if (!active && scale > 0.72) {
      const [x, y] = pt(door[2][0], door[2][1]);
      hits.push({ x, y, w: 8, h: 8, kind: "pick", value: d.id + "." + doorIndex, address: true });
    }
  }
  ctx.restore();
}
// Parallel projection keeps ground coordinates fixed. Three metres per
// storey is illustrative here, not a measured floor-to-floor height.
function cityWall(body, a, b, up, lift, item) {
  const { floors, lit, i, use, profile } = item;
  const wall = polygon([a, b, [b[0] + up[0], b[1] + up[1]], [a[0] + up[0], a[1] + up[1]]]);
  body.addPath(wall);
  const x = b[0] - a[0],
    y = b[1] - a[1],
    size = Math.hypot(x, y);
  const paintwork = ["#ead5b2", "#f2debc", "#c0cdc4", "#d7ac8e", "#ecd3bc", "#e1bb85"];
  const sun = (0.9 * x + 0.44 * y) / size;
  const tone = lit
    ? "#f5c286"
    : use === "office"
      ? "#cba985"
      : use === "service"
        ? "#b6d2c8"
        : paintwork[i % paintwork.length];
  paint(wall, item.materials?.wall || tone);
  ctx.save();
  ctx.globalAlpha = clamp(0.17 + sun * 0.21, 0.02, 0.4);
  paint(wall, "#253634");
  ctx.restore();
  if (lift < 2.9 || size < 5) return;
  // Face-local coordinates are in horizontal metres and storeys above ground.
  // The window grid follows each wall, including recessed corners.
  const length = size / scale,
    bays = Math.max(1, Math.floor(length / 2.95)),
    bay = length / bays;
  if (length < 1.6) return;
  ctx.save();
  ctx.clip(wall);
  ctx.transform(x / length, y / length, up[0] / floors, up[1] / floors, a[0], a[1]);
  if (item.materials) {
    const entry = item.entry;
    const bay = entry && item.points[entry[0]] === a && item.points[entry[1]] === b ? entry[2] : null;
    if (item.village || item.localRoof) villageWall(item, length, lift);
    urbanFacade(ctx, item, length, lift, bay);
    ctx.restore();
    return;
  }
  const glass = lit ? "#435454" : "#374b4c";
  ctx.fillStyle = "#3c423f55";
  ctx.fillRect(0, 0, length, 0.11);
  for (let level = 0; level < floors; level++) {
    const shop = level === 0 && profile[1] === "shop-house";
    const commercial = shop || use === "office";
    ctx.fillStyle = "#57433552";
    ctx.fillRect(0, level + 0.89, length, 0.1);
    ctx.fillStyle = "#fff6da9c";
    ctx.fillRect(0, level + 0.94, length, 0.055);
    for (let n = 0; n < bays; n++) {
      const origin = n * bay;
      const pos = origin + (commercial ? 0.08 : 0.24) * bay;
      const w = bay * (commercial ? 0.84 : 0.52);
      const h = shop ? 0.72 : commercial ? 0.57 : 0.44;
      const sill = level + (shop ? 0.015 : 0.27);
      ctx.fillStyle = glass;
      ctx.fillRect(pos, sill, w, h);
      if (lift < 6) continue;
      ctx.fillStyle = (n + level + i) % 6 === 1 ? "#d3a76a" : "#729293";
      ctx.fillRect(pos + 0.04, sill + 0.04, w * 0.78, h * 0.64);
      ctx.fillStyle = "#efe1c4b8";
      ctx.fillRect(pos + w * 0.5 - 0.035, sill, 0.069, h);
      ctx.fillRect(pos - 0.12, sill - 0.05, w + 0.24, 0.058);
      if (profile[2] === "veranda" && level) {
        ctx.fillStyle = "#f3dcc3";
        ctx.fillRect(origin, level + 0.21, bay, 0.05);
        ctx.fillStyle = "#3d5857";
        ctx.fillRect(origin, level + 0.51, bay, 0.04);
      }
    }
    if (shop) {
      for (let j = 0; j < length; j += 0.55) {
        ctx.fillStyle = j % 1.1 < 0.55 ? "#b94925" : "#fff0c7";
        ctx.fillRect(j, 0.61, 0.56, 0.14);
      }
    }
  }
  ctx.restore();
}
function cityRoof(item, roof, [dx, dy]) {
  const { form, points, profile, lit } = item;
  const p = points.map(([x, y]) => [x + dx, y + dy]);
  ctx.save();
  ctx.clip(roof);
  if (item.localRoof ? localRoofPlanes(form, p.length) : form !== "flat" && p.length >= 4) {
    const mid = (a, b) => a.map((v, i) => (v + b[i]) / 2);
    const m = mid(p[0], p[1]),
      n = mid(p[2], p[3]);
    paint(polygon([p[1], p[2], n, m]), "#32413e33");
    paint(polygon([p[0], m, n, p[3]]), "#fff0ce2e");
    if (form === "hip") {
      const c = mid(m, n);
      paint(polygon([p[0], p[1], mid(m, c)]), "#fff7db5e");
      paint(polygon([p[2], p[3], mid(n, c)]), "#30383637");
    }
  } else if (form === "flat" && scale > 1.8) {
    ctx.lineWidth = Math.max(1, scale * 0.54);
    ctx.strokeStyle = "#fff5daaa";
    ctx.stroke(roof);
    ctx.save();
    ctx.translate(scale * 0.36, scale * 0.37);
    ctx.strokeStyle = "#52463830";
    ctx.stroke(roof);
    ctx.restore();
  }
  if (item.materials) urbanRoof(ctx, item, p, scale);
  if (item.village && item.use === "service" && villageSolar(bundle.villages[item.village], item.door?.[4]))
    villageArray(p);
  if (scale > 3.1 && profile[2] !== "plain") {
    const [x, y] = p[0],
      [u, v] = p[1];
    const edge = Math.hypot(u - x, v - y);
    const [cx, cy] = p.reduce(([a, b], [x, y]) => [a + x / p.length, b + y / p.length], [0, 0]);
    const size = Math.min(scale, edge * 0.18);
    ctx.translate(cx, cy);
    ctx.rotate(Math.atan2(v - y, u - x));
    ctx.scale(size, size);
    if (profile[2] === "solar") {
      ctx.fillStyle = "#53493465";
      ctx.fillRect(-1.6, -0.6, 4.2, 2);
      ctx.fillStyle = "#345965";
      ctx.fillRect(-2, -1, 4, 2);
      ctx.fillStyle = "#c1d9d4";
      ctx.fillRect(-2, -0.04, 4, 0.08);
      for (const x of [-1, 0, 1]) ctx.fillRect(x - 0.04, -1, 0.08, 2);
    } else if (profile[2] === "tank") {
      circle(0.45, 0.5, 0.92, "#4d412a75");
      circle(0, 0, 0.89, "#365c59");
      circle(-0.1, -0.12, 0.73, "#5d8377", "#c4d5ac", 0.06);
      circle(-0.12, -0.16, 0.19, "#355451");
    } else if (profile[2] === "vent") {
      ctx.fillStyle = "#6a5a47";
      ctx.fillRect(-0.44, -0.34, 1, 1);
      ctx.fillStyle = lit ? "#edd4a1" : "#dacfbb";
      ctx.fillRect(-0.62, -0.54, 0.9, 0.9);
    }
  }
  ctx.restore();
}

// The same gates can share most of their approach. Store each link once,
// and only paint the bins in view. This is a path network, not more roads.
function blockPaths(d) {
  const links = new Map();
  function add(x, y, a, b) {
    const east = d.origin[0] + x / 100,
      north = d.origin[1] + y / 100;
    const k = Math.floor(east / 220) + "," + Math.floor(north / 220);
    if (!links.has(k)) links.set(k, new Path2D());
    const p = links.get(k);
    p.moveTo(east - originX, originY - north);
    p.lineTo(d.origin[0] + a / 100 - originX, originY - d.origin[1] - b / 100);
  }
  if (d.fabric.design) {
    for (const [i, path] of d.fabric.design.paths.entries()) {
      if (!path.length) continue;
      const gate = d.doors[i][2];
      let x = gate.at(-2),
        y = gate.at(-1);
      for (let j = 0; j < path.length; j += 2) {
        const a = path[j] / 100,
          b = path[j + 1] / 100;
        add(x, y, a, b);
        x = a;
        y = b;
      }
    }
    return links;
  }
  // A moved gate can leave its original route unused. Walk from the
  // active gates, keeping shared segments once and dropping orphan tails.
  const seen = new Set();
  for (const [, , flat, , , tail] of d.doors) {
    let x = flat.at(-2),
      y = flat.at(-1);
    for (let i = tail; i !== null;) {
      const [a, b, next] = d.nodes[i];
      add(x, y, a, b);
      if (seen.has(i)) break;
      seen.add(i);
      x = a;
      y = b;
      i = next;
    }
  }
  return links;
}

function cityParcels(d, geo, list) {
  const [ox, oy] = pixel(d.origin),
    u = scale / 100;
  const tone = d.fabric.style
    ? landscape(d.fabric.style).yards.map((colour) => colour + (night ? "83" : "c2"))
    : night
      ? ["#6d895e3d", "#a48b6a48", "#9eab6740", "#bdaf7940"]
      : d.fabric.design
        ? ["#d4dfb8d4", "#e6d6c1d4", "#b5cc9bae", "#e8e2cacc"]
        : ["#e1e3bd99", "#e2d3b970", "#b2cfa560", "#ebe5cbb0"];
  const outlines = new Path2D(),
    grounds = tone.map(() => new Path2D());
  for (const { i, door } of list) {
    if (!door && !d.fabric.style) continue;
    const ring = d.fabric.lots[i];
    const p = new Path2D();
    for (let j = 0; j < ring.length; j += 2) p.lineTo(ox + ring[j] * u, oy - ring[j + 1] * u);
    p.closePath();
    grounds[d.buildings[i][1] === "housing" ? (i * 47) % tone.length : 1].addPath(p);
    outlines.addPath(p);
  }
  for (let i = 0; i < tone.length; i++) paint(grounds[i], tone[i]);
  if (d.fabric.style && scale > 1.16) yardBorders(d, grounds, outlines);
  else if (scale > 1.82) {
    ctx.strokeStyle = night ? "#dbe6ca52" : "#888d6970";
    ctx.lineWidth = clamp(scale * 0.11, 0.48, 1.3);
    ctx.stroke(outlines);
  }
  if (scale < (d.fabric.village ? 0.8 : 1.04)) return;
  geo.links ??= blockPaths(d);
  ctx.save();
  ctx.setTransform(scale * ratio, 0, 0, scale * ratio, offsetX * ratio, offsetY * ratio);
  const [l, b, r, t] = box;
  for (let i = Math.floor((l - 220) / 220); i <= Math.floor((r + 220) / 220); i++)
    for (let j = Math.floor((b - 220) / 220); j <= Math.floor((t + 220) / 220); j++) {
      const p = geo.links.get(i + "," + j);
      if (!p) continue;
      if (d.fabric.style) {
        ink(p, night ? "#523f2cb2" : "#91724e87", clamp(1.34 * scale, 1.35, 22));
        ink(p, night ? "#d0b386" : "#fef1d4", clamp(1.11 * scale, 1, 18));
        continue;
      }
      if (d.fabric.design || d.fabric.village) {
        ink(p, night ? "#bca689" : "#b9a987", clamp(1.25 * scale, 1.3, 18));
        ink(p, night ? "#dac7ac" : "#fff7dd", clamp(1.03 * scale, 0.82, 15));
        continue;
      }
      ink(p, night ? "#e9d8b484" : "#b3a78a8c", clamp(0.65 * scale, 1.05, 9));
      if (scale > 2.5) ink(p, night ? "#d5c4a4b8" : "#fff7ddbd", clamp(0.51 * scale, 0.9, 7.2));
    }
  ctx.restore();
}

function cityCanopy(d) {
  const leaf = night
    ? ["#507447", "#34644b", "#609454", "#3e6e45"]
    : ["#76a866", "#55966a", "#91b861", "#628e52"];
  const [l, b, r, t] = box;
  const crowns = d.fabric.trees;
  for (let i = 0; i < crowns.length; i++) {
    const [e, n, metres] = crowns[i];
    if (e < l - 5 || n < b - 5 || e > r + 5 || n > t + 5) continue;
    const [x, y] = pixel([e, n]);
    const size = Math.max(0.65, metres * scale);
    if (size < 2.8) {
      if (d.fabric.design) {
        circle(x, y, size, leaf[i % 4]);
        continue;
      }
      ctx.fillStyle = leaf[i % 4];
      ctx.fillRect(x - size, y - size, size * 2, size * 2);
      continue;
    }
    circle(x + size * 0.54, y + size * 0.69, size * 1.03, "#29423542");
    circle(x, y, size, "#437556");
    circle(x - size * 0.13, y - size * 0.17, size * 0.93, leaf[i % 4]);
    if (size > 4.5) {
      for (let j = 0; j < 5; j++) {
        const angle = i + j * 1.256;
        const u = x + Math.sin(angle) * size * 0.48,
          v = y - Math.cos(angle) * size * 0.48;
        circle(u - size * 0.15, v - size * 0.17, size * (0.37 + (j % 3) * 0.07), leaf[i % 4]);
        circle(u - size * 0.23, v - size * 0.26, size * 0.26, "#e4f49540");
      }
    }
  }
}

function buildingShadow(points, floors, lift) {
  const distance = scale * (0.44 + floors * 0.58) + lift * 0.34 * floors;
  const dx = distance * 1.05,
    dy = distance * 0.7;
  const shadow = polygon(points.map(([x, y]) => [x + dx, y + dy]));
  // Connect the eaves to the foot of the wall even for very narrow towers.
  const sides = facingWalls(points, [dx, dy]);
  for (const [a, b] of sides) {
    shadow.addPath(polygon([a, b, [b[0] + dx, b[1] + dy], [a[0] + dx, a[1] + dy]]));
  }
  paint(shadow, night ? "#102e2687" : "#24373238");
}
