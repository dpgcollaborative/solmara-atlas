const countryStats = {
  ...atlas.counts,
  older: atlas.places.reduce((n, p) => n + p.older, 0),
  residents: atlas.places.reduce((n, p) => n + p.residents, 0),
};
const levelNames = {
  district: "Districts",
  commune: "Communes",
  settlement: "Settlements",
  street: "Streets",
};
function layerBar() {
  const choice = layers.find((a) => a[0] === state.layer);
  return (
    '<div class="top layerBar"><label>' +
    icon(choice[2]) +
    '<select id="layerSelect" aria-label="Map layer">' +
    layers
      .map(
        ([k, name]) =>
          '<option value="' + k + '" ' + (state.layer === k ? "selected" : "") + ">" + name + "</option>"
      )
      .join("") +
    "</select>" +
    icon("chevron") +
    '</label><button data-layer="places" class="layersBack" title="All layers">' +
    icon("grid") +
    'Layers</button><button id="collapse" aria-label="Hide panel" title="Hide panel">' +
    icon("panel") +
    "</button></div>"
  );
}
function optionsForTheme() {
  if (state.layer === "older")
    return tabs("measure", [
      ["share", "Share"],
      ["people", "People"],
    ]);
  if (state.layer !== "access") return "";
  return (
    weatherSwitch() +
    (state.weather === "rain"
      ? '<label class="sensitivity"><input type="checkbox" id="delay" ' +
        (state.delay ? "checked" : "") +
        ">Add 15 min at settlement proxies</label>"
      : "")
  );
}
function areaSummary(p) {
  const age = state.layer === "older",
    people = age && state.measure === "people";
  const n = age ? p.older : p[accessKey()],
    fraction = percent(n / p.residents);
  const label = age ? "aged 65+" : "at a stop within 60 min";
  return (
    '<div class="summaryStat"><strong>' +
    (people ? count(n) : fraction) +
    "</strong><span><b>" +
    (people ? fraction : count(n)) +
    "</b> of " +
    count(p.residents) +
    " residents<br>" +
    label +
    "</span></div>"
  );
}
function directorySummary(area) {
  const items = area
    ? registrations(state.layer, area.level).get(area.id) || []
    : atlas.sites.filter((s) => categories[state.layer].test(s.service));
  const distinct = new Set(items.map((s) => s.door).filter(Boolean)).size;
  const planned = items.filter((s) => s.source === "scenario").length;
  const visits = items.filter((s) => s.service.includes("outreach")).length;
  const facts = [];
  if (state.layer === "markets") {
    facts.push(items.length - planned + " established", planned + " proposed");
  } else {
    if (planned) facts.push(count(planned) + (planned === 1 ? " scenario entry" : " scenario entries"));
    if (visits) facts.push(count(visits) + (visits === 1 ? " visiting service" : " visiting services"));
  }
  return (
    '<div class="summaryStat"><strong>' +
    count(items.length) +
    "</strong><span>directory entries<br>" +
    count(distinct) +
    (distinct === 1 ? " distinct mapped entrance" : " distinct mapped entrances") +
    "</span></div>" +
    (facts.length ? '<p class="directoryNote">' + facts.join(" · ") + "</p>" : "")
  );
}
function keySlot() {
  return '<div id="mapKey" aria-live="polite"></div>';
}
function streetTown() {
  if (!box || currentLevel !== "street" || state.layer !== "older") return;
  const [l, t, r, b] = range();
  const town = selected?.place
    ? places.get(selected.place)
    : selected?.residents && !selected.level
      ? selected
      : null;
  if (town) {
    const [x, y] = pixel(selected.xy);
    if (x >= l && x <= r && y >= t && y <= b) return town;
  }
  let best = Infinity,
    closest;
  for (const p of bySize) {
    if (!visible(p.bounds)) continue;
    for (const [w, s, size] of p.blocks) {
      const [x, y] = pixel([w + size / 2, s + size / 2]);
      const margin = (size * scale) / 2;
      if (x < l - margin || x > r + margin || y < t - margin || y > b + margin) continue;
      const distance = Math.hypot(x - (l + r) / 2, y - (t + b) / 2);
      if (distance < best) {
        best = distance;
        closest = p;
      }
    }
  }
  return closest;
}
function mapLegend(town) {
  const zoom = levelNames[currentLevel];
  if (theme === "directory") {
    return (
      '<div class="legendTitle">' +
      zoom +
      '<span>Directory entries</span></div><p class="detail">Select a marker to see what’s there. A double ring groups nearby locations.</p>'
    );
  }
  if (theme === "times") {
    return (
      '<div class="legendTitle">' +
      (currentLevel === "street" ? "Network and homes" : "Roads and trails") +
      "<span>Minutes</span></div>" +
      '<div class="bands">' +
      bandColors.map((c, i) => '<span style="--swatch:' + c + '">' + bandNames[i] + "</span>").join("") +
      "</div>" +
      '<div class="stopKey"><i>+</i> Hospital stop <i>+</i> Settlement proxy</div>' +
      '<p class="detail">' +
      (currentLevel === "street"
        ? "Home times include the walk to the road. Pale roofs have no resident time."
        : "Times follow roads and trails. The model includes ferry journeys.") +
      "</p>" +
      (broad()
        ? '<button class="viewLink" data-view="auto">' +
          icon("globe") +
          "Show coverage by " +
          currentLevel +
          "</button>"
        : "")
    );
  }
  const area = broad() ? zoom : "Settlements";
  if (currentLevel === "street" && state.layer === "older") {
    const label = town
      ? '<div class="legendTitle">' +
        esc(town.name) +
        '<span>Settlement total</span></div><p class="detail"><b>' +
        count(town.older) +
        "</b> of " +
        count(town.residents) +
        " residents aged 65+ (" +
        percent(rateOf(town)) +
        ").</p>"
      : '<p class="detail">No inhabited blocks in view.</p>';
    return (
      label +
      '<p class="detail">' +
      (theme === "people" ? "Zoom out to compare settlement totals." : "Blocks share one settlement value.") +
      " Individual ages are never mapped.</p>"
    );
  }
  if (theme === "people") {
    const sizes =
      currentLevel === "district"
        ? [1000, 5000, 20000]
        : currentLevel === "commune"
          ? [500, 2000, 8000]
          : [100, 1000, 4000];
    return (
      '<div class="legendTitle">' +
      area +
      '<span>People aged 65+</span></div><div class="circleKey">' +
      sizes
        .map(
          (n) =>
            '<span><i style="width:' +
            2 * radiusFor(n) * gainFor(currentLevel) +
            'px"></i>' +
            count(n) +
            "</span>"
        )
        .join("") +
      "</div>"
    );
  }
  const { stops, colors } = scales[state.layer],
    age = state.layer === "older";
  return (
    '<div class="legendTitle">' +
    area +
    "<span>" +
    (age ? "Share aged 65+" : "Share within 60 min") +
    "</span></div>" +
    '<div class="ramp" style="background:linear-gradient(90deg,' +
    colors.join(",") +
    ')"></div><div class="ticks">' +
    stops
      .map(
        (v, i) =>
          "<span>" + (age && i === 0 ? "≤" : age && i === stops.length - 1 ? "≥" : "") + v + "%</span>"
      )
      .join("") +
    "</div>" +
    (age
      ? !broad()
        ? '<p class="detail">Shading shows the settlement share on occupied blocks. Individual ages are never mapped.</p>'
        : ""
      : '<button class="viewLink" data-view="times">' +
        icon("clock") +
        "Show travel times on roads and trails</button>")
  );
}
function rankedList() {
  const parent = selected?.level ? selected : null;
  const level =
    parent?.level === "commune"
      ? "settlement"
      : parent?.level === "district"
        ? "commune"
        : broad()
          ? currentLevel
          : "settlement";
  const groups = theme === "directory" ? registrations(state.layer, level) : null;
  const score = (p) => (groups ? groups.get(p.id)?.length || 0 : theme === "people" ? p.older : rateOf(p));
  const access = state.layer === "access";
  const rows = levels[level]
    .filter((p) => (!parent || (p.parent || p.communeId) === parent.id) && (!groups || groups.has(p.id)))
    .sort((a, b) => (access ? 1 : -1) * (score(a) - score(b)) || b.residents - a.residents);
  const title = groups
    ? "Most entries"
    : access
      ? "Lowest coverage"
      : theme === "people"
        ? "Most people"
        : "Highest share";
  const list = rows
    .map((p) => {
      const value = groups ? count(score(p)) : theme === "people" ? count(p.older) : percent(rateOf(p));
      const swatch = groups
        ? directoryColors[state.layer]
        : theme === "people"
          ? peopleInk
          : rateColor(state.layer, rateOf(p));
      const n = access ? p[accessKey()] : p.older;
      const desc = groups
        ? count(p.residents) + " residents"
        : theme === "people"
          ? percent(rateOf(p)) + " of " + count(p.residents)
          : count(n) + " of " + count(p.residents);
      return (
        '<button class="areaRow" data-pick="' +
        p.id +
        '"><i style="background:' +
        swatch +
        '"></i><span>' +
        esc(p.name) +
        "<small>" +
        desc +
        "</small></span><b>" +
        value +
        "</b>" +
        icon("chevron") +
        "</button>"
      );
    })
    .join("");
  return '<div class="legendTitle">' + levelNames[level] + "<span>" + title + "</span></div>" + list;
}
function syncKey() {
  const slot = $("#mapKey");
  if (!slot) return;
  const town = streetTown();
  const signature = [currentLevel, theme, small, town?.id].join("-");
  if (slot.dataset.key === signature) return;
  slot.dataset.key = signature;
  slot.innerHTML = mapLegend(town);
  const list = $("#areaList");
  if (list && list.dataset.level !== currentLevel) {
    list.dataset.level = currentLevel;
    list.innerHTML = rankedList();
  }
  document.documentElement.style.setProperty("--sheet", $("#panel").offsetHeight + "px");
}
function themePanel() {
  const region = selected?.level ? selected : null;
  const age = state.layer === "older",
    access = state.layer === "access";
  const heading = region
    ? esc(areaName(region))
    : age
      ? "Where do older people live?"
      : access
        ? "Within an hour?"
        : keyName(state.layer);
  const subtitle = access ? "Modelled journeys from home to a hospital stop." : "";
  const n = region || countryStats;
  const help = access
    ? (state.weather === "rain"
        ? n.dry === n[accessKey()]
          ? "Coverage is the same as on a dry day. "
          : count(n.dry - n[accessKey()]) + " fewer residents within an hour than on a dry day. "
        : "") + "The model ends at the stop, before admission or care."
    : age && !region
      ? state.measure === "people"
        ? "Circle area shows the count at each zoom level."
        : "Zoom in from districts to communes, then to inhabited blocks in each settlement."
      : "";
  return (
    layerBar() +
    '<section class="themePanel">' +
    (access && !region ? '<div class="accessIntro">' : "") +
    "<h2>" +
    heading +
    "</h2>" +
    (subtitle ? "<p>" + subtitle + "</p>" : "") +
    (access && !region ? "</div>" : "") +
    (access || age ? areaSummary(n) : directorySummary(region)) +
    optionsForTheme() +
    keySlot() +
    (help ? '<p class="explain">' + help + "</p>" : "") +
    '<div id="areaList"></div></section>'
  );
}
function stopPanel(s) {
  const p = places.get(s.place);
  return (
    layerBar() +
    "<h2>" +
    esc(s.name) +
    "</h2><p>" +
    esc(p.name) +
    " · " +
    esc(p.district) +
    " district</p>" +
    "<p>" +
    (s.proxy
      ? "The model ends at the settlement centre. The final trip to the service is unknown."
      : "The model ends at this travel stop. The entrance may be elsewhere.") +
    "</p>" +
    optionsForTheme() +
    keySlot() +
    "<h3>Hospitals using this stop</h3>" +
    s.sites.map((id) => lineFor(sites.get(id))).join("")
  );
}
function placeTheme(s) {
  if (state.layer === "places") return "";
  const summary = s.residents && (state.layer === "older" || state.layer === "access") ? areaSummary(s) : "";
  let detail = "";
  if (state.layer === "access" && s.bands !== undefined) {
    const band = s.bands?.[runsByKey[accessKey()]];
    const duration = band == null ? "No resident time" : bandNames[band] + (band === 5 ? "" : " min");
    detail = fact("Home to hospital stop", duration);
  }
  return '<div class="themePanel">' + summary + detail + optionsForTheme() + keySlot() + "</div>";
}
