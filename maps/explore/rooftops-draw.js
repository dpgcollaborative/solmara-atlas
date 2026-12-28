function rooftopDetails(d, item, roof, up) {
  if (scale < 0.85 || item.use === "store" || item.i === d.fabric.quay?.hall) return;
  const frame = rooftopFrame(item.points, up, scale);
  if (!frame || Math.min(frame.width, frame.depth) * scale < 10) return;
  ctx.save();
  ctx.clip(roof);
  if (scale > 3.1 && ["solar", "tank", "vent"].includes(item.profile[2])) {
    // Match cityRoof's vertex mean, including on an L-shaped house.
    let x = 0,
      y = 0;
    for (const [px, py] of item.points) {
      x += px;
      y += py;
    }
    const a = x / item.points.length + up[0],
      b = y / item.points.length + up[1];
    const pad = (item.profile[2] === "solar" ? 3 : 1.7) * scale;
    const span = (frame.width + frame.depth) * scale;
    ctx.beginPath();
    ctx.rect(a - span, b - span, 2 * span, 2 * span);
    ctx.rect(a - pad, b - pad, 2 * pad, 2 * pad);
    ctx.clip("evenodd");
  }
  ctx.transform(...frame.transform);
  if (item.form === "flat") terraceInk(item, frame);
  else pitchedInk(item, frame);
  ctx.restore();
}

function terraceInk(item, { width: w, depth: h, shadow: [sx, sy] }) {
  const block = Math.min(w, h) > 12;
  if (item.points.length === 4 && (block || scale > 3.3)) {
    const inset = block ? 0.7 : 0.42;
    ctx.lineWidth = block ? 0.34 : 0.19;
    ctx.strokeStyle = "#493c324a";
    ctx.strokeRect(inset + sx * 0.27, inset + sy * 0.27, w - 2 * inset, h - 2 * inset);
    ctx.strokeStyle = night ? "#fff0c480" : "#fff8ded1";
    ctx.strokeRect(inset, inset, w - 2 * inset, h - 2 * inset);
  }
  if (!block || item.lit) return;
  // A small number of slab joints, with a warmer edge catching the light.
  const divisions = Math.min(5, Math.round(h / (7 + (item.i % 3))));
  if (scale > 1.65) {
    for (let j = 1; j < divisions; j++) {
      const y = (h * j) / divisions;
      ctx.fillStyle = "#69574535";
      ctx.fillRect(1, y, w - 2, 0.14);
      ctx.fillStyle = "#fff6e239";
      ctx.fillRect(1, y + 0.14, w - 2, 0.14);
    }
  }
  for (const [x, y, width, height, kind] of terracePlan(item, w, h)) {
    // The projected depth of a short enclosure follows the viewer's sun.
    const rise = kind === "plant" ? 0.55 : 1.23;
    ctx.fillStyle = "#352d2561";
    ctx.fillRect(x + sx * rise, y + sy * rise, width, height);
    ctx.fillStyle = night ? "#746352" : "#9c8366";
    ctx.fillRect(x + sx * 0.49, y + sy * 0.49, width, height);
    ctx.fillStyle = kind === "shade" ? "#ad906d" : "#faf0d7";
    ctx.fillRect(x, y, width, height);
    if (kind === "shade") {
      const n = Math.ceil(width / 0.76);
      ctx.fillStyle = "#ffedc8";
      for (let i = 0; i < n; i++) ctx.fillRect(x + (i * width) / n, y, (width * 0.49) / n, height);
      ctx.fillStyle = item.materials.trim;
      ctx.fillRect(x - 0.1, y + height - 0.2, width + 0.2, 0.25);
    } else if (kind === "plant") {
      for (const u of [0.94, 2.76]) {
        ctx.fillStyle = "#65726f";
        ctx.beginPath();
        ctx.arc(x + u, y + height / 2, 0.68, 0, Math.PI * 2);
        ctx.fill();
        if (scale > 3.2) {
          ctx.fillStyle = "#dddfcc";
          ctx.fillRect(x + u - 0.17, y + height / 2 - 0.17, 0.34, 0.34);
        }
      }
    } else {
      ctx.fillStyle = "#d5c7ac";
      ctx.fillRect(x + 0.34, y + 0.34, width - 0.68, height - 0.68);
      ctx.fillStyle = "#fff9ec";
      ctx.fillRect(x + 0.6, y + 0.6, width - 1.2, height - 1.2);
    }
  }
}

function pitchedInk(item, { width: w, depth: h }) {
  const hip = item.form === "hip",
    half = w / 2;
  const start = hip ? h * 0.25 : 0,
    end = h - start;
  const irregular = item.points.length !== 4;
  if (irregular) {
    ctx.fillStyle = "#fff0ce2e";
    ctx.fillRect(0, 0, half, h);
    ctx.fillStyle = "#32413e33";
    ctx.fillRect(half, 0, half, h);
  }
  if (scale >= 2.2 && (irregular || scale < 4) && item.material !== "thatch") {
    // At higher zoom urbanRoof already supplies the fine sheet and tile
    // pattern on rectangular plans. Keep the intermediate texture coarser.
    const tile = item.material === "tile";
    ctx.fillStyle = "#fff1ce3b";
    for (let j = 1.1; j < (tile ? w : h) - 0.3; j += tile ? 1.08 : 1.7) {
      if (tile) ctx.fillRect(j, 0, 0.13, h);
      else ctx.fillRect(0, j, w, 0.13);
    }
  }
  if (scale < 1.3) return;
  ctx.beginPath();
  ctx.moveTo(half, start);
  ctx.lineTo(half, end);
  if (hip) {
    for (const x of [0, w]) {
      ctx.moveTo(x, 0);
      ctx.lineTo(half, start);
      ctx.moveTo(x, h);
      ctx.lineTo(half, end);
    }
  }
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#37281455";
  ctx.lineWidth = Math.max(0.27, 1.12 / scale);
  ctx.stroke();
  ctx.strokeStyle = night ? "#ffedc182" : "#fff2c8bc";
  ctx.lineWidth = Math.max(0.15, 0.64 / scale);
  ctx.stroke();
}
