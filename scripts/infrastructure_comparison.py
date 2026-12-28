"""Offer a direct M2 same-place walk as an alternative to joining the regional road."""

import csv
import gzip
import numpy as np

from infrastructure_routes import Homes, Search
from infrastructure_access import tally, targets, select
import infrastructure_payday as pay
import population_households as ph

CASES = {
    "cash": ("cash", "network"),
    "wallet": ("wallet", "network"),
    "signal_loss": ("wallet", "signal_loss"),
}


def improve(group, local, season):
    _, times, chosen = group
    origin, index, metres = local
    dt = metres * (0.06 / (3.0 if season == "dry" else 2.0))
    better = (dt < times[origin]) | ((dt == times[origin]) & (index < chosen[origin]))
    a, b = times.copy(), chosen.copy()
    a[origin[better]], b[origin[better]] = dt[better], index[better]
    return a, b


def load(home, sites, out):
    result = {k: ([], [], []) for k in CASES}
    keys = {
        k: {
            s["site_id"]: i
            for i, s in enumerate(
                sorted(select(sites, *pair), key=lambda s: s["site_id"])
            )
        }
        for k, pair in CASES.items()
    }
    where = {s["site_id"]: s["place_id"] for s in sites}
    with gzip.open(
        out / "local/nearest.csv.gz", "rt", encoding="utf-8", newline=""
    ) as stream:
        for r in csv.DictReader(stream):
            key = r["service"]
            i = home.index[r["door_id"]]
            if home.places[i] != where[r["site_id"]]:
                raise ValueError("Local walk crosses settlements")
            j = keys[key][r["site_id"]]
            a, b, m = result[key]
            a.append(i)
            b.append(j)
            m.append(float(r["metres"]))
    return {k: tuple(np.array(v) for v in args) for k, args in result.items()}


def build(reference, population, out, home=None):
    if home is None:
        home = Homes(reference)
    sites = list(ph.read_csv(out / "sites.csv"))
    local = load(home, sites, out)
    national, places, network = [], [], {}
    for key, (service, case) in CASES.items():
        for season in ("dry", "rainy"):
            search = Search(
                home.network, targets(select(sites, service, case), case), season
            )
            ids = search.ids
            old, i = search.all(home)
            t, j = improve((ids, old, i), local[key], season)
            quicker = t < old - 1e-6
            different = i != j
            n, p, _ = tally(
                home, t, j, ids, dict(service=service, case=case, season=season)
            )
            n.update(
                quicker=int(home.people[quicker].sum()),
                changed=int(home.people[different].sum()),
            )
            national.append(n)
            places.extend(p)
            if key == "wallet":
                network[season] = (ids, t, j)
            if key == "signal_loss" and season == "rainy":
                network["signal"] = (ids, t, j)
    # Retain the original pre-positioning, even if the alternative reassigns demand.
    forecast = {
        r["site_id"]: int(r["stock"])
        for r in ph.read_csv(out / "payday/agents.csv")
        if r["run"] == "dry-planned"
    }
    eligible = {s["site_id"]: s for s in select(sites, "wallet", "network")}
    sample = pay.draw(pay.origins(population, home), pay.BASE_SEED)
    runs, origins, counters = [], [], []
    for case in pay.CASES:
        for policy in pay.TILLS:
            n, p, a = pay.simulate(
                home, sample, network, policy, forecast, eligible, case, pay.BASE_SEED
            )
            runs.append(n)
            origins.extend(p)
            counters.extend(a)
    refit(home, network, eligible, forecast, population, out)
    folder = out / "sensitivity"
    folder.mkdir()
    for name, rows in [
        ("access", national),
        ("places", places),
        ("payday", runs),
        ("origins", origins),
        ("agents", counters),
    ]:
        ph.write_csv(folder / (name + ".csv"), rows)
    return {"journeys": len(places), "mornings": len(runs)}


def refit(home, network, eligible, forecast, population, out):
    """Repeat the same draw, agents and hours with a dry local-walk forecast."""
    frame = pay.origins(population, home)
    ids, t, i = network["dry"]
    all_origins = np.array(frame)
    eligible_origins = all_origins[t[all_origins] <= pay.TO_VISIT]
    demand = np.bincount(i[eligible_origins], minlength=len(ids)).tolist()
    plan = dict(zip(ids, pay.allocate(demand, pay.STOCK), strict=True))
    folder = out / "refit"
    folder.mkdir()
    ph.write_csv(
        folder / "plan.csv",
        (
            dict(site_id=s, regional=forecast[s], local=plan[s], local_households=d)
            for s, d in zip(ids, demand, strict=True)
        ),
    )
    rows, places, agents = [], [], []
    for seed in range(pay.BASE_SEED, pay.BASE_SEED + 9):
        draw = pay.draw(frame, seed)
        for slot in (3, 4, 6) if seed == pay.BASE_SEED else (4,):
            for case in pay.CASES:
                for policy in (*pay.TILLS, "local", "local_split"):
                    changed = policy.startswith("local")
                    detail = changed and seed == pay.BASE_SEED and slot == 4
                    n, p, a = pay.simulate(
                        home,
                        draw,
                        network,
                        policy,
                        plan if changed else forecast,
                        eligible,
                        case,
                        seed,
                        slot,
                        detail,
                    )
                    rows.append(n)
                    if detail:
                        places.extend(p)
                        agents.extend(a)
    ph.write_csv(folder / "trials.csv", rows)
    ph.write_csv(folder / "places.csv", places)
    ph.write_csv(folder / "agents.csv", agents)
