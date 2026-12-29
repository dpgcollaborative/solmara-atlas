// Each study keeps its own calendar. Only fetch site locations after
// selecting settlement growth and zooming into an inhabited area.
const historyTopics = {
  population: "Population",
  urban: "Settlement growth",
  infrastructure: "Health facility openings",
};
const historyUnit = {
  population: "residents",
  urban: "modelled sites",
  infrastructure: "facilities by year-end",
};
function historyUnits(n) {
  if (n !== 1) return historyUnit[state.topic];
  return { population: "resident", urban: "modelled site", infrastructure: "facility by year-end" }[
    state.topic
  ];
}
function nearestSnapshot(topic, year) {
  // A change of series should preserve the date when possible. An exact tie goes to the earlier snapshot.
  return historyYears[topic].reduce((a, b) => (Math.abs(year - b) < Math.abs(year - a) ? b : a));
}
let historyData,
  historyView,
  historyError = false,
  historyPending = false,
  historyTimer;
const historySites = new Map();
let historyDetail = "";
const historyFile = (key) => unpack(historyPayload?.[key] ?? readTile(key));

function historyPlace(p) {
  if (!p) return;
  if (!p.residents) p = places.get(p.place);
  if (state.topic === "population") return p?.level ? p : areas.get(p?.communeId);
  return p?.level ? undefined : p;
}

async function loadHistory() {
  historyPending = true;
  try {
    const data = await historyFile("history-timeline");
    if (
      !atlas.places.every((p) => data.urban[p.id]) ||
      !atlas.regions.every((r) => data.population[r.id]?.at(-1) === r.residents) ||
      !data.infrastructure.every((f) => sites.get(f.id)?.place === f.place)
    )
      throw Error("Mismatched timeline");
    historyData = data;
  } catch {
    historyError = true;
  } finally {
    historyPending = false;
  }
  if (state.layer === "history" && state.mode === "explore") render(false);
}

function historyPanel() {
  if (!historyData) {
    if (!historyPending && !historyError) loadHistory();
    return (
      layerBar() +
      '<section class="timeline">' +
      (historyError
        ? '<p role="alert">Timeline unavailable. Check the connection or the map folder.</p><button id="historyRetry" class="viewLink">Try again</button>'
        : '<p role="status">Loading timeline…</p>') +
      "</section>"
    );
  }
  const years = historyYears[state.topic];
  state.at = historyYear(state.topic, state.at);
  const index = years.indexOf(state.at);
  const choices = Object.entries(historyTopics)
    .map(
      ([key, label]) => `<option value="${key}" ${key === state.topic ? "selected" : ""}>${label}</option>`
    )
    .join("");
  historyView = historyFrame(historyData, state.topic, state.at);
  return (
    layerBar() +
    `<section class="timeline">
    <select id="historyTopic" aria-label="Historical series">${choices}<option value="climate">Climate history · 1981–2024</option></select>
    <div class="timeHeading">
      <button id="historyPlay" aria-label="Play timeline" title="Play timeline">${icon("play")}</button>
      <output id="historyDate" for="historyYear">${state.at}</output>
      <button id="historyPrev" aria-label="Previous date">${icon("back")}</button>
      <button id="historyNext" aria-label="Next date">${icon("next")}</button>
    </div>
    <div class="timePlot" style="--bins:${years.length}">
      <div id="historyGraph" aria-hidden="true"></div>
      <input id="historyYear" type="range" min="0" max="${years.length - 1}" step="1" value="${index}" aria-label="Year" aria-valuetext="${state.at}">
    </div>
    <div class="timeTicks${state.topic === "urban" ? " snapshots" : ""}">${(state.topic === "urban" ? years : [years[0], years.at(-1)]).map((y) => "<span>" + y + "</span>").join("")}</div>
    <div id="historyReadout">${historyReadout()}</div>
    <div id="historyKey"></div>
    <button id="historyClimate" class="viewLink">${icon("rain")}Climate history · 1981–2024 ${icon("next")}</button>
    <div id="historyList">${historyList()}</div>
  </section>`
  );
}

function historySeries() {
  const key = selected?.id;
  if (state.topic === "population") return historyData.population[key || "XS"];
  if (state.topic === "urban" && key) return historyData.urban[key];
  if (state.topic === "urban")
    return historyYears.urban.map((_, i) =>
      Object.values(historyData.urban).reduce((n, arr) => n + arr[i], 0)
    );
  const openings = historyData.infrastructure.filter((f) => !key || key === f.place);
  return historyYears.infrastructure.map((y) => openings.filter((f) => f.year <= y).length);
}
function historyReadout() {
  const total = selected ? historyView.values[selected.id] : historyView.total;
  const start = historyYears[state.topic][0],
    change = total - historySeries()[0];
  return `<div class="timePlace">${esc(selected ? areaName(selected) : "Solmara")}${state.topic === "population" ? " · 1 January" : ""}</div>
   <div class="timeNumber"><strong id="historyCount">${count(total)}</strong> ${historyUnits(total)}
   ${state.at === start ? "" : `<small>${change > 0 ? "+" : ""}${count(change)} since ${start}</small>`}</div>`;
}
function historyGraph() {
  const graph = $("#historyGraph");
  if (!graph) return;
  const values = historySeries(),
    peak = Math.max(1, ...values),
    index = historyYears[state.topic].indexOf(state.at);
  graph.innerHTML = values
    .map(
      (n, i) =>
        `<i style="height:${(100 * n) / peak}%" class="${i === index ? "now" : i < index ? "past" : ""}"></i>`
    )
    .join("");
  $("#historyPrev").disabled = index === 0;
  $("#historyNext").disabled = index === values.length - 1;
}
const historyColors = ["#fff0ba", "#d1e5a3", "#7fcaa3", "#349d92", "#146481", "#193e60"];
const historyBreaks = [0, 50, 100, 200, 400, 800];
// Projected G2 areas in km². Opposite winding subtracts interior rings.
const historyArea = new Map(
  atlas.regions.map((r) => [
    r.id,
    Math.abs(
      r.rings.reduce((a, ring) => {
        for (let i = 1; i < ring.length; i++) a += ring[i][0] * ring[i - 1][1] - ring[i][1] * ring[i - 1][0];
        return a;
      }, 0)
    ) / 2e6,
  ])
);
function historyDensity(p) {
  return historyView.values[p.id] / historyArea.get(p.id);
}
function historyColor(p) {
  const d = historyDensity(p);
  return historyColors[historyBreaks.findLastIndex((n) => d >= n)];
}
function historyTip(p) {
  if (!historyView) return "";
  const n = historyView.values[p.id];
  if (n === undefined) return "";
  return (
    count(n) +
    " " +
    historyUnits(n) +
    (state.topic === "population" ? " · " + count(Math.round(historyDensity(p))) + " / km²" : "")
  );
}
function historyList() {
  const people = state.topic === "population",
    health = state.topic === "infrastructure";
  if (selected && !selected.level) {
    if (health) {
      const current = historyView.facilities.filter((f) => f.place === selected.id);
      return (
        current.map((f) => fact(esc(sites.get(f.id).name), f.year)).join("") ||
        "<p>No opening recorded by this year.</p>"
      );
    }
    return "<p>A site may have been rebuilt. Inferred sites have no surviving plan for that date.</p>";
  }
  if (selected?.level === "commune")
    return "<p>The commune is the smallest area with annual population estimates.</p>";
  const rows = people
    ? selected
      ? levels.commune.filter((p) => p.parent === selected.id)
      : levels.district
    : bySize;
  const n = (p) => historyView.values[p.id];
  const title = people ? (selected ? "Communes" : "Districts") : "Settlements";
  const ranked = rows.filter((p) => n(p) > 0).sort((a, b) => n(b) - n(a));
  return (
    `<div class="legendTitle">${title}<span>${people ? "Residents" : health ? "Openings" : "Sites"}</span></div>` +
    ranked
      .slice(0, 12)
      .map(
        (p) =>
          `<button class="areaRow" data-pick="${p.id}"><i style="background:${people ? historyColor(p) : health ? "#246881" : "#b35523"}"></i><span>${esc(p.name)}${people ? `<small>${count(Math.round(historyDensity(p)))} per km²</small>` : ""}</span><b>${count(n(p))}</b>${icon("chevron")}</button>`
      )
      .join("")
  );
}
function historyKey() {
  const el = $("#historyKey");
  if (!el || !historyView) return;
  const detail = historyDetail === "ready";
  const key = state.topic + "/" + currentLevel + "/" + historyDetail + "/" + state.at;
  if (el.dataset.key === key) return;
  el.dataset.key = key;
  const dot = (color, title) => `<span><i style="background:${color}"></i>${title}</span>`;
  if (state.topic === "population") {
    el.innerHTML = `<div class="legendTitle">${levelNames[currentLevel]}<span>People per km²</span></div>
     <div class="timeScale">${historyColors.map((color, i) => `<span style="border-color:${color}">${historyBreaks[i]}${i === 5 ? "+" : ""}</span>`).join("")}</div>
     <p>Estimated residents on current boundaries. The model uses a common growth trend across areas.</p>`;
  } else if (state.topic === "urban") {
    const prev = historyYears.urban[historyYears.urban.indexOf(state.at) - 1];
    const symbols =
      (prev ? dot(siteInk.earlier, "Earlier") + dot(siteInk.added, "New since " + prev) : "") +
      (state.at !== 2026 ? dot(siteInk.inferred, "Inferred site") : "");
    el.innerHTML =
      (detail ? `<div class="timeDots">${symbols}</div>` : "") +
      `<p>${detail ? "Dots follow present-day plans." : historyDetail === "pending" ? "Circles show settlement totals while site locations load." : historyDetail === "failed" ? "Circles show settlement totals. Site locations are unavailable." : "Larger circles mean more sites. Zoom in for individual locations."} Counts include non-residential sites and inferred yards. Roads show today’s network.</p>`;
  } else
    el.innerHTML = `<div class="timeDots">${dot("#b6571f", "Opened this year")}${dot("#216983", "Opened earlier")}</div><p>Only facilities in the 2026 directory, at their current locations. Closed sites are missing.</p>`;
}
function stopHistory() {
  clearInterval(historyTimer);
  historyTimer = null;
  const play = $("#historyPlay");
  if (play) {
    play.innerHTML = icon("play");
    play.setAttribute("aria-label", "Play timeline");
    play.title = "Play timeline";
  }
}
function setHistoryDate(index) {
  const years = historyYears[state.topic];
  if (index < 0 || index >= years.length) return;
  document.body.dataset.ready = "false";
  state.at = years[index];
  historyView = historyFrame(historyData, state.topic, state.at);
  $("#historyYear").value = index;
  $("#historyYear").setAttribute("aria-valuetext", state.at);
  $("#historyDate").value = state.at;
  $("#historyReadout").innerHTML = historyReadout();
  $("#historyList").innerHTML = historyList();
  historyGraph();
  pointerDetail();
  drawSoon();
  if (index === years.length - 1) stopHistory();
}
document.addEventListener("input", (e) => {
  if (e.target.id !== "historyYear") return;
  stopHistory();
  setHistoryDate(+e.target.value);
});
document.addEventListener("change", (e) => {
  if (e.target.id === "historyYear") return save();
  if (e.target.id !== "historyTopic") return;
  if (e.target.value === "climate") return selectLayer("climate", true);
  state.topic = e.target.value;
  state.at = nearestSnapshot(state.topic, state.at);
  selected = historyPlace(selected);
  state.pick = selected?.id || "";
  render(true);
  $("#historyTopic").focus({ preventScroll: true });
});
document.addEventListener("click", (e) => {
  const id = e.target.closest("button")?.id;
  if (id === "historyRetry") {
    historyError = false;
    render(false);
  }
  if (id === "historyClimate") return selectLayer("climate", true);
  const graph = e.target.closest("#historyGraph");
  if (graph) {
    const bounds = graph.getBoundingClientRect();
    const n = historyYears[state.topic].length;
    stopHistory();
    setHistoryDate(clamp(Math.floor(((e.clientX - bounds.left) * n) / bounds.width), 0, n - 1));
    save();
    return;
  }
  if (!["historyPlay", "historyNext", "historyPrev"].includes(id)) return;
  const slider = $("#historyYear");
  if (id !== "historyPlay") {
    stopHistory();
    setHistoryDate(+slider.value + (id === "historyPrev" ? -1 : 1));
  } else if (historyTimer) stopHistory();
  else {
    const play = $("#historyPlay");
    if (slider.value === slider.max) setHistoryDate(0);
    play.innerHTML = icon("pause");
    play.title = "Pause timeline";
    play.setAttribute("aria-label", play.title);
    historyTimer = setInterval(
      () => {
        setHistoryDate(+slider.value + 1);
        save();
      },
      state.topic === "urban" ? 1500 : state.topic === "population" ? 700 : 400
    );
  }
  save();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) stopHistory();
});

function historyPaint() {
  if (!historyView) return;
  if (state.topic !== "population") {
    // Use a quieter land tint under the densely plotted site history.
    if (state.topic === "urban") {
      ctx.fillStyle = night ? "#ffffeb85" : "#fffdec48";
      ctx.fillRect(0, 0, 132000, 120000);
    }
    return;
  }
  ctx.save();
  for (const p of levels[currentLevel]) {
    if (!visible(p.bounds)) continue;
    ctx.globalAlpha = 0.87;
    ctx.fillStyle = historyColor(p);
    ctx.fill(areaPaths.get(p.id), "evenodd");
    ctx.globalAlpha = 1;
    ink(areaPaths.get(p.id), "#fffffbef", currentLevel === "district" ? 1.5 : 1);
  }
  for (const id of [selected?.id, highlight]) {
    const edge = areaPaths.get(id);
    if (!edge) continue;
    ink(edge, "#fffdf4", 4);
    ink(edge, "#163f53", 2);
  }
  ctx.restore();
}

// Never draw a present-day house as evidence for an earlier structure.
const siteInk = { inferred: "#724077", added: "#bd4b17", earlier: "#11596a" };
function historyPoints(points) {
  const ix = historyYears.urban.indexOf(state.at);
  const size = clamp(scale * 10, small && scale < 0.045 ? 1 : 1.55, 6);
  let last;
  for (let i = 0; i < points.length; i += 4) {
    if (points[i + 2] > ix) continue;
    const x = (points[i] - east) * scale,
      y = (north - points[i + 1]) * scale;
    if (x < 0 || x > width || y < 0 || y > height) continue;
    const color =
      points[i + 3] > ix ? siteInk.inferred : points[i + 2] === ix ? siteInk.added : siteInk.earlier;
    if (last !== color) ctx.fillStyle = last = color;
    const w = color === siteInk.earlier ? size : size * 1.25;
    ctx.fillRect(x - w / 2, y - w / 2, w, w);
  }
}
function historyLabels() {
  historyKey();
  if (!historyView) return;
  const { values, facilities } = historyView;
  const health = state.topic === "infrastructure",
    pop = state.topic === "population";
  const people = (pop ? levels[currentLevel] : bySize)
    .filter((p) => visible(p.bounds) && values[p.id] > 0)
    .sort((a, b) => values[b.id] - values[a.id]);
  const sizes = new Map();
  if (health) {
    for (const f of facilities) {
      const [x, y] = pixel(sites.get(f.id).xy);
      if (!onScreen([x, y])) continue;
      const fresh = f.year === state.at;
      const radius = (f.category === "hospitals" ? 5 : 3) + (broad() ? 0 : 2);
      if (fresh) circle(x, y, radius + 4, "#dd893b65");
      circle(x, y, radius, fresh ? "#b6571f" : "#216983", "#fffefb", 1.25);
      hits.push({ x, y, w: 8, h: 8, kind: "pick", value: f.place });
    }
  } else if (!pop) {
    for (const p of people) {
      const points = historyDetail === "ready" && historySites.get(p.id);
      if (points) {
        historyPoints(points);
        continue;
      }
      const [x, y] = pixel(p.xy);
      const r = clamp(Math.sqrt(values[p.id]) * (broad() ? 0.14 : 0.25), 1.5, 45);
      sizes.set(p.id, r);
      circle(x, y, r, "#ad5025bc", "#fffbec", r > 6 ? 1.6 : 0.7);
      if (p === selected || highlight === p.id) circle(x, y, r + 3, "transparent", "#783514", 2);
      hits.push({ x, y, w: r + 4, h: r + 4, kind: "pick", value: p.id });
    }
  }
  for (const p of people) {
    const [x, y] = pixel(p.xy);
    if (!onScreen([x, y])) continue;
    if (!pop && broad() && p !== selected && p.residents < 7500 && people.length > 16) continue;
    const text = count(values[p.id]);
    const s = small ? 11 : 12;
    const w = Math.max(text.length, p.name.length) * s * 0.6;
    const target = y - (pop ? 0 : 18 + (sizes.get(p.id) || 0));
    const pos = labelPosition(x, target, w, s, p.level === "district");
    if (!pos) continue;
    const [u, t, compact] = pos;
    if (Math.hypot(u - x, t - target) > 13) leader(x, target, u, t);
    label(p.name, u, t - (compact ? 0 : s * 0.57), s, 650, "#19383c", "#fffffa");
    if (!compact) label(text, u, t + s * 0.62, s, 700, pop ? "#064c51" : "#743719", "#fffffa");
    hits.push({ x: u, y: t, w: w / 2 + 4, h: s + 4, kind: "pick", value: p.id });
    markerButton(p, u, t, areaName(p) + " · " + historyTip(p));
  }
}
