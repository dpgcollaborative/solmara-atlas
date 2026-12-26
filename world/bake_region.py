"""Write a new 3 km Marindi district script using the active, read-only G2 release."""

import argparse
from contextlib import closing
from functools import partial
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import shapely as sh
from pyproj import Transformer

if __package__:
    from . import bake_reference as ref
else:
    import bake_reference as ref


ROOT = ref.ROOT
REFERENCE = ROOT / "data/reference"
HALF, HALO = 1500, 125
LIMIT = HALF + HALO


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def checksums(folder):
    return {
        name: sha
        for sha, name in (
            r.split(maxsplit=1)
            for r in (folder / "SHA256SUMS").read_text().splitlines()
        )
    }


def provenance(pointer):
    if pointer["current"] != ref.RELEASE or pointer["root"] != "reference":
        raise ValueError("Expected the active G2 reference")
    if pointer["manifest_sha256"] != digest(REFERENCE / "SHA256SUMS"):
        raise ValueError("Reference manifest does not match the Atlas pointer")
    manifest = checksums(REFERENCE)
    for name in (
        "reference.json",
        "explorer/district.js",
        "solmara.gpkg",
        "addresses/addresses.gpkg",
        "addresses/housing.gpkg",
    ):
        if digest(REFERENCE / name) != manifest[name]:
            raise ValueError(f"Reference input differs from manifest: {name}")
    release = json.loads((REFERENCE / "reference.json").read_text())
    if (release["edition"], release["addresses"], release["housing"]) != (
        ref.RELEASE,
        ref.ADDRESS,
        ref.HOUSING,
    ):
        raise ValueError("Expected G2 with A4 and H3")
    rasters = ROOT / "data/national"
    grid_hashes = checksums(rasters)
    names = ("marindi_25m.tif", "mobile_atlas.tif", "elevation_100m.tif")
    for name in names:
        if digest(rasters / name) != grid_hashes[name]:
            raise ValueError(f"Unexpected base grid: {name}")
    return dict(
        half=HALF,
        halo=HALO,
        manifest_sha256=pointer["manifest_sha256"],
        district_sha256=manifest["explorer/district.js"],
        rasters={name: grid_hashes[name] for name in names},
        **{
            key: release[key]
            for key in (
                "edition",
                "addresses",
                "housing",
                "climate",
                "as_of",
                "layout_sha256",
            )
        },
    )


def places(addresses, center):
    """Use spatial indices only to shortlist registers. The projected window
    in the viewer's own coordinates decides which features are exported."""
    project = Transformer.from_crs(4326, 32744, always_xy=True).transform
    x, y = project(*center)
    radius = LIMIT + 100
    result = set()
    with closing(ref.field.read(addresses)) as db:
        for table in ("structures", "lanes"):
            rows = db.execute(
                f"""SELECT DISTINCT a.place_id FROM rtree_{table}_geom g
              JOIN {table} a ON a.fid=g.id
              WHERE g.maxx>=? AND g.minx<=? AND g.maxy>=? AND g.miny<=?""",
                (x - radius, x + radius, y - radius, y + radius),
            )
            result.update(r[0] for r in rows)
    return sorted(result)


def enrich(bake, data, national, addresses):
    """Join each locality on its own, preserving the issued source identifiers."""
    with closing(ref.field.read(national)) as db:
        owners = dict(db.execute("SELECT id,place_id FROM buildings"))
    additions, lanes = [], []
    pending = {b["id"] for b in data["buildings"]}
    with closing(ref.field.read(addresses.with_name("housing.gpkg"))) as db:
        db.execute("ATTACH ? AS a", (addresses.as_uri() + "?mode=ro",))
        db.row_factory = sqlite3.Row
        for place in places(addresses, data["center"]):
            originals = [b for b in data["buildings"] if owners[b["id"]] == place]
            local = data | {"buildings": originals}
            bake.enrich(local, addresses, place)
            pending.difference_update(b["id"] for b in originals)
            rows = db.execute(
                """SELECT coalesce(s.source_id,s.id) AS key, s.id AS structureId,
                h.roof,h.form,h.wall,h.base,h.height_m,h.setting,h.finish,h.detail,h.kind AS housingKind
                FROM a.structures s JOIN homes h ON s.id=h.id AND s.place_id=h.place_id
                AND s.geom=h.geom AND s.floors=h.floors AND s.built_year=h.built_year
                WHERE s.place_id=?""",
                (place,),
            )
            profiles = {}
            for row in rows:
                profile = dict(row)
                key = profile.pop("key")
                if key in profiles:
                    raise ValueError(f"Ambiguous H3 record for {key}")
                profiles[key] = profile
            for b in originals + local["additionalBuildings"]:
                if b["id"] not in profiles:
                    raise ValueError(f"Missing H3 match for {b['id']}")
                b.update(profiles.pop(b["id"]))
                b["ring"] = ref.clockwise(b["ring"])
            additions.extend(local["additionalBuildings"])
            lanes.extend(local["lanes"])
    if pending:
        raise ValueError(f"Missing locality for {min(pending)}")
    data.update(
        additionalBuildings=sorted(additions, key=lambda b: b["id"]), lanes=lanes
    )


def extensions(rows, prior, window):
    """Keep archived clip points and IDs. One lane leaves and re-enters the
    old window. Retain both parts and fill in their connecting section."""
    old = {}
    for road in prior:
        old.setdefault(road["id"].split("/")[0], []).append(road)
    result = list(prior)
    for road in rows:
        key = road["id"]
        core = old.pop(key, None)
        if core is None:
            result.append(road)
            continue
        line = sh.LineString(road["points"])
        for piece in core:
            if not line.buffer(0.02).covers(sh.LineString(piece["points"])):
                raise ValueError(f"Core line changed at {key}")
        for i, part in enumerate(sh.get_parts(line.difference(window)), 1):
            points = [[round(x, 2), round(z, 2)] for x, z in part.coords]
            if len(set(map(tuple, points))) < 2:
                continue
            result.append(
                road | dict(id=f"{key}/outer/{i}", sourceId=key, points=points)
            )
    if old:
        raise ValueError(f"Missing core road {min(old)}")
    return sorted(result, key=lambda r: r["id"])


def district():
    marker = provenance(json.loads((ROOT / "data/atlas.json").read_text()))
    national = REFERENCE / "solmara.gpkg"
    addresses = REFERENCE / "addresses/addresses.gpkg"
    ref.validate(national, addresses)
    source = (REFERENCE / "explorer/district.js").read_text()
    core = json.loads(
        source.removeprefix("globalThis.marindiDistrict = ").strip().removesuffix(";")
    )
    bake = ref._private_module(ROOT / "explorer/bake.py")
    old_window, old_limit = bake.WINDOW, bake.LIMIT
    bake.PACKAGE = national
    bake.LIMIT = LIMIT
    bake.WINDOW = sh.box(-LIMIT, -LIMIT, LIMIT, LIMIT)
    center = core["center"]
    project = partial(bake.local, center)
    with bake.ogr.Open(str(national), 0) as db:
        layer = db.GetLayerByName
        services = {r["id"]: r.items() for r in layer("services")}
        blocks = bake.buildings(layer, project, services)
        router = ref.Router(national)
        network = bake.network(
            layer, project, SimpleNamespace(edges=ref.mapped_edges(router.edges))
        )
    # Use the same datum and horizon sampling, extending the backdrop by
    # the extra visible radius on every side of the district.
    terrain = bake.terrain(center)
    grid, samples = bake.crop(
        center, "elevation_100m.tif", 10000 + LIMIT - old_limit, stride=2
    )
    samples[samples == -9999] = 0
    horizon = grid | dict(
        base=terrain["base"],
        heights=(samples.astype(float) - terrain["base"])
        .round()
        .astype(int)
        .ravel()
        .tolist(),
    )
    data = (
        core
        | network
        | dict(
            region=marker,
            buildings=blocks,
            terrain=terrain,
            horizon=horizon,
            mobile=bake.mobile(center),
        )
    )
    enrich(bake, data, national, addresses)
    ref.trim_market_walks(data, national, addresses, bake.utm_point(project))
    for name in ("roads", "lanes"):
        data[name] = extensions(data[name], core[name], old_window)
    river = network["river"]
    if any(b[0] >= a[0] for a, b in zip(river, river[1:])):
        raise ValueError("Review river continuity before changing the Marindi channel")
    data["river"] = (
        [p for p in river if p[0] > old_limit]
        + core["river"]
        + [p for p in river if p[0] < -old_limit]
    )
    return data


def emit(stream, data):
    stream.write("globalThis.marindiDistrict = ")
    stream.write(json.dumps(data, separators=(",", ":"), allow_nan=False))
    stream.write(";\n")


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        emit(stream, data)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    path = cli.parse_args().output
    write(path, district())
    print(path, digest(path))
