// The projected chart is already in metres to two decimal places. Encode
// signed centimetre deltas as printable polyline varints, restarting per line.
export function encodeLines(overview) {
  function encode(xy) {
    let text = "";
    function delta(value, previous) {
      const cm = Math.round(value * 100);
      if (!Number.isSafeInteger(cm) || cm / 100 !== value) throw new Error("Expected centimetre precision");
      const change = cm - previous;
      let n = change < 0 ? -2 * change - 1 : 2 * change;
      while (n >= 32) {
        text += String.fromCharCode(63 + 32 + (n % 32));
        n = Math.floor(n / 32);
      }
      text += String.fromCharCode(63 + n);
      return cm;
    }
    let x = 0;
    let y = 0;
    for (const point of xy) {
      if (point.length !== 2) throw new Error("Expected a 2D chart point");
      x = delta(point[0], x);
      y = delta(point[1], y);
    }
    return text;
  }
  for (const layer of ["islands", "contours", "rivers", "roads", "lakes"]) {
    for (const line of overview[layer] ?? []) line.xy = encode(line.xy);
  }
  return overview;
}

// Included verbatim in the offline viewer. Legacy tiles contain point arrays.
export function decodeLines(overview) {
  function points(text) {
    let i = 0;
    function delta() {
      let n = 0;
      let scale = 1;
      while (i < text.length) {
        const digit = text.charCodeAt(i++) - 63;
        if (digit < 0 || digit > 63) break;
        n += (digit % 32) * scale;
        if (digit < 32) return n % 2 ? -(n + 1) / 2 : n / 2;
        scale *= 32;
      }
      throw new Error("Invalid chart line");
    }
    const xy = [];
    let x = 0;
    let y = 0;
    while (i < text.length) {
      x += delta();
      y += delta();
      xy.push([x / 100, y / 100]);
    }
    return xy;
  }
  for (const layer of ["islands", "contours", "rivers", "roads", "lakes"]) {
    for (const line of overview[layer] ?? []) {
      if (typeof line.xy === "string") line.xy = points(line.xy);
    }
  }
  return overview;
}
