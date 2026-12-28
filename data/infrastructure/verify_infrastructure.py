"""Check a local I1 package with Python alone. Checks consistency, not authorship."""

from collections import Counter, defaultdict
from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import zipfile

IDENTITY = {
    "edition": "2026.8-I1",
    "reference_manifest_sha256": "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b",
    "population_manifest_sha256": "c80531499d261f941900c0b3e1e7dd3276d4780afefec58f318eba93da5c203f",
    "mobility_manifest_sha256": "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43",
}
REQUIRED = set(
    """
Infrastructure.html Infrastructure.gpkg Infrastructure.qgz README.md verify_infrastructure.py
sites.csv sites.json offerings.csv alignment.csv
INFRASTRUCTURE-ACCOUNTS.md INFRASTRUCTURE-BANKS.md INFRASTRUCTURE-DEMOS.md INFRASTRUCTURE-FALLBACK.md
INFRASTRUCTURE-GIS.md INFRASTRUCTURE-LOCAL.md INFRASTRUCTURE-MARKETS.md INFRASTRUCTURE-PUBLIC.md INFRASTRUCTURE-SETTING.md
access/catchments.csv access/national.csv access/places.csv
accounts/businesses.csv accounts/households.csv accounts/ledger.csv accounts/stress.csv accounts/summary.json
banks/comparisons.csv banks/places.csv banks/sites.csv banks/summary.json
economy/activities.csv economy/places.csv economy/profiles.csv economy/seasonality.csv
economy/sensitivity.csv economy/summary.json fallback/markets.csv fallback/places.csv
local/nearest.csv.gz local/summary.json
markets/sites.csv markets/siting.csv markets/summary.json markets/supply.csv
payday/agents.csv payday/national.csv payday/places.csv payday/sensitivity.csv
refit/agents.csv refit/places.csv refit/plan.csv refit/trials.csv
public/access.csv public/appointments.csv public/concentrated.csv public/links.csv
public/notifications.csv public/outreach.csv public/sites.csv public/summary.json
sensitivity/access.csv sensitivity/agents.csv sensitivity/origins.csv sensitivity/payday.csv sensitivity/places.csv
setting/places.csv setting/sensitivity.csv setting/summary.json setting/zones.csv
""".split()
)
TOTAL = 1318200


def require(ok, message):
    if not ok:
        raise ValueError(f"Check {message}")


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def unique_object(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), "duplicate JSON key")
    return value


def inventory(out):
    # Read only the paths discovered locally, never paths supplied by a manifest.
    require(not out.is_symlink() and out.is_dir(), "package folder or link")
    found = set()
    for path in out.rglob("*"):
        name = path.relative_to(out).as_posix()
        require(not path.is_symlink(), f"unexpected link {name}")
        if path.is_dir():
            continue
        require(path.is_file(), f"unexpected entry {name}")
        found.add(name)
    delta = found ^ (REQUIRED | {"infrastructure.json", "SHA256SUMS"})
    require(not delta, f"file inventory {sorted(delta)}")
    meta = out / "infrastructure.json"
    record = json.loads(meta.read_bytes(), object_pairs_hook=unique_object)
    for key, value in IDENTITY.items():
        require(record[key] == value, key)
    hashes = record["files"]
    require(
        isinstance(hashes, dict) and hashes.keys() == REQUIRED, "JSON file inventory"
    )
    for name in sorted(REQUIRED):
        require(hashes[name] == digest(out / name), f"checksum for {name}")
    entries = hashes | {"infrastructure.json": digest(meta)}
    expected = "".join(f"{h}  {name}\n" for name, h in sorted(entries.items()))
    require((out / "SHA256SUMS").read_bytes() == expected.encode(), "SHA256SUMS")
    return entries


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames
        require(fields and len(set(fields)) == len(fields), f"headers in {path.name}")
        data = list(reader)
        require(
            data and all(None not in r and None not in r.values() for r in data),
            f"rows in {path.name}",
        )
        return data


def values(row, fields):
    return tuple(row[k] for k in fields.split())


def numbers(row, fields):
    result = tuple(map(int, values(row, fields)))
    require(min(result) >= 0, f"negative count in {fields}")
    return result


def index(table, key):
    result = {r[key]: r for r in table}
    require(
        len(result) == len(table) and "" not in result, f"duplicate or missing {key}"
    )
    return result


def projection(records):
    """Canonical sorted tuples for P1 controls, independent of I1 row order."""
    return sha256(
        json.dumps(sorted(records), separators=(",", ":")).encode()
    ).hexdigest()


def register(out):
    places = index(rows(out / "setting/places.csv"), "place_id")
    people = "place_id name commune_code district_code zone residents households"
    require(
        len(places) == 415
        and projection(values(p, people) for p in places.values())
        == "b11048e6e7ef00eaca91c31f45829bc4432d09a53695f0bcdcd95a70a441b273",
        "P1 settlement populations",
    )
    sites = index(rows(out / "sites.csv"), "site_id")
    original = "site_id name kind place_id district_code address_id building_id shelter_address_id"
    require(
        len(sites) == 2393
        and projection(
            values(r, original) for r in sites.values() if r["source"] == "authored"
        )
        == "5033ab5034a4e04a2f05aeccf173bb7b49c31641a37d20b504932a7800059be4",
        "P1 authored sites",
    )
    expected = set()
    hosts = set()
    for key, r in sites.items():
        p = places[r["place_id"]]
        require(
            values(r, "place district_code") == values(p, "name district_code"),
            f"site location {key}",
        )
        if r["source"] == "authored":
            require(
                r["position"] == "entrance" and r["door_id"] and r["stop_id"] == key,
                f"entrance {key}",
            )
        elif r["position"] == "centre":
            require(
                r["source"] == "scenario"
                and r["stop_id"] == r["place_id"]
                and not r["door_id"],
                f"proxy {key}",
            )
        else:
            door = r["door_id"]
            require(
                r["source"] == "scenario"
                and r["position"] in ("office", "shop")
                and door
                and r["edge_id"],
                f"commercial location {key}",
            )
            if r["host_site_id"]:
                host = sites[r["host_site_id"]]
                require(
                    r["service"] == "atms"
                    and host["service"] == "bankBranches"
                    and host["door_id"] == door
                    and host["place_id"] == r["place_id"],
                    f"shared ATM {key}",
                )
            else:
                require(door not in hosts, f"duplicate host {key}")
                hosts.add(door)
        expected.update(
            (key, r["place_id"], r["district_code"], s) for s in r["service"].split("|")
        )
    offers = rows(out / "offerings.csv")
    actual = {values(r, "site_id place_id district_code service") for r in offers}
    require(actual == expected and len(offers) == len(actual) == 2394, "site offerings")
    counts = Counter(
        values(r, "district_code service")
        for r in offers
        if r["district_control"] == "1"
    )
    require(
        projection((d, s, str(n)) for (d, s), n in counts.items())
        == "a5157180d2ab409cb76506ab021514bf264c68f8123c4e7786965ceab2cf7542",
        "P1 district supply",
    )
    for sector, size in (("markets", 44), ("banks", 1147), ("public", 325)):
        sector_sites = index(rows(out / sector / "sites.csv"), "site_id")
        require(len(sector_sites) == size, f"{sector} count")
        for key, r in sector_sites.items():
            site = sites[key]
            require(
                all(site[k] == r[k] for k in site.keys() & r.keys()),
                f"{sector} register {key}",
            )
    return places, sites, actual


def eligible(site, service, case):
    if service in ("cash", "wallet"):
        if site["cash_out"] != "1" or (
            service == "wallet" and site["service"] != "moneyAgents"
        ):
            return False
    elif site["service"] != service:
        return False
    day = {"tuesday": "2", "saturday": "6", "sunday": "7"}.get(case)
    if day:
        return day in site["days"] and site["opens"] <= "10:00" < site["closes"]
    if case == "regular":
        return site["tier"] in ("town", "wholesale")
    if case == "signal_loss":
        return site["outdoor"] == "stronger"
    return (
        case == "network"
        or case == "plus15"
        or (case == "authored" and site["source"] == "authored")
    )


def grouped(path, keys):
    groups = defaultdict(list)
    for r in rows(path):
        groups[values(r, keys)].append(r)
    return groups


def access(out, places, sites, baseline=None):
    folder = out / ("access" if baseline is None else "sensitivity")
    keys = "service case season"
    national = rows(folder / ("national.csv" if baseline is None else "access.csv"))
    local = grouped(folder / "places.csv", keys)
    totals = {values(r, keys): r for r in national}
    require(
        len(totals) == len(national) == (76 if baseline is None else 6)
        and totals.keys() == local.keys(),
        "access scenarios",
    )
    catches = grouped(folder / "catchments.csv", keys) if baseline is None else {}
    columns = "residents unreachable within15 within30 within60 within120"
    result = {}
    for key, n in totals.items():
        service, case, season = key
        ids = {k for k, r in sites.items() if eligible(r, service, case)}
        group = index(local[key], "place_id")
        result[key] = group
        require(
            group.keys() == places.keys() and len(ids) == int(n["destinations"]),
            f"access destinations {key}",
        )
        sums = [0] * 6
        for pid, r in group.items():
            stats = numbers(r, columns)
            pop, unreachable, a, b, c, d = stats
            require(
                pop == int(places[pid]["residents"])
                and a <= b <= c <= d <= pop - unreachable
                and (
                    r["plurality_site"] in ids
                    if unreachable < pop
                    else not r["plurality_site"]
                ),
                f"access {key} at {pid}",
            )
            if baseline is not None:
                old = numbers(baseline[key][pid], columns)
                require(
                    unreachable <= old[1]
                    and all(x >= y for x, y in zip(stats[2:], old[2:])),
                    f"local access {key} at {pid}",
                )
            for i, v in enumerate(stats):
                sums[i] += v
        require(
            tuple(sums) == numbers(n, columns) and sums[0] == TOTAL,
            f"access totals {key}",
        )
        if baseline is None:
            catch = index(catches.pop(key, []), "site_id")
            require(
                catch.keys() == ids
                and sum(int(r["residents"]) for r in catch.values()) == TOTAL - sums[1]
                and sum(int(r["within60"]) for r in catch.values()) == sums[4],
                f"catchments {key}",
            )
        if (service, case) == ("hospitals", "authored"):
            require(
                sums[4] == {"dry": 812756, "rainy": 539177}[season],
                "G2 hospital access",
            )
    require(not catches, "extra catchments")
    return result


def verify_totals(records, national, fields):
    totals = [sum(int(r[k]) for r in records) for k in fields.split()]
    require(
        tuple(totals) == numbers(national, fields),
        f"treasury totals {national['run']} {fields}",
    )


def closures(out, sites, baseline):
    keys = "site_id case season"
    lost = grouped(out / "fallback/places.csv", keys)
    markets = {k for k, s in sites.items() if s["service"] == "markets"}
    expected = {
        (k, c, s)
        for k in markets
        for c in ("network", "plus15")
        for s in ("dry", "rainy")
    }
    for r in rows(out / "fallback/markets.csv"):
        key = values(r, keys)
        require(key in expected, "duplicate or unknown market closure")
        expected.remove(key)
        market, case, season = key
        served = baseline["markets", case, season]
        places = index(lost.pop(key, []), "place_id")
        before, after, loss, nearest, alternative = numbers(
            r, "served60 after60 lost60 nearest60 alternative60"
        )
        require(
            before == sum(int(p["within60"]) for p in served.values())
            and len(places) == int(r["affected_places"])
            and before - after == loss == nearest - alternative
            and loss == sum(int(p["lost60"]) for p in places.values())
            and all(
                0 < int(p["lost60"]) <= int(served[pid]["within60"])
                for pid, p in places.items()
            )
            and (not r["main_fallback"] or r["main_fallback"] in markets - {market}),
            f"market closure {key}",
        )
    require(not expected and not lost, "market closure coverage")


def treasury(out, places, sites):
    agents = {k: r for k, r in sites.items() if eligible(r, "wallet", "network")}
    plan = index(rows(out / "refit/plan.csv"), "site_id")
    require(plan.keys() == agents.keys(), "treasury agent list")
    trials = rows(out / "refit/trials.csv")
    regional = rows(out / "payday/national.csv")
    variants = rows(out / "payday/sensitivity.csv")
    local = rows(out / "sensitivity/payday.csv")
    require(
        (len(regional), len(variants), len(local), len(trials)) == (9, 90, 9, 165),
        "treasury trials",
    )
    for group in (regional + variants, trials):
        require(
            len({values(r, "run seed slot_min") for r in group}) == len(group),
            "repeated treasury run",
        )
        for r in group:
            credits, stock, left, paid, far, isolated, queue, empty = numbers(
                r, "credits stock remaining paid far isolated queue empty"
            )
            require(
                credits == 15661 == paid + far + isolated + queue + empty
                and stock == 15240 == paid + left
                and numbers(r, "open_xsl paid_xsl unspent_xsl uncollected_xsl")
                == (600 * stock, 600 * paid, 600 * left, 600 * (credits - paid)),
                f"treasury balance {r['run']}",
            )
            require(
                r["run"] == r["weather"] + "-" + r["policy"]
                and int(r["days"])
                == (2 if r["policy"] in ("split", "local_split") else 1),
                f"payday schedule {r['run']}",
            )
    base = [r for r in trials if r["seed"] == "2026" and r["slot_min"] == "4"]
    require(len(base) == 15 and all(r in base for r in local), "local treasury replay")
    draw = {}
    for folder, detail in (
        ("payday", regional),
        ("sensitivity", local),
        ("refit", [r for r in base if r["policy"].startswith("local")]),
    ):
        reports = index(detail, "run")
        people = grouped(
            out / folder / ("origins.csv" if folder == "sensitivity" else "places.csv"),
            "run",
        )
        tills = grouped(out / folder / "agents.csv", "run")
        require(
            people.keys() == tills.keys() == {(run,) for run in reports},
            f"treasury detail {folder}",
        )
        for run, n in reports.items():
            origins = index(people[run,], "place_id")
            shops = index(tills[run,], "site_id")
            require(
                origins.keys() == places.keys() and shops.keys() == agents.keys(),
                f"treasury coverage {run}",
            )
            for k, r in origins.items():
                credits, *outcomes = numbers(r, "credits paid far isolated queue empty")
                require(
                    credits == sum(outcomes) == draw.setdefault(k, credits),
                    f"treasury credits {run} {k}",
                )
            for k, r in shops.items():
                stock, left, paid, queue, empty = numbers(
                    r, "stock remaining paid queue empty"
                )
                online = n["weather"] != "signal" or agents[k]["outdoor"] == "stronger"
                expected = (
                    24
                    if n["policy"] == "flat"
                    else int(plan[k]["local" if folder == "refit" else "regional"])
                )
                require(
                    r["place_id"] == agents[k]["place_id"]
                    and int(r["online"]) == int(online)
                    and (online or paid + queue + empty == 0)
                    and stock == left + paid == expected,
                    f"treasury agent {run} {k}",
                )
            verify_totals(origins.values(), n, "credits paid far isolated queue empty")
            verify_totals(shops.values(), n, "stock remaining paid queue empty")
            require(
                sum(int(r["online"]) for r in shops.values()) == int(n["active"]),
                f"active agents {run}",
            )


def economy(out, places, sites, access_rows):
    local = index(rows(out / "economy/places.csv"), "place_id")
    profiles = index(rows(out / "economy/profiles.csv"), "profile")
    require(
        local.keys() == places.keys()
        and {r["profile"] for r in local.values()} == profiles.keys(),
        "activity geography",
    )
    households = index(rows(out / "accounts/households.csv"), "household_id")
    ledger = index(rows(out / "accounts/ledger.csv"), "livelihood_id")
    businesses = index(rows(out / "accounts/businesses.csv"), "business_id")
    require(
        (len(households), len(ledger), len(businesses)) == (9, 16, 4),
        "example accounts",
    )
    receipts = Counter()
    for k, r in ledger.items():
        h = households[r["household_id"]]
        net = int(r["receipts"]) - int(r["work_costs"])
        require(net == int(r["net_receipts"]), f"ledger receipts {k}")
        receipts[r["household_id"]] += net
        require(
            values(r, "place_id door_id") == values(h, "place_id door_id")
            and (
                not r["site_id"] or sites[r["site_id"]]["door_id"] == r["site_door_id"]
            ),
            f"ledger links {k}",
        )
    for k, h in households.items():
        require(
            receipts[k] + int(h["received"]) == int(h["money_in"])
            and int(h["opening_funds"]) + int(h["money_in"]) - int(h["money_out"])
            == int(h["closing_funds"]),
            f"household receipts {k}",
        )
    examples = {
        k: (r["place_id"], scope)
        for table, scope in (
            (households, "household"),
            (ledger, "receipts"),
            (sites, "facility only"),
        )
        for k, r in table.items()
    }
    activities = grouped(out / "economy/activities.csv", "place_id")
    require(activities.keys() == {(k,) for k in places}, "activity coverage")
    for k, r in local.items():
        require(places[k].items() <= r.items(), f"setting {k}")
        dry = access_rows["markets", "network", "dry"][k]
        rainy = access_rows["markets", "network", "rainy"][k]
        regular = access_rows["markets", "regular", "rainy"][k]
        require(
            values(
                r,
                "market_id wet_market_id market_dry_median market_wet_median wet_market60 regular_wet60",
            )
            == (
                dry["plurality_site"],
                rainy["plurality_site"],
                dry["p50_min"],
                rainy["p50_min"],
                rainy["within60"],
                regular["within60"],
            )
            and int(r["fair_gain"])
            == int(rainy["within60"]) - int(regular["within60"]),
            f"market access {k}",
        )
        options = index(activities[k,], "activity")
        require(len(options) >= 3, f"activity mix {k}")
        for a in options.values():
            refs = a["source_ids"].split("|") if a["source_ids"] else []
            require(
                a["profile"] == r["profile"]
                and a["evidence"] == ("example" if refs else "candidate")
                and (
                    all(examples.get(ref) == (k, a["evidence_scope"]) for ref in refs)
                    if refs
                    else a["evidence_scope"] == "scenario"
                ),
                f"activity evidence {k} {a['activity']}",
            )
    for key, profile in profiles.items():
        members = [r for r in local.values() if r["profile"] == key]
        require(
            len(members) == int(profile["places"])
            and all(
                sum(int(r[f]) for r in members) == int(profile[f])
                for f in (
                    "residents",
                    "households",
                    "wet_market60",
                    "regular_wet60",
                    "fair_gain",
                )
            ),
            f"profile {key}",
        )
    return len(profiles)


def local_sources(out):
    info = json.loads(
        (out / "local/summary.json").read_bytes(), object_pairs_hook=unique_object
    )
    require(
        IDENTITY.items() <= info.items()
        and info["sites_sha256"] == digest(out / "sites.csv"),
        "M2 local walks and site register",
    )


def check_data(out):
    local_sources(out)
    places, sites, offerings = register(out)
    baseline = access(out, places, sites)
    access(out, places, sites, baseline)
    closures(out, sites, baseline)
    profiles = economy(out, places, sites, baseline)
    treasury(out, places, sites)
    return dict(
        edition=IDENTITY["edition"],
        places=len(places),
        residents=TOTAL,
        households=sum(int(p["households"]) for p in places.values()),
        sites=len(sites),
        offerings=len(offerings),
        profiles=profiles,
        access_runs=len(baseline),
    )


def geography(out):
    path = out / "Infrastructure.gpkg"
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        require(
            db.execute("pragma integrity_check").fetchall() == [("ok",)],
            "GeoPackage integrity",
        )
        for table, count in (("places", 415), ("communes", 66)):
            require(
                db.execute(
                    f"select count(*),count(geom),sum(residents) from {table}"
                ).fetchone()
                == (count, count, TOTAL),
                f"GIS {table}",
            )
        for table, fields in (
            ("sites", "site_id place_id service position door_id"),
            ("offerings", "site_id place_id service district_code"),
        ):
            mapped = db.execute(
                f"select {','.join(fields.split())} from {table}"
            ).fetchall()
            require(
                Counter(mapped)
                == Counter(values(r, fields) for r in rows(out / f"{table}.csv")),
                f"GIS {table}",
            )
        require(
            db.execute("select count(geom) from supply").fetchone() == (20,),
            "market routes",
        )
    with zipfile.ZipFile(out / "Infrastructure.qgz") as project:
        require(
            any(name.endswith(".qgs") for name in project.namelist())
            and project.testzip() is None,
            "QGIS project",
        )


def verify(out: Path):
    entries = inventory(out)
    report = check_data(out)
    geography(out)
    return report | {"files": len(entries)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -I verify_infrastructure.py FOLDER")
    try:
        print(json.dumps(verify(Path(sys.argv[1])), sort_keys=True))
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        csv.Error,
        zipfile.BadZipFile,
        sqlite3.Error,
    ) as error:
        sys.exit(f"I1 verification failed. {error}")
