"""Optional place climatology and two independent Pyr service observations."""

import json
from pathlib import Path

from infrastructure_history_model import read
from partner_demo_dhis2 import encode, obj, table, uid

G2_FILES = ("climate/monthly.csv", "climate/summary.json")
P2_FILES = ("directory/sites.csv", "registers/health/timeline.csv")
PLACES = {
    "HF-012": "Pyr Village",
    "HF-004": "Carrowen Harbour",
    "HF-011": "Nor Village",
    "HC-001": "Marindi",
}


def climate(rows, place_sites):
    missing = {(site, month) for site in place_sites.values() for month in range(1, 13)}
    for r in rows:
        if r["case"] != "baseline" or r["place_id"] not in place_sites:
            continue
        site = place_sites[r["place_id"]]
        month = int(r["month"])
        if (site, month) not in missing:
            raise ValueError(f"Unexpected or repeated climate month for {site}")
        missing.remove((site, month))
        for field in ("rain_mm", "temp_c"):
            # A closed display year after all four sites opened, before the cyclone.
            yield site, f"2024{month:02d}", "XS_" + field.upper(), r[field]
    if missing:
        raise ValueError("Missing baseline climate month")


def service(history, events):
    for source, day, aspect, status, code in (
        ("E-157", "2026-02-09", "vaccine_cargo", "held_at_harbour", "XS_CARGO_HELD"),
        ("E-164", "2026-04-21", "vaccination_visit", "catch_up", "XS_CATCH_UP"),
    ):
        facts = [
            (r["site_id"], r["effective"], r["aspect"], r["value"])
            for r in history
            if r["source"] == source
        ]
        dated = [(r["siteId"], r["date"]) for r in events if r["id"] == source]
        if facts != [("HF-012", day, aspect, status)] or dated != [("HF-012", day)]:
            raise ValueError(f"Check Pyr service evidence for {source}")
        yield "HF-012", day.replace("-", ""), code, "1"


def build(data: Path) -> dict[str, bytes]:
    directory, events = (read(data / "reconciled" / name) for name in P2_FILES)
    sites = {r["site_id"]: r for r in directory}
    if (
        (sites["HF-012"]["refers_to"], sites["HF-004"]["refers_to"])
        != ("HF-004", "HF-001")
        or sites["HF-011"]["connection"] != "offline-radio"
        or "immunisation" not in sites["HF-011"]["services"].split(",")
    ):
        raise ValueError("Check island referral and offline exercise assumptions")
    places = {
        sites[s]["place_id"]: s
        for s, name in PLACES.items()
        if sites[s]["place"] == name
    }
    if len(places) != 4:
        raise ValueError(
            "Expected one site for each of four distinct climate locations"
        )
    monthly, summary = (data / "reference" / name for name in G2_FILES)
    if json.loads(summary.read_bytes())["reference"] != "1995-2014":
        raise ValueError("Changed climate reference period")
    history = read(data / "infrastructure-history/changes.csv")
    files = {"islands-guide.md": Path(__file__).with_suffix(".md").read_bytes()}
    fields, sets, checks = [], [], []
    for kind, code, label, labels, records in (
        (
            "climate",
            "XS_CLIMATE",
            "Place climate 1995-2014",
            {
                "XS_RAIN_MM": "Baseline rain mm 1995-2014",
                "XS_TEMP_C": "Baseline mean °C 1995-2014",
            },
            climate(read(monthly), places),
        ),
        (
            "service",
            "XS_ISLAND_SERVICE",
            "Pyr service observations",
            {
                "XS_CARGO_HELD": "Vaccine cargo held at harbour",
                "XS_CATCH_UP": "Catch-up vaccination visit",
            },
            service(history, events),
        ),
    ):
        baseline = kind == "climate"
        fields.extend(
            dict(
                obj(field, "Solmara " + name),
                domainType="AGGREGATE",
                valueType="NUMBER" if baseline else "INTEGER_ZERO_OR_POSITIVE",
                aggregationType="AVERAGE" if baseline else "LAST_IN_PERIOD",
                zeroIsSignificant=True,
            )
            for field, name in labels.items()
        )
        rows = sorted(records)
        sets.append(
            dict(
                obj(code, "Solmara " + label),
                periodType="Monthly" if baseline else "Daily",
                organisationUnits=[
                    {"id": uid(site)} for site in sorted({r[0] for r in rows})
                ],
                dataSetElements=[
                    {"dataElement": {"id": uid(field)}} for field in labels
                ],
            )
        )
        name = f"islands-{kind}.json"
        values = []
        for site, period, field, value in rows:
            values.append(
                dict(
                    orgUnit=uid(site),
                    period=period,
                    dataElement=uid(field),
                    value=value,
                )
            )
            checks.append(
                (name, site, field, uid(code), uid(site), period, uid(field), value)
            )
        files[name] = encode(dict(dataSet=uid(code), dataValues=values))
    files["islands-metadata.json"] = encode(dict(dataElements=fields, dataSets=sets))
    files["islands-readback.csv"] = table(
        "file site_id code dataSet orgUnit period dataElement value", checks
    )
    return files
