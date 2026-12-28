"""Build a standalone J1 study from immutable G2 / M2 plus an I1 inventory."""

import argparse
import csv
import json
import shutil
from pathlib import Path
from pyproj import Transformer
import mobility_n_data as m2
from reference_release import resolve
from service_journey_sites import sites
import service_journey_regional as regional

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MOBILITY = ROOT / "data/mobility-national"
PARENT = "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43"


def compact(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def inventory(reference, path):
    authored = {s["site_id"]: s for s in sites(reference)}
    missing = set(authored) - {"SC-006"}
    rows = list(authored.values())
    for s in rows:
        s["position"] = "entrance"
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            category = {"healthCentres": "health", "markets": "market"}.get(
                r["service"]
            )
            if r["cash_out"] == "1":
                category = "payment"
            if not category:
                continue
            k = r["site_id"]
            if r["source"] == "authored":
                s = authored[k]
                if k not in missing or (s["place_id"], s["door_id"], s["category"]) != (
                    r["place_id"],
                    r["door_id"],
                    category,
                ):
                    raise ValueError("I1 / A4 mismatch at " + k)
                missing.remove(k)
            else:
                if r["source"] != "scenario" or bool(r["door_id"]) != (
                    category == "payment"
                ):
                    raise ValueError("Unexpected I1 position " + k)
                s = {
                    j: r[j]
                    for j in (
                        "site_id",
                        "place_id",
                        "kind",
                        "name",
                        "services",
                        "door_id",
                        "label",
                        "position",
                        "unit_id",
                        "access",
                        "requires",
                    )
                }
                s.update(
                    id=category + ":" + k,
                    category=category,
                    source="I1",
                    address_id="",
                    building_id=r["host_building_id"],
                    note="Proposed cash-out host. Check staffing, compatibility and cash."
                    if s["door_id"]
                    else "Proposed location. The final approach beyond the settlement stop is unknown.",
                )
                rows.append(s)
            for field in ("days", "opens", "closes", "special_hours"):
                s[field] = r[field]
    if missing or len(rows) != len({r["site_id"] for r in rows}):
        raise ValueError("Missing or duplicate offers")
    return rows


def prepare(path, out):
    reference = resolve()
    if m2.digest(MOBILITY / "SHA256SUMS") != PARENT:
        raise ValueError("Wrong M2 release")
    m2.verify(MOBILITY)
    if m2.digest(reference / "SHA256SUMS") != m2.PARENT:
        raise ValueError("Wrong G2 release")
    out.mkdir(parents=True)
    destinations = inventory(reference, path)
    network = regional.build(reference)
    places = m2.catalogue(MOBILITY)
    shutil.copytree(MOBILITY / "places", out / "places")
    for f in ("rules.js", "cost.js"):
        shutil.copyfile(MOBILITY / f, out / f)
    (out / "inventory.csv").write_bytes(path.read_bytes())
    to_xy = Transformer.from_crs(4326, 32744, always_xy=True).transform
    islands = json.loads((MOBILITY / "terrain/islands.geojson").read_text())
    land = [
        [list(to_xy(*p)) for p in f["geometry"]["coordinates"][0]]
        for f in islands["features"]
    ]
    from service_journey_shelter import shelters

    destinations.extend(shelters(reference, MOBILITY))
    for k in sorted({s["place_id"] for s in destinations}):
        d = m2.load(out, k)
        doors = {r[1]: r for r in d["doors"]}
        for s in destinations:
            if s["place_id"] != k:
                continue
            if s["door_id"]:
                door = doors[s["door_id"]]
                if door[5] != s["building_id"]:
                    raise ValueError("M2 building mismatch " + s["id"])
                s["node"] = door[0]
            s.setdefault("node", d["stop"])
            s["xy"] = d["nodes"][s["node"]][:2]
    data = dict(
        edition="2026.8-J1",
        parent=m2.PARENT,
        mobility=PARENT,
        inventory=m2.digest(path),
        places=list(places.values()),
        network=network,
        land=land,
        sites=destinations,
    )
    (out / "journeys.js").write_text("const study=" + compact(data) + ";\n")
    return data


def calculate(data, out):
    from service_journey_counts import build

    build(MOBILITY, data["network"], data["sites"], out)
    with (out / "national.csv").open() as f:
        summaries = list(csv.DictReader(f))
    (out / "reach.js").write_text("const reach=" + compact(summaries) + ";\n")
    destinations(data, out)


def destinations(data, out):
    inv = data["sites"]
    keys = "site_id category name place_id source position door_id building_id node days opens closes special_hours access note".split()
    with (out / "destinations.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(inv)
    inv_geo = []
    inverse = Transformer.from_crs(32744, 4326, always_xy=True).transform
    for s in inv:
        point = s.get("approach", [s["xy"]])[-1]
        inv_geo.append(
            dict(
                type="Feature",
                geometry=dict(type="Point", coordinates=inverse(*point)),
                properties={k: s.get(k, "") for k in keys},
            )
        )
    (out / "destinations.geojson").write_text(
        compact(dict(type="FeatureCollection", features=inv_geo)) + "\n"
    )


def web(out):
    if (out / "SHA256SUMS").exists():
        raise ValueError("Already sealed")
    for suffix, dest in [
        ("index.html", "index.html"),
        ("view.js", "view.js"),
        ("map.js", "map.js"),
        ("view.css", "view.css"),
    ]:
        shutil.copyfile(HERE / ("service_journey_" + suffix), out / dest)
    src = (MOBILITY / "view.js").read_text()
    (out / "graph.js").write_text(src[: src.index("const clean =")])


def seal(out):
    web(out)
    target = out / "simulation"
    target.mkdir()
    for module in ("data", "n_data", "profiles", "route", "query"):
        src = MOBILITY / "simulation" / f"mobility_{module}.py"
        shutil.copyfile(src, target / src.name)
    for name in ("service_journey.py", "service_journey_regional.py"):
        shutil.copyfile(HERE / name, target / name)
    doc = "SERVICE-JOURNEYS.md"
    (out / doc).write_text(
        (ROOT / doc).read_text().replace("](data/service-journeys/", "](")
    )
    with (out / "SHA256SUMS").open("x") as f:
        for p in sorted(out.rglob("*")):
            if p.is_file() and not p.name.startswith(".") and p.name != "SHA256SUMS":
                f.write(f"{m2.digest(p)}  {p.relative_to(out)}\n")
    from service_journey import load

    load(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--inventory",
        type=Path,
        required=True,
        help="I1 sites.csv or packaged inventory.csv",
    )
    args = parser.parse_args()
    data = prepare(args.inventory, args.out)
    calculate(data, args.out)
    seal(args.out)
