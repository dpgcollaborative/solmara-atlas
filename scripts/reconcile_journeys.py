"""J2. Keep J1's known entrances and use the health register for stop-only destinations."""

import argparse
from contextlib import closing
from itertools import zip_longest
import json
import math
from pathlib import Path
import shutil

import mobility_n_data as m2
from population_households import open_db, read_csv, write_csv, write_json
from reconcile_population import check_source
from service_journey import load
from service_journey_build import compact, destinations, PARENT as M2
from place_setting import UTM

J1 = "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9"
HERE = Path(__file__).resolve().parent
GUIDE = "SERVICE-JOURNEYS-RECONCILED.md"


def check_weights(current, original):
    count = people = homes = 0
    for a, b in zip_longest(current, original):
        if a != b:
            raise ValueError("P2 entrance weight or key changed")
        count += 1
        people += a[3]
        homes += a[4]
    if (count, people, homes) != (251817, 1318200, 313233):
        raise ValueError("Unexpected national weights")
    return dict(occupied_doors=count, residents=people, households=homes)


def weights(data, folder):
    mobility = data / "mobility-national"
    check_source(mobility, M2, ["doors.csv"])
    original = (
        (
            r["place_id"],
            r["door_id"],
            r["building_id"],
            int(r["residents"]),
            int(r["households"]),
        )
        for r in read_csv(mobility / "doors.csv")
        if int(r["residents"])
    )
    with closing(open_db(folder / "population/people.sqlite")) as db:
        if db.execute("SELECT edition,manifest_sha256 FROM scenario").fetchall() != [
            ("2026.8-P2", m2.PARENT)
        ]:
            raise ValueError("Expected P2 population on G2")
        current = db.execute(
            "SELECT place_id,door_id,building_id,residents,households FROM doors ORDER BY place_id,door_id"
        )
        return check_weights(current, original)


def register(directory, old, parent):
    centres = [
        r for r in read_csv(directory / "sites.csv") if r["service"] == "healthCentres"
    ]
    bridge = {
        r["site_id"]: r
        for r in read_csv(directory / "i1_crosswalk.csv")
        if r["service"] == "healthCentres"
    }
    former = {s["site_id"]: s for s in old if s["category"] == "health"}
    if (
        len(centres) != 102
        or len(bridge) != 102
        or set(bridge) != {r["site_id"] for r in centres}
    ):
        raise ValueError("Expected all 102 health centres")
    points = []
    sites = [s for s in old if s["category"] != "health" or s["source"] == "authored"]
    models = {}
    for r in centres:
        key, pid = r["site_id"], r["place_id"]
        link = bridge[key]
        before = former.pop(link["i1_site_id"])
        if (link["place_id"], link["i1_place_id"], link["name"]) != (
            pid,
            before["place_id"],
            r["name"],
        ):
            raise ValueError(f"Mismatched health centre replacement {key}")
        point = [float(r["longitude"]), float(r["latitude"])]
        points.append(
            dict(
                type="Feature",
                geometry=dict(type="Point", coordinates=point),
                properties={
                    k: r[k]
                    for k in (
                        "site_id",
                        "name",
                        "place_id",
                        "position",
                        "door_id",
                        "stop_id",
                        "offset_m",
                    )
                },
            )
        )
        if before["source"] == "authored":
            if (
                before["site_id"],
                before["name"],
                before["place_id"],
                before["door_id"],
                before["building_id"],
            ) != (key, r["name"], pid, r["door_id"], r["host_building_id"]):
                raise ValueError(f"Changed named entrance {key}")
            continue
        if (
            before["source"] != "I1"
            or r["door_id"]
            or r["position"] != "centre"
            or r["stop_id"] != pid
        ):
            raise ValueError(f"Unexpected stop or door for {key}")
        if pid not in models:
            local = m2.load(parent, pid)
            node = local["stop"]
            models[pid] = node, local["nodes"][node][:2]
        node, xy = models[pid]
        if math.dist(UTM(float(r["stop_lon"]), float(r["stop_lat"])), xy) > 0.05:
            raise ValueError(f"M2 stop differs from register at {key}")
        sites.append(
            dict(
                id="health:" + key,
                site_id=key,
                category="health",
                name=r["name"],
                place_id=pid,
                source="register",
                position="centre",
                stop_id=pid,
                kind=r["kind"],
                operator=r["operator"],
                node=node,
                xy=xy,
                register_point=point,
                services=r["services"].replace(",", ", "),
                door_id="",
                building_id="",
                address_id="",
                label="",
                access="",
                days="",
                opens="",
                closes="",
                special_hours="",
                note=f"Health register. Point {float(r['offset_m']):,.0f} m from the stop in a straight line. Final walk and hours unknown.",
            )
        )
    if former or len(sites) != 1297 or len({s["site_id"] for s in sites}) != len(sites):
        raise ValueError("Incomplete J2 inventory")
    return sites, dict(type="FeatureCollection", features=points)


def amend(text, pairs):
    """Only apply the small companion changes to the exact sealed J1 viewer."""
    for src, dest in pairs:
        if text.count(src) != 1:
            raise ValueError("Unexpected J1 viewer near " + src)
        text = text.replace(src, dest)
    return text


def viewer(parent, out):
    html = amend(
        (parent / "index.html").read_text(),
        [
            ("Solmara · Service journeys", "Solmara · Service journeys J2"),
            ("<span>Service journeys</span>", "<span>Service journeys · J2</span>"),
            (
                '<option value="island">',
                '<option value="register">Copper Gate · stop only</option>\n        <option value="island">',
            ),
        ],
    )
    (out / "index.html").write_text(html)
    view = amend(
        (parent / "view.js").read_text(),
        [
            (
                "const examples = {",
                'const examples = {\n  register: ["ST-0516", "D-0516-10584", "HF-080", "walk"],',
            ),
            (
                "  const filter = extra",
                """  $("source").options[1].text = cat === "health" ? "Register stops" : "Scenarios";
  const filter = extra""",
            ),
            ('"Service journeys · J1"', '"Service journeys · J2"'),
            (
                "Scenarios add possible I1 hosts, settlement proxies and temporary H3 shelters.",
                "Register stops add 95 health centres without verified doors or hours. Other scenarios add I1 cash hosts, market stops and H3 temporary shelters.",
            ),
            (
                "Results exclude temporary and proposed sites.",
                "Results exclude temporary sites, proposals and register stops.",
            ),
            ("SERVICE-JOURNEYS.md", GUIDE),
            (
                '"Who can reach the entrance?",',
                '"Who can reach the entrance?",\n    healthComparison() +',
            ),
            (
                '"Last mile missing. The map ends at a settlement stop."',
                'back ? "First leg missing. The map starts at a settlement stop." : "Last mile missing. The map ends at a settlement stop."',
            ),
        ],
    )
    (out / "view.js").write_text(
        view + "\n" + (HERE / "reconcile_journeys_view.js").read_text()
    )
    guide = (
        (HERE.parent / GUIDE).read_text().replace("](data/reconciled/journeys/", "](")
    )
    (out / GUIDE).write_text(guide)


def build(data, folder):
    parent = data / "service-journeys"
    out = folder / "journeys"
    if out.exists():
        raise FileExistsError(out)
    if m2.digest(parent / "SHA256SUMS") != J1:
        raise ValueError("Expected sealed J1")
    study = load(parent)
    directory = folder / "directory"
    meta = json.loads((directory / "summary.json").read_text())
    if meta["g2_manifest"] != m2.PARENT or study["mobility"] != M2:
        raise ValueError("Mismatched geography or local paths")
    stats = weights(data, folder)
    sites, points = register(directory, study["sites"], parent)
    health = [
        r
        for r in read_csv(directory / "access/national.csv")
        if r["service"] == "healthCentres"
    ]
    if {(r["case"], r["season"]) for r in health} != {
        (c, s) for c in ("official", "plus15") for s in ("dry", "rainy")
    } or len(health) != 4:
        raise ValueError("Missing health comparison")
    out.mkdir()
    write_json(out / "health_register.geojson", points)
    write_csv(out / "health_access.csv", health)
    # Named entrance counts depend on doors and weights, never on age. Keep the exact J1 comparisons.
    for file in (
        "cost.js",
        "rules.js",
        "graph.js",
        "map.js",
        "view.css",
        "national.csv",
        "local.csv",
        "places.csv.gz",
        "reach.js",
    ):
        shutil.copyfile(parent / file, out / file)
    shutil.copytree(parent / "places", out / "places")
    study.update(
        edition="2026.8-J2",
        sites=sites,
        health=health,
        population="2026.8-P2",
        inventory=m2.digest(directory / "sites.csv"),
        j1_manifest=J1,
    )
    (out / "journeys.js").write_text("const study=" + compact(study) + ";\n")
    destinations(study, out)
    viewer(parent, out)
    stats.update(
        edition=study["edition"],
        j1_manifest=J1,
        g2_manifest=m2.PARENT,
        m2_manifest=M2,
        directory_sha256=study["inventory"],
        population=study["population"],
        destinations=len(sites),
        register_stops=95,
        health_centres=102,
        named_comparisons=1344,
    )
    write_json(out / "summary.json", stats)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    print(build(**vars(parser.parse_args())))
