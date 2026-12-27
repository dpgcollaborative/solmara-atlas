"""Population benchmarks for outbound M2 journeys to the authored G2 services."""

from collections import defaultdict
import csv
import gzip
import io
from itertools import product
from pathlib import Path

import numpy as np

import mobility_n_data as m2_data
from mobility_profiles import BLOCKED, PROFILES, STATUSES, UNKNOWN, WEATHER
from mobility_route import Network
import service_journey_regional as regional

SCENARIOS = tuple(product(PROFILES, WEATHER, range(2)))
MODES = ("walk", "mixed")
TIMES = ("local_resolved_30min", "local_resolved_60min")


def direct(status, seconds, people):
    """One resident weight per door. Time limits include assisted trips."""
    counts = np.bincount(status, weights=people, minlength=4).astype(int)
    return [
        *counts,
        *(people[(status < UNKNOWN) & (seconds <= t)].sum() for t in (1800, 3600)),
    ]


def combine(people, first_blocked, connected, last, destination, local):
    """Regional access is unassessed. Only a local leg can establish a barrier."""
    totals = np.zeros((len(people), 7), dtype=int)
    blocked = people if last == BLOCKED else first_blocked
    totals[connected, BLOCKED] = blocked[connected]
    totals[connected, UNKNOWN] = (people - blocked)[connected]
    totals[~connected, 4] = people[~connected]
    # The destination's own residents go straight to the service door.
    totals[destination] = [*local[:4], 0, *local[4:]]
    return totals


def _origins(m2, network):
    places = m2_data.catalogue(m2)
    ids = sorted(places)
    people = np.array([places[k]["residents"] for k in ids])
    if (
        set(network["places"]) != places.keys()
        or len(ids) != 415
        or people.sum() != 1318200
    ):
        raise ValueError("Expected all 415 G2 places and 1,318,200 residents")
    index = {k: i for i, k in enumerate(ids)}
    first = {case: np.full(len(ids), -1, int) for case in SCENARIOS}
    stops = {}
    with (m2 / "stops.csv").open(newline="", encoding="utf-8") as stream:
        for r in csv.DictReader(stream):
            key = r["place_id"]
            i = index[key]
            case = r["profile"], r["weather"], int(r["proposal"])
            stop = int(r["stop_node"])
            counts = [int(r[c]) for c in STATUSES]
            if (
                first[case][i] != -1
                or min(counts) < 0
                or sum(counts) != people[i]
                or stops.setdefault(key, stop) != stop
            ):
                raise ValueError(f"Inconsistent M2 stop weights at {key} for {case}")
            first[case][i] = counts[BLOCKED]
    if any((b < 0).any() for b in first.values()):
        raise ValueError("Missing M2 settlement benchmark")
    return ids, people, first, stops


def _local(m2, place, services, population, stop):
    """Batch all goals in one place, with the destination as each tree root."""
    data = m2_data.load(m2, place)
    doors = {r[1]: r[0] for r in data["doors"]}
    goals = [doors[s["door_id"]] for s in services]
    nodes = np.array([r[0] for r in data["doors"]])
    weights = np.array([r[3] for r in data["doors"]])
    if len(doors) != len(nodes) or weights.sum() != population or data["stop"] != stop:
        raise ValueError(f"Inconsistent M2 door or stop controls at {place}")
    graph = Network(data)
    for case in SCENARIOS:
        for site, tree in zip(services, graph.solve(goals, *case), strict=True):
            local = direct(tree.status[nodes], tree.seconds[nodes], weights)
            status = int(tree.status[stop])
            seconds = "" if status == BLOCKED else round(float(tree.seconds[stop]), 3)
            yield site["site_id"], case, local, status, seconds


def build(m2: Path, network: dict, sites: list[dict], out: Path):
    """Write direct, national and origin counts for each authored service separately."""
    groups = defaultdict(list)
    seen = set()
    for s in sites:
        if s["source"] == "authored":
            if s["site_id"] in seen:
                raise ValueError(f"Duplicate site {s['site_id']}")
            seen.add(s["site_id"])
            groups[s["place_id"]].append(s)
    ids, people, first, stops = _origins(m2, network)
    columns = [
        "site_id",
        "profile",
        "weather",
        "mode",
        "proposal",
        *STATUSES,
        "disconnected",
        *TIMES,
    ]
    with (
        (out / "local.csv").open("x", newline="", encoding="utf-8") as lf,
        (out / "national.csv").open("x", newline="", encoding="utf-8") as nf,
        (out / "places.csv.gz").open("xb") as raw,
        gzip.GzipFile(
            filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6
        ) as compressed,
        io.TextIOWrapper(compressed, newline="", encoding="utf-8") as pf,
    ):
        local_writer, national, places = map(csv.writer, (lf, nf, pf))
        local_writer.writerow(
            [
                "site_id",
                "place_id",
                "profile",
                "weather",
                "proposal",
                *STATUSES,
                *TIMES,
                "stop_status",
                "stop_seconds",
            ]
        )
        national.writerow(columns)
        places.writerow(["place_id", *columns])
        for place, services in sorted(groups.items()):
            i = ids.index(place)
            services.sort(key=lambda s: s["site_id"])
            # G2's public costs are symmetric. Each reverse search covers all
            # origins, profiles, proposals and services sharing this stop.
            masks = {}
            for mode, wx in product(MODES, WEATHER):
                reachable = regional.paths(network, place, mode, wx)
                masks[mode, wx] = np.array([k in reachable for k in ids])
            for site, case, local, last, seconds in _local(
                m2, place, services, people[i], stops[place]
            ):
                p, wx, phase = case
                local_writer.writerow(
                    [site, place, *case, *local, STATUSES[last], seconds]
                )
                for mode in MODES:
                    group = [site, p, wx, mode, phase]
                    rows = combine(people, first[case], masks[mode, wx], last, i, local)
                    if not np.array_equal(rows[:, :5].sum(axis=1), people):
                        raise ValueError(f"Inconsistent population counts for {group}")
                    national.writerow([*group, *rows.sum(axis=0)])
                    places.writerows(
                        [k, *group, *r] for k, r in zip(ids, rows.tolist())
                    )
