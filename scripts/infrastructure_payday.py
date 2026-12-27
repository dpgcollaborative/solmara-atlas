"""An illustrative morning wallet collection, conserving the cash at every till."""

from collections import Counter, defaultdict
from contextlib import closing
import heapq
import math
import random

import numpy as np

from infrastructure_access import select, targets
from infrastructure_routes import Homes, Search
from infrastructure_sites import operating
import population_households as ph

OPEN, CLOSE = 480, 660
TO_VISIT = 60
CREDIT = 600
STOCK = 24
BASE_SEED = 2026
TILLS = ("flat", "planned", "split")
CASES = {
    "dry": ("dry", "network"),
    "rainy": ("rainy", "network"),
    "signal": ("rainy", "signal_loss"),
}
OUTCOMES = ("paid", "far", "isolated", "queue", "empty")


def allocate(demand, average, minimum=6, maximum=48):
    """Bounded highest-averages allocation. Ties use sorted site order."""
    if not 0 <= minimum <= average <= maximum or any(x < 0 for x in demand):
        raise ValueError("Invalid cash bounds")
    stock = [minimum] * len(demand)
    queue = [
        (-count / (minimum + 1), minimum, index) for index, count in enumerate(demand)
    ]
    heapq.heapify(queue)
    for _ in range((average - minimum) * len(demand)):
        _, _, i = heapq.heappop(queue)
        stock[i] += 1
        if stock[i] < maximum:
            heapq.heappush(queue, (-demand[i] / (stock[i] + 1), stock[i], i))
    return stock


def window(requests, stock, duration):
    """Finish by 11 local time. No cash, no transaction. Cash denials take no slot."""
    if stock < 0 or duration <= 0:
        raise ValueError("Invalid till")
    free = OPEN
    for origin, arrival, _ in sorted(requests, key=lambda r: (r[1], r[2])):
        start = max(free, arrival)
        if stock == 0:
            yield origin, "empty", None
        elif start + duration > CLOSE:
            yield origin, "queue", None
        else:
            free = start + duration
            stock -= 1
            yield origin, "paid", start - arrival


def origins(population, home):
    with closing(ph.open_db(population / "people.sqlite")) as db:
        # Sampling frame deliberately excludes all nine scripted family stories.
        idx = [
            home.index[d]
            for (d,) in db.execute("""
            SELECT door_id FROM households WHERE source='modelled' ORDER BY household_id""")
        ]
    if len(idx) != 313224:
        raise ValueError("Unexpected household frame")
    return idx


def draw(frame, seed):
    # A hypothetical compatible wallet per selected household. No identities leave the draw.
    rng = random.Random(seed)
    sample = rng.sample(frame, len(frame) // 20)
    return [(i, OPEN + rng.randrange(60), rng.randrange(2)) for i in sample]


def routes(sites, home):
    results = {}
    for key, (season, case) in CASES.items():
        subset = select(sites, "wallet", case)
        if not all(
            operating(s, d, t)
            for s in subset
            for d in (2, 3)
            for t in (OPEN, CLOSE - 1)
        ):
            raise ValueError("Wallet hours changed")
        search = Search(home.network, targets(subset, case), season)
        results[key] = search.ids, *search.all(home)
    return results


def scheduled(group, sample, home, days):
    ids, travel, index = group
    buckets = defaultdict(list)
    zones = defaultdict(Counter)
    for sequence, (i, depart, slot) in enumerate(sample):
        p = int(home.group[i])
        zones[p]["credits"] += 1
        dt = travel[i]
        if not math.isfinite(dt):
            zones[p]["isolated"] += 1
        elif dt > TO_VISIT:
            zones[p]["far"] += 1
        else:
            buckets[ids[index[i]], slot if days == 2 else 0].append(
                (p, depart + math.ceil(dt), sequence)
            )
    return zones, buckets


def simulate(
    home,
    sample,
    network,
    policy,
    forecast,
    site_info,
    case,
    seed,
    duration=4,
    detail=True,
):
    run = case + "-" + policy
    ids = network[case][0]
    online = set(ids)
    days = 2 if policy in ("split", "local_split") else 1
    zones, buckets = scheduled(network[case], sample, home, days)
    totals = Counter()
    agents = []
    for site_id, s in site_info.items():
        opening = STOCK if policy == "flat" else forecast[site_id]
        remaining = opening
        local = Counter()
        for day in (0, 1):
            for origin, result, wait in window(
                buckets.get((site_id, day), ()), remaining, duration
            ):
                zones[origin][result] += 1
                local[result] += 1
                if result == "paid":
                    remaining -= 1
                    local["wait_min"] += wait
        if local["paid"] + remaining != opening:
            raise ValueError("Cash conservation failed")
        totals.update(
            {"remaining": remaining, "stock": opening, "wait_min": local["wait_min"]}
        )
        if detail:
            agents.append(
                dict(
                    run=run,
                    site_id=site_id,
                    place_id=s["place_id"],
                    online=int(site_id in online),
                    stock=opening,
                    remaining=remaining,
                    **{k: local[k] for k in ("paid", "queue", "empty", "wait_min")},
                )
            )
    places = []
    for i, place in enumerate(home.place_ids):
        row = zones[i]
        if row["credits"] != sum(row[k] for k in OUTCOMES):
            raise ValueError("Credit conservation failed")
        totals.update(row)
        if detail:
            places.append(
                dict(
                    run=run,
                    place_id=place,
                    credits=row["credits"],
                    **{k: row[k] for k in OUTCOMES},
                )
            )
    if totals["credits"] != len(sample) or totals["stock"] != len(site_info) * STOCK:
        raise ValueError("Budget changed")
    result = dict(
        run=run,
        seed=seed,
        weather=case,
        policy=policy,
        active=len(online),
        days=days,
        slot_min=duration,
        **{k: totals[k] for k in ("credits", "stock", "remaining", *OUTCOMES)},
        wait_mean_min=round(totals["wait_min"] / totals["paid"], 2)
        if totals["paid"]
        else None,
        open_xsl=totals["stock"] * CREDIT,
        paid_xsl=totals["paid"] * CREDIT,
        unspent_xsl=totals["remaining"] * CREDIT,
        uncollected_xsl=(len(sample) - totals["paid"]) * CREDIT,
    )
    return result, places, agents


def build(reference, population, out, home=None):
    if home is None:
        home = Homes(reference)
    sites = list(ph.read_csv(out / "sites.csv"))
    eligible = {s["site_id"]: s for s in select(sites, "wallet", "network")}
    network = routes(sites, home)
    frame = origins(population, home)
    ids, dt, idx = network["dry"]
    # Pre-position against the full dry catchment, before knowing the sample or weather.
    frame_index = np.array(frame)
    local = frame_index[dt[frame_index] <= TO_VISIT]
    demand = np.bincount(idx[local], minlength=len(ids)).tolist()
    forecast = dict(zip(ids, allocate(demand, STOCK), strict=True))
    national, places, agents, replicates = [], [], [], []
    for seed in range(BASE_SEED, BASE_SEED + 9):
        sample = draw(frame, seed)
        for minutes in (3, 4, 6) if seed == BASE_SEED else (4,):
            for case in CASES:
                for policy in TILLS:
                    detailed = minutes == 4 and seed == BASE_SEED
                    n, p, a = simulate(
                        home,
                        sample,
                        network,
                        policy,
                        forecast,
                        eligible,
                        case,
                        seed,
                        minutes,
                        detailed,
                    )
                    if detailed:
                        national.append(n)
                        places.extend(p)
                        agents.extend(a)
                    else:
                        replicates.append(n)
    folder = out / "payday"
    folder.mkdir()
    for name, rows in [
        ("national", national),
        ("places", places),
        ("agents", agents),
        ("sensitivity", replicates),
    ]:
        ph.write_csv(folder / (name + ".csv"), rows)
    return dict(
        baseline=len(national),
        sensitivity=len(replicates),
        frame=len(frame),
        sample=len(sample),
    )
