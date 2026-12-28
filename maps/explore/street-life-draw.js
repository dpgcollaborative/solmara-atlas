// Static illustrations in the same metre frame as the paving. Directions
// are already in canvas coordinates. Shadows keep the same map bearing.
function drawStreetLife(d) {
  const life = d.fabric.life;
  if (!life?.length || scale < 1.15) return;
  const [west, south, east, north] = box;
  const colours = night
    ? ["#f1d595", "#b55539", "#488286", "#bfc9bf", "#7d95ae", "#d5994c"]
    : ["#ffda78", "#c44b32", "#216e79", "#f7f3df", "#496993", "#e08731"];
  const dark = "#253842",
    glass = night ? "#4c6369" : "#446675";
  function rect(c, x, y, w, h) {
    ctx.fillStyle = c;
    ctx.fillRect(x, y, w, h);
  }
  function oval(c, x, y, w, h) {
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.ellipse(x, y, w, h, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  function vehicle(colour, truck, tone) {
    const half = truck ? 2.73 : 2.04;
    const axle = half - 0.67;
    for (const x of [-axle, axle]) {
      rect(dark, x - 0.34, -1.02, 0.68, 0.35);
      rect(dark, x - 0.34, 0.67, 0.68, 0.35);
    }
    rect(dark, -half, -0.81, 2 * half, 1.69);
    rect(colour, 0.11 - half, -0.85, 2 * half - 0.22, 1.53);
    rect("#fff2c799", 0.15 - half, -0.86, 2 * half - 0.3, 0.14);
    rect("#41212860", 0.12 - half, 0.48, 2 * half - 0.24, 0.31);
    if (truck) {
      // Short cab and an open bed with two ranks of crates.
      rect("#684936", -2.44, -0.71, 3.17, 1.28);
      for (let i = 0; i < 4; i++) {
        const col = (i + tone) % 3 ? "#cd8d4a" : "#95a656";
        rect(col, -2.34 + i * 0.76, -0.63, 0.65, 0.47);
        rect("#dfb269", -2.34 + i * 0.76, -0.04, 0.65, 0.47);
      }
      rect(dark, 0.79, -0.83, 0.14, 1.54);
      rect(glass, 1.77, -0.72, 0.55, 1.25);
      rect("#b5d6d1", 1.77, -0.69, 0.15, 1.13);
    } else {
      rect(dark, -1.37, -0.74, 2.47, 1.3);
      rect(glass, -1.26, -0.68, 2.28, 1.12);
      rect("#b1ced0", 0.63, -0.63, 0.14, 1.03);
      rect(colour, -0.83, -0.64, 1.39, 1.04);
      rect("#ffffff63", -0.83, -0.64, 1.39, 0.26);
    }
    for (const y of [-0.74, 0.31]) {
      rect("#fffacd", half - 0.22, y, 0.22, 0.32);
      rect("#e34931", -half, y, 0.17, 0.32);
    }
  }
  function person(colour, cycle, tone) {
    if (cycle) {
      oval(dark, -0.59, 0, 0.32, 0.1);
      oval(dark, 0.59, 0, 0.32, 0.1);
      rect(dark, -0.45, -0.06, 0.95, 0.12);
      rect(dark, 0.4, -0.32, 0.09, 0.64);
    } else {
      oval(dark, -0.24, -0.11, 0.2, 0.1);
      oval(dark, 0.23, 0.12, 0.19, 0.1);
    }
    oval(dark, 0, 0, 0.25, 0.39);
    oval(colour, 0.01, -0.03, 0.24, 0.34);
    oval(tone % 2 ? "#4b3027" : "#fff3c1", 0.11, 0, 0.18, 0.19);
  }
  for (const [x, y, angle, kind, tone] of life) {
    if (x < west - 4 || x > east + 4 || y < south - 4 || y > north + 4) continue;
    const motor = kind === "car" || kind === "truck";
    if (!motor && scale < 1.8) continue;
    ctx.save();
    ctx.translate(x - originX, originY - y);
    const shadow = night ? "#172c3388" : "#49302263";
    if (motor) {
      ctx.translate(0.35, 0.4);
      ctx.rotate(angle);
      const half = kind === "truck" ? 2.7 : 2;
      rect(shadow, -half, -0.92, 2 * half, 1.84);
      ctx.rotate(-angle);
      ctx.translate(-0.35, -0.4);
    } else oval(shadow, 0.35, 0.39, 0.39, 0.55);
    ctx.rotate(angle);
    if (motor) vehicle(colours[tone], kind === "truck", tone);
    else person(colours[tone], kind === "cycle", tone);
    ctx.restore();
  }
}
