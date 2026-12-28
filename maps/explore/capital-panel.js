const capital = bundle.capital;
const navaro = places.get(capital.id);
const cityStops = {
  office: ["Companies Office", "file"],
  myrtle: ["50 Old Myrtle Grove", "city"],
  station: ["Bus station ATM", "bank"],
  bank: ["National Bank", "bank"],
  registry: ["Civil registration", "file"],
  identity: ["National ID", "file"],
  welfare: ["Social welfare", "people"],
  home: ["2 Market footway", "home"],
  school: ["Navaro Secondary", "school"],
  university: ["Navaro University", "school"],
  hospital: ["Referral Hospital", "hospital"],
  falcon: ["19 Old Falcon Avenue", "home"],
  coast: ["2 Kite Court", "city"],
  moor: ["12 Moor Place", "city"],
  garden: ["2 Garden Lane", "home"],
  elm: ["2 Elm Lane", "home"],
  shop: ["16 Nutmeg Drive", "market"],
};
const cityEntry = (door) =>
  '<button class="cityEntry" ' +
  (door ? 'data-door="' + esc(door) + '"' : 'data-mode="navaro"') +
  ">" +
  icon("city") +
  (door
    ? "<span>See this block<small>Inspect the building and its approach in Navaro</small></span>"
    : "<span>Inside Navaro<small>Explore the capital’s five neighbourhoods</small></span>") +
  icon("next") +
  "</button>";
let buildingVisit = null;
function cityFacts(rows) {
  return (
    '<div class="cityFacts">' +
    rows.map(([n, s]) => "<span><b>" + esc(n) + "</b>" + esc(s) + "</span>").join("") +
    "</div>"
  );
}
function cityLink(key, description) {
  const [name, svg] = cityStops[key];
  const a = capital.anchors[key];
  return row(svg, esc(name), esc(description || a.label), 'data-door="' + a.id + '"');
}
function cityTitle() {
  return '<button class="cityBack" data-city="0">' + icon("back") + "Navaro</button>";
}
function cityBlockToggle() {
  return tabs("buildings", [
    ["raised", "Raised roofs", "city"],
    ["flat", "Street plan", "grid"],
  ]);
}
function cityRegistration(extent) {
  const { registered, under5 } = capital.registration[extent];
  return (
    '<div class="cityRate"><div><b>' +
    percent(registered / under5) +
    "</b><span>Birth registration under five</span></div><p>" +
    count(registered) +
    " of " +
    count(under5) +
    " children · " +
    count(under5 - registered) +
    " unregistered</p><small>" +
    (extent === "city" ? "Estimated city share" : "Navaro " + extent + " total") +
    " · P2, January 2026</small></div>"
  );
}
function citySurroundings(extent) {
  const district = extent === "district";
  const record = capital.registration[extent];
  const communes = levels.commune.filter((r) => r.parent === capital.registration.district.id);
  const rows = bySize.filter((p) => p[district ? "districtId" : "communeId"] === record.id);
  return (
    "<h1>Navaro " +
    extent +
    "</h1><p>" +
    (district
      ? "The district includes Navaro commune and " +
        count(communes.length - 1) +
        " others with a further " +
        count(record.people - capital.registration.commune.people) +
        " residents."
      : "The commune includes Navaro city and " +
        count(rows.length - 1) +
        " settlements with a further " +
        count(record.people - navaro.residents) +
        " residents.") +
    "</p>" +
    cityFacts([
      [count(record.people), "residents"],
      [record.places, "settlements"],
      [percent(navaro.residents / record.people), "live in the city"],
    ]) +
    cityRegistration(extent) +
    '<div class="citySection"><h3>Settlements</h3><span>Residents</span></div>' +
    rows
      .map(
        (p) =>
          '<button class="cityArea" ' +
          (p === navaro ? 'data-city="0"' : 'data-pick="' + esc(p.id) + '"') +
          ">" +
          esc(p === navaro ? "Navaro city" : p.name) +
          "<strong>" +
          count(p.residents) +
          "</strong>" +
          icon("chevron") +
          "</button>"
      )
      .join("")
  );
}
function cityOverview() {
  const scaleTabs = tabs("extent", [
    ["city", "City"],
    ["commune", "Commune"],
    ["district", "District"],
  ]);
  if (state.extent !== "city") return citySkyline() + scaleTabs + citySurroundings(state.extent);
  return (
    citySkyline() +
    scaleTabs +
    "<h1>Navaro</h1><p>Solmara’s capital and main port. The city climbs west from the coast into the hills of Corvala.</p>" +
    cityFacts([
      [count(navaro.residents), "residents"],
      [count(navaro.households), "households"],
      [count(capital.areas.reduce((n, a) => n + a.doors, 0)), "doors"],
    ]) +
    cityRegistration("city") +
    streetOverview() +
    '<div class="citySection"><h3>Neighbourhoods</h3><span>Residents</span></div>' +
    capital.areas
      .map(({ name, people }, i) => {
        const [, step, tone] = neighbourhoods[i];
        return (
          '<button class="cityArea" data-neighbourhood="' +
          i +
          '" data-city="' +
          step +
          '"><i style="background:' +
          tone +
          '"></i>' +
          esc(name) +
          "<strong>" +
          count(people) +
          "</strong>" +
          icon("chevron") +
          "</button>"
        );
      })
      .join("") +
    '<p class="cityFine">Each colour groups buildings by their registered neighbourhood. The proposal keeps the same groups when a building moves.</p>' +
    "<h3>Try a city story</h3>" +
    row("walk", "Delmira’s walk to work", "Follow a route from home to the bank", 'data-city="3"') +
    row("file", "Three public counters", "Find the right door in the civic quarter", 'data-city="2"') +
    row("pin", "One name, two doors", "Resolve a street name in the western hills", 'data-city="7"')
  );
}
function cityDoorPanel(v) {
  const { name, door, area, profile, floors, material, roof, site, anchor } = v;
  const a = capital.areas[area];
  const unitInfo = anchor?.flats
    ? fact(
        "Address units",
        [anchor.shops ? anchor.shops + " shop" : "", anchor.flats + " flats"].filter(Boolean).join(" · ")
      )
    : "";
  const currently = site && sites.get(site);
  return (
    '<button class="cityBack" id="cityReturn">' +
    icon("back") +
    esc(state.block ? cityStudySites[state.block].name : cityChapter[state.step].title) +
    "</button>" +
    "<h1>" +
    esc(name) +
    "</h1><p>" +
    (v.moved && !v.locator ? "Registered address · " : "") +
    (v.near ? "Near " + esc(v.near) + " · " : "") +
    esc(a.name) +
    " · Navaro</p>" +
    streetSwitch() +
    cityBlockToggle() +
    cityFacts([
      [floors, floors === 1 ? "storey" : "storeys"],
      [profile[3], "built"],
      [roof, "roof form"],
    ]) +
    (v.locator ? fact("Register locator", esc(v.locator)) : "") +
    fact("Building", esc(profile[1])) +
    fact("Roof", esc(material)) +
    unitInfo +
    fact("Entrance", esc(door)) +
    (currently
      ? row(
          "pin",
          "Open service record",
          currently.id + " · " + esc(currently.name),
          'data-pick="' + currently.id + '"'
        )
      : "") +
    (capital.claims.some((k) => capital.anchors[k].id === door)
      ? note(
          "Shared street name",
          "This door also answers to " +
            esc(capital.alias) +
            ". Confirm the current street before making a delivery.",
          true
        )
      : "") +
    '<p class="cityFine">' +
    (cityPlanEnabled(state)
      ? v.moved
        ? "The proposal changes this building’s position. "
        : "This building stays in place. "
      : "This is the registered location. ") +
    "The building shape, floors and roof come from the register. Wall heights, windows and colours are illustrative.</p>" +
    row(
      "compass",
      "View in Explore",
      "See the registered site on the country map",
      'data-pick="' + capital.id + "." + v.index + '"'
    )
  );
}
function cityTour() {
  const A = capital.anchors;
  const [port, nw, ne, sw, west] = capital.areas;
  switch (state.step) {
    case 0:
      return cityOverview();
    case 1:
      return (
        "<h1>Port centre</h1><p>At 50 Old Myrtle Grove, one entrance serves " +
        A.myrtle.flats +
        " flats. The Companies Office is a short distance south on Port Avenue.</p>" +
        cityFacts([
          [count(port.people), "residents"],
          [port.apartments, "apartment blocks"],
          [port.offices, "offices"],
        ]) +
        cityLink("myrtle", A.myrtle.floors + " storeys · " + A.myrtle.flats + " flats") +
        cityLink("office", "2 Port Avenue · " + A.office.floors + " storeys") +
        cityLink("station", "Inside the concourse") +
        cityLink("bank", "Solmara National Bank") +
        '<p class="cityFine">Pick a building to compare its proposed and registered location. The coastline is modelled. No ferry terminal is mapped here.</p>'
      );
    case 2:
      return (
        "<h1>Civic quarter</h1><p>Registering a birth, getting an ID and asking about benefits take you to three different counters. Which door would you send someone to?</p>" +
        cityLink("registry", "Civil Registration Office · Port centre") +
        cityLink("identity", "National ID Centre · North west") +
        cityLink("welfare", "District Social Welfare Office · North west") +
        row(
          "people",
          "Birth registration in the commune",
          count(capital.registration.commune.registered) +
            " of " +
            count(capital.registration.commune.under5) +
            " children under five registered",
          "data-show-commune"
        ) +
        '<p class="cityFine">This count covers children who live in the commune. They may have been registered at any office.</p>'
      );
    case 3: {
      const t = capital.walk,
        secs = Math.round(t.seconds);
      return (
        "<h1>Delmira’s walk</h1><p>Delmira Tellen lives in North west and works at the bank in Port centre. Follow one possible walk between her two doors.</p>" +
        cityFacts([
          [(t.metres / 1000).toFixed(2) + " km", "on foot"],
          [Math.floor(secs / 60) + " min " + (secs % 60) + " s", "dry weather"],
        ]) +
        '<div class="walkControl"><button id="walkPlay" aria-label="Play route">' +
        icon("play") +
        '<span>Play</span></button><input id="walkScrub" type="range" min="0" max="100" step="1" value="' +
        Math.round(100 * walkProgress) +
        '" aria-label="Distance along the walk"><output id="walkDistance" for="walkScrub">' +
        km(walkProgress * t.metres) +
        "</output></div>" +
        cityLink("home", "Start in North west") +
        cityLink("bank", "Finish in Port centre") +
        '<p class="cityFine">M2 models this walk along paths, streets and a bridge. The time is an estimate, and playback follows distance. We have no record of her actual trip.</p>'
      );
    }
    case 4:
      return (
        "<h1>North west</h1><p>The largest neighbourhood has " +
        count(nw.people) +
        " residents. The national referral hospital sits on the Island Road approach, east of the university.</p>" +
        cityLink("hospital", "Navaro National Referral Hospital") +
        cityLink("university", "Higher education") +
        '<h3>Within an hour of a hospital stop</h3><p class="cityFine">All Navaro residents · P2 model</p>' +
        fact("Dry day", count(navaro.dry)) +
        fact("Rainy day", count(navaro.rain)) +
        row(
          "clock",
          "Explore hospital access",
          "Compare all hospital stops in rain",
          'data-city-access="rain"'
        ) +
        '<p class="cityFine">The nearest stop may serve a different hospital. Two city hospitals use a single proxy for the last part of the trip.</p>'
      );
    case 5: {
      const f = shelterPhase(capital.shelter, state.phase);
      return (
        "<h1>Old Falcon Avenue</h1><p>North east is home to " +
        count(ne.people) +
        " people. In this housing exercise, a temporary site opens beside the permanent homes.</p>" +
        '<div class="cityPhases">' +
        tabs("phase", [
          ["baseline", "Jan"],
          ["initial", "Feb"],
          ["recovery", "Apr"],
          ["closed", "Oct"],
        ]) +
        "</div>" +
        '<div class="shelterKey"><b>' +
        f.date +
        "</b><strong>" +
        f.shelters +
        " shelters</strong></div>" +
        (f.shelters
          ? '<div class="cityLegend"><span><i></i>' +
            (state.phase === "initial" ? "Tent or tarp" : "Transitional shelter") +
            "</span><span><i></i>Water</span><span><i></i>Wash</span></div>" +
            (state.phase === "recovery"
              ? '<p class="cityFine">Timber frames with sheet-metal roofs replace six emergency shelters. The other pads have been cleared.</p>'
              : "")
          : '<p class="cityFine">' +
            (state.phase === "baseline"
              ? "The site is open ground before the storm."
              : "The site has closed. The dashed line marks its former extent.") +
            "</p>") +
        cityLink("falcon", "Permanent entrance beside the site") +
        '<p class="cityFine">Changing the date affects the training site only. Temporary units have no permanent addresses or assigned residents.</p>'
      );
    }
    case 6:
      return (
        "<h1>South west</h1><p>The coast curves around a neighbourhood of " +
        count(sw.people) +
        " people. Compare two apartment blocks near the shore.</p>" +
        cityLink("coast", A.coast.flats + " flats · " + A.coast.floors + " storeys") +
        cityLink("moor", A.moor.flats + " flats · " + A.moor.floors + " storeys") +
        note(
          "More floors, fewer flats",
          "The shorter block at Kite Court has " +
            (A.coast.flats - A.moor.flats) +
            " more flats than the taller one on Moor Place. Roof height alone tells you little about how many homes share an entrance."
        )
      );
    case 7:
      return (
        "<h1>Western extension</h1><p>In the hills, " +
        count(west.people) +
        " people share a network of small streets. Two different doors have the same alternative address.</p>" +
        "<h3>" +
        esc(capital.alias) +
        "</h3>" +
        capital.claims
          .map((key, i) => cityLink(key, String.fromCharCode(65 + i) + " · " + A[key].id))
          .join("") +
        note(
          "Which door?",
          "Both match. Ask for the current street or an entrance ID before choosing a destination.",
          true
        ) +
        "<h3>A shop with homes above</h3>" +
        cityLink("shop", A.shop.floors + " storeys · 1 shop and " + A.shop.flats + " flats")
      );
  }
}
function cityPanel() {
  const top = state.block
    ? "Navaro · Street design"
    : state.step || buildingVisit
      ? "Navaro · City guide"
      : state.extent === "city"
        ? "Corvala · Capital city"
        : "Corvala · Navaro " + state.extent;
  return (
    '<div class="cityGuide" data-city-page="' +
    (state.step + 1) +
    '">' +
    topLine(top) +
    (buildingVisit
      ? cityDoorPanel(buildingVisit)
      : state.block
        ? streetPanel()
        : (state.step ? cityTitle() : "") + cityTour()) +
    "</div>"
  );
}

// A building selection belongs to its chapter. Keep that context when
// zooming to a door, even when the ordinary Explore links use local indexes.
async function visitBuilding(id, instant = false) {
  const seq = ++selectionNumber;
  const guide = villageMode(state.mode) ? bundle.villages[state.mode] : capital;
  const village = guide !== capital;
  stopVillagePlayback();
  let d;
  try {
    d = await details(guide.id);
  } catch (error) {
    if (seq === selectionNumber) {
      toast("Building detail unavailable. " + error.message);
      state.pick = "";
      buildingVisit = null;
      render(true, instant);
    }
    return;
  }
  if (seq !== selectionNumber) return;
  if (village) state.view = "auto";
  else if (state.mode !== "navaro")
    state = { ...storyState("#navaro/1"), base: state.base, layout: "register" };
  state.extent = "city";
  if (state.layout === "compare") state.layout = "proposed";
  if (cityPlanEnabled(state)) d = proposedCity(d);
  const index = d.doors.findIndex((r) => r[4] === id);
  if (index < 0) {
    state.pick = "";
    buildingVisit = null;
    toast("This entrance is unavailable in " + esc(d.name) + ".");
  } else {
    const door = d.doors[index],
      b = door[1],
      [, , floors, material, , roof] = d.buildings[b];
    const profile = d.fabric.profiles[b];
    const title = addressHeading(d, door);
    buildingVisit = {
      index,
      door: id,
      detail: d.fabric.style ? addressDetail(d, index) : null,
      b,
      name: title.title,
      near: title.near,
      locator: title.locator,
      moved: d.fabric.design && d.fabric.plan.moves.some((m) => m[0] === index),
      xy: entrance(d, door),
      area: profile[0],
      profile,
      floors,
      roof,
      material,
      site: door[3],
      anchor: village ? undefined : Object.values(capital.anchors).find((a) => a.id === id),
    };
    state.pick = id;
  }
  selected = null;
  collapsed = false;
  stopWalk(true);
  render(true, instant);
}
let walkProgress = 0,
  walkFrame = 0;
function walkControls() {
  const button = $("#walkPlay");
  if (!button) return;
  const play = walkFrame ? "Pause" : walkProgress >= 1 ? "Replay" : "Play";
  button.innerHTML =
    icon(walkFrame ? "pause" : walkProgress >= 1 ? "replay" : "play") + "<span>" + play + "</span>";
  button.setAttribute("aria-label", play + " route");
}
function scrubWalk(fraction) {
  walkProgress = fraction;
  const input = $("#walkScrub");
  if (input) {
    input.value = Math.round(fraction * 100);
    const distance = km(capital.walk.metres * fraction);
    input.setAttribute("aria-valuetext", distance);
    $("#walkDistance").textContent = distance;
  }
  drawSoon();
}
function stopWalk(reset = false) {
  cancelAnimationFrame(walkFrame);
  walkFrame = 0;
  if (reset) walkProgress = 0;
  walkControls();
}
function playWalk() {
  if (walkFrame) return stopWalk();
  if (walkProgress >= 1) scrubWalk(0);
  const from = performance.now() - walkProgress * 14500;
  function tick(now) {
    scrubWalk(clamp((now - from) / 14500, 0, 1));
    if (walkProgress >= 1) return stopWalk();
    walkFrame = requestAnimationFrame(tick);
  }
  walkFrame = requestAnimationFrame(tick);
  walkControls();
}
document.addEventListener("input", (e) => {
  if (e.target.id !== "walkScrub") return;
  stopWalk();
  scrubWalk(+e.target.value / 100);
  walkControls();
});

// A small editorial illustration for the guide. The map uses only the
// surveyed-style model geometry, never these silhouettes or the drawn crane.
function citySkyline() {
  function facade(x, y, w, h, tone, roof, dark, storeys) {
    let windows = "";
    const columns = Math.max(2, Math.floor(w / 6));
    for (let i = 0; i < storeys; i++)
      for (let j = 0; j < columns; j++) {
        const left = x + 1.6 + (j * (w - 2)) / columns;
        windows +=
          '<rect x="' +
          left +
          '" y="' +
          (y + 2 + (i * h) / storeys) +
          '" width="' +
          (w / columns) * 0.52 +
          '" height="' +
          Math.max(1.3, (h / storeys) * 0.45) +
          '" rx=".35" fill="' +
          ((i + j) % 5 ? dark : "#fcdb89") +
          '"/>';
      }
    return (
      '<path fill="' +
      tone +
      '" d="M' +
      x +
      " " +
      y +
      "h" +
      w +
      "v" +
      h +
      "h-" +
      w +
      'Z"/><path fill="' +
      roof +
      '" d="M' +
      (x - 1.6) +
      " " +
      y +
      "l1 -2h" +
      (w + 2) +
      'v2Z"/><path opacity=".2" fill="#403f3c" d="M' +
      (x + w * 0.75) +
      " " +
      y +
      "h" +
      w * 0.25 +
      "v" +
      h +
      "h-" +
      w * 0.25 +
      'Z"/>' +
      windows
    );
  }
  const buildings = [
    [2, 51, 13, 28, 4],
    [12, 47, 19, 32, 5],
    [29, 55, 18, 24, 4],
    [43, 61, 24, 18, 3],
    [61, 54, 18, 27, 4],
    [74, 47, 23, 35, 5],
    [94, 61, 20, 20, 3],
    [112, 33, 23, 48, 7],
    [135, 49, 22, 32, 5],
    [155, 42, 18, 41, 6],
    [171, 56, 28, 27, 4],
    [191, 31, 20, 51, 7],
    [209, 48, 26, 34, 5],
    [234, 60, 25, 22, 3],
    [256, 66, 34, 16, 2],
  ];
  const palette = ["#f7dda4", "#db8761", "#f2c276", "#f4e3bf", "#86b6a8"];
  const detail = buildings
    .map(([x, y, w, h, n], i) =>
      facade(x, y, w, h, palette[i % 5], i % 3 ? "#9c5541" : "#3f7070", "#37555b", n)
    )
    .join("");
  return `<svg class="capitalSky" viewBox="0 0 364 107" aria-hidden="true">
  <defs><linearGradient id="navaroSky" x2="0" y2="1"><stop stop-color="#98d2d7"/><stop offset="1" stop-color="#fff3cd"/></linearGradient></defs>
  <rect width="364" height="107" fill="url(#navaroSky)"/>
  <circle cx="266" cy="31" r="20" fill="#ffe4a3"/>
  <path fill="#fffdf3" opacity=".77" d="M0 21h89q-6-4-12-3-7-11-18-3-9-3-14 3H0M228 28h53q-10-4-15-2-10-6-13 0Z"/>
  <path fill="#6ba6a2" d="M0 9L40 31 64 25 86 36 102 32 155 43 202 39 230 51 252 46 307 64 364 53V88H0Z"/>
  <path fill="#3c8582" d="M0 33l20-4 38 18 42-5 40 14 29-8 71 20 85-1 39-2v18H0Z"/>
  <path fill="#1d7780" d="M0 70H364V107H0Z"/>
  <path fill="#35716d" d="M0 50l38-10 50 22 44-14 62 30H0Z"/>
  <path d="M270 79H349M286 80V52l18-6 28-8M304 78V31l-15 17 45-5M288 78l16-25 16 26M328 43v18" stroke="#374e52" fill="none" stroke-width="1.6"/>
  <path fill="#35525a" d="M300 49h10v6h-10zm-13 7h6v5h-6zM0 79H348V85H0Z"/>
  ${detail}
  <g fill="#205251"><path d="M0 60q15-9 24 6 8-8 14 3 6-14 17-11 13-1 13 12 13-6 17 6l30 1v6H0ZM103 79q-4-11 7-11 8 0 7 11 15-6 15 2h-29ZM155 83q-2-16 13-14 7-6 12 3 8-6 15 7v4ZM230 83q-1-8 8-9 15-2 14 9z"/></g>
  <path fill="#ecbd6c" d="M290 72h17v6h-17zm33 0h12v6h-12z"/><path fill="#c36b4c" d="M307 71h16v7h-16zm-8-7h14v6h-14z"/>
  <path d="M63 87H265m-229 4h71m71 1h38m-117 4h31m35-6h7m97 4h37m26-3h30m-119 9h49m-80 3h16" fill="none" stroke="#aed5bd" stroke-width="1.4"/>
  <path d="M280 88h38l-8 6h-26z" fill="#1a3e4b"/><path d="M288 88v-6h11l3 6" fill="#f3e7c9"/>
  <path d="M0 78q34 4 41 16t56 13H0Z" fill="#194b46"/>
  <g stroke="#1c4a43" fill="none"><path d="M25 105Q29 88 20 67" stroke-width="3"/><path d="M21 68q-7-10-16-3 10-1 15 4-6-1-10 9 10-1 11-8 5-4 15 0-5-8-13-5 1-7 6-10-9 1-9 11-4-10-12-11 3 6 13 13Z" fill="#1c4a43"/></g>
  <path stroke="#3b6467" fill="none" d="M217 18q3-1 5 2 2-3 5-2m4-6q2 0 4 2 1-2 4-2m-30 12q2 0 3 2 2-2 4-2"/>
  </svg>`;
}
