"""Recalculate the C3 climate companion from G2 buildings and A4 occupancy.

Run with QGIS Python and a staged reference folder. The meteorological record,
hydraulic sections and public stops are held fixed. No local walk, indoor
temperature or building damage is inferred from a 100 m cell.
"""

import argparse
from collections import defaultdict
from contextlib import closing
from itertools import groupby
import json
from operator import itemgetter
from pathlib import Path
import shutil
from zipfile import ZipFile

import numpy as np
from osgeo import gdal, ogr
from osgeo_utils.samples import validate_gpkg
import shapely as sh

import climate_coast as coastal
import climate_model as model
from climate_model import csv_rows, read_json, write_json, write_rows
import field_climate as field
from hillside import FIELD, VERSION
import hillside_climate
from map_districts import shapes
import national_catalog as nc
from national_services import layer
import place_setting as terrain
from reference_register import (
    EXPECTED,
    GROWTH,
    NATIONAL as PARENT,
    ADDRESS as OCCUPANCY,
)

SOURCE = FIELD / "climate"
EDITION = "2026.8-C3"
ADDRESS = "addresses/addresses.gpkg"
INPUTS = ("solmara.gpkg", ADDRESS, "terraces/terraces.csv", "terraces/terraces.json")


def addresses(path, digest):
    with closing(nc.read(path)) as db:
        if db.execute("SELECT version,parent,sha256 FROM edition").fetchall() != [
            (OCCUPANCY, PARENT, digest)
        ]:
            raise ValueError("Expected A4 occupancy matching the G2 national geography")
        if dict(
            db.execute(
                "SELECT table_name,srs_id FROM gpkg_geometry_columns WHERE table_name IN ('doors','structures')"
            )
        ) != {"doors": 32744, "structures": 32744}:
            raise ValueError("Expected A4 doors and footprints in EPSG:32744")


def samples(places, rows, gt, water):
    """Keep weights without a dry sample in the denominator and report them separately."""
    for p in places.values():
        p.update(unknown_samples=0, unknown_residents=0, unknown_households=0)
    for key, n, h, x, y in rows:
        p = places[key]
        i = int(np.floor((y - gt[3]) / gt[5]))
        j = int(np.floor((x - gt[0]) / gt[1]))
        if 0 <= i < water.shape[0] and 0 <= j < water.shape[1] and water[i, j] == 0:
            p["homes"].append(((i, j), n, h))
        else:
            p["unknown_samples"] += 1
            p["unknown_residents"] += n
            p["unknown_households"] += h
    for key, p in places.items():
        if (
            sum(n for _, n, _ in p["homes"]) + p["unknown_residents"],
            sum(h for _, _, h in p["homes"]) + p["unknown_households"],
        ) != (p["residents"], p["households"]):
            raise ValueError(f"Unbalanced residential weights at {key}")


def inventory(folder, gt, water):
    """Start with the typed C2 place attributes, verifying each fixed location."""
    with ogr.Open(str(SOURCE / "climate.gpkg")) as prior:
        places = {f["place_id"]: f.items() for f in prior.GetLayerByName("places")}
    refs = {}
    with ogr.Open(str(folder / "solmara.gpkg")) as db:
        for r, cell in coastal.origins(db, "places", gt, water):
            k = r["place_id"]
            p = places[k]
            if any(
                r[v] != p[v]
                for v in (
                    "residents",
                    "households",
                    "name",
                    "commune_code",
                    "district_code",
                    "elevation_m",
                )
            ) or r.geometry().GetPoint_2D() != (p["longitude"], p["latitude"]):
                raise ValueError(f"Changed C2 place {k}")
            refs[k] = dict(p, centre=cell, homes=[], services=[], residential=[])
        if refs.keys() != places.keys():
            raise ValueError("Missing G2 places")
        for r, cell in coastal.origins(db, "services", gt, water):
            refs[r["settlementId"]]["services"].append(
                (r["id"], r["name"], r["category"], cell)
            )
        points = db.GetLayerByName("residential_points")
        if points.GetSpatialRef().GetAuthorityCode(None) != "32744":
            raise ValueError("Unexpected residential sample CRS")
        seen = set()

        def origins():
            for f in points:
                p = refs[f["place_id"]]
                if f["id"] in seen or any(
                    f[k] != p[k] for k in ("district_code", "commune_code")
                ):
                    raise ValueError(f"Invalid origin {f['id']}")
                seen.add(f["id"])
                yield (
                    f["place_id"],
                    f["residents"],
                    f["households"],
                    *terrain.WGS(*f.geometry().GetPoint_2D()),
                )

        samples(refs, origins(), gt, water)
    return places, refs


def matched(path):
    """Pair every occupied A4 door with its G2 footprint, one place at a time."""
    sql = """
        SELECT d.place_id,d.id,d.building_id,d.residents,d.households,d.geom,s.geom{extra}
        FROM doors d JOIN structures s ON d.building_id=s.id AND s.place_id=d.place_id
        WHERE d.residents>0 ORDER BY d.place_id,d.id
    """
    with closing(nc.read(path)) as reg, closing(nc.read(GROWTH)) as growth:
        actual = reg.execute(sql.format(extra=",d.elevation_m"))
        for key, group in groupby(growth.execute(sql.format(extra="")), itemgetter(0)):
            base = list(group)
            rows = actual.fetchmany(len(base))
            # A4 imports both geometries verbatim. Compare the original
            # GeoPackage bytes before decoding any of the paired records.
            if [r[:-1] for r in rows] != base:
                raise ValueError(f"A4 occupancy or geometry differs from G2 at {key}")
            yield key, rows, shapes(r[5] for r in base), shapes(r[6] for r in base)
        if actual.fetchone():
            raise ValueError("Extra occupied A4 doors")


def occupied(folder, places, refs, z, water, gt, codes, review):
    """Use one building centre per occupied door, including shoreline entrances."""
    dem, transform = terrain.grid("elevation")

    def index(points):
        x, y = terrain.WGS(*sh.get_coordinates(points).T)
        i = np.floor((y - gt[3]) / gt[5]).astype(int)
        j = np.floor((x - gt[0]) / gt[1]).astype(int)
        if ((i < 0) | (j < 0) | (i >= z.shape[0]) | (j >= z.shape[1])).any():
            raise ValueError("Building or entrance outside terrain")
        return i, j

    expected = {r["door_id"]: r for r in review}
    cells, exceptions = [], []
    exterior = count = 0
    for key, rows, doors, roofs in matched(folder / ADDRESS):
        p = places[key]
        centre = sh.centroid(roofs)
        i, j = index(centre)
        heights = [r[7] for r in rows]
        if (water[i, j] != 0).any() or not np.allclose(
            z[i, j], heights, rtol=0, atol=0.05001
        ):
            raise ValueError(f"Invalid A4 terrain cell or elevation at {key}")
        outside = ~sh.covers(roofs, centre)
        exterior += int(outside.sum())
        if (
            outside.any()
            and (
                codes[index(sh.point_on_surface(roofs[outside]))]
                != codes[i[outside], j[outside]]
            ).any()
        ):
            raise ValueError(f"Ambiguous exterior centroid at {key}")
        di, dj = index(doors)
        for q in np.flatnonzero(water[di, dj] != 0):
            exceptions.append(
                dict(
                    place_id=key,
                    door_id=rows[q][1],
                    residents=rows[q][3],
                    entrance_row=di[q],
                    entrance_col=dj[q],
                    building_row=i[q],
                    building_col=j[q],
                    building_elevation_m=heights[q],
                )
            )
        groups = defaultdict(lambda: [0, 0, 0])
        for r, a, b in zip(rows, i.tolist(), j.tolist(), strict=True):
            group = groups[a, b]
            group[0] += 1
            group[1] += r[3]
            group[2] += r[4]
        for (a, b), (m, n, h) in sorted(groups.items()):
            refs[key]["residential"].append(((a, b), n, h))
            cells.append(
                dict(
                    place_id=key,
                    row=a,
                    col=b,
                    threshold_code=int(codes[a, b]),
                    occupied_doors=m,
                    residents=n,
                    households=h,
                )
            )
        count += len(rows)
        weights = np.array([r[3] for r in rows])
        if (weights.sum(), sum(r[4] for r in rows)) != (
            p["residents"],
            p["households"],
        ):
            raise ValueError(f"Unbalanced occupied homes at {key}")
        p["home_p10_m"], p["home_p50_m"], p["home_p90_m"] = terrain.levels(
            heights, weights
        )
        grades = terrain.grades(centre, dem, transform)
        steep, unknown = terrain.screen(grades)
        p.update(
            terrain_review_people=int(weights[steep].sum()),
            terrain_unknown_people=int(weights[unknown].sum()),
        )
        for q in np.flatnonzero(steep):
            r = rows[q]
            pad = expected.pop(r[1], None)
            if (
                not pad
                or (pad["place_id"], pad["building_id"], int(pad["residents"]))
                != (key, r[2], r[3])
                or any(
                    round(float(value), 4) != float(pad[f"grade_{span}m_pct"])
                    for span, value in zip(terrain.SPANS, grades[q], strict=True)
                )
            ):
                raise ValueError(f"Unmatched steep G2 site {r[1]}")
    if expected or count != 251817 or any(not p["residential"] for p in refs.values()):
        raise ValueError("Incomplete G2 residential or terrace inventory")
    if len(exceptions) != 3:
        raise ValueError("Changed shoreline entrance inventory")
    coast = folder / "climate/coast"
    coastal.write_csv(coast / "home_cells.csv", cells)
    coastal.write_csv(coast / "shoreline_checks.csv", exceptions)
    return dict(
        occupied_doors=count,
        place_cell_pairs=len(cells),
        entrances_on_water_cells=len(exceptions),
        exterior_centroids=exterior,
    )


def exposure(folder, places, refs, z, water, gt, review):
    out = folder / "climate"
    with gdal.Open(str(out / "coast/threshold_100m.tif")) as src:
        codes = src.ReadAsArray()
        if src.GetGeoTransform() != gt or not np.array_equal(
            codes, coastal.thresholds(z, water)
        ):
            raise ValueError("Changed coastal surface")
    counts = occupied(folder, places, refs, z, water, gt, codes, review)
    observations, sites, levels, comparison = coastal.summarize(
        refs, water == 0, codes, coastal.thresholds(z, water, diagonal=True), z
    )
    unknown = ("unknown_samples", "unknown_residents", "unknown_households")
    for row in observations:
        key = row["place_id"]
        row.update({name: refs[key][name] for name in unknown})
        row["samples"] += row["unknown_samples"]
        if row["level_cm"] == 100:
            places[key].update(
                coast_1m=row["home_residents"],
                coast_samples_1m=row["screened_residents"],
                sample_unknown_residents=row["unknown_residents"],
            )
    for row in levels:
        row.update({name: sum(p[name] for p in refs.values()) for name in unknown})
        row["samples"] += row["unknown_samples"]
    coastal.write_csv(out / "coast/places.csv", observations)
    coastal.write_csv(out / "coast/services.csv", sites)
    coast = read_json(SOURCE / "coast/summary.json")
    coast["inputs"][1:] = [
        f"{PARENT} places, residential_points and services",
        f"{OCCUPANCY} occupied doors matched to G2 building footprints",
    ]
    coast.update(
        building_checks=counts,
        levels=levels,
        height_comparison=comparison,
        service_check=dict(
            cases=len(sites),
            changed_cells=[],
            changed_flags=0,
            compared_with=field.EDITION,
        ),
    )
    if csv_rows(out / "coast/services.csv") != csv_rows(SOURCE / "coast/services.csv"):
        raise ValueError("Changed service screen since C2")
    coast["interpretation"].append(
        "Weighted origins outside dry cells are counted in unknown_samples, unknown_residents and unknown_households. Only covered points contribute to screened_residents. Every occupied building has a dry cell."
    )
    write_json(out / "coast/summary.json", coast)
    return observations, levels


def weather(out, places, z, water, gt):
    """Reuse the matched-model calculation and its unrounded seasonal multipliers."""
    observations, changes, _ = model.inputs()
    wet, dry, land, weights = model.field(z, water, gt)
    area = weights * land
    coords = [(p["longitude"], p["latitude"]) for p in places]
    national, history = model.regional(
        observations,
        z,
        gt,
        wet,
        dry,
        lambda a: float((a * area).sum() / area.sum()),
        model.LAPSE * z.astype(float),
        lambda grid: model.storm.sample(grid, gt, coords),
    )
    homes, cells = model.residence(
        out, places, observations[14:34].mean(axis=0), z, wet, dry
    )
    cases = model.tables(out, places, history, changes, national, homes)
    if cases != read_json(SOURCE / "summary.json")["cases"] or any(
        nc.sha(SOURCE / name) != nc.sha(out / name)
        for name in ("monthly.csv", "annual.csv", "normals.csv", "history.csv.gz")
    ):
        raise ValueError("C2 place or land climate changed")
    return cells


def geodata(out, places, sites, cells, gt, review):
    path = out / "climate.gpkg"
    with (
        ogr.Open(str(out.parent / "solmara.gpkg")) as parent,
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        db.CopyLayer(parent.GetLayerByName("islands"), "islands")
        crs = parent.GetLayerByName("places").GetSpatialRef()
        model.spatial_table(db, crs, "places", places, "place_id")
        model.spatial_table(db, crs, "service_sites", sites, "service_id")
        model.spatial_table(db, crs, "home_grid", list(cells.values()), None, gt)
        model.component_tables(out, db)
        for r in review:
            for k, v in r.items():
                if k.endswith(("_pct", "_m")) and v is not None:
                    r[k] = float(v)
                elif k in ("residents", "steps"):
                    r[k] = int(v)
        layer(
            db,
            "terrain_review",
            "Original sustained slopes and S1 terrace levels. Join on building_id.",
            review,
        )
    errors = validate_gpkg.check(
        str(path), abort_at_first_error=False, extra_checks=True, warning_as_error=True
    )
    if errors:
        raise ValueError(str(errors[:3]))


def visuals(out, places, cells, observations, levels, storms):
    # The sealed public network, weather surfaces and storm stops have been
    # checked independently. Replace all occupied-location fields together.
    marker = '<script id="data" type="application/json">'
    head, payload = (SOURCE / "Climate.html").read_text().split(marker)
    data, tail = payload.split("</script>", 1)
    view = json.loads(data)
    view.update(
        edition=EDITION,
        storms=storms,
        coast={r["level_cm"]: r for r in levels},
        home_cells=sorted((j, i, r["threshold_code"]) for (i, j), r in cells.items()),
    )
    for p in places:
        view["places"][p["place_id"]]["homes"] = [
            p[f"home_p{q}_m"] for q in (10, 50, 90)
        ]
    for r in observations:
        view["places"][r["place_id"]]["coast"][str(r["level_cm"])] = [
            r[k]
            for k in (
                "home_residents",
                "home_households",
                "screened_services",
                "home_all_dry",
                "home_any_dry",
                "screened_residents",
                "screened_centre",
                "unknown_residents",
            )
        ]
    for r in csv_rows(out / "residential.csv"):
        key = r["area_id"]
        area = view["all"] if key == "XS" else view["places"][key]
        area["residential"][r["case"]] = [float(r[k]) for k in model.MEASURES]
    encoded = json.dumps(
        view, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    head = (
        head.replace(field.EDITION, EDITION)
        .replace(
            "their occupied buildings.",
            "their occupied G2 buildings. Weighted points are a separate comparison for the same population.",
        )
        .replace(
            "Both ferries pause.",
            "Travel starts at public stops and excludes the walk from home. Both ferries pause.",
        )
    )
    tail = tail.replace("16,326 points", f"{levels[0]['samples']:,} points")
    if levels[0]["unknown_samples"]:
        tail = tail.replace(
            "Residents using neighbourhood samples",
            "Low-ground estimate from covered samples",
        ).replace(
            'el("Low-ground estimate from covered samples",fmt(s[5]))',
            'el("Low-ground estimate from covered samples",fmt(s[5]))+el("Residents without sample coverage",fmt(world?c.unknown_residents:s[7]))',
        )
    (out / "Climate.html").write_text(head + marker + encoded + "</script>" + tail)
    old = read_json(SOURCE / "coast/summary.json")["levels"]

    def subtitle(rows):
        value = next(r["home_residents"] for r in rows if r["level_cm"] == 100)
        return f"{value:,} residents".encode()

    with (
        ZipFile(SOURCE / "Climate.qgz") as src,
        ZipFile(out / "Climate.qgz", "w") as dst,
    ):
        for entry in src.infolist():
            raw = src.read(entry)
            if entry.filename.endswith(".qgs"):
                if subtitle(old) not in raw:
                    raise ValueError("Missing QGIS coastal total")
                raw = raw.replace(subtitle(old), subtitle(levels))
            dst.writestr(entry, raw)


def build(folder):
    folder = Path(folder).resolve()
    out = folder / "climate"
    if out.exists():
        raise FileExistsError(out)
    if nc.sha(GROWTH) != EXPECTED:
        raise ValueError("Expected the sealed national G2 plans")
    inputs = {k: nc.sha(folder / k) for k in INPUTS}
    addresses(folder / ADDRESS, inputs["solmara.gpkg"])
    field.verify(FIELD)
    catalog = read_json(SOURCE / "catalog.json")
    review = csv_rows(SOURCE / "terrain_review.csv")
    hillside_climate._review(folder, review)
    with closing(nc.read(folder / ADDRESS)) as db:
        for pad in review:
            pair = db.execute(
                "SELECT place_id,door_id FROM walks WHERE id=?", (pad["walk_id"],)
            ).fetchall()
            if pair != [(pad["place_id"], pad["door_id"])]:
                raise ValueError(f"Unmatched A4 terrace walk {pad['walk_id']}")
    z, water, gt, _ = coastal.terrain()
    places, refs = inventory(folder, gt, water)
    out.mkdir()
    for name in catalog["files"]:
        if name in {
            "climate.gpkg",
            "coast/places.csv",
            "coast/services.csv",
            "coast/home_cells.csv",
            "coast/shoreline_checks.csv",
        }:
            continue
        (out / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(SOURCE / name, out / name)
    write_rows(out / "terrain_review.csv", review)
    observations, levels = exposure(folder, places, refs, z, water, gt, review)
    sites, storms = field._storm(folder, out, read_json(FIELD / "summary.json"))
    if any(
        nc.sha(out / name) != nc.sha(SOURCE / name)
        for name in ("storms/hospital.csv", "service_sites.csv")
    ):
        raise ValueError("Services or public-stop journeys have changed since C2")
    storms.update(edition=EDITION, parent=PARENT)
    write_json(out / "storms/summary.json", storms)
    records = list(places.values())
    write_rows(out / "places.csv", records)
    cells = weather(out, records, z, water, gt)
    geodata(out, records, sites, cells, gt, review)
    visuals(out, records, cells, observations, levels, storms)
    tool = out / "climate_grid.py"
    tool.write_text(tool.read_text().replace(field.EDITION, EDITION))
    for name in catalog["grids"]:
        with gdal.Open(str(out / name), gdal.GA_Update) as grid:
            grid.SetMetadataItem("edition", EDITION)
    identity = dict(
        edition=EDITION, parent=PARENT, occupancy=OCCUPANCY, site_revision=VERSION
    )
    summary = read_json(SOURCE / "summary.json")
    summary.update(identity)
    summary["terrain"].update(
        split_sites=sum(r["platforms"] == 2 for r in review),
        unknown_residents=sum(p["terrain_unknown_people"] for p in records),
        interpretation=(
            "The 100 m terrain cannot resolve a terrace. Join terrain_review to S1 pads "
            "by building_id. Steps count exterior risers between the door and gate. "
            "For the current route, distance and grade, join walk_id to walks/effective.csv.gz "
            "in the G2 national folder. Public-stop hospital scenarios omit this walk."
        ),
    )
    write_json(out / "summary.json", summary)
    catalog.update(
        **identity,
        inputs=inputs,
        growth_sha256=EXPECTED,
        source_manifest_sha256=nc.sha(SOURCE / "SHA256SUMS"),
        description="Fictional scenarios at G2 occupied building centres. The C2 weather, terrain and public stops remain fixed. Input paths start at the national folder.",
    )
    write_json(out / "catalog.json", catalog)
    nc.seal(out, [out / k for k in [*catalog["files"], "catalog.json"]])
    return dict(
        edition=EDITION,
        products=verify(folder),
        home_cells=len(cells),
        coast_1m=sum(p["coast_1m"] for p in records),
        pads=len(review),
        service_sites=len(sites),
        journeys=len(csv_rows(out / "storms/hospital.csv")),
    )


def verify(folder):
    folder = Path(folder).resolve()
    out = folder / "climate"
    catalog = read_json(out / "catalog.json")
    if (
        catalog["edition"],
        catalog["parent"],
        catalog["occupancy"],
        catalog["site_revision"],
        catalog["growth_sha256"],
    ) != (EDITION, PARENT, OCCUPANCY, VERSION, EXPECTED) or set(
        catalog["inputs"]
    ) != set(INPUTS):
        raise ValueError("Mixed reference climate editions")
    nc.validate_sources(folder, catalog["inputs"])
    checked = nc.check_files(out)
    if {p.relative_to(out).as_posix() for p in checked} != set(catalog["files"]) | {
        "catalog.json"
    }:
        raise ValueError("Incomplete reference climate archive")
    return len(checked)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    print((verify if args.verify else build)(args.folder))
