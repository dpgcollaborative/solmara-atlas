"""Join the health tables into one GeoJSON file, also used by the offline web map."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/health"


def read(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def facilities():
    """One record for each facility, with its position."""
    buildings = {r["facilityId"]: r for r in read("infrastructure")}
    staff = {r["facilityId"]: r for r in read("staffing")}
    rows = read("facilities")
    names = {r["id"]: r["name"] for r in rows}
    for r in rows:
        building, team = buildings[r["id"]], staff[r["id"]]
        record = {
            **{
                key: r[key]
                for key in (
                    "id",
                    "name",
                    "level",
                    "settlementId",
                    "settlementName",
                    "communeCode",
                    "districtCode",
                    "services",
                )
            },
            "openingYear": int(r["openingYear"]),
            "refersTo": r["refersTo"],
            "refersToName": names.get(r["refersTo"], ""),
            "catchmentPopulation": int(r["catchmentPopulation"]),
            "beds": int(building["beds"]),
            "midwives": int(team["midwives"]),
            "nurses": int(team["nurses"]),
            **{
                key: building[key]
                for key in (
                    "power",
                    "reliablePower",
                    "water",
                    "runningWater",
                    "connection",
                )
            },
        }
        yield record, (float(r["longitude"]), float(r["latitude"]))


if __name__ == "__main__":
    collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": record,
                "geometry": {"type": "Point", "coordinates": point},
            }
            for record, point in facilities()
        ],
    }
    (DATA / "facilities.geojson").write_text(
        json.dumps(collection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    payload = json.dumps(collection, ensure_ascii=False, separators=(",", ":"))
    (ROOT / "assets/health-data.js").write_text(
        f"globalThis.solmaraHealth = {payload};\n", encoding="utf-8"
    )
