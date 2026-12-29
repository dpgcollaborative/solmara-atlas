const shapes = {
  city: "M2 21H22 M4 21V10H10V21M10 15H20V21M9 10V3H17V15M12 6H14M12 9H14M12 12H14M7 13V14M7 17V18M14 18H16",
  play: "M7 4L20 12 7 20Z",
  pause: "M8 5V19M16 5V19",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  home: "M3 11 12 3 21 11 M5 10v11h5v-7h4v7h5V10",
  ferry: "M2 14l10-4 10 4-3 5M5 19l-3-5M6 12V6h12v6M10 6V3h4v3M12 11v6M2 21q2 2 5-1 5 3 10 0 3 3 5 1",
  bank: "M2 9 12 3 22 9H2M5 12v6m5 0v-6m4 0v6m5 0v-6M3 21h18",
  heart: "M12 21C9 18 2 14 2 8a5.5 5.5 0 0 1 10-3 5.5 5.5 0 0 1 10 3c0 6-7 10-10 13ZM9 11h6m-3-3v6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6m0-10v.4",
  compass: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M16 8l-2 6-6 2 2-6Z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6",
  plus: "M5 12h14M12 5v14",
  minus: "M5 12h14",
  back: "M20 12H4m7-7-7 7 7 7",
  next: "M4 12h16m-7-7 7 7-7 7",
  chevron: "M9 6l6 6-6 6",
  close: "M6 6l12 12M6 18 18 6",
  panel: "M3 4h18v16H3zM9 4v16M13 10l2 2-2 2",
  expand: "M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  fit: "M12 1v5m0 12v5M1 12h5m12 0h5M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0M14 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  globe: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20",
  link: "M10 14l4-4M7 11 4 14a4 4 0 0 0 6 6l4-4m-4-8 4-4a4 4 0 1 1 6 6l-3 3",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M20 4l-1.5 1.5m-13 13L4 20",
  rain: "M6 15a4.5 4.5 0 0 1-1-9 7 7 0 0 1 13 1 4 4 0 0 1 0 8M9 13l-2 5m7-5-3 8m6-4-1 3",
  hospital: "M3 21V5h18v16M2 21h20M12 8v6m-3-3h6M10 21v-4h4v4",
  pin: "M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  file: "M5 2h10l4 4v16H5ZM14 2v5h5M9 11h6m-6 5h4",
  people: "M13 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 20v-1q0-5 7-5t7 5v1M17 4q6 4 0 8m1 3q4 1 4 5",
  market: "M4 11v10h16V11M2 10l2-6h16l2 6q-2 4-5 1-3 3-5 0-3 3-5 0-3 3-5-1M10 21v-6h4v6",
  school: "M2 9l10-5 10 5-10 5ZM6 12v5q6 5 12 0v-5M22 9v8",
  walk: "M12 6a2 2 0 1 1 0-4 2 2 0 0 1 0 4M8 21l3-7 1-6-5 3-1 4m5-1 5 3 2 5M12 8l4 5 4 1",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
  replay: "M4 5v6h6M4 11a8 8 0 1 1 2 7",
};
function icon(k, cl = "icon") {
  return (
    '<svg class="' +
    cl +
    '" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    shapes[k] +
    '"/></svg>'
  );
}
for (const el of $$("[data-icon]")) el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon));
const esc = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const bubble = (k) => '<span class="bubble">' + icon(k) + "</span>";
const fact = (k, v) => '<div class="fact"><span>' + k + "</span><b>" + v + "</b></div>";
const note = (title, words, warm = false) =>
  '<div class="note' + (warm ? " warm" : "") + '"><b>' + title + "</b>" + words + "</div>";
const row = (key, title, desc, action) =>
  '<button class="line" ' +
  action +
  ">" +
  bubble(key) +
  "<span>" +
  title +
  (desc ? "<small>" + desc + "</small>" : "") +
  "</span>" +
  icon("chevron", "chev") +
  "</button>";
const tabs = (prop, arr) =>
  '<div class="switch">' +
  arr
    .map(
      ([k, label, svg]) =>
        "<button data-" +
        prop +
        '="' +
        k +
        '" aria-pressed="' +
        (String(+state[prop]) === k || state[prop] === k) +
        '">' +
        (svg ? icon(svg) : "") +
        label +
        "</button>"
    )
    .join("") +
  "</div>";
const weatherSwitch = () =>
  tabs("weather", [
    ["dry", "Dry day", "sun"],
    ["rain", "Rainy day", "rain"],
  ]);
const topLine = (label) =>
  '<div class="top"><div class="eyebrow"><i></i>' +
  label +
  '</div><button id="collapse" aria-label="Hide panel" title="Hide panel">' +
  icon("panel") +
  "</button></div>";
const km = (m) => (m < 1000 ? Math.round(m) + " m" : (m / 1000).toFixed(1) + " km");
const layers = [
  ["places", "Places", "compass"],
  ["health", "Health", "heart"],
  ["civil", "Public offices", "file"],
  ["cash", "Cash points", "bank"],
  ["schools", "Schools", "school"],
  ["markets", "Markets", "market"],
  ["access", "Hospital access", "clock"],
  ["older", "Age 65+", "people"],
  ["climate", "Climate", "globe"],
  ["history", "Through time", "replay"],
];
const lineFor = (s) => row("pin", esc(s.name), esc(serviceLabel(s)), 'data-pick="' + s.id + '"');
function keyName(key) {
  return layers.find((a) => a[0] === key)[1];
}
function explorePanel() {
  if (state.layer === "climate") return climatePanel();
  if (state.layer === "history") return historyPanel();
  const layer = state.layer;
  if (selected?.sites) return stopPanel(selected);
  if (layer !== "places" && (!selected || selected.level)) return themePanel();
  const bar =
    '<div class="choice">' +
    layers
      .map(
        ([k, label, ic]) =>
          '<button aria-pressed="' +
          (layer === k) +
          '" data-layer="' +
          k +
          '">' +
          icon(ic) +
          label +
          "</button>"
      )
      .join("") +
    "</div>";
  if (selected) {
    const s = selected,
      p = s.residents ? s : places.get(s.place);
    let out =
      (layer === "places"
        ? topLine(esc(s.residents ? s.type.replaceAll("-", " ") : serviceLabel(s)))
        : layerBar()) +
      "<h2>" +
      esc(s.name) +
      "</h2><p>" +
      esc((p === s ? "" : p.name + " · ") + p.district + " district · " + p.province) +
      "</p>" +
      placeTheme(s);
    if (layer === "places") {
      if (p === s) {
        const streets = state.view === "streets";
        out += row(
          streets ? "compass" : "city",
          streets ? "Whole settlement" : "Zoom to streets",
          esc(p.street?.style || "See the centre of " + p.name),
          "data-streets"
        );
        if (streets)
          out += cityBlockToggle() + '<p class="cityFine">Select a building to see its entrance.</p>';
      } else out += cityBlockToggle();
    }
    if (layer === "places" && s.detail) out += addressPanel(s);
    if (guideByPlace.has(p.id)) out += townChoice([guideByPlace.get(p.id)]);
    else if (p === navaro) out += cityEntry(s.door);
    else if (p.id === bundle.villages.fenyr.id) out += villageChoice("fenyr");
    else if (bundle.villages.pyr.island.places.includes(p.id)) out += villageChoice("pyr");
    if (p === s) {
      const group = townServices.get(s.id) || [];
      const first = group.filter((v) => !categories[layer] || categories[layer].test(v.service));
      out +=
        '<div class="block">' +
        fact("Residents", count(s.residents)) +
        fact("Households", count(s.households)) +
        fact("Under five", count(s.young)) +
        fact("Age 65+", count(s.older)) +
        fact("Elevation", count(s.elevation) + " m") +
        "</div><h3>Hospital stop within an hour</h3>" +
        fact("Dry day", count(s.dry) + " residents") +
        fact("Rainy day", count(s.rain) + " residents") +
        fact("Rain + 15 min at proxies", count(s.delay) + " residents") +
        '<div class="block"><b>' +
        first.length +
        (categories[layer] ? " · " + keyName(layer) : " directory entries") +
        "</b>" +
        first.map(lineFor).join("") +
        "</div>";
    } else {
      out +=
        '<div class="block">' +
        (s.services ? "<b>" + esc(s.services.replaceAll(", ", ",").replaceAll(",", ", ")) + "</b>" : "") +
        (s.access ? "<p>" + esc(s.access) + "</p>" : "") +
        (s.door
          ? note(
              s.source === "scenario"
                ? "Candidate " + s.position
                : s.detail?.moved
                  ? "Registered address"
                  : "Mapped entrance",
              esc(s.label || s.name) +
                " · " +
                esc(s.door) +
                (s.source === "scenario" ? "<br>Proposed service. Availability is unconfirmed." : ""),
              s.source === "scenario"
            )
          : note(
              s.position === "point" ? "Approximate location" : "Settlement proxy",
              "No mapped entrance. The last part of the walk is unknown.",
              true
            )) +
        (s.operator ? fact("Operator", esc(s.operator)) : "") +
        (s.source ? fact("Directory", esc(s.id)) : "") +
        (s.service?.includes("outreach") ? fact("Availability", "Visiting team") : "") +
        "</div>" +
        row(
          "compass",
          "Explore " + esc(p.name),
          count(p.residents) + " residents",
          'data-pick="' + p.id + '"'
        );
      if (!s.door && categories[layer]) {
        const shared = (registrations(layer, "street").get(s.xy.join()) || []).filter((v) => v.id !== s.id);
        if (shared.length) out += "<h3>Also at this point</h3>" + shared.map(lineFor).join("");
      }
      if (s.door) {
        const neighbours = (townServices.get(p.id) || []).filter((v) => v.door === s.door && v.id !== s.id);
        if (neighbours.length)
          out += "<h3>Also listed at this entrance</h3>" + neighbours.map(lineFor).join("");
      }
    }
    return out;
  }
  const detail =
    "<h3>Questions to explore</h3>" +
    row(
      "clock",
      "Where does rain change access?",
      "Compare journeys to hospital stops",
      'data-layer="access"'
    ) +
    (mapOnly
      ? row(
          "people",
          "Where do older people live?",
          "Compare the share and number of residents aged 65+",
          'data-layer="older"'
        )
      : personalStories()) +
    '<div class="block">' +
    fact("Residents", count(population)) +
    fact("Service directory entries", count(atlas.sites.length)) +
    fact("Mapped doors", count(bundle.doors)) +
    "</div>";
  return (
    topLine("Country atlas · 2026") +
    (layer === "places"
      ? "<h1>Explore Solmara</h1><p>Search " +
        places.size +
        " settlements, from island communities to individual doorsteps.</p>"
      : "") +
    bar +
    cityEntry() +
    (layer === "places" ? townChoice() + villageChoice() : "") +
    detail
  );
}
const population = atlas.places.reduce((a, b) => a + b.residents, 0);
function parentArea() {
  if (state.layer === "history" && state.topic !== "population") return;
  if (!selected || state.layer === "places") return;
  if (selected.level === "commune") return areas.get(selected.parent);
  if (selected.communeId) return areas.get(selected.communeId);
  if (selected.place) return places.get(selected.place);
}
function footer() {
  if (state.mode === "explore") {
    const parent = parentArea();
    return selected
      ? '<div id="foot"><button id="all">' +
          icon("back") +
          (parent ? esc(areaName(parent)) : "Back to " + keyName(state.layer).toLowerCase()) +
          '</button><button id="at" class="cta">Locate ' +
          icon("fit") +
          "</button></div>"
      : "";
  }
  const guide = villageMode(state.mode) && villageChapters[state.mode];
  const count = guide
    ? guide.length
    : state.mode === "navaro"
      ? cityChapter.length
      : state.mode === "halvi"
        ? 5
        : 7;
  const last = state.step === count - 1;
  const label = guide
    ? guide[state.step][1]
    : state.mode === "navaro"
      ? cityChapter[state.step].next
      : last
        ? "Replay"
        : state.mode === "nela"
          ? state.step === 0
            ? "Begin story"
            : "Next date"
          : ["Start journey", "To the jetty", "At the bank", "Compare costs"][state.step];
  return (
    '<div id="foot">' +
    (state.step ? '<button id="back" aria-label="Previous step">' + icon("back") + "</button>" : "") +
    '<div class="progress">' +
    Array.from(
      { length: count },
      (_, i) =>
        '<button data-step="' +
        i +
        '" aria-label="Step ' +
        (i + 1) +
        " of " +
        count +
        '" aria-pressed="' +
        (i === state.step) +
        '"><i></i></button>'
    ).join("") +
    "</div>" +
    '<button id="next">' +
    label +
    icon(last ? "replay" : "next") +
    "</button></div>"
  );
}
let messageTimer,
  selectionNumber = 0,
  searchNumber = 0,
  addressList,
  currentResult = -1;
function toast(message) {
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => {
    $("#toast").hidden = true;
  }, 3500);
}
const directory = $("#demos");
if (directory) installDemos();
function save() {
  if (directory?.open && location.hash === "#demos") return;
  const next = linkFor(state);
  if (location.hash !== next) history.replaceState(null, "", next);
}
function render(move = true, instant = false, scroll = false) {
  stopHistory();
  pointerDetail();
  const old = scroll ? $("#body")?.scrollTop || 0 : 0;
  const city = state.mode === "navaro";
  const village = villageMode(state.mode);
  if (state.layer !== "climate" || state.mode !== "explore") document.body.dataset.climate = "";
  document.body.dataset.city = city ? "true" : "false";
  $("#panel").hidden = collapsed;
  $("#reopen").hidden = !collapsed;
  $("#reopen").innerHTML =
    icon("panel") +
    (village
      ? bundle.villages[state.mode].stops
        ? places.get(bundle.villages[state.mode].id).name
        : villageChapters[state.mode][0][0]
      : city
        ? "Navaro"
        : state.mode === "explore"
          ? "Explore"
          : "Show story");
  $("#panel").innerHTML =
    '<div id="body">' +
    (village
      ? villagePanel()
      : city
        ? cityPanel()
        : state.mode === "halvi"
          ? halviPanel()
          : state.mode === "nela"
            ? nelaPanel()
            : explorePanel()) +
    (mapOnly ? "" : followUp()) +
    "</div>" +
    footer();
  if (state.mode === "explore" && state.layer === "history") historyGraph();
  if (city) walkControls();
  if (village) bindVillageProfile();
  theme = styleFor(state, currentLevel);
  syncKey();
  $("#body").scrollTop = old;
  for (const el of $$("nav button"))
    el.setAttribute("aria-pressed", el.dataset.mode === (city || village ? "explore" : state.mode));
  for (const el of $$("#layers button")) el.setAttribute("aria-pressed", el.dataset.base === state.base);
  document.documentElement.style.setProperty("--sheet", $("#panel").offsetHeight + "px");
  document.body.dataset.ready = "false";
  document.body.dataset.detail = "false";
  document.title =
    (village
      ? buildingVisit?.name ||
        places.get(state.pick)?.name ||
        (state.view === "landing"
          ? bundle.villages.pyr.jetty.name
          : villageChapters[state.mode][state.step][0])
      : city
        ? (buildingVisit?.name ||
            cityStudySites[state.block]?.name ||
            (state.extent !== "city" ? "Navaro " + state.extent : cityChapter[state.step].title)) +
          (state.step || state.block || buildingVisit ? " · Navaro" : "")
        : state.mode === "explore"
          ? selected?.name || "Explore"
          : storyTitle()) + " · Solmara Maps";
  save();
  if (move) {
    map.invalidateSize({ animate: false });
    focus(false, instant);
  }
  drawSoon();
}
function go(mode, step = 0, extent = "city") {
  selectionNumber++;
  $("#toast").hidden = true;
  stopWalk(true);
  buildingVisit = null;
  stopVillagePlayback();
  if (villageMode(state.mode) || villageMode(mode)) {
    if (mode !== state.mode) {
      // A layer chosen in search belongs to Explore. A guide's weather toggle stays local.
      const target =
        mode === "explore" && state.layer !== "places" ? { layer: state.layer, weather: state.weather } : {};
      state = { ...storyState(""), base: state.base, ...target };
    }
    state.view = "auto";
  } else if (mode === "navaro" && state.mode !== "navaro") state = { ...storyState(""), base: state.base };
  else if (state.mode === "navaro" && mode !== "navaro")
    state = { ...storyState(""), base: state.base, layer: state.layer, weather: state.weather };
  selected = null;
  collapsed = false;
  if (state.view === "streets") state.view = "auto";
  if (mode === "nela" || mode === "halvi") state.buildings = "raised";
  state = { ...state, mode, step, extent, pick: "", block: "", layout: "proposed" };
  render();
}
function toggleLanding() {
  if (state.mode !== "pyr" || state.step !== 1) return;
  stopVillagePlayback();
  state.view = state.view === "landing" ? "auto" : "landing";
  render(true, false, true);
}
function visitIslandPlace(id, instant = false) {
  if (state.mode !== "pyr" || state.step !== 0 || !bundle.villages.pyr.island.places.includes(id)) return;
  selectionNumber++;
  buildingVisit = null;
  collapsed = false;
  state.pick = id;
  render(true, instant);
}
function change(i) {
  if (state.mode === "explore") return;
  const max = villageMode(state.mode)
    ? villageChapters[state.mode].length - 1
    : state.mode === "navaro"
      ? cityChapter.length - 1
      : state.mode === "nela"
        ? 6
        : 4;
  go(state.mode, i > max ? 0 : Math.max(i, 0));
}
async function pick(id, instant = false) {
  const seq = ++selectionNumber;
  stopWalk(true);
  stopVillagePlayback();
  if (!instant) state.layout = "proposed";
  if (villageMode(state.mode)) state = { ...storyState(""), base: state.base };
  buildingVisit = null;
  if (state.mode === "navaro") {
    state.extent = "city";
    state.block = "";
    state.layout = "proposed";
    state.phase = "initial";
    state.buildings = "raised";
  }
  let p = places.get(id) || sites.get(id);
  if (state.layer !== "places") p ||= areas.get(id);
  if (state.layer === "climate" && !p?.residents) state.layer = "places";
  if (state.layer === "history") {
    if (p) p = historyPlace(p);
    if (p) id = p.id;
    else if (!areas.has(id)) state.layer = "places";
  }
  if (state.layer === "access") p ||= stopPoints.get(id);
  if (!p) {
    const [key, index] = id.split(".");
    if (places.has(key) && /^\d+$/.test(index)) {
      let area;
      try {
        area = streetTile(
          await details(key),
          { mode: "explore", layer: state.layer, layout: state.layout },
          mapOnly
        );
      } catch (error) {
        if (seq === selectionNumber) {
          toast(error.message);
          state.pick = "";
          selected = null;
          render(true, instant);
        }
        return;
      }
      const d = area.doors[+index];
      if (seq !== selectionNumber) return;
      if (d) {
        const detail = state.layer === "places" ? addressDetail(area, +index) : null;
        p = {
          id,
          name: detail?.moved ? addressHeading(area, d).title : d[0],
          label: d[0],
          door: d[4],
          xy: entrance(area, d),
          kind: "Street address",
          detail,
          place: key,
          bands: area.bands[+index],
        };
      }
    }
  }
  if (!p) {
    state.pick = "";
    toast("This location is unavailable in this edition.");
  } else state.pick = id;
  if (state.view === "streets" && (!p?.residents || !instant)) state.view = "auto";
  selected = p;
  collapsed = false;
  state.mode = "explore";
  state.step = 0;
  render(true, instant);
}
function selectLayer(layer, compare = false) {
  if (state.layer === "history" && layer === "climate") {
    const year = clamp(state.at, 1981, 2024);
    Object.assign(state, climateState(new URLSearchParams({ year })));
  } else if (state.layer === "climate" && state.climate === "history" && layer === "history") {
    state.at = nearestSnapshot(state.topic, state.year);
  }
  if (layer !== "places") {
    state.buildings = "raised";
    state.layout = "proposed";
  }
  state.layer = layer;
  state.view = "auto";
  state.measure = "share";
  if (layer === "access") {
    state.weather = "rain";
    state.delay = false;
  }
  if (layer === "history") {
    selected = historyPlace(selected);
    state.pick = selected?.id || "";
  }
  if (!compare || layer === "places") return go("explore");
  if (selected?.kind === "Street address") return pick(selected.id, true);
  // A presenter comparing two measures keeps the current camera and place.
  // A destination stop belongs only to its network layer.
  selectionNumber++;
  if (selected?.sites) {
    selected = places.get(selected.place);
    state.pick = selected.id;
  }
  render(false);
  $("#layerSelect").focus({ preventScroll: true });
}
function hideResults() {
  searchNumber++;
  currentResult = -1;
  $("#results").hidden = true;
  $("#find").classList.remove("open");
  $("#search").blur();
  $("#search").value = "";
}
const examples = [
  ["mode", "navaro", "city", "Inside Navaro", "Visit the capital · five neighbourhoods"],
  ...(mapOnly ? [["layer", "older", "people", "Age 65+", "Population by age"]] : storySearch),
  ["layer", "access", "clock", "Hospital access in rain", "Compare travel time and coverage"],
  ["pick", "ST-0516", "compass", "Marindi", "Explore the market town"],
  ["pick", "BK-006", "bank", "Carrowen Harbour bank", "Bank branch"],
];
const searchItems = [
  [
    "layer",
    "history",
    "replay",
    "Through time",
    "History · Population, settlement growth and health openings",
  ],
  ["layer", "climate", "globe", "Climate & environment", "Rainfall, temperature, coast and storms"],
  ...examples.filter(([kind]) => kind !== "pick"),
  ["block", "olive", "city", "Old Olive Road", "Navaro · Compare street designs"],
  ...(mapOnly ? [] : [walkSearch]),
  ["city", 7, "pin", capital.alias, "Navaro · Two matching entrances"],
  ["city", 2, "file", "Civic quarter", "Navaro · Registration, ID and welfare"],
  ["city", 1, "city", "Companies Office", "Navaro · 2 Port Avenue"],
  ...neighbourhoods.map(([name, step]) => ["city", step, "city", name, "Navaro · City guide"]),
  ...Object.entries(guides).map(([k, g]) => [
    "mode",
    k,
    "compass",
    places.get(bundle.villages[k].id).name + " guide",
    g.tag,
  ]),
  ...bySize.map((p) => ["pick", p.id, "compass", p.name, p.district + " district · " + p.type]),
  ["mode", "pyr", "ferry", "Pyr Island", "Island guide · services and the jetty"],
  ["mode", "fenyr", "walk", "Fenyr trails", "Mountain guide · school and bus"],
  ...atlas.sites.map((s) => [
    "pick",
    s.id,
    "pin",
    s.name,
    places.get(s.place).name + " · " + serviceLabel(s),
  ]),
];
const index = searchItems.map((r) => r[3] + " " + r[4] + " " + r[1]);
function displayResults(items, status = "") {
  currentResult = -1;
  $("#results").innerHTML =
    items
      .map(
        ([action, key, ic, name, sub]) =>
          '<button class="result" data-' +
          action +
          '="' +
          esc(key) +
          '">' +
          bubble(ic) +
          "<span>" +
          esc(name) +
          "<small>" +
          esc(sub) +
          "</small></span></button>"
      )
      .join("") + (status ? '<p class="muted">' + esc(status) + "</p>" : "");
  $("#results").hidden = false;
}
async function search() {
  const seq = ++searchNumber,
    input = $("#search").value.trim();
  $("#find").classList.add("open");
  if (!normalize(input)) {
    displayResults(examples);
    return;
  }
  const options = lookup(
    index,
    input,
    10,
    searchItems.map((r) => r[3])
  ).map((i) => searchItems[i]);
  if (
    options.length >= 8 ||
    input.length < 2 ||
    options.some((r) => places.has(r[1]) && normalize(r[3]) === normalize(input))
  ) {
    displayResults(options, options.length ? "" : "Keep typing to search addresses.");
    return;
  }
  displayResults(options, "Searching street addresses…");
  if (!addressList) {
    await new Promise((resolve) => setTimeout(resolve, 180));
    if (seq !== searchNumber) return;
  }
  addressList ??= unpack(bundle.addresses ?? readTile("addresses")).then((groups) =>
    groups.map(([id, place, labels]) => ({
      id,
      place,
      labels,
      words: labels.map(normalize),
    }))
  );
  let groups;
  const searchAttempt = addressList;
  try {
    groups = await searchAttempt;
  } catch (error) {
    if (searchAttempt === addressList) addressList = undefined;
    if (seq === searchNumber) displayResults(options, error.message);
    return;
  }
  if (seq !== searchNumber) return;
  const tokens = normalize(input).split(" ");
  for (const g of groups) {
    const local = tokens.filter((t) => !g.place.split(" ").some((p) => p.startsWith(t)));
    if (!local.length) continue;
    for (let i = 0; i < g.words.length; i++) {
      const line = g.words[i];
      if (!local.every((t) => line.includes(t))) continue;
      const words = line.split(" ");
      if (!local.every((t) => words.some((w) => (/^\d+$/.test(t) ? w === t : w.startsWith(t))))) continue;
      options.push([
        "pick",
        g.id + "." + i,
        "home",
        g.labels[i],
        places.get(g.id).name + " · Street address",
      ]);
      if (options.length >= 10) break;
    }
    if (options.length >= 10) break;
  }
  displayResults(options, options.length ? "" : "No match. Try a place, service or street name.");
}
function openSearch() {
  $("#find").classList.add("open");
  $("#search").focus();
}
$("#findIcon").onclick = openSearch;
$("#search").onfocus = search;
$("#search").oninput = search;
$("#find form").onsubmit = (e) => {
  e.preventDefault();
  $$("#results button")[Math.max(currentResult, 0)]?.click();
};
$("#search").onkeydown = (e) => {
  if (!["ArrowUp", "ArrowDown"].includes(e.key)) return;
  e.preventDefault();
  const buttons = $$("#results button");
  if (!buttons.length) return;
  currentResult = (currentResult + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
  buttons.forEach((b, i) => {
    b.setAttribute("aria-selected", currentResult === i);
  });
  buttons[currentResult].scrollIntoView({ block: "nearest" });
};
document.addEventListener("pointerdown", (e) => {
  if (!e.target.closest("#find")) hideResults();
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.closest("#results")) hideResults();
  const o = b.dataset;
  if (o.expand != null) return focusGroup(+o.expand);
  if (o.extent || o.showCommune != null) {
    go("navaro", 0, o.extent || "commune");
    $("[data-extent][aria-pressed=true]")?.focus({ preventScroll: true });
    return;
  }
  if (o.city != null) return go("navaro", +o.city);
  if (o.block) return visitStreet(o.block);
  if (o.layout) return setLayout(o.layout);
  if (o.islander) return visitIslandPlace(o.islander);
  if (o.landing != null || b.id === "landing") return toggleLanding();
  if (o.door) return visitBuilding(o.door);
  if (o.streets != null) {
    state.view = state.view === "streets" ? "auto" : "streets";
    render(true);
    $("[data-streets]")?.focus({ preventScroll: true });
    return;
  }
  if (o.endpoint != null) return inspectEnd();
  if (o.approach != null) {
    const a = buildingVisit?.detail || selected?.detail;
    if (a) {
      a.showPath = !a.showPath;
      render(false, false, true);
      focus();
      $("[data-approach]")?.focus({ preventScroll: true });
    }
    return;
  }
  if (o.cityAccess) {
    state.layer = "access";
    state.weather = o.cityAccess;
    return pick(capital.id);
  }
  if (o.phase || o.buildings) {
    if (o.phase) state.phase = o.phase;
    if (o.buildings) state.buildings = o.buildings;
    render(false, false, true);
    const key = o.phase ? "phase" : "buildings";
    $("[data-" + key + '="' + state[key] + '"]')?.focus({ preventScroll: true });
    return;
  }
  if (o.measure || o.view) {
    if (o.measure) state.measure = o.measure;
    if (o.view) state.view = o.view;
    render(false, false, true);
    return;
  }
  if (o.pick) return pick(o.pick);
  if (o.mode) return go(o.mode);
  if (o.step != null) return change(+o.step);
  if (o.layer) return selectLayer(o.layer);
  if (o.base) {
    state.base = o.base;
    render(false, false, true);
    return;
  }
  if (o.weather) {
    state.weather = o.weather;
    render(false, false, true);
    return;
  }
  if (o.retry != null) {
    state.retry = o.retry === "1";
    render(false, false, true);
    return;
  }
  switch (b.id) {
    case "walkPlay":
      return playWalk();
    case "villageReturn":
      return go(state.mode, state.step);
    case "cityReturn":
      return returnToCity();
    case "returnToDoor":
    case "frame":
    case "at":
      if (state.view === "landing") return toggleLanding();
      focus();
      break;
    case "country":
      if (state.mode === "navaro" || villageMode(state.mode)) return go("explore");
      if (state.mode === "explore" && selected && state.layer !== "places") go("explore");
      else focus(true);
      break;
    case "plus":
    case "minus":
      zoomVisible(b.id === "plus" ? 0.85 : -0.85);
      break;
    case "all":
      if (parentArea()) return pick(parentArea().id);
      go("explore");
      break;
    case "next":
      change(state.step + 1);
      break;
    case "back":
      change(state.step - 1);
      break;
    case "openDemos":
      if (directory) showDemos();
      break;
    case "info":
      $("#about").showModal();
      break;
    case "collapse":
    case "reopen":
      collapsed = !collapsed;
      render(false);
      break;
    case "crossing":
      change(0);
      break;
    case "siteFocus": {
      const [x, y, z] = target([N.sites[N.days[state.step].site].xy], 200);
      cancelAnimationFrame(motion);
      map.setView([y, x], z);
      break;
    }
    case "share":
      try {
        await navigator.clipboard.writeText(location.href);
        toast(
          scope === "portable"
            ? "Link copied. Share the file with the link."
            : location.protocol === "file:"
              ? "Link copied. It opens on this device."
              : "Link copied."
        );
      } catch {
        toast("Copy the current address from your browser.");
      }
      break;
    case "present":
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await document.documentElement.requestFullscreen();
      } catch {
        toast("Use the full screen option in your browser.");
      }
      break;
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "layerSelect") return selectLayer(e.target.value, true);
  if (e.target.id === "check") state.check = e.target.value;
  else if (e.target.id === "delay") state.delay = e.target.checked;
  else return;
  render(false, false, true);
  $("#" + e.target.id)?.focus({ preventScroll: true });
});
document.addEventListener("keydown", (e) => {
  if (directory?.open || $("#about").open || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "Escape") {
    if (!$("#results").hidden) hideResults();
    else if (villageMode(state.mode) && (state.pick || state.view === "landing")) go(state.mode, state.step);
    else if (buildingVisit) returnToCity();
    else if (state.block) go("navaro");
    else if (selected) go("explore");
    else if (collapsed) {
      collapsed = false;
      render(false);
    }
    return;
  }
  if (e.target.matches("input,select")) return;
  if (e.key === "/") {
    e.preventDefault();
    openSearch();
  }
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    const sign = e.key === "ArrowRight" ? 1 : -1;
    if (state.mode === "explore") map.panBy([sign * 100, 0], { animate: false });
    else change(state.step + sign);
  }
  if (e.key === "+" || e.key === "=" || e.key === "-") zoomVisible(e.key === "-" ? -0.85 : 0.85);
});
map.on("move zoom resize", () => {
  pointerDetail();
  drawSoon();
});
map.on("mouseout", () => pointerDetail());
for (const type of ["pointerover", "focusin"])
  $("#panel").addEventListener(type, (e) => highlightArea(e.target.closest(".areaRow")?.dataset.pick || ""));
for (const type of ["pointerleave", "focusout"]) $("#panel").addEventListener(type, () => highlightArea(""));
map.on("mousemove", (e) => {
  const item = hit(e.containerPoint);
  $("#map").style.cursor = item ? "pointer" : "";
  pointerDetail(item, e.containerPoint);
});
map.on("click", (e) => {
  const item = hit(e.containerPoint);
  if (item?.kind === "expand") focusGroup(item.value);
  else if (item?.kind === "islander") visitIslandPlace(item.value);
  else if (item?.kind === "endpoint") inspectEnd();
  else if (item?.kind === "landing") toggleLanding();
  else if (item?.kind === "door") {
    if (streetSplit !== null && item.block) state.layout = item.block.layout;
    visitBuilding(item.value);
  } else if (item?.kind === "city") go("navaro", item.value);
  else if (item) item.kind === "step" ? change(item.value) : pick(item.value);
});
for (const type of ["wheel", "pointerdown"])
  $("#map").addEventListener(type, () => cancelAnimationFrame(motion), { passive: true });
let resizing;
window.addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => {
    resizing = 0;
    // Let render fit the new zoom before Leaflet checks the bounds on moveend.
    map.invalidateSize({ animate: false, debounceMoveend: true });
    render(true, true, true);
  }, 80);
});
async function restore() {
  // Discard any address still loading for the previous URL.
  selectionNumber++;
  if (leaveForStories()) return;
  if (directory && location.hash === "#demos") showDemos();
  else if (directory?.open) directory.close();
  stopWalk(true);
  buildingVisit = null;
  $("#toast").hidden = true;
  stopVillagePlayback();
  state = locationState();
  streetRange.value = 50;
  collapsed = false;
  selected = null;
  if (villageMode(state.mode) && state.pick && !state.pick.startsWith("D-"))
    visitIslandPlace(state.pick, true);
  else if ((state.mode === "navaro" || villageMode(state.mode)) && state.pick)
    await visitBuilding(state.pick, true);
  else if (state.mode === "explore" && state.pick) await pick(state.pick, true);
  else render(true, true);
}
window.addEventListener("hashchange", restore);
$("#edition").textContent =
  count(bundle.buildings) +
  " buildings and " +
  count(bundle.doors) +
  " entrances use the G2 chart, A4 addresses and H3 housing. Population and services use P2 on 1 January 2026.";
$("#sources").textContent =
  "Solmara Atlas · DPG Collaborative\nLeaflet 1.9.4 · UTM 44S\n" +
  bundle.versions.published +
  " published inputs preserved by P2\nEdition and manifest checksums\n" +
  Object.entries(bundle.versions)
    .filter(([key]) => key !== "published")
    .map(([key, value]) => key + "  " + value)
    .join("\n");
thumbnails();
await restore();
$("#loading").hidden = true;

// Keep the measured parts of an entrance separate from illustrated scenery.
function addressDetail(d, index) {
  const facts = doorSummary(d, index);
  const route = cityMetres(d, mappedApproach(d, index));
  const plot = cityMetres(d, d.buildings[d.doors[index][1]][0]);
  const other = d.doors[facts.other];
  const raw = localCache.get(d.id);
  const design = proposedCity(raw);
  const city = !!raw.fabric.plan;
  return {
    ...facts,
    ...approachComparison(raw, design, d, index),
    style: city
      ? capital.areas[d.fabric.profiles[d.doors[index][1]][0]].name
      : d.fabric.style || (d.fabric.village === "pyr" ? "Island footpaths" : "Hillside paths"),
    route,
    plot,
    second: other?.[4],
    otherName: other && (sites.get(other[3])?.name || other[0]),
  };
}
function addressActions(detail, placeId, guide) {
  if (!detail) return "";
  const { metres, other, second, otherName } = detail;
  return (
    row(
      detail.showPath ? "city" : "walk",
      detail.showPath ? "Back to the entrance" : "See the full path",
      count(metres) + (detail.designed ? " m · Designed approach in plan" : " m · Mapped approach in plan"),
      "data-approach"
    ) +
    (detail.comparison !== null
      ? row(
          "pin",
          detail.designed
            ? detail.moved
              ? "Show registered position"
              : "Show registered approach"
            : "Show street design",
          count(detail.comparison) + " m · Door to street",
          detail.designed ? 'data-layout="register"' : 'data-layout="proposed"'
        )
      : "") +
    (second
      ? row(
          "pin",
          esc(otherName),
          "Other entrance · " + esc(second),
          guide ? 'data-door="' + esc(second) + '"' : 'data-pick="' + esc(placeId) + "." + other + '"'
        )
      : "")
  );
}
function addressPanel(s) {
  const a = s.detail;
  return (
    "<section data-address-detail>" +
    cityFacts([
      [a.floors, a.floors === 1 ? "storey" : "storeys"],
      [a.built, "built"],
      [a.roof, "roof form"],
    ]) +
    fact("Setting", esc(a.style)) +
    fact("Building", esc(a.kind)) +
    fact("Roof", esc(a.material)) +
    addressActions(a, s.place, false) +
    '<p class="cityFine">' +
    (a.moved
      ? "The street design moves this building and its approach. "
      : a.designed
        ? "The entrance stays in place. The street design changes the approach. "
        : "This is the registered entrance. ") +
    "Travel times use the register.</p></section>"
  );
}
