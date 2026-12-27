"""Allocate I1 bank counters, cash machines and wallet agents to settlements."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3

import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

BRANCH, ATM, AGENT = "bankBranches", "atms", "moneyAgents"
PREFIX = {BRANCH: "BK", ATM: "AT", AGENT: "MM"}
KIND = {BRANCH: "bank-branch", ATM: "atm", AGENT: "agent-shop"}
LABEL = {BRANCH: "bank counter", ATM: "ATM", AGENT: "wallet agent"}
PLANS = ("balanced", "hubs", "spread", "extension")
REMOTE = {"remote-highland", "outer-island"}
MAX_APPROACH_M = 150

# The G2 text specifies transactions for individual examples. An account
# credit (BK-001) does not establish a cash deposit service at the counter.
OFFERS = {
    "BK-001": {"account_service"},
    "BK-002": {"account_service", "transfer"},
    "BK-003": {"account_service", "cash_in"},
    "BK-004": {"cash_in"},
    "BK-005": {"account_service", "cash_in"},
    "BK-006": {"cash_out", "counter_pension"},
    "AT-001": {"cash_out"},
    "AT-002": {"cash_out"},
    "MM-001": {"cash_in", "cash_out"},
    "MM-002": {"transfer", "cash_out"},
    "MM-003": {"transfer", "cash_in"},
    BRANCH: {"cash_in", "cash_out", "account_service", "transfer"},
    ATM: {"cash_out"},
    AGENT: {"cash_in", "cash_out"},
}
SERVICES = {
    BRANCH: "Cash deposits, account withdrawals, accounts and transfers",
    ATM: "Cash withdrawals and balance enquiries",
    AGENT: "Mobile money deposits and withdrawals",
}
REQUIRES = {
    BRANCH: "staff|power|bank_link",
    ATM: "power|bank_link|card",
    AGENT: "staff|charged_device|mobile_link|wallet",
}
# All precise times are assumptions, including those for the named examples.
HOURS = {
    BRANCH: ("12345", "09:00", "15:30"),
    AGENT: ("123456", "07:00", "18:00"),
    ATM: ("123456", "07:00", "19:00"),
    "branch_wall": ("1234567", "06:00", "22:00"),
    "AT-001": ("1234567", "05:30", "20:30"),
    "AT-002": ("1234567", "06:00", "22:00"),
    "BK-003": ("12345", "06:30", "14:00"),
    "MM-003": ("123456", "05:30", "17:00"),
}


def inventory(reference, population):
    manifest = reference / "SHA256SUMS"
    if digest(manifest) != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    hashes = manifest.read_text(encoding="utf-8").splitlines()
    for name in ("solmara.gpkg", "addresses/addresses.gpkg"):
        if f"{digest(reference / name)}  {name}" not in hashes:
            raise ValueError(f"Different G2 input {name}")
    hashes = (population / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    release = read(population / "population.json")
    check_identity(release)
    for name in (
        "population.json",
        "inventory/district_supply.csv",
        "inventory/sites.csv",
        "places.csv",
    ):
        checksum = digest(population / name)
        if f"{checksum}  {name}" not in hashes or (
            name != "population.json" and checksum != release["files"][name]
        ):
            raise ValueError(f"Different P1 input {name}")

    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        path = (reference / "addresses/addresses.gpkg").resolve().as_uri()
        db.execute("ATTACH DATABASE ? AS a", (path + "?mode=ro",))
        # A shop may share a door with dwelling units. Exclude the whole door
        # whenever any unit there belongs to a named household or business.
        shops = {
            key: (total, dry, rainy)
            for key, total, dry, rainy in db.execute(
                """
                SELECT d.place_id, count(distinct d.id),
                       count(distinct d.id) FILTER (WHERE e.dry_vehicle=1),
                       count(distinct d.id) FILTER (WHERE e.dry_vehicle=1 AND e.rainy_vehicle=1)
                FROM a.doors d JOIN a.address_units u ON u.door_id=d.id
                LEFT JOIN a.walks w ON w.door_id=d.id AND w.distance_m<=?
                LEFT JOIN net_edges e ON e.id=w.edge_id
                WHERE d.use='mixed' AND u.kind='shop' AND d.site_id IS NULL
                  AND d.id NOT IN (
                    SELECT u.door_id FROM a.address_units u JOIN a.premises p ON u.id=p.unit_id
                    UNION
                    SELECT u.door_id FROM a.address_units u JOIN a.occupancy o ON u.id=o.unit_id
                    WHERE o.source='story')
                GROUP BY d.place_id
            """,
                (MAX_APPROACH_M,),
            )
        }
        area = {
            r["id"]: dict(r)
            for r in db.execute("""
            SELECT c.id,c.mobile,c.power,c.assessment outdoor,c.id=a.seat_id seat,c.district_code,c.residents
            FROM current_places c JOIN adm3 a ON a.adm3_pcode=c.commune_code
        """)
        }
        targets = {
            (r["district_code"], r["service"]): r["planned"]
            for r in db.execute(
                "SELECT district_code,service,planned FROM district_supply"
            )
            if r["service"] in PREFIX
        }
    places = {}
    for r in ph.read_csv(population / "places.csv"):
        key = r["place_id"]
        if key in places or (r["district_code"], int(r["residents"])) != (
            area[key]["district_code"],
            area[key]["residents"],
        ):
            raise ValueError(f"Inconsistent P1 settlement {key}")
        total, dry, rainy = shops.get(key, (0, 0, 0))
        places[key] = dict(
            place_id=key,
            place=r["name"],
            district_code=r["district_code"],
            zone=r["zone"],
            residents=int(r["residents"]),
            adults=int(r["age18_plus"]),
            urban=int(r["urban"]),
            seat=area[key]["seat"],
            shops=total,
            dry_shop=dry,
            rainy_shop=rainy,
            power=area[key]["power"],
            mobile=area[key]["mobile"],
            outdoor=area[key]["outdoor"],
        )
    if places.keys() != area.keys() or len(places) != 415:
        raise ValueError("Incomplete G2 and P1 settlement crosswalk")

    examples = [
        r
        for r in ph.read_csv(population / "inventory/sites.csv")
        if r["category"] == "finance"
    ]
    counts = defaultdict(dict)
    for r in ph.read_csv(population / "inventory/district_supply.csv"):
        district, service = r["district_code"], r["service"]
        if service not in PREFIX:
            continue
        ids = sorted(
            s["site_id"]
            for s in examples
            if s["district_code"] == district and s["supply_keys"] == service
        )
        planned = targets.pop((district, service))
        if (
            planned != int(r["planned"])
            or len(ids) != int(r["authored"])
            or planned != int(r["unplaced"]) + len(ids)
            or "|".join(ids) != r["site_ids"]
        ):
            raise ValueError(f"Inconsistent P1 supply for {district}/{service}")
        counts[district][service] = planned
    if targets or len(examples) != 11:
        raise ValueError("Incomplete financial inventory")
    return places, examples, counts


def eligible(place, service, plan):
    # Leave the last shop in each settlement for other infrastructure.
    if place["shops"] < 2:
        return False
    if plan == "extension" and service == AGENT:
        return True
    if (
        place["mobile"] not in ("reliable-4g", "patchy-4g")
        or place["outdoor"] == "below"
    ):
        return False
    if service == AGENT:
        return True
    return (
        place["power"] == "grid"
        and place["dry_shop"] > 0
        and (service == ATM or place["residents"] >= 3000)
    )


def priority(place, service, n, plan):
    """Allocate by adults per next offering, with explicit hub and reach tests."""
    if plan == "hubs":
        weight = 4 if place["urban"] else 1
    elif service == AGENT:
        weight = 1
    else:
        weight = 1.5 if place["urban"] else 1.25 if place["seat"] else 1
    first = plan in ("spread", "extension") and n == 0
    return (not first, -place["adults"] * weight / (n + 1), place["place_id"])


def site(place, service, key, *, host="", example=None):
    original = example or {}
    days, opens, closes = HOURS.get(key, HOURS["branch_wall" if host else service])
    offers = OFFERS[key if example else service]
    host_type = "counter" if service == BRANCH else "shop"
    if example:
        host_type = "authored"
    elif host:
        host_type = "branch"
    row = dict(
        site_id=key,
        place_id=place["place_id"],
        place=place["place"],
        district_code=place["district_code"],
        service=service,
        kind=KIND[service],
        source="authored" if example else "scenario",
        name=original.get("name", f"{place['place']} {LABEL[service]} {key[-3:]}"),
        operator=original.get("operator", ""),
        services=original.get("services", SERVICES[service]),
        access=original.get("access", ""),
        address_id=original.get("address_id", ""),
        building_id=original.get("building_id", ""),
        host_site_id=host,
        host_type=host_type,
    )
    for field in (
        "cash_out",
        "cash_in",
        "transfer",
        "account_service",
        "counter_pension",
    ):
        row[field] = 1 if field in offers else ""
    return dict(
        row,
        requires=REQUIRES[service],
        cash_out_requires=("atm_notes" if service == ATM else "cash")
        if row["cash_out"]
        else "",
        cash_in_requires="e_float" if row["cash_in"] and service == AGENT else "",
        days=days,
        opens=opens,
        closes=closes,
        special_hours={"BK-001": "early_market_days", "BK-006": "early_ferry_days"}.get(
            key, ""
        ),
    )


def allocate(district, places, targets, examples, plan):
    rows = [
        site(places[r["place_id"]], r["supply_keys"], r["site_id"], example=r)
        for r in examples
    ]
    free = {k: p["shops"] - 1 for k, p in places.items()}
    road = {k: p["dry_shop"] for k, p in places.items()}
    for service, prefix in PREFIX.items():
        local = Counter(r["place_id"] for r in rows if r["service"] == service)
        candidates = [p for p in places.values() if eligible(p, service, plan)]
        # Only new counters can lend space. G2's named doors remain unchanged.
        hosts = (
            [r for r in rows if r["service"] == BRANCH and r["source"] == "scenario"]
            if service == ATM
            else []
        )
        for i in range(targets[service] - local.total()):
            key = f"I1-{prefix}-{district[3:]}-{i + 1:03}"
            if i < len(hosts):
                host = hosts[i]
                where = host["place_id"]
                row = site(places[where], service, key, host=host["site_id"])
            else:
                available = [
                    p
                    for p in candidates
                    if free[p["place_id"]] > 0
                    and (service == AGENT or road[p["place_id"]] > 0)
                ]
                if not available:
                    raise ValueError(f"{district}/{service} has no eligible host left")
                choice = min(
                    available,
                    key=lambda p: priority(p, service, local[p["place_id"]], plan),
                )
                where = choice["place_id"]
                free[where] -= 1
                if service != AGENT:
                    road[where] -= 1
                row = site(choice, service, key)
            local[where] += 1
            rows.append(row)
    if Counter(r["service"] for r in rows) != targets:
        raise ValueError(f"Unmatched financial supply in {district}")
    return rows


def is_open(row, day, at):
    return str(day) in row["days"] and row["opens"] <= at < row["closes"]


def functions(row, screen):
    """Distinguish inability to take deposits from inability to pay out."""
    deposit, withdraw = bool(row["cash_in"]), bool(row["cash_out"])
    if row["service"] == AGENT:
        if screen == "mobile_loss":
            return False, False
        return deposit and screen != "empty_float", withdraw and screen != "empty_till"
    if row["service"] == ATM and screen == "empty_atm":
        return False, False
    return deposit, withdraw


def comparisons(plan, rows, places):
    for screen in (
        "weekday",
        "evening",
        "sunday",
        "mobile_loss",
        "strong_mobile",
        "empty_till",
        "empty_float",
        "empty_atm",
        "grid_loss",
        "no_extension_links",
    ):
        day, at = {"evening": (2, "18:00"), "sunday": (7, "10:00")}.get(
            screen, (2, "10:00")
        )
        opened = deposits = payouts = two_way = 0
        inward, both = set(), set()
        outward = defaultdict(set)
        for row in rows:
            if not is_open(row, day, at):
                continue
            opened += 1
            key = row["place_id"]
            place = places[key]
            if screen == "grid_loss" and place["power"] == "grid":
                continue
            if (
                screen == "strong_mobile"
                and row["service"] == AGENT
                and (place["mobile"] != "reliable-4g" or place["outdoor"] != "stronger")
            ):
                continue
            if (
                screen == "no_extension_links"
                and row["service"] == AGENT
                and not eligible(place, AGENT, "balanced")
            ):
                continue
            cash_in, cash_out = functions(row, screen)
            if cash_in:
                deposits += 1
                inward.add(key)
            if cash_out:
                payouts += 1
                outward[key].add(row["host_site_id"] or row["site_id"])
            if cash_in and cash_out:
                two_way += 1
                both.add(key)
        yield dict(
            plan=plan,
            screen=screen,
            day=day,
            at=at,
            open_sites=opened,
            cash_in_sites=deposits,
            cash_out_sites=payouts,
            cash_out_hosts=sum(len(h) for h in outward.values()),
            one_host_places=sum(len(h) == 1 for h in outward.values()),
            one_host_residents=sum(
                places[k]["residents"] for k, h in outward.items() if len(h) == 1
            ),
            two_way_sites=two_way,
            cash_in_places=len(inward),
            cash_out_places=len(outward),
            two_way_places=len(both),
            cash_in_residents=sum(places[k]["residents"] for k in inward),
            cash_out_residents=sum(places[k]["residents"] for k in outward),
            remote_cash_out_residents=sum(
                places[k]["residents"] for k in outward if places[k]["zone"] in REMOTE
            ),
        )


def by_place(plan, rows, places):
    counts = Counter((r["place_id"], r["service"]) for r in rows)
    new = [r for r in rows if r["source"] == "scenario" and not r["host_site_id"]]
    hosts = Counter(r["place_id"] for r in new)
    road = Counter(r["place_id"] for r in new if r["service"] != AGENT)
    for key, place in places.items():
        local = {service: counts[key, service] for service in PREFIX}
        yield dict(
            plan=plan,
            **place,
            **local,
            new_hosts=hosts[key],
            new_road_hosts=road[key],
            rainy_shortfall=max(0, road[key] - place["rainy_shop"]),
            conditional_agents=0
            if eligible(place, AGENT, "balanced")
            else local[AGENT],
        )


def build(reference: Path, population: Path, out: Path):
    folder = out / "banks"
    if folder.exists() or any(
        folder.resolve().is_relative_to(root.resolve())
        for root in (population, reference)
    ):
        raise FileExistsError("Use a fresh banks directory outside G2 and P1")
    places, examples, quotas = inventory(reference, population)
    screens, counts = [], []
    for plan in PLANS:
        rows = []
        for district, quota in sorted(quotas.items()):
            local = {k: p for k, p in places.items() if p["district_code"] == district}
            named = [r for r in examples if r["district_code"] == district]
            rows.extend(allocate(district, local, quota, named, plan))
        if plan == "balanced":
            sites = rows
        screens.extend(comparisons(plan, rows, places))
        counts.extend(by_place(plan, rows, places))

    summary = dict(
        edition="2026.8-I1",
        as_of="2026-01-01",
        manifest_sha256=ph.G2,
        population=ph.VERSION,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        plan="balanced",
        max_approach_m=MAX_APPROACH_M,
        services=Counter(r["service"] for r in sites),
        authored=len(examples),
        new_offerings=len(sites) - len(examples),
        new_hosts=sum(r["new_hosts"] for r in counts if r["plan"] == "balanced"),
        shared_atms=sum(bool(r["host_site_id"]) for r in sites),
        scope="Hypothetical local offers. No assurance of public entry, power, link, staff, cash, account access or travel.",
    )
    folder.mkdir()
    ph.write_csv(folder / "sites.csv", sites)
    ph.write_csv(folder / "places.csv", counts)
    ph.write_csv(folder / "comparisons.csv", screens)
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("reference", "population", "out"):
        cli.add_argument(arg, type=Path)
    result = build(**vars(cli.parse_args()))
    print(sum(result["services"].values()), "offerings in the balanced plan")
