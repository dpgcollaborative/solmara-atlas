"""Recompute paired parent and nested drainage with fixed geography and G2 homes."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from osgeo import gdal, ogr
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import shapely as sh

from map_districts import shapes
import national_terrain as nt
from place_setting import UTM, WGS
import population_households as ph
from reconcile_population import check_source
from baseline_sources import NATIONAL, P2

GRIDS = ("elevation", "flow_direction", "contributing_area", "outlet")
CASES = ("current", "terrain")


@dataclass
class Surface:
    z: np.ndarray
    flow: np.ndarray
    area: np.ndarray
    outlet: np.ndarray
    water: np.ndarray

    def validate(self, national, fine):
        grids = dict(
            zip(GRIDS, [self.z, self.flow, self.area, self.outlet], strict=True)
        )
        if fine:
            grids["water"] = self.water
        for name, grid in grids.items():
            path = national / (name + ("_100m" if fine else "") + ".tif")
            published = gdal.Open(str(path)).ReadAsArray()
            diff = published != np.where(self.flow > 0, grid, nt.NODATA)
            if np.any(diff):
                raise ValueError(f"{path.name} differs at {np.sum(diff)} cells")
        return len(grids)


def receivers(receiver, n):
    k = np.flatnonzero(receiver >= 0)
    if (
        not k.size
        or receiver.size % n
        or receiver.min() < -1
        or receiver.max() >= receiver.size
        or np.any(np.abs(receiver[k] % n - k % n) > 1)
    ):
        raise ValueError("Invalid drainage link")
    counts, outlet = nt.accumulate(receiver)
    direction = np.zeros(len(receiver), dtype="i2")
    for code, step in enumerate(nt.offsets(n), 1):
        direction[k[receiver[k] - k == step]] = code
    if not direction[k].all():
        raise ValueError("Invalid drainage link")
    return [a.reshape(-1, n) for a in (direction, counts, outlet)]


def parent(record):
    flow, counts, outlet = receivers(np.array(record["receiver"]), 361)
    area = np.array(record["area"], "f4").reshape(flow.shape)
    if not np.array_equal(area[flow > 0], (counts[flow > 0] * 0.16).astype("f4")):
        raise ValueError("Parent contributing area mismatch")
    z = np.where(flow > 0, np.array(record["metres"], "f4").reshape(flow.shape), 0)
    return Surface(
        z, flow, area, outlet, np.array(record["channel"], "i1").reshape(flow.shape)
    )


def layer(features):
    return ogr.Open(json.dumps(dict(type="FeatureCollection", features=features)))


def bridge_vertices(record, ref):
    """Keep 2026.5 bridge vertices only on segments that still pass through them."""
    lines = [
        f["geometry"]["coordinates"]
        for f in record["reaches"]
        if f["properties"]["kind"] == "river"
    ]
    tree = sh.STRtree([sh.LineString(xy) for xy in lines])
    added = 0
    for name in ("crossings", "street_crossings"):
        for feature in ref.GetLayerByName(name):
            if feature["kind"] == "causeway":
                continue
            point = sh.Point(feature.geometry().GetPoint_2D(0))
            i = tree.nearest(point)
            line = lines[i]
            if (
                tree.geometries[i].distance(point) > 1e-10
                or list(point.coords[0]) in line
            ):
                continue
            j = min(
                range(1, len(line)),
                key=lambda j: sh.LineString(line[j - 1 : j + 1]).distance(point),
            )
            line.insert(j, list(point.coords[0]))
            added += 1
    return added


def nested(base, record, land, gt, projection):
    """Use national_terrain's 100 m pipeline with each run's own reach constraints."""
    reaches, lakes = layer(record["reaches"]), layer(record["lakes"])
    z = nt.refine(base.z, 202605)
    sites = nt.cells(gt, [s["xy"] for s in record["sites"]]).round().astype(int)
    lake = nt.mask(lakes.GetLayer(), z.shape, gt, projection, "level_m")
    active = (nt.mask(land, z.shape, gt, projection) > 0) | (lake > 0)
    active[tuple(sites.T)] = True
    z[~active] = 0
    z[::4, ::4] = base.z * active[::4, ::4]

    # Reconsider the narrow lake lip for the new water level and spillway.
    low = np.zeros_like(active)
    low[::4, ::4] = base.z < nd.maximum_filter(lake, 3)[::4, ::4]
    lines = nt.mask(reaches.GetLayer(), z.shape, gt, projection) > 0
    lake[nd.binary_dilation(low & ~lines, nt.D8)] = 0
    z[lake > 0] = lake[lake > 0]
    fixed = nt.reaches(reaches.GetLayer(), gt, z, lake)
    nt.banks(z, lake, fixed >= 0)
    z = nt.condition(z, fixed, base.flow)
    count, _ = nt.accumulate(nt.route(z, fixed))
    z = nt.gullies(z, count.reshape(z.shape) / 100, fixed >= 0).astype("f4")
    margins = nt.valley_floor(z, fixed, lake, sites)
    nt.banks(z, lake, fixed >= 0)
    z = nt.condition(z, fixed, base.flow, margins=margins)
    receiver = nt.route(z, fixed)
    flow, count, outlet = receivers(receiver, z.shape[1])
    landcells = np.flatnonzero(active & (lake == 0))
    if (
        np.any(z.flat[landcells] <= z.flat[receiver[landcells]])
        or not np.array_equal(active, flow > 0)
        or not np.array_equal(z[::4, ::4], base.z * active[::4, ::4])
    ):
        raise ValueError("Invalid slope, coastline or nested heights")
    return Surface(
        z,
        flow,
        count.astype("f4") / 100,
        outlet,
        np.where(lake > 0, 2, (fixed >= 0).astype("i2")),
    )


def simulate(data):
    gdal.UseExceptions()
    ogr.UseExceptions()
    archive = data / "national"
    src = gdal.Open(str(archive / "elevation.tif"))
    gt = nt.transform(src.GetGeoTransform())
    ref = ogr.Open(str(data / "reference/solmara.gpkg"), 0)
    values = json.loads(
        subprocess.check_output(["node", str(Path(__file__).with_suffix(".mjs"))])
    )
    coarse, fine = {}, {}
    matched = 0
    for case in CASES:
        record = values[case]
        record["bridge_vertices"] = bridge_vertices(record, ref)
        coarse[case] = parent(record)
        if case == "current":
            matched += coarse[case].validate(archive, False)
        fine[case] = nested(
            coarse[case], record, ref.GetLayerByName("islands"), gt, src.GetProjection()
        )
        if case == "current":
            matched += fine[case].validate(archive, True)
    return values, coarse, fine, gt, matched


def compare(a, b):
    active = a.flow > 0
    if not np.array_equal(active, b.flow > 0):
        raise ValueError("Different active grids")
    return dict(
        active_cells=int(active.sum()),
        changed_receivers=int((a.flow != b.flow).sum()),
        changed_outlets=int((a.outlet != b.outlet).sum()),
        removed_channel_cells=int(((a.water == 1) & (b.water != 1)).sum()),
        added_channel_cells=int(((a.water != 1) & (b.water == 1)).sum()),
    )


def feature(layer, shape, row):
    return dict(
        type="Feature",
        geometry=sh.geometry.mapping(shape),
        properties=dict(layer=layer, **row),
    )


def channels(values, features):
    lines = {}
    for case, record in values.items():
        rivers = []
        for f in record["reaches"]:
            props = f["properties"]
            if props["kind"] != "river":
                continue
            line = sh.LineString(f["geometry"]["coordinates"])
            rivers.append(line)
            features.append(
                feature(
                    case,
                    line,
                    {k: props[k] for k in ("reach_id", "season", "area_km2")},
                )
            )
        lines[case] = sh.STRtree(sh.transform(np.array(rivers), UTM, interleaved=False))
    return lines


def sites(ref, values, coarse, fine, gt, lines, features, local):
    source = {s["id"]: s for s in values["current"]["sites"]}
    rows = []
    with closing(ph.open_db(ref / "solmara.gpkg")) as db:
        for pid, name, residents, blob in db.execute(
            "SELECT place_id,name,residents,geom FROM places ORDER BY place_id"
        ):
            s = source[pid]
            point = shapes([blob])[0]
            if sh.distance(sh.Point(s["xy"]), point) > 1e-10:
                raise ValueError(f"Shifted anchor {pid}")
            metric = sh.transform(point, UTM, interleaved=False)
            row = dict(place_id=pid, name=name, residents=residents, **local[pid])
            r, c = nt.cells(gt, [s["xy"]])[0].round().astype(int)
            for resolution, runs, k in [
                (400, coarse, s["cell"]),
                (100, fine, r * fine["current"].z.shape[1] + c),
            ]:
                ends = []
                for case, grid in runs.items():
                    prefix = f"{case}_{resolution}_"
                    outlet = int(grid.outlet.flat[k])
                    ends.append(np.array(divmod(outlet, grid.z.shape[1])))
                    row[prefix + "area_km2"] = round(float(grid.area.flat[k]), 2)
                    row[prefix + "channel"] = int(grid.water.flat[k] == 1)
                    row[prefix + "outlet"] = outlet
                    row[prefix + "height_m"] = round(float(grid.z.flat[k]), 2)
                row[f"shift_{resolution}_m"] = round(
                    float(np.linalg.norm(ends[1] - ends[0]) * resolution), 2
                )
            for case, tree in lines.items():
                row[case + "_m"] = round(
                    float(metric.distance(tree.geometries[tree.nearest(metric)])), 3
                )
            rows.append(row)
            features.append(feature("place", point, row))
    if len(rows) != 415 or sum(r["residents"] for r in rows) != 1318200:
        raise ValueError("Gazetteer changed")
    return rows


def crossings(ref, lines, features):
    """Match current structures and find distinct contacts on the fixed G2 graph."""
    with closing(ph.open_db(ref / "solmara.gpkg")) as db:
        rows = [
            dict(id=k, kind=kind, reach_id=rid, season=season, geom=geom)
            for k, kind, rid, season, geom in db.execute(
                "SELECT id,kind,reach_id,season,geom FROM net_crossings WHERE kind!='causeway' ORDER BY id"
            )
        ]
        edges = list(
            db.execute(
                "SELECT id,class,geom FROM net_edges WHERE kind!='ferry' ORDER BY id"
            )
        )
    points = shapes(r.pop("geom") for r in rows)
    structures = sh.STRtree(sh.transform(points, UTM, interleaved=False))
    roads = sh.transform(shapes(r[2] for r in edges), UTM, interleaved=False)
    contacts = []
    for case, tree in lines.items():
        nearest = tree.geometries[tree.nearest(structures.geometries)]
        for row, d in zip(
            rows, sh.distance(nearest, structures.geometries), strict=True
        ):
            row[case + "_m"] = round(float(d), 3)
        # A registered crossing can appear on both sides of a split.
        # Omit exact line contacts within one metre of a known crossing.
        pairs = tree.query(roads, predicate="intersects")
        found = {}
        for i, j in pairs.T:
            hit = roads[i].intersection(tree.geometries[j])
            for point in sh.get_parts(hit):
                if point.geom_type != "Point":
                    raise ValueError("Overlapping transport and drainage segments")
                m = structures.nearest(point)
                gap = point.distance(structures.geometries[m])
                if gap <= 1:
                    continue
                key = round(point.x, 2), round(point.y, 2)
                found[key] = dict(
                    case=case,
                    edge=edges[i][0],
                    route_class=edges[i][1],
                    nearest_id=rows[m]["id"],
                    gap_m=round(gap, 3),
                    geom=point,
                )
        for key in sorted(found):
            row = found[key]
            point = sh.transform(row.pop("geom"), WGS, interleaved=False)
            row.update(lon=round(point.x, 8), lat=round(point.y, 8))
            features.append(feature("unmatched", point, row))
            contacts.append(row)
    if len(rows) != 171 or max(r["current_m"] for r in rows) > 1:
        raise ValueError("Existing river crossing does not match control")
    features.extend(
        feature("crossing", p, r) for p, r in zip(points, rows, strict=True)
    )
    return rows, contacts


def scores(sample, screen, pair, weight, cells):
    a, b = pair
    row = dict(sample=sample, screen=screen)
    for label, flag in zip(
        ("current", "terrain", "added", "removed"), (a, b, b & ~a, a & ~b), strict=True
    ):
        row[label + "_doors"] = int(np.count_nonzero(flag))
        row[label + "_residents"] = int(weight[flag].sum())
        row[label + "_cells"] = int(np.unique(cells[flag]).size)
    return row


def homes(ref, p2, lines, fine, gt):
    """Cross-check P2 centroid assignments against A4 entrance positions and roofs."""
    with closing(ph.open_db(p2 / "population/people.sqlite")) as db:
        records = list(
            db.execute(
                "SELECT door_id,residents,grid_row,grid_col,place_id FROM doors ORDER BY door_id"
            )
        )
    ids, people, r, c, place_ids = zip(*records, strict=True)
    weight = np.asarray(people)
    del records
    matched = {}
    with closing(ph.open_db(ref / "addresses/addresses.gpkg")) as db:
        doors = list(
            db.execute(
                "SELECT id,residents,geom FROM doors WHERE residents>0 ORDER BY id"
            )
        )
        if any((key, n) != d[:2] for key, n, d in zip(ids, people, doors, strict=True)):
            raise ValueError("P2 and A4 entrances disagree")
        xy = sh.get_coordinates(shapes(d[2] for d in doors))
        del doors
        cursor = db.execute("SELECT id,place_id,geom FROM structures ORDER BY fid")
        total = 0
        while batch := cursor.fetchmany(8192):
            total += len(batch)
            roofs = shapes(row[2] for row in batch)
            for case, tree in lines.items():
                for j in np.unique(tree.query(roofs, predicate="intersects")[0]):
                    key, place, _ = batch[j]
                    matched.setdefault(
                        key, dict(building_id=key, place_id=place, current=0, terrain=0)
                    )[case] = 1
        for row in matched.values():
            row["residents"] = db.execute(
                "SELECT COALESCE(SUM(residents),0) FROM doors WHERE building_id=?",
                (row["building_id"],),
            ).fetchone()[0]
    if (total, len(weight), int(weight.sum())) != (276936, 251817, 1318200):
        raise ValueError("Unexpected home inventory")
    shape = fine["current"].flow.shape
    cells = {
        "entrance": tuple(
            nt.cells(gt, np.column_stack(WGS(*xy.T))).round().astype(int).T
        ),
        "building": (np.array(r), np.array(c)),
    }
    # Measure packing against the nearest *other* occupied entrance nationwide.
    # Across-boundary neighbours count just like those within the same place.
    distance = cKDTree(xy).query(xy, k=2)[0][:, 1]
    ids, group = np.unique(place_ids, return_inverse=True)
    local = {pid: {} for pid in ids}
    for label, flags in [
        ("occupied_doors", np.ones(len(group), bool)),
        ("neighbour_over_50m", distance > 50),
    ]:
        for key, n in zip(
            ids, np.bincount(group[flags], minlength=len(ids)), strict=True
        ):
            local[key][label] = int(n)
    for case, grid in fine.items():
        on_stream = grid.water[cells["entrance"]] == 1
        for key, n in zip(
            ids, np.bincount(group[on_stream], minlength=len(ids)), strict=True
        ):
            local[key][case + "_channel_entrances"] = int(n)
            local[key][case + "_roofs"] = 0
        for row in matched.values():
            local[row["place_id"]][case + "_roofs"] += row[case]
    rows = []
    for sample, rc in cells.items():
        flat = np.ravel_multi_index(rc, shape)
        for threshold in (0, 5, 10, 20):
            flags = []
            for grid in fine.values():
                wet = grid.water[rc]
                flags.append(
                    (wet == 1)
                    if not threshold
                    else (wet == 0) & (grid.area[rc] >= threshold) & (grid.flow[rc] > 0)
                )
            rows.append(
                scores(
                    sample,
                    f"dry_{threshold}" if threshold else "channel",
                    flags,
                    weight,
                    flat,
                )
            )
    return rows, sorted(matched.values(), key=lambda row: row["building_id"]), local


def tracks(p2, local):
    rows = []
    with closing(ph.open_db(p2 / "population/people.sqlite")) as db:
        groups = {}
        for pid, zone in db.execute("SELECT place_id,zone FROM places"):
            groups.setdefault(zone, []).append(local[pid])
        for distance in (0, 500, 1000):
            delay = distance * 60 / 2000
            for zone, n, eligible in db.execute(
                """SELECT zone,sum(d.residents),sum(d.residents*(rainy_hospital_min+?<=60))
                FROM doors d JOIN places p USING(place_id)
                WHERE zone IN ('rural-smallholder','irrigated-farming','remote-highland')
                GROUP BY zone ORDER BY zone""",
                (delay,),
            ):
                rows.append(
                    dict(
                        zone=zone,
                        extra_track_m=distance,
                        extra_min=delay,
                        residents=n,
                        within60=eligible,
                        places=len(groups[zone]),
                        occupied_doors=sum(p["occupied_doors"] for p in groups[zone]),
                        neighbour_over_50m=sum(
                            p["neighbour_over_50m"] for p in groups[zone]
                        ),
                    )
                )
    return rows


def build(data: Path, folder: Path):
    folder = folder.resolve()
    out = folder / "drainage"
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    if any((parent / "SHA256SUMS").exists() for parent in (folder, *folder.parents)):
        raise ValueError("Use an unsealed folder")
    ref, p2 = data / "reference", data / "reconciled"
    check_source(
        ref,
        ph.G2,
        ["solmara.gpkg", "addresses/addresses.gpkg", "basemaps/elevation_100m.tif"],
    )
    check_source(p2, P2, ["population/people.sqlite"])
    check_source(
        data / "national",
        NATIONAL,
        [key + ".tif" for key in GRIDS]
        + [key + "_100m.tif" for key in (*GRIDS, "water")],
    )
    values, coarse, fine, gt, matched = simulate(data)
    features = []
    lines = channels(values, features)
    overlap, roofs, local = homes(ref, p2, lines, fine, gt)
    places = sites(ref, values, coarse, fine, gt, lines, features, local)
    bridges, contacts = crossings(ref, lines, features)
    paths = tracks(p2, local)
    summary = dict(
        parents=dict(G2=ph.G2, P2=P2, national=NATIONAL),
        validated_grids=matched,
        parent=compare(*coarse.values()),
        fine=compare(*fine.values()),
        places=len(places),
        crossings=len(bridges),
        overlap=overlap,
        tracks=paths,
        cases={},
        note="Fictional drainage sensitivity. Co-location is a geometry check only. No flooding or transport failure is inferred.",
    )
    for size, key in [(400, "parent"), (100, "fine")]:
        summary[key].update(
            shifted_places=sum(r[f"shift_{size}_m"] > 0 for r in places),
            places_over_km=sum(r[f"shift_{size}_m"] > 1000 for r in places),
        )
    for case, record in values.items():
        summary["cases"][case] = dict(
            river_reaches=len(lines[case].geometries),
            inserted_vertices=record["bridge_vertices"],
            lakes={
                f["properties"]["name"]: round(f["properties"]["level_m"], 3)
                for f in record["lakes"]
            },
            own_cell_places=sum(r[case + "_400_area_km2"] == 0.16 for r in places),
            channel_centres_400m=sum(r[case + "_400_channel"] for r in places),
            channel_centres_100m=sum(r[case + "_100_channel"] for r in places),
            crossings_over_1m=sum(r[case + "_m"] > 1 for r in bridges),
            crossings_over_100m=sum(r[case + "_m"] > 100 for r in bridges),
            unmatched_contacts=sum(r["case"] == case for r in contacts),
            contacts_by_class=dict(
                Counter(r["route_class"] for r in contacts if r["case"] == case)
            ),
            places_with_intersected_roofs=sum(r[case + "_roofs"] > 0 for r in places),
            places_with_channel_entrances=sum(
                r[case + "_channel_entrances"] > 0 for r in places
            ),
            roofs_intersected=sum(r[case] for r in roofs),
            occupied_roofs_intersected=sum(
                r[case] and r["residents"] > 0 for r in roofs
            ),
            residents_of_intersected_roofs=sum(r[case] * r["residents"] for r in roofs),
        )
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / "drainage"
        stage.mkdir()
        for name, rows in dict(
            places=places,
            crossings=bridges,
            contacts=contacts,
            overlap=overlap,
            roofs=roofs,
            tracks=paths,
        ).items():
            ph.write_csv(stage / f"{name}.csv", rows)
        ph.write_json(stage / "summary.json", summary)
        with (stage / "changes.geojson").open("x", encoding="utf-8") as output:
            json.dump(
                dict(type="FeatureCollection", features=features),
                output,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        stage.rename(out)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument(
        "--data", type=Path, default=Path(__file__).resolve().parents[1] / "data"
    )
    args = cli.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
