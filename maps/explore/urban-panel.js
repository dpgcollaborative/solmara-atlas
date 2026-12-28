function streetSwitch(includeCompare = false) {
  if (state.step === 3 || state.step === 5) return "";
  return tabs("layout", [
    ["register", "Register"],
    ...(includeCompare ? [["compare", "Compare"]] : []),
    ["proposed", "Proposal"],
  ]);
}
function streetOverview() {
  return (
    '<button class="cityEntry" id="openStreets" data-block="olive">' +
    icon("city") +
    "<span>Explore the street design<small>Compare six places with the register</small></span>" +
    icon("chevron") +
    "</button>"
  );
}
function streetPanel() {
  const place = cityStudySites[state.block],
    s = capital.study;
  const details =
    state.block === "olive"
      ? "<h3>Buildings aligned with the street</h3>" +
        '<div class="frontage">' +
        [
          ["Register", s.before],
          ["Proposal", s.after],
        ]
          .map(
            ([title, m]) =>
              "<span>" +
              title +
              '</span><span class="frontBar"><i style="width:' +
              Math.round(m.aligned) +
              '%"></i></span><b>' +
              Math.round(m.aligned) +
              "%</b>"
          )
          .join("") +
        "</div>" +
        '<p class="cityFine">The bars show how many buildings line up with the nearest street, within 10°. In a 1.4 km square around Old Olive Road we found ' +
        count(s.before.near) +
        " buildings within 12 m of a street in the register and " +
        count(s.after.near) +
        " in the proposal.</p>"
      : "";
  return (
    cityTitle() +
    "<h1>" +
    esc(place.name) +
    "</h1>" +
    streetSwitch(true) +
    "<p>" +
    esc(place.copy) +
    "</p>" +
    cityBlockToggle() +
    '<div class="streetChoices" role="group" aria-label="Street views">' +
    Object.entries(cityStudySites)
      .map(
        ([key, v]) =>
          '<button data-block="' +
          key +
          '" aria-pressed="' +
          (key === state.block) +
          '">' +
          v.short +
          "</button>"
      )
      .join("") +
    "</div>" +
    details +
    '<p class="cityFine">The proposal rearranges ' +
    count(s.moved) +
    " buildings across Navaro and adds " +
    s.streetCount +
    " street links and " +
    s.passageCount +
    " footways, plus " +
    count(navaro.branches || 0) +
    " short branches on the outskirts. Travel times use the register.</p>"
  );
}
function visitStreet(key) {
  if (!Object.hasOwn(cityStudySites, key)) return;
  selectionNumber++;
  stopWalk(true);
  buildingVisit = null;
  selected = null;
  collapsed = false;
  const { base, buildings, layout } = state;
  state = { ...storyState("#navaro/1"), base, buildings, layout, block: key };
  streetRange.value = 50;
  render();
}
function returnToCity() {
  if (state.block) visitStreet(state.block);
  else go("navaro", state.step);
}
async function setLayout(layout) {
  if (layout === "compare" && !state.block) return;
  state.layout = layout;
  if (layout === "compare") streetRange.value = 50;
  if (state.mode === "explore" && selected?.detail) await pick(selected.id, true);
  else if (buildingVisit) await visitBuilding(buildingVisit.door, true);
  else render(false, false, true);
  $('[data-layout][aria-pressed="true"], [data-layout]:not([aria-pressed])')?.focus({ preventScroll: true });
}
