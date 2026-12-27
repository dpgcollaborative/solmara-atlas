"use strict";

// Coordinates stay in UTM 44S until drawing. Projecting relative to the camera
// avoids loss of sub-metre stair detail at large northings on a canvas.
class JourneyView {
  constructor(w, h) {
    this.w = w;
    this.h = h;
  }
  fit(points) {
    let west = Infinity,
      south = Infinity,
      east = -Infinity,
      north = -Infinity;
    for (const [x, y] of points) {
      west = Math.min(west, x);
      south = Math.min(south, y);
      east = Math.max(east, x);
      north = Math.max(north, y);
    }
    const dx = Math.max(1, east - west),
      dy = Math.max(1, north - south);
    const pad = Math.min(105, this.w * 0.14);
    this.s = Math.min(17, Math.max(1, this.w - 2 * pad - 58) / dx, Math.max(1, this.h - 157) / dy);
    this.x = (west + east) / 2 + 29 / this.s;
    // Reserve a second row below the lower pin for the distance bar.
    this.y = (south + north) / 2 - 13 / this.s;
  }
  X(x) {
    return (x - this.x) * this.s + this.w / 2;
  }
  Y(y) {
    return (this.y - y) * this.s + this.h / 2;
  }
  point([x, y]) {
    return [this.X(x), this.Y(y)];
  }
  zoom(factor, x = this.w / 2, y = this.h / 2) {
    const next = Math.max(0.0001, Math.min(68, this.s * factor));
    this.x += (x - this.w / 2) * (1 / this.s - 1 / next);
    this.y -= (y - this.h / 2) * (1 / this.s - 1 / next);
    this.s = next;
  }
  scaleMetres() {
    const limit = Math.min(105, this.w * 0.26) / this.s;
    const base = 10 ** Math.floor(Math.log10(limit));
    return base * (limit >= 5 * base ? 5 : limit >= 2 * base ? 2 : 1);
  }
}

function journeyMap(canvas) {
  const g = canvas.getContext("2d");
  let data,
    view,
    cells,
    scheduled = false;
  const pointers = new Map();
  const touch = ([x, y], r) => x >= -r && x <= view.w + r && y >= -r && y <= view.h + r;
  const line = (points) => {
    g.moveTo(...points[0]);
    for (let i = 1; i < points.length; i++) g.lineTo(...points[i]);
  };
  const flat = (ring, dx = 0, dy = 0) => {
    g.moveTo(view.X(ring[0]) + dx, view.Y(ring[1]) + dy);
    for (let j = 2; j < ring.length; j += 2)
      g.lineTo(view.X(ring[j]) + dx, view.Y(ring[j + 1]) + dy);
  };
  const stroke = (color, width, dash = []) => {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.setLineDash(dash);
    g.stroke();
  };
  const fill = (color) => {
    g.fillStyle = color;
    g.fill();
  };
  const dot = (x, y, r, ink, rim, width) => {
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    fill(ink);
    if (rim) stroke(rim, width);
  };

  // Each short M2 link and roof is drawn once. Extend each cell's bounds over
  // the whole geometry so that a link entering from outside cannot disappear.
  function indexLocal(d) {
    const grid = new Map();
    const cell = (x, y) => {
      const key = Math.floor(x / 128) + "/" + Math.floor(y / 128);
      if (!grid.has(key))
        grid.set(key, {
          west: x,
          east: x,
          north: y,
          south: y,
          edges: [],
          roofs: [],
        });
      return grid.get(key);
    };
    const extend = (c, x, y) => {
      c.west = Math.min(c.west, x);
      c.east = Math.max(c.east, x);
      c.south = Math.min(c.south, y);
      c.north = Math.max(c.north, y);
    };
    for (const edge of d.edges) {
      const a = d.nodes[edge[0]],
        b = d.nodes[edge[1]];
      const c = cell(a[0], a[1]);
      extend(c, a[0], a[1]);
      extend(c, b[0], b[1]);
      c.edges.push(edge);
    }
    for (const roof of d.roofs) {
      const p = roof[2],
        c = cell(p[0], p[1]);
      for (let j = 0; j < p.length; j += 2) extend(c, p[j], p[j + 1]);
      c.roofs.push(roof);
    }
    return Array.from(grid.values());
  }

  function roof([, material, ring, form, finish]) {
    const { s } = view;
    if (s > 0.45) {
      g.beginPath();
      flat(ring, s * 0.65, s * 0.95);
      fill("#44493a3b");
    }
    g.beginPath();
    flat(ring);
    fill(finish);
    if (s > 0.38) stroke("#655e50", 0.8);
    if (s < 1 || material === "concrete" || ring.length !== 10) return;
    const p = [0, 2, 4, 6].map((i) => [view.X(ring[i]), view.Y(ring[i + 1])]);
    const distance = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
    const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    if (distance(p[0], p[1]) > distance(p[1], p[2])) p.push(p.shift());
    const first = mid(p[0], p[1]),
      last = mid(p[2], p[3]);
    const centre = mid(first, last),
      hip = form === "hip";
    const a = hip ? mid(first, centre) : first,
      b = hip ? mid(last, centre) : last;
    for (const [ix, jx, tint] of [
      [3, 0, "#fff9d753"],
      [2, 1, "#2732302e"],
    ]) {
      g.beginPath();
      line([a, b, p[ix], p[jx]]);
      fill(tint);
    }
    g.beginPath();
    line([a, b]);
    if (hip) [a, a, b, b].forEach((pt, i) => line([pt, p[i]]));
    stroke("#fff7e1c7", 1.1);
  }

  function localMap(d) {
    const { w, h, s } = view;
    const [west, south, east, north] = d.region;
    g.fillStyle = "#badbdc";
    g.fillRect(view.X(west), view.Y(north), (east - west) * s, (north - south) * s);
    g.beginPath();
    for (const ring of d.land) flat(ring);
    fill("#e8e7d5");
    for (const [image, [x, y, dx, dy]] of [
      [d.contextTile, d.context],
      [d.tile, d.relief],
    ])
      g.drawImage(image, view.X(x), view.Y(y), s * dx, s * dy);
    g.beginPath();
    for (const ring of d.water) flat(ring);
    stroke("#8dbecc", Math.max(2.5, 5 * s));

    const pad = 4 * s + 6;
    const visible = cells.filter(
      (c) =>
        view.X(c.west) <= w + pad &&
        view.X(c.east) >= -pad &&
        view.Y(c.north) <= h + pad &&
        view.Y(c.south) >= -pad,
    );
    const styles = [
      [4.2, "#b5a480", "#fff5d5"],
      [2.8, "#b5ac93", "#fff8e7"],
      [1.4, "#b29e7b", "#fbf0d6"],
      [0.9, "#bcaf8d", "#fff8e6"],
      [2.3, "#785f4a", "#efd6aa"],
      [1.35, "#297161", "#c3edcf"],
      [1.14, "#8a6040", "#e6bd84"],
    ];
    const groups = styles.map(() => []);
    const kinds = {
      "main road": 0,
      "local road": 0,
      lane: 1,
      approach: 3,
      gate: 3,
      entry: 3,
      threshold: 3,
      pinch: 3,
      bridge: 4,
      jetty: 4,
      ramp: 5,
      landing: 5,
      stairs: 6,
    };
    for (const c of visible)
      for (const edge of c.edges) {
        if (edge[12] && edge[12] !== data.phase + 1) continue;
        const i = kinds[edge[2]] ?? 2;
        if ((i === 3 && s < 0.65) || (i === 1 && s < 0.06)) continue;
        groups[i].push(edge);
      }
    groups.forEach((edges, i) => {
      if (!edges.length) return;
      const [metres, border, paper] = styles[i];
      const width = Math.max(i === 0 ? 1.75 : 0.9, metres * s);
      g.beginPath();
      for (const [a, b] of edges) {
        const p = d.nodes[a],
          q = d.nodes[b];
        g.moveTo(view.X(p[0]), view.Y(p[1]));
        g.lineTo(view.X(q[0]), view.Y(q[1]));
      }
      stroke(border, width + (s > 0.3 ? 1.45 : 0.75));
      stroke(paper, width);
      if (i === 2 && s > 2) stroke("#bca477", Math.max(0.8, s * 0.05), [s, s * 0.65]);
    });
    if (s > 0.105) for (const c of visible) for (const building of c.roofs) roof(building);

    for (const [a, b, , n, width, , tread, landing, middle = 0] of d.flights) {
      if (width == null || s < 1.5) continue;
      const [x, y] = view.point(d.nodes[a]),
        [u, v] = view.point(d.nodes[b]);
      if (!touch([x, y], Math.hypot(u - x, v - y) + width * s)) continue;
      g.save();
      g.translate(x, y);
      g.rotate(Math.atan2(v - y, u - x));
      g.beginPath();
      for (let j = 0; j < n; j++) {
        const t = (landing + j * tread + (j >= Math.floor(n / 2) ? middle : 0)) * s;
        g.moveTo(t, (-width * s) / 2);
        g.lineTo(t, (width * s) / 2);
      }
      stroke("#684126", Math.min(1.4, tread * s * 0.6));
      g.restore();
    }
  }

  function regionalMap({ land, network }) {
    const s = view.s;
    g.beginPath();
    for (const ring of land) {
      line(ring.map((pt) => view.point(pt)));
      g.closePath();
    }
    stroke("#9dced1", 13);
    stroke("#d9eddf", 6);
    fill("#e4e6ce");
    stroke("#86aaa0", 1.1);
    const places = new Set(Object.values(network.places)),
      dots = new Map();
    const links = [[], [], []];
    for (const edge of network.edges) {
      const { a, b, xy, vehicle, ferry } = edge;
      if (places.has(a)) dots.set(a, xy[0]);
      if (places.has(b)) dots.set(b, xy.at(-1));
      links[ferry ? 2 : vehicle?.some(Boolean) ? 1 : 0].push(xy);
    }
    links.forEach((group, i) => {
      if (!group.length) return;
      g.beginPath();
      for (const xy of group) line(xy.map((pt) => view.point(pt)));
      if (i === 2) stroke("#447f95", 1.6, [5, 6]);
      else if (i === 0) stroke("#a5a58a", 1.1, [2, 3]);
      else {
        const width = Math.min(4.6, 1 + s * 28);
        stroke("#b0a889", width + 1.5);
        stroke("#fff9e9", width);
      }
    });
    for (const xy of dots.values()) {
      const p = view.point(xy);
      if (touch(p, 4)) dot(...p, s < 0.007 ? 1.6 : 2.7, "#6c7867", "#fffbeb", 1);
    }
  }

  function trace(points) {
    if (points.length < 2) return;
    const color = data.blocked ? "#9f3c30" : data.unknown ? "#705689" : "#00695d";
    g.beginPath();
    line(points);
    stroke("#30483d3d", 9);
    stroke("#fffef6", 7.4);
    stroke(color, 4.6, data.blocked ? [9, 7] : data.unknown ? [11, 4, 2, 4] : []);
    if (data.blocked) return;
    // Space arrows by screen distance along the entire trace, independent of
    // how often the source sampled a straight section.
    let next = 61;
    for (let i = 1; i < points.length; i++) {
      const [x, y] = points[i - 1],
        [u, v] = points[i];
      const dx = u - x,
        dy = v - y,
        length = Math.hypot(dx, dy);
      for (; next < length; next += 96) {
        const px = x + (dx * next) / length,
          py = y + (dy * next) / length;
        if (!touch([px, py], 5)) continue;
        g.save();
        g.translate(px, py);
        g.rotate(Math.atan2(dy, dx));
        g.beginPath();
        line([
          [-3, -3.6],
          [1, 0],
          [-3, 3.6],
        ]);
        stroke(color, 5);
        stroke("#fff", 1.8);
        g.restore();
      }
      next -= length;
    }
  }

  function labels(points) {
    const { w, h } = view;
    const [a, b] = [data.start, data.end].map((p) => view.point(p.xy));
    const occupied = [a, b].map(([x, y]) => [x - 11, y - 11, x + 11, y + 11]);
    const metres = view.scaleMetres(),
      length = metres * view.s;
    const left = w - Math.max(58, length) - 85;
    occupied.push([left, h - 40, w, h]);
    g.font = "600 12px system-ui, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";

    function marker([x, y], text, top, color, ink) {
      if (!touch([x, y], 0)) return;
      const width = Math.min(w - 72, Math.ceil(g.measureText(text).width) + 20);
      const l = Math.max(7, Math.min(x - width / 2, w - 65 - width)),
        r = l + width;
      const candidates = [];
      for (const offset of [-45, 17, -78, 50, -111, 83]) {
        const t = y + (top ? offset : -offset - 28);
        if (t < 6 || t + 28 > h - 6) continue;
        if (
          occupied.some(
            ([x0, y0, x1, y1]) => l < x1 + 3 && r > x0 - 3 && t < y1 + 3 && t + 28 > y0 - 3,
          )
        )
          continue;
        const crossing = points.some(([px, py]) => px >= l && px <= r && py >= t && py <= t + 28);
        candidates.push({
          t,
          score: Math.abs(offset + 14) + (offset > 0 ? 10 : 0) + (crossing ? 48 : 0),
        });
      }
      if (!candidates.length) return;
      const { t } = candidates.sort((p, q) => p.score - q.score)[0];
      occupied.push([l, t, r, t + 28]);
      g.beginPath();
      line([
        [x, y],
        [Math.min(r - 9, Math.max(l + 9, x)), t + 14],
      ]);
      stroke("#fffdf5", 3.7);
      stroke("#4d615b", 1.4);
      g.beginPath();
      g.roundRect(l, t, width, 28, 6);
      stroke("#fffdf5", 3);
      fill(color);
      g.fillStyle = ink;
      g.fillText(text, l + width / 2, t + 14, width - 16);
    }
    const top = a[1] <= b[1],
      dark = "#123f3c",
      gold = "#ffcf65";
    marker(a, data.start.label, top, dark, "#ffffff");
    marker(b, data.end.label, !top, gold, "#3e310f");
    const together = Math.hypot(a[0] - b[0], a[1] - b[1]) < 8;
    dot(...a, together ? 10 : 7, dark, "#ffffff", 2.5);
    dot(...b, together ? 5 : 8, gold, "#ffffff", 2.5);
    dot(...b, 3, "#594219");

    g.beginPath();
    g.roundRect(left, h - 40, w - 67 - left, 32, 5);
    fill("#fffef3df");
    const cx = (left + w - 67) / 2,
      x = cx - length / 2;
    g.fillStyle = "#253f39";
    g.font = "600 11px system-ui, sans-serif";
    g.fillText(metres >= 1000 ? metres / 1000 + " km" : metres + " m", cx, h - 29);
    g.beginPath();
    line([
      [x, h - 19],
      [x, h - 15],
      [x + length, h - 15],
      [x + length, h - 19],
    ]);
    stroke("#253f39", 1.8);
  }

  function draw() {
    scheduled = false;
    if (!view) return;
    const { w, h } = view,
      dpr = Math.min(2, devicePixelRatio);
    if (canvas.width !== Math.round(w * dpr)) canvas.width = Math.round(w * dpr);
    if (canvas.height !== Math.round(h * dpr)) canvas.height = Math.round(h * dpr);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.lineJoin = g.lineCap = "round";
    g.fillStyle = data.local ? "#e6e9e0" : "#bedfe2";
    g.fillRect(0, 0, w, h);
    if (data.local) localMap(data.local);
    else regionalMap(data);
    const points = data.coords.map((p) => view.point(p));
    trace(points);
    labels(points);
  }
  function paint() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(draw);
  }
  function fit() {
    if (!data || !canvas.clientWidth || !canvas.clientHeight) return;
    view = new JourneyView(canvas.clientWidth, canvas.clientHeight);
    view.fit([data.start.xy, data.end.xy, ...data.coords]);
    paint();
  }
  function zoom(factor, x, y) {
    if (!view) return;
    view.zoom(factor, x, y);
    paint();
  }
  function gesture() {
    const [[x, y], b] = pointers.values();
    if (!b) return [x, y, 0];
    return [(x + b[0]) / 2, (y + b[1]) / 2, Math.hypot(x - b[0], y - b[1])];
  }
  canvas.style.touchAction = "none";
  canvas.style.cursor = "grab";
  canvas.tabIndex = 0;
  canvas.addEventListener("pointerdown", (e) => {
    if (!view || e.button !== 0 || pointers.size >= 2) return;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.offsetX, e.offsetY]);
    canvas.style.cursor = "grabbing";
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId)) return;
    const [x, y, radius] = gesture();
    pointers.set(e.pointerId, [e.offsetX, e.offsetY]);
    const [u, v, next] = gesture();
    if (radius && next) view.zoom(next / radius, x, y);
    view.x -= (u - x) / view.s;
    view.y += (v - y) / view.s;
    paint();
  });
  for (const event of ["pointercancel", "pointerup", "lostpointercapture"]) {
    canvas.addEventListener(event, (e) => {
      pointers.delete(e.pointerId);
      if (!pointers.size) canvas.style.cursor = "grab";
    });
  }
  canvas.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const d = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? canvas.clientHeight : 1);
      zoom(Math.exp(Math.max(-1, Math.min(1, -d / 340))), e.offsetX, e.offsetY);
    },
    { passive: false },
  );
  canvas.addEventListener("keydown", (e) => {
    if (!view || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Home" || e.key === "0") fit();
    else if (["+", "=", "-"].includes(e.key)) zoom(e.key === "-" ? 1 / 1.5 : 1.5);
    else if (e.key.startsWith("Arrow")) {
      view.x += (((e.key === "ArrowRight") - (e.key === "ArrowLeft")) * 50) / view.s;
      view.y += (((e.key === "ArrowUp") - (e.key === "ArrowDown")) * 50) / view.s;
      paint();
    } else return;
    e.preventDefault();
  });
  new ResizeObserver(fit).observe(canvas);
  return {
    show(next) {
      if (next.local !== data?.local) cells = next.local ? indexLocal(next.local) : null;
      data = next;
      fit();
    },
    fit,
    zoom,
  };
}
