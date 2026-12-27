"""Build DHIS2 aggregate metadata and value sets from the verified Atlas files."""

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from infrastructure_history_model import read, restore, visible

P2_FILES = (
    "population/area_services.csv",
    "population/places.csv",
    "directory/sites.csv",
    "directory/combined.csv",
)
ELEMENTS = {
    "BEDS": "Installed beds",
    "NURSES": "Nurses in directory",
    "MIDWIVES": "Midwives in directory",
    "SLOTS": "Desk slots per staffed day",
    "ROOMS": "Equipped classrooms",
    "PRIMARY": "Primary seats per shift",
    "LOWER": "Lower secondary seats per shift",
    "OPEN": "Clinic open",
    "CHANNEL": "Reporting channel available",
    "WEEKLY": "Weekly return received",
    "ON_TIME": "February return on time",
    "LATE": "February return late",
    "OUTSTANDING": "February return outstanding",
}


def uid(code):
    return "S" + sha256(("Solmara/" + code).encode()).hexdigest()[:10]


def obj(code, name):
    return dict(id=uid(code), code=code, name=name, shortName=name)


def table(headers, rows):
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers.split())
    writer.writerows(rows)
    return stream.getvalue().encode()


def encode(body):
    return (json.dumps(body, ensure_ascii=False, indent=2) + "\n").encode()


def hierarchy(areas, places, facilities, schools):
    communes = {p["place_id"]: p["commune_code"] for p in places}
    rows = [(a["code"], a["name"], a["parent"], a["level"], "", "") for a in areas]
    for r in facilities + schools:
        parent = communes[r["place_id"]]
        if parent != r.get("commune_code", parent):
            raise ValueError(f"Commune mismatch for {r['site_id']}")
        rows.append(
            (
                r["site_id"],
                r["name"],
                parent,
                r["kind"],
                r["position"],
                r.get("opening_year", ""),
            )
        )
    units, cross = [], []
    for code, name, parent, kind, position, year in rows:
        unit = obj(code, name)
        # One technical floor for the whole demo, unrelated to historical opening years.
        unit["openingDate"] = "2015-01-01"
        if parent:
            unit["parent"] = {"id": uid(parent)}
        units.append(unit)
        cross.append((code, unit["id"], name, parent, kind, position, year))
    return units, table("code uid name parent kind position opening_year", cross)


def payload(dataset, cells):
    seen = set()
    values = []
    for site, period, element, value in cells:
        key = site, period, element
        if key in seen:
            raise ValueError(f"duplicate DHIS2 cell {key}")
        seen.add(key)
        if int(value) < 0:
            raise ValueError(f"negative DHIS2 count {key}")
        values.append(
            dict(
                orgUnit=uid(site),
                period=period,
                dataElement=uid("XS_" + element),
                value=str(value),
            )
        )
    return {"dataSet": uid("XS_" + dataset), "dataValues": values}


def health(facilities, changes):
    for site in facilities:
        for field in ("beds", "nurses", "midwives"):
            yield site["site_id"], "20260101", field.upper(), site[field]
    for change in changes:
        if change["site"] not in ("HF-002", "HC-001"):
            continue
        if change["aspect"] == "appointment_slots":
            element = "SLOTS"
        elif change["aspect"] == "beds" and change["basis"] != "snapshot":
            element = "BEDS"
        else:
            continue
        yield change["site"], change["start"].replace("-", ""), element, change["value"]


def education(records):
    for r in records:
        for field, element in (
            ("primary_seats", "PRIMARY"),
            ("lower_secondary_seats", "LOWER"),
            ("classrooms", "ROOMS"),
        ):
            yield r["site_id"], r["as_of"].replace("-", ""), element, r[field]


def cyclone(changes, known):
    flags = {
        "clinic_service": ("OPEN", {"open": 1, "closed": 0}),
        "reporting_channel": ("CHANNEL", {"available": 1, "unavailable": 0}),
        "weekly_return": ("WEEKLY", {"received": 1, "outstanding": 0}),
    }
    for change in visible(changes, "2025-02-14", known):
        if change["case"] == "cyclone" and change["aspect"] in flags:
            element, codes = flags[change["aspect"]]
            yield change["site"], "20250214", element, codes[change["value"]]


def monthly(returns):
    outcomes = ("on_time", "late", "outstanding")
    for r in returns:
        if r["recorded"] == "2025-03-31":
            if r["monthly_return"] not in outcomes:
                raise ValueError("Unexpected February return status")
            for outcome in outcomes:
                yield (
                    r["site_id"],
                    "202502",
                    outcome.upper(),
                    int(r["monthly_return"] == outcome),
                )


def build(data: Path) -> dict[str, bytes]:
    areas, places, sites, combined = (
        read(data / "reconciled" / name) for name in P2_FILES
    )
    facilities = [
        s
        for s in sites
        if s["service"] in {"hospitals", "healthCentres", "nursingStations"}
    ]
    schools = [s for s in combined if s["site_id"] in {"SC-001", "SC-005"}]
    units, cross = hierarchy(areas, places, facilities, schools)
    history = data / "infrastructure-history"
    changes = [restore(r) for r in read(history / "changes.csv")]
    files = {
        "crosswalk.csv": cross,
        "README.md": Path(__file__).with_suffix(".md").read_bytes(),
    }
    elements = [
        dict(
            obj("XS_" + code, "Solmara " + name),
            domainType="AGGREGATE",
            valueType="INTEGER_ZERO_OR_POSITIVE",
            aggregationType="LAST_IN_PERIOD",
            zeroIsSignificant=True,
        )
        for code, name in ELEMENTS.items()
    ]
    sets = {}
    checks = []
    for filename, dataset, name, rows in (
        ("health", "HEALTH", "Health capacity", health(facilities, changes)),
        (
            "education",
            "EDUCATION",
            "School capacity",
            education(read(history / "school_capacity.csv")),
        ),
        (
            "cyclone-first",
            "CYCLONE",
            "Clinic reporting check",
            cyclone(changes, "2025-02-14"),
        ),
        (
            "cyclone-corrected",
            "CYCLONE",
            "Clinic reporting check",
            cyclone(changes, "2025-02-16"),
        ),
        (
            "cyclone-monthly",
            "MONTHLY",
            "February returns",
            monthly(read(history / "cyclone_returns.csv")),
        ),
    ):
        cells = sorted(rows)
        report = payload(dataset, cells)
        sites = sorted({site for site, _, _, _ in cells})
        fields = sorted({element for _, _, element, _ in cells})
        ds = dict(
            obj("XS_" + dataset, "Solmara " + name),
            periodType="Monthly" if dataset == "MONTHLY" else "Daily",
            organisationUnits=[{"id": uid(site)} for site in sites],
            dataSetElements=[
                {"dataElement": {"id": uid("XS_" + field)}} for field in fields
            ],
        )
        if sets.setdefault(dataset, ds) != ds:
            raise ValueError("Conflicting data set definitions")
        filename += ".json"
        files[filename] = encode(report)
        for (site, _, field, _), v in zip(cells, report["dataValues"], strict=True):
            checks.append(
                (
                    filename,
                    site,
                    "XS_" + field,
                    report["dataSet"],
                    v["orgUnit"],
                    v["period"],
                    v["dataElement"],
                    v["value"],
                )
            )
    metadata = dict(
        organisationUnits=units, dataElements=elements, dataSets=list(sets.values())
    )
    identifiers = [o["id"] for group in metadata.values() for o in group]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("duplicate DHIS2 metadata UID")
    files["metadata.json"] = encode(metadata)
    files["readback.csv"] = table(
        "file site_id code dataSet orgUnit period dataElement value", checks
    )
    return files
