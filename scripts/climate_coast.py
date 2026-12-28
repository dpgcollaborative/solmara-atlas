"""Screen low ground connected to Solmara's ocean at five undated water levels.

Run python -B scripts/climate_coast.py OUTPUT_DIRECTORY in the national QGIS
Python environment. The national grids and current GeoPackage stay read-only.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import shapely as sh

if __package__:
    from . import map_districts
else:
    import map_districts
from osgeo import gdal, ogr
from pyproj import Transformer
from scipy import ndimage as nd

gdal.UseExceptions()
ogr.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
NATIONAL = ROOT / "data/national"
DATABASE = ROOT / "data/current/solmara.gpkg"
LEVELS_CM = (25, 50, 100, 200, 300)
CHANNEL, LAKE, SEA, UNKNOWN = 252, 253, 254, 255
MISSING = -9999


def thresholds(z, water, *, diagonal=False):
    """First tested water level reaching each dry cell over a continuous path."""
    if not np.array_equal(z == MISSING, water == MISSING):
        raise ValueError("Inconsistent elevation and water masks")
    if not np.isfinite(z).all() or not np.isin(water, [MISSING, 0, 1, 2]).all():
        raise ValueError("Invalid terrain or water class")

    # Missing in both national rasters means ocean along the perimeter. Never
    # introduce a second sea source at an isolated interior data gap.
    missing = water == MISSING
    ocean = ~nd.binary_fill_holes(~missing)
    if not ocean.any():
        raise ValueError("Missing ocean boundary")
    codes = np.zeros(z.shape, dtype=np.uint8)
    codes[missing] = UNKNOWN
    codes[ocean] = SEA
    codes[water == 2] = LAKE
    codes[water == 1] = CHANNEL
    path = (water == 0) | (water == 1)
    structure = nd.generate_binary_structure(2, 2 if diagonal else 1)
    for step, cm in enumerate(LEVELS_CM, 1):
        allowed = ocean | (path & (z <= cm / 100))
        connected = nd.binary_propagation(ocean, structure, mask=allowed)
        codes[connected & (codes == 0)] = step
    return codes


def terrain():
    with (
        gdal.Open(str(NATIONAL / "elevation_100m.tif")) as dem,
        gdal.Open(str(NATIONAL / "water_100m.tif")) as surface,
    ):
        gt = dem.GetGeoTransform()
        if (
            gt != surface.GetGeoTransform()
            or gt[2] != 0
            or gt[4] != 0
            or any(
                d.GetSpatialRef().GetAuthorityCode(None) != "4326"
                or d.GetRasterBand(1).GetNoDataValue() != MISSING
                or (d.RasterXSize, d.RasterYSize) != (1441, 1441)
                for d in (dem, surface)
            )
        ):
            raise ValueError("Expected aligned national terrain and water grids")
        return dem.ReadAsArray(), surface.ReadAsArray(), gt, dem.GetProjection()


def origins(db, table, gt, water):
    """Join the containing cell, rounding exact centre ties east or south."""
    layer = db.GetLayerByName(table)
    srid = layer.GetSpatialRef().GetAuthorityCode(None)
    if srid not in ("4326", "32744"):
        raise ValueError(f"Unexpected CRS for {table}")
    convert = Transformer.from_crs(int(srid), 4326, always_xy=True).transform
    seen = set()
    for row in layer:
        key = row["place_id"] if table == "places" else row["id"]
        if not key or key in seen:
            raise ValueError(f"Invalid or duplicate {table} key {key}")
        seen.add(key)
        x, y = convert(*row.geometry().GetPoint_2D())
        i = int(np.floor((y - gt[3]) / gt[5]))
        j = int(np.floor((x - gt[0]) / gt[1]))
        if (
            not (0 <= i < water.shape[0] and 0 <= j < water.shape[1])
            or water[i, j] != 0
        ):
            raise ValueError(f"{table} {key} has no dry national cell")
        yield row, (i, j)


def inventory(gt, water):
    places = {}
    with ogr.Open(str(DATABASE), 0) as db:
        for r, cell in origins(db, "places", gt, water):
            places[r["place_id"]] = dict(
                name=r["name"],
                district_code=r["district_code"],
                commune_code=r["commune_code"],
                residents=r["residents"],
                households=r["households"],
                centre=cell,
                elevation_m=r["elevation_m"],
                homes=[],
                services=[],
            )
        for r, cell in origins(db, "residential_points", gt, water):
            p = places[r["place_id"]]
            if any(r[k] != p[k] for k in ("district_code", "commune_code")):
                raise ValueError(f"Inconsistent residential geography for {r['id']}")
            p["homes"].append((cell, r["residents"], r["households"]))
        for r, cell in origins(db, "services", gt, water):
            p = places[r["settlementId"]]
            if p["district_code"] != r["districtCode"]:
                raise ValueError(f"Inconsistent service geography for {r['id']}")
            p["services"].append((r["id"], r["name"], r["category"], cell))
    for key, p in places.items():
        if (sum(h[1] for h in p["homes"]), sum(h[2] for h in p["homes"])) != (
            p["residents"],
            p["households"],
        ):
            raise ValueError(f"Residential weights do not balance at {key}")
    return places


def write_csv(path, records):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def occupied_cells(directory, places, gt, water, z, codes):
    """Use the same footprint centres as A2. A door can straddle the raster coast."""
    with map_districts.register() as db:
        records = db.execute("""
            SELECT d.place_id, d.id, d.residents, d.households, s.geom,
                   d.elevation_m, d.geom
            FROM doors d JOIN structures s ON d.building_id=s.id AND s.place_id=d.place_id
            WHERE d.residents>0 ORDER BY d.fid
        """).fetchall()
    if len(records) != 251817 or len({r[1] for r in records}) != len(records):
        raise ValueError("Incomplete or duplicate A2 building allocation")
    transform = Transformer.from_crs(32744, 4326, always_xy=True)

    def cells(points):
        x, y = transform.transform(*sh.get_coordinates(points).T)
        i = np.floor((y - gt[3]) / gt[5]).astype(int)
        j = np.floor((x - gt[0]) / gt[1]).astype(int)
        if ((i < 0) | (j < 0) | (i >= z.shape[0]) | (j >= z.shape[1])).any():
            raise ValueError("Address outside the national grid")
        return i, j

    roofs = map_districts.shapes(r[4] for r in records)
    centre = sh.centroid(roofs)
    i, j = cells(centre)
    # A rare L-shaped building has an exterior centroid. A point on its
    # surface must give the same coastal result or needs separate review.
    outside = ~sh.covers(roofs, centre)
    if outside.any():
        ir, jr = cells(sh.point_on_surface(roofs[outside]))
        if (codes[ir, jr] != codes[i[outside], j[outside]]).any():
            raise ValueError("Ambiguous coastal exposure at a concave building")
    if np.any(water[i, j] != 0) or not np.allclose(
        z[i, j], [r[5] for r in records], atol=0.05001, rtol=0
    ):
        raise ValueError("Residential building changed terrain cell or height")
    ei, ej = cells(map_districts.shapes(r[6] for r in records))
    corrections = [
        dict(
            place_id=records[n][0],
            door_id=records[n][1],
            residents=records[n][2],
            entrance_row=ei[n],
            entrance_col=ej[n],
            building_row=i[n],
            building_col=j[n],
            building_elevation_m=records[n][5],
        )
        for n in np.flatnonzero(water[ei, ej] != 0)
    ]
    if corrections:
        write_csv(directory / "shoreline_checks.csv", corrections)
    grouped = {}
    for (place, _, people, households, *_), a, b in zip(
        records, i.tolist(), j.tolist()
    ):
        item = grouped.setdefault((place, a, b), [0, 0, 0])
        item[0] += 1
        item[1] += people
        item[2] += households
    rows = []
    for (key, a, b), (count, n, h) in sorted(grouped.items()):
        places[key].setdefault("residential", []).append(((a, b), n, h))
        rows.append(
            dict(
                place_id=key,
                row=a,
                col=b,
                threshold_code=int(codes[a, b]),
                occupied_doors=count,
                residents=n,
                households=h,
            )
        )
    for k, p in places.items():
        local = p["residential"]
        if (
            sum(h for _, _, h in local) != p["households"]
            or sum(n for _, n, _ in local) != p["residents"]
        ):
            raise ValueError(f"A2 population differs at {k}")
    write_csv(directory / "home_cells.csv", rows)
    return dict(
        occupied_doors=len(records),
        place_cell_pairs=len(rows),
        entrances_on_water_cells=len(corrections),
        exterior_centroids=int(outside.sum()),
    )


def summarize(places, dry, codes, diagonal, z):
    rows, sites, levels = [], [], []
    atlas = np.array([p["elevation_m"] for p in places.values()])
    sampled = np.array([z[p["centre"]] for p in places.values()])
    near = np.minimum(atlas, sampled) <= LEVELS_CM[-1] / 100
    differences = np.abs(atlas[near] - sampled[near])
    comparison = dict(
        scope="Places at or below 3 m in either published or 100 m centre heights. Differences compare two model representations.",
        places=len(differences),
        median_abs_m=round(float(np.median(differences)), 2),
        p95_abs_m=round(float(np.percentile(differences, 95)), 2),
    )
    for step, cm in enumerate(LEVELS_CM, 1):
        selected = (codes > 0) & (codes <= step)
        corners = (diagonal > 0) & (diagonal <= step)
        # A representative origin may straddle a threshold. Check only valid
        # dry samples in the surrounding 3x3, including the origin itself.
        any_dry = nd.maximum_filter(selected, size=3, mode="constant")
        all_dry = ~nd.maximum_filter(dry & ~selected, size=3, mode="constant")
        by_place = []
        for key, p in sorted(places.items()):
            buildings = p["residential"]
            homes = p["homes"]
            screened = [(n, h) for cell, n, h in homes if selected[cell]]
            services = [
                dict(
                    service_id=sid,
                    place_id=key,
                    name=name,
                    category=category,
                    level_cm=cm,
                    screened=int(selected[cell]),
                    all_dry=int(all_dry[cell]),
                    any_dry=int(any_dry[cell]),
                )
                for sid, name, category, cell in sorted(p["services"])
            ]
            sites.extend(services)
            by_place.append(
                dict(
                    place_id=key,
                    name=p["name"],
                    district_code=p["district_code"],
                    commune_code=p["commune_code"],
                    level_cm=cm,
                    residents=p["residents"],
                    households=p["households"],
                    samples=len(homes),
                    home_residents=sum(n for cell, n, _ in buildings if selected[cell]),
                    home_households=sum(
                        h for cell, _, h in buildings if selected[cell]
                    ),
                    home_diagonal=sum(n for cell, n, _ in buildings if corners[cell]),
                    home_all_dry=sum(n for cell, n, _ in buildings if all_dry[cell]),
                    home_any_dry=sum(n for cell, n, _ in buildings if any_dry[cell]),
                    services=len(services),
                    screened_centre=int(selected[p["centre"]]),
                    screened_residents=sum(n for n, _ in screened),
                    screened_households=sum(h for _, h in screened),
                    screened_samples=len(screened),
                    screened_services=sum(s["screened"] for s in services),
                    all_dry_services=sum(s["all_dry"] for s in services),
                    any_dry_services=sum(s["any_dry"] for s in services),
                    all_dry_residents=sum(n for cell, n, _ in homes if all_dry[cell]),
                    any_dry_residents=sum(n for cell, n, _ in homes if any_dry[cell]),
                    diagonal_residents=sum(n for cell, n, _ in homes if corners[cell]),
                )
            )
        rows.extend(by_place)
        levels.append(
            dict(
                level_cm=cm,
                dry_cells=int(selected.sum()),
                diagonal_dry_cells=int(corners.sum()),
                places=len(by_place),
                home_places=sum(r["home_residents"] > 0 for r in by_place),
                screened_places=sum(r["screened_samples"] > 0 for r in by_place),
                screened_centres=sum(r["screened_centre"] for r in by_place),
                centre_height_disagreements=int(
                    np.count_nonzero((atlas <= cm / 100) != (sampled <= cm / 100))
                ),
                **{
                    k: sum(r[k] for r in by_place)
                    for k in (
                        "residents",
                        "households",
                        "samples",
                        "services",
                        "home_residents",
                        "home_households",
                        "home_diagonal",
                        "home_all_dry",
                        "home_any_dry",
                        "screened_residents",
                        "screened_households",
                        "screened_samples",
                        "screened_services",
                        "all_dry_services",
                        "any_dry_services",
                        "all_dry_residents",
                        "any_dry_residents",
                        "diagonal_residents",
                    )
                },
            )
        )
    return rows, sites, levels, comparison


def build(folder: Path):
    directory = folder / "coast"
    directory.mkdir()
    z, water, gt, projection = terrain()
    places = inventory(gt, water)
    codes = thresholds(z, water)
    registration = occupied_cells(directory, places, gt, water, z, codes)
    rows, sites, levels, comparison = summarize(
        places, water == 0, codes, thresholds(z, water, diagonal=True), z
    )
    legend = {
        "0": "Dry, unreached through +300 cm",
        **{
            str(i): f"Dry, first connected at +{cm} cm"
            for i, cm in enumerate(LEVELS_CM, 1)
        },
        "252": "Routed channel",
        "253": "Lake",
        "254": "Ocean",
        "255": "NoData",
    }
    with gdal.GetDriverByName("GTiff").Create(
        str(directory / "threshold_100m.tif"),
        codes.shape[1],
        codes.shape[0],
        1,
        gdal.GDT_Byte,
        options=["TILED=YES", "COMPRESS=DEFLATE"],
    ) as ds:
        ds.SetProjection(projection)
        ds.SetGeoTransform(gt)
        band = ds.GetRasterBand(1)
        band.SetNoDataValue(UNKNOWN)
        band.SetDescription(
            "First ocean-connected level class above fictional mean sea level"
        )
        band.SetMetadata({f"CLASS_{i}": label for i, label in legend.items()})
        band.WriteArray(codes)
    write_csv(directory / "places.csv", rows)
    write_csv(directory / "services.csv", sites)
    summary = dict(
        title="Ocean-connected low ground at undated still-water levels",
        vertical_reference="Centimetres above Solmara fictional mean sea level",
        inputs=[
            "2026.6 elevation_100m and water_100m",
            "2026.7 places, residential_points and services",
            "2026.7-A2 occupied doors and their building footprints",
        ],
        building_checks=registration,
        nominal_cell_area_ha=1,
        coordinates="EPSG:4326",
        height_comparison=comparison,
        legend=legend,
        levels=levels,
        interpretation=[
            "Each level is cumulative. Select one level before summing places or mapped services.",
            "A dry cell must connect to the ocean by shared edges at or below the level. Channels may transmit water. Lakes and interior gaps are barriers.",
            "dry_cells counts connected dry centres. screened_places counts places with at least one screened residential sample. screened_centres tests the place point separately.",
            "Use home_residents and home_households for the building-based result. home_cells holds each place and cell once, with zero-based row and column counted from the north-west. The sample and building totals represent the same people. Never add them.",
            "Residential samples carry neighbourhood weights. Services use the mapped meeting point once per service ID.",
            "The all_dry and any_dry fields test whether all or any dry cells in each 3 by 3 window meet the screen. Windows include the original home sample or service point. These extremes measure placement sensitivity.",
            "The diagonal fields allow corner connections at fixed origins. The centre_height_disagreements count compares height alone at the same place coordinates before testing connectivity.",
            "The 100 m model adds synthetic detail to a 400 m grid. No survey accuracy or centimetre precision is implied.",
            "No dates, event probabilities, flood depths, damage or service failure are assigned. The model omits tides, surge, wave run-up, defences, erosion, drainage and land movement.",
        ],
        evidence=[
            dict(
                url="https://www.ipcc.ch/report/ar6/wg1/chapter/summary-for-policymakers/",
                scope="AR6 WGI B.5.3 gives likely global mean rise by 2100 relative to 1995–2014 of 0.28–0.55 m under SSP1-1.9 and 0.63–1.01 m under SSP5-8.5. The 2 and 3 m levels test higher stress. No global trajectory is assigned to Solmara.",
            ),
            dict(
                url="https://ode.govmu.org/oceanic-data",
                scope="Mauritius reports a typical spring tidal range of about 0.5 m. Tidal range, swell and cyclone waves are distinct from a change in mean level.",
            ),
            dict(
                url="https://www.reunion.developpement-durable.gouv.fr/IMG/pdf/ndp_bras_panon_ppa_mars2024.pdf#page=52",
                scope="Réunion's Bras-Panon study describes local reef and bathymetry effects. Uniform levels cannot reproduce them.",
            ),
        ],
    )
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
