"""Rainy payment trials with existing bookings protected and cash kept at its own till."""

from collections import Counter, defaultdict
from contextlib import closing
import heapq
import math
import random

import infrastructure_comparison as compare
import infrastructure_local as local
import infrastructure_payday as pay
from infrastructure_routes import Homes, Search
from infrastructure_sites import operating
from population_households import open_db, read_csv, write_csv

SLOT = 4
RELEASE = pay.OPEN + 59 + pay.TO_VISIT
# Maximum extra walking minutes, message delay, household opt-in and agent participation.
OPTIONS = {
    "initial": (0, 0, 0, 0),
    "short": (5, 0, 100, 100),
    "redirect": (10, 0, 100, 100),
    "delay": (10, 30, 100, 100),
    "opt_in": (10, 0, 50, 100),
    "limited": (10, 15, 50, 50),
}


def till_bounds(source, out):
    records = []
    totals = defaultdict(Counter)
    for r in read_csv(source / "refit/agents.csv"):
        if r["run"] not in (
            "rainy-local",
            "rainy-local_split",
            "signal-local",
            "signal-local_split",
        ):
            continue
        numbers = {
            k: int(r[k]) for k in ("stock", "remaining", "paid", "queue", "empty")
        }
        if numbers["paid"] + numbers["remaining"] != numbers["stock"]:
            raise ValueError("Unbalanced till")
        numbers["staff_max"] = min(numbers["remaining"], numbers["queue"])
        numbers["unfunded_queue"] = numbers["queue"] - numbers["staff_max"]
        totals[r["run"]].update(numbers)
        records.append(
            dict(run=r["run"], site_id=r["site_id"], place_id=r["place_id"], **numbers)
        )
    write_csv(out / "tills.csv", records)
    return {k: dict(v) for k, v in totals.items()}


def walks(db, sites):
    """Same-settlement transfers use current public lanes and the two private ends."""
    # M2 lengths have five decimals of a metre. Ten minutes at 2 km/h.
    bound = 10 * 1000 * local.SCALE // 30
    links = defaultdict(list)
    for place, groups in local.targets(sites).items():
        agents = groups["wallet"]
        if len(agents) < 2:
            continue
        doors = dict(db.execute("SELECT id,node FROM doors WHERE place_id=?", (place,)))
        graph, ends = local.network(
            doors,
            db.execute(
                "SELECT from_node,to_node,length_m,source_id FROM links WHERE place_id=? AND phase IN (0,1)",
                (place,),
            ),
        )
        by_gate = defaultdict(list)
        for key, door in agents:
            node, last = ends[door]
            by_gate[node].append((key, door, last))
        for key, door in agents:
            node, start = ends[door]
            best = {node: start}
            queue = [(start, node)]
            while queue:
                travelled, u = heapq.heappop(queue)
                if travelled != best[u]:
                    continue
                for other, target, last in by_gate.get(u, ()):
                    if other == key:
                        continue
                    length = 0 if door == target else travelled + last
                    if length <= bound:
                        links[key].append((length, other))
                for v, cost in graph[u]:
                    d = travelled + cost
                    if d <= bound and d < best.get(v, math.inf):
                        best[v] = d
                        heapq.heappush(queue, (d, v))
            links[key].sort()
    return {
        k: [(math.ceil(30 * d / (1000 * local.SCALE)), j) for d, j in rows]
        for k, rows in links.items()
    }


def first_round(buckets, stock, expected):
    """Re-use I1's queue rule, keeping the sequence number for later reservations."""
    counts = Counter()
    free = {}
    denied = []
    arrivals = {}
    for site, units in stock.items():
        requests = [(seq, t, seq) for _, t, seq in buckets.get((site, 0), ())]
        arrivals[site] = len(requests)
        times = {seq: t for seq, t, _ in requests}
        available = pay.OPEN
        remaining = units
        for seq, status, wait in pay.window(requests, units, SLOT):
            counts[status] += 1
            if status == "paid":
                available = times[seq] + wait + SLOT
                remaining -= 1
            else:
                denied.append((times[seq], seq, site))
        free[site] = (available, remaining)
        denied_here = len(requests) - (units - remaining)
        counts["staff_max"] += min(remaining, denied_here)
        if remaining == 0:
            # At the same till, ignore the stock limit but retain the existing service time.
            counts["cash_max"] += (
                sum(
                    status == "paid"
                    for _, status, _ in pay.window(requests, len(requests), SLOT)
                )
                - units
            )
    for key in ("paid", "queue", "empty"):
        if counts[key] != int(expected[key]):
            raise ValueError(f"I1 booking mismatch for {expected['run']} {key}")
    if any(t > RELEASE for t, _, _ in denied):
        raise ValueError("Redirection starts before the last scheduled arrival")
    return free, sorted(denied), arrivals, dict(counts)


def reserve(links, ready, consent, free, denied, case, transfers=None):
    """Reserve one feasible second stop in original order. Never displace a booking."""
    limit, delay, uptake, participation = OPTIONS[case]
    after = free.copy()
    outcomes = Counter(
        dict.fromkeys(
            (
                "not_offered",
                "refused",
                "sender_out",
                "no_destination",
                "offline",
                "receiver_out",
                "no_stock",
                "no_slot",
                "extra",
            ),
            0,
        )
    )
    # Assess every candidate in distance order. If no booking succeeds, report the
    # furthest stage reached by any candidate in the permitted walk.
    candidates = {}
    for site, options in links.items():
        close = [(m, k) for m, k in options if m <= limit]
        online = [(m, k) for m, k in close if k in ready]
        allowed = [(m, k) for m, k in online if ready[k] < participation]
        failed = (
            "no_destination"
            if not close
            else ("offline" if not online else "receiver_out")
        )
        candidates[site] = (allowed, failed)
    for _, seq, site in denied:
        if case == "initial":
            outcomes["not_offered"] += 1
        elif consent[seq] >= uptake:
            outcomes["refused"] += 1
        elif ready[site] >= participation:
            outcomes["sender_out"] += 1
        else:
            options, failed = candidates.get(site, ((), "no_destination"))
            if options:
                failed = "no_stock"
            for minutes, other in options:
                available, units = after[other]
                if units <= 0:
                    continue
                failed = "no_slot"
                finish = max(available, RELEASE + delay + minutes) + SLOT
                if finish <= pay.CLOSE:
                    after[other] = (finish, units - 1)
                    outcomes["extra"] += 1
                    if transfers is not None:
                        key = site, other, minutes
                        n, _ = transfers.get(key, (0, 0))
                        transfers[key] = (n + 1, finish)
                    break
            else:
                outcomes[failed] += 1
    if sum(free[k][1] - after[k][1] for k in free) != outcomes["extra"] or sum(
        outcomes.values()
    ) != len(denied):
        raise ValueError("Redirection changed cash")
    return after, dict(outcomes)


def exposure(
    towers,
    places,
    agents,
    published,
    stock,
    arrivals,
    free,
    redirected,
    online,
    weather,
    outages,
    out,
):
    """Disconnect a whole group after travel decisions, with no cross-town redirection."""
    towns = defaultdict(Counter)
    for key in agents:
        control = published[weather + "-local", key]
        if (
            int(control["stock"]) != stock[key]
            or int(control["remaining"]) != free[key][1]
            or int(control["online"]) != int(key in online)
            or sum(int(control[field]) for field in ("paid", "queue", "empty"))
            != arrivals[key]
        ):
            raise ValueError(f"Different I1 till at {key}")
    for key in online:
        p = agents[key]["place_id"]
        paid = stock[key] - free[key][1]
        towns[p].update(
            dict(
                agents=1,
                attempts=arrivals[key],
                stock=stock[key],
                paid=paid,
                final=stock[key] - redirected[key][1],
            )
        )
        towns[p]["largest"] = max(towns[p]["largest"], paid)
    if weather == "rainy":
        write_csv(
            out / "signal_places.csv",
            (
                dict(
                    place_id=p,
                    residents=places[p]["residents"],
                    assessment=assessment,
                    site_50m=fine,
                    site_100m=coarse,
                    agents=towns[p]["agents"],
                    attempts=towns[p]["attempts"],
                    paid=towns[p]["paid"],
                    final=towns[p]["final"],
                )
                for p, fine, coarse, assessment in towers
            ),
        )
    total = sum(t["final"] for t in towns.values())
    for resolution, col in ((50, 1), (100, 2)):
        by_site = defaultdict(Counter)
        largest = Counter()
        for row in towers:
            t = towns[row[0]]
            key = row[col]
            by_site[key].update(t)
            largest[key] = max(largest[key], t["largest"])
        for key, t in sorted(by_site.items()):
            outages.append(
                dict(
                    weather=weather,
                    sampling_m=resolution,
                    radio_site=key,
                    agents=t["agents"],
                    stock_blocked=t["stock"],
                    blocked_attempts=t["attempts"],
                    largest_till=largest[key],
                    lost_initial=t["paid"],
                    lost_final=t["final"],
                    paid_before=total,
                    paid_after=total - t["final"],
                )
            )


def payment(data, places, out):
    source = data / "infrastructure"
    sites = list(read_csv(source / "sites.csv"))
    agents = {r["site_id"]: r for r in compare.select(sites, "wallet", "network")}
    if len(agents) != 635 or not all(
        operating(s, 2, t) for s in agents.values() for t in (pay.OPEN, pay.CLOSE - 1)
    ):
        raise ValueError("Different Tuesday agent roster")
    with closing(open_db(data / "reference/solmara.gpkg")) as db:
        towers = db.execute(
            "SELECT place_id,site_50m,site_100m,assessment FROM radio_sampling ORDER BY place_id"
        ).fetchall()
    if [t[0] for t in towers] != sorted(places):
        raise ValueError("Different radio sampling frame")
    with closing(open_db(data / "mobility-national/mobility.gpkg")) as db:
        links = walks(db, sites)
    homes = Homes(data / "reference")
    frame = pay.origins(data / "population", homes)
    local_paths = compare.load(homes, sites, source)
    inputs = list(read_csv(source / "refit/plan.csv"))
    plans = {
        "flat": dict.fromkeys(sorted(agents), pay.STOCK),
        "planned": {r["site_id"]: int(r["regional"]) for r in inputs},
        "local": {r["site_id"]: int(r["local"]) for r in inputs},
    }
    if any(
        plan.keys() != agents.keys() or sum(plan.values()) != 15240
        for plan in plans.values()
    ):
        raise ValueError("Different cash envelope")
    trials = {
        (r["weather"], int(r["seed"]), r["policy"]): r
        for r in read_csv(source / "refit/trials.csv")
        if r["slot_min"] == "4"
    }
    payments, outages, referrals = [], [], []
    bounds = till_bounds(source, out)
    published = {
        (r["run"], r["site_id"]): r for r in read_csv(source / "refit/agents.csv")
    }
    for weather, selection, path in (
        ("rainy", "network", "wallet"),
        ("signal", "signal_loss", "signal_loss"),
    ):
        eligible = compare.select(sites, "wallet", selection)
        search = Search(homes.network, compare.targets(eligible, selection), "rainy")
        group = (
            search.ids,
            *compare.improve(
                (search.ids, *search.all(homes)), local_paths[path], "rainy"
            ),
        )
        for seed in range(pay.BASE_SEED, pay.BASE_SEED + 9):
            sample = pay.draw(frame, seed)
            origins, buckets = pay.scheduled(group, sample, homes, 1)
            rng = random.Random(seed + 10000)
            consent = [rng.randrange(100) for _ in sample]
            readiness = {s: rng.randrange(100) for s in sorted(agents)}
            online = {s: readiness[s] for s in search.ids}
            access = {
                k: sum(r[k] for r in origins.values()) for k in ("far", "isolated")
            }
            for policy, stock in plans.items():
                expected = trials[weather, seed, policy]
                if any(access[k] != int(expected[k]) for k in access):
                    raise ValueError("Different travel screen")
                free, denied, arrivals, counts = first_round(buckets, stock, expected)
                for case, (walk, delay, uptake, participation) in OPTIONS.items():
                    trace = (
                        {}
                        if case == "redirect"
                        and seed == pay.BASE_SEED
                        and policy == "local"
                        else None
                    )
                    after, result = reserve(
                        links, online, consent, free, denied, case, trace
                    )
                    paid = counts["paid"] + result["extra"]
                    remaining = sum(v[1] for v in after.values())
                    if paid + remaining != 15240 or sum(access.values()) + counts[
                        "paid"
                    ] + sum(result.values()) != len(sample):
                        raise ValueError("Unbalanced credits or tills")
                    payments.append(
                        dict(
                            weather=weather,
                            seed=seed,
                            policy=policy,
                            case=case,
                            active=len(search.ids),
                            credits=len(sample),
                            walk_min=walk,
                            delay_min=delay,
                            uptake_pct=uptake,
                            participation_pct=participation,
                            **access,
                            **{
                                k: counts.get(k, 0)
                                for k in (
                                    "paid",
                                    "queue",
                                    "empty",
                                    "staff_max",
                                    "cash_max",
                                )
                            },
                            **result,
                            final_paid=paid,
                            final_remaining=remaining,
                        )
                    )
                    if trace is not None:
                        for (a, b, minutes), (n, finish) in sorted(trace.items()):
                            if agents[a]["place_id"] != agents[b]["place_id"]:
                                raise ValueError("Cross-town transfer")
                            referrals.append(
                                dict(
                                    weather=weather,
                                    source=a,
                                    destination=b,
                                    walk_min=minutes,
                                    reserved=n,
                                    last_finish=finish,
                                )
                            )
                        exposure(
                            towers,
                            places,
                            agents,
                            published,
                            stock,
                            arrivals,
                            free,
                            after,
                            online,
                            weather,
                            outages,
                            out,
                        )
    write_csv(out / "payments.csv", payments)
    write_csv(out / "referrals.csv", referrals)
    write_csv(out / "outages.csv", outages)
    uncertain = {p for p, _, _, assessment in towers if assessment == "uncertain"}
    return dict(
        tills=bounds,
        sampling=dict(
            different_sites=sum(a != b for _, a, b, _ in towers),
            uncertain_places=len(uncertain),
            uncertain_residents=sum(int(places[p]["residents"]) for p in uncertain),
            uncertain_paid=sum(
                int(r["paid"])
                for r in published.values()
                if r["run"] == "rainy-local" and r["place_id"] in uncertain
            ),
        ),
        draw=pay.BASE_SEED,
        local=[
            r for r in payments if r["seed"] == pay.BASE_SEED and r["policy"] == "local"
        ],
        largest=[
            max(
                (r for r in outages if r["weather"] == w and r["sampling_m"] == m),
                key=lambda r: r["lost_final"],
            )
            for w in ("rainy", "signal")
            for m in (50, 100)
        ],
    )
