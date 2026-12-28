"""Build a standalone fictional service history from the unmodified G2 and P2 editions."""

import argparse
from collections import Counter
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path

import infrastructure_history_assets as assets
import infrastructure_history_counter as counter
import infrastructure_history_cyclone as cyclone
import infrastructure_history_harbour as harbour
import infrastructure_history_marindi as marindi
import infrastructure_history_market as market
import infrastructure_history_months as months
import infrastructure_history_network as network
import infrastructure_history_offerings as offerings
import infrastructure_history_pyr as pyr
import infrastructure_history_model as model
from infrastructure_history_query import MAP_MANIFEST, check_maps, map_hashes, verify

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
CASES = {"pyr": pyr, "marindi": marindi, "cyclone": cyclone}
START = "2015-01-01"
VERSION = "2026.8 Infrastructure history 1"


def site_reference(s):
    """Use today's labels as lookup keys. An illustrative point is not an entrance."""
    fields = (
        "site_id",
        "name",
        "kind",
        "place_id",
        "place",
        "district_code",
        "operator",
        "door_id",
        "address_id",
        "shelter_address_id",
        "stop_id",
    )
    row = {field: s[field] for field in fields}
    entrance = s["position"] == "entrance"
    return dict(
        **row,
        as_of=model.DAY,
        position="entrance" if entrance else "register point",
        longitude=(s.get("door_lon") or s["longitude"]) if entrance else s["longitude"],
        latitude=(s.get("door_lat") or s["latitude"]) if entrance else s["latitude"],
    )


def collect(data):
    sites, sources = model.inputs(data)
    root = data / "reconciled"
    premises = network.premises(data / "reference", sites)
    entrances = {(p["site_id"], p["entrance"]): p["door_id"] for p in premises}
    records = [
        row for part in (assets, harbour, market) for row in part.build(sites, sources)
    ]
    for name, case in CASES.items():
        records.extend(dict(row, case=name) for row in case.build(sites, sources))
    model.validate(records, sites, sources)
    records.sort(key=lambda r: (r["start"], r["recorded"], r["key"]))
    for r in records:
        day = r["start"]
        if not (
            START <= day <= months.REVIEW and START <= r["recorded"] <= months.REVIEW
        ):
            raise ValueError(f"{r['key']} outside the demonstration window")
        r["phase"] = (
            "history"
            if day < model.DAY
            else "opening"
            if day == model.DAY
            else "scenario"
        )
        if r["source"] and sources[r["source"]]["phase"] != r["phase"]:
            raise ValueError(f"{r['key']} in the wrong historical period")
        # A site reference alone never identifies the entrance used. The hall is explicit.
        r["access_point"] = "shelter" if r["aspect"] == "shelter_hall" else ""
        if r["aspect"] in ("east_approach", "south_entrance"):
            r["access_point"] = "atm" if r["site"] == "AT-002" else "main"
        r["door_id"] = (
            entrances[(r["site"], r["access_point"])] if r["access_point"] else ""
        )
    chosen = sorted({r["site"] for r in records if r["site"]})
    used = sorted({r["source"] for r in records if r["source"]})
    tables = {
        "premises": premises,
        "buildings": network.buildings(premises, sites),
        "sites": [site_reference(sites[site]) for site in chosen],
        "case_offerings": offerings.build(root, sites, chosen),
        "sources": [
            dict(
                source=key,
                p2_file=sources[key]["origin"],
                date=sources[key]["date"],
                phase=sources[key]["phase"],
                site_id=sources[key]["site_id"],
            )
            for key in used
        ],
        "changes": [model.export(r) for r in records],
        "opening_state": [
            model.export(r) for r in model.visible(records, model.DAY, model.DAY)
        ],
        "months": months.build(records),
        "intervals": [
            model.export(r)
            for r in model.intervals(records, months.REVIEW, months.REVIEW)
        ],
    }
    for case in (*CASES.values(), assets):
        tables.update(case.tables(sites, sources))
    tables["facilities"], tables["opening_years"] = network.inventory(root, sites)
    # The uninterrupted civil example has a month and an allowance, not a diary of who attended.
    queue = [
        r
        for r in model.read(root / "population/registration/queue.csv")
        if (r["scenario"], r["month"], r["ferry_id"]) == ("quarterly", "2", "FR-02")
    ]
    assigned = [
        r["offered_slots"] for r in tables["pyr_visits"] if r["site_id"] == "PS-008"
    ]
    if (
        len(queue) != 1
        or queue[0]["held_visits"] != "1"
        or assigned != [queue[0]["slots"]]
    ):
        raise ValueError("Check February civil intake against the P2 quarterly circuit")
    # This alternative must not enter the record, monthly series or any dated query.
    tables["counter_exercise"] = counter.build(root, sites)
    return tables


def tabulate(rows):
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if row.keys() != rows[0].keys() or any(v is None for v in row.values()):
            raise ValueError("Inconsistent CSV fields")
        writer.writerow(row)
    return out.getvalue().encode()


def render(tables, districts):
    payload = {
        "districts": districts,
        "changes": tables["changes"],
        "sites": {s["site_id"]: s for s in tables["sites"]},
        "offerings": tables["case_offerings"],
        "counter": tables["counter_exercise"],
        "facilities": [dict(s, xy=network.point(s)) for s in tables["facilities"]],
        "buildings": [dict(s, xy=network.point(s)) for s in tables["buildings"]],
        "first": START,
        "last": months.REVIEW,
        "opening": model.DAY,
        "versions": VERSION,
        "downloads": {
            f"{name}.csv": tabulate(rows).decode("utf-8")
            for name, rows in tables.items()
            if name != "counter_exercise"
        },
    }
    template = (HERE / "infrastructure_history.html").read_text(encoding="utf-8")
    code = "\n".join(
        (HERE / name).read_text(encoding="utf-8")
        for name in ("infrastructure_history_dates.js", "infrastructure_history.js")
    )
    packed = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    return template.replace("@@SCRIPT@@", code).replace("@@DATA@@", packed).encode()


def files():
    tables = collect(DATA)
    meta = {
        "edition": VERSION,
        "fictional": True,
        "local_time": "UTC+05:00",
        "opening": model.DAY,
        "from": START,
        "through": months.REVIEW,
        "inputs": {
            "G2": model.G2,
            "P2": model.P2,
            "P2_files": model.sealed(DATA),
            "G2_files": {
                network.ADDRESSES: model.sha(DATA / "reference" / network.ADDRESSES)
            },
        },
        "rows": {k + ".csv": len(v) for k, v in tables.items()},
        "alternatives": ["counter_exercise.csv"],
        "basis": dict(Counter(r["basis"] for r in tables["changes"])),
        "notes": [
            "Opening years of facilities still listed on 1 January 2026 omit past closures.",
            "Named cases are illustrative. Dates of recording are exercise choices.",
            "Use site_id to join the P2 directory. Location and name are current labels.",
            "The 2026 scenarios are optional. Missing observations do not imply closure.",
            "The separate counter exercise cancels the visit held in the main example. Never pool these alternatives.",
        ],
    }
    results = {name + ".csv": tabulate(rows) for name, rows in tables.items()}
    for name in ("LICENSE", "Azgaar-MIT.txt"):
        results[name] = (DATA / "reconciled" / name).read_bytes()
    for original, name in (
        ("infrastructure_history_model.py", "infrastructure_history_model.py"),
        ("infrastructure_history_query.py", "query.py"),
    ):
        results[name] = (HERE / original).read_bytes()
    results["index.html"] = render(tables, network.districts(DATA / "reconciled"))
    results["history.json"] = (
        json.dumps(meta, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode()
    guide = (HERE.parent / "INFRASTRUCTURE-HISTORY.md").read_text(encoding="utf-8")
    results["INFRASTRUCTURE-HISTORY.md"] = guide.replace(
        "](data/infrastructure-history/", "]("
    ).encode()
    results["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(content).hexdigest()}  {name}\n"
        for name, content in sorted(results.items())
    ).encode()
    return results


def install(folder):
    result = files()
    folder.mkdir(exist_ok=False)
    for name, content in result.items():
        with (folder / name).open("xb") as f:
            f.write(content)


def seal_maps(folder):
    verify(folder)
    content = map_hashes(folder)
    with (folder / MAP_MANIFEST).open("x", encoding="utf-8", newline="") as output:
        output.write(content)


def check(folder):
    result = files()
    for name, expected in result.items():
        path = folder / name
        if not path.is_file() or path.read_bytes() != expected:
            raise ValueError(f"Different or absent file {name}")
    check_maps(folder)
    extra = sorted(
        p.name
        for p in folder.iterdir()
        if p.name not in result and p.name not in (".DS_Store", "gis", MAP_MANIFEST)
    )
    if extra:
        raise ValueError(f"Unexpected files {extra}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = {"build": install, "check": check, "seal-maps": seal_maps}
    cli.add_argument("command", choices=actions)
    cli.add_argument(
        "folder", type=Path, help="Fresh folder for build, existing package for check"
    )
    args = cli.parse_args()
    try:
        actions[args.command](args.folder)
    except (OSError, ValueError) as error:
        cli.error(str(error))
    print(f"{args.command} OK  {args.folder}")
