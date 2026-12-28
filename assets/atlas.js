(() => {
  "use strict";
  const { atlas, context, travel, gazetteer } = globalThis.solmara;
  const L = globalThis.L;
  const get = (id) => document.getElementById(id);
  const url = new URL(location.href);
  const { language, direction, t } = globalThis.atlasLocale(url.searchParams.get("lang"));
  document.documentElement.lang = language;
  document.documentElement.dir = direction;
  document.title = t("brand") + " | DPG Collaborative";
  document.querySelector('meta[name="description"]').content = t("lede");
  document.querySelector(".brand").href = url.href.split("#")[0];
  for (const node of document.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.dataset.i18n);
  }
  for (const node of document.querySelectorAll("[data-i18n-aria]")) {
    node.setAttribute("aria-label", t(node.dataset.i18nAria));
  }
  const languageSelect = get("atlas-language");
  const mapToggles = "input[name=layer], .ce-grid input";
  languageSelect.value = language;
  languageSelect.addEventListener("change", () => {
    const next = new URL(location.href);
    next.searchParams.set("lang", languageSelect.value);
    const view = document.querySelector('[data-view][aria-pressed="true"]')?.dataset.view;
    const center = map.getCenter();
    const changed = [...document.querySelectorAll(mapToggles)]
      .filter(input => input.checked !== input.defaultChecked).map(input => input.id || input.value);
    const state = {
      view: view === "country" ? "" : view,
      camera: view ? "" : [center.lat.toFixed(6), center.lng.toFixed(6), map.getZoom()].join(","),
      shading: shadingSelect.value === "relief" ? "" : shadingSelect.value,
      toggle: changed.join(","),
      ...explorer.state(),
    };
    for (const [key,value] of Object.entries(state)) {
      if (value) next.searchParams.set(key,value);
      else next.searchParams.delete(key);
    }
    location.assign(next);
  });

  const fmt = new Intl.NumberFormat(language, { maximumFractionDigits: 1 });
  const map = L.map("map", { zoomSnap: 0.25, maxZoom: 18, zoomControl: false });
  L.control.zoom({ zoomInTitle: t("zoomIn"), zoomOutTitle: t("zoomOut") }).addTo(map);
  map.on("popupopen", ({ popup }) => {
    popup.getElement().querySelector(".leaflet-popup-close-button")?.setAttribute("aria-label", t("close"));
  });
  L.control.scale({ imperial: false }).addTo(map);
  for (const [name, depth] of [["land", 300], ["shade", 310], ["water", 320], ["transport", 330], ["borders", 340], ["selection", 350], ["places", 410]]) {
    map.createPane(name).style.zIndex = String(depth);
  }

  function detail(title, fields) {
    const box = document.createElement("div");
    const heading = document.createElement("strong");
    heading.textContent = title;
    box.append(heading);
    for (const field of fields.filter(Boolean)) {
      const line = document.createElement("p");
      line.textContent = field;
      box.append(line);
    }
    return box;
  }

  function geo(data, pane, style, fields) {
    return L.geoJSON(data, {
      pane,
      interactive: Boolean(fields),
      style,
      onEachFeature(feature, layer) {
        if (fields) {
          const p = feature.properties;
          layer.bindPopup(() => detail(p.name ?? p.settlementName ?? p.reach_id, fields(p)));
        }
      },
    });
  }

  const land = geo(atlas.land, "land", { color: "#5d807b", fillColor: "#ece5c9", weight: 1.6, fillOpacity: 1 }).addTo(map);
  const bounds = land.getBounds();
  geo(atlas.provinces, "borders", { color: "#344e48", weight: 2.2, fill: false }, (p) => [`${t("province")} · ${p.code}`]).addTo(map);
  const prominent = new Set(["Marindi", "Eastmere", "Lydessa", "Ketterin", "Carrowen Harbour", "Pyr Village", "Nor Village"]);
  const places = L.geoJSON(atlas.settlements, {
    pane: "places",
    pointToLayer(feature, latlng) {
      const p = feature.properties;
      const marker = L.circleMarker(latlng, {
        pane: "places", className: "settlement-marker", radius: p.isCapital ? 5 : 2.8,
        color: p.isCapital ? "#fffafa" : "#4c5b49", weight: 1.4,
        fillColor: p.isCapital ? "#a34b25" : "#f9f8e8", fillOpacity: 1,
      });
      marker.bindTooltip(p.name, { className: "settlement-label", direction: "right", offset: [4, 0] });
      return marker;
    },
    onEachFeature({ properties: p }, marker) {
      marker.on("click", () => explorer.place(p.id));
    },
  }).addTo(map);

  function updatePlaceLabels() {
    for (const marker of places.getLayers()) {
      const { isCapital, name } = marker.feature.properties;
      const visible = isCapital || prominent.has(name) && map.getZoom() >= 8.5 || map.getZoom() >= 10.75;
      const tooltip = marker.getTooltip();
      if (tooltip.options.permanent !== visible) {
        // Keep the village name clear of the service cluster to its east.
        const west = name === "Nor Village";
        marker.unbindTooltip().bindTooltip(name, {
          className: "settlement-label", direction: west ? "left" : "right",
          offset: [west ? -16 : 16, 0], permanent: visible,
        });
      }
    }
  }
  map.on("zoomend", updatePlaceLabels);

  const communeStats = new Map(context.communes.map((p) => [p.communeCode, p]));
  const districtStats = new Map(context.population.features.map(({ properties: p }) => [p.districtCode, p]));
  const zoneColor = Object.fromEntries(context.developmentZones.map((zone) => [zone.id, zone.color]));
  const coverageColor = { "reliable-4g": "#287b78", "patchy-4g": "#edb451", "voice-only": "#aa7359", none: "#958ba7" };
  const heightColors = ["#eae5c5", "#d5d4ac", "#b5b992", "#939b77", "#6c765d"];
  const densityColors = ["#dde8c6", "#aed8cf", "#6db6af", "#378e91", "#225a70"];
  const densityEdges = [100, 250, 500, 1000];
  const densityRank = (density) => densityEdges.filter((edge) => density >= edge).length;
  const stats = (p) => [
    p.code ?? p.districtCode,
    p.zone && t(p.zone),
    Number.isFinite(p.residents) && `${fmt.format(p.residents)} ${t("residents")}`,
    Number.isFinite(p.density) && `${fmt.format(p.density)} ${t("density")}`,
  ];

  function shading(data, color, fields, opacity = 0.65) {
    return geo(data, "shade", ({ properties }) => ({
      stroke: false, fillColor: color(properties), fillOpacity: opacity,
    }), fields);
  }

  function intervals(edges, unit, colors, limit) {
    return colors.map((color, i) => {
      const low = edges[i - 1];
      const high = edges[i] === undefined ? limit : edges[i] - 1;
      const range = i === 0 ? t("below") + " " + fmt.format(edges[0])
        : high === undefined ? fmt.format(low) + "+"
        : fmt.format(low) + "–" + fmt.format(high);
      return [range + " " + unit, color];
    });
  }

  const themes = {
    relief: {
      layer: shading(atlas.relief, (p) => heightColors[p.band], null, 1),
      legend: intervals([200, 600, 1500, 2300], t("meters"), heightColors, 3000),
    },
    zones: {
      layer: shading(atlas.communes, (p) => zoneColor[communeStats.get(p.code).zone], (p) => stats({ ...p, ...communeStats.get(p.code) })),
      legend: context.developmentZones.map((zone) => [t(zone.id), zone.color]),
    },
    population: {
      layer: shading(context.population, (p) => densityColors[densityRank(p.density)], stats),
      legend: intervals(densityEdges, t("density"), densityColors),
    },
    coverage: {
      layer: shading(context.coverage, (p) => coverageColor[p.mobile], (p) => [t(p.mobile)]),
      legend: Object.entries(coverageColor).map(([key, color]) => [t(key), color]),
    },
    none: { legend: [] },
  };

  const sites = new Map(globalThis.solmaraCountry.sites.map(site => [site.id, site]));
  const serviceLinks = L.layerGroup();
  for (const site of sites.values()) {
    if (!site.link) continue;
    const target = sites.get(site.link);
    const health = site.category === "health";
    L.polyline([[site.latitude, site.longitude], [target.latitude, target.longitude]], {
      className: "service-link", color: health ? "#315b83" : "#996125",
      weight: 2.6, dashArray: health ? "10 3" : "3 5",
    }).bindPopup(() => detail(t(health ? "referral" : "handoff"), [site.name, t("to") + " " + target.name]))
      .addTo(serviceLinks);
  }
  const healthStyle = {
    "referral-hospital": [7.5, "#8f1d3f"], "district-hospital": [6.5, "#8f1d3f"],
    "health-centre": [4.8, "#e0708f"], "nursing-station": [3.4, "#f9d3dc"],
  };
  const healthRank = Object.keys(healthStyle);
  const byRank = (a, b) => healthRank.indexOf(b.properties.level) - healthRank.indexOf(a.properties.level);
  // Hospitals come last, so they stay on top of the smaller facilities nearby.
  const healthNetwork = L.geoJSON([...globalThis.solmaraHealth.features].sort(byRank), {
    pointToLayer({ properties: { level } }, latlng) {
      const [radius, fillColor] = healthStyle[level];
      return L.circleMarker(latlng, {
        pane: "places", className: "health-facility", radius, fillColor, fillOpacity: 1, color: "#4d1226", weight: 1.1,
      });
    },
    onEachFeature({ properties: p }, marker) {
      const power = p.power === "grid" && p.reliablePower === "no" ? "weakGrid" : p.power;
      const line = (key, value) => `${t(key)} · ${value}`;
      marker.bindPopup(() => detail(p.name, [
        `${t(p.level)} · ${p.settlementName} · ${p.id}`,
        p.catchmentPopulation && line("firstContact", fmt.format(p.catchmentPopulation)),
        p.beds && line("beds", fmt.format(p.beds)),
        [["midwives", p.midwives], ["nurses", p.nurses]].filter(([, n]) => n).map(([key, n]) => line(key, fmt.format(n))).join(" · "),
        line("power", t(power)), line("supply", t(p.water)), line("internet", t(p.connection)),
        p.refersTo && line("refersTo", p.refersToName),
      ]));
    },
  });
  const registrationOffices = L.geoJSON(globalThis.solmaraRegistration, {
    pointToLayer({ properties: { name } }, latlng) {
      const icon = L.divIcon({ className: "registration-office", iconSize: [20, 20], html: '<span class="office-diamond"></span>' });
      return L.marker(latlng, { icon, title: name, alt: name });
    },
    onEachFeature({ properties: p }, marker) {
      marker.bindPopup(() => detail(p.name, [
        `${t("registrationOffice")} · ${p.settlementName} · ${p.id}`,
        `${t("officeDistrict")} · ${p.districtName}`,
        `${t("districtBirths")} · ${fmt.format(p.districtBirths)}`,
        `${t("registeredInYear")} · ${fmt.format(p.registeredWithinOneYearPercent)}%`,
      ]));
    },
  });
  const {farms, built, streets} = globalThis.createLandLayers(map, L);
  const layers = {
    healthNetwork,
    registrationOffices,
    serviceLinks,
    districts: geo(atlas.districts, "borders", { color: "#61746a", weight: 1.1, fill: false, dashArray: "4 4" }, (p) => stats({ ...p, ...districtStats.get(p.code) })),
    communes: geo(atlas.communes, "borders", { color: "#65665d", weight: 0.8, fill: false, dashArray: "2 4" }, (p) => stats({ ...p, ...communeStats.get(p.code) })),
    transport: L.layerGroup([
      geo(atlas.roads, "transport", ({ properties: p }) => ({ color: "#945d43", opacity: 0.72, weight: p.class === "main road" ? 1.75 : 0.95, dashArray: p.class.includes("trail") ? "3 3" : null })),
      geo(atlas.ferries, "transport", { color: "#166677", weight: 1.6, dashArray: "5 5" }, (p) => [`${p.origin} ${t("to")} ${p.destination}`, `${fmt.format(p.lengthKm)} ${t("km")} · ${p.code}`]),
    ]),
    water: L.layerGroup([
      geo(atlas.rivers, "water", ({ properties: p }) => ({
        color: "#297c96", weight: p.importance === 1 ? 1.8 : 0.9, opacity: 0.8,
        dashArray: p.season === "intermittent" ? "3 3" : null,
        className: "stream " + (p.importance === 1 ? "principal" : "minor"),
      }), (p) => [t(p.season === "intermittent" ? "seasonalFlow" : p.season), t("basin") + " · " + p.basin_id]),
      geo(atlas.lakes, "water", { color: "#488ca1", fillColor: "#9dcbd3", fillOpacity: 1, weight: 1.2 }, () => [t("lake")]),
    ]),
    built,
    farmland: farms,
    gazetteer: L.geoJSON(gazetteer, {
      pointToLayer(_feature, latlng) {
        return L.circleMarker(latlng, { pane: "places", radius: 2.8, color: "#31453b", weight: 1, fillColor: "#fcf9ed", fillOpacity: 1 });
      },
      onEachFeature({ properties: p }, marker) {
        marker.bindPopup(() => detail(p.name, [`${t(p.place_type)} · ${p.place_id}`, `${p.commune_name} · ${p.commune_code}`, `${fmt.format(p.residents)} ${t("residents")}`, `${fmt.format(p.elevation_m)} m · ${t(p.mobile)}`, `${t("basin")} · ${p.basin_id}`]));
      },
    }),
  };
  const shadingSelect = get("shading");
  let activeTheme;
  function updateShading() {
    activeTheme?.layer?.remove();
    activeTheme = themes[shadingSelect.value];
    // Keep terrain behind the town, and thematic fills above it but below water and transport.
    map.getPane("shade").style.zIndex = activeTheme === themes.relief ? "310" : "319";
    activeTheme.layer?.addTo(map);
    const items = activeTheme.legend.map(([name, color]) => {
      const item = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.background = color;
      swatch.setAttribute("aria-hidden", "true");
      item.append(swatch, name);
      return item;
    });
    get("legend").replaceChildren(...items);
  }
  shadingSelect.addEventListener("change", () => {
    explorer.clearTheme();
    updateShading();
  });
  updateShading();
  for (const checkbox of document.querySelectorAll("input[name=layer]")) {
    const update = () => {
      if (checkbox.value === "built") document.querySelector(".land-key").hidden = !checkbox.checked;
      if (checkbox.value === "healthNetwork") document.querySelector(".health-key").hidden = !checkbox.checked;
      if (checkbox.checked) layers[checkbox.value].addTo(map);
      else layers[checkbox.value].remove();
    };
    checkbox.addEventListener("change", update);
    update();
  }

  function updateStreets() {
    if (map.getZoom() >= 12 && map.hasLayer(layers.transport)) streets.addTo(map);
    else streets.remove();
  }
  layers.transport.on("add remove", updateStreets);
  map.on("zoomend", updateStreets);
  const areaSelect = get("find-area");
  const areas = new Map();
  for (const [level, features] of [[t("provinces"), atlas.provinces.features], [t("districts"), atlas.districts.features], [t("communes"), atlas.communes.features]]) {
    const group = document.createElement("optgroup");
    group.label = level;
    for (const f of [...features].sort((a, b) => a.properties.name.localeCompare(b.properties.name))) {
      const { code, name } = f.properties;
      areas.set(code, f);
      group.append(new Option(`${name} · ${code}`, code));
    }
    areaSelect.append(group);
  }
  let selectedArea;
  const views = {
    country: bounds.pad(0.04),
    navaro: L.latLngBounds([[-10.185, 80.085], [-10.067, 80.220]]),
    marindi: L.latLngBounds([[-10.356, 79.168], [-10.302, 79.214]]),
  };
  function chooseView(view) {
    for (const button of document.querySelectorAll("[data-view]")) {
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    }
  }
  map.fitBounds(views.country, { padding: [16, 16], maxZoom: 12.5, animate: false });
  map.on("moveend", () => chooseView(null));
  const explorer = globalThis.mountExplorer({
    map, L, container: get("country-explorer"), language,
    communes: atlas.communes, districts: atlas.districts,
    onFocus: () => {
      get("travel").open = false;
      chooseView(null);
    },
    onTheme: () => {
      shadingSelect.value = "none";
      updateShading();
    },
  });
  const showView = (view) => {
    get("travel").open = false;
    explorer.reset();
    selectedArea?.remove();
    areaSelect.value = "";
    map.closePopup();
    map.fitBounds(views[view], { padding: [16, 16], maxZoom: view === "marindi" ? 14 : 12.5, animate: false });
    chooseView(view);
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => showView(button.dataset.view));
  }
  const initialView = url.searchParams.get("view");
  if (Object.hasOwn(views, initialView)) showView(initialView);
  areaSelect.addEventListener("change", () => {
    selectedArea?.remove();
    const area = areas.get(areaSelect.value);
    if (!area) {
      showView("country");
      return;
    }
    selectedArea = geo(area, "selection", { color: "#94471d", fill: false, weight: 2.7 }).addTo(map);
    const extent = selectedArea.getBounds();
    map.fitBounds(extent, { padding: [35, 35], maxZoom: 13, animate: false });
    chooseView(null);
    const p = area.properties;
    explorer.area(p.code);
    const nameAndCounts = communeStats.get(p.code) ?? districtStats.get(p.code) ?? {};
    L.popup({ autoPan: false }).setLatLng(extent.getCenter())
      .setContent(detail(p.name, stats({ ...p, ...nameAndCounts }))).openOn(map);
  });

  const from = get("travel-from");
  for (const p of context.communities.features.map((f) => f.properties).sort((a, b) => a.settlementName.localeCompare(b.settlementName))) {
    from.append(new Option(p.settlementName, p.settlementId, false, p.settlementName === "Orvan"));
  }
  const travelOptions = [from, get("travel-to"), get("travel-mode"), get("travel-season")];
  const routes = new Map(travel.routes.features.map((feature) => [feature.properties.travelId, feature]));
  const times = new Map(travel.times.features.map((feature) => [feature.properties.travelId, feature]));
  const travelLayer = L.layerGroup().addTo(map);
  function duration(minutes) {
    const hours = Math.floor(minutes / 60);
    const minutesText = fmt.format(minutes % 60) + " " + t("minute");
    return hours ? fmt.format(hours) + " " + t("hour") + " " + minutesText : minutesText;
  }
  function updateTravel() {
    const [community, destination, mode, selected] = travelOptions.map((select) => select.value);
    travelLayer.clearLayers();
    const output = get("travel-result");
    output.replaceChildren();
    if (!get("travel").open) return;
    explorer.reset();
    const start = context.communities.features.find((f) => f.properties.settlementId === community);
    const [lon, lat] = start.geometry.coordinates;
    const paintedBounds = L.latLngBounds([[lat, lon], [lat, lon]]);
    L.circleMarker([lat, lon], { pane: "places", color: "#fff", weight: 2, radius: 6, fillColor: "#116866", fillOpacity: 1 }).addTo(travelLayer);
    for (const [season, name] of [["dry", t("dry")], ["rainy", t("rainy")]]) {
      const id = [community, destination, season, mode].join("/");
      const result = times.get(id)?.properties;
      const line = document.createElement("p");
      const caption = document.createElement("strong");
      caption.textContent = name + " ";
      const label = result?.status !== "reachable" ? t(result?.status ?? "missing")
        : result.minutes === 0 ? t("sameSettlement") + " · " + result.destinationName
        : `${duration(result.minutes)} ${t("to")} ${result.destinationName}`;
      line.append(caption, label);
      output.append(line);
      if (season === selected && routes.has(id)) {
        const route = geo(routes.get(id), "selection", { color: "#116866", weight: 4.6, opacity: 0.9 }).addTo(travelLayer);
        paintedBounds.extend(route.getBounds());
      }
    }
    map.closePopup();
    map.fitBounds(paintedBounds, { padding: [40, 40], maxZoom: 11.5, animate: false });
    chooseView(null);
  }
  get("travel").addEventListener("toggle", updateTravel);
  travelOptions.forEach((select) => select.addEventListener("change", updateTravel));
  updatePlaceLabels();
  const shadingKey = url.searchParams.get("shading");
  if (Object.hasOwn(themes, shadingKey)) {
    shadingSelect.value = shadingKey;
    updateShading();
  }
  const changed = new Set((url.searchParams.get("toggle") || "").split(","));
  for (const input of document.querySelectorAll(mapToggles)) {
    if (!changed.has(input.id || input.value)) continue;
    input.checked = !input.defaultChecked;
    input.dispatchEvent(new Event("change"));
  }
  explorer.restore(url.searchParams);
  const [lat, lon, zoom] = (url.searchParams.get("camera") || "").split(",").map(Number);
  if ([lat, lon, zoom].every(Number.isFinite) && bounds.pad(0.2).contains([lat, lon])
      && zoom >= map.getMinZoom() && zoom <= map.getMaxZoom()) {
    map.setView([lat, lon], zoom, { animate: false });
  }
})();
