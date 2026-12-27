"""First-contact screening and a paired, equal-load exchange for shared services."""

from collections import Counter, defaultdict
from contextlib import closing

import numpy as np

from infrastructure_routes import Homes, Search, Target
from population_households import open_db, read_csv, write_csv

SERETA, SALVET = "LC-020102-04", "ST-0208"
LANTERN, QUAY = "HF-058", "HF-009"
PAIRS = ((SERETA, LANTERN, QUAY), (SALVET, QUAY, LANTERN))


def exchange_stops(sites, times, season):
    for p, old, new in PAIRS:
        for extra in (0, 15):
            before = times[p][sites[old]["stop_id"]] + (extra if old == LANTERN else 0)
            after = times[p][sites[new]["stop_id"]] + (extra if new == LANTERN else 0)
            yield dict(
                place_id=p,
                season=season,
                proxy_minutes=extra,
                before_id=old,
                after_id=new,
                before_min=round(before, 6),
                after_min=round(after, 6),
                saving_min=round(before - after, 6),
            )


def health_screen(root, places, sites, times, run, rows):
    groups = defaultdict(list)
    for k, s in sites.items():
        if s["service"] in ("healthCentres", "nursingStations"):
            groups[s["commune_code"], s["kind"]].append(k)
    origins, loads = Counter(), Counter()
    counts = Counter(
        dict.fromkeys(
            (
                "within60",
                "beyond60",
                "unreachable",
                "alternative",
                "alternative_plus15",
            ),
            0,
        )
    )
    saved = set()
    seen = set()
    for r in read_csv(root / "directory/assignments.csv"):
        p, k, n = r["place_id"], r["site_id"], int(r["residents"])
        if (p, k) in seen or n <= 0:
            raise ValueError(f"Invalid allocation at {p} and {k}")
        seen.add((p, k))
        origins[p] += n
        loads[k] += n
        s = sites[k]
        current = times[p].get(s["stop_id"])
        status = (
            "unreachable"
            if current is None
            else ("within60" if current <= 60 else "beyond60")
        )
        counts[status] += n
        row = dict(
            scenario=run,
            place_id=p,
            site_id=k,
            residents=n,
            position=s["position"],
            minutes=None if current is None else round(current, 6),
            status=status,
        )
        for extra, suffix in ((0, ""), (15, "_plus15")):
            options = []
            for key in groups[places[p]["commune_code"], s["kind"]]:
                target = sites[key]
                t = times[p].get(target["stop_id"])
                if key != k and t is not None:
                    options.append(
                        (t + (extra if target["position"] == "centre" else 0), key)
                    )
            t, key = min(options, default=(None, ""))
            row["alternative" + suffix] = key
            row["minutes" + suffix + "_alternative"] = (
                None if t is None else round(t, 6)
            )
            row["common_services" + suffix] = (
                ",".join(
                    sorted(
                        set(s["services"].split(","))
                        & set(sites[key]["services"].split(","))
                    )
                )
                if key
                else ""
            )
            if status == "beyond60" and t is not None and t <= 60:
                counts["alternative" + suffix] += n
                if extra:
                    saved.add(p)
        rows.append(row)
    if origins != {k: int(p["residents"]) for k, p in places.items()} or loads != {
        k: int(s["assigned_residents"])
        for k, s in sites.items()
        if s["service"] in ("healthCentres", "nursingStations")
    }:
        raise ValueError("First-contact margins differ")
    return dict(**counts, places_plus15=len(saved))


def example(home, idx, seasonal, n):
    """Choose one illustrative set of whole doors with strictly shorter rainy trips."""
    # Treat differences below the published precision as ties.
    robust = np.round(np.minimum(seasonal["rainy"], seasonal["rainy_plus15"]), 6)
    order = np.lexsort((home.ids[idx], -robust))
    selected = []
    for j in order:
        count = int(home.people[idx[j]])
        if robust[j] > 0 and count <= n:
            selected.append(j)
            n -= count
        if n == 0:
            return np.array(selected)
    raise ValueError("Could not construct an exact illustrative swap")


def door_comparison(ref, pop, sites, assigned, size, out, report):
    home = Homes(ref)
    with closing(open_db(pop / "people.sqlite")) as db:
        weights = {
            door: (p, n)
            for door, p, n in db.execute(
                "SELECT door_id,place_id,residents FROM doors WHERE place_id IN (?,?) AND residents>0",
                (SERETA, SALVET),
            )
        }
    if weights != {
        home.ids[i]: (home.places[i], home.people[i])
        for i in np.flatnonzero(np.isin(home.places, (SERETA, SALVET)))
    }:
        raise ValueError("Exchange weights differ between P2 and G2")
    times = {}
    for season in ("dry", "rainy"):
        for k in (LANTERN, QUAY):
            target = Target(id=k, stop=sites[k]["stop_id"], door=sites[k]["door_id"])
            times[k, season] = Search(home.network, [target], season).all(home)[0]
    rows, witness = [], []
    for p, before, after in PAIRS:
        idx = np.flatnonzero(home.places == p)
        weights = home.people[idx]
        people = int(weights.sum())
        pool = assigned[p, before]
        savings = {}
        details = []
        for season in ("dry", "rainy"):
            for extra in (0, 15):
                old = times[before, season][idx] + (extra if before == LANTERN else 0)
                new = times[after, season][idx] + (extra if after == LANTERN else 0)
                if not (np.all(np.isfinite(old)) and np.all(np.isfinite(new))):
                    raise ValueError("Disconnected exchange door")
                delta = old - new
                savings[season + ("_plus15" if extra else "")] = delta
                faster = int(weights[delta > 0].sum())
                row = dict(
                    place_id=p,
                    season=season,
                    proxy_minutes=extra,
                    before_id=before,
                    after_id=after,
                    residents=people,
                    assigned=pool,
                    before_within60=int(weights[old <= 60].sum()),
                    after_within60=int(weights[new <= 60].sum()),
                    faster=faster,
                    eligible_min=max(0, pool + faster - people),
                    eligible_max=min(pool, faster),
                )
                details.append((row, delta, old, new))
        selected = example(home, idx, savings, size)
        counts = weights[selected]
        for row, delta, old, new in details:
            rows.append(
                dict(
                    **row,
                    example_residents=int(counts.sum()),
                    example_faster=int(counts[delta[selected] > 0].sum()),
                    example_before_within60=int(counts[old[selected] <= 60].sum()),
                    example_after_within60=int(counts[new[selected] <= 60].sum()),
                    example_person_minutes_saved=round(
                        float(counts @ delta[selected]), 6
                    ),
                )
            )
        for j in selected:
            witness.append(
                dict(
                    place_id=p,
                    door_id=home.ids[idx[j]],
                    residents=int(weights[j]),
                    hypothetical_before=before,
                    hypothetical_after=after,
                    **{
                        k + "_saving_min": round(float(v[j]), 6)
                        for k, v in savings.items()
                    },
                )
            )
    write_csv(out / "exchange_doors.csv", rows)
    write_csv(out / "exchange_example.csv", witness)
    report["exchange_doors"] = rows


def exchange(ref, pop, sites, health, out, report):
    base = {
        (r["place_id"], r["site_id"]): r["residents"]
        for r in health
        if r["scenario"] == "rainy_mixed"
    }
    size = base[SERETA, LANTERN]
    shared = sorted(
        set(sites[LANTERN]["services"].split(","))
        & set(sites[QUAY]["services"].split(","))
    )
    if (
        shared != ["antenatal", "immunisation", "outpatient"]
        or sites[LANTERN]["position"] != "centre"
        or sites[QUAY]["position"] != "entrance"
        or sites[QUAY]["commune_code"] != sites[LANTERN]["commune_code"]
        or size > base[SALVET, QUAY]
    ):
        raise ValueError("Facility or load constraints prevent the exchange")
    rows = []
    for p, old, new in PAIRS:
        for key, delta in ((old, -size), (new, size)):
            s = sites[key]
            before = base.get((p, key), 0)
            rows.append(
                dict(
                    place_id=p,
                    site_id=key,
                    position=s["position"],
                    before=before,
                    after=before + delta,
                    services=s["services"],
                    refers_to=s["refers_to"],
                )
            )
    for col in ("place_id", "site_id"):
        for k in {r[col] for r in rows}:
            if sum(r["after"] - r["before"] for r in rows if r[col] == k):
                raise ValueError("Exchange does not preserve margins")
    write_csv(out / "exchange.csv", rows)
    report.update(shared_services=shared, each_way=size)
    door_comparison(ref, pop, sites, base, size, out, report)
