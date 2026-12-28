"use strict";

// The J1 basemap and R1 itinerary share UTM 44S metres. Network lines are
// geographic context only. Only the supplied legs describe passenger service.
function regionalMap(canvas, study) {
  const g = canvas.getContext("2d");
  const colors = { walk: "#985121", bus: "#08665b", ferry: "#185da1" };
  const places = [...study.places].sort((a, b) => b.residents - a.residents);
  const links = [[], [], []];
  for (const edge of study.network.edges) {
    links[edge.ferry ? 2 : edge.vehicle?.some(Boolean) ? 1 : 0].push(edge.xy);
  }
  const islands = [];
  for (const name of ["Nor", "Pyr"]) {
    const village = places.find((p) => p.name === name + " Village");
    if (village) islands.push({ name: name + " Island", x: village.x, y: village.y });
  }

  let legs = [],
    focus = -1,
    w,
    h,
    scale,
    cx,
    cy,
    pending = false;
  const point = ([x, y]) => [w / 2 + (x - cx) * scale, h / 2 + (cy - y) * scale];
  const visible = ([x, y]) => x > 0 && x < w && y > 0 && y < h && (x < w - 60 || y > 146);
  function paint() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(draw);
  }
  function fit() {
    w = canvas.clientWidth;
    h = canvas.clientHeight;
    if (!w || !h) return;
    let l = Infinity,
      r = -Infinity,
      t = -Infinity,
      b = Infinity;
    const include = (points) => {
      for (const [x, y] of points) {
        l = Math.min(l, x);
        r = Math.max(r, x);
        t = Math.max(t, y);
        b = Math.min(b, y);
      }
    };
    if (focus >= 0) include(legs[focus].xy);
    if (l === Infinity) for (const leg of legs) include(leg.xy);
    if (l === Infinity) for (const ring of study.land) include(ring);
    if (l === Infinity) include([[0, 0]]);
    const usable = Math.max(1, w - 60);
    const width = usable - Math.min(152, usable * 0.33);
    const height = h - Math.min(140, h * 0.55);
    scale = Math.min(4, width / Math.max(1, r - l), height / Math.max(1, t - b));
    cx = (l + r) / 2 + 30 / scale;
    cy = (t + b) / 2;
    paint();
  }
  function zoom(factor, x = w / 2, y = h / 2) {
    if (!scale) return;
    const next = Math.max(0.0001, Math.min(40, scale * factor));
    cx += (x - w / 2) * (1 / scale - 1 / next);
    cy -= (y - h / 2) * (1 / scale - 1 / next);
    scale = next;
    paint();
  }
  function stroke(color, width, dash = []) {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.setLineDash(dash);
    g.stroke();
  }
  function fill(color) {
    g.fillStyle = color;
    g.fill();
  }
  // Omit distant segments before stroking. At a small jetty the national
  // footpath network alone would otherwise generate millions of tiny dashes.
  function segments(xy, visit) {
    if (xy.length < 2) return;
    let [x, y] = point(xy[0]),
      connected = false;
    for (let i = 1; i < xy.length; i++) {
      const [u, v] = point(xy[i]);
      const near =
        Math.max(x, u) >= -10 &&
        Math.min(x, u) <= w + 10 &&
        Math.max(y, v) >= -10 &&
        Math.min(y, v) <= h + 10;
      if (near) visit(x, y, u, v, connected);
      connected = near;
      x = u;
      y = v;
    }
  }
  function line(xy) {
    segments(xy, (x, y, u, v, connected) => {
      if (!connected) g.moveTo(x, y);
      g.lineTo(u, v);
    });
  }
  function dot(x, y, r, color, rim = "#fffdf3", width = 1.5) {
    g.beginPath();
    g.arc(x, y, r, 0, 2 * Math.PI);
    fill(color);
    if (width) stroke(rim, width);
  }
  function coast() {
    g.beginPath();
    for (const ring of study.land) {
      // Polygons need their full winding even when all shores are offscreen.
      if (!ring.length) continue;
      g.moveTo(...point(ring[0]));
      for (let i = 1; i < ring.length; i++) g.lineTo(...point(ring[i]));
      g.closePath();
    }
    stroke("#9dccce", 16);
    stroke("#d2e8de", 8);
    stroke("#fff4cf", 3.5);
    fill("#e1e9d4");
    stroke("#729c91", 1);
    links.forEach((group, i) => {
      if (!group.length || (i === 2 && legs.some((leg) => leg.mode === "gap"))) return;
      g.beginPath();
      for (const xy of group) line(xy);
      if (i === 2) stroke("#719fae", 1.4, [4, 6]);
      else if (i === 0) stroke("#a1ab92", 1, [1.6, 3.3]);
      else {
        const width = Math.min(5, 0.85 + scale * 35);
        stroke("#bdbba3", width + 1.5);
        stroke("#fffbea", width);
      }
    });
  }

  function trace({ xy, mode }, active) {
    if (!colors[mode] || xy.length < 2) return;
    g.beginPath();
    line(xy);
    const width = active ? (focus >= 0 ? 5.6 : 4.6) : 3;
    const dash = mode === "ferry" ? [10, 8] : mode === "walk" ? [1, 7] : [];
    stroke("#203f3a33", width + 4.5);
    stroke("#fffef6", width + 3);
    stroke(colors[mode] + (active ? "" : "88"), width, dash);
  }

  function annotate() {
    const occupied = [[w - 60, 0, w, 146]];
    const intersects = ([l, t, r, b], padding = 4) =>
      occupied.some(
        ([a, c, d, e]) => l < d + padding && r > a - padding && t < e + padding && b > c - padding,
      );
    // Space out labels even at the overview scale where a short walk and a
    // ferry transfer may be a single pixel apart.
    const pins = [];
    const add = (text, xy, kind) => {
      const [x, y] = point(xy);
      if (!visible([x, y])) return;
      occupied.push([x - 10, y - 10, x + 10, y + 10]);
      pins.push({ x, y, text, kind });
    };
    const showing = focus < 0 ? legs.filter((leg) => leg.xy.length) : [legs[focus]];
    if (showing[0]?.xy.length) {
      add(showing[0].from, showing[0].xy[0], 0);
      add(showing.at(-1).to, showing.at(-1).xy.at(-1), 1);
      for (const leg of showing.slice(1)) add(leg.from, leg.xy[0], 2);
    }
    // Only the label test uses sampled display coordinates. Rendering always
    // uses the complete track, including every intermediate bend.
    const route = [];
    for (const { xy, mode } of legs) {
      if (mode === "gap") continue;
      segments(xy, (x, y, u, v) => {
        const n = Math.min(150, Math.ceil(Math.hypot(u - x, v - y) / 9));
        for (let k = 0; k < n; k++) route.push([x + ((u - x) * k) / n, y + ((v - y) * k) / n]);
      });
    }
    const crosses = ([l, t, r, b]) =>
      route.some(([x, y]) => x > l - 4 && x < r + 4 && y > t - 4 && y < b + 4);
    const palette = ["#123f3c", "#ffcf65", "#fffef8"];
    const ink = ["#fff", "#432f0b", "#173c3b"];
    g.textAlign = "center";
    g.textBaseline = "middle";
    const captions = [];
    for (const { x, y, text, kind } of pins) {
      if (!text) continue;
      g.font = kind === 2 ? "600 12px system-ui" : "700 13px system-ui";
      const width = Math.min(w - 76, Math.ceil(g.measureText(text).width) + 18);
      if (width < 24) continue;
      let best;
      for (const dy of [-31, 31, -63, 63, -95, 95, -127, 127]) {
        const mid = y + dy;
        if (mid < 19 || mid > h - 19) continue;
        const right = mid < 166 ? w - 66 : w - 6;
        for (const shift of [0, -width / 2, width / 2]) {
          const l = Math.max(6, Math.min(x - width / 2 + shift, right - width));
          const box = [l, mid - 13, l + width, mid + 13];
          if (intersects(box)) continue;
          const score = Math.abs(dy) + Math.abs(l + width / 2 - x) * 0.3 + (crosses(box) ? 48 : 0);
          if (!best || score < best.score) best = { box, score };
        }
      }
      if (!best) continue;
      occupied.push(best.box);
      const [l, t, r, b] = best.box;
      captions.push({ l, t, r, b, width, text, kind, font: g.font });
      g.beginPath();
      g.moveTo(x, y);
      g.lineTo(Math.min(r - 8, Math.max(l + 8, x)), (t + b) / 2);
      stroke("#fffdf6", 3.5);
      stroke("#3b5752", 1.4);
    }
    // Stems must never obscure text when several transfers share a quay.
    for (const { l, t, r, b, width, text, kind, font } of captions) {
      g.font = font;
      g.beginPath();
      g.roundRect(l, t, width, b - t, 6);
      stroke(kind === 2 ? "#426360" : "#fffef8", kind === 2 ? 2 : 3);
      fill(palette[kind]);
      g.fillStyle = ink[kind];
      g.fillText(text, (l + r) / 2, (t + b) / 2, width - 14);
    }
    for (const { x, y, kind } of pins.reverse()) {
      if (kind === 2) dot(x, y, 5, "#fffef8", "#254b48", 2.5);
      else if (kind === 0) dot(x, y, 7, palette[0], "#fff", 2.5);
      else {
        dot(x, y, 8, palette[1], "#fff", 2.5);
        dot(x, y, 3, ink[1], null, 0);
      }
    }

    function label(text, x, y, large, island = false) {
      g.font = island
        ? "italic 600 14px Georgia, serif"
        : large
          ? "700 13px system-ui"
          : "500 11px system-ui";
      const half = g.measureText(text).width / 2 + 3;
      const options = island
        ? [
            [x, y + 27],
            [x, y - 27],
            [x - half - 25, y - 12],
            [x + half + 25, y - 12],
          ]
        : [
            [x, y - 14],
            [x, y + 14],
          ];
      for (const [px, py] of options) {
        const box = [px - half, py - 9, px + half, py + 9];
        if (
          box[0] < 5 ||
          box[1] < 5 ||
          box[2] > w - 5 ||
          box[3] > h - 5 ||
          intersects(box, 7) ||
          crosses(box)
        )
          continue;
        occupied.push(box);
        g.setLineDash([]);
        g.lineWidth = 3.5;
        g.strokeStyle = island ? "#dbefea" : "#f7f8eb";
        g.strokeText(text, px, py);
        g.fillStyle = island ? "#326c77" : large ? "#314b42" : "#4d6358";
        g.fillText(text, px, py);
        return;
      }
    }
    if (scale < 0.037)
      for (const island of islands) {
        const p = point([island.x, island.y]);
        if (visible(p)) label(island.name, ...p, true, true);
      }
    const named = new Set(pins.map((p) => p.text));
    for (const place of places) {
      const [x, y] = point([place.x, place.y]);
      if (!visible([x, y]) || named.has(place.name)) continue;
      const large = place.residents >= 12000;
      if (scale < 0.007 && !large && place.residents < 3000) continue;
      if (intersects([x - 3, y - 3, x + 3, y + 3]) || crosses([x - 2, y - 2, x + 2, y + 2]))
        continue;
      dot(x, y, large ? 3.2 : 2, "#577267", "#fffef4", 1.2);
      if (large || scale >= 0.016 || place.residents > 3000) label(place.name, x, y, large);
    }
  }
  function draw() {
    pending = false;
    if (!w || !h) return;
    const ratio = Math.min(2, devicePixelRatio);
    if (canvas.width !== Math.round(w * ratio)) canvas.width = Math.round(w * ratio);
    if (canvas.height !== Math.round(h * ratio)) canvas.height = Math.round(h * ratio);
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.lineCap = g.lineJoin = "round";
    g.fillStyle = "#b8ddde";
    g.fillRect(0, 0, w, h);
    g.save();
    g.beginPath();
    g.rect(0, 0, w, h);
    g.rect(w - 60, 0, 60, 146);
    g.clip("evenodd");
    coast();
    legs.forEach((leg, i) => {
      if (i !== focus) trace(leg, focus < 0);
    });
    if (focus >= 0) trace(legs[focus], true);
    annotate();
    g.restore();
  }

  const pointers = new Map();
  function gesture() {
    const [[x, y], b] = pointers.values();
    return b ? [(x + b[0]) / 2, (y + b[1]) / 2, Math.hypot(x - b[0], y - b[1])] : [x, y, 0];
  }
  canvas.style.touchAction = "none";
  canvas.style.cursor = "grab";
  canvas.tabIndex = 0;
  canvas.addEventListener("pointerdown", (e) => {
    if (!scale || e.button !== 0 || pointers.size >= 2) return;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.offsetX, e.offsetY]);
    canvas.style.cursor = "grabbing";
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId)) return;
    const [x, y, radius] = gesture();
    pointers.set(e.pointerId, [e.offsetX, e.offsetY]);
    const [u, v, next] = gesture();
    if (radius && next) zoom(next / radius, x, y);
    cx -= (u - x) / scale;
    cy += (v - y) / scale;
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
      const delta = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? h : 1);
      zoom(Math.exp(Math.max(-1, Math.min(1, -delta / 340))), e.offsetX, e.offsetY);
    },
    { passive: false },
  );
  canvas.addEventListener("keydown", (e) => {
    if (!scale || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Home" || e.key === "0") fit();
    else if (["+", "=", "-"].includes(e.key)) zoom(e.key === "-" ? 1 / 1.5 : 1.5);
    else if (e.key.startsWith("Arrow")) {
      cx += (((e.key === "ArrowRight") - (e.key === "ArrowLeft")) * 50) / scale;
      cy += (((e.key === "ArrowUp") - (e.key === "ArrowDown")) * 50) / scale;
      paint();
    } else return;
    e.preventDefault();
  });
  new ResizeObserver(fit).observe(canvas);
  return {
    show(next, selected = -1) {
      legs = next;
      focus = legs[selected]?.xy.length ? selected : -1;
      fit();
    },
    fit,
    zoom,
  };
}
