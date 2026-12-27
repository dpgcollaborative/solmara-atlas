"""Evaluate the edited network against the sealed AccessMod study, including capacity."""

import argparse
from pathlib import Path

import numpy as np
from osgeo import ogr
from scipy.sparse.csgraph import dijkstra

import care_access as care
import care_barriers as barriers
import current_model as cm
import national_catalog as nc
from national_transport import Router


def match(old, new):
    """Check all published values, including rounded trip times and allocation ties."""
    if len(old) != len(new):
        raise ValueError(f"Different table length {len(old)} vs {len(new)}")
    for i, (before, after) in enumerate(zip(old, new, strict=True)):
        for field in before.keys() | after.keys():
            if before[field] != after[field]:
                raise ValueError(
                    f"Control row {i} {field} {before[field]} != {after[field]}"
                )
    return len(old)


def solve(national):
    grid = barriers.MemoryGrid()
    package = national / "national.gpkg"
    with ogr.Open(str(package)) as db:
        valid = care.surfaces(grid, db, national, Path("."))
        sites = care.inventory(db)
        places = sorted(care.shapes(db, "places"), key=lambda e: e[0]["place_id"])
        homes = sorted(care.shapes(db, "residential_points"), key=lambda e: e[0]["id"])
    cells, distance = grid.locate(
        [p for p, _ in sites] + [p for _, p in places + homes], valid
    )
    if np.any(distance > 150):
        raise ValueError("Check origin coverage")
    router = Router(package)
    result = {k: [] for k in ("places", "hospitals", "catchments")}
    scores = {k: {} for k in ("named", "max_60")}
    for run in care.SCENARIOS:
        labels, links = barriers.graph(grid.arrays["terrain"], grid.arrays[run])
        starts = labels[cells]
        costs = dijkstra(links, indices=starts[: len(sites)])[:, starts[len(sites) :]].T
        del labels, links
        for layout, n in (("named", len(care.BEDS)), ("max_60", len(sites))):
            *tables, summary = care.evaluate(
                router,
                layout,
                run,
                [r for _, r in sites[:n]],
                [r for r, _ in places],
                [r for r, _ in homes],
                costs[:, :n],
                distance[len(sites) :] > 150,
            )
            scores[layout][run] = summary
            for key, rows in zip(result, tables, strict=True):
                result[key].extend(rows)
        print(national.name, run, "calculated", flush=True)
    return result, scores, len(sites) * len(care.SCENARIOS)


def control():
    rows, _, _ = solve(care.NATIONAL)
    # Use the same CSV value conversion as the register builder.
    report = {}
    for table, records in rows.items():
        actual = [
            {k: cm.value(str(v)) if v is not None else None for k, v in r.items()}
            for r in records
        ]
        original = cm.csv_rows(cm.STUDIES / "care" / (table + ".csv"))
        report[table] = match(original, actual)
    return report


def build(field):
    baseline = control()
    national = field.parent / "national"
    results, scores, surfaces = solve(national)
    folder = field / "studies/care"
    folder.mkdir(parents=True, exist_ok=False)
    for name, rows in results.items():
        cm.write_csv(folder / (name + ".csv"), rows)
    nc.write(
        folder / "summary.json",
        dict(
            edition="2026.8",
            baseline=baseline,
            surfaces=surfaces,
            engine="SciPy directed 8-neighbour cost grid. Reproduces the published 2026.6 AccessMod tables. Historical accessmod_* field names retained.",
            resolution_m=100,
            results=scores,
        ),
    )
    # Run the existing independent channel screen with these recalculated trip times.
    prior = care.ROOT, care.NATIONAL, barriers.PUBLISHED
    try:
        care.ROOT = field.parent
        care.NATIONAL = national
        barriers.PUBLISHED = folder / "places.csv"
        barriers.build(field / "studies/barriers")
    finally:
        care.ROOT, care.NATIONAL, barriers.PUBLISHED = prior


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    build(cli.parse_args().field.resolve())
