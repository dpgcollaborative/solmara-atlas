"""Audit channel crossings in the hospital travel grid. See CARE-BARRIERS.md."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import ogr
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

import care_access as care

CUTOFF_M = 200
PUBLISHED = care.ROOT / "data/studies/care/places.csv"


class MemoryGrid(care.Grid):
    """Reuse the travel study's terrain and speeds without writing rasters."""

    def __init__(self):
        super().__init__(care.NATIONAL)
        self.arrays = {}

    def save(self, path, array):
        self.arrays[path.stem] = array


def neighbours(valid, start):
    """Enumerate each undirected eight-neighbour step once, with no wraparound."""
    rows, cols = valid.shape
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        lo, hi = max(0, -dc), min(cols, cols - dc)
        i, j = np.where(start[: rows - dr, lo:hi] & valid[dr:, lo + dc : hi + dc])
        j += lo
        yield (i, j), (i + dr, j + dc), 100 * np.hypot(dr, dc)


def nearest(step, crossings):
    ids = sorted(crossings)
    distances = geo.distance(step, [crossings[k] for k in ids])
    index = distances.argmin()
    d = float(distances[index])
    return ids[index], d, int(d > CUTOFF_M)


def steps(grid, valid, channels, crossings):
    # A step spans less than 142 m. Use a larger buffer only to prune candidates.
    near = grid.burn((1, g.buffer(165)) for g in channels) > 0
    tree = geo.STRtree(channels)
    records, blocked = [], []

    def coords(i, j):
        return np.column_stack((grid.x + 100 * j + 50, grid.y - 100 * i - 50))

    for a, b, _ in neighbours(valid, valid & near):
        start, end = coords(*a), coords(*b)
        lines = geo.linestrings(np.stack((start, end), axis=1))
        for k in np.unique(tree.query(lines, predicate="intersects")[0]):
            i, j = a[0][k], a[1][k]
            r, c = b[0][k], b[1][k]
            key, distance, flag = nearest(lines[k], crossings)
            if flag:
                blocked.append(((i, j), (r, c)))
            records.append(
                dict(
                    step_id=f"R{i}C{j}-R{r}C{c}",
                    x1=start[k, 0],
                    y1=start[k, 1],
                    x2=end[k, 0],
                    y2=end[k, 1],
                    crossing_id=key,
                    distance_m=round(distance, 6),
                    flagged=flag,
                )
            )
    return sorted(records, key=lambda row: row["step_id"]), blocked


def graph(height, speeds):
    valid = speeds > 0
    n = int(valid.sum())
    labels = np.full(valid.shape, -1, np.int32)
    labels[valid] = np.arange(n)
    z = height[valid].astype(float)
    walk = speeds[valid] < 2_000_000
    pace = 60 / (speeds[valid] % 1_000_000)
    arcs, costs = [], []
    for a, b, length in neighbours(valid, valid):
        u, v = labels[a], labels[b]
        # Search outwards from hospitals. The traveller goes from j to i.
        for i, j in ((u, v), (v, u)):
            grade = (z[i] - z[j]) / length
            factor = np.exp(3.5 * (abs(grade + 0.05) - 0.05))
            cost = pace[i] * np.where(walk[i], factor, 1)
            cost += pace[j] * np.where(walk[j], factor, 1)
            arcs.append((i, j))
            costs.append(cost * length / 2)
    return labels, csr_matrix((np.concatenate(costs), np.hstack(arcs)), shape=(n, n))


def close(links, labels, blocked):
    for a, b in blocked:
        i, j = labels[a], labels[b]
        links[i, j] = links[j, i] = np.inf


def verify(published, names, times, within, unreachable):
    """Check individual places before attributing any change to the screen."""
    if set(published) != set(names):
        raise ValueError("AccessMod place IDs differ")
    for key, minutes, count, lost in zip(
        names, times, within, unreachable, strict=True
    ):
        row = published[key]
        reachable = np.isfinite(minutes)
        if (
            row["accessmod_status"] != ("reachable" if reachable else "unreachable")
            or float(row["accessmod_minutes"] or "inf") != round(float(minutes), 7)
            or int(row["homes_within_hour"]) != count
            or int(row["unreachable"]) != lost
            or int(row["unknown"]) != 0
        ):
            raise ValueError(f"AccessMod reference differs at {key}")


def analyse(grid, db):
    valid = care.surfaces(grid, db, care.NATIONAL, Path("."))
    channels = [g for _, g in care.shapes(db, "water_reaches")]
    crossings = {r["id"]: p for r, p in care.shapes(db, "net_crossings")}
    records, blocked = steps(grid, valid, channels, crossings)
    sites = care.inventory(db)
    places = sorted(care.shapes(db, "places"), key=lambda item: item[0]["place_id"])
    names = [r["place_id"] for r, _ in places]
    homes = list(care.shapes(db, "residential_points"))
    weights = np.array([r["residents"] for r, _ in homes])
    index = {name: i for i, name in enumerate(names)}
    origin = np.array([index[r["place_id"]] for r, _ in homes])
    points = [p for p, _ in sites] + [p for _, p in places + homes]
    cells, distance = grid.locate(points, valid)
    if np.any(distance > 150):
        raise ValueError("Cannot compare origins or sites beyond the 150 m snap limit")

    with PUBLISHED.open() as stream:
        official = list(csv.DictReader(stream))
    layouts = {
        "named": [i for i, (_, site) in enumerate(sites) if site["status"] == "named"],
        "max_60": list(range(len(sites))),
    }
    scenarios = {key: {} for key in layouts}
    if len(official) != len(names) * len(layouts) * len(care.SCENARIOS):
        raise ValueError("Incomplete or duplicated AccessMod results")

    def count(mask):
        return np.bincount(origin[mask], weights[mask], minlength=len(names)).astype(
            int
        )

    for scenario in care.SCENARIOS:
        labels, links = graph(grid.arrays["terrain"], grid.arrays[scenario])
        idx = labels[cells]
        starts, origins = idx[: len(sites)], idx[len(sites) :]

        def journeys(ids):
            t = dijkstra(links, indices=starts[ids], min_only=True)[origins]
            times, trips = t[: len(names)], t[len(names) :]
            return times, count(trips <= 60), count(np.isinf(trips))

        reference = {}
        for layout, ids in layouts.items():
            published = {
                r["place_id"]: r
                for r in official
                if r["layout"] == layout and r["scenario"] == scenario
            }
            times, within, unreachable = journeys(ids)
            verify(published, names, times, within, unreachable)
            reference[layout] = within, unreachable

        close(links, labels, blocked)
        for layout, ids in layouts.items():
            before, disconnected = reference[layout]
            _, after, unreachable = journeys(ids)
            if np.any(after > before) or np.any(unreachable < disconnected):
                raise ValueError("Removing a step cannot improve access")
            scenarios[layout][scenario] = dict(
                reference=int(before.sum()),
                screened=int(after.sum()),
                loss=int((before - after).sum()),
                unreachable_reference=int(disconnected.sum()),
                unreachable_screened=int(unreachable.sum()),
            )
            if (layout, scenario) == ("named", "rainy_drive"):
                by_place = [
                    dict(place_id=k, reference=a, screened=b, loss=a - b)
                    for k, a, b in zip(names, before, after, strict=True)
                ]
    return records, by_place, scenarios


def build(output):
    if output.exists():
        raise FileExistsError(output)
    with ogr.Open(str(care.NATIONAL / "national.gpkg"), 0) as db:
        records, places, scenarios = analyse(MemoryGrid(), db)
    inputs = [PUBLISHED] + [
        care.NATIONAL / f
        for f in (
            "national.gpkg",
            "elevation_100m.tif",
            "water_100m.tif",
            "landcover.tif",
            "visibility.tif",
        )
    ]
    info = dict(
        epsg=32744,
        cutoff_m=CUTOFF_M,
        threshold_min=60,
        step_count=len(records),
        flagged_count=sum(r["flagged"] for r in records),
        scenarios=scenarios,
        input_sha256={
            p.relative_to(care.ROOT).as_posix(): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in inputs
        },
    )
    output.mkdir(parents=True)
    for name, rows in (("steps.csv", records), ("places.csv", places)):
        with (output / name).open("x", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
    (output / "audit.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new directory for the audit")
    args = cli.parse_args()
    if args.output.exists():
        cli.error("Choose a new output directory")
    build(args.output)
