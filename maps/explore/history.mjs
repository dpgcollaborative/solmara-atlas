// January population estimates, modelled settlement sites and openings in
// the surviving health directory each have their own calendar and geography.
export const historyYears = {
  population: Array.from({ length: 20 }, (_, i) => 2007 + i),
  urban: [1949, 1979, 1999, 2014, 2026],
  infrastructure: Array.from({ length: 61 }, (_, i) => 1965 + i),
};

export function historyYear(topic, year) {
  const years = historyYears[topic];
  return years.find((y) => String(y) === String(year)) ?? years.at(-1);
}

export function historyFrame(data, topic, requested) {
  const years = historyYears[topic];
  const year = historyYear(topic, requested);
  const index = years.indexOf(year);
  const values = {};
  const facilities = [];
  let total = 0,
    previousTotal = index ? 0 : null,
    firstTotal = 0;
  if (topic === "infrastructure") {
    for (const place of Object.keys(data.urban)) values[place] = 0;
    for (const site of data.infrastructure) {
      if (site.year > year) continue;
      facilities.push(site);
      values[site.place]++;
      if (site.year < year) previousTotal++;
      if (site.year === years[0]) firstTotal++;
    }
    total = facilities.length;
  } else {
    for (const [id, counts] of Object.entries(data[topic])) {
      values[id] = counts[index];
      // Administrative areas overlap. XS already includes every resident.
      if (topic === "population" && id !== "XS") continue;
      total += counts[index];
      if (index) previousTotal += counts[index - 1];
      firstTotal += counts[0];
    }
  }
  return { year, values, total, previousTotal, firstTotal, facilities };
}

// Decode one district once. Each place restarts the metre deltas at zero.
// Each point has a first site snapshot and a first standing plan snapshot.
export function decodeHistorySites(data) {
  const result = {};
  for (const [place, deltas] of Object.entries(data)) {
    const points = deltas.slice();
    if (points.length % 4) throw new Error("Incomplete historical site in " + place);
    for (let i = 4; i < points.length; i += 4) {
      points[i] += points[i - 4];
      points[i + 1] += points[i - 3];
    }
    result[place] = points;
  }
  return result;
}
