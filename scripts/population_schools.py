"""Settlement-scale school demand and walking scenarios for Solmara G2."""

import csv
import heapq
import json
import math
import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing
from pathlib import Path

BANDS = {"primary": ("primary",), "secondary": ("lower", "upper")}
AGES = {"primary": "age6_11", "lower": "age12_14", "upper": "age15_17"}
# COUNTRY.md planning averages. Split 470 equally across the two secondary bands.
LOAD = {"primary": 224, "lower": 235, "upper": 235}
RATES = {"primary": 97, "lower": 80, "upper": 80}
SENSITIVITY = {"low": 80, "base": 100, "high": 120}
LIMIT = 60


def participation(ages, rate, attending=None, leaving=None):
    """Round national participation once, with bounded local largest remainders."""
    minimum = Counter(attending or {})
    maximum = Counter(ages)
    maximum.subtract(leaving or {})
    target = (sum(ages.values()) * rate + 50) // 100
    if (
        any(minimum[p] > maximum[p] for p in set(minimum) | set(maximum))
        or not minimum.total() <= target <= maximum.total()
    ):
        raise ValueError("Impossible story participation bounds")
    demand = {
        p: min(maximum[p], max(minimum[p], n * rate // 100)) for p, n in ages.items()
    }
    difference = target - sum(demand.values())
    step = 1 if difference >= 0 else -1
    order = sorted(ages, key=lambda p: (step * (100 * demand[p] - rate * ages[p]), p))
    for p in order:
        if not difference:
            break
        if minimum[p] <= demand[p] + step <= maximum[p]:
            demand[p] += step
            difference -= step
    if difference:
        raise ValueError("Unable to reconcile story places with participation")
    return demand


def population(db, path):
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    by_id = {r["place_id"]: r for r in rows}
    official = db.execute(
        "select place_id, name, district_code, residents, households from places order by place_id"
    ).fetchall()
    if len(official) != 415 or len(by_id) != 415 or len(rows) != 415:
        raise ValueError("Expected 415 distinct G2 places")
    places = {}
    for p, name, district, residents, households in official:
        r = by_id.get(p)
        if r is None or (
            r["district_code"],
            int(r["residents"]),
            int(r["households"]),
        ) != (district, residents, households):
            raise ValueError(f"Population does not match G2 at {p}")
        counts = {key: int(r[key]) for key in AGES.values()}
        if counts["age12_14"] + counts["age15_17"] != int(r["age12_17"]):
            raise ValueError(f"Invalid age12_17 at {p}")
        if min(counts.values()) < 0 or sum(counts.values()) > residents:
            raise ValueError(f"Invalid school age counts at {p}")
        places[p] = dict(place_id=p, name=name, district_code=district, **counts)
    # P-003 is incoming. P-007, P-008 and P-015 attend primary, P-011 lower
    # secondary. Leave room for P-017, a school leaver at 17, in the nonparticipants.
    home = dict(db.execute("select id,place_id from household_links"))
    attending = {
        "primary": Counter(home[f"HH-{n:07d}"] for n in (1, 2, 2, 5)),
        "lower": {home["HH-0000003"]: 1},
    }
    leaving = {"upper": {home["HH-0000006"]: 1}}
    demand = {}
    for band, key in AGES.items():
        demand[band] = participation(
            {p: r[key] for p, r in places.items()},
            RATES[band],
            attending.get(band),
            leaving.get(band),
        )
    return places, demand


def walk_matrix(db, places, season):
    """All regional centre-to-centre foot costs, with no ferry legs."""
    graph = defaultdict(list)
    for a, b, cost in db.execute(
        f"select from_node,to_node,{season}_walk_min from net_edges where ferry_id is null"
    ):
        if cost is None:
            continue
        if not math.isfinite(cost) or cost < 0:
            raise ValueError("Invalid walking time")
        graph[a].append((b, cost))
        graph[b].append((a, cost))
    stops = dict(db.execute("select id,node_id from net_stops where kind='place'"))
    if stops.keys() != places.keys() or len(set(stops.values())) != len(stops):
        raise ValueError("Missing or repeated place stops")
    matrix = {}
    for p, node in stops.items():
        best, queue = {node: 0}, [(0, node)]
        while queue:
            t, u = heapq.heappop(queue)
            if t != best[u]:
                continue
            for v, cost in graph[u]:
                if t + cost < best.get(v, math.inf):
                    best[v] = t + cost
                    heapq.heappush(queue, (best[v], v))
        matrix[p] = {q: best[v] for q, v in stops.items() if v in best}
    return matrix


def inventory(db, places):
    named = []
    for site, p, title, kind in db.execute(
        "select id,settlementId,name,kind from services "
        "where kind in ('primary-school','secondary-school','combined-school') order by id"
    ):
        for level in BANDS:
            if kind not in (f"{level}-school", "combined-school"):
                continue
            band = (
                "primary"
                if level == "primary"
                else "lower"
                if site == "SC-005"
                else "lower_upper"
            )
            named.append(
                dict(site_id=site, name=title, place_id=p, level=level, band=band)
            )
    controls = {}
    for level in BANDS:
        actual = Counter(
            places[r["place_id"]]["district_code"] for r in named if r["level"] == level
        )
        controls[level] = {}
        for d, total, count in db.execute(
            "select district_code,planned,authored from district_supply where service=? order by district_code",
            (f"{level}Schools",),
        ):
            if actual[d] != count or total < count:
                raise ValueError(f"Invalid {level} count in {d}")
            controls[level][d] = total
        if controls[level].keys() != {r["district_code"] for r in places.values()}:
            raise ValueError(f"Incomplete {level} district supply")
    return named, controls


def reservations(level, named):
    stock = {b: Counter() for b in BANDS[level]}
    for r in named:
        if r["level"] == level:
            for b in r["band"].split("_"):
                stock[b][r["place_id"]] += 1
    return stock


def plan(places, controls, original, demand, wet, district_load):
    """Greedy rainy-season placement within each district. Never move a named offering."""
    stock = {b: counts.copy() for b, counts in original.items()}
    bands = tuple(stock)
    for district, quota in controls.items():
        local = [p for p, row in places.items() if row["district_code"] == district]
        residual = {b: {p: demand[b][p] for p in local} for b in bands}
        remaining = quota - sum(stock[bands[0]][p] for p in local)
        # A fixed national load can concentrate the whole quota in one large
        # city. The district alternative spreads demand across its own quota.
        block = LOAD.copy()
        if district_load:
            for b in bands:
                offers = remaining + sum(stock[b][p] for p in local)
                block[b] = (
                    math.ceil(sum(residual[b].values()) / offers) if offers else 0
                )
        nearby = {
            p: sorted((wet[p][q], q) for q in local if wet[p].get(q, math.inf) <= LIMIT)
            for p in local
        }

        def trial(p, band, apply=False):
            """Count local demand first, then neighbouring places in time order."""
            spaces = block[band]
            for _, q in nearby[p]:
                used = min(spaces, residual[band][q])
                if apply:
                    residual[band][q] -= used
                spaces -= used
                if not spaces:
                    break
            return block[band] - spaces

        def rank(p):
            match = sum(trial(p, b) for b in bands)
            here = sum(residual[b][p] for b in bands)
            load = sum(demand[b][p] for b in bands) / (stock[bands[0]][p] + 1)
            return -match, -here, -load, p

        for b in bands:
            for p in local:
                for _ in range(stock[b][p]):
                    trial(p, b, True)
        for _ in range(remaining):
            chosen = min(local, key=rank)
            for b in bands:
                stock[b][chosen] += 1
                trial(chosen, b, True)
    return stock


def nearest(origin, minutes, providers):
    if origin in providers:
        return "same_place", origin, None
    t, p = min(((minutes[q], q) for q in providers if q in minutes), default=(None, ""))
    if t is None:
        return "no_walk_route", "", None
    return ("within_60" if t <= LIMIT else "over_60"), p, t


def max_fit(demand, options, capacity):
    """Maximum feasible pool using integral augmenting paths. No pupil assignments."""
    graph = defaultdict(dict)

    def edge(u, v, room):
        graph[u][v] = room
        graph[v][u] = 0

    # Place IDs occur on both sides. Use disjoint origin and destination keys.
    source, sink = "source", "sink"
    for p, n in demand.items():
        edge(source, ("from", p), n)
        for q in options[p]:
            edge(("from", p), ("to", q), n)
    for q, n in capacity.items():
        edge(("to", q), sink, n)
    flow = 0
    while True:
        queue, parent = deque([source]), {source: None}
        while queue and sink not in parent:
            u = queue.popleft()
            for v, room in graph[u].items():
                if room > 0 and v not in parent:
                    parent[v] = u
                    queue.append(v)
        if sink not in parent:
            return flow
        path, v = [], sink
        while v != source:
            path.append((parent[v], v))
            v = parent[v]
        amount = min(graph[u][v] for u, v in path)
        for u, v in path:
            graph[u][v] -= amount
            graph[v][u] += amount
        flow += amount


def compare(layout, stock, matrix, demand, rows):
    """Evaluate the same fixed layout in each season, allowing district crossings."""
    result = {}
    for season, times in matrix.items():
        total = Counter(
            {k: 0 for k in ("same_place", "within_60", "over_60", "no_walk_route")}
        )
        for band, counts in stock.items():
            options = {}
            for p, n in demand[band].items():
                status, dest, t = nearest(p, times[p], counts)
                total[status] += n
                rows.append(
                    dict(
                        place_id=p,
                        band=band,
                        layout=layout,
                        season=season,
                        demand=n,
                        status=status,
                        destination_place=dest,
                        regional_minutes=round(t, 6) if t is not None else None,
                    )
                )
                options[p] = [q for q in counts if times[p].get(q, math.inf) <= LIMIT]
            for name, percent in SENSITIVITY.items():
                per_offer = (LOAD[band] * percent + 50) // 100
                capacity = {q: n * per_offer for q, n in counts.items()}
                total[f"fit_{name}"] += max_fit(demand[band], options, capacity)
                # Change the regional trip budget alone. Retain the same offerings
                # and the same-place rule, even if a shorter limit fits fewer.
                for limit in (30, 45):
                    shorter = {
                        p: [q for q in dest if times[p][q] <= limit]
                        for p, dest in options.items()
                    }
                    total[f"fit_{name}_{limit}"] += max_fit(
                        demand[band], shorter, capacity
                    )
        result[season] = dict(total)
    return result


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(reference: Path, out: Path) -> dict:
    """Read G2 and the parent population scenario, then write only out/schools/."""
    uri = (reference / "solmara.gpkg").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if not db.execute(
            "select 1 from model_releases where id='2026.8-G2'"
        ).fetchone():
            raise ValueError("Expected 2026.8-G2")
        places, demand = population(db, out / "places.csv")
        named, controls = inventory(db, places)
        matrix = {s: walk_matrix(db, places, s) for s in ("dry", "rainy")}
    access = []
    summary = dict(
        reference="2026.8-G2",
        participation_pct=RATES,
        load_per_offering=LOAD,
        load_sensitivity_pct=SENSITIVITY,
        regional_limit_minutes=LIMIT,
        shorter_limits_minutes=[30, 45],
        interpretation="Settlement options only. Same-place time unknown. Fit is a capacity bound, not enrolment.",
    )
    for level, bands in BANDS.items():
        layouts = {"named": reservations(level, named)}
        for label in ("national_load", "planned"):
            layouts[label] = plan(
                places,
                controls[level],
                layouts["named"],
                demand,
                matrix["rainy"],
                district_load=(label == "planned"),
            )
        stock = layouts["planned"]
        first = bands[0]
        for p, row in places.items():
            row[f"{level}_demand"] = sum(demand[b][p] for b in bands)
            row[f"{level}_offerings"] = stock[first][p]
            row[f"{level}_named"] = layouts["named"][first][p]
            row[f"{level}_national_load"] = layouts["national_load"][first][p]
            if level == "secondary":
                for b in bands:
                    row[f"{b}_demand"] = demand[b][p]
                row["upper_offerings"] = stock["upper"][p]
                row["upper_national_load"] = layouts["national_load"]["upper"][p]
        walk = {
            label: compare(label, counts, matrix, demand, access)
            for label, counts in layouts.items()
        }
        summary[level] = dict(
            eligible_age=sum(r[AGES[b]] for r in places.values() for b in bands),
            demand=sum(sum(demand[b].values()) for b in bands),
            offerings=stock[first].total(),
            named=layouts["named"][first].total(),
            places=len(stock[first]),
            named_places=len(layouts["named"][first]),
            national_load_places=len(layouts["national_load"][first]),
            same_place_demand=walk["planned"]["dry"]["same_place"],
            walk=walk,
        )

    districts = []
    for code in controls["primary"]:
        local = [r for r in places.values() if r["district_code"] == code]
        record = {"district_code": code}
        for level in BANDS:
            for key in ("demand", "offerings", "named"):
                col = f"{level}_{key}"
                record[col] = sum(r[col] for r in local)
            n = record[f"{level}_offerings"]
            count = record[f"{level}_demand"]
            if (
                n != controls[level][code]
                or sum(r[f"{level}_national_load"] for r in local) != n
            ):
                raise ValueError(f"District quota mismatch at {code}")
            record[f"{level}_per_offering"] = round(count / n, 2) if n else None
            record[f"{level}_benchmark"] = (
                n * LOAD["primary"]
                if level == "primary"
                else (
                    n * LOAD["lower"]
                    + sum(r["upper_offerings"] for r in local) * LOAD["upper"]
                )
            )
        districts.append(record)
    folder = out / "schools"
    folder.mkdir()
    for filename, rows in (
        ("named", named),
        ("places", list(places.values())),
        ("districts", districts),
        ("access", access),
    ):
        write_csv(folder / f"{filename}.csv", rows)
    (folder / "summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return summary
