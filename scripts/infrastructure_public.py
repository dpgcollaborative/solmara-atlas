"""Settlement alternatives for G2's public-service inventory, using P1 demand."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from heapq import heappop, heappush
from math import ceil, inf, isfinite
from pathlib import Path

import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

# Code, facility kind, label, agency, offering, simultaneous appointment desks,
# minutes per appointment. These describe illustrative public sessions only.
PROFILES = {
    "hospitals": (
        "HO",
        "district-hospital",
        "District Hospital",
        "MOH",
        "Hospital referral intake and birth and death notification",
        3,
        30,
    ),
    "healthCentres": (
        "HC",
        "health-centre",
        "Health Centre",
        "MOH",
        "Outpatient care, antenatal visits and immunisation",
        2,
        20,
    ),
    "nursingStations": (
        "NS",
        "nursing-station",
        "Nursing Station",
        "MOH",
        "First contact, community nursing and referral",
        1,
        30,
    ),
    "civilOffices": (
        "CR",
        "civil-registration-office",
        "Civil Registration Office",
        "CRPD",
        "Birth and death registration",
        1,
        20,
    ),
    "idCentres": (
        "ID",
        "id-centre",
        "National ID Centre",
        "NIA",
        "National ID enrolment, replacement requests and card collection",
        1,
        30,
    ),
    "welfareOffices": (
        "SW",
        "welfare-office",
        "District Social Welfare Office",
        "MSP",
        "Social registry updates and benefit application intake",
        2,
        30,
    ),
}
HEALTH = ("hospitals", "healthCentres", "nursingStations")
RUNS = ("dry_mixed", "rainy_mixed", "no_ferry")
PLANS = {"geography": "max_60", "concentrated": "min_time"}
LIMIT = 60
SESSION_MIN = 240
WEEKS = 48


def shortest(graph, origin):
    best = {origin: 0}
    queue = [(0, origin)]
    while queue:
        t, node = heappop(queue)
        if best[node] == t:
            for dest, dt in graph.get(node, ()):
                if t + dt < best.get(dest, inf):
                    best[dest] = t + dt
                    heappush(queue, (t + dt, dest))
    return best


def matrix(db, stops, run):
    """G2 minutes already include waits. A suspended ferry removes its edge."""
    column = "dry_mixed_min" if run == "dry_mixed" else "rainy_mixed_min"
    graph = defaultdict(list)
    for a, b, cost, ferry in db.execute(
        f"SELECT from_node,to_node,{column},ferry_id FROM net_edges"
    ):
        if cost is None or (ferry and run == "no_ferry"):
            continue
        if not isfinite(cost) or cost < 0:
            raise ValueError(f"Bad travel cost on {a} to {b}")
        graph[a].append((b, cost))
        graph[b].append((a, cost))
    result = {}
    for key, node in stops.items():
        times = shortest(graph, node)
        result[key] = {q: times[v] for q, v in stops.items() if v in times}
    return result


def inputs(reference, population):
    g2, p1 = reference / "SHA256SUMS", population / "SHA256SUMS"
    if digest(g2) != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    for root, manifest, paths in (
        (reference, g2, ("solmara.gpkg",)),
        (
            population,
            p1,
            (
                "population.json",
                "registration/places.csv",
                "inventory/sites.csv",
                "inventory/district_supply.csv",
            ),
        ),
    ):
        contents = set(manifest.read_text(encoding="utf-8").splitlines())
        for path in paths:
            if f"{digest(root / path)}  {path}" not in contents:
                raise ValueError(f"Different or missing input {path}")
    metadata = read(population / "population.json")
    check_identity(metadata)
    places = {
        r["place_id"]: r for r in ph.read_csv(population / "registration/places.csv")
    }
    for p in places.values():
        for key in ("residents", "births", "age18_plus"):
            p[key] = int(p[key])
    sites = list(ph.read_csv(population / "inventory/sites.csv"))
    named = [s for s in sites if s["supply_keys"] in PROFILES]
    visiting = [s for s in sites if s["scope"] == "outreach"]
    planned = {
        (r["district_code"], r["service"]): int(r["planned"])
        for r in ph.read_csv(population / "inventory/district_supply.csv")
        if r["service"] in PROFILES
    }
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        supply = {
            (d, k): (n, fixed)
            for d, k, n, fixed in db.execute(
                "SELECT district_code,service,planned,authored FROM district_supply"
            )
            if k in PROFILES
        }
        counts = Counter((s["district_code"], s["supply_keys"]) for s in named)
        if supply != {key: (n, counts[key]) for key, n in planned.items()}:
            raise ValueError("P1 offerings do not reconcile to G2")
        road = {
            node
            for a, b in db.execute(
                "SELECT from_node,to_node FROM net_edges WHERE dry_vehicle=1 AND rainy_vehicle=1 "
                "AND class IN ('main road','local road')"
            )
            for node in (a, b)
        }
        stops = dict(db.execute("SELECT id,node_id FROM net_stops WHERE kind='place'"))
        if stops.keys() != places.keys():
            raise ValueError("Expected the same P1 and G2 place IDs")
        for p, district, n, kind, seat, water, power, radio in db.execute("""
            SELECT p.place_id,p.district_code,p.residents,p.place_type,a.seat_id,
                   c.water,c.power,c.assessment FROM places p
            JOIN current_places c ON c.id=p.place_id JOIN adm2 a ON p.district_code=a.adm2_pcode
        """):
            if (district, n) != (places[p]["district_code"], places[p]["residents"]):
                raise ValueError(f"Different place controls at {p}")
            places[p].update(
                seat=p == seat,
                road=int(stops[p] in road),
                place_type=kind,
                water=water,
                power=power,
                radio=radio,
            )
        for key, node in db.execute(
            "SELECT id,node_id FROM net_stops WHERE kind='facility'"
        ):
            if any(s["site_id"] == key for s in named + visiting):
                stops[key] = node
        hospitals = {
            layout: {
                p
                for (p,) in db.execute(
                    f"SELECT id FROM hospital_candidates WHERE {plan}=1"
                )
            }
            for layout, plan in PLANS.items()
        }
        times = {run: matrix(db, stops, run) for run in RUNS}
    return places, planned, named, visiting, hospitals, times


def stop(site):
    return site["site_id"] if site["source"] == "authored" else site["place_id"]


def fixed(place, service, key, sequence=1, original=None):
    _, kind, label, operator, services, desks, minutes = PROFILES[service]
    original = original or {}
    name = f"{place['name']} {label}" + (f" {sequence}" if sequence > 1 else "")
    opening = {"ID-005": "07:00", "CR-005": "07:00", "HC-002": "09:00"}.get(
        key, "08:00"
    )
    approach = (
        "Regional road at centre" if place["road"] else "Check supply route on foot"
    )
    return dict(
        site_id=key,
        place_id=place["place_id"],
        place=place["name"],
        district_code=place["district_code"],
        service=service,
        kind=original.get("kind", kind),
        source="authored" if original else "scenario",
        name=original.get("name", name),
        operator=original.get("operator", operator),
        services=original.get("services", services),
        access=original.get("access", approach),
        days="12345",
        opens=opening,
        closes=f"{int(opening[:2]) + 8:02}:00",
        desks=desks,
        slot_min=minutes,
        appointment_slots=desks * (SESSION_MIN // minutes),
        scope="fixed",
        address_id=original.get("address_id", ""),
        link=original.get("link", ""),
        road=place["road"],
        power=original.get("power", place["power"]),
        water=place["water"],
        power_basis=original.get("basis", "place scenario"),
        paired_outdoor=place["radio"],
    )


def eligible(place, service, occupied):
    if service == "nursingStations":
        return (
            place["place_type"] in ("village", "highland-village")
            and place["residents"] >= 500
            and place["place_id"] not in occupied
        )
    return place["road"] and place["water"] == "piped" and place["power"] == "grid"


def distribute(local, service, quota, existing, candidates, wet, geographical):
    """Draw down a working catchment before siting the next desk or centre."""
    field = {"civilOffices": "births", "idCentres": "age18_plus"}.get(
        service, "residents"
    )
    demand = {p: row[field] for p, row in local.items()}
    unassigned = demand.copy()
    load = ceil(sum(demand.values()) / quota)
    counts = Counter(s["place_id"] for s in existing)
    options = set(candidates)

    def serve(destination, apply=False):
        left = load
        score = 0
        for t, p in sorted(
            (wet[destination][p], p)
            for p in local
            if wet[destination].get(p, inf) <= LIMIT
        ):
            taken = min(left, unassigned[p])
            if apply:
                unassigned[p] -= taken
            score += taken * (LIMIT - t)
            left -= taken
            if left == 0:
                break
        return score

    for site in existing:
        serve(stop(site), True)
    for _ in range(quota - len(existing)):

        def rank(p):
            first = (
                service in ("welfareOffices", "idCentres")
                and local[p]["seat"]
                and not counts[p]
            )
            score = serve(p) if geographical else 0
            return -first, -score, -demand[p] / (counts[p] + 1), p

        if not options:
            raise ValueError(f"No suitable settlement for {service}")
        selected = min(options, key=rank)
        counts[selected] += 1
        serve(selected, True)
        if service == "nursingStations":
            options.remove(selected)
        yield selected


def posts(residents, wet, candidates, destinations, count):
    """Prefer getting isolated communities within reach of any fixed health tier."""
    nearest = {
        p: min((wet[p].get(site, inf) for site in destinations), default=inf)
        for p in residents
    }
    available = set(candidates)

    def priority(q):
        isolated = uncovered = saved = 0
        for p, n in residents.items():
            t = wet[p].get(q, inf)
            if t <= LIMIT:
                if nearest[p] > 2 * LIMIT:
                    isolated += n
                if nearest[p] > LIMIT:
                    uncovered += n
                saved += n * max(0, min(nearest[p], 2 * LIMIT) - t)
        return -isolated, -uncovered, -saved, -residents[q], q

    for _ in range(count):
        if not available:
            raise ValueError("Too few suitable nursing station sites")
        selected = min(available, key=priority)
        available.remove(selected)
        for p in residents:
            nearest[p] = min(nearest[p], wet[p].get(selected, inf))
        yield selected


def allocate(places, planned, original, visiting, hospitals, wet, layout):
    sites = [s.copy() for s in original]
    occupied = {s["place_id"] for s in sites if s["service"] in HEALTH}
    occupied.update(s["place_id"] for s in visiting if s["kind"] == "health-outreach")
    districts = sorted({r["district_code"] for r in places.values()})
    prefix = "I1-P" if layout == "geography" else "I1-C"
    # Finish the entire hospital and health centre network before siting posts.
    for service, profile in PROFILES.items():
        tier = [stop(s) for s in sites if s["service"] in HEALTH]
        for district in districts:
            local = {
                p: row for p, row in places.items() if row["district_code"] == district
            }
            quota = planned[district, service]
            existing = [
                s for s in sites if s["service"] == service and s["place_id"] in local
            ]
            if len(existing) == quota:
                continue
            counts = Counter(s["place_id"] for s in existing)
            candidates = {
                p for p, row in local.items() if eligible(row, service, occupied)
            }
            if service == "hospitals":
                additions = sorted(hospitals & candidates)
            elif service == "nursingStations" and layout == "geography":
                additions = posts(
                    {p: row["residents"] for p, row in local.items()},
                    wet,
                    candidates,
                    tier,
                    quota - len(existing),
                )
            else:
                additions = distribute(
                    local,
                    service,
                    quota,
                    existing,
                    candidates,
                    wet,
                    layout == "geography",
                )
            for number, p in enumerate(additions, 1):
                key = f"{prefix}-{district[3:]}-{profile[0]}-{number:02}"
                counts[p] += 1
                sites.append(fixed(local[p], service, key, counts[p]))
                if service in HEALTH:
                    occupied.add(p)
            if counts.total() != quota:
                raise ValueError(f"Unfilled quota in {district} for {service}")
    return sorted(sites, key=lambda s: s["site_id"])


def links(layout, fixed_sites, visiting, times):
    """Preserve written links even when another route would be faster."""
    fixed_by_id = {s["site_id"]: s for s in fixed_sites}
    named = {"HC-001": "HF-002", "ID-004": "ID-003", "CR-001": "PS-003"}
    for site in fixed_sites + visiting:
        key = site["site_id"]
        service = site.get("service")
        if key == "HF-001" or (service and service not in HEALTH):
            continue
        origin = key if service is None else stop(site)
        if site["link"]:
            target, basis = site["link"], "directory"
        elif key in named:
            target, basis = named[key], "story"
        elif service == "hospitals":
            target, basis = "HF-001", "national referral scenario"
        else:
            if key == "SW-003":
                pool = [
                    s
                    for s in fixed_sites
                    if s["service"] == "welfareOffices"
                    and s["district_code"] == site["district_code"]
                ]
            else:
                levels = (
                    ("hospitals",)
                    if service == "healthCentres"
                    else ("healthCentres", "hospitals")
                )
                pool = [s for s in fixed_sites if s["service"] in levels]
            _, target = min(
                (times["rainy_mixed"][origin][stop(s)], s["site_id"]) for s in pool
            )
            basis = "district scenario" if key == "SW-003" else "rainy route scenario"
        dest = stop(fixed_by_id[target])
        if service and site["source"] == "scenario":
            site["link"] = target
        day = {
            f"{run}_day": int(2 * matrix[origin].get(dest, inf) + SESSION_MIN <= 480)
            if service is None
            else None
            for run, matrix in times.items()
        }
        yield dict(
            layout=layout,
            site_id=key,
            target_id=target,
            role="visiting base" if service is None else "referral",
            basis=basis,
            origin_stop=origin,
            target_stop=dest,
            **{f"{run}_min": matrix[origin].get(dest) for run, matrix in times.items()},
            **day,
        )


def trip(row, sites):
    """Rerank with an illustrative extra local leg only at proxy destinations."""
    options = sorted(
        (row[stop(s)], s["site_id"], s["place_id"], s["source"] == "scenario")
        for s in sites
        if stop(s) in row
    )
    if not options:
        return dict(
            site_id="", proxy_min=None, plus15_min=None, backup_id="", backup_min=None
        )
    t, key, place, _ = options[0]
    second, backup = next(
        ((dt, k) for dt, k, p, _ in options if p != place), (None, "")
    )
    return dict(
        site_id=key,
        proxy_min=t,
        plus15_min=min(dt + 15 * proxy for dt, _, _, proxy in options),
        backup_id=backup,
        backup_min=second,
    )


def notifications(layout, sites, times):
    """Illustrative civil handoff, separate from a facility's own notification."""
    offices = [s for s in sites if s["service"] == "civilOffices"]
    for hospital in sites:
        if hospital["service"] == "hospitals":
            journey = trip(times["rainy_mixed"][stop(hospital)], offices)
            yield dict(
                layout=layout,
                hospital_id=hospital["site_id"],
                civil_id=journey["site_id"],
                rainy_mixed_min=journey["proxy_min"],
                backup_id=journey["backup_id"],
                backup_min=journey["backup_min"],
            )


def access(places, sites, layout, run, matrix, summary):
    for service in (*PROFILES, "health"):
        group = [
            s
            for s in sites
            if (
                s["service"] in HEALTH
                if service == "health"
                else s["service"] == service
            )
        ]
        totals = dict(
            places=len({s["place_id"] for s in group}),
            sites=len(group),
            within_60=0,
            beyond_hour=0,
            unreachable=0,
            within_60_plus15=0,
            backup_within_60=0,
        )
        for key, place in places.items():
            row = trip(matrix[key], group)
            n = place["residents"]
            t = row["proxy_min"]
            if t is None:
                totals["unreachable"] += n
            else:
                totals["within_60" if t <= LIMIT else "beyond_hour"] += n
                if row["plus15_min"] <= LIMIT:
                    totals["within_60_plus15"] += n
                if row["backup_min"] is not None and row["backup_min"] <= LIMIT:
                    totals["backup_within_60"] += n
            yield dict(
                layout=layout,
                scenario=run,
                service=service,
                place_id=key,
                residents=n,
                **row,
            )
        summary[service] = totals


def book(times, births, capacity, towns=None):
    """Try all reachable desks in the nearest town before offering another trip."""
    towns = towns or {key: key for key in capacity}
    remaining = capacity.copy()
    result = {}
    first, fallback = [], []
    for p, n in births.items():
        reachable = sorted((t, key) for key, t in times[p].items() if t <= LIMIT)
        result[p] = dict(
            first_choice=0,
            fallback=0,
            no_slot=n if reachable else 0,
            beyond_hour=n if times[p] and not reachable else 0,
            unreachable=0 if times[p] else n,
        )
        for t, key in reachable:
            queue = first if towns[key] == towns[reachable[0][1]] else fallback
            queue.append((t, p, key))
    for label, trips in (("first_choice", first), ("fallback", fallback)):
        for _, p, key in sorted(trips):
            taken = min(result[p]["no_slot"], remaining[key])
            result[p][label] += taken
            result[p]["no_slot"] -= taken
            remaining[key] -= taken
    return result


def appointments(places, sites, layout, run, matrix, summary):
    births = {p: row["births"] for p, row in places.items()}
    offices = [s for s in sites if s["service"] == "civilOffices"]
    towns = {s["site_id"]: s["place_id"] for s in offices}
    times = {
        p: {s["site_id"]: matrix[p][stop(s)] for s in offices if stop(s) in matrix[p]}
        for p in places
    }
    for days in (5, 4):
        capacity = {
            s["site_id"]: WEEKS * days * (s["appointment_slots"] // 2) for s in offices
        }
        totals = Counter()
        for p, counts in book(times, births, capacity, towns).items():
            totals.update(counts)
            yield dict(
                layout=layout,
                scenario=run,
                staffed_days=days,
                place_id=p,
                births=births[p],
                **counts,
            )
        summary[str(days)] = dict(
            slots=sum(capacity.values()), births=sum(births.values()), **totals
        )


def build(reference: Path, population: Path, out: Path):
    folder = out / "public"
    if folder.exists() or any(
        parent.resolve() in folder.resolve().parents
        for parent in (reference, population)
    ):
        raise FileExistsError("Use a fresh public folder outside both inputs")
    places, planned, named, visiting, hospitals, times = inputs(reference, population)
    original = [
        fixed(places[s["place_id"]], s["supply_keys"], s["site_id"], original=s)
        for s in named
    ]
    layouts = {"authored": original}
    referrals = []
    for layout, selected in hospitals.items():
        sites = allocate(
            places, planned, original, visiting, selected, times["rainy_mixed"], layout
        )
        layouts[layout] = sites
        referrals.extend(links(layout, sites, visiting, times))
    folder.mkdir()
    ph.write_csv(folder / "sites.csv", layouts["geography"])
    ph.write_csv(folder / "concentrated.csv", layouts["concentrated"])
    ph.write_csv(folder / "outreach.csv", visiting)
    ph.write_csv(folder / "links.csv", referrals)
    ph.write_csv(
        folder / "notifications.csv",
        (
            row
            for layout in PLANS
            for row in notifications(layout, layouts[layout], times)
        ),
    )
    summary = dict(
        edition="2026.8-I1",
        reference_manifest_sha256=ph.G2,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        authored=len(named),
        proposed=sum(planned.values()) - len(named),
        fixed=sum(planned.values()),
        outreach=len(visiting),
        hospital_plans=PLANS,
        limit_min=LIMIT,
        weeks=WEEKS,
        staff_session_min=SESSION_MIN,
        access={},
        appointments={},
    )
    for name, generator in (("access", access), ("appointments", appointments)):
        results = summary[name]
        for layout in layouts:
            results[layout] = {run: {} for run in RUNS}
        ph.write_csv(
            folder / f"{name}.csv",
            (
                row
                for layout, sites in layouts.items()
                for run in RUNS
                for row in generator(
                    places, sites, layout, run, times[run], results[layout][run]
                )
            ),
        )
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "out", type=Path, help="Existing staging directory without public/"
    )
    cli.add_argument("--reference", type=Path, default=ph.ROOT / "data/reference")
    cli.add_argument("--population", type=Path, default=ph.ROOT / "data/population")
    args = cli.parse_args()
    result = build(args.reference, args.population, args.out)
    print(
        result["fixed"],
        "fixed offerings in each layout,",
        result["outreach"],
        "visiting stops",
    )
