"""Compare settlement travel and population-weighted travel without assigning residents to proxy branches."""

from collections import defaultdict

from infrastructure_access import tally
from infrastructure_routes import Homes, Search, Target
from population_households import write_csv


def centre(minutes, site, groups):
    group = groups.get(site, [])
    return dict(
        centre_min=round(minutes, 6) if site else None,
        centre_site=site,
        centre_stop=group[0]["stop_id"] if group else "",
        centre_position=group[0]["position"] if group else "",
        centre_tied_sites="|".join(r["site_id"] for r in group),
    )


def access(reference, sites, places, out):
    home = Homes(reference)
    if (
        len(home.index) != len(home.ids)
        or set(home.place_ids) != set(places)
        or home.people.sum() != 1318200
    ):
        raise ValueError("Unexpected G2 origins")
    national, by_place, catches, centres = [], [], [], []
    for service in sorted({r["service"] for r in sites.values()}):
        stops = defaultdict(list)
        for k, r in sorted(sites.items()):
            if r["service"] == service:
                stops[r["stop_id"]].append(r)
        # A shared proxy is a single choice for timing. Count every branch in supply.
        groups = {g[0]["site_id"]: g for g in stops.values()}
        for season in ("dry", "rainy"):
            foot = home.network.targets(stops, mode="walk", season=season)
            for pid in places:
                t, _, _, stop = foot.get(pid, (None, None, None, None))
                site = stops[stop][0]["site_id"] if stop else ""
                centres.append(
                    dict(
                        service=service,
                        season=season,
                        mode="walk",
                        place_id=pid,
                        **centre(t, site, groups),
                    )
                )
            for case in ("official", "plus15"):
                targets = []
                for k, g in groups.items():
                    first = g[0]
                    extra = (
                        15 if case == "plus15" and first["position"] == "centre" else 0
                    )
                    targets.append(
                        Target(
                            id=k,
                            stop=first["stop_id"],
                            dry=extra,
                            rainy=extra,
                            door=first["door_id"],
                        )
                    )
                search = Search(home.network, targets, season)
                times, chosen = search.all(home)
                keys = dict(service=service, case=case, season=season)
                n, p, c = tally(home, times, chosen, search.ids, keys)
                n.update(
                    destinations=sum(map(len, groups.values())),
                    distinct_stops=len(stops),
                )
                total_proxy = 0
                for r in c:
                    g = groups[r["site_id"]]
                    r.update(
                        stop_id=g[0]["stop_id"],
                        position=g[0]["position"],
                        tied_sites="|".join(s["site_id"] for s in g),
                    )
                    if r["position"] == "centre":
                        total_proxy += r["residents"]
                n.update(proxy_residents=total_proxy)
                if sum(r["residents"] for r in c) + n["unreachable"] != n["residents"]:
                    raise ValueError("Nearest groups do not balance")
                for r in p:
                    pid = r["place_id"]
                    if r["residents"] != int(places[pid]["residents"]):
                        raise ValueError(f"Unexpected origin weight for {pid}")
                    t, idx = search.best.get(
                        home.network.stops[pid]["node_id"], (None, None)
                    )
                    route = centre(
                        t, search.ids[idx] if idx is not None else "", groups
                    )
                    r.update(
                        route,
                        plurality_tied_sites="|".join(
                            s["site_id"] for s in groups.get(r["plurality_site"], [])
                        ),
                    )
                    if case == "official":
                        centres.append(
                            dict(
                                service=service,
                                season=season,
                                mode="mixed",
                                place_id=pid,
                                **route,
                            )
                        )
                national.append(n)
                by_place.extend(p)
                catches.extend(c)
    out.mkdir()
    for name, rows in (
        ("national", national),
        ("places", by_place),
        ("catchments", catches),
        ("centres", centres),
    ):
        write_csv(out / (name + ".csv"), rows)
    return dict(
        origins=len(home.ids),
        residents=int(home.people.sum()),
        settlements=len(places),
        centre_runs=len(centres),
        weighted_runs=len(national),
    )
