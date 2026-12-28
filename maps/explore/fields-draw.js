// Subdivide along existing cross sections. Each pair of neighbouring
// beds then shares its bank exactly even when the hillside bends sharply.
function fieldBeds(points, hill, seed) {
  const beds = [];
  const half = points.length / 2;
  for (let first = 0; first < half - 1; ) {
    const length = (hill ? 4 : 2) + (seed % 3);
    const last = first + length + 2 >= half ? half - 1 : first + length;
    beds.push([
      ...points.slice(first, last + 1),
      ...points.slice(points.length - 1 - last, points.length - first),
    ]);
    first = last;
    seed = (seed * 17 + 3) % 89;
  }
  return beds;
}

// Return a contour at fraction t of the bed width, on its way uphill.
function fieldContour(points, t) {
  return points.slice(0, points.length / 2).map(([x, y], i) => {
    const [e, n] = points.at(-1 - i);
    return [x + t * (e - x), y + t * (n - y)];
  });
}

function fieldGeometry(d, fields) {
  const plots = fields.strips.map(([tone, ring, arm], i) => {
    const points = cityMetres(d, ring);
    const area = path(points);
    area.closePath();
    const edge = path(fieldContour(points, 0));
    const beds = fieldBeds(points, fields.hill, i).map((part, j) => {
      const face = path(part);
      face.closePath();
      const stage = j ? (tone + 1 + ((i * 11 + j * 7) % 5)) % 6 : tone;
      return { points: part, face, stage };
    });
    return { beds, edge, area, arm, bounds: boundsOf(points) };
  });
  const channels = fields.channels.map((line) => {
    const points = cityMetres(d, line);
    const gates = new Path2D();
    for (let i = 1; i < points.length; i += 3) {
      const [x, y] = points[i - 1],
        [e, n] = points[i];
      const k = 1.95 / Math.hypot(e - x, n - y);
      const dx = (n - y) * k,
        dy = (x - e) * k;
      const a = (x + e) / 2,
        b = (y + n) / 2;
      gates.addPath(
        path([
          [a - dx, b - dy],
          [a + dx, b + dy],
        ])
      );
    }
    return { ditch: path(points), gates, bounds: boundsOf(points) };
  });
  const ponds = fields.ponds.map((ring) => {
    const points = cityMetres(d, ring);
    const area = path(points);
    area.closePath();
    return { area, bounds: boundsOf(points) };
  });
  return { plots, channels, ponds };
}

function fieldDetails(bed, hill, flooded) {
  const { points, stage } = bed;
  const rows = new Path2D();
  const i = Math.floor(points.length / 4);
  const [x, y] = points[i],
    [u, v] = points.at(-1 - i);
  const n = Math.max(2, Math.floor(Math.hypot(x - u, y - v) / (flooded ? 2.45 : stage === 3 ? 1.95 : 1.28)));
  for (let j = 1; j < n; j++) rows.addPath(path(fieldContour(points, j / n)));
  const shadow = path([...fieldContour(points, 1), ...fieldContour(points, hill ? 0.76 : 0.91).reverse()]);
  shadow.closePath();
  const light = path([...fieldContour(points, 0.03), ...fieldContour(points, hill ? 0.21 : 0.16).reverse()]);
  light.closePath();
  return { rows, shadow, light };
}

function drawFields(d, geo) {
  const fields = d.fabric.fields;
  if (!fields) return;
  const { hill } = fields;
  geo.fields ??= fieldGeometry(d, fields);
  const palette = hill
    ? night
      ? ["#92a93a", "#547d34", "#bf9a44", "#478046", "#a8b955", "#a66b40"]
      : ["#a6c85a", "#81a647", "#ddbb51", "#629959", "#c5cf69", "#c38f5b"]
    : night
      ? ["#5d9c99", "#77ad91", "#95ae36", "#4d803f", "#c9a949", "#988645"]
      : ["#83c3bd", "#99c9a4", "#b2cb56", "#7bb656", "#e7c654", "#c1a864"];
  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  const plots = geo.fields.plots.filter((p) => visible(p.bounds));
  // Join adjoining fields with a continuous grassy verge behind the walls.
  if (scale >= 0.2)
    for (const { area } of plots) {
      ink(area, hill ? "#2d4f3094" : "#74944280", 4.7 * scale);
      ink(area, hill ? "#415a30" : "#989353", 3.1 * scale);
    }
  for (const { area, beds } of plots) {
    for (const bed of beds) {
      const { face, stage } = bed;
      const flooded = !hill && stage < 2;
      paint(face, palette[stage]);
      if (scale >= 0.44) {
        bed.detail ??= fieldDetails(bed, hill, flooded);
        const { shadow, light, rows } = bed.detail;
        paint(shadow, hill ? "#18371e50" : "#1548333f");
        paint(light, flooded ? "#cdffef55" : "#fff48242");
        if (scale >= 0.78) {
          if (flooded) {
            ink(rows, "#efffffab", 0.28 * scale, [1.9 * scale, 4.7 * scale, 0.7 * scale, 3.2 * scale]);
            if (stage === 1) ink(rows, "#476c35bd", 0.51 * scale, [0.2 * scale, 0.95 * scale]);
          } else {
            ink(rows, stage === 5 ? "#7c41285e" : "#25441b4f", scale * 0.67);
            if (scale > 1.7) ink(rows, "#fff9b45c", scale * 0.34, [scale * 0.32, scale * 0.64]);
          }
        }
      }
      if (scale >= 0.23) ink(face, hill ? "#535b2d" : "#897339", scale * (hill ? 0.93 : 1.33));
      if (scale >= 0.65) ink(face, hill ? "#bfd06e" : "#e6c775", scale * (hill ? 0.38 : 0.62));
    }
    if (!hill) ink(area, night ? "#615329a9" : "#b9aa67ba", Math.max(0.3, 1.1 * scale));
  }
  // Draw all the risers last so an uphill bed casts its shadow onto
  // the lower bench. The narrow, interrupted light edge picks out stones.
  for (const { edge, arm } of plots) {
    if (hill) {
      ink(edge, night ? "#102b21d6" : "#263821bb", Math.max(0.43, 4.35 * scale));
      if (scale < 0.24) continue;
      ink(edge, night ? "#494839" : "#6c6347", scale * 2.35);
      ink(edge, night ? "#998967" : "#b39f75", scale * 1.28);
      if (scale > 0.85)
        ink(edge, "#fff4cdb8", scale * 0.73, [scale * 0.72, scale * 0.24, scale * 1.42, scale * 0.17]);
    } else if (arm) {
      ink(edge, "#6e7034", Math.max(0.42, 2.1 * scale));
      ink(edge, night ? "#6da4ad" : "#77b6ba", Math.max(0.34, 1.07 * scale));
    }
  }
  for (const { ditch, gates, bounds } of geo.fields.channels) {
    if (!visible(bounds)) continue;
    ink(ditch, night ? "#404725" : "#767441", Math.max(0.89, 3.9 * scale));
    ink(ditch, night ? "#367586" : "#439498", Math.max(0.65, 2.36 * scale));
    if (scale < 0.68) continue;
    ink(ditch, "#d5ffffa6", 0.37 * scale, [3.4 * scale, 1.45 * scale]);
    ink(gates, "#694f34", 1.25 * scale);
    ink(gates, "#e5bd78", 0.74 * scale);
  }
  for (const { area, bounds } of geo.fields.ponds) {
    if (!visible(bounds)) continue;
    ink(area, night ? "#53652f" : "#849543", 3.2 * scale);
    paint(area, night ? "#337887" : "#42999e");
    if (scale >= 0.38) ink(area, "#93e4ccac", 1.3 * scale, [7 * scale, 2.1 * scale]);
  }
  ctx.restore();
}
