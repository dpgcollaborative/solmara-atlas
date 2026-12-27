"""Reconcile the nine January stories with G2 and P1, then replay one change at a time."""

import argparse
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import population_households as ph
from population_events import index
from population_verify import check_identity
from reference_release import digest, read

EXPENSES = ("food", "rent", "utilities", "transport", "school", "health", "other")
PERSONAL = ("salary", "casual", "grant", "pension")
HOMES = {
    "HH-0000001": "Corgan",
    "HH-0000002": "Salvane",
    "HH-0000003": "Halvi and Eska Tellen",
    "HH-0000004": "Marindi Santos",
    "HH-0000005": "Rask",
    "HH-0000006": "Delmira and Veran Tellen",
    "HH-0000007": "Peravel",
    "HH-0000008": "Aldaven",
    "HH-0000009": "Venn",
}

# Only explicit business and service links. A regular visit is not a workplace.
BUSINESS = {"L-001": "B-001", "L-003": "B-002", "L-015": "B-004"}
SITES = {
    "L-001": ("MK-001", "stall"),
    "L-003": ("AG-001", "collection"),
    "L-006": ("BK-006", "payout"),
    "L-009": ("SC-006", "work"),
    "L-010": ("BK-002", "work"),
    "L-012": ("SW-001", "work"),
    "L-013": ("PS-002", "work"),
    "L-014": ("HC-001", "work"),
}


def amount(text):
    if not text.isascii() or not text.isdecimal():
        raise ValueError(f"Expected whole non-negative stelo, got {text!r}")
    return int(text)


def inputs(reference, population):
    if digest(reference / "SHA256SUMS") != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    national = reference / "solmara.gpkg"
    if (
        f"{digest(national)}  solmara.gpkg"
        not in (reference / "SHA256SUMS").read_text().splitlines()
    ):
        raise ValueError("Different G2 national geography")
    p1 = read(population / "population.json")
    check_identity(p1)
    data, hashes = {}, {}
    for name in ("roles", "people", "timeline", "sites", "premises", "payments"):
        file = ("operations/" if name == "payments" else "events/") + name + ".csv"
        if digest(population / file) != p1["files"][file]:
            raise ValueError(f"Changed P1 input {file}")
        data[name] = list(ph.read_csv(population / file))
    for name in ("businesses", "livelihoods", "resources", "budgets"):
        path = ph.COUNTRY / (name + ".csv")
        hashes[path.name] = digest(path)
        if (
            name == "businesses"
            and hashes[path.name] != p1["inputs"]["data/country/businesses.csv"]
        ):
            raise ValueError("Business directory differs from P1")
        key = "householdId" if name in ("budgets", "resources") else "id"
        data[name] = index(ph.read_csv(path), key)
    return data, hashes


def residences(reference, people):
    # P1 events retain the A4 unit and G2 weighted origin at each story home.
    families = defaultdict(list)
    for p in people:
        families[p["household_id"]].append(p)
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        links = db.execute("""
            SELECT h.id,h.place_id,p.name,h.address_id,h.origin_id FROM household_links h
            JOIN places p ON p.place_id=h.place_id ORDER BY h.id
        """).fetchall()
    homes = {}
    for k, place_id, place, address, origin in links:
        family = families[k]
        doors = {
            (
                p["place_id"],
                p["address_id"],
                p["origin_id"],
                p["door_id"],
                p["building_id"],
                p["unit_id"],
            )
            for p in family
        }
        if len(doors) != 1 or next(iter(doors))[:3] != (place_id, address, origin):
            raise ValueError(f"P1 and G2 home disagree for {k}")
        _, _, _, door, building, unit = doors.pop()
        homes[k] = dict(
            household_id=k,
            name=HOMES[k],
            place_id=place_id,
            place=place,
            door_id=door,
            building_id=building,
            unit_id=unit,
            address_id=address,
            origin_id=origin,
            residents=len(family),
        )
    if len(people) != 24 or len(homes) != 9 or homes.keys() != families.keys():
        raise ValueError("Expected nine story households and 24 members")
    return homes


def businesses(data):
    premises = index(data["premises"], "premises_id")
    for bid, row in data["businesses"].items():
        roles = [r for r in data["roles"] if r["business_id"] == bid]
        baseline = [r for r in roles if not r["from_event_id"]]
        events = [r for r in data["timeline"] if r["business_id"] == bid]
        if any(e["date"] < "2026-02-01" for e in events):
            raise ValueError(f"Review dated business events for {bid}")

        def active(role):
            return "|".join(
                sorted(r["person_id"] for r in baseline if r["role"] == role)
            )

        yield dict(
            business_id=bid,
            name=row["name"],
            form=row["form"],
            activity=row["activity"],
            starting_status=row["startingStatus"],
            **premises[row["premisesId"]],
            owner_ids=active("owner"),
            director_ids=active("director"),
            livelihood_ids="|".join(k for k, b in BUSINESS.items() if b == bid),
            later_role_events="|".join(
                sorted({r["from_event_id"] for r in roles if r["from_event_id"]})
            ),
            later_event_ids="|".join(e["event_id"] for e in events),
            rule_ids="|".join(sorted({e["rule_id"] for e in events if e["rule_id"]})),
        )


def ledger(data, homes, companies):
    people = index(data["people"], "person_id")
    payments = index(data["payments"], "code")
    sites = index(data["sites"], "site_id")
    for key, r in data["livelihoods"].items():
        hh, actor, source = r["householdId"], r["personId"], r["source"]
        gross, cost = amount(r["receipts"]), amount(r["workCosts"])
        business = BUSINESS.get(key, "")
        site, role = SITES.get(key, ("", ""))
        programme, beneficiary, collector = {
            "L-005": ("CSG", "P-009", "P-005"),
            "L-006": ("OAP", "P-010", "P-010"),
        }.get(key, ("", "", ""))
        if source not in (*PERSONAL, "enterprise") or (cost and source != "enterprise"):
            raise ValueError(f"Review income source for {key}")
        if (not actor) != (key == "L-003") or any(
            people[p]["household_id"] != hh for p in (actor, collector) if p
        ):
            raise ValueError(f"Income member mismatch for {key}")
        if programme and (
            actor != beneficiary or gross != amount(payments[programme]["amount_xsl"])
        ):
            raise ValueError(f"Payment recipient or amount differs for {key}")
        if role == "work" and people[actor]["regular_site_id"] != site:
            raise ValueError(f"Workplace differs for {key}")
        if business:
            b = companies[business]
            owners = b["owner_ids"].split("|")
            actors = b["director_ids"].split("|") if source == "salary" else owners
            if (
                b["starting_status"] == "proposed"
                or (actor and actor not in actors)
                or any(people[p]["household_id"] != hh for p in owners)
            ):
                raise ValueError(f"Unexpected business ownership for {key}")
        yield dict(
            livelihood_id=key,
            household_id=hh,
            place_id=homes[hh]["place_id"],
            door_id=homes[hh]["door_id"],
            person_id=actor,
            person=people[actor]["person"] if actor else "",
            collector_id=collector,
            programme=programme,
            business_id=business,
            site_id=site,
            site_role=role,
            site_door_id=sites[site]["door_id"] if site else "",
            source=source,
            description=r["description"],
            receipts=gross,
            work_costs=cost,
            net_receipts=gross - cost,
        )


def settle(row):
    """Use one cash identity for the original stories and every alternative."""
    row["net_enterprise"] = row["enterprise_receipts"] - row["work_costs"]
    row["money_in"] = sum(row[k] for k in (*PERSONAL, "net_enterprise", "received"))
    row["living_costs"] = sum(row[k] for k in EXPENSES)
    row["money_out"] = row["living_costs"] + row["loan_payments"] + row["sent"]
    row["net_cash"] = row["money_in"] - row["money_out"]
    row["closing_funds"] = row["opening_funds"] + row["net_cash"]
    row["shortfall"] = max(0, -row["closing_funds"])
    return row


def accounts(homes, data, lines):
    if not (homes.keys() == data["budgets"].keys() == data["resources"].keys()):
        raise ValueError("Incomplete story accounts")
    for k, home in homes.items():
        b, resources = data["budgets"][k], data["resources"][k]
        earnings = [r for r in lines.values() if r["household_id"] == k]
        row = dict(
            **home,
            cash=amount(resources["cash"]),
            bank=resources["bank"],
            bank_funds=amount(resources["bankFunds"]),
            wallet=resources["wallet"],
            wallet_funds=amount(resources["walletFunds"]),
            opening_funds=amount(b["openingFunds"]),
            enterprise_receipts=sum(
                r["receipts"] for r in earnings if r["source"] == "enterprise"
            ),
            work_costs=sum(r["work_costs"] for r in earnings),
            **{
                s: sum(r["receipts"] for r in earnings if r["source"] == s)
                for s in PERSONAL
            },
            **{s: amount(b[s]) for s in (*EXPENSES, "sent", "received")},
            loan_payments=amount(b["loanPayments"]),
            loan_purpose=resources["loanPurpose"],
            own_food=amount(b["ownFood"]),
        )
        if (
            row["cash"] + row["bank_funds"] + row["wallet_funds"]
            != row["opening_funds"]
        ):
            raise ValueError(f"Opening funds differ for {k}")
        if settle(row)["closing_funds"] != amount(b["closingFunds"]):
            raise ValueError(f"Closing funds differ for {k}")
        yield row


def stress(base, lines):
    """Recompute the original household budget independently for each disruption."""

    def replay(
        scenario,
        group,
        title,
        assumption,
        line_id,
        *,
        share=(1, 1),
        avoid_cost=False,
        delay_transfer=False,
        cancel_trip=False,
        replace_fish=False,
    ):
        line = lines[line_id]
        home = base[line["household_id"]]
        row = home.copy()
        numerator, denominator = share

        def portion(field):
            value, remainder = divmod(line[field] * numerator, denominator)
            if remainder:
                raise ValueError(f"Fractional stelo in {scenario}")
            return value

        lost = portion("receipts")
        saved = portion("work_costs") if avoid_cost else 0
        source = line["source"]
        row["enterprise_receipts" if source == "enterprise" else source] -= lost
        row["work_costs"] -= saved
        held = home["received"] if delay_transfer else 0
        row["received"] -= held
        fare = home["transport"] if cancel_trip else 0
        row["transport"] -= fare
        replace = home["own_food"] if replace_fish else 0
        row["own_food"] -= replace
        row["food"] += replace
        settle(row)
        return dict(
            scenario=scenario,
            scenario_group=group,
            title=title,
            assumption=assumption,
            livelihood_id=line_id if lost else "",
            **row,
            receipt_loss=lost + held,
            cost_saved=saved,
            in_transit=held,
            expenses_saved=fare,
            replacement_food=replace,
            baseline_net_cash=home["net_cash"],
            baseline_closing_funds=home["closing_funds"],
            delta=row["net_cash"] - home["net_cash"],
        )

    yield replay(
        "stall_sunk",
        "stall",
        "Unsold vegetables",
        "Lose a quarter of stall receipts after paying for produce and fees.",
        "L-001",
        share=(1, 4),
    )
    yield replay(
        "stall_adjusted",
        "stall",
        "Smaller advance order",
        "Lose a quarter of sales but avoid a quarter of operating costs.",
        "L-001",
        share=(1, 4),
        avoid_cost=True,
    )
    yield replay(
        "farm_late",
        "farm",
        "The buyer pays next month",
        "A quarter of farm receipts arrive late. Seed and collection bills still fall due.",
        "L-003",
        share=(1, 4),
    )
    yield replay(
        "grant_late",
        "farm",
        "Nyra’s grant is late",
        "The child grant arrives after January. Farm receipts stay unchanged.",
        "L-005",
    )
    yield replay(
        "transfer_delayed",
        "island",
        "The transfer misses the trip",
        "Halvi collects her pension. Delmira has already sent the family payment.",
        "L-006",
        share=(0, 1),
        delay_transfer=True,
    )
    yield replay(
        "ferry_cancelled",
        "island",
        "No sailing this month",
        "Neither payment reaches Halvi. She saves both fares and keeps her garden food.",
        "L-006",
        delay_transfer=True,
        cancel_trip=True,
    )
    yield replay(
        "fish_sunk",
        "fish",
        "Catch lost after costs",
        "Lose all sales and the family’s fish after paying trip costs. Buy replacement food.",
        "L-008",
        replace_fish=True,
    )
    yield replay(
        "fish_avoided",
        "fish",
        "The boat stays ashore",
        "Lose all sales and avoid trip costs. Buy replacement food and pay the engine instalment.",
        "L-008",
        avoid_cost=True,
        replace_fish=True,
    )
    yield replay(
        "packing_lost",
        "casual",
        "Three packing days lost",
        "Lose three of eleven days at 300 each. Household spending stays fixed.",
        "L-011",
        share=(3, 11),
    )
    yield replay(
        "kitchen_lost",
        "casual",
        "Three kitchen shifts lost",
        "Lose three of eighteen café shifts at 350 each. The lunch counter is still proposed.",
        "L-007",
        share=(3, 18),
    )
    yield replay(
        "pharmacy_gap",
        "salary",
        "One month without Ivo’s salary",
        "Remove Ivo’s January pay from his other employer. Keep Mirela’s director salary.",
        "L-016",
    )


def build(reference: Path, population: Path, out: Path):
    folder = out / "accounts"
    if folder.exists() or any(
        out.resolve().is_relative_to(p.resolve()) for p in (reference, population)
    ):
        raise FileExistsError("Use a fresh accounts folder outside G2 and P1")
    data, hashes = inputs(reference, population)
    homes = residences(reference, data["people"])
    companies = index(businesses(data), "business_id")
    lines = index(ledger(data, homes, companies), "livelihood_id")
    actual = index(accounts(homes, data, lines), "household_id")
    if (
        len(companies) != 4
        or len(lines) != 16
        or sum(r["received"] - r["sent"] for r in actual.values())
    ):
        raise ValueError("Story accounts or family transfer differ")
    runs = list(stress(actual, lines))
    summary = dict(
        edition="2026.8-I1",
        period="2026-01",
        currency="XSL",
        manifest_sha256=ph.G2,
        population=ph.VERSION,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        country_inputs=hashes,
        households=len(actual),
        people=len(data["people"]),
        businesses=len(companies),
        livelihoods=len(lines),
        alternatives=len(runs),
        note="Nine selected stories. Each alternative changes one household independently. Negative closing funds measure an unmet amount.",
    )
    folder.mkdir()
    for name, rows in (
        ("ledger", lines.values()),
        ("businesses", companies.values()),
        ("households", actual.values()),
        ("stress", runs),
    ):
        ph.write_csv(folder / (name + ".csv"), rows)
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "population", "out"):
        parser.add_argument(name, type=Path)
    print(build(**vars(parser.parse_args())))
