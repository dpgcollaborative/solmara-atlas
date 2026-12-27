"""Rebuild the routing and infrastructure layers without mutating a published edition."""

from contextlib import closing
from pathlib import Path
import argparse
import json
import shutil
import sqlite3

from osgeo import ogr
import shapely as sh
from pyproj import Transformer

import build_national
import current_model as cm
import national_catalog as nc
import national_explorer
import national_planning
import national_services as ns
import field_weighted
from national_transport import Router
import site_landmarks
import site_market
import site_terraces
import study_catalog

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PARENT = DATA / "current"
EDITION = "2026.8"
TO_WORLD = Transformer.from_crs(32744, 4326, always_xy=True).transform
COMPARISONS = ("hospital_candidates", "planning_access", "walk_access", "walk_paths")
UTILITIES = (
    "utility_routes",
    "utility_links",
    "utility_sites",
    "availability",
    "facility_supply",
    "tower_supply",
)
SERVICES = ("service_access", "hospital_access", "district_supply")


def update(db, name, remove, values):
    layer = db.GetLayerByName(name)
    ids = {row["id"]: row.GetFID() for row in layer}
    if set(remove) - ids.keys() or (ids.keys() - set(remove)) & values.keys():
        raise ValueError(f"{name} already updated or missing input")
    for key in sorted(remove):
        layer.DeleteFeature(ids[key])
    for key, (row, shape) in sorted(values.items()):
        f = ogr.Feature(layer.GetLayerDefn())
        for field, v in row.items():
            f.SetField(field, v)
        wgs = sh.transform(shape, TO_WORLD, interleaved=False)
        f.SetGeometry(ogr.CreateGeometryFromWkb(bytes(wgs.wkb)))
        layer.CreateFeature(f)


def discard_staged(db, names):
    for name in names:
        if db.GetLayerByName(name) is None:
            raise ValueError("Missing staging layer " + name)
        db.DeleteLayer(name)


def align_atm(db, patch):
    """The ATM occupies one point on the east wall. Keep the hall's building centre."""
    layer = db.GetLayerByName("services")
    (feature,) = [row for row in layer if row["id"] == "AT-002"]
    door = patch.stops["AT-002"][1]
    (point,) = [
        row.geometry().GetPoint_2D()
        for row in db.GetLayerByName("addresses")
        if row["site_id"] == "AT-002"
    ]
    if door.distance(sh.Point(point)) > 0.001 or feature["settlementId"] != "ST-0516":
        raise ValueError("ATM road connection and registered entrance disagree")
    geometry = sh.transform(door, TO_WORLD, interleaved=False)
    feature.SetField("longitude", geometry.x)
    feature.SetField("latitude", geometry.y)
    feature.SetField("placement", "east wall of Marindi Market Hall")
    feature.SetGeometry(ogr.CreateGeometryFromWkb(bytes(geometry.wkb)))
    layer.SetFeature(feature)


def apply_graph(package, patch):
    with ogr.Open(str(package), 1) as db:
        counts = {
            r["id"]: (r["visible_masts"], r["sole_mast"])
            for r in db.GetLayerByName("availability")
        }
        db.StartTransaction()
        update(db, "net_edges", patch.remove_edges, patch.edges)
        update(db, "net_nodes", patch.remove_nodes, patch.nodes)
        update(db, "net_stops", patch.stops, patch.stops)
        align_atm(db, patch)
        db.CommitTransaction()
        discard_staged(db, UTILITIES + SERVICES + COMPARISONS)
    router = Router(package)
    with ogr.Open(str(package), 1) as db:
        places = ns.points(db, "places", "place_id")
        services = ns.points(db, "services", "id")
        towers = ns.points(db, "masts", "site_id")
        terrain = ns.profiles(router, DATA / "national/elevation_100m.tif")
        ns.corridors(db, router, places, services, towers, counts, terrain)
        ns.access(db, router, places, services)


def prepare(field):
    if field.exists():
        raise FileExistsError(field)
    study_catalog.verify(PARENT)
    field.mkdir(parents=True)
    national = field.parent / "national"
    national.mkdir()
    for path in (DATA / "national").glob("*.tif"):
        shutil.copyfile(path, national / path.name)
    files = field / "addresses"
    files.mkdir()
    for name in ("addresses.gpkg", "housing.gpkg"):
        shutil.copyfile(DATA / "addresses" / name, files / name)
    sites = site_terraces.build(field / "terraces")
    renamed = site_landmarks.migrate(files / "addresses.gpkg", field / "landmarks")
    market = site_market.build(field / "market")
    count = site_market.reanchor(files / "addresses.gpkg", market)
    print("sites, walks, directions", sites["buildings"], count, renamed, flush=True)
    package = national / "national.gpkg"
    shutil.copyfile(PARENT / "solmara.gpkg", package)
    apply_graph(package, market)


def comparisons(field):
    national = field.parent / "national"
    national_planning.build(national)
    plan = national / "planning.json"
    values = json.loads(plan.read_text())
    values["objective"] = values["objective"].replace(
        "from place centres", "from settlement stops"
    )
    nc.write(plan, values)
    field_weighted.build(field, national)
    build_national.comparison_layers(national)
    national_explorer.build(national)
    for name in (
        "Access.html",
        "planning.json",
        "planning.geojson",
        "walk.json",
        "walk.csv",
    ):
        shutil.copyfile(national / name, field / name)


def scenarios(package, field):
    model_path = field / "studies"
    tables = cm.inventory(package)
    model = {}
    for name, (stem, _, _) in cm.SOURCES.items():
        revised = stem.split("/")[0] in ("water", "care", "barriers")
        model[name] = cm.rows_from_source(
            name, model_path if revised else cm.STUDIES, tables
        )
    with ogr.Open(str(package)) as db:
        stops = ns.points(db, "net_stops", "id")
    # Keep the location of the place label distinct from the service connection.
    seats = dict(tables["places"])
    seats["ST-0516"] = seats["ST-0516"] | {"xy": stops["ST-0516"]["xy"]}
    model["water_feeders"] = cm.feeders(
        model["water_tanks"], tables | {"places": seats}
    )
    model["care_capacity"] = cm.capacity_checks(
        json.loads((model_path / "care/summary.json").read_text())
    )
    closed = cm.restrictions(model["storm_crossings"])
    runoff = json.loads((cm.STUDIES / "runoff/audit.json").read_text())
    model["inspection_sensitivity"] = cm.inspection_cases(
        package, tables, runoff["sensitivity"], closed
    )
    model["operational_access"], overview = cm.journeys(package, tables, closed)
    model["restoration"], model["restoration_changes"] = cm.reopen(
        package, tables, closed
    )
    places = model["current_places"] = cm.current(tables, model, package)
    model["service_readiness"] = cm.readiness(tables, places)
    with ogr.Open(str(package), 1) as db:
        # Keep the old source keys for provenance without offering a second routable map.
        for key in ("transport_edges", "transport_nodes"):
            records = [r.items() for r in db.GetLayerByName(key)]
            discard_staged(db, [key])
            ns.layer(
                db,
                key,
                "Regional source identifiers only. Use net_edges, net_stops and net_nodes for journeys.",
                records,
            )
        for name, rows in model.items():
            if name in cm.SOURCES and name.startswith(("storm_", "radio_")):
                continue
            discard_staged(db, [name])
            kind = (
                ogr.wkbLineString
                if name in ("water_feeders", "care_steps")
                else ogr.wkbPoint
                if "xy" in rows[0]
                else ogr.wkbNone
            )
            description = (
                cm.SOURCES[name][2] if name in cm.SOURCES else cm.DERIVED[name]
            )
            if name == "service_readiness":
                description = (
                    "Named site dependencies. Pressure uses the modelled connection "
                    "and outdoor radio uses the place centre. Service availability is not inferred."
                )
            ns.layer(
                db,
                name,
                description,
                rows,
                kind,
                epsg=32744 if name == "care_steps" else 4326,
            )
    cm.write_csv(
        field / "current_places.csv",
        [
            {k: v for k, v in p.items() if k != "xy"}
            | dict(longitude=p["xy"][0], latitude=p["xy"][1])
            for p in places
        ],
    )
    cm.write_csv(field / "restoration.csv", model["restoration"])
    summary = json.loads((PARENT / "summary.json").read_text())
    water = json.loads((model_path / "water/audit.json").read_text())
    summary.update(
        release=EDITION,
        restrictions=closed,
        operational_access=overview,
        water={s: row["low_pressure_places"] for s, row in water["cases"].items()},
        hospital={k: sum(r[k] for r in places) for k in summary["hospital"]},
    )
    nc.write(field / "summary.json", summary)


def register(field, package):
    from osgeo_utils.samples import validate_gpkg

    parent = json.loads((PARENT / "catalog.json").read_text())
    nc.index(package)
    nc.validate_links(package, parent["joins"])
    observed = nc.describe(package)
    changes = nc.changes(PARENT / "solmara.gpkg", package)
    protected = {
        "adm0",
        "adm1",
        "adm2",
        "adm3",
        "places",
        "addresses",
        "buildings",
        "residential_points",
        "parcels",
        "islands",
        "rivers",
        "water_reaches",
        "net_crossings",
        "radio_sampling",
        "radio_stations",
        "storm_crossings",
    }
    if changes.get("services") != dict(inserted=[], retired=[], changed=["AT-002"]):
        raise ValueError("Only the location of the market ATM should change")
    if unexpected := protected & changes.keys():
        raise ValueError(f"Unintended edits {unexpected}")
    if observed.keys() != parent["layers"].keys():
        raise ValueError("Check missing tables")
    # The source release remains verifiable independently. New hashes follow the
    # actual logical rows, regardless of repacking or of internal feature numbers.
    with closing(sqlite3.connect(package)) as db, db:
        db.execute(
            "INSERT INTO model_releases(id,parent,valid_on,scope) VALUES (?,?,?,?)",
            (
                EDITION,
                parent["release"],
                nc.DATE,
                "Marindi streets, lifeline corridors, hospital journeys, water and access scenarios",
            ),
        )
        for name in sorted(observed):
            row = observed[name]
            if row != parent["layers"][name]:
                origin = "scripts/field_network.py"
                if name in cm.SOURCES:
                    origin = "data/field/studies/" + cm.SOURCES[name][0] + ".csv"
                db.execute(
                    "UPDATE model_layers SET features=?,description=?,revision=?,source=?,source_revision=?,digest=? WHERE id=?",
                    (
                        row["count"],
                        row["description"],
                        EDITION,
                        origin,
                        EDITION,
                        row["sha256"],
                        name,
                    ),
                )
        additions = {
            p.relative_to(ROOT).as_posix(): nc.sha(p)
            for p in (PARENT / "catalog.json", PARENT / "solmara.gpkg")
        }
        additions.update(
            {
                "data/field/" + p.relative_to(field).as_posix(): nc.sha(p)
                for p in (field / "studies").rglob("*.csv")
            }
        )
        db.executemany(
            "INSERT INTO model_inputs(id,sha256) VALUES (?,?)",
            sorted(additions.items()),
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
        parent
        | dict(
            parent=parent["release"],
            release=EDITION,
            title="Solmara national model with field corrections",
            layers=observed,
            parent_catalog="data/current/catalog.json",
            inputs=parent["inputs"] | additions,
        ),
    )
    nc.write(field / "changes.json", changes)
    print(
        "changed layer counts",
        {name: sum(map(len, r.values())) for name, r in changes.items()},
        flush=True,
    )


def integrate(field):
    path = field / "solmara.gpkg"
    if path.exists():
        raise FileExistsError(path)
    shutil.copyfile(field.parent / "national/national.gpkg", path)
    scenarios(path, field)
    register(field, path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("prepare", "comparisons", "integrate"))
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    globals()[args.step](args.folder.resolve())
