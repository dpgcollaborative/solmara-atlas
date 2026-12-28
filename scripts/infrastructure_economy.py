"""Local economic contexts for demos. Never assigns an occupation to a resident."""

from collections import Counter, defaultdict
import json

import numpy as np
from osgeo import gdal

import population_households as ph
from place_setting import UTM
from infrastructure_sites import VERSION


# ISIC Rev.4 divisions are search aids for *activities*. A person's occupation,
# income source and employer's industry cannot substitute for each other.
ACTIVITY = {
    "veg_sale": ("Market gardening", "01", "enterprise"),
    "rice": ("Paddy cultivation", "01", "enterprise"),
    "beans": ("Beans for the cooperative", "01", "enterprise"),
    "spices": ("Smallholder spice crops", "01", "enterprise"),
    "orchard": ("Coconut and fruit plots", "01", "enterprise"),
    "livestock": ("Small livestock", "01", "enterprise"),
    "field": ("Seasonal crop labour", "01", "casual"),
    "roots": ("Roots for sale", "01", "enterprise"),
    "garden": ("Household food garden", "", "food"),
    "fish_sale": ("Catch sold at landing", "03", "enterprise"),
    "own_fish": ("Catch retained for food", "", "food"),
    "drying": ("Fish drying and processing", "10", "enterprise"),
    "grading": ("Produce grading and packing", "", "casual"),
    "port": ("Cargo handling and storage", "52", "wage"),
    "marine": ("Boat engine repair", "33", "enterprise"),
    "power": ("Electricity supply", "35", "wage"),
    "truck": ("Road haulage", "49", "enterprise"),
    "sea": ("Coastal passenger transport", "50", "wage"),
    "porter": ("Paid carrying on foot", "", "casual"),
    "shop": ("Retail stall or shop", "47", "enterprise"),
    "trader": ("Produce wholesale", "46", "enterprise"),
    "cafe": ("Meal preparation and service", "56", "casual"),
    "services": ("Public administration", "84", "wage"),
    "bank": ("Bank counter service", "64", "wage"),
    "care": ("Health services", "86", "wage"),
    "teach": ("School education", "85", "wage"),
    "pharmacy": ("Proposed pharmacy retail", "47", "enterprise"),
    "director": ("Company director pay", "", "wage"),
    "pharmacist": ("Pharmacist with a separate employer", "", "wage"),
    "construction": ("House construction", "41", "casual"),
    "repairs": ("Workshop repair", "", "wage"),
    "family": ("Family remittance", "", "transfer"),
    "pension": ("Pension payment", "", "transfer"),
    "grant": ("Child grant", "", "transfer"),
}
# Each question should work from a particular person's or institution's decision.
PROFILES = {
    "hall": (
        "Produce hall and workshops",
        "shop repairs cafe grading services care trader",
        "A trader has already paid for vegetables. How much cash survives a lost market day?",
        "Compare committed and avoidable costs. Keep the proposed lunch counter separate.",
    ),
    "beans": (
        "Bean growers and collectors",
        "beans field grant garden",
        "The buyer pays after the family budget closes. Can the cooperative advance part of the receipt?",
        "Compare the growers’ fair with the long haul to Marindi and check the rainy transfer.",
    ),
    "vegetables": (
        "Canal-side vegetables",
        "veg_sale field trader garden",
        "The collection truck can visit only one buyer before intake closes. Where can the load go?",
        "Test Varen against Marindi. A store beside a canal gives no evidence of water rights.",
    ),
    "packing": (
        "Grading and cold storage",
        "grading port truck trader",
        "What happens to a packing shift when a delivery misses intake?",
        "Check the chain from Odrena and confirm power backup before holding produce.",
    ),
    "port": (
        "Port shifts and repair",
        "port marine power cafe",
        "A worker starts before the bank opens. Which counter can receive a deposit?",
        "Inspect shift access and payroll services at the Eastmere branch.",
    ),
    "landing": (
        "Fishing and ferry trade",
        "fish_sale own_fish teach sea",
        "A boat cannot leave. What income disappears and what food must be bought?",
        "Compare sunk and avoided trip costs. The ferry terminal is a passenger landmark.",
    ),
    "capital": (
        "Capital services and finance",
        "bank services care teach family",
        "Can a bank employee support relatives on an island with no mobile service?",
        "Trace an outgoing transfer separately from its collection and from ferry access.",
    ),
    "pharmacy": (
        "Regional health trade",
        "pharmacy care shop",
        "A licence is delayed. Which income belongs to the company and which to a worker?",
        "Keep director pay separate from medicine sales and use the separate pharmacy job.",
    ),
    "island": (
        "Island gardens and remittances",
        "garden own_fish family sea shop",
        "What still arrives if the crossing is cancelled?",
        "Compare the local food basket, money sent, cash collected and the cost of a return trip.",
    ),
    "trail": (
        "Upland gardens and porters",
        "garden porter livestock",
        "Which goods can reach a path-only community before the next visit?",
        "Use carrying time, local exchange and an offline follow-up. Check the return journey.",
    ),
    "foothill": (
        "Remote foothill gardens",
        "garden livestock porter",
        "Could a lower settlement still need an overnight delivery?",
        "Check the walking route and a local food reserve before relying on elevation.",
    ),
    "shore": (
        "Inshore catch and mixed plots",
        "own_fish fish_sale drying orchard",
        "How should a buyer distinguish household food from a lot for sale?",
        "Verify a landing and ice supply before modelling a shipment. Coast distance alone proves neither.",
    ),
    "inland": (
        "Inland trade and mixed plots",
        "orchard garden shop drying",
        "Is this a catch location or a place to sell preserved fish?",
        "Check the route to a seller. Do not place a landing at an inland village centre.",
    ),
    "valley": (
        "Valley crops and farm labour",
        "veg_sale rice field garden",
        "Which growers lose a selling day if the nearby market closes?",
        "Separate a mapped field from an irrigated holding. Verify the canal and crop calendar.",
    ),
    "plots": (
        "Small plots and seasonal work",
        "garden field livestock",
        "Does a labourer need wage replacement, farm inputs or both?",
        "Check where the field is and who cultivates it before offering farm assistance.",
    ),
    "farms": (
        "Mixed rain-fed farming",
        "roots spices garden livestock field",
        "How much produce could be sold after meeting household food needs?",
        "Compare the local and regular market journeys before assuming a sale.",
    ),
    "dryland": (
        "Seasonally dry smallholdings",
        "roots livestock field garden",
        "Where could an input delivery arrive before a lean period?",
        "Check the monthly rain series. Dry conditions alone do not establish crop loss.",
    ),
    "commute": (
        "Town-linked wages and trade",
        "construction shop garden cafe",
        "Can a casual worker reach a shift and a registration appointment in one day?",
        "Check which town is quickest in rain and whether the office still has a session.",
    ),
    "fringe": (
        "Outlying trade and home plots",
        "shop garden construction",
        "Would a travelling agent save a second trip for an irregular earner?",
        "Check market day, travel and cash availability before classifying this as a commuter belt.",
    ),
    "town": (
        "Town commerce and services",
        "shop services truck cafe",
        "Could a licence renewal and a supply purchase share one trip?",
        "Check the market calendar against counter opening hours.",
    ),
    "corridor": (
        "Port supply corridor",
        "truck port shop garden",
        "Can a haulier meet a morning shift when rain slows the road?",
        "Test the actual town route. A port district label gives no evidence of a local wharf.",
    ),
}

ANCHORS = {
    "ST-0516": "hall",
    "ST-0325": "beans",
    "ST-0692": "vegetables",
    "ST-0014": "packing",
    "ST-0012": "port",
    "ST-0271": "landing",
    "ST-0649": "capital",
    "ST-0238": "pharmacy",
}
EXAMPLES = {
    "ST-0516": {
        "shop": "L-001",
        "repairs": "L-002",
        "cafe": "L-007",
        "grading": "L-011",
        "services": "L-012|L-013",
        "care": "L-014",
    },
    "ST-0325": {"beans": "L-003", "field": "L-004", "grant": "L-005"},
    "ST-0692": {"veg_sale": "AG-002"},
    "ST-0014": {"grading": "AG-003"},
    "ST-0271": {
        "fish_sale": "L-008",
        "own_fish": "HH-0000005",
        "teach": "L-009",
        "sea": "TR-001",
    },
    "ST-0649": {"bank": "L-010", "family": "HH-0000006"},
    "ST-0238": {"director": "L-015", "pharmacist": "L-016"},
    "ST-0739": {"pension": "L-006", "family": "HH-0000003"},
}


def classify(r, coast=2000, grade_zone=300, commute=30, fields=2000):
    """Choose a demo lens using the source zone and independent local evidence."""
    if r["place_id"] in ANCHORS:
        return ANCHORS[r["place_id"]]
    zone = r["zone"]
    if zone == "outer-island":
        return "island"
    if zone == "remote-highland":
        return "trail" if float(r["elevation_m"]) >= grade_zone else "foothill"
    if zone == "coastal-fishing":
        return "shore" if float(r["sea_m"]) <= coast else "inland"
    if zone == "irrigated-farming":
        return "valley" if float(r["farm_m"]) <= fields else "plots"
    if zone == "industrial-port":
        return "corridor"
    if r["place_type"] in ph.URBAN:
        return "town"
    if zone in ("metropolitan", "peri-urban", "market-town") or "urban_fringe" in r.get(
        "flags", ""
    ):
        return "commute" if float(r["urban_rainy_min"]) <= commute else "fringe"
    if zone != "rural-smallholder":
        raise ValueError(f"Unrecognised zone {zone}")
    return "dryland" if float(r["dry_mm"]) < 150 else "farms"


def gradient(height):
    dy, dx = np.gradient(height, 100.0)
    grade = np.hypot(dy, dx) * 100.0
    grade[~np.isfinite(height)] = np.nan
    grade[[0, -1], :] = np.nan
    grade[:, [0, -1]] = np.nan
    return grade


def terrain(reference):
    """A terrain screen around the centre. Excludes stencil edges, never infers farm area."""
    gdal.UseExceptions()
    grid = gdal.Warp(
        "",
        str(reference / "basemaps/elevation_100m.tif"),
        format="MEM",
        dstSRS="EPSG:32744",
        outputBounds=(272000, 8783400, 421600, 8917000),
        xRes=100,
        yRes=100,
        dstNodata=-9999,
        resampleAlg="bilinear",
        outputType=gdal.GDT_Float32,
    )
    height = grid.ReadAsArray()
    height[height <= 0] = np.nan
    slope = gradient(height)
    yy, xx = np.ogrid[: height.shape[0], : height.shape[1]]
    screen = {}
    for r in ph.read_csv(reference / "current_places.csv"):
        x, y = UTM(float(r["longitude"]), float(r["latitude"]))
        cx = (x - 272000) / 100 - 0.5
        cy = (8917000 - y) / 100 - 0.5
        window = np.s_[
            max(0, int(cy) - 21) : int(cy) + 22, max(0, int(cx) - 21) : int(cx) + 22
        ]
        idx = (yy[window[0], :] - cy) ** 2 + (xx[:, window[1]] - cx) ** 2 <= 400
        grade = slope[window][idx]
        valid = np.isfinite(grade)
        if not np.any(valid):
            raise ValueError(f"Empty terrain window at {r['id']}")
        screen[r["id"]] = dict(
            terrain_cells=int(valid.sum()),
            slope_cells=int(np.sum((grade >= 5) & (grade < 25))),
            relief_m=round(float(np.ptp(height[window][idx][valid])), 1),
        )
    return screen


def sensitivity(rows):
    for name, values in (
        ("coast", (1000, 5000)),
        ("commute", (15, 60)),
        ("grade_zone", (150, 600)),
        ("fields", (1000, 3000)),
    ):
        for value in values:
            changed = [r for r in rows if classify(r, **{name: value}) != r["profile"]]
            yield dict(
                factor=name,
                value=value,
                changes=len(changed),
                residents=sum(int(r["residents"]) for r in changed),
                changed_places="|".join(r["place_id"] for r in changed),
            )


def build(reference, population, out):
    zones = json.loads((ph.COUNTRY / "indicators.json").read_text(encoding="utf-8"))[
        "zones"
    ]
    land = terrain(reference)
    market = {
        (r["place_id"], r["season"], r["case"]): r
        for r in ph.read_csv(out / "access/places.csv")
        if r["service"] == "markets" and r["case"] in ("network", "regular")
    }
    receipts = defaultdict(list)
    for r in ph.read_csv(out / "accounts/ledger.csv"):
        receipts[r["place_id"]].append(r["livelihood_id"])
    anchors = defaultdict(list)
    for r in ph.read_csv(population / "inventory/sites.csv"):
        anchors[r["place_id"]].append(r["site_id"])
    rows, activities = [], []
    for row in ph.read_csv(out / "setting/places.csv"):
        pid = row["place_id"]
        tag = classify(row)
        profile = PROFILES[tag]
        evidence = EXAMPLES.get(pid, {})
        for a in dict.fromkeys([*profile[1].split(), *evidence]):
            label, division, flow = ACTIVITY[a]
            record = evidence.get(a, "")
            scope = (
                "facility only"
                if record.startswith(("AG-", "TR-"))
                else "receipts"
                if record.startswith("L-")
                else "household"
                if record.startswith("HH-")
                else "scenario"
            )
            activities.append(
                dict(
                    place_id=pid,
                    profile=tag,
                    activity=a,
                    label=label,
                    isic4_division=division,
                    flow=flow,
                    evidence="example" if a in evidence else "candidate",
                    source_ids=record,
                    evidence_scope=scope,
                )
            )
        dry = market[pid, "dry", "network"]
        wet = market[pid, "rainy", "network"]
        regular = market[pid, "rainy", "regular"]
        rows.append(
            dict(
                **row,
                profile=tag,
                context=profile[0],
                **land[pid],
                zone_text=zones[row["zone"]]["livelihoods"],
                field_scope="valley sample"
                if row["district_code"] == "XS-0202"
                else "outside",
                anchors="|".join(anchors[pid]),
                receipts="|".join(receipts[pid]),
                market_id=dry["plurality_site"],
                wet_market_id=wet["plurality_site"],
                market_dry_median=dry["p50_min"],
                market_wet_median=wet["p50_min"],
                wet_market60=wet["within60"],
                regular_wet60=regular["within60"],
                fair_gain=int(wet["within60"]) - int(regular["within60"]),
            )
        )
    if set(land) != {r["place_id"] for r in rows} or len(rows) != 415:
        raise ValueError("Incomplete economic geography")
    profiles = []
    for k, (label, _, decision, notes) in PROFILES.items():
        local = [r for r in rows if r["profile"] == k]
        if local:
            profiles.append(
                dict(
                    profile=k,
                    label=label,
                    places=len(local),
                    decision=decision,
                    check=notes,
                    **{
                        v: sum(int(r[v]) for r in local)
                        for v in (
                            "residents",
                            "households",
                            "wet_market60",
                            "regular_wet60",
                            "fair_gain",
                        )
                    },
                )
            )
    folder = out / "economy"
    folder.mkdir()
    ph.write_csv(folder / "places.csv", rows)
    ph.write_csv(folder / "profiles.csv", profiles)
    ph.write_csv(folder / "activities.csv", activities)
    ph.write_csv(folder / "sensitivity.csv", sensitivity(rows))
    ph.write_csv(
        folder / "seasonality.csv",
        (
            dict(
                **r,
                road_season="rainy"
                if int(r["month"]) in (11, 12, 1, 2, 3, 4)
                else "dry",
            )
            for r in ph.read_csv(reference / "climate/monthly.csv")
        ),
    )
    info = dict(
        edition=VERSION,
        places=len(rows),
        profiles=len(profiles),
        flows=Counter(r["flow"] for r in activities),
        evidence=Counter(r["evidence"] for r in activities),
        flags=Counter(f for r in rows for f in r["flags"].split("|") if f),
        different_wet_market=sum(r["market_id"] != r["wet_market_id"] for r in rows),
        fair_gain=sum(r["fair_gain"] for r in rows),
    )
    ph.write_json(folder / "summary.json", info)
    return info
