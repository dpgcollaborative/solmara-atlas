// Keep all four studies optional. Only the visible study may refresh the panel.
const climateCache = new Map(),
  climateLoading = new Set(),
  climateErrors = new Set();
const climateMonths = [
  "Full year",
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];
const climateScenarios = { ssp126: "SSP1-2.6", ssp245: "SSP2-4.5", ssp370: "SSP3-7.0", ssp585: "SSP5-8.5" };
let climateView, climateRaster;
function climateKey() {
  return "climate-" + (state.climate === "normals" ? "history" : state.climate);
}
async function loadClimate(key) {
  climateLoading.add(key);
  try {
    const data = await climateData(key);
    if (!data.national || !bySize.every((p) => data.places[p.id])) throw new Error("Missing climate records");
    climateCache.set(key, data);
  } catch {
    climateErrors.add(key);
  } finally {
    climateLoading.delete(key);
  }
  if (state.mode !== "explore" || state.layer !== "climate" || climateKey() !== key) return;
  if (climateErrors.has(key)) return updateClimate();
  // Preserve focus and pointer capture on controls even if a study arrives during a drag.
  $("#climateResult").innerHTML = climateResult();
  drawSoon();
}

function climateSelect(key, title, values) {
  const options = Object.entries(values)
    .map(([v, name]) => `<option value="${v}"${String(state[key]) === v ? " selected" : ""}>${name}</option>`)
    .join("");
  return `<select id="climate-${key}" data-climate="${key}" aria-label="${title}">${options}</select>`;
}
function climateControls() {
  const study = state.climate;
  let html = climateSelect("climate", "Climate study", climateStudies);
  if (study === "coast")
    return (
      '<div class="climateControls">' +
      html +
      climateSelect("sea", "Sea level rise", {
        25: "+25 cm",
        50: "+50 cm",
        100: "+1 m",
        200: "+2 m",
        300: "+3 m",
      }) +
      "</div>"
    );
  html += climateSelect("metric", "Measure", climateMeasures[study]);
  if (study === "projection") {
    html += climateSelect("pathway", "Emissions pathway", climateScenarios);
    html += climateSelect("horizon", "Projection period", { 2040: "2040–2059", 2080: "2080–2099" });
  }
  if (study === "storm") {
    html += climateSelect("storm", "Change in storm rainfall", {
      0: "130 mm / 24 h",
      7: "+7% rain",
      14: "+14% rain",
      28: "+28% rain",
    });
    if (["hospital", "crossings"].includes(state.metric))
      html += climateSelect("policy", "Pause crossings when all tests exceed the bank on", {
        combined: "Both soils",
        expanded: "Soil C alone",
      });
  }
  if (study === "history" || study === "normals") html += climateSelect("month", "Month", climateMonths);
  if (study === "history" || study === "projection")
    html += climateSelect("contrast", "Map shading", { value: "Map values", change: "Map change" });
  if (study === "history")
    html += `<label class="climateYear">1981<input type="range" min="1981" max="2024" value="${state.year}" id="climate-year" aria-label="Year">2024</label>`;
  return `<div class="climateControls">${html}</div>`;
}
function climatePanel() {
  const key = climateKey();
  document.body.dataset.climate = "";
  climateView = null;
  let result;
  if (climateCache.has(key)) result = climateResult();
  else if (climateErrors.has(key))
    result =
      '<p role="alert">Climate data unavailable. Check the connection or the map folder.</p><button id="climateRetry" class="viewLink">Try again</button>';
  else {
    if (!climateLoading.has(key)) loadClimate(key);
    result = '<p role="status">Loading climate data…</p>';
  }
  return (
    layerBar() +
    `<section class="climatePanel">${climateControls()}<div id="climateResult">${result}</div></section>`
  );
}

function updateClimate(control) {
  if (control?.id === "climate-year") {
    if (climateCache.has(climateKey())) $("#climateResult").innerHTML = climateResult();
    drawSoon();
    return;
  }
  render(false, false, true);
  if (control?.id) $("#" + control.id)?.focus({ preventScroll: true });
}
document.addEventListener("change", (e) => {
  if (e.target.id === "climate-year") return save();
  const key = e.target.dataset.climate;
  if (!key || !e.target.closest(".climatePanel")) return;
  const params = new URLSearchParams(state);
  params.set(key, e.target.value);
  Object.assign(state, climateState(params));
  updateClimate(e.target);
});
document.addEventListener("input", (e) => {
  if (e.target.id !== "climate-year") return;
  state.year = Number(e.target.value);
  updateClimate(e.target);
});
document.addEventListener("click", (e) => {
  const button = e.target.closest(".climatePanel button");
  if (!button) return;
  if (button.id === "climateRetry") {
    climateErrors.delete(climateKey());
    updateClimate();
  } else if (button.dataset.monthIndex) {
    const month = Number(button.dataset.monthIndex);
    state.month = state.month === month ? 0 : month;
    updateClimate(button);
  }
});

function climateUnit() {
  return climateView.additive ? "" : state.metric === "temperature" ? " °C" : " mm";
}
function climateNumber(value, signed = false) {
  const digits = climateView.additive
    ? 0
    : state.metric === "temperature" || signed || state.month || state.climate === "storm"
      ? 1
      : 0;
  return (
    value.toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
      signDisplay: signed ? "exceptZero" : "auto",
    }) + climateUnit()
  );
}
function climateMapped(row) {
  return climateNumber(row.mapped, state.contrast === "change");
}
function climateMeasure() {
  if (climateView.routes) return "Residents without a hospital route";
  if (climateView.coast) return "Residents on exposed ground";
  const name = climateMeasures[state.climate][state.metric];
  return (
    (state.contrast === "change" ? "Change in " + name.toLowerCase() : name) +
    climateUnit().replace(" ", " · ")
  );
}
function climateTip(p) {
  const row = climateView?.byId.get(p.place || p.id);
  if (!row) return "Climate data unavailable";
  const text = climateMapped(row);
  return climateView.additive
    ? text + (climateView.coast ? " residents exposed" : " residents without a hospital route")
    : text +
        " · " +
        climateMeasures[state.climate][state.metric] +
        (state.contrast === "change" ? " change" : "");
}
function climateBars(row) {
  const actual = state.climate === "history";
  const max = Math.max(...row.months, ...row.normal);
  const height = (v) => Math.max(0, (100 * v) / max);
  const bars = row.months
    .map((v, i) => {
      const name =
        climateMonths[i + 1] +
        " · " +
        climateNumber(v) +
        (actual ? " · Normal " + climateNumber(row.normal[i]) : "");
      return `<button id="climateMonth${i + 1}" data-month-index="${i + 1}" aria-pressed="${state.month === i + 1}" title="${name}" aria-label="${name}">
      <span><i style="height:${height(v)}%"></i>${actual ? `<b style="bottom:${height(row.normal[i])}%"></b>` : ""}</span>${climateMonths[i + 1][0]}</button>`;
    })
    .join("");
  return `<div class="climateBars ${state.metric}">${bars}</div><p>${actual ? "Ticks mark the 1991–2020 monthly normals. " : ""}Select a month to map it.</p>`;
}
function climateLegend(v) {
  const bands = v.colors.map((c) => `<i style="background:${c}"></i>`).join("");
  const cuts = v.cuts
    .map((n, i) => `<span style="left:${(100 * (i + 1)) / v.colors.length}%">${Number(n.toFixed(2))}</span>`)
    .join("");
  const note = v.coast
    ? '<p><i class="climateCell"></i> Sea-connected low ground · 100 m cells</p>'
    : v.runoff
      ? "<p>Runoff over 24 hours · 100 m cells</p>"
      : state.metric === "crossings"
        ? '<p><b class="climatePause">×</b> Paused crossing &nbsp; <b class="climateOpen">●</b> Other crossing</p>'
        : "";
  return `<div id="climateLegend"><b>${climateMeasure()}</b><div class="climateRamp">${bands}${cuts}</div>${note}</div>`;
}
function climateFacts(row) {
  const v = climateView;
  if (v.coast)
    return (
      fact("Households exposed", count(row.households)) +
      fact("Service points exposed", count(row.services)) +
      "<p>Undated sea level test at building centres. It excludes tides, surge and defences. Exposure alone cannot establish damage.</p>"
    );
  if (v.routes) {
    const distance =
      "minutes" in row
        ? fact(
            "From the settlement centre",
            row.minutes === null ? "No route" : count(Math.round(row.minutes)) + " min"
          )
        : "";
    return (
      distance +
      fact("Residents within 60 minutes", count(row.within60)) +
      fact("Newly without a route", count(row.newly)) +
      fact("Crossings paused nationwide", count(v.national.crossings) + " of 171") +
      "<p>Both ferries pause. Inspections pause crossings if all three water levels exceed the bank on " +
      (state.policy === "combined" ? "both soils" : "the slower-draining soil C") +
      ". Compare with 130 mm under the same rule.</p><p>Rainy-season travel from settlement centres to hospital stops excludes travel to the centre, queues and hospital capacity.</p>"
    );
  }
  if (row.months) return climateBars(row);
  if (state.climate === "projection") {
    const season =
      state.metric === "dry" ? "May to October. " : state.metric === "wet" ? "November to April. " : "";
    return (
      (row.spread
        ? fact(
            "10th to 90th percentile",
            climateNumber(row.spread[0]) + " to " + climateNumber(row.spread[1])
          )
        : "") +
      "<p>" +
      season +
      "Median across 16 climate models. " +
      (row.spread ? "The range shows model spread." : "Regions average the settlement medians.") +
      "</p>"
    );
  }
  return "<p>24-hour cyclone test on the slower-draining soil C. Runoff is the rain left after losses to the ground. The test assigns no event date or probability.</p>";
}
function climateList(p) {
  const level = p?.level === "district" ? "commune" : p?.level === "commune" ? "settlement" : "district";
  const options = levels[level].filter((a) => !p?.level || (a.parent || a.communeId) === p.id);
  const read = (a) => climateView.byId.get(a.id).mapped;
  const items = options
    .sort((a, b) => read(b) - read(a))
    .map(
      (a) =>
        `<button class="areaRow" data-pick="${esc(a.id)}"><i style="background:${climateBand(climateView, read(a))}"></i><span>${esc(a.name)}</span><b>${climateMapped(climateView.byId.get(a.id))}</b>${icon("chevron")}</button>`
    );
  return `<div class="legendTitle">${levelNames[level]}<span>Highest first</span></div>${items.join("")}`;
}
function climateResult() {
  const key = climateKey(),
    data = climateCache.get(key);
  const v = (climateView = climateSnapshot(data, state, atlas.places));
  document.body.dataset.climate = key;
  const p = selected?.place ? places.get(selected.place) : selected;
  const row = p ? v.byId.get(p.id) : v.national;
  if (!row) return "<p>No climate data for this location.</p>";
  const location = p ? esc(areaName(p)) : "Solmara";
  const study = state.climate;
  const date =
    study === "history"
      ? state.year
      : study === "normals"
        ? "1991–2020"
        : study === "projection"
          ? state.horizon + "–" + (state.horizon + 19)
          : study === "coast"
            ? "+" + (state.sea >= 100 ? state.sea / 100 + " m" : state.sea + " cm")
            : data.national.rain[v.index] + " mm in 24 h";
  const reference = study === "history" ? "1991–2020" : study === "projection" ? "1995–2014" : "130 mm storm";
  const compare =
    row.baseline !== undefined && study !== "normals"
      ? `<div>${climateNumber(row.value - row.baseline, true)}<small>vs ${reference} · ${climateNumber(row.baseline)}</small></div>`
      : "";
  const coverage = v.additive
    ? "January 2026 population"
    : p?.level
      ? "Mean of settlement centres"
      : p
        ? "Settlement centre"
        : "National land average";
  const back = p
    ? '<button data-layer="climate" class="viewLink">' + icon("globe") + "All Solmara</button>"
    : "";
  return `<div class="climateReadout" aria-live="polite">
    <div class="legendTitle">${location}<span class="climateDate">${date}</span></div>
    <div class="climateMetric"><strong id="climateValue">${climateNumber(row.value)}</strong>${compare}</div>
    <small>${coverage}${v.additive ? (v.coast ? " · exposed residents" : " · without a hospital route") : ""}</small>
  </div>${climateLegend(v)}${climateFacts(row)}${back}
  <p>${v.additive ? "Area colours show resident counts." : v.runoff ? "Labels show centres and their regional averages." : "Areas average settlement centres. Zoom in for individual settlements."} Climate C3 · Modelled estimates.</p>
  ${climateList(p)}`;
}
// Render the two 100 m grids once per setting, keeping the chart's coast clip.
function climateGrid(v) {
  const grid = climateCache.get(climateKey()).grid;
  const key = v.coast ? "coast-" + v.index : "runoff";
  if (climateRaster?.key !== key) {
    const layer = document.createElement("canvas");
    layer.width = grid.width;
    layer.height = grid.height;
    const context = layer.getContext("2d");
    const image = context.createImageData(grid.width, grid.height);
    const colors = new Map();
    for (let i = 0; i < grid.data.length; i++) {
      const code = grid.data[i];
      if (!colors.has(code)) {
        const color = climatePixel(v, code);
        colors.set(
          code,
          color ? [1, 3, 5].map((j) => parseInt(color.slice(j, j + 2), 16)).concat(255) : null
        );
      }
      const rgba = colors.get(code);
      if (rgba) image.data.set(rgba, i * 4);
    }
    context.putImageData(image, 0, 0);
    climateRaster = { key, layer };
  }
  ctx.globalAlpha = v.coast ? 1 : 0.88;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(
    climateRaster.layer,
    grid.x - originX,
    originY - grid.y,
    grid.width * grid.step,
    grid.height * grid.step
  );
}
function climatePaint() {
  const v = climateView;
  if (!v) return;
  ctx.save();
  const visibleAreas = levels[currentLevel].filter((p) => visible(p.bounds));
  if (!v.runoff) {
    ctx.globalAlpha = broad() ? 0.88 : 0.74;
    for (const p of visibleAreas) {
      ctx.fillStyle = climateBand(v, v.byId.get(p.id).mapped);
      ctx.fill(p.level ? areaPaths.get(p.id) : inhabited(p), p.level ? "evenodd" : "nonzero");
    }
  }
  if (v.runoff || v.coast) climateGrid(v);
  ctx.globalAlpha = 1;
  if (broad())
    for (const p of visibleAreas) ink(areaPaths.get(p.id), "#fffffbee", p.level === "district" ? 1.5 : 0.9);
  for (const id of [selected?.id, highlight]) {
    const path = areaPaths.get(id);
    if (!path) continue;
    ink(path, "#fffdf4", 4);
    ink(path, "#163f53", 2);
  }
  ctx.restore();
}
function climateCrossings(v) {
  const paused = new Set(v.national.paused);
  for (const stopped of [false, true]) {
    for (const c of climateCache.get(climateKey()).crossings) {
      if (paused.has(c.id) !== stopped) continue;
      const [x, y] = pixel([c.x, c.y]);
      if (!onScreen([x, y])) continue;
      const r = stopped ? (broad() ? 5 : 8) : broad() ? 2.5 : 4;
      circle(x, y, r, stopped ? "#9d2041" : "#1a5867", "#fffef8", 1.3);
      if (stopped) {
        label("×", x, y, 2 * r, 700, "#fff", "#9d2041");
        reserve(x, y, r * 2, r * 2, true);
      }
    }
  }
}
function climateLabels() {
  const v = climateView;
  if (!v) return;
  if (state.metric === "crossings") climateCrossings(v);
  const items = levels[currentLevel]
    .filter((p) => onScreen(pixel(p.xy)))
    .sort((a, b) => b.residents - a.residents);
  for (const p of items) {
    if (p === selected && !p.level) continue;
    const [x, y] = pixel(p.xy);
    const row = v.byId.get(p.id);
    const text = climateMapped(row);
    const size = broad() ? (small ? 10 : 11.5) : 12;
    ctx.font = "650 " + size + "px Arial";
    const w = Math.max(ctx.measureText(text).width, ctx.measureText(p.name).width);
    const pos = labelPosition(x, y, w, size, currentLevel === "district");
    if (!pos) continue;
    const [u, t, compact] = pos;
    if (Math.hypot(u - x, t - y) > 13) leader(x, y, u, t);
    if (!compact) label(p.name, u, t - size * 0.56, size, 650, "#183c42", "#fffef4fa");
    label(text, u, t + (compact ? 0 : size * 0.58), size, 700, "#0e3341", "#fffff7");
    hits.push({ x: u, y: t, w: w / 2 + 3, h: size + 4, kind: "pick", value: p.id });
    markerButton(p, u, t, areaName(p) + " · " + climateTip(p));
  }
}
