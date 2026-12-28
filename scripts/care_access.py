"""Hospital access from settlement centres and homes. See CARE.md for assumptions."""

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow
from scipy.spatial import cKDTree

from national_transport import Router
from national_walk import TO_DEM, shapes

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
NATIONAL = ROOT / "data/national"
IMAGE = "fredmoser/accessmod:5.9.1@sha256:4d49426974d6f108b48192d8ede57336c7ea5218661f221a3ad7c972b8255872"
MODULE = "65ec8179721d18575f26a1b43a3a1749cdca9822"
SCENARIOS = ("dry_drive", "rainy_drive", "dry_walk", "rainy_walk")
BEDS = {"HF-001": 480, "HF-002": 180, "HF-003": 75, "HF-004": 75, "HF-008": 75}
# Speeds off the network (km/h), indexed by landcover.tif code.
COVER = {2: (3, 2), 3: (2, 1.5), 4: (2.5, 1.5), 5: (1.5, 1), 6: (1, 0.75)}


def bed_capacity(beds):
    """Resident equivalents at 70% occupancy, 5 days/stay, 0.1 stays/person/year."""
    return beds * 365 * 7 // 5


def speed_code(kmh, vehicle):
    return (3 if vehicle else 1) * 1_000_000 + round(1000 * kmh)


def allocate(times, demand, capacities):
    """Offer the shortest remaining home-site trip first, including alternatives."""
    if np.any(times < 0) or np.any(np.isnan(times)):
        raise ValueError("Invalid journey duration")
    left = np.array(demand, dtype=np.int64)
    free = np.array(capacities, dtype=np.int64)
    counts = np.zeros(times.shape, dtype=np.int64)
    home, site = np.where(times <= 60)
    # Stable ties by residential point ID and then hospital ID.
    for i in np.argsort(times[home, site], kind="stable"):
        h, s = home[i], site[i]
        n = min(left[h], free[s])
        counts[h, s] = n
        left[h] -= n
        free[s] -= n
    return counts


def maximum_served(times, demand, capacities):
    """An upper bound with the same hourly catchments, ignoring trip order."""
    # Homes with identical choices can pool their integer resident weights.
    choices, group = np.unique(times <= 60, axis=0, return_inverse=True)
    people = np.zeros(len(choices), dtype=np.int64)
    np.add.at(people, group.ravel(), demand)
    # Source, origin groups, hospital sites, sink.
    offset = len(choices) + 1
    size = offset + len(capacities) + 1
    capacity = np.zeros((size, size), dtype=np.int64)
    capacity[0, 1:offset] = people
    capacity[1:offset, offset:-1] = choices * people[:, None]
    capacity[offset:-1, -1] = capacities
    return int(maximum_flow(csr_matrix(capacity), 0, size - 1).flow_value)


class Grid:
    """Use exactly the projected national visibility grid, including its origin."""

    def __init__(self, national):
        with gdal.Open(str(national / "visibility.tif")) as ref:
            self.projection = ref.GetProjection()
            self.transform = ref.GetGeoTransform()
            self.shape = ref.RasterYSize, ref.RasterXSize
            self.srs = ref.GetSpatialRef()
        x, dx, rx, y, ry, dy = self.transform
        if (dx, rx, ry, dy) != (100, 0, 0, -100) or self.srs.GetAuthorityCode(
            None
        ) != "32744":
            raise ValueError("Expected the national 100 m UTM 44S grid")
        self.x, self.y = x, y

    def raster(self, path="", kind=gdal.GDT_Int32):
        driver = gdal.GetDriverByName("GTiff" if path else "MEM")
        rows, cols = self.shape
        ds = driver.Create(str(path), cols, rows, 1, kind)
        ds.SetGeoTransform(self.transform)
        ds.SetProjection(self.projection)
        return ds

    def resample(self, path, continuous=False):
        with self.raster(kind=gdal.GDT_Float32) as out:
            out.GetRasterBand(1).SetNoDataValue(-9999)
            gdal.Warp(
                out,
                str(path),
                resampleAlg="bilinear" if continuous else "near",
                dstNodata=-9999,
                warpOptions=["INIT_DEST=NO_DATA"],
            )
            return out.ReadAsArray()

    def save(self, path, array):
        with self.raster(
            path, gdal.GDT_Float32 if array.dtype.kind == "f" else gdal.GDT_Int32
        ) as dst:
            band = dst.GetRasterBand(1)
            band.SetNoDataValue(-9999)
            band.WriteArray(array)

    def burn(self, features):
        """Draw in order, e.g. faster usable transport over slower paths."""
        with gdal.GetDriverByName("MEM").Create("", 0, 0, 0, gdal.GDT_Unknown) as vec:
            layer = vec.CreateLayer("burn", self.srs, ogr.wkbUnknown)
            layer.CreateField(ogr.FieldDefn("value", ogr.OFTInteger))
            for value, geom in features:
                feature = ogr.Feature(layer.GetLayerDefn())
                feature["value"] = value
                feature.SetGeometry(ogr.CreateGeometryFromWkb(geom.wkb))
                layer.CreateFeature(feature)
            with self.raster() as raster:
                gdal.RasterizeLayer(raster, [1], layer, options=["ATTRIBUTE=value"])
                return raster.ReadAsArray()

    def locate(self, points, valid):
        """Use the nearest traversable cell centre within 150 m, never a distant snap."""
        rows, cols = np.where(valid)
        pixels = np.column_stack((self.x + 100 * cols + 50, self.y - 100 * rows - 50))
        distance, index = cKDTree(pixels).query([(p.x, p.y) for p in points])
        return (rows[index], cols[index]), distance


def surfaces(grid, db, national, work):
    z = grid.resample(national / "elevation_100m.tif", True)
    water = grid.resample(national / "water_100m.tif")
    cover = grid.resample(national / "landcover.tif")
    sea = (z == -9999) | (water == -9999)
    # A thin diagonal water barrier can leak through the eight-neighbour grid.
    # Two radii span a cell diagonal. Mapped routes take precedence, as
    # widening a stream can otherwise cut roads running alongside its banks.
    channels = grid.burn((1, g.buffer(75)) for _, g in shapes(db, "water_reaches")) > 0
    roads = [
        (r, g) for r, g in shapes(db, "net_edges") if r["dry_drive_min"] is not None
    ]
    routes = grid.burn((1, g) for _, g in roads) > 0
    valid = (~sea & (water != 2) & ~channels) | routes
    # Retain low coastal and causeway alignments beyond DEM cell centres.
    z[routes & sea] = 0
    grid.save(work / "terrain.tif", np.where(valid, z, -9999))
    for scenario in SCENARIOS:
        season, mode = scenario.split("_")
        base = np.full(
            grid.shape, speed_code(COVER[4][int(season == "rainy")], False), np.int32
        )
        for code, speeds in COVER.items():
            base[cover == code] = speed_code(speeds[int(season == "rainy")], False)
        lines = []
        for r, geom in roads:
            vehicle = mode == "drive" and r[season + "_vehicle"]
            # AccessMod supplies the slope correction. Do not count path relief twice.
            if r["modelled"]:
                speed = 3 if season == "dry" else 2
            else:
                speed = 0.06 * r["length_m"] / r[scenario + "_min"]
            lines.append((speed_code(speed, vehicle), geom))
        overlay = grid.burn(sorted(lines, key=lambda p: p[0]))
        base[routes] = overlay[routes]
        grid.save(work / (scenario + ".tif"), np.where(valid, base, -9999))
    return valid


def inventory(db):
    sites = {}
    for layer in ("services", "hospital_candidates"):
        for r, p in shapes(db, layer):
            named = layer == "services"
            if (named and not r["kind"].endswith("-hospital")) or (
                not named and not r["max_60"]
            ):
                continue
            lon, lat = TO_DEM.transform(p.x, p.y)
            sites[r["id"]] = (
                p,
                dict(
                    site_id=r["id"],
                    name=r["name"],
                    status="named" if named else "hypothetical",
                    longitude=round(lon, 8),
                    latitude=round(lat, 8),
                    beds=BEDS[r["id"]] if named else 50,
                ),
            )
    if len(sites) != 14 or not BEDS.keys() <= sites.keys():
        raise ValueError("Expected five mapped hospitals and nine hypothetical sites")
    return [sites[k] for k in sorted(sites)]


def prepare(national, work):
    grid = Grid(national)
    with ogr.Open(str(national / "national.gpkg"), 0) as db:
        valid = surfaces(grid, db, national, work)
        sites = inventory(db)
        places = sorted(shapes(db, "places"), key=lambda p: p[0]["place_id"])
        homes = sorted(shapes(db, "residential_points"), key=lambda p: p[0]["id"])
    points = [p for p, _ in sites] + [p for _, p in places + homes]
    cells, distance = grid.locate(points, valid)
    if np.any(distance[: len(sites)] > 150):
        raise ValueError("Hospital has no traversable cell within 150 m")
    coords = [
        (grid.x + 100 * col + 50, grid.y - 100 * row - 50) for row, col in zip(*cells)
    ]
    job = dict(scenarios=SCENARIOS, sites=coords[: len(sites)], points=coords)
    (work / "job.json").write_text(json.dumps(job))
    shutil.copyfile(Path(__file__).with_suffix(".grass.py"), work / "run.py")
    return (
        [r for _, r in sites],
        [r for r, _ in places],
        [r for r, _ in homes],
        distance,
    )


def execute(work, image=IMAGE):
    """Run the pinned image offline and bind only this study's temporary data."""
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "-v",
            f"{work}:/study",
            "--entrypoint",
            "grass",
            image,
            "--tmp-location",
            "EPSG:32744",
            "--exec",
            "python3",
            "/study/run.py",
        ],
        check=True,
    )


def read_times(work, scenario, distance, n):
    def column(i):
        with (work / f"{scenario}_{i}.txt").open() as stream:
            for line in stream:
                raw = line.rstrip().split("|")[-1]
                yield np.inf if raw == "NA" else float(raw) / 60

    times = np.column_stack([np.fromiter(column(i), float) for i in range(n)])
    if times.shape != (len(distance), n) or not np.all(np.diag(times) == 0):
        raise ValueError(f"{scenario}: invalid output size or hospital self-cost")
    times[distance > 150] = np.inf
    return times[n:]


def result_row(status, minutes=None, site=None):
    if status == "reachable":
        return status, round(minutes, 7), site
    return status, None, None


def catchments(meta, ids, homes, durations, trips):
    """Keep the original nearest site and the actual capacity allocation separate."""
    places, origin = np.unique([h["place_id"] for h in homes], return_inverse=True)
    weights = np.array([h["residents"] for h in homes])
    closest = durations.argmin(axis=1)
    time = durations.min(axis=1)
    shape = (len(places), len(ids))
    nearest, within, served = (np.zeros(shape, dtype=np.int64) for _ in range(3))
    np.add.at(nearest, (origin, closest), weights * np.isfinite(time))
    np.add.at(within, (origin, closest), weights * (time <= 60))
    np.add.at(served, origin, trips)
    return [
        dict(
            **meta,
            place_id=places[i],
            site_id=ids[j],
            nearest_residents=int(nearest[i, j]),
            nearest_within_hour=int(within[i, j]),
            served=int(served[i, j]),
        )
        for i, j in zip(*np.where((nearest + served) > 0))
    ]


def thresholds(minutes, residents):
    return {
        str(limit): int(np.asarray(residents)[np.asarray(minutes) <= limit].sum())
        for limit in (55, 60, 65)
    }


def evaluate(router, layout, scenario, sites, places, homes, times, unknown):
    season, mode = scenario.split("_")
    ids = [r["site_id"] for r in sites]
    reference = router.targets(ids, mode, season)
    weights = np.array([r["residents"] for r in homes])
    best = times.argmin(axis=1)
    durations = times.min(axis=1)
    home_times = times[len(places) :]
    nearest = durations[len(places) :]
    capacities = [bed_capacity(r["beds"]) for r in sites]
    flows = allocate(home_times, weights, capacities)
    # Sensitivity to the assumed inpatient workload, with all journeys held fixed.
    sensitivity = {
        str(rate): int(
            allocate(home_times, weights, [n * 100 // rate for n in capacities]).sum()
        )
        for rate in (85, 130)
    }
    meta = dict(layout=layout, scenario=scenario)
    hospitals = [
        dict(
            **meta,
            **s,
            capacity=capacities[j],
            served=int(flows[:, j].sum()),
            nearest_within_hour=int(
                weights[(best[len(places) :] == j) & (nearest <= 60)].sum()
            ),
        )
        for j, s in enumerate(sites)
    ]
    rows = {}
    deltas = []
    weights_at_centres = [r["residents"] for r in places]
    graph_times = [reference.get(r["place_id"], (np.inf,))[0] for r in places]
    by_cutoff = dict(
        graph_centres=thresholds(graph_times, weights_at_centres),
        accessmod_centres=thresholds(durations[: len(places)], weights_at_centres),
        accessmod_homes=thresholds(nearest, weights),
    )
    summary = dict(
        maximum_served=maximum_served(home_times, weights, capacities),
        graph_within_hour=by_cutoff["graph_centres"]["60"],
        accessmod_within_hour=by_cutoff["accessmod_centres"]["60"],
        residents_within_minutes=by_cutoff,
        gained_within_hour=0,
        lost_within_hour=0,
        changed_site=0,
        sensitivity_served_per_1000=sensitivity,
    )
    for i, p in enumerate(places):
        key, weight = p["place_id"], p["residents"]
        graph_status, graph_minutes, graph_site = result_row("unreachable")
        if key in reference:
            t, _, _, s = reference[key]
            graph_status, graph_minutes, graph_site = result_row("reachable", t, s)
        status = "unknown" if unknown[i] else "unreachable"
        if np.isfinite(durations[i]):
            status = "reachable"
        am_status, am_minutes, am_site = result_row(status, durations[i], ids[best[i]])
        rows[key] = dict(
            **meta,
            place_id=key,
            residents=weight,
            graph_status=graph_status,
            graph_minutes=graph_minutes,
            graph_site=graph_site,
            accessmod_status=am_status,
            accessmod_minutes=am_minutes,
            accessmod_site=am_site,
            homes_within_hour=0,
            served=0,
            unmet=0,
            beyond_hour=0,
            unreachable=0,
            unknown=0,
        )
        graph_hour = key in reference and reference[key][0] <= 60
        am_hour = durations[i] <= 60
        if graph_hour != am_hour and not unknown[i]:
            summary["gained_within_hour" if am_hour else "lost_within_hour"] += weight
        if graph_site and am_site:
            deltas.append(abs(reference[key][0] - durations[i]))
            if graph_site != am_site:
                summary["changed_site"] += weight
    for i, h in enumerate(homes):
        r = rows[h["place_id"]]
        n = h["residents"]
        if unknown[len(places) + i]:
            r["unknown"] += n
        elif not np.isfinite(nearest[i]):
            r["unreachable"] += n
        elif nearest[i] > 60:
            r["beyond_hour"] += n
        else:
            served = int(flows[i].sum())
            r["homes_within_hour"] += n
            r["served"] += served
            r["unmet"] += n - served
    for r in rows.values():
        if (
            sum(
                r[k]
                for k in ("served", "unmet", "beyond_hour", "unreachable", "unknown")
            )
            != r["residents"]
        ):
            raise ValueError(f"Unbalanced residents in {r['place_id']}")
    summary["median_absolute_difference_min"] = round(float(np.median(deltas)), 3)
    summary["paired_centres"] = len(deltas)
    for k in (
        "homes_within_hour",
        "served",
        "unmet",
        "beyond_hour",
        "unreachable",
        "unknown",
    ):
        summary[k] = sum(r[k] for r in rows.values())
    summary["allocation_gap"] = summary["maximum_served"] - summary["served"]
    return (
        list(rows.values()),
        hospitals,
        catchments(meta, ids, homes, home_times, flows),
        summary,
    )


def report(national, work, output, sites, places, homes, distance):
    router = Router(national / "national.gpkg")
    inputs = (
        "national.gpkg",
        "elevation_100m.tif",
        "water_100m.tif",
        "landcover.tif",
        "visibility.tif",
    )
    meta = dict(
        edition="2026.6",
        engine="AccessMod 5.9.1 r.walk.accessmod -st",
        upstream_commit=MODULE,
        runtime=json.loads((work / "runtime.json").read_text()),
        input_sha256={
            f: hashlib.sha256((national / f).read_bytes()).hexdigest() for f in inputs
        },
        epsg=32744,
        resolution_m=100,
        maximum_snap_m=150,
        nearest_cell_distance_m_max=dict(
            sites=round(float(distance[: len(sites)].max()), 2),
            places=round(
                float(distance[len(sites) : len(sites) + len(places)].max()), 2
            ),
            homes=round(float(distance[len(sites) + len(places) :].max()), 2),
        ),
        threshold_min=60,
        beds=dict(BEDS, hypothetical=50),
        occupancy=0.7,
        stay_days=5,
        annual_admissions_per_1000=100,
        off_network_kmh_dry_rainy=COVER,
        results={"named": {}, "max_60": {}},
    )
    all_places, all_hospitals, all_catchments = [], [], []
    for scenario in SCENARIOS:
        times = read_times(work, scenario, distance, len(sites))
        for layout, n in (("named", len(BEDS)), ("max_60", len(sites))):
            rows, hospitals, flows, info = evaluate(
                router,
                layout,
                scenario,
                sites[:n],
                places,
                homes,
                times[:, :n],
                distance[len(sites) :] > 150,
            )
            all_places.extend(rows)
            all_hospitals.extend(hospitals)
            all_catchments.extend(flows)
            meta["results"][layout][scenario] = info
    output.mkdir(parents=True, exist_ok=False)
    for name, records in (
        ("places", all_places),
        ("hospitals", all_hospitals),
        ("catchments", all_catchments),
    ):
        with (output / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(records[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(records)
    (output / "summary.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the study")
    parser.add_argument("--national", type=Path, default=NATIONAL)
    parser.add_argument("--scratch", type=Path, help="temporary workspace parent")
    parser.add_argument(
        "--image",
        default=IMAGE,
        help="GRASS image with the AccessMod 5.9.1 module on PATH",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output directory")
    with tempfile.TemporaryDirectory(dir=args.scratch) as root:
        work = Path(root).resolve()
        data = prepare(args.national, work)
        execute(work, args.image)
        report(args.national, work, args.output, *data)


if __name__ == "__main__":
    main()
