"""Primary seats under two published P2 layouts with the same district inventories."""

from itertools import groupby
import json

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow

from population_households import read_csv, write_csv
from population_schools import walk_matrix
from reconcile_civil import index

LAYOUTS = {"planned": "primary_offerings", "national_load": "primary_national_load"}
CHECKS = {179: "low", 224: "base", 269: "high"}


def inventory(folder, places):
    plans = index(read_csv(folder / "places.csv"), "place_id")
    quotas = index(read_csv(folder / "districts.csv"), "district_code")
    if plans.keys() != places.keys() or quotas.keys() != {
        p["district_code"] for p in places.values()
    }:
        raise ValueError("Different school geography")
    for p, r in plans.items():
        if r["district_code"] != places[p]["district_code"] or any(
            int(r[k]) < int(r["primary_named"]) for k in LAYOUTS.values()
        ):
            raise ValueError(f"Named offering or district mismatch at {p}")
    for code, r in quotas.items():
        local = [p for p in plans.values() if p["district_code"] == code]
        for field in ("primary_demand", "primary_named", *LAYOUTS.values()):
            expected = (
                "primary_offerings" if field == "primary_national_load" else field
            )
            if sum(int(p[field]) for p in local) != int(r[expected]):
                raise ValueError(f"Quota mismatch in {code}")
    return plans


def sweeps(plans, times, limit, local):
    """Integer source -> residence -> destination -> sink. Same-place cost is zero."""
    ids = list(plans)
    n = len(ids)
    demand = [int(plans[k]["primary_demand"]) for k in ids]
    if sum(demand) != 138815:
        raise ValueError("Unexpected primary demand")
    pos = {p: i for i, p in enumerate(ids)}
    arcs = [(2 * n, i, d) for i, d in enumerate(demand)]
    for p, i in pos.items():
        for q, t in times[p].items():
            if t <= limit and (
                not local or plans[p]["district_code"] == plans[q]["district_code"]
            ):
                arcs.append((i, n + pos[q], demand[i]))
    for layout, field in LAYOUTS.items():
        stock = np.array([int(plans[q][field]) for q in ids], dtype=np.int32)
        if stock.sum() != 620:
            raise ValueError("Changed national inventory")
        # Only the sink arcs change as we vary the common size.
        edges = arcs + [(n + j, 2 * n + 1, 1) for j in range(n)]
        a, b, cap = zip(*edges, strict=True)
        graph = csr_matrix((cap, (a, b)), shape=(2 * n + 2, 2 * n + 2), dtype=np.int32)
        sink = graph.indices == 2 * n + 1
        series = {}
        for seats in range(179, 270):
            graph.data[sink] = seats * stock
            series[seats] = int(maximum_flow(graph, 2 * n, 2 * n + 1).flow_value)
        yield layout, series


def regret(rows):
    return {k: max(max(r[j] for j in LAYOUTS) - r[k] for r in rows) for k in LAYOUTS}


def preferred(loss):
    best = min(loss.values())
    choices = [k for k in loss if loss[k] == best]
    return choices[0] if len(choices) == 1 else "tie"


def schools(db, folder, places, out):
    plans = inventory(folder, places)
    control = json.loads((folder / "summary.json").read_text(encoding="utf-8"))[
        "primary"
    ]["walk"]
    rows, spans, risks = [], [], []
    for season in ("dry", "rainy"):
        times = walk_matrix(db, places, season)
        for limit in (30, 45, 60):
            for boundary in ("open", "district"):
                keys = dict(season=season, limit=limit, boundary=boundary)
                fit = dict(sweeps(plans, times, limit, boundary == "district"))
                batch = []
                for seats in range(179, 270):
                    counts = {layout: series[seats] for layout, series in fit.items()}
                    if boundary == "open" and seats in CHECKS:
                        field = (
                            "fit_"
                            + CHECKS[seats]
                            + (f"_{limit}" if limit != 60 else "")
                        )
                        for layout, value in counts.items():
                            if value != control[layout][season][field]:
                                raise ValueError(
                                    f"P2 reproduction failed at {keys}, {layout}, {seats}"
                                )
                    difference = counts["national_load"] - counts["planned"]
                    winner = (
                        "national_load"
                        if difference > 0
                        else ("planned" if difference < 0 else "tie")
                    )
                    batch.append(
                        dict(
                            **keys,
                            seats=seats,
                            capacity=620 * seats,
                            demand=138815,
                            **counts,
                            difference=difference,
                            winner=winner,
                            outside_best=138815 - max(counts.values()),
                        )
                    )
                rows.extend(batch)
                for winner, group in groupby(batch, key=lambda r: r["winner"]):
                    span = list(group)
                    spans.append(
                        dict(
                            **keys,
                            winner=winner,
                            first=span[0]["seats"],
                            last=span[-1]["seats"],
                        )
                    )
                loss = regret(batch)
                risks.append(dict(**keys, **loss, minimax=preferred(loss)))
    write_csv(out / "school_fit.csv", rows)
    write_csv(out / "school_ranges.csv", spans)
    write_csv(out / "school_regret.csv", risks)
    loss = regret(rows)

    def baseline(r):
        return r["season"] == "rainy" and r["boundary"] == "open" and r["limit"] == 60

    return dict(
        max_regret=loss,
        minimax=preferred(loss),
        cases=len(rows),
        rainy_ranges=[r for r in spans if baseline(r)],
        rainy_224=next(r for r in rows if baseline(r) and r["seats"] == 224),
        rainy_regret=next(r for r in risks if baseline(r)),
    )
