"""Build a self-contained climate study and verify its links to the national atlas."""

import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile

import climate_grid
import climate_model as model
import climate_view
import national_catalog as nc
import study_catalog

ROOT = nc.ROOT
FROZEN = [
    "data/current/catalog.json",
    "data/addresses/addresses.gpkg",
    "data/national/slope_100m.tif",
    "scripts/place_setting.py",
    "scripts/map_districts.py",
    "data/current/solmara.gpkg",
    "data/national/catalog.json",
    "data/national/elevation_100m.tif",
    "data/national/water_100m.tif",
    "data/national/flow_direction_100m.tif",
    "data/national/contributing_area_100m.tif",
    "data/current/summary.json",
    "data/studies/runoff/cover.tif",
    "data/studies/runoff/audit.json",
    "scripts/storm_runoff.py",
    "scripts/national_services.py",
    "scripts/national_transport.py",
    "scripts/climate_view.html",
    *[
        f"scripts/climate_{k}.py"
        for k in ("atlas", "model", "coast", "event", "view", "project", "grid")
    ],
    *[
        (model.SOURCES / name).relative_to(ROOT).as_posix()
        for name in (
            "sources.json",
            "power.json",
            "ouani.json",
            "fomboni.json",
            "dzaoudzi.json",
            "past.json",
            "future.json",
            "annual.json",
            "yearbase.json",
        )
    ],
]


def inventory(folder):
    return {
        str(p.relative_to(folder))
        for p in folder.rglob("*")
        if p.is_file() and p != folder / "SHA256SUMS"
    }


def verify(folder):
    products = nc.check_files(folder)
    catalog = model.read_json(folder / "catalog.json")
    required = set(catalog["files"]) | {"catalog.json"}
    if {str(p.relative_to(folder.resolve())) for p in products} != required:
        raise ValueError("Incomplete manifest")
    if (
        catalog["parent"] != study_catalog.RELEASE
        or catalog["edition"] != model.EDITION
    ):
        raise ValueError("Mixed geography editions")
    if set(catalog["inputs"]) != set(FROZEN):
        raise ValueError("Climate source inventory changed")
    nc.validate_sources(ROOT, catalog["inputs"])
    if (
        not {
            "Climate.html",
            "Climate.qgz",
            "climate.gpkg",
            "history.csv.gz",
            "national.csv",
            "storms/hospital.csv",
            "coast/threshold_100m.tif",
            "coast/home_cells.csv",
            "terrain_review.csv",
            "service_sites.csv",
            "residential.csv",
            "climate_grid.py",
        }
        <= required
    ):
        raise ValueError("Missing climate products")
    with closing(
        sqlite3.connect(
            (folder / "climate.gpkg").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Climate database integrity failed")
        if db.execute(
            "select count(*),sum(residents),sum(households) from places"
        ).fetchone() != (415, 1318200, 313233):
            raise ValueError("Geography changed")
        if db.execute(
            'select count(*) from monthly m join annual a using(place_id,"case") join places p using(place_id)'
        ).fetchone() != (44820,):
            raise ValueError(
                "Monthly records do not join to places and annual scenarios"
            )
        if db.execute(
            "SELECT COUNT(*), SUM(households), SUM(residents) FROM home_grid"
        ).fetchone() != (25604, 313233, 1318200):
            raise ValueError("Population grid does not match the national totals")
        if db.execute(
            "SELECT COUNT(*) FROM service_sites s JOIN places p USING(place_id)"
        ).fetchone() != (70,):
            raise ValueError("Service site missing from geography")
    return len(products)


def build(folder):
    if folder.exists():
        raise FileExistsError(folder)
    from climate_project import build as project

    inputs = {k: nc.sha(ROOT / k) for k in FROZEN}
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "study"
        model.build(stage)
        climate_view.build(stage)
        shutil.copyfile(ROOT / "scripts/climate_grid.py", stage / "climate_grid.py")
        (stage / "projections").mkdir()
        grids = {}
        for key in ("ssp245_2040", "ssp585_2080"):
            for variable in ("temp_c", "dry_mm"):
                filename = f"projections/{key}_{variable}.tif"
                climate_grid.build(
                    stage, key, variable, stage / filename, stat="median"
                )
                grids[filename] = dict(case=key, variable=variable, stat="median")
        # QGIS unregisters the GDAL drivers on exit. Finish raster work first.
        project(stage)
        products = sorted(inventory(stage))
        catalog = dict(
            edition=model.EDITION,
            parent=study_catalog.RELEASE,
            description="A fictional climate study at fixed population, infrastructure and terrain.",
            historical_replay="1981-2024",
            normal="1991-2020",
            projection_reference="1995-2014",
            projections=model.PERIODS,
            weather="NASA POWER MERRA-2 · four cells in the Comoros archipelago",
            model_changes="World Bank CCKP · COM · matched CMIP6 monthly climatologies · r1i1p1f1",
            hazards="Undated water levels and storm intensities are independent tests.",
            population_at="2026-01-01",
            occupancy="2026.7-A2",
            spatial_reference="EPSG:4326",
            vertical_reference="Solmara mean sea level, synthetic",
            grids=grids,
            inputs=inputs,
            files=products,
        )
        model.write_json(stage / "catalog.json", catalog)
        nc.seal(stage, [stage / k for k in [*products, "catalog.json"]])
        verify(stage)
        shutil.copytree(stage, folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "verify"])
    cli.add_argument("folder", type=Path)
    opt = cli.parse_args()
    if opt.command == "build":
        build(opt.folder)
    print(f"Verified {verify(opt.folder)} climate products and their national inputs.")
