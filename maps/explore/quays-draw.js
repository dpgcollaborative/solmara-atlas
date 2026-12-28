// cityGround supplies the metre transform. Cache only immutable outlines
// on the current tile. Ink, shade and detail depend on palette and zoom.
function drawQuay(d, geo) {
  const q = d.fabric.quay;
  if (!q || scale < 0.065) return;
  const [x, y] = q.centre,
    r = q.boats ? 155 : 74;
  if (!visible([x - r, y - r, x + r, y + r])) return;
  if (!geo.quay) {
    const apron = path(q.apron);
    apron.closePath();
    const walks = (q.walks || []).map((p) => {
      const line = new Path2D();
      for (let i = 0; i < p.length; i += 2) line.lineTo(p[i] - originX, originY - p[i + 1]);
      return line;
    });
    geo.quay = { apron, walks };
  }
  ctx.save();
  ctx.setLineDash([]);
  ctx.lineJoin = "round";
  const { apron, walks } = geo.quay;
  paint(apron, q.boats ? (night ? "#81796d" : "#c8c0ab") : night ? "#aa8566" : "#efd4a7");
  ink(apron, night ? "#574e42" : "#aa9576", Math.max(0.6, scale * 0.48));
  ctx.save();
  ctx.clip(apron);
  ctx.translate(x - originX, originY - y);
  if (q.axis) ctx.transform(q.axis[0], -q.axis[1], -q.axis[1], -q.axis[0], 0, 0);
  if (scale > 1.15 && q.boats) {
    for (let i = 0; i < 80; i++) {
      const u = 131 * Math.sin(i * 119) - 18;
      const v = 33 * Math.cos(i * 17);
      quayRect(u, v, 3 + (i % 8), 1 + (i % 6), i % 2 ? "#53463112" : "#ffefc818");
    }
  }
  if (scale > 0.65) {
    // Expansion joints on the wharf, inlaid bands around the market.
    const spacing = q.boats ? 7 : 6;
    for (let i = -84; i < 84; i += spacing) {
      quayRect(i, -60, 0.14, 120, "#72513435");
      quayRect(-84, i, 168, 0.14, "#72513435");
    }
  }
  ctx.restore();
  for (const p of walks) {
    ink(p, night ? "#68533d" : "#b28560", 3.5 * scale);
    ink(p, night ? "#d6c29f" : "#fff3d3", 2.95 * scale);
  }
  ctx.translate(x - originX, originY - y);
  if (q.boats) {
    // Local x runs along the coast, positive y points out to sea.
    ctx.transform(q.axis[0], -q.axis[1], -q.axis[1], -q.axis[0], 0, 0);
    quayPort(q);
  } else quayMarket(q);
  if (scale > 1.1) quayActivity(q);
  if (q.shade) {
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    villageCanopy({ fabric: { trees: q.shade } });
  }
  ctx.restore();
}

function quayRect(x, y, w, h, tone) {
  ctx.fillStyle = tone;
  ctx.fillRect(x, y, w, h);
}

function quayLine(tone, w, ...xy) {
  ctx.beginPath();
  ctx.moveTo(xy[0], xy[1]);
  for (let i = 2; i < xy.length; i += 2) ctx.lineTo(xy[i], xy[i + 1]);
  ctx.strokeStyle = tone;
  ctx.lineWidth = w;
  ctx.stroke();
}

function quayDisc(x, y, radius, tone) {
  ctx.fillStyle = tone;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
}

function quayMarket(q) {
  const shades = night
    ? ["#a54733", "#d59930", "#107875", "#c65c42", "#80688a", "#607736"]
    : ["#ce4833", "#f0ac21", "#118982", "#e86340", "#83619a", "#6e963a"];
  if (scale > 0.45) {
    for (const [e, n, r] of q.shade) {
      const x = e - q.centre[0],
        y = q.centre[1] - n;
      quayDisc(x, y, r, "#9d704b");
      quayDisc(x, y, r - 0.24, "#f7e7b5");
      quayDisc(x, y, r - 0.63, "#6a713b");
    }
    for (const x of [-35, 35]) quayRect(x, -50, 0.45, 100, "#a1523799");
    for (const y of [-50, 50]) quayRect(-35, y, 70, 0.45, "#a1523799");
    // Tiled rosettes at the ends of the produce aisles.
    for (const [x, y] of [
      [0, 37],
      [0, -42],
      [-26, 26],
    ]) {
      quayDisc(x, y, 3.4, "#a75d40");
      quayDisc(x, y, 3.05, "#fff1c8");
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        quayDisc(x + 1.94 * Math.cos(a), y + 1.94 * Math.sin(a), 0.62, i % 2 ? "#46968b" : "#c47539");
      }
      quayDisc(x, y, 0.9, "#a85032");
    }
  }
  for (const [i, [x, y, turn]] of q.stalls.entries()) {
    const tone = shades[(Math.floor(i / 3) + (i % 2) * 2) % shades.length];
    if (scale < 0.7) {
      quayRect(x - 2.3, y - 2, 4.6, 4, tone);
      continue;
    }
    ctx.save();
    ctx.translate(x, y);
    const angle = (turn * Math.PI) / 2 + 0.09 * Math.sin(i * 41);
    const open = i % 7 === 4 || i % 11 === 3;
    if (!open) quayRect(-1.5, -1.12, 4.2, 4, "#54301e63");
    ctx.rotate(angle);
    if (open) {
      // Open tables stand between the larger canopies. Woven baskets
      // occupy the back of the pitch, fruit boxes face the aisle.
      quayRect(-1.55, -1.55, 3.25, 2.6, "#78532e");
      quayRect(-1.44, -1.45, 3.04, 2.23, "#eeb66b");
      for (let k = 0; k < 6; k++) {
        const x = (k % 3) - 0.94,
          y = k < 3 ? -0.91 : 0.15;
        quayDisc(x, y, 0.53, "#966038");
        quayDisc(x, y, 0.4, k < 3 ? "#848d2e" : "#ad462a");
        quayDisc(x - 0.11, y - 0.12, 0.19, "#f4ce51");
      }
    } else if (i % 5 === 1) {
      // Segmented parasols in between the rows of striped canvas.
      for (let j = 0; j < 8; j++) {
        ctx.beginPath();
        ctx.moveTo(0, -0.46);
        ctx.arc(0, -0.46, 1.93, (j * Math.PI) / 4, ((j + 1) * Math.PI) / 4);
        ctx.fillStyle = j % 2 ? tone : "#fff3c9";
        ctx.fill();
      }
      quayDisc(0, -0.46, 0.28, "#795135");
    } else {
      quayRect(-2, -1.84, 4, 3.15, tone);
      if (scale > 1.55 && i % 4 !== 2)
        for (let j = -1.42; j < 2; j += 1.14) quayRect(j, -1.84, 0.54, 3.15, "#fff4d9");
      quayRect(-2, -0.38, 4, 1.69, "#57302538");
      quayRect(-2, -0.45, 4, 0.2, "#fff9e090");
      quayRect(-2, 1.05, 4, 0.26, "#552f247a");
    }
    if (scale > 1.55) {
      quayRect(-1.57, 1.32, 3.14, 0.91, "#794327");
      const fruit = ["#9ec242", "#fcce3b", "#f1572e", "#6da544"];
      for (let k = 0; k < 3; k++) {
        const left = k - 1.39;
        quayRect(left, 1.42, 0.86, 0.69, fruit[(k + i) % fruit.length]);
        if (scale > 3.2) {
          quayDisc(left + 0.24, 1.62, 0.16, "#fff4ab");
          quayDisc(left + 0.61, 1.9, 0.21, "#58341270");
        }
      }
    }
    ctx.restore();
  }
}

// CSS pixels here. The hall has one A4 roof, even with two different doors.
function quayRoof(d, item, roof, [dx, dy]) {
  const q = d.fabric.quay;
  if (!q || q.hall !== item.i || scale < 0.2) return;
  ctx.save();
  ctx.clip(roof);
  ctx.translate(item.sx + dx, item.sy + dy);
  ctx.scale(scale, scale);
  quayRect(-13, -18, 13, 36, night ? "#ab5439" : "#dc7342");
  quayRect(0, -18, 13, 36, night ? "#783422" : "#a94e32");
  if (scale > 1.3) {
    for (let y = -17; y < 18; y += 0.85) quayRect(-13, y, 26, 0.16, "#52281c55");
    for (let x = -12; x < 13; x += 3) quayRect(x, -18, 0.15, 36, "#ffbd7780");
  }
  // Raised ridge ventilator, with pairs of glazed strips on both slopes.
  quayRect(-2.2, -15.5, 5.2, 32, "#5e3028ae");
  quayRect(-2.15, -16, 4.3, 32, "#ffc084");
  quayRect(0, -16, 2.15, 32, "#b95732");
  for (let y = -13; y < 14; y += 6.5) {
    for (const x of [-9, 6]) {
      quayRect(x, y - 1.15, 3, 2.3, "#713728");
      quayRect(x, y - 0.86, 2.8, 1.67, night ? "#6d938c" : "#9ed6cd");
      if (scale > 2) quayRect(x + 1.3, y - 0.86, 0.25, 1.67, "#fff2c9");
    }
  }
  ctx.restore();
  if (item.lit) ink(roof, "#983913", 2.1);
}

function quayContainer(x, y, i) {
  const tones = night
    ? ["#953e29", "#46767e", "#c5bca4", "#d7882a", "#2b596e", "#7f9a67"]
    : ["#ce5737", "#39878a", "#f3eee1", "#e79a28", "#366487", "#91a965"];
  quayRect(x - 3.1, y - 1.27, 6.3, 2.67, "#1f333aa6");
  quayRect(x - 3, y - 1.19, 6, 2.38, tones[i % tones.length]);
  if (scale > 1.4) {
    quayRect(x - 3, y + 0.88, 6, 0.25, "#ffebbaab");
    quayRect(x + 2.62, y - 1.17, 0.37, 2.34, "#1b394761");
    if (scale > 3) for (let a = -2.5; a < 2.5; a += 0.61) quayRect(x + a, y - 1, 0.19, 1.86, "#27312740");
  }
}

function quayPort(q) {
  const steel = "#213e48";
  if (scale > 0.54) {
    // Reflected light in short broken ripples. All vessels are moored.
    for (let i = 1; i < 150; i++) {
      const x = -22 + 105 * Math.sin(i * 21),
        y = 1.8 + ((i * 11.1) % 55);
      const len = 1.2 + (i % 5);
      const light = night ? "#a3f3ed55" : "#ffffffaf";
      quayLine(i % 4 ? light : "#386a7e44", 0.18 + (i % 4) * 0.08, x, y, x + len, y + 0.46);
      if (i % 3 === 1) quayLine(light, 0.25, x + 1, y + 1, x + len * 0.8, y + 1.3);
    }
    for (const [x, y, length, beam] of q.boats) {
      for (let j = 0; j < length; j += 3) {
        const u = x + j - length / 2;
        const v = y + beam / 2 + 1.1 + Math.sin(j * 3);
        quayLine("#efffffd6", 0.48, u, v, u + 2.3, v + 0.2);
      }
    }
    for (const y of [-12.5, -31.4]) quayRect(40, y, 29, 0.24, "#fff3c9");
  }
  for (const [x, y] of q.cargo) quayRect(x - 2, y - 0.1, 6.2, 2.7, "#322e3254");
  for (const [i, [x, y]] of q.cargo.entries()) quayContainer(x, y, i * 5 + Math.floor(i / 3));
  for (const [i, [x, y, length, beam]] of q.boats.entries()) {
    if (scale < 0.16 && i > 1) continue;
    ctx.save();
    ctx.translate(x, y);
    const l = length / 2,
      b = beam / 2;
    if (scale > 0.5) {
      for (const side of [-1, 1])
        quayLine("#445052", 0.24, side * l * 0.78, -b * 0.68, side * (l + 2), -y - 1.5);
    }
    // Rounded stern, straight parallel midbody, tapered bow.
    ctx.beginPath();
    ctx.moveTo(-l, b * 0.65);
    ctx.quadraticCurveTo(-l, b, -l + b, b);
    ctx.lineTo(l * 0.6, b);
    ctx.quadraticCurveTo(l * 0.89, b, l, 0);
    ctx.quadraticCurveTo(l * 0.89, -b, l * 0.6, -b);
    ctx.lineTo(-l + b, -b);
    ctx.quadraticCurveTo(-l, -b, -l, -b * 0.65);
    ctx.closePath();
    ctx.strokeStyle = "#15526855";
    ctx.lineWidth = i ? 1.9 : 3.6;
    ctx.stroke();
    ctx.fillStyle = i === 1 ? "#be4f34" : i ? "#ba763c" : "#4c7978";
    ctx.fill();
    ctx.strokeStyle = steel;
    ctx.lineWidth = i ? 0.67 : 1.45;
    ctx.stroke();
    if (i === 0) {
      for (let j = 0; j < 5; j++) {
        for (let k = 0; k < 10; k++) {
          if ((k === 9 && (j === 0 || j === 4)) || (j === 3 && k === 4)) continue;
          const stack = (k * 17 + j * 7 + Math.floor(j * k * 0.7)) % 6;
          quayContainer(-27.5 + 6.6 * k, (j - 2) * 2.83, stack);
        }
      }
      for (const side of [-1, 1]) quayRect(-45, side * 7.8, 77, 0.25, "#fff8d5");
      quayRect(-45, -6.8, 13, 14.2, "#223c4c");
      quayRect(-45, -6.6, 11.6, 13.2, "#f5f1da");
      quayRect(-40, -7.5, 4.7, 15, "#fffef3");
      quayRect(-36.6, -6.7, 0.92, 13.4, "#25434d");
      quayRect(-43.8, -2, 3, 4, "#d05432");
      quayDisc(-42.6, 0, 1.12, steel);
      quayDisc(-38.8, 0, 0.91, "#c8bb9f");
      quayRect(-39.1, -3.1, 0.6, 6.2, steel);
      for (const k of [-1, 1]) {
        quayDisc(39, 2.6 * k, 1.36, steel);
        quayDisc(39, 2.6 * k, 0.85, "#adbcab");
      }
      quayLine("#f6e8ac", 0.62, 42, -1, 45, 0, 42, 1);
    } else {
      quayRect(-0.2 * l, -0.65 * b, l * 0.78, b * 1.3, "#fff8dd");
      quayRect(l * 0.35, -0.55 * b, l * 0.14, b * 1.1, steel);
      quayDisc(-l * 0.55, 0, 0.46 * b, steel);
      if (i === 1)
        for (const side of [-1, 1]) for (let a = -8; a <= 6; a += 3.5) quayDisc(a, side * b, 0.72, "#1a3033");
    }
    ctx.restore();
  }
  for (const x of q.cranes) {
    ctx.save();
    ctx.translate(x, -6.5);
    // Mobile lattice cranes. A steel slewing ring, paired girders and a
    // white cab distinguish them even at the neighbourhood zoom.
    quayRect(-2.6, -3.2, 5.2, 6.4, steel);
    quayDisc(0, 0, 2.55, "#f1a527");
    ctx.rotate(x < 0 ? -0.42 : 0.39);
    quayRect(1, -2.8, 3, 29.5, "#102e3547");
    quayRect(-2.1, -3, 4.2, 5.6, "#a85719");
    const reach = x < 0 ? 23 : 19;
    quayRect(-1.6, -2, 3.2, reach + 2, steel);
    for (const a of [-1.4, 0.6]) quayRect(a, -2, 0.8, reach + 2, "#ffb322");
    if (scale > 0.65) {
      for (let y = 0; y < reach - 1.6; y += 1.8)
        quayLine("#ffe07a", 0.42, -0.94, y, 0.94, y + 0.9, -0.94, y + 1.8);
      quayRect(-2.3, -0.6, 1.84, 2.7, "#fff9e0");
      quayRect(-2.25, 1.33, 1.72, 0.63, "#385364");
    }
    quayRect(-1.9, reach - 0.95, 3.8, 1.54, "#ef6932");
    ctx.restore();
  }
}

// Paint the cap after road casing so the streets stop at the edge of the
// existing chart. The final few metres of pavement pick up the quay colour.
function quayEdge(d) {
  const q = d.fabric.quay;
  if (!q?.boats || scale < 0.065) return;
  const [x, y] = q.centre;
  if (!visible([x - 155, y - 155, x + 155, y + 155])) return;
  ctx.save();
  ctx.translate(x - originX, originY - y);
  ctx.transform(q.axis[0], -q.axis[1], -q.axis[1], -q.axis[0], 0, 0);
  quayRect(-125, -1.3, 202, 1.5, "#213e48");
  quayRect(-125, -1.4, 202, 0.48, "#ffefba");
  if (scale > 0.54) {
    for (const end of [-17, 21, 59]) {
      // The centre-lines meet the apron at different angles.
      const offset = end === -17 ? 5 : end === 21 ? -3 : 1;
      const start = end === 59 ? -5 : -1.4;
      for (let i = 0; i < 6; i++)
        quayRect(
          end + (offset * i) / 6 - 3.8,
          start - 0.75 * i,
          7.6,
          0.76,
          night ? "#81796d86" : "#c8c0ab86"
        );
      for (let j = -3; j < 3; j += 1.2) {
        const a = end + j;
        quayLine("#ae7130", 0.42, a, start - 0.2, a + 0.83, start - 1.54);
      }
    }
    for (let x = -123; x < 77; x += 8) {
      quayRect(x, -0.5, 2.1, 1.32, "#152f39");
      quayDisc(x + 1, -1.9, 0.65, "#323c3e");
      quayDisc(x + 1, -1.66, 0.45, "#f4b334");
    }
    for (let x = -47; x < 75; x += 4) quayRect(x, -1.25, 2, 0.39, "#d7781e");
  }
  ctx.restore();
}

function quayActivity(q) {
  const shirts = ["#245678", "#aa4229", "#247975", "#e7a838", "#813c50", "#fcf4d0"];
  for (const [i, [x, y, , kind]] of q.activity.entries()) {
    ctx.save();
    ctx.translate(x, y);
    const steel = "#253842";
    if (kind === "person") {
      // Keep people upright in the map projection, including the rotated jetty.
      if (q.axis) ctx.transform(q.axis[0], -q.axis[1], -q.axis[1], -q.axis[0], 0, 0);
      const shirt = q.boats ? "#ff8c17" : shirts[(i * 13 + Math.floor(i / 5)) % shirts.length];
      quayLine("#43291d66", 0.63, 0, 0.43, 0.86, 1.08);
      quayRect(-0.26, 0.08, 0.5, 0.54, steel);
      quayDisc(0, -0.03, 0.46, shirt);
      quayDisc(-0.06, -0.37, 0.29, q.boats || i % 7 === 0 ? "#fff6be" : "#42291b");
      if (scale > 3 && i % 3) quayDisc(0.47, 0.15, 0.24, i % 2 ? "#f8ca6c" : "#a27442");
    } else if (kind === "cart" || kind === "pallet") {
      if (kind === "cart") {
        ctx.rotate(i * 1.35);
        quayRect(-0.58, -1.72, 0.14, 1.1, steel);
        quayRect(0.45, -1.72, 0.14, 1.1, steel);
        for (const side of [-1, 1]) quayRect(side * 0.98 - 0.15, -0.48, 0.32, 1.05, steel);
      }
      quayRect(-0.5, -0.55, 1.98, 1.97, "#4e331757");
      quayRect(-0.93, -0.94, 1.86, 1.88, "#754426");
      for (let k = 0; k < 4; k++)
        quayRect(
          -0.79 + (k % 2) * 0.83,
          -0.8 + (k >> 1) * 0.83,
          0.72,
          0.72,
          q.boats ? "#ecb56e" : ["#f1bc35", "#ae4227", "#97b636", "#ec793a"][k]
        );
    } else if (kind === "truck") {
      quayRect(-3.2, -0.6, 8, 2.5, "#443c3857");
      quayRect(-4, -1.19, 8, 2.38, steel);
      quayRect(-4, -1.1, 5.2, 2.2, "#c65c2c");
      for (let j = 0; j < 5; j++) quayRect(-3.8 + j, -0.9, 0.84, 1.8, "#e29c5d");
      quayRect(1.7, -1.16, 2.23, 2.32, "#fff8de");
      quayRect(3.2, -1.12, 0.44, 2.24, "#44656c");
    } else if (kind === "forklift") {
      for (const side of [-1, 1]) quayRect(side * 0.53 - 0.15, 0.5, 0.3, 1.78, steel);
      quayRect(-1.25, -1.55, 2.5, 2.76, steel);
      quayRect(-1.02, -1.9, 2.04, 2.6, "#f9a32d");
      quayRect(-0.8, -0.81, 1.6, 0.95, steel);
      quayRect(-0.58, -0.69, 1.16, 0.48, "#e3d8ad");
    }
    ctx.restore();
  }
}
