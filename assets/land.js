// Both viewers use the same land colours and levels of detail. Only the
// named streets and paths participate in travel calculations.
globalThis.createLandLayers = function (map, L) {
  const land = globalThis.solmaraLand;
  const palette = land.palette;
  const pane = "land-use";
  map.createPane(pane).style.zIndex = "318";
  map.createPane("local-roads").style.zIndex = "328";

  const farms = L.geoJSON(land.farmland, {
    pane, interactive: false,
    style: ({properties}) => ({
      className: "valley-field", color: "#fffdf8", weight: 0.45, opacity: 0.75,
      fillColor: palette.farmland[properties.tone], fillOpacity: 0.94,
    }),
  });
  const built = L.geoJSON(land.builtUp, {
    pane, interactive: false,
    style: ({properties}) => ({
      className: "built-" + properties.kind, stroke: false,
      fillColor: palette.builtUp[properties.kind], fillOpacity: 1,
    }),
  });
  const streets = L.geoJSON(land.streets, {
    pane: "local-roads", interactive: false,
    style: ({properties}) => properties.kind === "path"
      ? {className: "local-street", color: "#897664", weight: 1.3, dashArray: "3 4"}
      : {className: "local-street", color: "#fffef9", weight: 2.6},
  });

  // Each multipart feature groups one kind of detail in a settlement.
  // Keep the thousands of roofs out of island-scale rendering.
  function detail(key, className) {
    return L.geoJSON(land[key], {
      pane, interactive: false, smoothFactor: 0.25,
      style: ({properties}) => ({
        className, stroke: false, fillColor: palette[key][properties.kind], fillOpacity: 1,
      }),
    });
  }
  const blocks = detail("blocks", "town-block");
  const roofs = detail("roofs", "town-roof");
  function updateDetail() {
    const zoom = map.hasLayer(built) ? map.getZoom() : 0;
    if (zoom >= 12) blocks.addTo(map);
    else blocks.remove();
    if (zoom >= 13.5) roofs.addTo(map);
    else roofs.remove();
  }
  built.on("add remove", updateDetail);
  map.on("zoomend", updateDetail);
  return {farms, built, streets};
};
