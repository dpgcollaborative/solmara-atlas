export const climateStudies = {
  history: "Monthly history",
  normals: "Climate normals",
  projection: "Projections",
  coast: "Coastal exposure",
  storm: "Cyclone stress test",
};
export const climateMeasures = {
  history: { rain: "Rainfall", temperature: "Temperature" },
  normals: { rain: "Rainfall", temperature: "Temperature" },
  projection: {
    rain: "Annual rain",
    temperature: "Temperature",
    dry: "Dry season rain",
    wet: "Wet season rain",
  },
  coast: { residents: "Residents exposed" },
  storm: { hospital: "Hospital access", crossings: "Crossings", runoff: "Direct runoff", rain: "Storm rain" },
};

export function climateState(q) {
  function choice(key, options) {
    return options.find((v) => String(v) === q.get(key)) ?? options[0];
  }
  const climate = choice("climate", Object.keys(climateStudies));
  const yearly = climate === "history";
  const projection = climate === "projection";
  const storm = climate === "storm";
  const year = Number(q.get("year"));
  return {
    climate,
    metric: choice("metric", Object.keys(climateMeasures[climate])),
    contrast: yearly || projection ? choice("contrast", ["value", "change"]) : "value",
    year: yearly && Number.isInteger(year) && year >= 1981 && year <= 2024 ? year : 2024,
    month:
      yearly || climate === "normals"
        ? choice(
            "month",
            Array.from({ length: 13 }, (_, i) => i)
          )
        : 0,
    pathway: projection ? choice("pathway", ["ssp245", "ssp126", "ssp370", "ssp585"]) : "ssp245",
    horizon: projection ? choice("horizon", [2040, 2080]) : 2040,
    sea: climate === "coast" ? choice("sea", [100, 25, 50, 200, 300]) : 100,
    storm: storm ? choice("storm", [14, 0, 7, 28]) : 14,
    policy: storm ? choice("policy", ["combined", "expanded"]) : "combined",
  };
}

function climateYear(series, temperature, year) {
  if (!temperature) return series.reduce((a, b) => a + b, 0);
  // Weight replay temperatures by real month length. Normals use the mean calendar.
  const days = [31, year ? (year % 4 === 0 ? 29 : 28) : 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return series.reduce((a, b, i) => a + b * days[i], 0) / days.reduce((a, b) => a + b, 0);
}

function climateSample(record, s, index, population) {
  const temperature = s.metric === "temperature";
  if (s.climate === "history" || s.climate === "normals") {
    const normal = temperature ? record.normalTemp : record.normalRain;
    const start = 12 * (s.year - 1981);
    const months =
      s.climate === "normals" ? normal : (temperature ? record.temp : record.rain).slice(start, start + 12);
    const baseline = s.month ? normal[s.month - 1] : climateYear(normal, temperature);
    return {
      value:
        s.climate === "normals"
          ? baseline
          : s.month
            ? months[s.month - 1]
            : climateYear(months, temperature, s.year),
      months,
      baseline,
      normal,
    };
  }
  if (s.climate === "projection") {
    const metric = temperature ? "temp" : s.metric;
    const period = record[s.pathway + "_" + s.horizon];
    return {
      value: period[metric],
      baseline: record.baseline[metric],
      spread: [period[metric + "_p10"], period[metric + "_p90"]],
    };
  }
  if (s.climate === "coast")
    return {
      value: record.residents[index],
      households: record.households[index],
      services: record.services[index],
    };
  if (s.metric === "rain" || s.metric === "runoff")
    return { value: record[s.metric][index], baseline: record[s.metric][0] };
  const route = record[s.policy][index];
  if (population === undefined) return { ...route, value: route.unreachable };
  return {
    ...route,
    value: route.minutes === null ? population : 0,
    newly: route.newly ? population : 0,
    within60: route.minutes !== null && route.minutes <= 60 ? population : 0,
  };
}

function climateRegion(rows, additive) {
  const first = rows[0];
  const result = {};
  for (const key of ["value", "baseline", "households", "services", "newly", "within60"]) {
    if (key in first) result[key] = rows.reduce((sum, r) => sum + r[key], 0) / (additive ? 1 : rows.length);
  }
  // An average of local percentiles is not a regional model percentile.
  for (const key of ["months", "normal"])
    if (key in first)
      result[key] = first[key].map((_, i) => rows.reduce((sum, r) => sum + r[key][i], 0) / rows.length);
  return result;
}

function climateScale(s, additive) {
  const heat = s.metric === "temperature";
  const rain = ["#f5e3ad", "#cbe4c1", "#79ccc2", "#3294aa", "#165d87", "#293765"];
  const warm = ["#305c87", "#62a5ba", "#c6e2ce", "#f7df9e", "#ef9459", "#aa383f"];
  if (additive)
    return {
      cuts: [1, 100, 500, 2000, 5000],
      colors: ["#dce9df", "#f3da9e", "#ecae6d", "#dc724d", "#ac3e42", "#6b2543"],
    };
  if (s.contrast === "change") {
    const step = heat ? 1 : s.month || s.metric === "dry" ? 20 : 100;
    return {
      cuts: [-2, -0.5, -0.05, 0.05, 0.5, 2].map((n) => n * step),
      colors: heat
        ? ["#275585", "#629cbf", "#b7d4df", "#f5f2d9", "#f6c587", "#e58352", "#a03439"]
        : ["#994525", "#cf8151", "#efc399", "#f5f2d9", "#a4d5cc", "#409eab", "#205b8b"],
    };
  }
  if (heat) return { cuts: [16, 20, 23, 25, 28], colors: warm };
  if (s.climate === "storm") return { cuts: [30, 60, 90, 120, 160], colors: rain };
  if (s.month) return { cuts: [20, 50, 100, 200, 350], colors: rain };
  if (s.metric === "dry") return { cuts: [150, 200, 250, 350, 500], colors: rain };
  return { cuts: [1000, 1300, 1600, 2000, 2600], colors: rain };
}

export function climateSnapshot(data, s, places) {
  const coast = s.climate === "coast";
  const routes = s.climate === "storm" && ["hospital", "crossings"].includes(s.metric);
  const additive = coast || routes;
  const index = data.levels?.indexOf(coast ? s.sea : s.storm);
  const byId = new Map(),
    groups = new Map();
  const national = climateSample(data.national, s, index);
  for (const p of places) {
    const row = climateSample(data.places[p.id], s, index, p.residents);
    byId.set(p.id, row);
    for (const id of [p.communeId, p.districtId]) {
      if (!groups.has(id)) groups.set(id, []);
      groups.get(id).push(row);
    }
  }
  for (const [id, rows] of groups) byId.set(id, climateRegion(rows, additive));
  for (const row of [national, ...byId.values()]) {
    row.mapped = s.contrast === "change" ? row.value - row.baseline : row.value;
  }
  const runoff = s.climate === "storm" && s.metric === "runoff" && s.storm === 0;
  return { byId, national, additive, coast, routes, runoff, index, ...climateScale(s, additive) };
}

export function climateBand(view, value) {
  const i = view.cuts.findIndex((cut) => value < cut);
  return view.colors[i === -1 ? view.cuts.length : i];
}

export function climatePixel(view, code) {
  if (view.coast && code >= 1 && code <= view.index + 1) return "#c52c53";
  if (view.runoff && code >= 0) return climateBand(view, code);
  return null;
}
