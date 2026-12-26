"""Bake the offline Marindi viewer from one matched G2, A4 and H3 release."""

import argparse
from contextlib import closing
from functools import partial
from hashlib import file_digest
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from field_walks import first_contact, shapes  # noqa: E402
from g2_transport import Router  # noqa: E402

RELEASE, ADDRESS, HOUSING = "2026.8-G2", "2026.8-A4", "2026.8-H3"
PLACE = "ST-0516"


def _private_module(path):
    """Keep package paths and edition pins private to this exporter."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


field = _private_module(ROOT / "scripts/field_explorer.py")
field.RELEASE, field.ADDRESS, field.HOUSING = RELEASE, ADDRESS, HOUSING


def clockwise(ring):
    """The viewer takes +Z south. G2 supplies both ring orientations."""
    area = sum(
        x * b - z * a for (x, z), (a, b) in zip(ring, ring[1:] + ring[:1], strict=True)
    )
    if not area:
        raise ValueError("Degenerate projected roof")
    return ring[:1] + ring[:0:-1] if area > 0 else ring


def validate(national, addresses):
    with closing(field.read(national)) as db:
        release = db.execute(
            "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone()
        if release != (RELEASE, "2026.8"):
            raise ValueError(f"Expected national atlas {RELEASE} on 2026.8")
    for path, table, version, parent, source in (
        (addresses, "edition", ADDRESS, RELEASE, national),
        (
            addresses.with_name("housing.gpkg"),
            "housing_edition",
            HOUSING,
            ADDRESS,
            addresses,
        ),
    ):
        with closing(field.read(path)) as db, source.open("rb") as f:
            if db.execute(f"SELECT version,parent,sha256 FROM {table}").fetchall() != [
                (version, parent, file_digest(f, "sha256").hexdigest())
            ]:
                raise ValueError(f"Expected {version} with matching {parent} checksum")


def mapped_edges(edges):
    """Draw each public centreline once, with its original closure ID.

    G2's routing graph retains the old private lines and introduces fractional
    legs alongside their public parents. Neither is an extra physical street.
    """
    moved = {edge["name"] for edge in edges.values() if edge.get("door_id")}
    current = {}
    for key, edge in edges.items():
        if edge.get("parent_id"):
            continue
        if edge.get("door_id"):
            current[key] = edge | {"class": "trail"}
        elif edge["kind"] != "approach" or edge["name"] not in moved:
            current[key] = edge
    return current


def journeys(bake, router, roads, project):
    """Recompute all six routes on the reference graph, including both detours."""
    island = next(b["id"] for b in roads["bridges"] if b["name"] == "Island Road")
    result = {}
    for season, prefix in [("dry", ""), ("rainy", "wet")]:
        for label, origin, mode, closed in (
            ("walk", bake.HOME, "walk", ()),
            ("open", "ST-0014", "drive", ()),
            ("closed", "ST-0014", "drive", [island]),
        ):
            trip = router.route(origin, bake.MARKET, mode, season=season, closed=closed)
            if trip["status"] != "reachable":
                raise ValueError(f"No {season} {label} route to the market")
            points = []
            for step in trip["steps"]:
                for xy in step["coordinates"]:
                    p = project(*xy)
                    if not points or p != points[-1]:
                        points.append(p)
            key = prefix + label.title() if prefix else label
            result[key] = {
                k: trip[k]
                for k in (
                    "origin",
                    "destination",
                    "mode",
                    "season",
                    "closed",
                    "minutes",
                    "metres",
                )
            } | {"points": points}
    return result


def trim_market_walks(data, national, addresses, point):
    """As in the field viewer, stop each local walk at the first public kerb."""
    with closing(field.read(national)) as db:
        ring = shapes(
            [
                db.execute(
                    "SELECT geom FROM market_perimeter WHERE site_id='MK-001'"
                ).fetchone()[0]
            ]
        )[0]
    with closing(field.read(addresses)) as db:
        rows = db.execute(
            "SELECT door_id,geom FROM walks WHERE place_id=?", (PLACE,)
        ).fetchall()
    paths = {
        a["doorId"]: a["path"]
        for b in data["buildings"] + data["additionalBuildings"]
        for a in b["addresses"]
    }
    for (door, _), geometry in zip(rows, shapes(r[1] for r in rows), strict=True):
        if door not in paths or not geometry.intersects(ring):
            continue
        if hit := first_contact(geometry, {"perimeter": ring}):
            path = paths[door]
            end = point(hit[3].coords[0])
            del path[path.index(end, 1) + 1 :]


def district(national, addresses):
    national = Path(national).resolve(strict=True)
    addresses = Path(addresses).resolve(strict=True)
    validate(national, addresses)
    # The archived exporter's numeric release ordering does not apply to a
    # suffix such as G2. Use its layer readers with the validated edition.
    bake = _private_module(ROOT / "explorer/bake.py")
    bake.PACKAGE = national
    db = bake.ogr.Open(str(national), 0)
    layer = db.GetLayerByName
    services = {r["id"]: r.items() for r in layer("services")}
    center = [services[bake.MARKET][k] for k in ("longitude", "latitude")]
    project = partial(bake.local, center)
    blocks = bake.buildings(layer, project, services)
    router = Router(national)
    roads = bake.network(
        layer, project, SimpleNamespace(edges=mapped_edges(router.edges))
    )
    trips = journeys(bake, router, roads, project)
    ground = bake.terrain(center)
    data = dict(
        version=RELEASE,
        center=center,
        buildings=blocks,
        terrain=ground,
        horizon=bake.horizon(center, ground["base"]),
        mobile=bake.mobile(center),
        journeys=trips,
        **roads,
    )
    bake.enrich(data, addresses, PLACE)
    field.housing(data, addresses)
    for building in blocks + data["additionalBuildings"]:
        building["ring"] = clockwise(building["ring"])
    address = next(
        r["address_id"] for r in layer("household_links") if r["id"] == bake.HOME
    )
    home = next(b for b in blocks if b["addressId"] == address)
    x, z = home["entrance"]
    data["home"] = dict(
        id=bake.HOME,
        x=x,
        z=z,
        address=home["address"],
        addressId=address,
        buildingId=home["id"],
        stop=trips["walk"]["points"][0],
    )
    trim_market_walks(data, national, addresses, bake.utm_point(project))
    return data


def build(folder):
    folder = Path(folder)
    return field.write(
        folder, district(folder / "solmara.gpkg", folder / "addresses/addresses.gpkg")
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(cli.parse_args().folder))
