// Match the guide camera to the feature, not the administrative extent.
// In particular, the Pyr Village tile reaches all the way to the jetty.
function villageFrame() {
  const v = bundle.villages[state.mode],
    p = places.get(v.id);
  if (v.stops) return townFrame(v);
  const fit = (xy, margin, span) => {
    const [l, b, r, t] = boundsOf(xy);
    return target(
      [
        [l - margin, b - margin],
        [r + margin, t + margin],
      ],
      span
    );
  };
  if (state.pick) {
    const place = places.get(state.pick);
    return target([place.xy], place === p ? 1050 : 780);
  }
  if (state.view === "landing") return fit([v.jetty.xy, v.jetty.tip], 15, small ? 83 : 108);
  const route = villageRoute();
  if (route) return fit(route.xy, route.length * (small ? 0.095 : 0.08), 200);
  if (state.mode === "pyr") {
    switch (state.step) {
      case 0:
        return fit(atlas.islands.find((island) => island.name === "Pyr").xy, 820, 9000);
      case 2:
        return fit([v.school.xy, v.nursing.xy, v.civil.xy, v.identity.xy], small ? 58 : 90, 840);
      case 3:
        return fit([v.civil.xy, v.identity.xy], 40, 260);
      default:
        return target([[v.nursing.xy[0] + 4, v.nursing.xy[1] - 10]], small ? 84 : 130);
    }
  }
  switch (state.step) {
    case 0:
      return target([p.xy], small ? 2400 : 4100);
    case 1:
      return fit(
        v.landmarks.map((k) => k.xy),
        44,
        755
      );
    default:
      return target([[v.school.xy[0] + 7, v.school.xy[1] + 13]], small ? 83 : 128);
  }
}

function villageCaption() {
  if (buildingVisit) return (state.layout === "register" ? "Register" : "Street design") + " · Fictional";
  const guide = bundle.villages[state.mode];
  if (guide.stops)
    return places.get(guide.id).name + (night ? " · Synthetic aerial" : " · Illustrated") + " · Fictional";
  const place = state.mode === "pyr" ? "Pyr" : "Fenyr";
  const source =
    state.view === "landing"
      ? "Illustrated ferry"
      : night
        ? "Synthetic aerial"
        : state.mode === "fenyr" && state.step === 4
          ? "R1 scenario"
          : "Street design";
  return place + " · " + source + " · Fictional";
}

function villagePins() {
  const v = bundle.villages[state.mode],
    p = places.get(v.id);
  const teal = "#006c63",
    ochre = "#a34a24",
    inkBlue = "#285978";
  if (buildingVisit) {
    cityLabel(buildingVisit.xy, "Entrance", "", ochre, "door", buildingVisit.door, [0, 1], true);
    return;
  }
  if (v.stops) return townPins(v);
  const island = state.mode === "pyr";
  const site = (s, title, sub, side, color = teal) =>
    cityLabel(s.xy, title, sub, color, s.door ? "door" : "pick", s.door || s.id, side, true);
  const stop = (xy, title, detail, step, side, colour = teal) =>
    cityLabel(xy, title, detail, colour, "step", step, side, true);
  const route = villageRoute();
  if (state.view === "landing") {
    drawLanding(v.jetty);
    cityLabel(v.jetty.xy, "Pyr Landing", "Return to the trail", inkBlue, "landing", 1, [-1, -1], true);
    return;
  }
  if (route) {
    drawVillageRoute(route);
    if (island) {
      stop(p.xy, "Pyr Village", "Walk starts here", 2, [0, 1]);
      cityLabel(v.jetty.xy, "Pyr Landing", "See the jetty", inkBlue, "landing", 1, [0, -1], true);
    } else if (state.step === 2) {
      site(v.school, "Fenyr Primary", "School entrance", [0, -1], ochre);
      stop(p.xy, "Village centre", "Start", 1, [0, 1]);
    } else {
      stop(p.xy, "Fenyr", "Village centre", 1, [0, -1]);
      stop(route.xy.at(-1), "Edva turn", "B04 · assumed stop", 4, [1, 0], ochre);
    }
    return;
  }
  if (island && state.step === 0) {
    const towns = v.island.places.map((id) => places.get(id)).sort((a, b) => b.residents - a.residents);
    for (const town of towns) {
      if (state.pick && state.pick !== town.id) continue;
      const main = town.id === v.id;
      const [x, y] = pixel(town.xy);
      if (!onScreen([x, y])) continue;
      circle(x, y, main ? 6.5 : 4.5, main ? ochre : teal, "white", 1.8);
      hits.push({ x, y, w: 10, h: 10, kind: "islander", value: town.id });
      cityLabel(
        town.xy,
        town.name,
        count(town.residents) + " residents",
        main ? ochre : teal,
        "islander",
        town.id,
        town.name === "Lina" || town.name === "Jorem" || main ? [0, 1] : [0, -1],
        true
      );
    }
    if (!state.pick) stop(v.jetty.xy, "Pyr Landing", "Ferry to Carrowen", 1, [0, -1], inkBlue);
    return;
  }
  if (island) {
    if (state.step === 3) {
      site(v.civil, "Civil registration", "Birth intake", [-1, -1], ochre);
      site(v.identity, "National ID", "1 Landing Road", [1, 1], inkBlue);
    } else if (state.step === 4) site(v.nursing, "Nursing station", "2 Landing Road", [0, -1], teal);
    else {
      site(v.school, "Island school", "Primary and lower secondary", [0, -1], teal);
      site(v.nursing, "Nursing station", "2 Landing Road", [0, 1]);
      site(v.civil, "Civil intake", "Visiting team", [-1, 0], ochre);
      site(v.identity, "National ID", "1 Landing Road", [0, 1], inkBlue);
    }
  } else if (!state.step) {
    stop(p.xy, "Fenyr", Math.round(v.elevation) + " m · " + count(v.residents) + " residents", 1, [0, -1]);
  } else {
    site(v.school, "Fenyr Primary", "School entrance", [0, 1], teal);
    if (state.step === 1) site(v.nursing, "Nursing station", "Point only", [-1, 0], inkBlue);
  }
  if (island ? state.step !== 2 : state.step !== 1) return;
  for (const item of v.landmarks) {
    if (item.name === v.jetty?.name) continue;
    const [x, y] = pixel(item.xy);
    if (!onScreen([x, y], 14)) continue;
    const w = item.name.length * 6.2 + 8;
    const loc = [
      [x, y - 15],
      [x, y + 15],
      [x + w / 2 + 6, y],
      [x - w / 2 - 6, y],
    ].find(([u, v]) => onScreen([u, v], 10) && reserve(u, v, w, 14));
    if (!loc) continue;
    circle(x, y, 3.8, "#a56827", "#fffcea", 1.7);
    label(item.name, loc[0], loc[1], 11, 600, night ? "#fbeac9" : "#594528");
  }
}

// A fixed, legible stroke in screen pixels follows the recorded polyline.
// The profile uses the very same cumulative distances as the marker.
function drawVillageRoute(route) {
  const f = villageProgress(),
    pt = routePosition(route, f);
  const pixels = route.xy.map(pixel);
  const trail = new Path2D(),
    passed = new Path2D();
  for (let i = 0; i < pixels.length; i++) {
    trail.lineTo(...pixels[i]);
    if (route.stops[i] <= route.length * f) passed.lineTo(...pixels[i]);
  }
  passed.lineTo(...pixel(pt));
  const trace = (p, c, w) => {
    ctx.strokeStyle = c;
    ctx.lineWidth = w;
    ctx.stroke(p);
  };
  ctx.save();
  trace(trail, "#143d3b4d", 10);
  trace(trail, "#fffdf4", 8);
  trace(trail, "#146961", 4.8);
  ctx.setLineDash([1, 9]);
  trace(trail, "#d4f1d8", 2.3);
  ctx.setLineDash([]);
  trace(passed, "#b55229", 4.8);
  for (const [x, y] of [pixels[0], pixels.at(-1)]) circle(x, y, 5.7, "#10483f", "#fff", 2.2);
  const [x, y] = pixel(pt);
  circle(x, y, 14, "#feac4066");
  circle(x, y, 8, "#ce581e", "#fff", 2.8);
  circle(x, y, 2.7, "#ffdf84");
  ctx.restore();
}

// The two ends of the deck come from G2. Everything above the waterline
// (including the moored ferry) is an illustration, never a live position.
function drawLanding({ xy, tip }) {
  const [x, y] = pixel(xy),
    [u, v] = pixel(tip);
  if (scale < 0.7 || !visible([xy[0] - 24, tip[1] - 24, tip[0] + 24, xy[1] + 24])) return;
  const length = Math.hypot(u - x, v - y) / scale;
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(Math.atan2(v - y, u - x));
  ctx.scale(scale, scale);
  const strip = (x, y, w, h, fill, c = 0) => {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, c);
    ctx.fillStyle = fill;
    ctx.fill();
  };
  const chain = (xy, c, w) => {
    ctx.beginPath();
    for (const a of xy) ctx.lineTo(...a);
    ctx.strokeStyle = c;
    ctx.lineWidth = w;
    ctx.stroke();
  };
  const green = night ? "#163d42" : "#1d5359";
  const timber = night ? "#977e64" : "#ba895e";
  // A fine glint over the water. Stay to seaward of the headland.
  for (let i = 0; i < 182; i++) {
    const a = 10 + ((i * 97) % 257) / 5,
      b = ((i * 43) % 137) / 2 - 36;
    if (a + b * 0.47 < 4) continue;
    const run = 0.4 + (i % 7) * 0.29;
    chain(
      [
        [a, b],
        [a + run * 0.48, b - run * 0.19],
        [a + run, b - run * 0.46],
      ],
      i % 3 ? "#fafffa69" : "#24778446",
      0.11
    );
  }
  strip(-1, -0.82, length + 2, 3.8, "#1232314d", 0.35);
  strip(length - 6, -3.1, 7, 8.5, "#12323155", 0.55);
  strip(-1, -1.7, length, 3.4, "#694c3b");
  strip(length - 6.9, -4, 7, 8, "#694c3b");
  for (let i = -1; i < length - 0.2; i += 0.43) {
    const deck = i > length - 7 ? 3.77 : 1.55;
    strip(i, -deck, 0.39, deck * 2, i % 2 < 1 ? timber : night ? "#ac9175" : "#d6ac7d");
  }
  for (const s of [-1, 1]) {
    chain(
      [
        [0, s * 1.43],
        [length - 7, s * 1.43],
      ],
      "#ffe3b2",
      0.15
    );
    for (let i = 0; i < length; i += 2.2) {
      const a = i > length - 7 ? 3.75 : 1.58;
      circle(i, a * s, 0.26, "#463e32", "#f3d9aa", 0.1);
    }
    for (let k = 0; k < 4; k++) circle(length - 5.8 + 1.6 * k, s * 4, 0.34, green, "#4d6265", 0.12);
  }
  // Passenger boat, with a shaded cabin, rails and two life rings.
  ctx.translate(length - 2, -7.72);
  for (const [a, b] of [
    [-8, -4.2],
    [7, 1.35],
  ])
    chain(
      [
        [a, 2.1],
        [b, 4.1],
      ],
      "#765638",
      0.13
    );
  const hull = new Path2D(
    "M -9 -2.65 L 4.5 -2.65 Q 8 -2.55 11 0 Q 8 2.55 4.5 2.65 L -9 2.65 Q -10 0 -9 -2.65 Z"
  );
  ctx.save();
  ctx.translate(0.83, 0.45);
  paint(hull, "#16454c65");
  ctx.restore();
  paint(hull, "#faf5d8");
  ctx.strokeStyle = green;
  ctx.lineWidth = 0.32;
  ctx.stroke(hull);
  for (const s of [-1, 1]) {
    strip(-10.2, s * 1.15 - 0.43, 1.3, 0.86, green, 0.2);
    strip(-8.8, s * 2.35 - 0.08, 14, 0.16, "#ec6333");
    strip(-6.75, s * 1.87 - 0.22, 12, 0.44, "#34636a", 0.09);
    for (let i = 0; i < 9; i++) strip(-6.5 + i * 1.3, s * 1.86 - 0.22, 0.13, 0.44, "#faf7df");
    circle(6.6, 1.23 * s, 0.47, "#db6125", "#fff", 0.09);
    circle(6.6, 1.23 * s, 0.21, "#fff9e6");
  }
  strip(-6.8, -1.72, 12, 3.44, green, 0.48);
  strip(-7.05, -1.87, 11.67, 3.32, night ? "#bdbda2" : "#fffdfa", 0.34);
  strip(-6.7, -1.57, 6.85, 2.72, "#d46a36", 0.28);
  for (let i = 0; i < 8; i++) strip(-6.3 + i * 0.8, -1.5, 0.08, 2.56, "#f9af77");
  strip(1.1, -1.28, 2.1, 2.2, "#b7d2ca", 0.27);
  strip(1, -1.44, 1.84, 2, "#fcffed", 0.27);
  chain(
    [
      [7.65, -0.88],
      [9.4, 0],
      [7.65, 0.88],
    ],
    green,
    0.13
  );
  ctx.restore();
}
