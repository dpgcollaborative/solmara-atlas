"""Verify the assembled national data with geometric, network and raster analyses."""

from collections import Counter
import json
import sys
from contextlib import closing
from pathlib import Path

import numpy as np
from osgeo import ogr, gdal
from pyproj import Transformer
from qgis.analysis import QgsGraph, QgsGraphAnalyzer
from qgis.core import QgsPointXY, Qgis
import shapely as geo

import national_catalog as nc
import national_impact as impact
from national_services import CLASSES, RUNS


def routes(package):
    """Independent QGIS graph. No calls to the Python Router under test.

    A special vertex with one-way arcs to all eligible destinations gives
    a single Dijkstra query for the entire nearest-destination surface.
    """
    with ogr.Open(str(package)) as src:
        points = {
            r["id"]: QgsPointXY(*r.geometry().GetPoint_2D(0))
            for r in src.GetLayerByName("net_nodes")
        }
        ids = {r["id"]: r["node_id"] for r in src.GetLayerByName("net_stops")}
        crossings = {r["id"]: r["node_id"] for r in src.GetLayerByName("net_crossings")}
        edges = [e.items() for e in src.GetLayerByName("net_edges")]
        services = {
            s["id"]: (s["kind"], s["shelter"]) for s in src.GetLayerByName("services")
        }
    n = miss = 0
    worst = 0.0
    with closing(nc.read(package)) as db:
        for scenario, (mode, season, closed) in RUNS.items():
            disabled = {crossings[k] for k in closed if k in crossings}
            g = QgsGraph()
            nodes = {k: g.addVertex(v) for k, v in points.items()}
            for e in edges:
                a, b = e["from_node"], e["to_node"]
                cost = e[f"{season}_{mode}_min"]
                if (
                    cost is None
                    or a in disabled
                    or b in disabled
                    or e["ferry_id"] in closed
                    or e["id"] in closed
                ):
                    continue
                g.addEdge(nodes[a], nodes[b], [cost])
                g.addEdge(nodes[b], nodes[a], [cost])
            for category, kinds in CLASSES.items():
                hubs = [
                    k
                    for k, (kind, shelter) in services.items()
                    if kind in kinds or category == "shelter" and shelter
                ]
                origin = g.addVertex(QgsPointXY(0, 0))
                for key in hubs:
                    if ids[key] not in disabled:
                        g.addEdge(origin, nodes[ids[key]], [0.0])
                tree, costs = QgsGraphAnalyzer.dijkstra(g, origin, 0)
                for key, expected, site in db.execute(
                    "SELECT place_id,minutes,service_id FROM service_access WHERE scenario=? AND category=?",
                    (scenario, category),
                ):
                    k = nodes[ids[key]]
                    absent = tree[k] < 0
                    err = 0 if absent or expected is None else abs(costs[k] - expected)
                    if (
                        absent != (expected is None)
                        or (not absent and site not in hubs)
                        or err > 1e-6
                    ):
                        raise ValueError(
                            f"QGIS route mismatch for {scenario}/{category}/{key}: {expected}, QGIS {costs[k]}"
                        )
                    worst = max(worst, err)
                    n += 1
                    miss += int(absent)
    return dict(
        tools="QGIS " + Qgis.QGIS_VERSION + " QgsGraphAnalyzer",
        verified=n,
        unreachable=miss,
        max_error_min=worst,
    )


def geometry(package):
    """Project after the topological unions so segmentation is comparable."""
    project = Transformer.from_crs(4326, 32744, always_xy=True).transform

    def area(g):
        return geo.transform(g, project, interleaved=False).area

    def geom(f):
        return geo.from_wkb(bytes(f.geometry().ExportToWkb()))

    total = 0
    with ogr.Open(str(package)) as src:
        for table in src:
            if table.GetGeomType() == ogr.wkbNone:
                continue
            shapes = [geom(f) for f in table]
            bad = np.flatnonzero(~geo.is_valid(shapes) | geo.is_empty(shapes))
            if bad.size:
                raise ValueError(
                    f"{table.GetName()} contains {bad.size} invalid or empty features"
                )
            total += len(shapes)
        country = geom(next(iter(src.GetLayerByName("adm0"))))
        communes = {r["admin_code"]: geom(r) for r in src.GetLayerByName("adm3")}
        union = geo.union_all(list(communes.values()))
        err = area(country.symmetric_difference(union)) + abs(
            sum(area(g) for g in communes.values()) - area(union)
        )
        if err >= 1:
            raise ValueError(f"Commune gap or overlap {err} m²")
        misplaced = [
            r["place_id"]
            for r in src.GetLayerByName("places")
            if not communes[r["commune_code"]].covers(geom(r))
        ]
        if misplaced:
            raise ValueError(f"Places outside their communes: {misplaced}")
        mismatch = Counter()
        for table in ("addresses", "residential_points", "buildings", "parcels"):
            unit = {
                r["place_id"]: r["commune_code"] for r in src.GetLayerByName("places")
            }
            local = {
                k: geo.transform(v, project, interleaved=False)
                for k, v in communes.items()
            }
            mismatch[table] = sum(
                not local[unit[r["place_id"]]].covers(geom(r).centroid)
                for r in src.GetLayerByName(table)
                if r["place_id"]
            )
    with closing(nc.read(package)) as db:
        for i, col in enumerate(("province_code", "district_code", "commune_code"), 1):
            mismatch_count = db.execute(f"""SELECT count(*) FROM adm{i} a WHERE residents !=
                (SELECT SUM(residents) FROM places p WHERE p.{col}=a.admin_code)""").fetchone()[
                0
            ]
            if mismatch_count:
                raise ValueError(f"Population mismatch ADM{i}")
        wrong = db.execute("""SELECT count(*) FROM places p JOIN (
            SELECT place_id,sum(residents) n,sum(households) h FROM residential_points GROUP BY place_id
            ) r USING(place_id) WHERE p.residents<>n OR p.households<>h""").fetchone()[
            0
        ]
        if wrong:
            raise ValueError("Residential weights disagree with gazetteer")
    return dict(
        tools="GEOS " + geo.geos_version_string,
        features=total,
        invalid=0,
        adm3_gap_overlap_m2=round(err, 6),
        misassigned_places=0,
        area_km2=round(area(country) / 1e6, 3),
        outside_named_place_commune=dict(mismatch),
    )


def terrain(folder, db):
    # Compare against a separately computed Horn 3x3 gradient. Exclude
    # unobserved coast samples, where GDAL has no complete neighbourhood.
    with gdal.Open(str(folder / "elevation_100m.tif")) as ds:
        horn = gdal.DEMProcessing(
            "", ds, "slope", format="MEM", alg="Horn", scale=110000
        )
        data = horn.ReadAsArray()
        valid = data != horn.GetRasterBand(1).GetNoDataValue()
    with gdal.Open(str(folder / "slope_100m.tif")) as ds:
        slope = ds.ReadAsArray()
    err = np.abs(data[valid] - slope[valid])
    size = db.execute("select sum(cells) from basin_crosswalk").fetchone()[0]
    shared, split, n = db.execute("""select sum(n),sum(n-largest),sum(parts>1) from (
         select basin_id,sum(shared_dry) n,max(shared_dry) largest,sum(shared_dry>0) parts
         from basin_crosswalk where basin_id IS NOT NULL group by basin_id)""").fetchone()
    return dict(
        tools=gdal.VersionInfo("--version"),
        crosswalk_cells=size,
        shared_dry=shared,
        shared_dry_outside_largest=split,
        split_parent_basins=n,
        slope_median_error_deg=round(float(np.median(err)), 4),
        slope_p95_error_deg=round(float(np.quantile(err, 0.95)), 4),
    )


def land_checks(folder):
    """Check the national model against the finer surface after all adjustments."""
    from scipy.ndimage import map_coordinates
    from collections import defaultdict

    with gdal.Open(str(folder / "elevation_100m.tif")) as dem:
        z = dem.ReadAsArray()
        gt = gdal.InvGeoTransform(dem.GetGeoTransform())
    with gdal.Open(str(folder / "water_100m.tif")) as water:
        w = water.ReadAsArray()
    with gdal.Open(str(folder / "flow_direction_100m.tif")) as flow:
        d = flow.ReadAsArray()
    n = len(z)
    k = np.flatnonzero(w == 1)
    steps = np.array([1, n + 1, n, n - 1, -1, -n - 1, -n, 1 - n])
    bearing = d.flat[k] - 1
    bed = z.flat[k + steps[bearing]]
    diff = np.zeros_like(bed)
    for turn in (-2, 2):
        bank = k + steps[(bearing + turn) % 8]
        diff = np.maximum(diff, np.where(w.flat[bank] == 0, bed - z.flat[bank], 0))

    def pixels(lon, lat):
        return np.array([gt[3] + lat * gt[5] - 0.5, gt[0] + lon * gt[1] - 0.5])

    links = defaultdict(list)
    to_geo = Transformer.from_crs(32744, 4326, always_xy=True).transform
    with ogr.Open(str(folder / "national.gpkg")) as db:
        for edge in db.GetLayerByName("net_edges"):
            if edge["kind"] not in ("alignment", "access_path"):
                continue
            kind = "added" if edge["modelled"] else edge["class"]
            key = edge["name"] if edge["modelled"] else edge["source_edge"]
            ll = np.asarray(edge.geometry().GetPoints())[:, :2]
            links[kind, key].append(
                geo.LineString((ll - [79.6, -10.4]) * [109450, 110610])
            )
        pts = np.array(
            [
                f.geometry().GetPoint_2D(0)
                for f in db.GetLayerByName("residential_points")
            ]
        )
        rc = pixels(*to_geo(*pts.T)).round().astype(int)
        wet = int(np.count_nonzero(w[tuple(rc)] != 0))
    heights = np.maximum(0, z)
    weights = (z > 0).astype("f4")
    sections = defaultdict(list)
    for (kind, key), parts in links.items():
        for segment in geo.get_parts(geo.line_merge(geo.MultiLineString(parts))):
            if segment.length < 400:
                continue
            samples = geo.get_coordinates(
                geo.line_interpolate_point(
                    segment, np.arange(0, segment.length + 0.001, 100)
                )
            )
            ll = samples / [109450, 110610] + [79.6, -10.4]
            px = pixels(*ll.T)
            mass = map_coordinates(weights, px, order=1)
            h = map_coordinates(heights, px, order=1) / np.maximum(mass, 1e-8)
            ok = np.minimum(mass[4:], mass[:-4]) > 0.01
            sections[kind].extend((np.abs(h[4:] - h[:-4])[ok] / 4).tolist())
    grades = {
        kind: dict(
            windows=len(g),
            max_pct=round(max(g), 3),
            p99_pct=round(float(np.quantile(g, 0.99)), 3),
        )
        for kind, g in sorted(sections.items())
        if g
    }
    return dict(
        channels=len(k),
        perched_max_m=round(float(diff.max()), 3),
        above_5m=int(np.sum(diff > 5)),
        grades_400m=grades,
        weighted_wet_cells=wet,
    )


def analyze(folder):
    package = folder / "national.gpkg"
    report = json.loads((folder / "analysis.json").read_text())
    report["terrain"] = json.loads((folder / "terrain.json").read_text())
    with closing(nc.read(package)) as db:
        report["audit"] = dict(
            geometry=geometry(package),
            surface=land_checks(folder),
            routing=routes(package),
            terrain=terrain(folder, db),
        )
        report["outages"] = {
            kind: impact.outage(db, kind, impact.rank(db, kind)[0]["id"])
            for kind in impact.SYSTEMS
        }
        report["sensitivity"] = {
            scenario: impact.sensitivity(db, "hospital", scenario)
            for scenario in ("dry_mixed", "rainy_mixed")
        }
        report["radio_review"] = [
            dict(id=k, name=name, mobile=m, visible=v, flag=f)
            for k, name, m, v, f in db.execute(
                "select id,name,mobile,visible_masts,review from availability where review in ('service-shadow','visible-gap') order by id"
            )
        ]
        report["routing_gaps"] = [
            dict(
                area=code, scenario=scenario, total=n, within_hour=within, no_route=off
            )
            for code, scenario, n, within, off in db.execute("""SELECT district_code,scenario,sum(residents),
            sum(CASE WHEN minutes<=60 THEN residents ELSE 0 END),sum(CASE WHEN minutes IS NULL THEN residents ELSE 0 END)
            FROM service_access WHERE category='hospital' GROUP BY district_code,scenario ORDER BY district_code,scenario""")
        ]
        report["road_sensitivity"] = dict(
            zip(
                ["origins_delayed", "residents_delayed", "max_delay_min"],
                db.execute("""SELECT count(*),sum(a.residents),round(max(b.minutes-a.minutes),2)
                 FROM service_access a JOIN service_access b USING(place_id,category)
                 WHERE a.category='hospital' AND a.scenario='dry_mixed' AND b.scenario='bridge_closed'
                 AND b.minutes>a.minutes+0.01""").fetchone(),
            )
        )
    nc.write(folder / "analysis.json", report)
    print(json.dumps(report["audit"], ensure_ascii=False))


if __name__ == "__main__":
    ogr.UseExceptions()
    gdal.UseExceptions()
    analyze(Path(sys.argv[1]))
