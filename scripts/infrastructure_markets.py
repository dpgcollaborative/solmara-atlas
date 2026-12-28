"""I1 market days and example supply windows on the sealed G2 regional graph."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import heapq
from pathlib import Path
import sqlite3

import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

HANDLING = 20  # minutes at the receiving end
HALL = "MK-001"


def inputs(reference, population):
    if digest(reference / "SHA256SUMS") != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    for folder, files in (
        (reference, ("solmara.gpkg", "climate/places.csv")),
        (population, ("population.json", "places.csv", "inventory/sites.csv")),
    ):
        hashes = set((folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        for name in files:
            if f"{digest(folder / name)}  {name}" not in hashes:
                raise ValueError(f"Different market input {name}")
    release = read(population / "population.json")
    check_identity(release)
    inventory = {
        r["site_id"]: r for r in ph.read_csv(population / "inventory/sites.csv")
    }
    if {k for k, v in inventory.items() if v["kind"] == "market"} != {HALL}:
        raise ValueError("Review the authored market inventory")
    coast = {
        r["place_id"]: float(r["sea_m"])
        for r in ph.read_csv(reference / "climate/places.csv")
    }
    centres = {}
    for p in ph.read_csv(population / "places.csv"):
        key = p["place_id"]
        if key.startswith("ST-"):
            centres[key] = dict(p, residents=int(p["residents"]), sea_m=coast[key])
    if len(centres) != 66 or len({p["commune_code"] for p in centres.values()}) != 66:
        raise ValueError("Expected one primary centre for each of the 66 communes")
    return centres, inventory


class Roads:
    """Bidirectional G2 costs. Preserve the edge sequence to audit walking fallback."""

    def __init__(self, db):
        self.stops = dict(db.execute("SELECT id,node_id FROM net_stops"))
        self.edges = {}
        self.links = defaultdict(list)
        for e in db.execute("SELECT * FROM net_edges ORDER BY id"):
            a, b, key = e["from_node"], e["to_node"], e["id"]
            self.edges[key] = e
            self.links[a].append((b, key))
            self.links[b].append((a, key))

    def search(self, targets, season, *, origin=None, road=False, ferry=True):
        """Search back from one or more endpoints, with optional road or sailing constraints."""
        queue = [(0, 0, 0, t, self.stops[t], ()) for t in sorted(targets)]
        heapq.heapify(queue)
        best = {}
        while queue:
            minutes, metres, wait, target, node, path = heapq.heappop(queue)
            if node in best:
                continue
            best[node] = (minutes, metres, wait, target, path)
            if origin and self.stops[origin] == node:
                break
            for other, key in self.links[node]:
                e = self.edges[key]
                cost = e[season + "_mixed_min"]
                if other in best or cost is None or (not ferry and e["ferry_id"]):
                    continue
                # An authored facility door may need a final hand carry.
                # A public trail or closed road cannot stand in for a vehicle leg.
                if road and not e[season + "_vehicle"] and e["kind"] != "approach":
                    continue
                heapq.heappush(
                    queue,
                    (
                        minutes + cost,
                        metres + e["length_m"],
                        wait + e[season + "_wait_min"],
                        target,
                        other,
                        (key,) + path,
                    ),
                )
        if origin:
            return best.get(self.stops[origin])
        return best


def local_tier(residents, minutes, vehicle):
    if residents < 5000 and minutes < 30:
        return ""
    return "weekly" if vehicle else "exchange"


def fish_trade(p):
    return p["place_id"] == "ST-0271" or (
        p["zone"] in {"outer-island", "coastal-fishing"} and p["sea_m"] <= 2000
    )


def offer(p):
    zone = p["zone"]
    if zone == "outer-island":
        return "Island produce, local catch and ferry provisions"
    if fish_trade(p):
        return "Fresh produce and fish subject to ice supply"
    return {
        "rural-smallholder": "Grower produce and household staples",
        "irrigated-farming": "Vegetables and planting supplies",
        "remote-highland": "Garden surplus and carried staples",
        "industrial-port": "Produce and provisions",
    }.get(zone, "Fresh produce and household staples")


def site(p, tier, day, hall):
    key, n, zone = p["place_id"], p["residents"], p["zone"]
    island = zone == "outer-island"
    authored = key == hall["place_id"]
    # Indicative trading pitches at a session. Marindi has a 26 by 36 m hall.
    label, days, opens, closes, stalls = {
        "wholesale": (
            "Central Market",
            "123456",
            "06:30",
            "17:00",
            48 if authored else 320 if n >= 100000 else 160,
        ),
        "town": ("Town Market", "123456", "07:00", "17:00", 96 if n >= 25000 else 48),
        "weekly": ("Growers’ Fair", day, "07:30", "12:30", 36 if n >= 5000 else 20),
        "exchange": ("Island Market", "36", "08:00", "13:00", 16)
        if island
        else ("Local Exchange", "6", "09:00", "13:00", 12 if n >= 2000 else 6),
    }[tier]
    wholesale = tier == "wholesale"
    return dict(
        site_id=HALL if authored else "I1-MK-" + key,
        place_id=key,
        place=p["name"],
        district_code=p["district_code"],
        service="markets",
        kind="market",
        source="authored" if authored else "scenario",
        name=hall["name"] if authored else f"{p['name']} {label}",
        operator=hall["operator"] if authored else "",
        services=hall["services"]
        if authored
        else ("Wholesale lots, " + offer(p).lower() if wholesale else offer(p)),
        access=hall["access"]
        if authored
        else "Settlement proxy. Confirm space, unloading and access.",
        days=days,
        opens=opens,
        closes=closes,
        address_id=hall["address_id"] if authored else "",
        commune_code=p["commune_code"],
        zone=zone,
        tier=tier,
        stalls=stalls,
        auction_days="1356" if wholesale else "",
        receive_open="04:45" if wholesale else "",
        auction="06:00" if wholesale else "",
        cold_chain="ice_unverified" if fish_trade(p) else "unverified",
        power=p["power"],
        water=p["water"],
    )


def markets(centres, hall, roads):
    # Keep an anchor in each district even when the largest place is still a village.
    by_district = defaultdict(list)
    for p in centres.values():
        by_district[p["district_code"]].append(p)
    regular = {p["place_id"] for p in centres.values() if p["place_type"] in ph.URBAN}
    for group in by_district.values():
        regular.add(max(group, key=lambda p: p["residents"])["place_id"])
    access = roads.search(regular, "dry")
    rotation = Counter()
    sites, audit = {}, []
    for key, p in sorted(centres.items()):
        node = roads.stops[key]
        minutes, _, _, hub, _ = access[node]
        vehicle = any(roads.edges[k]["dry_vehicle"] for _, k in roads.links[node])
        if key in regular:
            tier = "wholesale" if p["residents"] >= 60000 else "town"
        else:
            tier = local_tier(p["residents"], minutes, vehicle)
        audit.append(
            dict(
                place_id=key,
                place=p["name"],
                district_code=p["district_code"],
                zone=p["zone"],
                residents=p["residents"],
                sea_m=p["sea_m"],
                dry_vehicle=int(vehicle),
                regular_place_id=hub,
                regular_dry_min=round(minutes, 4),
                tier=tier,
            )
        )
        if tier:
            # Offset fairs serving the same regular market. Osnor keeps the
            # Wednesday of the original cooperative dispatch as its local option.
            day = "3" if key == "ST-0325" else "625473"[rotation[hub] % 6]
            sites[key] = site(p, tier, day, hall)
            if tier == "weekly":
                rotation[hub] += 1
    return sites, audit


def minutes(clock):
    h, m = map(int, clock.split(":"))
    return 60 * h + m


def ready(departure, travel, opens, closes):
    finish = max(departure + travel, opens) + HANDLING
    return finish, finish < closes


# One illustrative consignment per run. Endpoints are G2 stops, never proposed doors.
# 'pack' uses a Tuesday intake and a conditional Wednesday release.
RUNS = (
    ("osnor-hall", "AG-001", HALL, "beans", "3", "01:00", "auction", "Seasonal road"),
    (
        "osnor-fair",
        "AG-001",
        "ST-0325",
        "beans",
        "3",
        "07:30",
        "retail",
        "Local buyers",
    ),
    (
        "odrena-hall",
        "AG-002",
        HALL,
        "vegetables",
        "3",
        "05:15",
        "auction",
        "Direct collection",
    ),
    (
        "odrena-pack",
        "AG-002",
        "AG-003",
        "vegetables",
        "2",
        "15:30",
        "pack",
        "Overnight grid and storage",
    ),
    (
        "pack-hall",
        "AG-003",
        HALL,
        "vegetables",
        "3",
        "05:15",
        "auction",
        "Prior intake and overnight grid",
    ),
    (
        "vellano-eastmere",
        "ST-0908",
        "ST-0012",
        "produce",
        "3",
        "04:45",
        "auction",
        "Producer aggregation",
    ),
    (
        "vellano-navaro",
        "ST-0908",
        "ST-0649",
        "produce",
        "3",
        "04:00",
        "auction",
        "Producer aggregation",
    ),
    (
        "harbour-fish",
        "PT-0271",
        "ST-0271",
        "fish",
        "3",
        "06:45",
        "retail",
        "Landing proxy and ice",
    ),
    (
        "nor",
        "TR-002",
        "ST-0187",
        "provisions",
        "3",
        "06:45",
        "retail",
        "Sailing and hand carry",
    ),
    (
        "pyr",
        "TR-001",
        "ST-0739",
        "provisions",
        "3",
        "06:45",
        "retail",
        "Sailing and hand carry",
    ),
)


def supply(roads, sites, inventory):
    for run, start, end, goods, day, depart, stage, dependency in RUNS:
        if stage == "pack":
            site_id, days, opens, closes = end, "2", "14:00", "17:00"
        else:
            dest = sites[inventory[HALL]["place_id"] if end == HALL else end]
            site_id = dest["site_id"]
            if stage == "auction":
                days, opens, closes = (
                    dest["auction_days"],
                    dest["receive_open"],
                    dest["auction"],
                )
            else:
                days, opens, closes = dest["days"], dest["opens"], dest["closes"]
        if day not in days:
            raise ValueError(f"Closed receiver on {run}")
        for season in ("dry", "rainy"):
            args = ([end], season)
            duration, length, wait, _, path = roads.search(*args, origin=start)
            road = roads.search(*args, origin=start, road=True)
            steps = [roads.edges[key] for key in path]
            walk = sum(
                e["length_m"]
                for e in steps
                if not e["ferry_id"] and not e[season + "_vehicle"]
            )
            ferry = "|".join(e["ferry_id"] for e in steps if e["ferry_id"])
            suspended = ""
            if ferry:
                suspended = (
                    "reachable"
                    if roads.search(*args, origin=start, ferry=False)
                    else "unreachable"
                )
            finish, on_time = ready(
                minutes(depart), duration, minutes(opens), minutes(closes)
            )
            yield dict(
                run=run,
                season=season,
                origin=start,
                destination=end,
                receiver_id=site_id,
                goods=goods,
                day=day,
                depart=depart,
                stage=stage,
                opens=opens,
                cutoff=closes,
                minutes=round(duration, 4),
                metres=round(length, 3),
                walk_m=round(walk, 3),
                wait_min=wait,
                ferry_id=ferry,
                without_ferry=suspended,
                road_minutes=round(road[0], 4) if road else "",
                handling_min=HANDLING,
                ready_min=round(finish, 4),
                window="in_time" if on_time else "late",
                dependency=dependency,
                edge_ids="|".join(path),
            )


def build(reference: Path, population: Path, out: Path):
    folder = out / "markets"
    if folder.exists() or any(
        out.resolve().is_relative_to(p.resolve()) for p in (reference, population)
    ):
        raise FileExistsError("Use a fresh markets folder outside G2 and P1")
    centres, inventory = inputs(reference, population)
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        roads = Roads(db)
        for key, power, water in db.execute(
            "SELECT id,power,water FROM current_places"
        ):
            if key in centres:
                centres[key].update(power=power, water=water)
    sites, audit = markets(centres, inventory[HALL], roads)
    runs = list(supply(roads, sites, inventory))
    rows = list(sites.values())
    summary = dict(
        edition="2026.8-I1",
        reference="2026.8-G2",
        manifest_sha256=ph.G2,
        population=ph.VERSION,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        sites=len(rows),
        authored=1,
        scenario=len(rows) - 1,
        tiers=dict(Counter(r["tier"] for r in rows)),
        sessions_per_week=sum(len(r["days"]) for r in rows),
        market_days={
            str(d): sum(str(d) in r["days"] for r in rows) for d in range(1, 8)
        },
        supply_runs=len(RUNS),
        note="All hours, pitches and consignments are scenario inputs. Travel to G2 stops does not establish freight service, refrigeration or permission.",
    )
    folder.mkdir()
    ph.write_csv(folder / "sites.csv", rows)
    ph.write_csv(folder / "siting.csv", audit)
    ph.write_csv(folder / "supply.csv", runs)
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "population", "out"):
        parser.add_argument(name, type=Path)
    print(build(**vars(parser.parse_args())))
