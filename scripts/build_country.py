"""Compile the atlas CSVs into the common web and QGIS country snapshot."""

import argparse
import csv
import shutil
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"
CATEGORIES = {
    "HF": "health",
    "HC": "health",
    "PS": "government",
    "ID": "government",
    "CR": "government",
    "PO": "government",
    "SC": "education",
    "SW": "welfare",
    "BK": "finance",
    "AT": "finance",
    "MM": "finance",
    "AG": "economy",
    "MK": "economy",
    "TR": "transport",
    "EM": "emergency",
}
# Household context and informal connections outside a person's primary site.
VISITS = {
    "P-001": ["SC-001"],
    "P-002": ["MK-001", "SC-001"],
    "P-003": ["MK-001"],
    "P-005": ["SC-004"],
    "P-009": ["HF-006"],
    "P-010": ["HF-012", "TR-001", "BK-006"],
    "P-011": ["HF-012"],
    "P-012": ["PS-007"],
    "P-013": ["TR-001", "BK-006"],
    "P-016": ["BK-006"],
    "P-017": ["SC-009"],
    "P-018": ["PS-002"],
    "P-019": ["PS-002"],
    "P-022": ["HF-002"],
}


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def build(locations):
    places = {p["place_id"]: p for p in read("../administrative/solmara-gazetteer.csv")}
    profile = json.loads((DATA / "indicators.json").read_text())
    operators = {op["code"]: op["name"] for op in read("institutions.csv")}

    def point(row):
        loc = locations[row["id"]]
        place = places[row["settlementId"]]
        return dict(
            id=row["id"],
            settlementId=row["settlementId"],
            place=place["name"],
            districtCode=place["district_code"],
            longitude=float(loc["longitude"]),
            latitude=float(loc["latitude"]),
            placement=loc["placement"],
        )

    sites = []
    for row in read("../context/facilities.csv") + read("sites.csv"):
        key = row["id"]
        group = CATEGORIES[key.split("-")[0]]
        if "level" in row:
            owner = "MOH" if group == "health" else "MMC" if key == "PS-007" else "CRPD"
            row["operator"] = owner
            row["kind"] = row["level"]
            row["services"] = row["services"].replace(",", ", ").replace("-", " ")
            row["access"] = f"{row['connection']} · {row['power']}"
        sites.append(
            dict(
                **point(row),
                name=row["name"],
                category=group,
                kind=row["kind"],
                operator=row["operator"],
                operatorName=operators[row["operator"]],
                services=row["services"],
                access=row["access"],
                shelter="emergency shelter" in row["services"],
                link=row.get("refersTo") or row.get("responsibleOfficeId") or "",
            )
        )

    events = read("timeline.csv")
    people = []
    for p in read("people.csv"):
        key = p["id"]
        own = [e for e in events if e["personId"] == key]
        ids = [p["siteId"], *VISITS.get(key, []), *(e["siteId"] for e in own)]
        people.append(
            dict(
                id=key,
                name=p["givenName"] + " " + p["familyName"],
                role=p["role"],
                preferredLanguage=p["preferredLanguage"],
                householdId=p["householdId"],
                siteIds=list(dict.fromkeys(filter(None, ids))),
                stories=list(dict.fromkeys(e["story"] for e in own)),
            )
        )

    net = Counter()
    for job in read("livelihoods.csv"):
        net[job["householdId"]] += int(job["receipts"]) - int(job["workCosts"])
    budgets = {b["householdId"]: b for b in read("budgets.csv")}
    resources = {r["householdId"]: r for r in read("resources.csv")}
    homes = []
    for h in read("households.csv"):
        key = h["id"]
        b, r = budgets[key], resources[key]
        members = [p["name"] for p in people if p["householdId"] == key]
        income = net[key] + int(b["received"])
        closing = int(b["closingFunds"])
        homes.append(
            dict(
                **point(h),
                name=members[0],
                description=h["description"],
                income=income,
                spending=income + int(b["openingFunds"]) - closing,
                closingFunds=closing,
                assets=r["assets"],
                travel=r["travel"],
            )
        )

    districts = []
    for row in read("districts.csv"):
        counts = {
            k: int(v) for k, v in row.items() if k not in ("district", "districtCode")
        }
        districts.append(
            dict(
                row,
                **counts,
                cyclone=row["districtCode"] in profile["cycloneDistricts"],
            )
        )
    return dict(
        sites=sites,
        homes=homes,
        people=people,
        events=events,
        businesses=read("businesses.csv"),
        businessRoles=read("business-roles.csv"),
        premises=read("premises.csv"),
        staff=read("staff.csv"),
        rules=read("rules.csv"),
        scenarios=read("scenarios.csv"),
        caseSteps=read("case-steps.csv"),
        districts=districts,
        zones=profile["zones"],
        languages=profile["languages"],
        places=[
            {
                **{
                    k: p[k]
                    for k in (
                        "place_id",
                        "name",
                        "zone",
                        "district_code",
                        "commune_code",
                    )
                },
                "elevation_m": float(p["elevation_m"]),
                "basin_id": p["basin_id"],
                "mobile": p["mobile"],
                "residents": int(p["residents"]),
                "households": int(p["households"]),
                "longitude": float(p["longitude"]),
                "latitude": float(p["latitude"]),
            }
            for p in places.values()
            if p["place_id"].startswith("ST-")
        ],
    )


def export(snapshot, app_map):
    (DATA / "map.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    sites = snapshot["sites"]
    with (DATA / "services.csv").open("w", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=sites[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sites)
    features = [
        dict(
            type="Feature",
            properties=s,
            geometry=dict(type="Point", coordinates=[s["longitude"], s["latitude"]]),
        )
        for s in sites
    ]
    collection = dict(type="FeatureCollection", features=features)
    (DATA / "services.geojson").write_text(
        json.dumps(collection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # The viewer also works from file:// without fetching data over HTTP.
    translations = {}
    for name in ("resident", "site"):
        translations.update(
            json.loads((DATA / f"{name}-text.json").read_text(encoding="utf-8"))
        )
    payload = json.dumps(
        dict(snapshot, translations=translations),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    assets = ROOT / "assets"
    (assets / "country-data.js").write_text(
        "globalThis.solmaraCountry = " + payload + ";\n", encoding="utf-8"
    )
    if app_map:
        for name in ("country-data.js", "explore.css", "explore.js"):
            shutil.copyfile(assets / name, app_map / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--app-map",
        type=Path,
        help="Also copy the explorer assets into the premises map directory",
    )
    args = parser.parse_args()
    export(build({p["id"]: p for p in read("locations.csv")}), args.app_map)
