"""Recalculate home-weighted hospital access on a staged copy of the field network."""

import json
from pathlib import Path

from osgeo import ogr

import current_model as cm
import field_care
import national_catalog as nc

FIELD = nc.ROOT / "data/field"
EDITION = "2026.8-G2"
CONTROL = "31de66d7fefdabed99630cf9ca2d9cd60fa33f50bfcb672c95fbe3f0072c4a41"
# All centre journeys, service locations and channel geometry must survive unchanged.
HOME = {"homes_within_hour", *cm.PARTS}
CHANGES = {
    "care_access": HOME,
    "care_sites": {"nearest_within_hour", "served"},
    "care_steps": set(),
    "care_barriers": {"reference", "screened", "loss"},
    "care_capacity": {
        "homes_55",
        "homes_60",
        "homes_65",
        "served",
        "maximum_served",
        "allocation_gap",
        "served_85",
        "served_130",
    },
    "current_places": HOME
    | {"screened_homes", "dry_served", "expanded_served", "capacity_pct"},
}


def check_inputs(field, national):
    for name in (
        "studies/care",
        "studies/barriers",
        "summary.json",
        "current_places.csv",
    ):
        if (field / name).exists():
            raise FileExistsError(field / name)
    package = national / "national.gpkg"
    if (
        package.resolve().is_relative_to(nc.ROOT / "data")
        or package.stat().st_nlink != 1
    ):
        raise ValueError("Use a private working copy of national.gpkg")
    manifest = FIELD / "SHA256SUMS"
    if nc.sha(manifest) != CONTROL:
        raise ValueError("Unexpected 2026.8 field manifest")
    files = {
        path: digest
        for digest, path in (
            line.split("  ", 1) for line in manifest.read_text().splitlines()
        )
    }
    audit = "studies/barriers/audit.json"
    nc.validate_sources(FIELD, {k: files[k] for k in ("summary.json", audit)})
    # field_care.solve uses the reference visibility grid to initialise MemoryGrid.
    # Require identical raster inputs in both locations before using that solver.
    rasters = {
        Path(k).name: v
        for k, v in json.loads((FIELD / audit).read_text())["input_sha256"].items()
        if k.endswith(".tif")
    }
    nc.validate_sources(national, rasters)
    nc.validate_sources(cm.BASE, rasters)


def update(package, model):
    """Keep the original schema, spatial indices and IDs of every fixed feature."""
    with ogr.Open(str(package), 1) as db:
        db.StartTransaction()
        try:
            for name, columns in CHANGES.items():
                layer = db.GetLayerByName(name)
                revised = cm.indexed(model[name], "id")
                for feature in list(layer):
                    key = feature["id"]
                    row = revised.pop(key)
                    changed = {k for k, v in feature.items().items() if v != row[k]}
                    if changed - columns:
                        raise ValueError(
                            f"{name}/{key} changed fixed fields {changed - columns}"
                        )
                    if changed:
                        for k in changed:
                            feature.SetField(k, row[k])
                        layer.SetFeature(feature)
                if revised:
                    raise ValueError(f"Unexpected new features in {name}")
            # A different group of homes can use a hospital. This is the only
            # table whose set of business keys is allowed to change.
            flows = db.GetLayerByName("care_flows")
            for fid in [f.GetFID() for f in flows]:
                flows.DeleteFeature(fid)
            for row in model["care_flows"]:
                feature = ogr.Feature(flows.GetLayerDefn())
                for k, v in row.items():
                    feature.SetField(k, v)
                flows.CreateFeature(feature)
            db.CommitTransaction()
        except Exception:
            db.RollbackTransaction()
            raise


def build(field: Path):
    field = field.resolve()
    national = field.parent / "national"
    package = national / "national.gpkg"
    check_inputs(field, national)
    field_care.build(field)
    studies = field / "studies"
    report = studies / "care/summary.json"
    care = json.loads(report.read_text()) | {"edition": EDITION}
    nc.write(report, care)

    tables = cm.inventory(package)
    model = {
        name: cm.rows_from_source(name, studies, tables)
        for name in cm.SOURCES
        if name.startswith("care_")
    }
    model["care_capacity"] = cm.capacity_checks(care)
    with ogr.Open(str(package)) as db:
        for name in (
            "storm_places",
            "water_elevation",
            "water_pressure",
            "radio_sampling",
            "operational_access",
        ):
            model[name] = [f.items() for f in db.GetLayerByName(name)]
    places = model["current_places"] = cm.current(tables, model, package)
    update(package, model)
    cm.write_csv(
        field / "current_places.csv",
        [
            {k: v for k, v in p.items() if k != "xy"}
            | dict(longitude=p["xy"][0], latitude=p["xy"][1])
            for p in places
        ],
    )
    summary = json.loads((FIELD / "summary.json").read_text())
    summary.update(
        release=EDITION,
        hospital={k: sum(p[k] for p in places) for k in summary["hospital"]},
    )
    nc.write(field / "summary.json", summary)
    return summary
