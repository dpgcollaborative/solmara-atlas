"""Assemble the national component of the G2 reference in an empty staging area."""

import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from osgeo import ogr
from osgeo_utils.samples import validate_gpkg
import shapely as sh

import build_national
import field_network
import field_weighted
import g2_cartography
import g2_origins
import g2_studies
import g2_views
import hillside
from hillside import FIELD, ROOT
import hillside_country
import hillside_survey
from map_districts import shapes
import national_catalog as nc
import national_explorer
from national_services import layer
from place_setting import UTM

VERSION = "2026.8-G2"
GROWTH = ROOT / "data/growth/national/growth.gpkg"
GROWTH_HASH = "0d835f929bf027e31fabc6ba997729ef7d9c11f43efc69d9c30c3d58d538a5c3"
BASE = FIELD / "solmara.gpkg"
MOVED = {f"HH-{x:07d}" for x in (2, 4, 5, 8, 9)}


def route_files(field):
    """Both public filenames use G2 household origins, even in older notebooks."""
    source = (FIELD / "national_transport.py").read_text()
    engine, marker, _ = source.partition("def metric(shape):")
    if not marker or "class Router:" not in engine:
        raise ValueError("Unexpected regional router")
    # Distribute only the query engine. The field graph builder has its own
    # input directory layout and cannot reproduce the G2 approach layer.
    engine = (
        '"""Regional routing internals. Use g2_transport.Router for journeys."""\n\n'
        "import heapq\nimport math\nfrom collections import defaultdict\n\nfrom osgeo import ogr\n\n"
        "ogr.UseExceptions()\n" + engine[engine.index("SEASONS =") :]
    )
    private = "_regional_transport"
    (field / (private + ".py")).write_text(engine.rstrip() + "\n")
    route = (ROOT / "scripts/g2_transport.py").read_text()
    if route.count("from national_transport import") != 1:
        raise ValueError("Missing G2 routing adapter")
    (field / "g2_transport.py").write_text(
        route.replace(
            "from national_transport import", "from " + private + " import"
        ).replace("Keep national_transport.py", "Keep _regional_transport.py")
    )
    (field / "national_transport.py").write_text(
        '"""Compatibility entry point. All journeys include G2 household approaches."""\n\n'
        "from g2_transport import MODES, SEASONS, Router, main\n\n"
        '__all__ = ["MODES", "SEASONS", "Router", "main"]\n\n'
        'if __name__ == "__main__":\n    main()\n'
    )


def home_access(package, addresses):
    """Select moved homes by published address ID and actual displacement."""
    with closing(nc.read(package)) as db:
        for name, path in (
            ("current", addresses),
            ("prior", FIELD / "addresses/addresses.gpkg"),
        ):
            db.execute(f"ATTACH ? as {name}", (path.resolve().as_uri() + "?mode=ro",))
        rows = db.execute("""
            SELECT l.id,d.id,d.place_id,w.id,w.edge_id,w.fraction,w.geom,d.geom,o.geom,e.geom
            FROM household_links l
            JOIN current.doors d ON d.source_id=l.address_id
            JOIN prior.doors o ON o.id=d.id
            JOIN current.walks w ON w.door_id=d.id
            JOIN net_edges e ON e.id=w.edge_id
            ORDER BY l.id
        """).fetchall()
    if len(rows) != 9:
        raise ValueError("Missing or repeated story origin")
    moved = []
    for key, door, place, walk, edge, f, *blobs in rows:
        path, start, old, road = shapes(blobs)
        if start.distance(old) < 0.001:
            continue
        endpoint = sh.transform(road, UTM, interleaved=False).interpolate(
            f, normalized=True
        )
        if (
            start.distance(sh.Point(path.coords[0])) > 1e-6
            or endpoint.distance(sh.Point(path.coords[-1])) > 0.001
        ):
            raise ValueError(f"Unconnected story walk at {key}")
        moved.append(
            dict(
                id=key,
                door_id=door,
                place_id=place,
                walk_id=walk,
                edge_id=edge,
                fraction=f,
                length_m=path.length,
                moved_m=start.distance(old),
                xy=list(path.coords),
            )
        )
    if {r["id"] for r in moved} != MOVED:
        raise ValueError("Story change set differs from observed door moves")
    with ogr.ExceptionMgr(), ogr.Open(str(package), 1) as db:
        layer(
            db,
            "home_access",
            "G2 household walk to a fractional road contact. Supersedes inherited home stops for the listed IDs.",
            moved,
            ogr.wkbLineString,
            epsg=32744,
        )
    return {r["id"]: r["moved_m"] for r in moved}


def stage_summaries(field, local):
    """A first build of A4 and C3 needs the national parent before these exports."""
    summaries = ("addresses/settlements.csv", "climate/places.csv")
    if not all((local / name).is_file() for name in summaries):
        return False
    (field / "climate").mkdir()
    for name in summaries:
        shutil.copyfile(local / name, field / name)
    return True


def prepare(field, local):
    national = field.parent / "national"
    if field.exists() or national.exists() or field.is_relative_to(ROOT / "data"):
        raise FileExistsError("Use a fresh staging directory outside data")
    if nc.sha(FIELD / "SHA256SUMS") != hillside.BASE or nc.sha(GROWTH) != GROWTH_HASH:
        raise ValueError("Unexpected national or local source")
    field.mkdir(parents=True)
    national.mkdir()
    for path in (ROOT / "data/national").glob("*.tif"):
        shutil.copyfile(path, national / path.name)
    for name in ("planning.json", "planning.geojson"):
        shutil.copyfile(FIELD / name, national / name)
    for name in ("market", "basemaps", "studies/water"):
        shutil.copytree(FIELD / name, field / name)
    for name in ("Crossings.html", "crossings.csv", "restoration.csv"):
        shutil.copyfile(FIELD / name, field / name)
    # Copy the local inputs, never the existing map exports.
    (field / "addresses").mkdir()
    for name in ("addresses.gpkg", "housing.gpkg"):
        shutil.copyfile(local / "addresses" / name, field / "addresses" / name)
    shutil.copytree(
        local / "walks",
        field / "walks",
        ignore=shutil.ignore_patterns("market_joins.gpkg", ".DS_Store"),
    )
    stage_summaries(field, local)
    hillside.build(field / "terraces")
    addresses = field / "addresses/addresses.gpkg"
    package = national / "national.gpkg"
    shutil.copyfile(BASE, package)
    g2_origins.migrate(package, addresses)
    moved = home_access(package, addresses)
    print("Story moves", moved, flush=True)
    return moved


def weighted(field):
    """The full A4 register and the weighted sample share exactly one first mile."""
    from g2_transport import Router
    import importlib.util

    national = field.parent / "national"
    package = national / "national.gpkg"
    spec = importlib.util.spec_from_file_location(
        "g2_weighted", field_weighted.__file__
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.Router = Router
    report = module.build(field, national)
    report["method"] = report["method"].replace("A3", "A4")
    report["limits"] = [x.replace("A3", "A4") for x in report["limits"]]
    report["edition"] = VERSION
    nc.write(national / "walk.json", report)
    with ogr.ExceptionMgr(), ogr.Open(str(package), 1) as db:
        field_network.discard_staged(db, field_network.COMPARISONS)
    build_national.comparison_layers(national)
    national_explorer.build(national)
    for name in (
        "planning.json",
        "planning.geojson",
        "walk.json",
        "walk.csv",
        "Access.html",
    ):
        shutil.copyfile(national / name, field / name)
    return {s: report[s]["national"]["within60"]["minutes"] for s in ("dry", "rainy")}


def trips(field, package):
    """Re-evaluate story rows on A4 while preserving the original four stop scenarios."""
    from g2_transport import Router

    route = Router(package)
    changed = {k: 0 for k in MOVED}
    with (FIELD / "facility-travel.csv").open(newline="") as src:
        rows = list(csv.DictReader(src))
    cache = {}
    mode = {"foot": "walk", "drive": "drive", "mixed": "mixed"}
    for row in rows:
        key = row["originId"]
        target = row["siteId"], mode[row["mode"]], row["season"]
        if target not in cache:
            cache[target] = route.targets([target[0]], *target[1:])
        trip = cache[target].get(key)
        new = dict(
            status="reachable" if trip else "unreachable",
            minutes=str(round(trip[0], 5)) if trip else "",
            metres=str(round(trip[1], 3)) if trip else "",
            ferryWait=str(round(trip[2])) if trip else "",
        )
        if any(row[k] != v for k, v in new.items()):
            if key not in MOVED:
                raise ValueError(
                    f"Unrelated trip differs at {key} {target} {new} {row}"
                )
            changed[key] += 1
            row.update(new)
    with (field / "facility-travel.csv").open("x", newline="") as fp:
        out = csv.DictWriter(fp, fieldnames=rows[0].keys(), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    nc.write(
        field / "trip_changes.json",
        dict(parent="2026.8", compared=len(rows), changed=changed),
    )
    return changed


def register(field):
    """Fingerprint logical contents before the A4 parent points at this exact file."""
    parent = nc.ROOT / "data/field"
    previous = json.loads((parent / "catalog.json").read_text())
    package = field / "solmara.gpkg"
    if package.exists():
        raise FileExistsError(package)
    shutil.copyfile(field.parent / "national/national.gpkg", package)
    joins = {
        "home_access.id": "household_links",
        "home_access.edge_id": "net_edges",
        "home_access.place_id": "places",
    }
    nc.index(package)
    nc.validate_links(package, previous["joins"] | joins)
    changes = nc.changes(BASE, package)
    allowed = (
        set(g2_origins.LAYERS)
        | set(g2_studies.CHANGES)
        | {"care_flows", "walk_access", "walk_paths", "home_access"}
    )
    if unexpected := set(changes) - allowed:
        raise ValueError(f"Unrelated geography changed {unexpected}")
    layers = nc.describe(package)
    if layers.keys() != previous["layers"].keys() | {"home_access"}:
        raise ValueError("Unexpected national layer inventory")
    # Hash input geography and local calculations, never the child A4 file
    # whose edition record includes the digest of this national file.
    sources = {
        p.relative_to(ROOT).as_posix(): nc.sha(p)
        for p in (GROWTH, BASE, FIELD / "catalog.json", FIELD / "SHA256SUMS")
    }
    sources.update(
        {
            "data/reference/" + p.relative_to(field).as_posix(): nc.sha(p)
            for p in [
                field / "walk.csv",
                *(field / "studies/care").glob("*.csv"),
                *(field / "studies/barriers").glob("*.csv"),
            ]
        }
    )
    with closing(sqlite3.connect(package)) as db, db:
        db.execute(
            "INSERT INTO model_releases(id,parent,valid_on,scope) VALUES(?,?,?,?)",
            (
                VERSION,
                "2026.8",
                nc.DATE,
                "National G2 settlement plans, A4 household locations, doorstep journeys and hospital access",
            ),
        )
        for key in sorted(changes):
            r = layers[key]
            script = (
                "g2_origins"
                if key in g2_origins.LAYERS
                else "g2_studies"
                if key.startswith("care_") or key == "current_places"
                else "g2_national"
            )
            args = (
                r["count"],
                r["description"],
                VERSION,
                f"scripts/{script}.py",
                VERSION,
                r["sha256"],
                key,
            )
            if key == "home_access":
                db.execute(
                    "INSERT INTO model_layers(features,description,revision,source,source_revision,digest,id,key_column,valid_on,steward) VALUES (?,?,?,?,?,?,?,'id',?,'GEO')",
                    (*args, nc.DATE),
                )
            else:
                db.execute(
                    "UPDATE model_layers SET features=?,description=?,revision=?,source=?,source_revision=?,digest=? WHERE id=?",
                    args,
                )
        db.executemany(
            "INSERT INTO model_links(id,target,target_key,optional) VALUES (?,?,?,0)",
            [(k, v, nc.KEYS.get(v, "id")) for k, v in joins.items()],
        )
        db.executemany(
            "INSERT INTO model_inputs(id,sha256) VALUES (?,?)", sorted(sources.items())
        )
    if errors := validate_gpkg.check(
        str(package),
        abort_at_first_error=False,
        extra_checks=True,
        warning_as_error=True,
    ):
        raise ValueError(str(errors[:4]))
    nc.write(
        field / "catalog.json",
        previous
        | dict(
            release=VERSION,
            parent=previous["release"],
            parent_catalog="data/field/catalog.json",
            title="Solmara reference geography and services",
            layers=layers,
            joins=previous["joins"] | joins,
            inputs=previous["inputs"] | sources,
            usage="Use G2 Router with home_access for moved households. net_stops keeps the inherited regional stops. A4 is the full register. Parcel and building layers here cover the weighted sample and service sites.",
        ),
    )
    nc.write(field / "changes.json", changes)
    route_files(field)
    print("New national sha256", nc.sha(package), flush=True)
    return {k: sum(map(len, v.values())) for k, v in changes.items()}


def local_context(field):
    """Update attributes that depend on the surrounding lots and onward walks."""
    folder = field / "terraces"
    path = folder / "terraces.gpkg"
    data = json.loads((folder / "terraces.json").read_text())
    with (
        closing(nc.read(path)) as geo,
        closing(nc.read(field / "addresses/addresses.gpkg")) as db,
    ):
        geo.row_factory = sqlite3.Row
        rows = geo.execute("SELECT * FROM terraces ORDER BY building_id").fetchall()
        distances = hillside_survey.neighbours(
            db, rows, shapes(r["geom"] for r in rows)
        )
        for row, distance in zip(rows, distances, strict=True):
            (grade,) = db.execute(
                "SELECT max_grade_pct FROM walks WHERE id=? AND door_id=?",
                (row["walk_id"], row["door_id"]),
            ).fetchone()
            data["sites"][row["building_id"]].update(
                clearance_m=round(float(distance), 4), walk_grade_pct=grade
            )
    with ogr.ExceptionMgr(), ogr.Open(str(path), 1) as db:
        db.StartTransaction()
        for name in ("terraces", "approaches"):
            table = db.GetLayerByName(name)
            for record in list(table):
                values = data["sites"][record["building_id"]]
                for field_name in ("clearance_m", "walk_grade_pct"):
                    record.SetField(field_name, values[field_name])
                table.SetFeature(record)
        db.CommitTransaction()
    with (folder / "terraces.csv").open(newline="") as fp:
        headers = next(csv.reader(fp))
    with (folder / "terraces.csv").open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(data["sites"][r["building_id"]] for r in rows)
    data["context"] = VERSION
    nc.write(folder / "terraces.json", data)
    survey = hillside_survey.audit(field)
    nc.write(folder / "survey.json", survey)
    return len(survey["sites"])


def check_national(field):
    """Check all layers, sources and joins against the regional and G2 contracts."""
    package = field / "solmara.gpkg"
    catalog = hillside_country.read(field / "catalog.json")
    if (catalog["release"], catalog["parent"], catalog["parent_catalog"]) != (
        VERSION,
        "2026.8",
        "data/field/catalog.json",
    ):
        raise ValueError("Wrong regional parent")
    if catalog["inputs"]["data/growth/national/growth.gpkg"] != GROWTH_HASH:
        raise ValueError("Different G2 layout")
    # Staged and relocated packages may live outside the checkout.
    for name, expected in catalog["inputs"].items():
        local = name.removeprefix("data/reference/")
        nc.validate_sources(ROOT if local == name else field, {local: expected})
    if catalog["layers"] != nc.describe(package):
        raise ValueError("National layer differs from catalogue")
    nc.validate_links(package, catalog["joins"])
    parent = hillside_country.read(FIELD / "catalog.json")
    changes = hillside_country.read(field / "changes.json")
    differences = {
        n for n, layer in catalog["layers"].items() if layer != parent["layers"].get(n)
    }
    if differences != set(changes) or changes != nc.changes(BASE, package):
        raise ValueError("Layer change list differs from the field comparison")
    with closing(nc.read(package)) as db:
        if set(k for (k,) in db.execute("SELECT id FROM home_access")) != MOVED:
            raise ValueError("Unexpected household approach")
        if dict(db.execute("SELECT id,digest FROM model_layers")) != {
            k: v["sha256"] for k, v in catalog["layers"].items()
        }:
            raise ValueError("Layer registry differs from catalogue")
        if dict(db.execute("SELECT id,sha256 FROM model_inputs")) != catalog["inputs"]:
            raise ValueError("Input registry differs from catalogue")
    if hillside_survey.audit(field) != hillside_country.read(
        field / "terraces/survey.json"
    ):
        raise ValueError("Different hillside survey")
    nc.check_files(field / "cartography")
    return dict(
        edition=VERSION,
        layers=len(catalog["layers"]),
        joins=len(catalog["joins"]),
        moved_homes=len(MOVED),
    )


def build(field, local):
    """Replay the national component, leaving A4, H3, C3 and the seal to their owners."""
    field = field.resolve()
    local = local.resolve()
    prepare(field, local)
    g2_studies.build(field)
    print("Within one hour, weighted", weighted(field), flush=True)
    print(
        "Changed trips",
        trips(field, field.parent / "national/national.gpkg"),
        flush=True,
    )
    register(field)
    g2_cartography.build(field)
    local_context(field)
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/g2_project.py"), str(field)],
        check=True,
    )
    if (field / "climate/places.csv").exists():
        g2_views.build(field)
    install_guides(field)
    return check_national(field)


def install_guides(field):
    shutil.copyfile(ROOT / "scripts/hillside_country.py", field / "verify_country.py")
    guide = (
        (ROOT / "HILLSIDE.md")
        .read_text()
        .replace("data/reference/Field.html", "Field.html")
    )
    (field / "HILLSIDE.md").write_text(guide)


def inventory(field):
    """Create the crosswalk once the actual linked A4, H3 and C3 have landed."""
    if any(
        (field / name).exists()
        for name in ("country.json", "SHA256SUMS", "reference.json")
    ):
        raise FileExistsError("Use an unsealed package with no existing inventory")
    report = hillside_country.reconcile(field)
    if report["versions"]["edition"] != VERSION:
        raise ValueError("Unexpected country edition")
    nc.write(field / "country.json", report)
    return report


def pointer(digest):
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Missing or invalid manifest digest")
    return dict(
        current=VERSION,
        root="reference",
        open="reference/index.html",
        inventory="reference/country.json",
        release="reference/reference.json",
        manifest_sha256=digest,
        as_of=hillside_country.DATE,
        parent="2026.8",
    )


def verify(field):
    import reference_release

    files = reference_release.verify(field)
    national = check_national(field)
    record = hillside_country.verify(field)
    return national | dict(
        residents=record["residents"],
        files=files,
        manifest_sha256=nc.sha(field / "SHA256SUMS"),
    )


def bundle(field, path):
    """Package verified files only. Unzipping needs no GIS installation."""
    checksum = path.with_name(path.name + ".sha256")
    if path.exists() or checksum.exists() or path.is_relative_to(field):
        raise FileExistsError("Choose a fresh archive path outside the edition")
    result = verify(field)
    prefix = f"Solmara-{VERSION}/"
    files = nc.check_files(field) | {field / "SHA256SUMS"}
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for file in sorted(files):
            z.write(file, prefix + file.relative_to(field).as_posix())
    with ZipFile(path) as z:
        if len(z.infolist()) != len(files):
            raise ValueError("Unexpected archive member count")
        if bad := z.testzip():
            raise ValueError(f"Corrupt archive member {bad}")
    digest = nc.sha(path)
    with checksum.open("x") as fp:
        fp.write(f"{digest}  {path.name}\n")
    return result | dict(bytes=path.stat().st_size, sha256=digest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("build", "inventory", "verify", "pointer", "bundle"):
        sub = commands.add_parser(name)
        sub.add_argument("field", type=Path)
        if name == "build":
            sub.add_argument(
                "local",
                type=Path,
                help="G2 local register, walks, settlements and climate tables",
            )
        if name == "bundle":
            sub.add_argument("archive", type=Path)
    args = cli.parse_args()
    folder = args.field.resolve()
    if args.action == "build":
        report = build(folder, args.local)
    elif args.action == "inventory":
        report = inventory(folder)
    elif args.action == "bundle":
        report = bundle(folder, args.archive.resolve())
    else:
        report = verify(folder)
        if args.action == "pointer":
            if folder != ROOT / "data/reference":
                raise ValueError(
                    "Only the installed reference may supply the shared pointer"
                )
            report = pointer(report["manifest_sha256"])
    print(json.dumps(report, indent=2))
