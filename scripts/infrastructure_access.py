"""Comparable door catchments, with the time and precision of the service made explicit."""

from dataclasses import replace
import numpy as np

from infrastructure_routes import Homes, Search, target
from infrastructure_sites import operating
import population_households as ph

DAYS = {"tuesday": 2, "saturday": 6, "sunday": 7}
RUNS = {
    "markets": ["authored", "network", "regular", "plus15", *DAYS],
    "cash": ["authored", "network", *DAYS],
    "wallet": ["authored", "network", "signal_loss"],
    "atms": ["authored", "network", "sunday"],
    "bankBranches": ["authored", "network"],
    "hospitals": ["authored", "network", "plus15"],
    "healthCentres": ["authored", "network", "plus15"],
    "nursingStations": ["authored", "network", "plus15"],
    "civilOffices": ["authored", "network", "plus15"],
    "idCentres": ["authored", "network", "plus15"],
    "welfareOffices": ["authored", "network", "plus15"],
}
LIMITS = (15, 30, 60, 120)


def select(sites, service, case):
    if case not in RUNS.get(service, ()):
        raise ValueError(f"Unknown comparison {service}/{case}")

    def matches(s):
        if service in ("cash", "wallet"):
            if s["cash_out"] != "1" or (
                service == "wallet" and s["service"] != "moneyAgents"
            ):
                return False
        elif service != s["service"]:
            return False
        if case in DAYS:
            return operating(s, DAYS[case], 600)
        if case == "regular":
            return s["tier"] in ("town", "wholesale")
        if case == "signal_loss":
            return s["outdoor"] == "stronger"
        return case != "authored" or s["source"] == "authored"

    return [s for s in sites if matches(s)]


def targets(sites, case):
    for s in sites:
        t = target(s)
        if case == "plus15" and s["position"] == "centre":
            t = replace(t, dry=15.0, rainy=15.0)
        yield t


def median(t, weights):
    cumulative = np.cumsum(weights)
    return (
        round(float(t[np.searchsorted(2 * cumulative, cumulative[-1])]), 3)
        if len(t)
        else None
    )


def hist(index, weights, size):
    return np.bincount(index, weights=weights, minlength=size).astype(int)


def tally(home, t, chosen, ids, keys):
    pop = home.people
    n = len(home.place_ids)
    finite = np.isfinite(t)

    def by_place(w):
        return hist(home.group, w, n)

    groups = {"residents": by_place(pop), "unreachable": by_place(pop * ~finite)}
    for limit in LIMITS:
        groups["within" + str(limit)] = by_place(pop * (t <= limit))
    # Weighted medians exclude households disconnected by this run.
    by_time = np.argsort(t[finite], kind="stable")
    minutes, people, g = (
        t[finite][by_time],
        pop[finite][by_time],
        home.group[finite][by_time],
    )
    national = dict(
        **keys,
        destinations=len(ids),
        p50_min=median(minutes, people),
        **{k: int(v.sum()) for k, v in groups.items()},
    )
    order = np.argsort(g, kind="stable")
    ends = np.cumsum(np.bincount(g, minlength=n))
    dest = chosen[finite][by_time]
    places = []
    for i, place in enumerate(home.place_ids.tolist()):
        section = order[ends[i - 1] if i else 0 : ends[i]]
        weights = people[section]
        main = ""
        if len(section):
            counts = hist(dest[section], weights, len(ids))
            main = ids[int(np.argmax(counts))]
        places.append(
            dict(
                **keys,
                place_id=place,
                p50_min=median(minutes[section], weights),
                plurality_site=main,
                **{k: int(v[i]) for k, v in groups.items()},
            )
        )
    subscribers = hist(dest, people, len(ids))
    close = hist(dest, people * (minutes <= 60), len(ids))
    catches = [
        dict(**keys, site_id=k, residents=int(v), within60=int(close[i]))
        for i, (k, v) in enumerate(zip(ids, subscribers, strict=True))
    ]
    return national, places, catches


def build(reference, population, out, home=None):
    if home is None:
        home = Homes(reference)
    sites = list(ph.read_csv(out / "sites.csv"))
    national, places, catches = [], [], []
    for service, cases in RUNS.items():
        for case in cases:
            selected = select(sites, service, case)
            for season in ("dry", "rainy"):
                search = Search(home.network, targets(selected, case), season)
                times, chosen = search.all(home)
                if (
                    service == "hospitals"
                    and case == "authored"
                    and not np.allclose(
                        times, home.control[season, False], rtol=0.0, atol=0.000001
                    )
                ):
                    raise ValueError("G2 hospital regression")
                n, p, c = tally(
                    home,
                    times,
                    chosen,
                    search.ids,
                    dict(service=service, case=case, season=season),
                )
                national.append(n)
                places.extend(p)
                catches.extend(c)
    folder = out / "access"
    folder.mkdir()
    for name, rows in [
        ("national", national),
        ("places", places),
        ("catchments", catches),
    ]:
        ph.write_csv(folder / (name + ".csv"), rows)
    return {"runs": len(national), "origins": len(home.ids), "regions": len(places)}
