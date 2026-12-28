"""Run the sealed water study on the 2026.8 corridors before field publication."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

import numpy as np
from shapely import from_wkb


SOLVER = Path(__file__).with_name("water_supply.py").resolve()
EDITION = "2026.8"


def check_stage(db):
    """The staged copy still carries the old study tables and release record."""
    release = db.execute(
        "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
    ).fetchone()
    roads = db.execute("""SELECT count(*),sum(name='Market Square' AND kind='street'),
        sum(name='MK-001' AND kind='approach' AND class='trail'),
        sum(name='AT-002' AND kind='approach' AND class='trail') FROM net_edges""").fetchone()
    if (
        not release
        or tuple(release) != ("2026.7", "2026.6")
        or tuple(roads) != (1280, 9, 1, 1)
    ):
        raise ValueError(
            "Expected staged 2026.7 parent with the 2026.8 Market Square graph"
        )


# Keep the original route checks and demand design intact. At Marindi the
# pressure network now starts at the perimeter junction. Only its sensitivity
# case changes the vertical datum from the registered settlement elevation.
def national(data, solver):
    """Trace each seat's directed tree, keeping parallel systems separate."""
    db = sqlite3.connect((data / "national.gpkg").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        check_stage(db)
        previous_ids = {
            (s, k): v
            for s, k, v in db.execute(
                "SELECT source_id,link_id,pipe_id FROM water_pipes"
            )
        }
        next_id = max(int(v[1:]) for v in previous_ids.values()) + 1
        places = {
            r["id"]: dict(r, route=[])
            for r in db.execute(
                """SELECT a.id,a.water_source AS source,a.residents,a.supply,a.water_m,
                          p.elevation_m AS z,s.node_id AS node,a.crest_m,a.trough_m,
                          CASE WHEN a.id='ST-0516' THEN s.geom ELSE a.geom END AS geom
                   FROM availability a JOIN places p ON a.id=p.place_id
                   JOIN net_stops s ON a.id=s.id WHERE a.water='piped' ORDER BY a.id"""
            )
        }
        pipes = {}
        dem, ground = solver.grid_data("elevation_100m.tif")
        solver.nearby_highs(places, dem, ground)
        coords = np.array([from_wkb(p["geom"][8:]).coords[0] for p in places.values()])
        for place, height in zip(
            places.values(), solver.interpolate(coords, dem, ground), strict=True
        ):
            place["terrain_m"] = round(float(height), 6)
        for r in db.execute(
            """SELECT r.place_id,r.link_id,r.from_node,r.to_node,r.seq,u.length_m,u.geom,
                      e.from_node AS start,e.to_node AS finish
               FROM utility_routes r JOIN utility_links u ON r.link_id=u.id
               JOIN net_edges e ON u.edge_id=e.id
               WHERE r.utility='water' AND u.water=1 ORDER BY r.place_id,r.seq"""
        ):
            p = places[r["place_id"]]
            key = (p["source"], r["link_id"])
            a, b = r["from_node"], r["to_node"]
            previous = (
                p["route"][-1]["b"] if p["route"] else places[p["source"]]["node"]
            )
            if (
                r["seq"] != len(p["route"]) + 1
                or previous != a
                or {a, b} != {r["start"], r["finish"]}
            ):
                raise ValueError(f"Broken water route to {p['id']}")
            if key not in pipes:
                xy, fraction, heights = solver.profile(
                    r["geom"], a == r["start"], dem, ground
                )
                identifier = previous_ids.get(key)
                if identifier is None:
                    identifier = f"M{next_id:03}"
                    next_id += 1
                pipes[key] = dict(
                    id=identifier,
                    a=a,
                    b=b,
                    source=p["source"],
                    link=r["link_id"],
                    length=r["length_m"],
                    residents=0,
                    xy=xy,
                    fraction=fraction,
                    z=heights,
                )
            pipe = pipes[key]
            if pipe["a"] != a:
                raise ValueError(f"Reversed branch in {key}")
            pipe["residents"] += p["residents"]
            p["route"].append(pipe)
    finally:
        db.close()

    systems = defaultdict(list)
    for p in places.values():
        seat = places[p["source"]]
        end = p["route"][-1]["b"] if p["route"] else seat["node"]
        length = sum(pipe["length"] for pipe in p["route"])
        z = [p["z"], seat["z"]]
        for pipe in p["route"]:
            z.extend((min(pipe["z"]), max(pipe["z"])))
        if (
            end != p["node"]
            or abs(length - p["water_m"]) > 0.051
            or abs(max(z) - seat["z"] - p["crest_m"]) > 0.051
            or abs(min(z) - seat["z"] - p["trough_m"]) > 0.051
        ):
            raise ValueError(
                f"Route or terrain disagrees with availability for {p['id']}"
            )
        systems[seat["id"]].append(p)
    for pipe in pipes.values():
        flow = solver.demand(pipe["residents"]) * max(solver.PATTERN)
        pipe["initial_mm"] = solver.diameter(flow)
        pipe["revised_mm"] = solver.diameter(flow, revised=True)
    return places, pipes, systems


def records(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def lineage(package, market, folder, solver):
    """Only matching source and link pairs retain an issued main ID."""
    with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as db:
        old = {
            (s, k): v
            for s, k, v in db.execute(
                "SELECT source_id,link_id,pipe_id FROM water_pipes"
            )
        }
        tanks = {
            k: (s, x, y)
            for k, s, x, y in db.execute(
                "SELECT zone_id,source_id,lon,lat FROM water_tanks"
            )
        }
    with closing(sqlite3.connect(market.as_uri() + "?mode=ro", uri=True)) as db:
        revised = defaultdict(list)
        for before, after, sequence in db.execute(
            "SELECT old_edge,new_edge,sequence FROM market_links"
        ):
            revised["U-" + after].append(("U-" + before, sequence))
    links = []
    for p in records(folder, "pipes"):
        source, link, current = p["source_id"], p["link_id"], p["pipe_id"]
        retained = (source, link) in old
        # The sequence follows the original road, which may run against flow.
        if retained:
            before, seq = link, None
        else:
            ((before, seq),) = [
                pair for pair in revised[link] if (source, pair[0]) in old
            ]
        previous = old[source, before]
        if (retained and previous != current) or (
            not retained and current in old.values()
        ):
            raise ValueError("Reassigned main ID " + current)
        links.append(
            dict(
                source_id=source,
                old_pipe_id=previous,
                new_pipe_id=current,
                old_link_id=before,
                new_link_id=link,
                market_sequence=seq,
            )
        )
    if {r["old_pipe_id"] for r in links} != set(old.values()) or len(
        {r["new_pipe_id"] for r in links}
    ) != len(links):
        raise ValueError("Incomplete pipe crosswalk")
    solver.write_csv(folder / "pipe_crosswalk.csv", links)
    sites = {
        r["zone_id"]: (r["source_id"], float(r["lon"]), float(r["lat"]))
        for r in records(folder, "sites")
    }
    if sites.keys() != tanks.keys() or any(
        v[0] != tanks[k][0] for k, v in sites.items()
    ):
        raise ValueError("Tank zone identity changed")
    current = {r["new_pipe_id"] for r in links}
    issued = set(old.values())
    return dict(
        retained_pipes=len(current & issued),
        retired_pipes=sorted(issued - current),
        new_pipes=sorted(current - issued),
        retained_tanks=len(tanks),
        relocated_tanks=sorted(k for k in sites if sites[k] != tanks[k]),
    )


def build(field: Path):
    field = Path(field).resolve()
    data = field.parent / "national"
    target = field / "studies/water"
    if target.exists():
        raise FileExistsError(target)
    market = (field / "market/market.gpkg").resolve(strict=True)
    spec = importlib.util.spec_from_file_location("field_hydraulics", SOLVER)
    solver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(solver)
    solver.DATA = data
    inputs = national(data, solver)
    solver.national = lambda: inputs
    original = solver.network

    def network(*args, **kwargs):
        model, floors, regulated = original(*args, **kwargs)
        title = "Solmara 2026.6 - synthetic piped water"
        if model.count(title) != 1:
            raise ValueError("Unexpected EPANET title")
        return (
            model.replace(title, f"Solmara {EDITION} - synthetic piped water"),
            floors,
            regulated,
        )

    solver.network = network
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        solver.build(folder)
        path = folder / "audit.json"
        audit = json.loads(path.read_text(encoding="utf-8"))
        audit.update(
            edition=EDITION,
            staged_parent="2026.7",
            connection=dict(
                place_id="ST-0516",
                location="net_stops.geom",
                datum="places.elevation_m",
                sensitivity="100 m terrain interpolated at the new Market Square junction",
            ),
            market_sha256=solver.sha(market),
            solver_sha256=solver.sha(SOLVER),
            adapter_sha256=solver.sha(Path(__file__)),
            lineage=lineage(data / "national.gpkg", market, folder, solver),
        )
        audit["outputs"]["pipe_crosswalk.csv"] = solver.sha(
            folder / "pipe_crosswalk.csv"
        )
        path.write_text(
            json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        shutil.copytree(folder, target)
    return audit


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    result = build(cli.parse_args().field)
    print(
        json.dumps(
            {
                key: result[key]
                for key in ("edition", "places", "pressure_mains", "sites", "lineage")
            },
            indent=2,
        )
    )
