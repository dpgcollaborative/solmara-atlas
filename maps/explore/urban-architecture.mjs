// Related limewashes and trims let a street read as a whole. Style choices
// depend on the stable tile index, never occupancy, income or service records.
const urbanPaint = {
  port: ["#f4dfbb", "#e7b995", "#b9d1c9", "#efd09b", "#dcab90", "#327877", "#ad5839"],
  civic: ["#ede5cf", "#cfdbd0", "#eddaba", "#d9d6c6", "#f0e2c7", "#477e77", "#937557"],
  residential: ["#edd5b3", "#e1c4a8", "#c5d3c8", "#e7b7a0", "#eee1cb", "#62837c", "#975e47"],
  courts: ["#eac58c", "#f0dbbb", "#d8a788", "#ead2b1", "#c3cabc", "#8d573f", "#54786c"],
  hills: ["#e3cfb2", "#cbab90", "#eadaba", "#bdc5aa", "#d8b697", "#567467", "#91664c"],
};

export function urbanMaterials(item) {
  const { i, lit, use, district } = item;
  const paints = urbanPaint[district] || urbanPaint.residential;
  const wall = use === "service" ? "#bed9ce" : use === "office" ? "#e5d6bc" : paints[i % 5];
  return {
    wall: lit ? "#f5c286" : wall,
    roof: lit ? "#df864b" : item.colour,
    trim: lit ? "#9e4b26" : paints[5 + (i % 2)],
    glass: ["#385558", "#375252", "#40585c", "#484f48"][i % 4],
  };
}

// The caller has clipped the wall and transformed it to metres by storeys.
export function urbanFacade(ctx, item, length, lift, gateMetres) {
  const { i, use, floors, profile, district, materials } = item;
  const { trim, glass } = materials;
  const detailed = lift >= 7,
    close = lift >= 12;
  const publicHall = use === "service" || use === "office";
  const [, kind, feature] = profile;
  const apartments = kind === "apartments";
  const court = kind === "courtyard house";
  const domestic = court || kind === "house";
  const gallery = feature === "veranda" || (apartments && i % 3 === 0);
  const screens = !publicHall && !gallery && (domestic || i % 3 === 1 || district === "hills");
  const spacing = publicHall ? 3.8 : domestic ? 4.65 + (i % 3) * 0.36 : 2.8 + (i % 3) * 0.32;
  const count = Math.max(1, Math.round(length / spacing)),
    bay = length / count;
  const opening = publicHall ? 1.95 : court ? 1.75 : apartments ? 1.4 : 1.05;
  const ink = (colour, x, y, w, h) => {
    ctx.fillStyle = colour;
    ctx.fillRect(x, y, w, h);
  };
  ink("#3937304d", 0, 0, length, 0.12);
  if (use === "store") return;

  // Break up a long apartment frontage with stacks of recessed windows.
  if (apartments && count >= 4) {
    for (let n = 1 + (i % 2); n < count; n += 3) ink(trim, (n + 0.05) * bay, 0.12, bay * 0.9, floors - 0.12);
  }

  // Deep shade under the slab, with structural bays aligned across floors.
  for (let floor = 0; floor < floors; floor++) {
    const shop = floor === 0 && kind === "shop-house";
    const balcony = floor > 0 && gallery;
    const wide = publicHall || shop || balcony;
    // High openings face the street on courtyard houses. Keep the entrance
    // on its recorded wall even when that wall is short or the gate is offset.
    const high = court && !balcony;
    const width = wide ? bay * 0.83 : domestic ? Math.min(1.55, bay * 0.4) : bay * (screens ? 0.42 : 0.55);
    const sill = shop ? 0.06 : balcony ? 0.11 : publicHall ? 0.19 : high ? 0.47 : 0.27;
    const height = shop ? 0.68 : publicHall || balcony ? 0.61 : high ? 0.26 : 0.46;
    if (domestic) {
      if (floor === floors - 1) ink(trim, 0, floor + 0.86, length, 0.14);
    } else {
      ink(shop ? trim : "#49352342", 0, floor + 0.84, length, 0.15);
      if (publicHall || balcony || detailed) ink("#fff4d9bb", 0, floor + 0.935, length, 0.065);
    }
    for (let n = 0; n < count; n++) {
      const centre = (n + 0.5) * bay;
      if (!floor && gateMetres != null && Math.abs(centre - gateMetres) < (width + opening) / 2 + 0.12)
        continue;
      const x = centre - width / 2,
        y = floor + sill;
      ink(glass, x, y, width, height);
      if (!detailed) continue;
      ink(
        (i + n + floor * 3) % 11 === 0 ? "#bc9567" : "#7c9b99",
        x + width * 0.05,
        y + 0.04,
        width * 0.83,
        height * 0.65
      );
      ink("#f9ecd4bb", centre - 0.045, y, 0.09, height);
      if (screens && !shop && !high) {
        const shutter = Math.min(0.5, bay * 0.13);
        ink(trim, x - shutter - 0.08, y, shutter, height);
        ink(trim, x + width + 0.08, y, shutter, height);
      }
      if (close) {
        ink("#fff5d5bf", x - 0.1, y - 0.045, width + 0.2, 0.05);
        if (wide) ink("#f5ead393", x, y + height * 0.72, width, 0.045);
      }
    }
    if (balcony) {
      ink("#f6e5c8", 0, floor + 0.08, length, 0.15);
      ink(trim, 0, floor + 0.34, length, 0.055);
      if (close) for (let j = 0.25; j < length; j += 0.7) ink(trim, j, floor + 0.2, 0.055, 0.16);
    }
  }

  if (gateMetres == null) return;
  const x = gateMetres - opening / 2;
  ink(glass, x, 0, opening, 0.76);
  if (detailed) {
    ink(trim, x + 0.08, 0.025, opening - 0.16, 0.62);
    ink("#ffedc688", x + 0.08, 0.48, opening - 0.16, 0.14);
    if (publicHall || apartments || court) ink("#f1e4ca", gateMetres - 0.04, 0, 0.08, 0.64);
  }
  const shop = feature === "awning";
  const span = shop ? length : opening + 0.76,
    start = shop ? 0 : gateMetres - span / 2;
  ink("#3d342a66", start, 0.61, span, 0.17);
  ink(trim, start, 0.73, span, 0.15);
  if (shop && detailed) for (let j = 0.38; j < length; j += 0.76) ink("#ffedca", j, 0.73, 0.38, 0.15);
}

// Work in the first edge's coordinate system so detail rotates with the
// footprint. The roof clip keeps even recessed corners inside the plan.
export function urbanRoof(ctx, item, p, scale) {
  const { form, material, use, profile, i, floors } = item;
  if (p.length < 4 || use === "store") return;
  const flat = form === "flat";
  if (!flat && (scale < 4 || p.length !== 4)) return;
  const [x, y] = p[0],
    dx = p[1][0] - x,
    dy = p[1][1] - y;
  const edge = Math.hypot(dx, dy),
    width = edge / scale;
  if (width < 3.5) return;
  const [u, v] = p.at(-1);
  const side = (dx * (v - y) - dy * (u - x)) / edge / scale;
  const depth = Math.abs(side);
  if (depth < 3.5) return;
  const a = (scale * dx) / edge,
    b = (scale * dy) / edge,
    sign = Math.sign(side);
  ctx.save();
  ctx.transform(a, b, -b * sign, a * sign, x, y);
  if (!flat) {
    // The existing ridge runs down the centre from edge 0 to edge 2.
    ctx.fillStyle = "#fff4d532";
    if (material === "tile") {
      for (let j = 0.5; j < width; j += 0.5) ctx.fillRect(j, 0, 0.075, depth);
    } else {
      for (let j = 0.85; j < depth; j += 0.85) ctx.fillRect(0, j, width, 0.085);
    }
    if (profile[2] === "patched") {
      ctx.fillStyle = "#4d534b40";
      ctx.fillRect(0.35, 0.85, 1.3, 1.7);
    }
  } else {
    // A low stair enclosure or open timber shade sits back from the parapet.
    // Leave the central plant area to the tile's solar, tank and vent symbols.
    const shade = profile[1] === "house" || profile[1] === "courtyard house" || i % 4 === 1;
    const occupied = ["solar", "tank", "vent"].includes(profile[2]);
    if ((floors > 2 || i % 3 !== 0) && (!occupied || (p.length === 4 && depth > 8.8))) {
      const w = Math.min(3.2, width * 0.39),
        h = Math.min(1.95, depth * 0.32);
      const left = i % 2 ? 0.65 : width - w - 0.65;
      ctx.fillStyle = "#42372c45";
      ctx.fillRect(left + 0.26, 0.99, w, h);
      ctx.fillStyle = shade ? "#8f7358" : "#ae9f89";
      ctx.fillRect(left, 0.7, w, h);
      ctx.fillStyle = "#f3e7d0";
      if (shade) {
        for (let j = 0; j < w; j += 0.43) ctx.fillRect(left + j, 0.7, 0.19, h);
      } else ctx.fillRect(left, 0.7, w - 0.11, h - 0.17);
    }
    if (scale >= 4 && depth > 6) {
      ctx.fillStyle = "#604d3624";
      ctx.fillRect(0.32, depth - 2.05, width - 0.64, 0.09);
    }
  }
  ctx.restore();
}

// Use integer centimetres before projection. A corner is incident to two
// walls, so prefer the outer normal pointing towards the gate. The drawing
// reverses north and faces walls in clockwise ground order.
export function urbanEntrance(ring, coords) {
  if (!coords) return null;
  let area = 0;
  const n = ring.length;
  for (let i = 0; i < n; i += 2) {
    const j = (i + 2) % n;
    area += ring[i] * ring[j + 1] - ring[i + 1] * ring[j];
  }
  const [x, y, gx = x, gy = y] = coords;
  let best = -Infinity,
    entry = null;
  for (let i = 0; i < n; i += 2) {
    const j = (i + 2) % n;
    const a = area > 0 ? j : i,
      b = area > 0 ? i : j;
    const dx = ring[b] - ring[a],
      dy = ring[b + 1] - ring[a + 1];
    const length = Math.hypot(dx, dy);
    if (!length) continue;
    const u = Math.min(1, Math.max(0, ((x - ring[a]) * dx + (y - ring[a + 1]) * dy) / (dx * dx + dy * dy)));
    const distance = Math.hypot(x - ring[a] - u * dx, y - ring[a + 1] - u * dy);
    if (distance > 12) continue;
    const normal = (dx * (gy - y) - dy * (gx - x)) / length;
    if (normal > best) {
      best = normal;
      entry = [a / 2, b / 2, (u * length) / 100];
    }
  }
  return entry;
}
