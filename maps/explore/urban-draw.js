// Both halves share the same ground, projection and camera. Clip just the
// city drawing. Road labels come from the same registered streets on both sides.
let streetSplit = null;
const streetRange = $("#streetDivider");
streetRange.addEventListener("input", drawSoon);
function syncStreetControls() {
  const panel = $("#streetCompare");
  const comparing = state.mode === "navaro" && state.block && state.layout === "compare" && !buildingVisit;
  streetSplit = null;
  panel.hidden = !comparing;
  const back = $("#returnToDoor");
  back.hidden = true;
  if (!comparing && !buildingVisit) return;
  const [l, t, r, b] = range();
  const centre = Math.round((l + r) / 2);
  if (buildingVisit) {
    const [x, y] = pixel(buildingVisit.xy);
    if (x < l - 6 || x > r + 6 || y < t - 6 || y > b + 6) {
      back.style.left = centre + "px";
      back.style.top = (small ? 56 : 18) + "px";
      back.hidden = false;
    }
    return;
  }
  const pos = +streetRange.value;
  const x = Math.round(l + ((r - l) * pos) / 100);
  streetSplit = pos === 0 ? 0 : pos === 100 ? width : x;
  panel.style.setProperty("--split", x + "px");
  panel.style.setProperty("--grip", Math.round((t + b) / 2) + "px");
  streetRange.style.left = l - 22 + "px";
  streetRange.style.width = r - l + 44 + "px";
  streetRange.setAttribute("aria-valuetext", pos + "% register, " + (100 - pos) + "% proposal");
  $("#streetRule span:first-child").hidden = x < l + 74;
  $("#streetRule span:nth-child(2)").hidden = x > r - 77;
}
function compareBlocks(d) {
  if (streetSplit === null) return cityBlocks(cityPlanEnabled(state) ? proposedCity(d) : d);
  if (streetSplit > 0) half(d, 0, streetSplit);
  if (streetSplit < width) half(proposedCity(d), streetSplit, width);
  function half(tile, left, right) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(left, 0, right - left, height);
    ctx.clip();
    const before = streets.length;
    const start = numbers.length;
    cityBlocks(tile);
    if (left > 0) streets.length = before;
    for (let i = numbers.length - 1; i >= start; i--) {
      const x = numbers[i][1][0];
      if (x < left || x >= right) numbers.splice(i, 1);
    }
    ctx.restore();
  }
}
function urbanPatches(d, flatRings) {
  const areas = new Path2D();
  for (const ring of flatRings) {
    const p = path(cityMetres(d, ring));
    p.closePath();
    areas.addPath(p);
  }
  return areas;
}

// Plot size and rotation come from the gaps behind the row. Cull by the
// same 220 m cells as the buildings. Do not subdivide a registered parcel.
function gardenCells(d) {
  const cells = new Map();
  for (const [kind, f] of d.fabric.design.gardens) {
    const pts = cityMetres(d, f);
    const k = Math.floor(pts[0][0] / 220) + "," + Math.floor(pts[0][1] / 220);
    if (!cells.has(k)) cells.set(k, []);
    const footprint = path(pts);
    footprint.closePath();
    cells.get(k).push([kind, footprint, pts]);
  }
  return cells;
}
function urbanGardens(d, geo) {
  geo.gardens ??= gardenCells(d);
  const [l, b, r, t] = box;
  const colours = night
    ? { garden: "#698c50", grove: "#3b6846", yard: "#aa8c67", beds: "#887b45" }
    : { garden: "#bdd29f", grove: "#9dbd8c", yard: "#e7d4b0", beds: "#ccce93" };
  for (let i = Math.floor((l - 50) / 220); i <= Math.floor((r + 50) / 220); i++)
    for (let j = Math.floor((b - 50) / 220); j <= Math.floor((t + 50) / 220); j++) {
      const cell = geo.gardens.get(i + "," + j);
      if (!cell) continue;
      for (const [kind, area, pts] of cell) {
        paint(area, colours[kind]);
        if (scale < 1.6) continue;
        ink(area, kind === "yard" ? "#9c7d5566" : "#4e663951", Math.min(scale * 0.19, 1.3));
        const [a, u, , v] = pts;
        if (kind === "garden" || kind === "grove") {
          if (scale > 2.3)
            ink(path([u, pts[2], v]), night ? "#b5c77e8a" : "#637e4380", Math.min(3, scale * 0.33));
          continue;
        }
        const dx = u[0] - a[0],
          dy = u[1] - a[1],
          w = Math.hypot(dx, dy),
          h = Math.hypot(v[0] - a[0], v[1] - a[1]);
        ctx.save();
        ctx.transform(dx / w, -dy / w, (v[0] - a[0]) / h, (a[1] - v[1]) / h, a[0] - originX, originY - a[1]);
        if (kind === "beds") {
          // Alternate narrow beds with walking strips, along the long edge.
          const n = Math.max(2, Math.floor(w / 1.6)),
            gap = (w - 0.75) / n;
          for (let k = 0; k < n; k++) {
            ctx.fillStyle = night
              ? k % 3 === 0
                ? "#647a38"
                : "#7c9f49"
              : k % 3 === 0
                ? "#89a652"
                : "#a1b867";
            ctx.fillRect(0.53 + gap * k, 0.51, gap * 0.76, h - 1.02);
          }
        } else if (scale > 2.4) {
          // Worn wheel tracks at the opening, screened on the rear edge.
          ctx.fillStyle = "#a6845335";
          ctx.fillRect(w * 0.45, 0.45, 0.31, h * 0.6);
          ctx.fillRect(w * 0.45 + 1.4, 0.45, 0.31, h * 0.6);
          ctx.fillStyle = "#987a5c60";
          ctx.fillRect(0.25, h - 0.7, w - 0.5, 0.45);
        }
        ctx.restore();
      }
    }
}
function urbanCourts(d, geo) {
  if (!geo.courtLinks) {
    geo.courtLinks = new Path2D();
    for (const f of d.fabric.design.courtLinks) geo.courtLinks.addPath(path(cityMetres(d, f)));
  }
  ink(geo.courtLinks, night ? "#897251" : "#c89f6d", Math.max(1.05, 1.7 * scale));
  ink(geo.courtLinks, night ? "#d1b78c" : "#f2dcb7", Math.max(0.7, 1.38 * scale));
  paint(geo.courts, night ? "#bd9c75" : "#eed4ad");
  ink(geo.courts, night ? "#937753" : "#d7ae80", Math.max(0.7, scale * 0.34));
  if (scale < 2) return;
  for (const ring of d.fabric.design.courts) {
    const pts = cityMetres(d, ring);
    const [x, y] = [(pts[0][0] + pts[4][0]) / 2, (pts[0][1] + pts[4][1]) / 2];
    if (!onScreen(pixel([x, y]), scale * 10)) continue;
    const inset = path(pts.map(([u, v]) => [x + (u - x) * 0.81, y + (v - y) * 0.81]));
    inset.closePath();
    ink(inset, night ? "#d6b98a" : "#fff0d7", scale * 0.19);
    if (scale > 3) {
      // Thin paving joints stay inside the court. No invented service point.
      ctx.save();
      ctx.clip(inset);
      const joints = new Path2D(),
        cx = x - originX,
        cy = originY - y;
      for (let j = -5; j <= 5; j++) {
        joints.moveTo(cx + j, cy - 7);
        joints.lineTo(cx + j, cy + 7);
        joints.moveTo(cx - 7, cy + j);
        joints.lineTo(cx + 7, cy + j);
      }
      ink(joints, "#ac835d63", Math.min(1, scale * 0.12));
      ctx.restore();
    }
  }
}
