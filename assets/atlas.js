(() => {
  "use strict";
  const { atlas, context, travel, gazetteer } = globalThis.solmara;
  const L = globalThis.L;
  const get = (id) => document.getElementById(id);
  const fmt = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
  const label = (value) => value?.replaceAll("-", " ").replace(/^./, (letter) => letter.toUpperCase());
  const map = L.map("map", { zoomSnap: 0.25, maxZoom: 15 });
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
          layer.bindPopup(() => detail(p.name ?? p.settlementName, fields(p)));
        }
      },
    });
  }

  function facilityLayers(features) {
    const sites = new Map();
    for (const { geometry: { coordinates }, properties } of features) {
      const key = coordinates.join(",");
      if (!sites.has(key)) sites.set(key, { coordinates, health: [], government: [] });
      const kind = properties.id.startsWith("HF-") ? "health" : "government";
      sites.get(key)[kind].push(properties);
    }

    const types = {
      health: { title: "Health facilities", symbol: "+" },
      government: { title: "Government offices", symbol: "G" },
    };
    const layers = { health: L.layerGroup(), government: L.layerGroup() };
    for (const site of sites.values()) {
      const [lon, lat] = site.coordinates;
      for (const [kind, type] of Object.entries(types)) {
        const facilities = site[kind];
        if (!facilities.length) continue;
        const [first] = facilities;
        const title = facilities.length === 1 ? first.name : `${type.title} in ${first.anchorName}`;
        const badge = document.createElement("span");
        badge.className = `facility-symbol facility-symbol--${kind}`;
        badge.textContent = type.symbol;
        badge.setAttribute("aria-hidden", "true");
        // At shared sites, give each marker its own hit target at the same geographic point.
        const offset = kind === "health" && site.government.length ? 22 : 0;
        const marker = L.marker([lat, lon], {
          title,
          icon: L.divIcon({
            html: badge,
            className: `facility-marker facility-marker--${kind}`,
            iconSize: [20, 20],
            iconAnchor: [24 + offset, 10],
            popupAnchor: [-14 - offset, -10],
          }),
        });
        marker.on("add", () => marker.getElement().setAttribute("aria-label", title));
        marker.bindPopup(() => {
          const popup = document.createElement("div");
          popup.className = "facility-popup";
          for (const p of facilities) {
            popup.append(detail(p.name, [`${label(p.level)} · ${p.id}`, p.districtCode,
              p.connection && `Connectivity: ${label(p.connection)}`]));
          }
          return popup;
        }).addTo(layers[kind]);
      }
    }
    return layers;
  }

  const land = geo(atlas.land, "land", { color: "#5d807b", fillColor: "#ece5c9", weight: 1.6, fillOpacity: 1 }).addTo(map);
  const bounds = land.getBounds();
  geo(atlas.provinces, "borders", { color: "#344e48", weight: 2.2, fill: false }, (p) => [`Province · ${p.code}`]).addTo(map);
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
      marker.bindPopup(() => detail(p.name, [p.isCapital ? "Capital and main port" : p.kind, p.id]));
    },
  }).addTo(map);

  function updatePlaceLabels() {
    for (const marker of places.getLayers()) {
      const { isCapital, name } = marker.feature.properties;
      const visible = isCapital || prominent.has(name) && map.getZoom() >= 8.5 || map.getZoom() >= 10.75;
      const tooltip = marker.getTooltip();
      if (tooltip.options.permanent !== visible) {
        marker.unbindTooltip().bindTooltip(name, {
          className: "settlement-label", direction: "right", offset: [4, 0], permanent: visible,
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
  const densityRank = (density) => [100, 250, 500, 1000].filter((edge) => density >= edge).length;
  const stats = (p) => [
    p.code ?? p.districtCode,
    p.zone && label(p.zone),
    Number.isFinite(p.residents) && `${fmt.format(p.residents)} residents`,
    Number.isFinite(p.density) && `${fmt.format(p.density)} residents/km²`,
  ];

  function shading(data, color, fields, opacity = 0.86) {
    return geo(data, "shade", ({ properties }) => ({
      stroke: false, fillColor: color(properties), fillOpacity: opacity,
    }), fields);
  }

  const themes = {
    relief: {
      layer: shading(atlas.relief, (p) => heightColors[p.band], null, 1),
      legend: ["Below 200 m", "200–599 m", "600–1,499 m", "1,500–2,299 m", "2,300–3,000 m"].map((name, i) => [name, heightColors[i]]),
    },
    zones: {
      layer: shading(atlas.communes, (p) => zoneColor[communeStats.get(p.code).zone], (p) => stats({ ...p, ...communeStats.get(p.code) })),
      legend: context.developmentZones.map((zone) => [label(zone.id), zone.color]),
    },
    population: {
      layer: shading(context.population, (p) => densityColors[densityRank(p.density)], stats),
      legend: ["Below 100 residents/km²", "100–249 residents/km²", "250–499 residents/km²", "500–999 residents/km²", "1,000+ residents/km²"].map((name, i) => [name, densityColors[i]]),
    },
    coverage: {
      layer: shading(context.coverage, (p) => coverageColor[p.mobile], (p) => [coverageNames[p.mobile]]),
      legend: [["Reliable 4G", coverageColor["reliable-4g"]], ["Patchy 4G", coverageColor["patchy-4g"]], ["Calls and SMS", coverageColor["voice-only"]], ["No mobile signal", coverageColor.none]],
    },
    none: { legend: [] },
  };
  const coverageNames = Object.fromEntries(Object.keys(coverageColor).map((key, i) => [key, themes.coverage.legend[i][0]]));

  const layers = {
    districts: geo(atlas.districts, "borders", { color: "#61746a", weight: 1.1, fill: false, dashArray: "4 4" }, (p) => stats({ ...p, ...districtStats.get(p.code) })),
    communes: geo(atlas.communes, "borders", { color: "#65665d", weight: 0.8, fill: false, dashArray: "2 4" }, (p) => stats({ ...p, ...communeStats.get(p.code) })),
    transport: L.layerGroup([
      geo(atlas.roads, "transport", ({ properties: p }) => ({ color: "#945d43", opacity: 0.72, weight: p.class === "main road" ? 1.75 : 0.95, dashArray: p.class.includes("trail") ? "3 3" : null })),
      geo(atlas.ferries, "transport", { color: "#166677", weight: 1.6, dashArray: "5 5" }, (p) => [`${p.origin} to ${p.destination}`, `${fmt.format(p.lengthKm)} km · ${p.code}`]),
    ]),
    water: L.layerGroup([
      geo(atlas.rivers, "water", ({ properties: p }) => ({ color: "#39869b", weight: (p.importance ?? 1) / 2 + 0.5, opacity: 0.72 })),
      geo(atlas.lakes, "water", { color: "#488ca1", fillColor: "#9dcbd3", fillOpacity: 1, weight: 1.2 }, () => ["Freshwater lake"]),
    ]),
    farmland: geo(atlas.farmland, "water", { color: "#81965d", fillColor: "#b2c28b", fillOpacity: 0.67, weight: 0.7 }),
    ...facilityLayers(context.facilities.features),
    gazetteer: L.geoJSON(gazetteer, {
      pointToLayer(_feature, latlng) {
        return L.circleMarker(latlng, { pane: "places", radius: 2.8, color: "#31453b", weight: 1, fillColor: "#fcf9ed", fillOpacity: 1 });
      },
      onEachFeature({ properties: p }, marker) {
        marker.bindPopup(() => detail(p.name, [`${label(p.place_type)} · ${p.place_id}`, `${p.commune_name} · ${p.commune_code}`, `${fmt.format(p.residents)} residents`]));
      },
    }),
  };
  const shadingSelect = get("shading");
  let activeTheme;
  function updateShading() {
    activeTheme?.layer?.remove();
    activeTheme = themes[shadingSelect.value];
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
  shadingSelect.addEventListener("change", updateShading);
  updateShading();
  const facilityKey = get("facility-key");
  for (const checkbox of document.querySelectorAll("input[name=layer]")) {
    const key = facilityKey.querySelector(`[data-facility-key="${checkbox.value}"]`);
    const update = () => {
      if (checkbox.checked) layers[checkbox.value].addTo(map);
      else layers[checkbox.value].remove();
      if (key) {
        key.hidden = !checkbox.checked;
        facilityKey.hidden = !facilityKey.querySelector("li:not([hidden])");
      }
    };
    checkbox.addEventListener("change", update);
    update();
  }

  const areaSelect = get("find-area");
  const areas = new Map();
  for (const [level, features] of [["Provinces", atlas.provinces.features], ["Districts", atlas.districts.features], ["Communes", atlas.communes.features]]) {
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
    marindi: L.latLngBounds([[-10.375, 79.125], [-10.286, 79.259]]),
  };
  function chooseView(view) {
    for (const button of document.querySelectorAll("[data-view]")) {
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    }
  }
  const showView = (view) => {
    selectedArea?.remove();
    areaSelect.value = "";
    map.closePopup();
    map.fitBounds(views[view], { padding: [16, 16], maxZoom: 12.5, animate: false });
    chooseView(view);
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => showView(button.dataset.view));
  }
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
  const reasons = { unreachable: "No route for this mode", "off-network": "Community lies beyond the mapped network", "not-applicable": "Mode does not apply" };
  function duration(minutes) {
    const hours = Math.floor(minutes / 60);
    return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
  }
  function updateTravel() {
    const [community, destination, mode, selected] = travelOptions.map((select) => select.value);
    travelLayer.clearLayers();
    const output = get("travel-result");
    output.replaceChildren();
    if (!get("travel").open) return;
    const start = context.communities.features.find((f) => f.properties.settlementId === community);
    const [lon, lat] = start.geometry.coordinates;
    const paintedBounds = L.latLngBounds([[lat, lon], [lat, lon]]);
    L.circleMarker([lat, lon], { pane: "places", color: "#fff", weight: 2, radius: 6, fillColor: "#812d47", fillOpacity: 1 }).addTo(travelLayer);
    for (const [season, name] of [["dry", "Dry season"], ["rainy", "Rainy season"]]) {
      const id = [community, destination, season, mode].join("/");
      const result = times.get(id)?.properties;
      const line = document.createElement("p");
      const caption = document.createElement("strong");
      caption.textContent = name + " ";
      line.append(caption, result?.status === "reachable" ? `${duration(result.minutes)} to ${result.destinationName}` : reasons[result?.status] ?? "No scenario");
      output.append(line);
      if (season === selected && routes.has(id)) {
        const route = geo(routes.get(id), "selection", { color: "#962951", weight: 4.6, opacity: 0.9 }).addTo(travelLayer);
        paintedBounds.extend(route.getBounds());
      }
    }
    map.closePopup();
    map.fitBounds(paintedBounds, { padding: [40, 40], maxZoom: 11.5, animate: false });
    chooseView(null);
  }
  get("travel").addEventListener("toggle", updateTravel);
  travelOptions.forEach((select) => select.addEventListener("change", updateTravel));
  showView("country");
  updatePlaceLabels();
})();
