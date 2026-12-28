// Only service points with a registered entrance can light up a roof.
function villageDoors(mode, place, step) {
  if (place.stops) return new Set(place.stops[step].pins.map((p) => p.door).filter(Boolean));
  const keys =
    mode === "pyr"
      ? [[], [], ["school", "nursing", "civil", "identity"], ["civil", "identity"], ["nursing"]]
      : [[], ["school", "nursing"], ["school"], ["school"], []];
  return new Set(keys[step].map((key) => place[key].door).filter(Boolean));
}

// Each strip has five cross sections. The second side runs in reverse.
function villageRow(ring, t) {
  return ring.slice(0, ring.length / 2).map(([x, y], i) => {
    const [u, v] = ring.at(-1 - i);
    return [x + t * (u - x), y + t * (v - y)];
  });
}

function villageGardens(d, geo) {
  if (scale < 0.26) return;
  geo.gardens ??= d.fabric.gardens.map(([kind, ring]) => {
    const points = cityMetres(d, ring);
    const area = path(points);
    area.closePath();
    const rows = kind === "yard" ? [] : [0.2, 0.5, 0.8].map((t) => path(villageRow(points, t)));
    return { kind, area, rows, bounds: boundsOf(points) };
  });
  const soil = night
    ? { garden: "#78834b", beds: "#967b51", yard: "#b79b70" }
    : { garden: "#bac981", beds: "#d2bb82", yard: "#e5ca9d" };
  const leaf = night ? ["#476332", "#749747", "#537637"] : ["#789849", "#9db456", "#719254"];
  for (const { kind, area, rows, bounds } of geo.gardens) {
    if (!visible(bounds)) continue;
    paint(area, soil[kind]);
    if (scale < 0.85) continue;
    ink(area, kind === "beds" ? "#855d356e" : "#59713751", Math.min(1.6, scale * 0.22));
    if (scale < 1.25 || !rows.length) continue;
    ctx.save();
    ctx.clip(area);
    for (const [j, row] of rows.entries()) {
      const w = scale * (kind === "garden" ? 0.83 : 0.64);
      ink(row, leaf[j], w);
      if (scale > 3) ink(row, "#f2f28f8a", 0.49 * w, [0.39 * scale, 0.52 * scale]);
    }
    ctx.restore();
  }
}

// Use the mapped path network for the main tracks and the gate links.
// The muted verge lets the highlighted walk sit above the tracks.
function villageTracks(roads) {
  for (const [kind, track] of roads) {
    if (kind === "jetty" && state.view === "landing" && scale >= 0.7) continue;
    const trail = kind === "trail",
      pier = kind === "jetty";
    const w = Math.max(trail ? 1.55 : 1, scale * (pier ? 3.8 : trail ? 2.45 : 1.65));
    ink(track, night ? "#644e33" : "#ad906d", w + Math.max(0.9, scale * 0.44));
    ink(track, pier ? "#c89762" : night ? "#cfb184" : trail ? "#ffe5af" : "#fff3d2", w);
    if (pier && scale > 1.2) ink(track, "#68472f91", w, [scale * 0.12, scale * 0.52]);
  }
}

function villageCanopy(d) {
  const [l, b, r, t] = box;
  const palette = night
    ? { palm: "#69933c", pine: "#225946", orchard: "#659040", shade: "#387145" }
    : { palm: "#64a45d", pine: "#417c62", orchard: "#91ae4d", shade: "#619755" };
  for (const [i, [e, n, metres, kind]] of d.fabric.trees.entries()) {
    if (e < l - 10 || e > r + 10 || n < b - 10 || n > t + 10) continue;
    const [x, y] = pixel([e, n]);
    const size = Math.max(0.66, metres * scale);
    const green = palette[kind];
    if (size < 3.5) {
      circle(x, y, size, green);
      continue;
    }
    circle(x + size * 0.46, y + size * 0.59, size * 0.94, "#18392340");
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(size, size);
    ctx.rotate(i * 2.4);
    if (kind === "palm") {
      circle(0, 0, 0.43, "#296045");
      for (let j = 0; j < 8; j++) {
        ctx.rotate(Math.PI / 4);
        const end = 0.99 - (j % 3) * 0.08;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.quadraticCurveTo(0.42, -0.46, end, 0.12);
        ctx.quadraticCurveTo(0.37, 0.27, 0, 0);
        ctx.fillStyle = j % 2 ? green : "#388256";
        ctx.fill();
        if (size > 8) {
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.quadraticCurveTo(0.41, -0.2, end, 0.12);
          ctx.lineWidth = 0.045;
          ctx.strokeStyle = "#ebf48d95";
          ctx.stroke();
        }
      }
      circle(0, 0, 0.14, "#dce178");
    } else if (kind === "pine") {
      for (const tone of ["#245642", green, "#7ca675"]) {
        ctx.beginPath();
        for (let j = 0; j < 18; j++) {
          const a = (Math.PI * j) / 9;
          const s = j % 2 ? 0.61 : 1;
          ctx.lineTo(s * Math.cos(a), s * Math.sin(a));
        }
        ctx.fillStyle = tone;
        ctx.fill();
        ctx.rotate(0.38);
        ctx.scale(0.71, 0.71);
      }
    } else {
      circle(0, 0, 0.95, "#3b7241");
      circle(0, 0, 0.72, green);
      for (let j = 0; j < 6; j++) {
        ctx.rotate(Math.PI / 3);
        circle(0.5, 0, 0.43 + (j % 3) * 0.03, green);
        circle(0.56, 0, 0.27, "#ebf27642");
        if (kind === "orchard" && size > 7 && (i + j) % 3)
          circle(0.53, 0.13, 0.09, i % 2 ? "#f8cc50" : "#ee9540");
      }
    }
    ctx.restore();
  }
}

// Wall coordinates are metres across and storeys up. Keep all cladding
// behind the shared facade so the registered opening stays visible.
function villageWall(item, length, lift) {
  if (lift < 6) return;
  const [, , , , cladding, foundation] = item.profile;
  if (cladding === "timber" || cladding === "woven") {
    ctx.fillStyle = "#5f391e38";
    for (let y = 0.1; y < item.floors; y += 0.1) ctx.fillRect(0, y, length, 0.024);
    ctx.fillStyle = "#fff1bd80";
    for (let x = 0.12; x < length; x += cladding === "woven" ? 0.34 : 2.1)
      ctx.fillRect(x, 0, 0.09, item.floors);
  }
  if (foundation === "stone" || foundation === "piers") {
    const stone = foundation === "stone";
    ctx.fillStyle = stone ? "#84745e" : "#4c4539";
    ctx.fillRect(0, 0, length, 0.17);
    ctx.fillStyle = stone ? "#c9bea6" : "#b99869";
    for (let x = 0.12; x < length; x += stone ? 0.62 : 1.85) ctx.fillRect(x, 0, stone ? 0.07 : 0.24, 0.17);
  }
}

// Preserve the H3 roof details. The directory's separately recorded
// solar supply is drawn to one side of the ridge, clear of the vent.
function villageSolar(place, door) {
  return (
    !!door &&
    [place.school, place.nursing, place.civil, place.identity].some(
      (s) => s?.door === door && (s.power === "solar-battery" || s.access?.includes("solar-battery"))
    )
  );
}
function villageArray(roof) {
  if (roof.length !== 4 || scale < 1.6) return;
  const [a, b, , d] = roof;
  const ux = b[0] - a[0],
    uy = b[1] - a[1],
    vx = d[0] - a[0],
    vy = d[1] - a[1];
  const w = Math.min(8, (Math.hypot(ux, uy) * 0.45) / scale),
    h = Math.min(3.6, (Math.hypot(vx, vy) * 0.24) / scale);
  if (w < 2.8 || h < 1.5) return;
  ctx.save();
  ctx.translate(a[0] + ux * 0.5 + vx * 0.25, a[1] + uy * 0.5 + vy * 0.25);
  ctx.rotate(Math.atan2(uy, ux));
  ctx.scale(scale, scale);
  ctx.fillStyle = "#243d4077";
  ctx.fillRect(-w / 2 + 0.24, -h / 2 + 0.35, w, h);
  ctx.fillStyle = "#ece7cf";
  ctx.fillRect(-w / 2 - 0.08, -h / 2 - 0.08, w + 0.16, h + 0.16);
  for (let i = 0; i < 6; i++)
    for (let row = 0; row < 2; row++) {
      ctx.fillStyle = row ? "#245066" : "#346582";
      ctx.fillRect(-w / 2 + (w * i) / 6, -h / 2 + (h * row) / 2, w / 6 - 0.065, h / 2 - 0.065);
    }
  ctx.restore();
}

function contourSpacing(pxPerMetre) {
  return pxPerMetre < 0.018 || pxPerMetre > 0.36 ? 0 : pxPerMetre < 0.11 ? 200 : 100;
}
// Label only existing G2 contour vertices inside the usable map frame. Keep
// the centre free for the service pins, the trail and its moving marker.
function villageHeights() {
  const interval = contourSpacing(scale);
  if (!interval || state.mode !== "fenyr" || night || buildingVisit) return;
  const [l, t, r, b] = range(),
    used = new Set();
  for (const f of atlas.contours) {
    if (f.height % interval || used.has(f.height) || !visible(f.bounds)) continue;
    for (const point of f.xy) {
      const [x, y] = pixel(point);
      if (x < l + 37 || x > r - 40 || y < t + 45 || y > b - 36) continue;
      if (Math.abs(x - (l + r) * 0.5) < (r - l) * 0.23) continue;
      if (!reserve(x, y, small ? 87 : 135, small ? 49 : 78)) continue;
      label(count(f.height) + " m", x, y, small ? 10 : 11, 600, "#65582f", "#fbf7dfec");
      used.add(f.height);
      break;
    }
  }
}
