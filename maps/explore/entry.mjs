// Preserve links to the original multilingual map, including its locale and camera.
export function legacyTarget(href) {
  const u = new URL(href);
  const keys = [
    "lang",
    "view",
    "camera",
    "shading",
    "toggle",
    "person",
    "place",
    "site",
    "scenario",
    "destination",
    "mode",
    "season",
    "district",
    "theme",
  ];
  if (!["#map", "#downloads"].includes(u.hash) && !keys.some((key) => u.searchParams.has(key))) return null;
  return new URL("stories.html" + u.search + u.hash, u).href;
}

export function demoLinks(scope) {
  if (!["site", "portable", "full"].includes(scope)) throw Error("Unknown demo scope");
  const links = [];
  function group(name, rows) {
    for (const [href, title, description, symbol] of rows)
      links.push({ group: name, href, title, description, symbol });
  }
  group("Guided stories", [
    ["#halvi/1", "Halvi’s ferry", "Can she collect a pension and still get home?", "ferry"],
    ["#nela/1", "Nela’s registration", "Follow one birth across three public services.", "heart"],
  ]);
  group("Explore the country", [
    ["#explore/1", "Solmara Maps", "Find a settlement, a service or a front door.", "compass"],
    [
      "#navaro/1",
      "Inside Navaro",
      "Explore five neighbourhoods and trace a walk to work in the capital.",
      "city",
    ],
    ["#eastmere/1", "Eastmere", "From a working quay to the lanes of New Gardens.", "ferry"],
    ["#marindi/1", "Marindi", "See the market hall, Orchard Lane and the district hospital.", "market"],
    ["#odrena/1", "Odrena", "Follow the irrigation channels to the farming town.", "sun"],
    ["#orvan/1", "Orvan", "Climb the terraces to a pair of houses with similar names.", "walk"],
    ["#pyr/1", "Pyr Island", "Follow the trail to the ferry and find two visiting services.", "ferry"],
    ["#fenyr/1", "Fenyr", "Walk to a mountain school and find the nearest bus pickup.", "walk"],
    [
      "#explore/1?layer=older",
      "Age 65+",
      "Compare the share and number of older residents as you zoom in.",
      "people",
    ],
    [
      "#explore/1?layer=access",
      "Hospital access",
      "Compare one-hour coverage, then follow travel times down to a door.",
      "hospital",
    ],
  ]);
  if (scope === "portable") return links;
  group("Explore the country", [
    [
      "maps/coverage.html",
      "Service coverage · P2",
      "Compare districts using the current population and service directory.",
      "people",
    ],
    ["world/index.html", "Marindi at street level", "Explore the market district in 3D.", "walk"],
    [
      "data/infrastructure/Infrastructure.html",
      "Markets and infrastructure",
      "Distinguish existing services from proposed sites.",
      "market",
    ],
  ]);
  group("Run a workshop", [
    [
      "journeys/index.html#orra",
      "Household decisions",
      "Start with Orra’s seed voucher or choose Halvi or Nela.",
      "people",
    ],
    [
      "data/partner-demos/index.html",
      "One birth, three services",
      "Compare what each office can establish on a given day.",
      "heart",
    ],
    [
      "emergency/index.html",
      "Emergency response",
      "Test a cyclone, drought, ashfall or landslide response.",
      "rain",
    ],
    [
      "data/agriculture/index.html",
      "Land and harvests",
      "Investigate competing claims in the six-field Marindi pilot.",
      "sun",
    ],
    [
      "data/infrastructure-history/index.html",
      "Service history",
      "See how a late report changes the record for an earlier date.",
      "clock",
    ],
    [
      "data/baseline-options/index.html#demo",
      "Decisions under uncertainty",
      "Run six group exercises with gaps in the evidence.",
      "file",
    ],
  ]);
  if (scope === "full") {
    group("Specialist studies", [
      [
        "data/reference/index.html",
        "Field atlas · G2",
        "Inspect the terrain, addresses, climate and crossings.",
        "globe",
      ],
      [
        "data/reconciled/index.html#mode=civil&area=XS-040204",
        "Birth registration · P2",
        "Compare registered births in Navaro with the population under five.",
        "people",
      ],
      [
        "data/reconciled/journeys/index.html",
        "Door journeys · J2",
        "Explore the service directory from a household entrance.",
        "home",
      ],
      [
        "data/mobility-national/index.html",
        "Pedestrian access · M2",
        "Inspect paths and stair assumptions in each settlement.",
        "walk",
      ],
      [
        "data/regional-access/index.html",
        "Regional travel · R1",
        "Try assumed transfers between buses and ferries.",
        "ferry",
      ],
      [
        "data/journey-costs/index.html#halvi",
        "Journey costs · K1",
        "Change Halvi’s trip using the earlier routes and January budgets.",
        "bank",
      ],
    ]);
  }
  group("Earlier atlas · 2026.5", [
    [
      "miniature/index.html",
      "Two journeys in 3D",
      "Compare trips to Carrowen Harbour. The final hospital leg is excluded.",
      "globe",
    ],
    [
      "stories.html#map",
      "Service stories",
      "Open the multilingual map with its original assumptions.",
      "pin",
    ],
    ["stories.html#downloads", "Map downloads", "Get the earlier web map and QGIS projects.", "file"],
  ]);
  return links;
}

export function isSettlementKey(id) {
  return /^(?:ST-\d{4}|LC-\d{6}-\d{2})$/.test(id);
}

export function workshopLink(scope, story) {
  return scope !== "portable" && ["halvi", "nela"].includes(story) ? "journeys/index.html#" + story : null;
}
