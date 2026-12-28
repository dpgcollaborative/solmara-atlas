// The terrain samples are uniformly spaced in plan distance. Weather changes
// the itinerary time, but never the geometry or the position of the walker.
function villageLeg() {
  const { pyr, fenyr } = bundle.villages;
  if (state.mode === "pyr" && state.step === 1) return pyr.path;
  if (state.mode === "fenyr" && state.step === 2) return fenyr.path;
  if (state.mode === "fenyr" && state.step === 4) return fenyr.pickup;
  return null;
}
function villageRoute() {
  const leg = villageLeg();
  return leg ? guideRoute(leg.xy ?? H.dry.out[1].xy) : null;
}

let villageFraction = 0,
  villageAnimation = null;
function villageProgress() {
  return villageFraction;
}
function stopVillagePlayback(reset = true) {
  if (villageAnimation !== null) cancelAnimationFrame(villageAnimation);
  villageAnimation = null;
  if (reset) villageFraction = 0;
  villageButton();
}
function villageButton() {
  const button = $("#villagePlay");
  if (!button) return;
  const playing = villageAnimation !== null;
  const action = playing ? "Pause" : villageFraction === 1 ? "Replay" : "Play";
  button.innerHTML = icon(action.toLowerCase()) + action;
  button.setAttribute("aria-label", action + " walk");
  button.setAttribute("aria-pressed", String(playing));
}

function villageScale(samples) {
  // Give the nearly level school trail at least ten metres of headroom.
  const min = Math.min(...samples),
    max = Math.max(...samples);
  const unit = max - min > 100 ? 100 : 5;
  const low = Math.floor(min / unit) * unit;
  const high = Math.max(low + 10, Math.ceil(max / unit) * unit);
  return { low, high, x: (fraction) => 46 + fraction * 246, y: (z) => 60 - (50 * (z - low)) / (high - low) };
}
function villageProfile() {
  const leg = villageLeg();
  if (!leg) return "";
  const { elevations, gridStep } = leg;
  const { low, high, x, y } = villageScale(elevations);
  const line = elevations
    .map((z, i) => x(i / (elevations.length - 1)).toFixed(2) + "," + y(z).toFixed(2))
    .join(" ");
  const start = state.mode === "pyr" ? "Pyr Village" : "Fenyr";
  const end = state.mode === "pyr" ? "Jetty" : state.step === 2 ? "Fenyr Primary" : "Edva turn";
  const description =
    start +
    " to " +
    end +
    ". Elevation ranges from about " +
    Math.round(Math.min(...elevations)) +
    " to " +
    Math.round(Math.max(...elevations)) +
    " m.";
  return `<div class="villageProfile">
    <div class="villageHeight"><b>Elevation <span id="villageLevel"></span></b><span>${gridStep} m terrain grid</span></div>
    <svg class="villageSection" role="img" aria-label="${description}" viewBox="0 0 300 84">
      <defs><linearGradient id="villageSlope" x2="0" y2="1">
        <stop stop-color="#6fb69e"/><stop offset="1" stop-color="#e1f1e7"/>
      </linearGradient></defs>
      <path d="M46 10H292M46 35H292M46 60H292" fill="none" stroke="#bfd5cf" stroke-dasharray="3 3"/>
      <path d="M46 60L${line}L292 60Z" fill="url(#villageSlope)"/>
      <polyline points="${line}" stroke="#086858" stroke-width="2" fill="none" stroke-linejoin="round"/>
      <g text-anchor="end"><text x="39" y="14">${high} m</text><text x="39" y="64">${low} m</text></g>
      <text x="46" y="78">${start}</text><text x="292" y="78" text-anchor="end">${end}</text>
      <g id="villageCursor">
        <path d="M0 5V64" stroke="#9e481c" stroke-dasharray="3 2"/>
        <circle r="5" fill="#bf541f" stroke="#fff" stroke-width="2"/>
      </g>
    </svg>
    <div class="villageTransport">
      <button type="button" id="villagePlay" aria-pressed="false">Play</button>
      <input id="villageScrub" type="range" min="0" max="1000" step="1" value="0" aria-label="Distance along the walk to ${end}">
      <span id="villageDistance"></span>
    </div>
  </div>`;
}

function bindVillageProfile() {
  const range = $("#villageScrub"),
    leg = villageLeg();
  stopVillagePlayback(!range || !leg);
  if (!range || !leg) return;
  const { elevations, metres } = leg;
  const { x, y } = villageScale(elevations);
  const cursor = $("#villageCursor"),
    dot = cursor.querySelector("circle");
  const level = $("#villageLevel"),
    distance = $("#villageDistance");
  function seek(fraction) {
    villageFraction = fraction;
    const i = fraction * (elevations.length - 1),
      a = Math.floor(i),
      b = Math.ceil(i);
    const z = elevations[a] + (i - a) * (elevations[b] - elevations[a]);
    cursor.setAttribute("transform", "translate(" + x(fraction) + " 0)");
    dot.setAttribute("cy", y(z));
    distance.textContent = distanceLabel(metres * fraction);
    level.textContent = "≈ " + Math.round(z) + " m";
    range.value = Math.round(fraction * 1000);
    range.setAttribute(
      "aria-valuetext",
      distance.textContent + " of " + distanceLabel(metres) + ", elevation about " + Math.round(z) + " m"
    );
    drawSoon();
  }
  range.oninput = () => {
    seek(range.valueAsNumber / 1000);
    stopVillagePlayback(false);
  };
  $("#villagePlay").onclick = () => {
    if (villageAnimation !== null) return stopVillagePlayback(false);
    if (villageFraction === 1) seek(0);
    const duration = 14500;
    const start = performance.now() - villageFraction * duration;
    function tick(now) {
      if (!range.isConnected) return stopVillagePlayback();
      seek(clamp((now - start) / duration, 0, 1));
      if (villageFraction === 1) return stopVillagePlayback(false);
      villageAnimation = requestAnimationFrame(tick);
    }
    villageAnimation = requestAnimationFrame(tick);
    villageButton();
  };
  seek(villageFraction);
}
