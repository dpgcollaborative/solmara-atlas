"""Export the G2 Marindi cropland inventory independently of any farm assignment."""

from collections import Counter, defaultdict
from contextlib import closing
import json
import math

import numpy as np
from osgeo import gdal
from pyproj import Transformer
import shapely as sh

from map_districts import shapes
from population_households import G2, open_db, read_csv, write_csv, write_json
from reference_release import check_pointer, check_versions, digest, read

UTM = Transformer.from_crs(4326, 32744, always_xy=True).transform
WGS = Transformer.from_crs(32744, 4326, always_xy=True).transform
GRIDS = {
    "elevation_m": "basemaps/elevation_100m.tif",
    **{k: f"climate/baseline_{k}.tif" for k in ("rain_mm", "dry_mm", "temp_c")},
}
RIVERSIDE = "NAGDI-PARCEL-000006"
CHECKS = ("water", "road", "building", "lot", "lane", "walk", "shelter", "built_up")


def verify(data):
    check_pointer(read(data / "atlas.json"), G2)
    root = data / "reference"
    manifest = root / "SHA256SUMS"
    if digest(manifest) != G2:
        raise ValueError("Agriculture requires the sealed G2 reference")
    hashes = set(manifest.read_text().splitlines())
    for name in (
        "reference.json",
        "solmara.gpkg",
        "addresses/addresses.gpkg",
        "addresses/housing.gpkg",
        *GRIDS.values(),
    ):
        if f"{digest(root / name)}  {name}" not in hashes:
            raise ValueError(f"G2 source changed: {name}")
    check_versions(read(root / "reference.json"))
    return root


def project(geometries):
    return sh.transform(geometries, UTM, interleaved=False)


def layer(db, sql):
    return project(shapes(r[0] for r in db.execute("SELECT geom FROM " + sql)))


def fields(db, country):
    """Match both copies by ID and verify geometry before any spatial join."""
    features = read(country / "farmland.geojson")["features"]
    source = {f["properties"]["area_id"]: f for f in features}
    rows = db.execute(
        """SELECT f.area_id, f.name, f.land_use, f.display, f.district_code, f.tone,
                  f.geom, p.geom, p.area_m2 FROM farm_plots f
           LEFT JOIN parcels p ON p.id=f.area_id AND p.land_use=f.land_use
             AND p.district_code=f.district_code AND p.place_id IS NULL ORDER BY f.area_id"""
    ).fetchall()
    if len(rows) != len(features) or sorted(source) != [r[0] for r in rows]:
        raise ValueError("Different or duplicate field IDs")
    plots = project(shapes(r[6] for r in rows))
    if not sh.is_valid(plots).all() or sh.is_empty(plots).any():
        raise ValueError("Invalid cropland geometry")
    if abs(sh.union_all(plots).area - sh.area(plots).sum()) > 0.001:
        raise ValueError("Overlapping cropland")
    info = []
    for r, polygon in zip(rows, plots, strict=True):
        key, name, use, display, district, tone, _, parcel, area = r
        feature = source[key]
        if (
            use != "cropland"
            or parcel is None
            or feature["properties"]
            != dict(
                area_id=key, name=name, land_use=use, district_code=district, tone=tone
            )
            or not math.isclose(polygon.area, area, abs_tol=0.001)
            or not polygon.equals_exact(shapes([parcel])[0], 0.001)
            or not polygon.equals_exact(
                project(sh.geometry.shape(feature["geometry"])), 0.001
            )
        ):
            raise ValueError(f"Different field or parcel: {key}")
        info.append(
            dict(
                field_id=key,
                parcel_id=key,
                name=name,
                land_use=use,
                display=display,
                district_code=district,
            )
        )
    return info, plots, source


def split(plot, communes):
    """Retain positive areas on both sides. A boundary touch contributes nothing."""
    parts = []
    for code, boundary in communes.items():
        if boundary.intersects(plot):
            piece = plot if boundary.covers(plot) else plot.intersection(boundary)
            if piece.area > 0:
                parts.append((code, piece))
    shapes_in_plot = [g for _, g in parts]
    if not math.isclose(
        sum(g.area for g in shapes_in_plot), plot.area, abs_tol=0.001
    ) or (
        len(parts) > 1 and plot.difference(sh.union_all(shapes_in_plot)).area > 0.001
    ):
        raise ValueError("Incomplete or overlapping commune coverage")
    return sorted(parts, key=lambda p: (-p[1].area, p[0]))


def flags(key, count, trails, elevation, grade, issues):
    result = set(issues)
    if count > 1:
        result.add("cross_commune")
    if trails:
        result.add("trail")
    if key == RIVERSIDE:
        result.add("authored")
    # Repeat the original illustrative valley screen on the finer G2 surface.
    if grade > 12 or elevation >= 300:
        result.add("terrain")
    return sorted(result)


def samples(root, longitude, latitude):
    """Use the containing 100 m cell and a symmetric terrain difference."""
    values = {}
    grid = None
    for key, path in GRIDS.items():
        with gdal.ExceptionMgr(), gdal.Open(str(root / path)) as src:
            gt = src.GetGeoTransform()
            a = src.ReadAsArray().astype(float)
            a[a == src.GetRasterBand(1).GetNoDataValue()] = np.nan
            if (
                src.GetSpatialRef().GetAuthorityCode(None) != "4326"
                or gt[2]
                or gt[4]
                or gt[1] <= 0
                or gt[5] >= 0
            ):
                raise ValueError(f"Expected north-up WGS84 grid: {path}")
            if grid is None:
                grid = (gt, a.shape)
                col = np.floor((longitude - gt[0]) / gt[1]).astype(int)
                row = np.floor((latitude - gt[3]) / gt[5]).astype(int)
                if (
                    min(row) < 1
                    or min(col) < 1
                    or max(row) >= a.shape[0] - 1
                    or max(col) >= a.shape[1] - 1
                ):
                    raise ValueError("Field outside terrain grid")
            if grid != (gt, a.shape):
                raise ValueError(f"Misaligned grid: {path}")
            values[key] = a[row, col]
            if key == "elevation_m":
                # Follow the same metres per degree as build_landuse.terrain_exclusions.
                dy = (a[row + 1, col] - a[row - 1, col]) / (2 * abs(gt[5]) * 110610)
                dx = (a[row, col + 1] - a[row, col - 1]) / (2 * gt[1] * 109450)
                values["grade_pct"] = 100 * np.hypot(dx, dy)
    if not np.isfinite(list(values.values())).all():
        raise ValueError("Incomplete field grid samples")
    return [
        {
            k: float(values[k][i])
            for k in ("elevation_m", "grade_pct", "rain_mm", "dry_mm", "temp_c")
        }
        for i in range(len(row))
    ]


def nearby(db, table, bounds):
    """Limit address lookups to the valley before testing actual intersections."""
    sql = f"""SELECT geom FROM {table} WHERE fid IN
        (SELECT id FROM rtree_{table}_geom WHERE maxx>=? AND maxy>=? AND minx<=? AND miny<=?)"""
    return shapes(r[0] for r in db.execute(sql, tuple(bounds)))


def audit(plots, country, db, addresses, homes):
    plots = np.asarray(plots)
    issues = [set() for _ in plots]
    trails = [[] for _ in plots]

    def check(label, geometry):
        for i in sh.STRtree(geometry).query(plots, predicate="intersects")[0]:
            issues[i].add(label)

    def distances(lines):
        return sh.distance(plots, lines[sh.STRtree(lines).nearest(plots)])

    land = sh.union_all(layer(db, "islands"))
    sh.prepare(land)
    for i in np.flatnonzero(~sh.covers(land, plots)):
        issues[i].add("water")
    check("water", layer(db, "lakes"))
    rivers = layer(db, "water_reaches WHERE kind='river' ORDER BY reach_id")
    areas = [
        r[0]
        for r in db.execute(
            "SELECT area_km2 FROM water_reaches WHERE kind='river' ORDER BY reach_id"
        )
    ]
    # Use the existing map's illustrated half-width and 25 m riverside verge.
    widths = np.minimum(135, 31 + 8 * np.sqrt(areas))
    i, j = sh.STRtree(rivers).query(plots, predicate="dwithin", distance=160)
    for field in i[sh.distance(plots[i], rivers[j]) <= widths[j] + 25]:
        issues[field].add("water")
    roads = layer(db, "net_edges WHERE class IN ('main road','local road','causeway')")
    check("road", roads)
    ids, blobs = zip(
        *db.execute("SELECT id,geom FROM net_edges WHERE class='trail' ORDER BY id")
    )
    for i, j in zip(
        *sh.STRtree(project(shapes(blobs))).query(plots, predicate="intersects"),
        strict=True,
    ):
        trails[i].append(ids[j])
    check("building", shapes(r[0] for r in db.execute("SELECT geom FROM buildings")))
    check(
        "lot",
        shapes(
            r[0]
            for r in db.execute("SELECT geom FROM parcels WHERE land_use<>'cropland'")
        ),
    )
    check(
        "built_up",
        project(sh.from_geojson((country / "built-up.geojson").read_text()).geoms),
    )
    bounds = sh.total_bounds(plots)
    for table, label in (
        ("lots", "lot"),
        ("structures", "building"),
        ("lanes", "lane"),
        ("walks", "walk"),
    ):
        check(label, nearby(addresses, table, bounds))
    for table in ("homes", "shelter_sites", "shelter_pads", "shelter_paths"):
        check(
            "building" if table == "homes" else "shelter", nearby(homes, table, bounds)
        )
    return issues, trails, distances(rivers), distances(roads)


def examples(country, addresses):
    """Report the country stories with known doors and unknown crop polygons."""

    def read_rows(name):
        return list(read_csv(country / f"{name}.csv"))

    participants = {
        r["personId"] for r in read_rows("business-roles") if r["businessId"] == "B-002"
    }
    growers = {r["householdId"] for r in read_rows("people") if r["id"] in participants}
    business = next(r for r in read_rows("businesses") if r["id"] == "B-002")
    farm = next(r for r in read_rows("premises") if r["id"] == business["premisesId"])
    if growers != {"HH-0000002"} or participants != {"P-005", "P-006"}:
        raise ValueError("Check Salvane business links")
    place = {r["id"]: r["settlementId"] for r in read_rows("households")}
    for r in read_rows("resources"):
        household = r["householdId"]
        if household not in growers and household != "HH-0000003":
            continue
        ((home_door, home_place),) = addresses.execute(
            """SELECT d.id,d.place_id FROM occupancy o JOIN address_units u ON o.unit_id=u.id
               JOIN doors d ON u.door_id=d.id WHERE o.household_id=?""",
            (household,),
        )
        if home_place != place[household]:
            raise ValueError("Different household locality")
        door = ""
        if household in growers:
            ((door, farm_place, use),) = addresses.execute(
                """SELECT d.id,d.place_id,b.use FROM premises p JOIN address_units u ON p.unit_id=u.id
                   JOIN doors d ON u.door_id=d.id JOIN structures b ON b.id=d.building_id WHERE p.id=?""",
                (farm["id"],),
            )
            if farm_place != farm["settlementId"] or use != "farm-base":
                raise ValueError("Different farm premises")
        yield dict(
            household_id=household,
            place_id=home_place,
            home_door_id=home_door,
            assets=r["assets"],
            business_id=business["id"] if door else "",
            premises_id=farm["id"] if door else "",
            premises_door_id=door,
            activity=business["activity"] if door else "",
            field_id="",
        )


def inventory(root, country, db, addresses, homes):
    records, plots, source = fields(db, country)
    issues, trails, rivers, roads = audit(plots, country, db, addresses, homes)
    communes = defaultdict(dict)
    for code, district, blob in db.execute(
        "SELECT adm3_pcode,adm2_pcode,geom FROM adm3"
    ):
        communes[district][code] = project(shapes([blob]))[0]
    places = defaultdict(list)
    for key, name, zone, code, blob in db.execute(
        "SELECT place_id,name,zone,commune_code,geom FROM places"
    ):
        places[code].append((key, name, zone, project(shapes([blob]))[0]))
    parts = []
    points = []
    counts_by_field = []
    for row, field in zip(records, plots, strict=True):
        pieces = split(field, communes[row["district_code"]])
        counts_by_field.append(len(pieces))
        code, main = pieces[0]
        point = main.representative_point()
        points.append(point)
        distance, key, name, zone = min(
            (point.distance(g), k, n, z) for k, n, z, g in places[code]
        )
        row.update(
            commune_code=code,
            commune_share_pct=round(100 * main.area / field.area, 6),
            place_id=key,
            place_name=name,
            zone=zone,
            place_distance_m=round(distance, 3),
            easting_m=round(point.x, 3),
            northing_m=round(point.y, 3),
        )
        for c, part in pieces:
            parts.append(
                dict(
                    field_id=row["field_id"],
                    commune_code=c,
                    area_ha=round(part.area / 10000, 8),
                )
            )
    lon, lat = WGS(sh.get_x(points), sh.get_y(points))
    weather = samples(root, lon, lat)
    counts = Counter(dict.fromkeys(CHECKS, 0))
    features = []
    for i, row in enumerate(records):
        key = row["field_id"]
        warnings = flags(
            key,
            counts_by_field[i],
            trails[i],
            weather[i]["elevation_m"],
            weather[i]["grade_pct"],
            issues[i],
        )
        counts.update(warnings)
        row.update(
            longitude=round(float(lon[i]), 9),
            latitude=round(float(lat[i]), 9),
            area_ha=round(plots[i].area / 10000, 8),
            **{name: round(value, 3) for name, value in weather[i].items()},
            river_m=round(float(rivers[i]), 3),
            road_m=round(float(roads[i]), 3),
            trail_ids="|".join(sorted(trails[i])),
            flags="|".join(warnings),
            candidate=int(not warnings),
        )
        features.append(
            dict(
                type="Feature",
                id=key,
                properties={
                    k: row[k]
                    for k in (
                        "field_id",
                        "commune_code",
                        "area_ha",
                        "flags",
                        "candidate",
                    )
                },
                geometry=source[key]["geometry"],
            )
        )
    summary = dict(
        edition="2026.8-G2",
        manifest_sha256=G2,
        area_crs="EPSG:32744",
        climate_period="1995-2014",
        fields=len(records),
        area_ha=round(sum(p.area for p in plots) / 10000, 8),
        flags=counts,
        candidates=sum(r["candidate"] for r in records),
        candidate_ha=round(
            sum(p.area for p, r in zip(plots, records, strict=True) if r["candidate"])
            / 10000,
            8,
        ),
        interpretation="Illustrative mapped land only. The nearest place is a proxy. No operation, title, recorded grower, water supply or crop suitability follows from this screen.",
    )
    return records, parts, features, summary


def build(data, folder):
    """Write a fresh land/ extract. Keep the sealed sources read only."""
    root = verify(data)
    country = data / "country"
    with (
        closing(open_db(root / "solmara.gpkg")) as db,
        closing(open_db(root / "addresses/addresses.gpkg")) as addresses,
        closing(open_db(root / "addresses/housing.gpkg")) as homes,
    ):
        records, parts, features, summary = inventory(
            root, country, db, addresses, homes
        )
        stories = list(examples(country, addresses))
    out = folder / "land"
    out.mkdir()
    write_csv(out / "fields.csv", records)
    write_csv(out / "parts.csv", parts)
    write_csv(out / "examples.csv", stories)
    with (out / "fields.geojson").open("x", encoding="utf-8") as fp:
        json.dump(
            dict(type="FeatureCollection", features=features),
            fp,
            separators=(",", ":"),
            allow_nan=False,
        )
        fp.write("\n")
    write_json(out / "summary.json", summary)
    return summary
