// The guide uses the same camera, card and address selection as the
// island and mountain walks. Only scenery markers have no door action.
const guides = {
  eastmere: { tag: "Working waterfront", next: ["New Gardens", "Island Road"], colour: "#236581" },
  marindi: { tag: "Market streets", next: ["Orchard Lane", "Hospital Road"], colour: "#ac4e24" },
  odrena: { tag: "Irrigated fields", next: ["The store", "Coast road"], colour: "#497632" },
  orvan: { tag: "Hillside terraces", next: ["Meeting Green", "Lower trail"], colour: "#7c5c37" },
};
const guideByPlace = new Map();
for (const [mode, info] of Object.entries(guides)) {
  const v = bundle.villages[mode];
  guideByPlace.set(v.id, mode);
  villageChapters[mode] = v.stops.map((stop, i) => [stop.title, info.next[i] || "Replay"]);
}

function townChoice(keys = Object.keys(guides)) {
  return (
    '<div class="villageChoices">' +
    keys
      .map(
        (k) =>
          '<button data-mode="' +
          k +
          '">' +
          townCover(k) +
          "<span>" +
          esc(places.get(bundle.villages[k].id).name) +
          icon("next") +
          "</span><small>" +
          esc(guides[k].tag) +
          "</small></button>"
      )
      .join("") +
    "</div>"
  );
}

function townPanel(v, place) {
  const { mode, step } = state;
  const stop = v.stops[step];
  const visit = buildingVisit;
  const next = Object.keys(guides)[(Object.keys(guides).indexOf(mode) + 1) % 4];
  const doors = stop.pins.filter((p) => p.door);
  const menu = v.stops
    .map(
      ({ title }, i) =>
        '<button data-step="' +
        i +
        '" aria-pressed="' +
        (step === i) +
        '"><span>0' +
        (i + 1) +
        "</span>" +
        esc(title) +
        (i === step ? icon("fit") : icon("chevron")) +
        "</button>"
    )
    .join("");
  const intro = townCover(mode) + "<h1>" + esc(stop.title) + "</h1><p>" + esc(stop.text) + "</p>";
  const more =
    mode === "marindi" && step === 0 && scope !== "portable"
      ? '<a class="workshop" href="world/index.html">' +
        icon("walk") +
        "<span>Walk through Marindi<small>Open the 3D market district</small></span>" +
        icon("next") +
        "</a>"
      : "";
  const other = step === 2 ? "<h3>Next place</h3>" + townChoice([next]) : "";
  const details = doors
    .map((p) => row("pin", esc(p.name), "See the entrance", 'data-door="' + p.door + '"'))
    .join("");
  const scene = {
    eastmere: "Quay equipment, vessels and cargo",
    marindi: "Market stalls",
    odrena: "Fields and channels",
    orvan: "Terraces",
  }[mode];
  const detail = mode === "orvan" ? "trees and walkers" : "trees, people and vehicles";
  const info =
    (step === 0 ? scene + ", " + detail : detail[0].toUpperCase() + detail.slice(1)) + " are illustrative.";
  return (
    '<div class="cityGuide" data-guide="' +
    mode +
    '">' +
    topLine(esc(place.name) + " · " + esc(guides[mode].tag)) +
    (visit
      ? villageSelection(v, place)
      : intro +
        cityBlockToggle() +
        '<div class="townIndex">' +
        menu +
        "</div>" +
        details +
        '<p class="cityFine">' +
        info +
        " Building footprints and entrances follow the register." +
        (mode === "orvan" && step === 0 ? " Terraces do not show ownership." : "") +
        "</p>" +
        more +
        row(
          "compass",
          "Explore " + esc(place.name),
          count(place.residents) + " residents · " + count(place.households) + " households",
          'data-pick="' + place.id + '"'
        ) +
        other) +
    "</div>"
  );
}

function townFrame(v) {
  const stop = v.stops[state.step];
  return target([stop.xy], stop.span);
}
function townPins(v) {
  const stop = v.stops[state.step];
  for (const p of stop.pins) {
    const tone = guides[state.mode].colour;
    if (p.door) {
      cityLabel(p.xy, p.name, "", tone, "door", p.door, p.prefer, true);
    } else if ((small && p.offset && scale > 0.55) || (!small && scale > 0.8)) {
      const [x, y] = pixel(p.xy);
      const [dx, dy] = small ? [-34, 46] : p.offset || [0, -46];
      const u = x + dx,
        v = y + dy;
      const w = p.name.length * 7 + 12;
      if (!onScreen([x, y], 0) || !onScreen([u, v], -w / 2) || !reserve(u, v, w, 22)) continue;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + dx * 0.76, y + dy * 0.76);
      ctx.strokeStyle = "#fffef3";
      ctx.lineWidth = 3.5;
      ctx.stroke();
      ctx.strokeStyle = tone;
      ctx.lineWidth = 1.3;
      ctx.stroke();
      circle(x, y, 3.8, tone, "#fffdf3", 1.5);
      label(p.name, u, v, 13, 700, night ? "#fff9e2" : tone);
      ctx.restore();
    }
  }
}
