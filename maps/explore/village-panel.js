function villageChoice(mode) {
  const options = mode ? [mode] : ["pyr", "fenyr"];
  return (
    '<div class="villageChoices">' +
    options
      .map(
        (key) =>
          '<button data-mode="' +
          key +
          '">' +
          villageCover(key) +
          "<span>" +
          (key === "pyr" ? "Pyr Island" : "Fenyr") +
          icon("next") +
          "</span>" +
          "<small>" +
          (key === "pyr" ? "The ferry landing" : "A mountain school") +
          "</small></button>"
      )
      .join("") +
    "</div>"
  );
}

function villageDoor(site, symbol, detail) {
  return row(symbol, esc(site.name), esc(detail || site.label), 'data-door="' + esc(site.door) + '"');
}

function villageSelection(v, place) {
  const back =
    '<button class="cityBack" id="villageReturn">' +
    icon("back") +
    esc(villageChapters[state.mode][state.step][0]) +
    "</button>";
  if (buildingVisit) {
    const { index, door, site, name, near, locator, profile, floors, material, roof } = buildingVisit;
    const service = sites.get(site);
    return (
      back +
      "<h1>" +
      esc(name) +
      "</h1><p>" +
      (near ? "Near " + esc(near) + " · " : "") +
      esc(place.name) +
      "</p>" +
      cityBlockToggle() +
      cityFacts([
        [floors, floors === 1 ? "storey" : "storeys"],
        [profile[3], "built"],
        [roof, "roof form"],
      ]) +
      (locator ? fact("Register locator", esc(locator)) : "") +
      fact("Building", esc(profile[1])) +
      fact("Roof", esc(material)) +
      fact("Entrance", esc(door)) +
      addressActions(buildingVisit.detail, v.id, true) +
      (service
        ? row("pin", esc(service.name), "Open the service record", 'data-pick="' + esc(service.id) + '"')
        : "") +
      row(
        "compass",
        "View in Explore",
        "Find this entrance on the country map",
        'data-pick="' + esc(v.id) + "." + index + '"'
      ) +
      '<p class="cityFine">The register supplies the building shape, floors and roof. The gardens, trees and window details are illustrative.</p>'
    );
  }
  const p = places.get(state.pick);
  return (
    back +
    "<h1>" +
    esc(p.name) +
    "</h1><p>Pyr Island · " +
    esc(p.district) +
    " district</p>" +
    cityFacts([
      [count(p.residents), "residents"],
      [count(p.households), "households"],
      [Math.round(p.elevation) + " m", "elevation"],
    ]) +
    fact("Children under five", count(p.young)) +
    fact("People aged 65 or older", count(p.older)) +
    row(
      "compass",
      "View in Explore",
      "See local services and hospital access",
      'data-pick="' + esc(p.id) + '"'
    )
  );
}

function islandOverview(island) {
  const settlements = island.places.map((id) => places.get(id)).sort((a, b) => b.residents - a.residents);
  return (
    "<p>The ferry brings school supplies and visiting teams to Pyr. Most islanders live outside Pyr Village, the largest settlement.</p>" +
    cityFacts([
      [count(island.people), "residents"],
      [count(island.households), "households"],
      [count(island.older), "aged 65+"],
    ]) +
    '<div class="citySection"><h3>Island settlements</h3><span>Residents</span></div>' +
    settlements
      .map(
        (p) =>
          '<button class="cityArea" data-islander="' +
          esc(p.id) +
          '">' +
          esc(p.name) +
          "<strong>" +
          count(p.residents) +
          "</strong>" +
          icon("chevron") +
          "</button>"
      )
      .join("")
  );
}

function villageWalkingTime(leg) {
  return (
    weatherSwitch() +
    cityFacts([
      [distanceLabel(leg.metres), "on foot"],
      [durationLabel(leg[state.weather]), "estimated walk"],
    ]) +
    villageProfile()
  );
}

function pyrStop(v, place) {
  const { island, jetty, school, civil, identity, nursing } = v;
  switch (state.step) {
    case 0:
      return islandOverview(island);
    case 1: {
      const deck = Math.hypot(jetty.tip[0] - jetty.xy[0], jetty.tip[1] - jetty.xy[1]);
      if (state.view === "landing") {
        const sailing = H[state.weather].out[2];
        return (
          "<p>The path ends at " +
          esc(jetty.name) +
          ". The " +
          esc(sailing.line) +
          " ferry takes passengers and supplies between Pyr and Carrowen Harbour.</p>" +
          cityFacts([
            [distanceLabel(deck), "jetty"],
            [distanceLabel(sailing.metres), "by sea"],
          ]) +
          weatherSwitch() +
          "<h3>Halvi’s outbound sailing</h3>" +
          fact("Check-in closes", esc(sailing.cutoff)) +
          fact("Departure from Pyr", esc(sailing.depart)) +
          fact("Arrival at Carrowen", esc(sailing.land)) +
          '<p class="cityFine">The timetable is an assumption in Halvi’s journey. The jetty follows the chart. The boat and dock details are illustrative.</p>' +
          row("walk", "Show the whole walk", "From Pyr Village to the landing", 'id="landing"')
        );
      }
      return (
        "<p>From the village centre it takes more than an hour on foot just to reach the ferry. Try the walk in the rain.</p>" +
        villageWalkingTime(v.path) +
        row(
          "ferry",
          "See the jetty",
          esc(jetty.name) + " · " + distanceLabel(deck) + " deck",
          'id="landing"'
        ) +
        '<p class="cityFine">This part of Halvi’s journey starts in the village centre. The walk from home, wait and crossing are separate.</p>'
      );
    }
    case 2:
      return (
        "<p>Find the net racks near the market tree, then look west for the island school. Its supplies arrive by ferry from Carrowen Harbour.</p>" +
        cityFacts([
          [count(place.residents), "residents"],
          [count(place.households), "households"],
        ]) +
        cityBlockToggle() +
        villageDoor(school, "school", school.services) +
        villageDoor(civil, "file", "Birth registration visits") +
        villageDoor(identity, "file") +
        villageDoor(nursing, "heart") +
        '<p class="cityFine">Choose a building to see its registered entrance. The trees and gardens are illustrative.</p>'
      );
    case 3:
      return (
        "<p>A parent registering a birth and a neighbour replacing an ID card need different teams. Both visit the island. Rough seas can delay the ID team.</p>" +
        villageDoor(civil, "file", "Civil registration intake") +
        villageDoor(identity, "file", identity.label + " · Enrolment and replacement requests") +
        "<h3>Birth registration across Pyr</h3>" +
        cityFacts([
          [count(island.births), "births a year"],
          [count(island.registeredByOne), "registered by age one"],
          [count(island.missedByOne), "still waiting at one"],
        ]) +
        '<p class="cityFine">The P2 estimates cover all eight settlements, wherever families register a birth.</p>' +
        "<h3>What if the family travels instead?</h3>" +
        weatherSwitch() +
        fact("Village to mainland office", durationLabel(v.mainland[state.weather])) +
        '<p class="cityFine">This one-way estimate includes a ' +
        v.mainland[state.weather + "Wait"] +
        " minute ferry wait. The regional model uses average waits. Halvi’s story uses a timetable.</p>" +
        row(
          "pin",
          esc(v.mainland.name),
          "Permanent office on the mainland",
          'data-pick="' + esc(v.mainland.id) + '"'
        )
      );
    case 4:
      return (
        "<p>At " +
        esc(nursing.label) +
        ", nurses give vaccinations, see expectant parents and stabilise patients. Solar panels charge the batteries. The station stays in touch by radio.</p>" +
        villageDoor(nursing, "heart", nursing.label) +
        note(
          "A different trip for cash",
          "Halvi needs the bank in Carrowen Harbour. The walk to the jetty is only the first part of the trip."
        ) +
        row("ferry", "Travel with Halvi", "Follow the ferry to the bank and back", 'data-mode="halvi"') +
        row("walk", "Explore Fenyr", "Compare island access with a mountain village", 'data-mode="fenyr"')
      );
  }
}

function fenyrStop(v) {
  const { school, nursing, path, pickup } = v;
  switch (state.step) {
    case 0:
      return (
        "<p>In the hills of " +
        esc(v.district) +
        " district, pupils can walk to class in the village. Reaching a bus takes a much longer walk.</p>" +
        cityFacts([
          [count(v.residents), "residents"],
          [count(v.households), "households"],
          [Math.round(v.elevation) + " m", "elevation"],
        ]) +
        "<h3>Two walks from the village centre</h3>" +
        row(
          "school",
          "To the school door",
          distanceLabel(path.metres) + " · via the school gate",
          'data-step="2"'
        ) +
        row(
          "walk",
          "To the " + esc(pickup.line) + " stop",
          distanceLabel(pickup.metres) + " · on foot to Edva turn",
          'data-step="4"'
        ) +
        '<p class="cityFine">The school has a mapped entrance. The bus stop is part of a proposed timetable.</p>'
      );
    case 1:
      return (
        "<p>Look for the old oven west of the centre and the water stand to the east. Switch to the street plan to see how paths reach the homes.</p>" +
        cityBlockToggle() +
        villageDoor(school, "school", "Mapped entrance") +
        row(
          "heart",
          esc(nursing.name),
          "Approximate location · Open service record",
          'data-pick="' + esc(nursing.id) + '"'
        ) +
        note(
          "Where is the nursing station door?",
          "The directory gives a point, but no building or entrance. Ask locally for the last part of the walk.",
          true
        ) +
        '<p class="cityFine">Garden outlines and planting are illustrative.</p>'
      );
    case 2:
      return (
        "<p>From the village centre, follow Fenyr trail north. Turn right before the junction, then go through the school gate to the classroom door.</p>" +
        cityFacts([
          [distanceLabel(path.metres), "centre to door"],
          [
            distanceLabel(Math.hypot(school.xy[0] - school.gate[0], school.xy[1] - school.gate[1])),
            "gate to door",
          ],
        ]) +
        villageProfile() +
        villageDoor(school, "school", "Inspect the entrance") +
        '<p class="cityFine">The ground profile comes from a ' +
        path.gridStep +
        " m grid. It cannot tell us whether the entrance is step-free.</p>"
      );
    case 3:
      return (
        "<p>Children in several grades learn together here. Solar panels power the classroom. There’s no mobile signal.</p>" +
        villageDoor(school, "school", "Open the school door on the map") +
        "<h3>Who needs a primary place?</h3>" +
        cityFacts([
          [count(school.age6_11), "children aged 6 to 11"],
          [count(school.demand), "potential pupils"],
        ]) +
        '<p class="cityFine">P2 estimates how many children in Fenyr may need a place. Enrolment and classroom capacity are unknown.</p>' +
        cityBlockToggle()
      );
    case 4:
      return (
        "<p>Leave Fenyr at " +
        esc(pickup.departure) +
        " on Tuesday. How long will it take to reach the " +
        esc(pickup.line) +
        " bus stop on foot?</p>" +
        villageWalkingTime(pickup) +
        fact("Boarding point", esc(pickup.label)) +
        '<p class="cityFine">The R1 scenario assumes a stop and timetable. Access is unverified. These times cover only the walk, before any wait or bus ride.</p>' +
        row("ferry", "Explore Pyr Island", "Compare the walk to the ferry", 'data-mode="pyr"')
      );
  }
}

function villagePanel() {
  const v = bundle.villages[state.mode],
    place = places.get(v.id);
  if (v.stops) return townPanel(v, place);
  const title = state.view === "landing" ? v.jetty.name : villageChapters[state.mode][state.step][0];
  const pyr = state.mode === "pyr";
  const selectedDoor = buildingVisit || v.island?.places.includes(state.pick);
  return (
    '<div class="cityGuide" data-guide="' +
    state.mode +
    '">' +
    topLine(esc(place.province) + (pyr ? " · Island guide" : " · Mountain guide")) +
    (selectedDoor
      ? villageSelection(v, place)
      : (!state.step ? villageCover(state.mode) : "") +
        "<h1>" +
        esc(title) +
        "</h1>" +
        (pyr ? pyrStop(v, place) : fenyrStop(v))) +
    "</div>"
  );
}

// Editorial views for the guide. Only the map describes registered positions.
function villageCover(mode) {
  const island = mode === "pyr";
  function home(x, y, s, color) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#fff1cd" d="M0 0v-12l9-8 9 8V0Z"/>
      <path fill="#deae76" d="M18 0v-12h25V0z"/>
      <path fill="${color}" d="M-3-11 9-22h26l11 11H17l-8-8-9 8Z"/>
      <path fill="#22494b" d="M6 0v-9h5v9zm15-9h5v5h-5zm7 0h5v5h-5zm7 0h5v5h-5z"/>
      <path stroke="#fff9dd" opacity=".48" d="M10-21h24m-20 1 7 8m-1-8 7 8m-1-8 7 8m-1-8 7 8"/>
    </g>`;
  }
  function palm(x, y, s) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#544e35" d="M0 0q1-25-10-49Q6-25 5 0Z"/>
      <path fill="#114a44" d="M-9-47q-17-12-29 1 7-3 15-2l-1 2q6-2 12 0-14 3-13 18 2-6 7-10l1 3q1-7 9-10-6 9 1 15-2-9 1-15 13 3 16 15 0-12-12-17 13-3 22 4-6-12-25-7 3-9 16-14-17-1-20 14-8-18-22-12 9 2 14 9l-3 1Z"/>
      <path fill="#49845f" d="M-8-48q-7-10-16-12 8 0 16 12m0 1q-11 0-15 10 5-7 15-10m1-1q19-7 23 1-9-6-23-1"/>
    </g>`;
  }
  const sea = `
    <circle cx="238" cy="33" r="20" fill="#ffe19c"/>
    <path fill="#7faeab" d="M0 29 38 18 73 36 97 31 130 44 156 42 195 57 225 55 246 61 282 53 302 55 343 32 364 34V71H0Z"/>
    <path fill="#488a7f" d="M0 35Q27 29 55 42T98 52L149 65H0ZM271 65l28-9 13 2q31-19 52-14v21z"/>
    <path fill="#268f9d" d="M0 62H364V112H0Z"/>
    <path fill="#157287" d="M0 75q53 15 128 9l78-1-28 4 186-6v31H0Z"/>
    <path fill="#ffe8b5" opacity=".74" d="M199 62h76l-21 2h-31zm13 4h51l-35 2zm12 4h34l-22 2zm-6 5h40l-27 2zm-15 6h52l-25 2z"/>
    <path fill="#f3d09a" d="M0 64q48 3 91 0l44 7-58 5q-47 6-77 1Z"/>
    <path fill="#286253" d="M0 65V41q24-8 42 10 12-10 20 1 6-8 11 2 20-7 31 12z"/>
    ${home(55, 66, 0.66, "#bf5941")}${home(79, 67, 0.47, "#825249")}
    ${palm(43, 66, 0.8)}${palm(99, 66, 0.52)}${palm(40, 66, 0.51)}
    <path d="M68 68h95v5H68Z" fill="#8a5435"/>
    <path d="M66 68h98" stroke="#ffe0a6" stroke-width="2"/>
    <path stroke="#4c4a36" stroke-width="2.4" d="M76 65v12m14-12v13m14-13v13m14-13v13m14-13v13m14-13v13m14-13v13"/>
    <path stroke="#addfd2" fill="none" stroke-width="1.5" d="M84 78h39m10 0h22m62 9h52m-90 4h21m78-15h67M63 85h48m12 0h23m-23 13h68m79 5h47m-101-5h22m35-6h65"/>
    <g transform="translate(165 83)">
      <path fill="#173f4c" d="M0-12q43 5 95-1L82 0H10Z"/>
      <path fill="#fff1ce" d="M11-11v-10h18v-10h24v10h33v9q-42 5-75 1"/>
      <path fill="#c85336" d="M26-30v-3h30v3zm-18 7h80v3H8zm53-1v-8h8v8zM3-9q42 5 89-1l-4 3q-39 5-83 1Z"/>
      <path stroke="#19455a" stroke-width="4" stroke-dasharray="5 2" d="M15-16h67M32-26h19"/>
      <path fill="none" stroke="#294c51" stroke-width="1.4" d="M41-33v-13m-5 5h10M63-32h6"/>
    </g>
    <path fill="#fff5d8" d="M160 82q17 4 63 2l40-1 32-4-9 3 36-2-44 5-94 1z"/>
    <path fill="#164b43" d="M0 78q20-9 29 8 8-7 15 3 21-4 26 9 12-4 24 6l30 8H0ZM296 112l36-14q12-8 16-4 6-13 16-10v28z"/>
    ${palm(24, 103, 1.27)}${palm(342, 104, 1.02)}
    <path fill="none" stroke="#355965" stroke-width="1.35" d="M157 22q4-2 8 3 3-6 9-6m-36 11q5-1 7 3 3-5 7-4m28-15q3-1 5 2 2-4 5-3"/>
  `;
  const hills = `
    <circle cx="100" cy="31" r="20" fill="#f9ce87"/>
    <path fill="#87ada3" d="M0 30 44 17 70 35 91 33 120 44 167 20 181 24 222 5 258 26 275 21 314 38 364 30V78H0Z"/>
    <path fill="#689598" d="M222 5l-9 20-11 5-6 10-34 7 28-19-9-4zM167 20l-7 13-33 10zM44 17 33 33 0 48V30Z"/>
    <path fill="#3e7776" d="M0 26q15-1 38 11l51 13 37 10 58-19 23 5 58-17 28 9 43-19 28-7V93H0Z"/>
    <path fill="#d2c577" d="M0 44q26-7 60 7t97 17v39H0Z"/>
    <path fill="#789955" d="M0 49c57-3 62 22 157 19v13H0ZM0 55q58 5 108 29H0Z"/>
    <path fill="none" stroke="#e9d596" stroke-width="2" d="M0 56c56-1 85 23 141 17M0 64c33-5 83 21 127 17M0 72c50 0 70 20 124 18"/>
    <path fill="#2f604f" d="M108 87Q146 44 230 51t134-18V112H0Z"/>
    <path fill="#89aa60" d="M14 109q68-3 136-39t144-21l70-9v72H0Z"/>
    <path fill="#416f54" d="M131 83q43-18 114-22t119-17v68H131Z"/>
    <path fill="#b5bf67" d="M129 91q52-26 132-25t103-14v60H129Z"/>
    <path fill="#5a8657" d="M129 104q44-30 131-30t104-14v52H129Z"/>
    <path fill="none" stroke="#aabe68" stroke-width="3" d="M226 87q106-4 138-18m-146 33q106-5 146-24"/>
    <path fill="#22594c" d="M214 54q-7-7 2-11-3-14 11-11 5-13 14 1 9-2 11 7l19-3q3-10 13-5 4-16 17-8 17-2 14 11 9-4 14 9l-30 6Z"/>
    ${home(239, 54, 1.23, "#b84f39")}
    <path fill="#2c5e65" d="M262 30h14l6 7h-14z"/>
    <path fill="none" stroke="#ffd9bc" d="M269 30l6 7m-10-4h13" stroke-width=".6"/>
    <path fill="none" stroke="#3b5342" stroke-width="1.2" d="M229 54V28"/>
    <path fill="#ffe998" d="M230 28q6 2 12 0v6q-7 2-12 0Z"/>
    <path fill="#f6d395" d="M243 53c-14 6-70 5-64 12s65 3 57 13-100 9-87 34h-24c8-30 95-25 103-35s-50-2-54-12 57-9 67-12Z"/>
    <path fill="#275f4f" d="M0 90q14-18 32-9 9-23 27-9 21-13 30 6 11-4 17 1 4-11 15-8 12-9 21 0 8-2 15 9l-55 18H0Z"/>
    ${home(94, 90, 0.85, "#7ab9b5")}${home(38, 97, 1.15, "#c26544")}
    <path fill="#173f39" d="M0 81q8-11 19 2 14-7 20 13 14-6 24 6 22-13 38 4l16 6H0ZM192 112q19-17 34-8 12-17 24-8 18-21 37-6 18-1 21 10 9-8 17-5 7-17 20-12 8-22 19-17v46Z"/>
    <path fill="#507a4d" d="M271 112q-9-16-21-19 12-1 21 11-6-20 6-28 2 13-4 29 8-16 19-15-13 10-18 22ZM20 112Q19 89 4 86q13 0 17 13-3-18 3-24 4 11 0 27 4-13 16-15-11 12-16 25Z"/>
  `;
  return `<svg class="villageArt" viewBox="0 0 364 112" aria-hidden="true" focusable="false">
    <defs><linearGradient id="${mode}Sun" x2="0" y2="1">
      <stop stop-color="${island ? "#85cfd9" : "#acd6d7"}"/>
      <stop offset=".62" stop-color="#fff3cd"/>
    </linearGradient></defs>
    <rect width="364" height="112" fill="url(#${mode}Sun)"/>
    <path fill="#fffef0" opacity=".83" d="M32 16h79q-7-4-22-3-12-12-22-1-7-3-13 2ZM233 18h76q-7-3-14-3-9-10-18-3-12-4-18 3Z"/>
    ${island ? sea : hills}
  </svg>`;
}
