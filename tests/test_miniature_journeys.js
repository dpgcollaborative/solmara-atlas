const assert = require("node:assert/strict");
const { test } = require("node:test");
require("../data/source/atlas-2026.4.js");
require("../miniature/journeys.js");

const { carrowenJourneys, solmara } = globalThis;

for (const [season, walkMinutes, ferryMinutes, wait, landing] of [
  ["dry", 354, 236, 25, 106],
  ["rainy", 528, 367, 65, 159],
]) {
  test(`${season} journeys use the published hospital routes and arrival times`, () => {
    const journeys = carrowenJourneys(season);
    assert.deepEqual(journeys.map(j => [j.name, j.mode, j.distanceKm, j.minutes, j.wait]), [
      ["Orvan", "foot", 18.04, walkMinutes, 0],
      ["Pyr Village", "ferry", 51.04, ferryMinutes, wait],
    ]);
    for (const journey of journeys) {
      const source = solmara.travel.routes.features.find(({ properties: p }) =>
        p.settlementName === journey.name && p.mode === journey.mode &&
        p.season === season && p.destinationName === "Carrowen District Hospital");
      assert.equal(journey.points, source.geometry.coordinates);
      assert.deepEqual(journey.at(-10), journey.at(0));
      assert.deepEqual(journey.at(0).position, journey.points[0]);
      assert.equal(journey.at(0).progress, 0);
      assert.equal(journey.at(0).state, "walking");
      assert.equal(journey.at(journey.minutes - 0.1).state, "walking");
      const finish = journey.at(journey.minutes);
      assert.deepEqual(finish.position, journey.points.at(-1));
      assert.equal(finish.progress, 1);
      assert.equal(finish.state, "arrived");
      assert.deepEqual(journey.at(journey.minutes + 20), finish);
    }
    assert.deepEqual(journeys[0].points.at(-1), journeys[1].points.at(-1));
  });

  test(`${season} ferry waits at Pyr Landing before sailing, then ends on foot`, () => {
    const [, ferry] = carrowenJourneys(season);
    const crossing = solmara.atlas.ferries.features.find(f => f.properties.code === "FR-02");
    assert.deepEqual(ferry.points.slice(1, -1), crossing.geometry.coordinates.slice().reverse());
    assert.equal(ferry.at(landing - 1).state, "walking");
    const paused = ferry.at(landing + 1);
    assert.equal(paused.state, "waiting");
    assert.deepEqual(paused.position, crossing.geometry.coordinates.at(-1));
    assert.ok(Math.abs(paused.progress - 5.31 / ferry.distanceKm) < 0.001);
    assert.deepEqual(ferry.at(landing + wait - 1), paused);
    assert.equal(ferry.at(landing + wait + 1).state, "sailing");
    assert.equal(ferry.at(ferryMinutes - 6).state, "sailing");
    const approach = ferry.at(ferryMinutes - 3);
    assert.equal(approach.state, "walking");
    assert.ok(approach.position[0] < crossing.geometry.coordinates[0][0]);
    assert.ok(approach.position[0] > ferry.points.at(-1)[0]);
  });
}

test("Orvan starts northeast, follows the trail and speeds up on the last local road", () => {
  const [foot] = carrowenJourneys("dry");
  assert.ok(Math.abs(foot.at(0).heading - 0.6) < 0.01);
  const trail = foot.at(10);
  assert.ok(trail.position[0] > foot.points[0][0] && trail.position[0] < foot.points[1][0]);
  assert.ok(Math.abs(trail.progress * foot.distanceKm - 0.5) < 0.01);
  assert.ok(Math.abs((1 - foot.at(344).progress) * foot.distanceKm - 2 / 3) < 0.01);
  assert.deepEqual(foot.at(10), trail);
});

test("terrain detours move the walkers and odometer, while keeping each leg's clock and ferry stops", () => {
  const routes=carrowenJourneys("dry");
  const detour={
    leg(a,b) { return [a,[a[0]-.001,a[1]+.002],b]; }
  };
  const [foot,boat]=carrowenJourneys("dry",detour);
  assert.ok(foot.distanceKm>routes[0].distanceKm);
  assert.deepEqual(foot.points[1],detour.leg(...routes[0].points)[1]);
  assert.ok(foot.at(1).position[0]<foot.points[0][0]);
  assert.deepEqual(boat.points.slice(2,-2),routes[1].points.slice(1,-1));
  assert.deepEqual(boat.at(117).position,routes[1].at(117).position);
  for (const t of [0,5,105,107,130,132,180,233,236,354]) {
    assert.equal(foot.at(t).state,routes[0].at(t).state);
    assert.equal(boat.at(t).state,routes[1].at(t).state);
  }
  assert.deepEqual(boat.landings,[routes[1].points[1],routes[1].points.at(-2)]);
});
