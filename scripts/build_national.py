"""Build the national analysis snapshot with QGIS Python, writing a fresh directory.

Use --check to run the entire build and all validations without installing.
By default the build refuses to replace an existing directory. To refresh
the checked-in snapshot use --update, which only replaces named products.
"""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from osgeo import gdal, ogr
from osgeo_utils.samples import validate_gpkg

import national_catalog as nc
from national_services import build_services, layer, read_csv, RUNS, CLASSES

ROOT = nc.ROOT
BASE = nc.PHYSICAL
TARGET = ROOT / "data/national"


def run(script, *args):
    print(script, flush=True)
    subprocess.run(
        [sys.executable, "-B", str(ROOT / script), *args],
        check=True,
        cwd=ROOT,
        env={**os.environ, "GDAL_PAM_ENABLED": "NO", "OGR_SQLITE_JOURNAL": "DELETE"},
    )


def source_digests():
    names = ["data/" + name for name in nc.INPUTS]
    names += ["data/geography/" + name.name for name in sorted(BASE.glob("*.tif"))]
    names += [
        "scripts/" + n.name for n in sorted((ROOT / "scripts").glob("national_*.py"))
    ]
    names += [
        "scripts/build_national.py",
        "scripts/terrain_project.py",
        "scripts/build_qgis.py",
        "scripts/build_travel.py",
        "scripts/national_explorer.html",
        "scripts/national_relief.html",
        "miniature/vendor/three/three.min.js",
        "miniature/vendor/three/LICENSE",
        "data/country/land-palette.json",
        "data/country/facility-travel.csv",
    ]
    return {f: nc.sha(ROOT / f) for f in names}


def base_model(directory, work):
    nc.start(directory)
    package = directory / "national.gpkg"
    parent = json.loads((BASE / "catalog.json").read_text())
    if parent["version"] != "2026.5" or parent["baseline"] != nc.DATE:
        raise ValueError(
            "Check the new parent geography and date before deriving a release"
        )
    with ogr.Open(str(package), 1) as db:
        for stem in ("transport", "homes"):
            metadata = json.loads((work / (stem + ".json")).read_text())
            with ogr.Open(str(work / (stem + ".gpkg"))) as other:
                for table in other:
                    name = table.GetName()
                    if db.GetLayerByName(name) is not None:
                        raise ValueError(f"Layer collision {name}")
                    description = metadata["layers"][name]
                    copy = db.CopyLayer(
                        table, name, options=["DESCRIPTION=" + description]
                    )
                    if copy.GetFeatureCount() != metadata["counts"][name]:
                        raise ValueError(f"Incomplete import {name}")
        with (work / "basin_crosswalk.csv").open(encoding="utf8") as stream:
            rows = [
                dict(
                    id=r["outlet_100m"] + "/" + (r["basin_id"] or "sea"),
                    outlet_100m=int(r["outlet_100m"]),
                    basin_id=r["basin_id"] or None,
                    cells=int(r["count"]),
                    shared_dry=int(r["shared_dry_count"]),
                )
                for r in csv.DictReader(stream)
            ]
        layer(
            db,
            "basin_crosswalk",
            "Fine outlet to parent basin overlap. Cells are nominal 100 m samples. A blank parent is offshore.",
            rows,
        )
        layer(
            db,
            "institutions",
            "Operators and public bodies from the national directory.",
            [
                dict(id=r["code"], name=r["name"], kind=r["kind"], role=r["role"])
                for r in read_csv("country/institutions.csv")
            ],
        )
    terrain = json.loads((work / "terrain.json").read_text())
    grids = {
        n + ".tif": v["description"] + " · 400 m reference"
        for n, v in parent["grids"].items()
    }
    for key in grids:
        shutil.copyfile(BASE / key, directory / key)
    for key in [
        *terrain["grids"],
        "basin_crosswalk.csv",
        "terrain.json",
        "homes.json",
        "transport.json",
    ]:
        shutil.copyfile(work / key, directory / key)
    results = build_services(directory)
    nc.index(package)
    nc.validate_links(package, nc.LINKS)
    return grids | terrain["grids"] | {
        "visibility.tif": "Visible masts at 1.5 m, projected 100 m cells, sea 255"
    }, results


def comparison_layers(directory):
    """Keep alternatives queryable, with their own keys outside the service register."""
    candidates = json.loads((directory / "planning.geojson").read_text())["features"]
    planning = json.loads((directory / "planning.json").read_text())
    points = [
        dict(
            id=f["properties"]["place_id"],
            xy=f["geometry"]["coordinates"],
            name=f["properties"]["name"],
            district_code=f["properties"]["district_code"],
            min_time=int(f["properties"]["min_time"]),
            max_60=int(f["properties"]["max_60"]),
            status="hypothetical",
        )
        for f in candidates
    ]
    travel = [
        dict(id=f"{k}/{plan}/{run}", place_id=k, plan=plan, scenario=run, **trip)
        for k, place in planning["places"].items()
        for plan in ("min_time", "max_60")
        for run, trip in place[plan].items()
    ]
    walks, lines = [], []
    with (directory / "walk.csv").open(encoding="utf8") as stream:
        for record in csv.DictReader(stream):
            origin = record["id"]
            key = origin + "/" + record["season"]
            attrs = dict(
                id=key,
                origin_id=origin,
                season=record["season"],
                place_id=record["place_id"],
            )
            walks.append(
                dict(
                    **attrs,
                    residents=int(record["residents"]),
                    households=int(record["households"]),
                    status=record["status"],
                    hospital=record["hospital"] or None,
                    edge_id=record["edge_id"] or None,
                    via_node=record["via_node"] or None,
                    **{
                        name: float(record[name]) if record[name] else None
                        for name in [
                            "anchor_min",
                            "minutes",
                            "walk_min",
                            "walk_m",
                            "fraction",
                            "relief_m",
                        ]
                    },
                )
            )
            if record["walk_wkt"]:
                points_on_line = ogr.CreateGeometryFromWkt(
                    record["walk_wkt"]
                ).GetPoints()
                lines.append(dict(**attrs, xy=[xy[:2] for xy in points_on_line]))
    path = directory / "national.gpkg"
    with ogr.Open(str(path), 1) as db:
        layer(
            db,
            "hospital_candidates",
            "Hypothetical hospital locations at eligible settlement centres, by allocation strategy.",
            points,
            ogr.wkbPoint,
        )
        layer(
            db,
            "planning_access",
            "Optional 14-hospital scenarios. Destination is a named service or a hypothetical place ID.",
            travel,
        )
        layer(
            db,
            "walk_access",
            "Weighted residential access estimates. Select one season before aggregation.",
            walks,
        )
        layer(
            db,
            "walk_paths",
            "Inferred walks to the public network. Only estimated approaches have geometries.",
            lines,
            ogr.wkbLineString,
            32744,
        )
    nc.index(path)
    nc.validate_links(path, nc.LINKS)


def catalogue(directory, grids, inputs):
    package = directory / "national.gpkg"
    data = nc.describe(package)
    if any(not entry["description"] for entry in data.values()):
        raise ValueError("Every dataset needs a description")
    # Owners are fictional data stewards, distinct from the methods
    # (authored, reconstructed or simulated) used to create each layer.
    home = json.loads((directory / "homes.json").read_text())["layers"]

    def origin(name):
        if name in nc.KEYS:
            return "data/geography/solmara.gpkg", "2026.5"
        if name in home:
            return "scripts/national_homes.py", nc.RELEASE
        if name.startswith("net_"):
            return "scripts/national_transport.py", nc.RELEASE
        if name in ("walk_access", "walk_paths"):
            return "scripts/national_walk.py", nc.RELEASE
        if name in ("hospital_candidates", "planning_access"):
            return "scripts/national_planning.py", nc.RELEASE
        if name == "basin_crosswalk":
            return "scripts/national_terrain.py", nc.RELEASE
        if name == "institutions":
            return "data/country/institutions.csv", nc.RELEASE
        return "scripts/national_services.py", nc.RELEASE

    def owner(name):
        if name in ("residential_points", "district_supply"):
            return "SSO"
        if name in ("facility_supply", "services"):
            return "site operator"
        if name in ("masts", "tower_supply"):
            return "STEL / LUMA"
        if name.startswith("utility") or name == "availability":
            return "SE / SW / STEL"
        return "GEO"

    inventory = [
        dict(
            id=n,
            key_column=row["key"],
            features=row["count"],
            description=row["description"],
            revision=nc.RELEASE,
            valid_on=nc.DATE,
            steward=owner(n),
            source=origin(n)[0],
            source_revision=origin(n)[1],
            digest=row["sha256"],
        )
        for n, row in data.items()
    ]
    links = [
        dict(
            id=f,
            target=t.rstrip("?"),
            target_key=nc.KEYS.get(t.rstrip("?"), "id"),
            optional=int(t.endswith("?")),
        )
        for f, t in sorted(nc.LINKS.items())
    ]
    with ogr.Open(str(package), 1) as db:
        layer(
            db,
            "model_layers",
            "Dataset register with natural keys, fictional stewards, source and semantic digest.",
            inventory,
        )
        layer(
            db,
            "model_links",
            "Validated relationships. The ID is source layer and field. Optional permits blank values.",
            links,
        )
        layer(
            db,
            "model_releases",
            "Release and supersession lineage. The reference date is common to all revisions.",
            [
                dict(
                    id="2026.4",
                    parent=None,
                    valid_on=nc.DATE,
                    scope="Administrative boundaries and demographic baseline",
                ),
                dict(
                    id="2026.5",
                    parent="2026.4",
                    valid_on=nc.DATE,
                    scope="Named drainage, relief and story routes",
                ),
                dict(
                    id=nc.RELEASE,
                    parent="2026.5",
                    valid_on=nc.DATE,
                    scope="National analysis and simulation",
                ),
            ],
        )
        layer(
            db,
            "model_inputs",
            "Source resource checksums at build time.",
            [dict(id=k, sha256=v) for k, v in sorted(inputs.items())],
        )
    rasters = {}
    for filename, desc in sorted(grids.items()):
        with gdal.Open(str(directory / filename)) as ds:
            band = ds.GetRasterBand(1)
            rasters[filename] = dict(
                description=desc,
                crs="EPSG:" + ds.GetSpatialRef().GetAuthorityCode(None),
                size=[ds.RasterXSize, ds.RasterYSize],
                transform=ds.GetGeoTransform(),
                nodata=band.GetNoDataValue(),
                datatype=gdal.GetDataTypeName(band.DataType),
            )
    nc.write(
        directory / "catalog.json",
        dict(
            title="Solmara national model",
            release=nc.RELEASE,
            reference_date=nc.DATE,
            source_geography="2026.5",
            administrative_revision="solmara-context-2026.4",
            status="Synthetic data for demonstrations and analysis",
            geometry="Preserve each layer CRS. Measure locally in EPSG:32744.",
            vertical_reference="Fictional mean sea level in metres",
            layers=data,
            grids=rasters,
            inputs=inputs,
            joins=nc.LINKS,
            scenarios={
                k: dict(mode=m, season=s, closures=c) for k, (m, s, c) in RUNS.items()
            },
            services={k: sorted(v) if v else ["shelter=1"] for k, v in CLASSES.items()},
        ),
    )
    if errors := validate_gpkg.check(
        str(package),
        abort_at_first_error=False,
        extra_checks=True,
        warning_as_error=True,
    ):
        raise ValueError(errors[:4])


def combine(directory, work, inputs):
    grids, results = base_model(directory, work)
    for part in ("planning", "walk"):
        run(f"scripts/national_{part}.py", directory)
        run(f"tests/national_{part}.py", directory)
    comparison_layers(directory)
    catalogue(directory, grids, inputs)
    nc.write(directory / "analysis.json", results)
    run("scripts/national_analysis.py", directory)
    run("scripts/national_explorer.py", directory)
    run("scripts/national_relief.py", directory)
    run("tests/national_relief.py", directory)
    run("scripts/national_project.py", directory)


def stage(work, directory, views=None):
    if not __debug__:
        raise ValueError("Run without -O so validation checks remain active")
    inputs = source_digests()
    for part in ("terrain", "transport", "homes"):
        params = [work]
        if part == "homes":
            params += ["--terrain", work, "--transport", work / "transport.gpkg"]
        run(f"scripts/national_{part}.py", *params)
        run(f"tests/national_{part}.py", *params)
    combine(directory, work, inputs)
    run("tests/national_project.py", directory, *(["--views", views] if views else []))
    nc.validate_sources(ROOT, inputs)
    nc.seal(
        directory,
        [
            f
            for f in directory.iterdir()
            if f.suffix
            in {".gpkg", ".tif", ".csv", ".json", ".qgz", ".geojson", ".html"}
        ],
    )
    for key in ("model", "services", "impact", "analysis"):
        run(f"tests/national_{key}.py", directory)


def install(directory, target, update):
    if target.exists() and not update:
        raise FileExistsError(
            "Choose a new directory, or use --update on the national snapshot"
        )
    if target.exists() and (
        not (target / "catalog.json").exists() or target.resolve() != TARGET.resolve()
    ):
        raise ValueError("Refresh only the managed national snapshot")
    # A busy GIS file must abort the entire update, including HTML and
    # manifests that sort ahead of the database.
    for suffix in ("-wal", "-shm", "-journal"):
        if (target / ("national.gpkg" + suffix)).exists():
            raise ValueError("Close the national GeoPackage before updating")
    nc.verify(directory)
    if target.exists():
        nc.check_files(target)
    target.mkdir(parents=True, exist_ok=True)
    files = [
        f for f in sorted(nc.check_files(directory)) if f.parent == directory.resolve()
    ]
    # Transfer everything before installing any part. On this filesystem
    # each rename is atomic. Consumers can verify the manifest, written last.
    with tempfile.TemporaryDirectory(dir=target.parent) as spool:
        staged = []
        for f in [*files, directory / "SHA256SUMS"]:
            output = target / f.name
            if output.is_file() and nc.sha(output) == nc.sha(f):
                continue
            draft = Path(spool) / f.name
            shutil.copy(f, draft)
            if nc.sha(draft) != nc.sha(f):
                raise ValueError("Transfer failed for " + f.name)
            staged.append((draft, output))
        for draft, output in staged:
            os.replace(draft, output)
    print(f"Verified {nc.verify(target)} files in {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, nargs="?", default=TARGET)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--update", action="store_true")
    parser.add_argument("--views", type=Path)
    opt = parser.parse_args()
    ogr.UseExceptions()
    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    if not opt.check and opt.target.exists() and not opt.update:
        parser.error("Existing target. Use --check, --update or a new directory.")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        result = work / "release"
        stage(work, result, opt.views.resolve() if opt.views else None)
        if not opt.check:
            install(result, opt.target.resolve(), opt.update)
        print("Validated national model", nc.RELEASE)
