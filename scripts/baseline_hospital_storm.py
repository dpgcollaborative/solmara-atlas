"""Reapply crossing inspections to C3 channel sections, then route from G2 stops."""

from collections import defaultdict
from math import isclose

from climate_event import INCREASES, scenario
from population_households import read_csv
from reconcile_verify import keyed
from storm_runoff import exceeds, section

FLOORS = (0.001, 0.000975, 0.0009, 0.0011)
FERRIES = ("FR-01", "FR-02")
BRENNA = "TC-TN-9080301_-42919699"
EASTMERE = "ST-0012"


def screening(source):
    """Reuse the stored section precision. Release only slopes held at the old floor."""
    flags = defaultdict(set)
    crossings = defaultdict(set)
    thresholds = []
    for r in read_csv(source / "crossings.csv"):
        key, soil, pct = r["crossing_id"], r["soil"], int(r["increase_pct"])
        seen = crossings[pct, soil]
        if key in seen or pct not in INCREASES or soil not in ("B", "C"):
            raise ValueError(f"Unexpected C3 crossing record {key}")
        seen.add(key)
        values = {
            k: float(r[k])
            for k in ("bed_m", "bank_m", "manning", "slope", "runoff_m3", "raw_grade")
        }
        if values["slope"] == 0.001:
            values["slope"] = values["raw_grade"]
        # At a fixed depth, conveyance is proportional to the square root of slope.
        at_unit = section(
            values["bank_m"], 1.25 * values["bed_m"], 1.0, values["manning"]
        )
        threshold = (values["runoff_m3"] / 86400 / at_unit) ** 2
        for floor in FLOORS:
            pause = bool(exceeds(values, 1, floor))
            if floor == 0.001 and pause != (r["flag"] == "all"):
                raise ValueError(f"C3 inspection mismatch at {key}")
            if pause:
                flags[pct, soil, floor].add(key)
        thresholds.append(
            dict(
                crossing_id=key,
                soil=soil,
                increase_pct=pct,
                raw_grade=r["raw_grade"],
                bank_m=r["bank_m"],
                low_stage_m=r["lower_m"],
                critical_slope=round(float(threshold), 10),
                **{
                    f"flag_{round(f * 1e6)}": int(key in flags[pct, soil, f])
                    for f in FLOORS
                },
            )
        )
    if (
        len(thresholds) != 1368
        or len(crossings) != 8
        or any(
            len(keys) != 171 or keys != crossings[0, "B"] for keys in crossings.values()
        )
    ):
        raise ValueError("Incomplete C3 inspection records")
    plans = {}
    for pct in INCREASES:
        for floor in FLOORS:
            wet = flags[pct, "C", floor]
            plans[pct, floor, "combined"] = wet & flags[pct, "B", floor]
            plans[pct, floor, "expanded"] = wet
    return plans, thresholds


def components(network, closed, places):
    """Return each public stop's component, naming it by the first place ID."""
    graph, blocked = network._graph("mixed", "rainy", closed)
    membership = {}
    for p in sorted(places):
        start = network._node(p)
        if start in membership:
            continue
        queue = [start]
        membership[start] = p
        while queue:
            node = queue.pop()
            for other, _, _ in graph.get(node, ()):
                if other not in membership:
                    membership[other] = p
                    queue.append(other)
    return membership, blocked


def compare(source, network, places, rosters):
    plans, thresholds = screening(source)
    controls = keyed(source / "hospital.csv", ["scenario", "place_id"])
    totals, origins, groups = [], [], []
    for (pct, floor, policy), crossings in plans.items():
        closed = sorted(crossings) + list(FERRIES)
        label = scenario(policy, pct)
        membership, blocked = components(network, closed, places)
        for roster, sites in rosters.items():
            case = f"{label}_{round(floor * 1e6)}_{roster}"
            stops = defaultdict(list)
            supply = defaultdict(list)
            for s in sites:
                stops[s["stop_id"]].append(s["site_id"])
                node = network._node(s["stop_id"])
                if node in membership and node not in blocked:
                    supply[membership[node]].append(s["site_id"])
            routes = network.targets(stops, "mixed", "rainy", closed)
            isolated = isolated_places = 0
            people = defaultdict(int)
            counts = defaultdict(int)
            for pid, n in sorted(places.items()):
                component = membership[network._node(pid)]
                minutes, _, _, stop = routes.get(pid, (None, None, None, ""))
                if bool(stop) != bool(supply[component]):
                    raise ValueError(f"Route and component disagree at {case} {pid}")
                if not stop:
                    isolated_places += 1
                    isolated += n
                if floor == 0.001 and roster == "five":
                    row = controls.pop((label, pid))
                    if (
                        stop != row["service_id"]
                        or n != int(row["residents"])
                        or bool(stop) != bool(row["minutes"])
                        or stop
                        and not isclose(minutes, float(row["minutes"]), abs_tol=1e-8)
                    ):
                        raise ValueError(
                            f"Storm journey differs from C3 at {case} {pid}"
                        )
                people[component] += n
                counts[component] += 1
                origins.append(
                    dict(
                        scenario=case,
                        place_id=pid,
                        residents=n,
                        component=component,
                        stop_id=stop,
                        site_ids="|".join(stops.get(stop, ())),
                        minutes=round(minutes, 6) if stop else None,
                    )
                )
            for component, n in sorted(people.items()):
                groups.append(
                    dict(
                        scenario=case,
                        component=component,
                        places=counts[component],
                        residents=n,
                        hospitals=len(supply[component]),
                        site_ids="|".join(supply[component]),
                    )
                )
            totals.append(
                dict(
                    scenario=case,
                    climate_case=label,
                    roster=roster,
                    increase_pct=pct,
                    policy=policy,
                    slope_floor=floor,
                    crossings=len(crossings),
                    brenna_paused=int(BRENNA in crossings),
                    paused_crossings="|".join(sorted(crossings)),
                    isolated_places=isolated_places,
                    isolated=isolated,
                    eastmere_min=round(routes[EASTMERE][0], 6)
                    if EASTMERE in routes
                    else None,
                    eastmere_stop=routes[EASTMERE][3] if EASTMERE in routes else "",
                )
            )
    if controls:
        raise ValueError("Incomplete C3 journey comparison")
    return dict(
        storms=totals, storm_places=origins, components=groups, thresholds=thresholds
    )
