"""Join all civil registration offices with district figures for the maps."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
# Offices with a public counter. Outreach visits, the headquarters, the provincial
# offices and the embassy desk are not part of the 22.
KINDS = {"cr-office", "civil-registration-office"}


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def offices():
    """One record for each office with a public counter, with its position."""
    places = {r["place_id"]: r for r in read("administrative/solmara-gazetteer.csv")}
    coverage = {r["areaCode"]: r for r in read("country/registration-coverage.csv")}
    rows = read("country/services.csv") + read("country/registration-offices.csv")
    for r in rows:
        if r["kind"] not in KINDS:
            continue
        place = places[r["settlementId"]]
        area = coverage[place["district_code"]]
        record = {
            "id": r["id"],
            "name": r["name"],
            "settlementId": r["settlementId"],
            "settlementName": place["name"],
            "communeCode": place["commune_code"],
            "districtCode": place["district_code"],
            "districtName": place["district_name"],
            "districtBirths": int(area["estimatedBirths"]),
            "registeredWithinOneYearPercent": float(area["withinOneYearPercent"]),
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
            for record, point in offices()
        ],
    }
    (DATA / "country/registration-offices.geojson").write_text(
        json.dumps(collection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    payload = json.dumps(collection, ensure_ascii=False, separators=(",", ":"))
    (ROOT / "assets/registration-data.js").write_text(
        f"globalThis.solmaraRegistration = {payload};\n", encoding="utf-8"
    )
