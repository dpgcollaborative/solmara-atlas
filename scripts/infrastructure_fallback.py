"""Remove one market at a time from I1's all-week network and its approach sensitivity."""

import argparse
from pathlib import Path

import numpy as np

from infrastructure_access import select, targets
from infrastructure_routes import Homes, Search
from population_households import read_csv, write_csv


def loss(before, after, people):
    """Count a loss only if this origin was initially within the inclusive hour."""
    served = before <= 60
    lost = served & (after > 60)
    reachable = np.isfinite(after)
    delayed = lost & reachable
    if np.any(after < before - 1e-8):
        raise ValueError("Removing a market improved the trip")
    extra = None
    if np.any(delayed):
        extra = round(
            float(
                np.average(after[delayed] - before[delayed], weights=people[delayed])
            ),
            3,
        )
    return dict(
        served60=int(people[served].sum()),
        after60=int(people[after <= 60].sum()),
        lost60=int(people[lost].sum()),
        cut=int(people[np.isfinite(before) & ~reachable].sum()),
        cut60=int(people[lost & ~reachable].sum()),
        mean_extra_min=extra,
    ), lost


def build(reference: Path, population: Path, out: Path, home=None):
    folder = out / "fallback"
    if folder.exists() or any(
        out.resolve().is_relative_to(p.resolve()) for p in (reference, population)
    ):
        raise FileExistsError("Use a fresh fallback output outside G2 and P1")
    if home is None:
        home = Homes(reference)
    sites = select(list(read_csv(out / "sites.csv")), "markets", "network")
    names = {p["place_id"]: p["name"] for p in read_csv(population / "places.csv")}
    controls = {
        (r["case"], r["season"]): int(r["within60"])
        for r in read_csv(out / "access/national.csv")
        if r["service"] == "markets"
    }
    if len(sites) != 44 or set(home.place_ids) != names.keys():
        raise ValueError("Expected all 44 markets and matching P1 settlements")
    rows, places = [], []
    for case in ("network", "plus15"):
        destinations = list(targets(sites, case))
        for season in ("dry", "rainy"):
            baseline = Search(home.network, destinations, season)
            before, nearest = baseline.all(home)
            if int(home.people[before <= 60].sum()) != controls[case, season]:
                raise ValueError(
                    f"Market comparison differs from I1 for {case}/{season}"
                )
            for site in sites:
                key = site["site_id"]
                other = Search(
                    home.network, [t for t in destinations if t.id != key], season
                )
                after, choice = other.all(home)
                measures, lost = loss(before, after, home.people)
                first = (before <= 60) & (nearest == baseline.ids.index(key))
                if np.any(lost & ~first):
                    raise ValueError(f"Non-user lost access on closure of {key}")
                keys = dict(site_id=key, case=case, season=season)
                counts = np.bincount(
                    home.group[lost],
                    weights=home.people[lost],
                    minlength=len(home.place_ids),
                )
                for i in np.flatnonzero(counts):
                    place = home.place_ids[i]
                    places.append(
                        dict(
                            **keys,
                            place_id=place,
                            place=names[place],
                            lost60=int(counts[i]),
                        )
                    )
                # A tie can retain one-hour access even if the original selection closes.
                picked = int(home.people[first].sum())
                switches = np.bincount(
                    choice[lost & (choice >= 0)],
                    weights=home.people[lost & (choice >= 0)],
                    minlength=len(other.ids),
                )
                rows.append(
                    dict(
                        **keys,
                        place_id=site["place_id"],
                        name=site["name"],
                        tier=site["tier"],
                        **measures,
                        nearest60=picked,
                        alternative60=picked - measures["lost60"],
                        affected_places=int(np.count_nonzero(counts)),
                        main_fallback=other.ids[int(switches.argmax())]
                        if switches.any()
                        else "",
                        main_fallback_residents=int(switches.max()),
                    )
                )
    folder.mkdir()
    write_csv(folder / "markets.csv", rows)
    write_csv(folder / "places.csv", places)
    return dict(closures=len(rows), place_rows=len(places))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "population", "out"):
        parser.add_argument(name, type=Path)
    print(build(**vars(parser.parse_args())))
