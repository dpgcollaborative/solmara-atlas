"""Join the three authored stories without copying the Atlas datasets."""

import csv
import io
import json
import subprocess
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

SOURCES = {
    "country": "data/country/timeline.csv",
    "health": "data/health/timeline.csv",
    "people": "data/country/people.csv",
    "sites": "data/country/services.csv",
    "budgets": "data/country/budgets.csv",
    "population": "data/population/events/people.csv",
    "timeline": "data/population/events/timeline.csv",
    "households": "data/infrastructure/accounts/households.csv",
    "ledger": "data/infrastructure/accounts/ledger.csv",
    "stress": "data/infrastructure/accounts/stress.csv",
    "regional": "data/regional-access/query.cjs",
}
ACTORS = {
    "P-001": ("Elvessa Corgan", "HH-0000001"),
    "P-005": ("Orra Salvane", "HH-0000002"),
    "P-010": ("Halvi Tellen", "HH-0000003"),
    "P-012": ("Marindi Santos", "HH-0000004"),
}
COUNTRY_EVENTS = {
    "P-001": ("E-008", "E-012", "E-013", "E-014"),
    "P-010": ("E-009", "E-010", "E-011"),
    "P-005": ("E-015", "E-048"),
    "P-012": ("E-016", "E-017"),
}


def _verify(folder, files):
    """Check just the inputs we consume, including both ends of the R1 trip."""
    manifest = (folder / "SHA256SUMS").read_bytes()
    sums = {}
    for line in manifest.decode().splitlines():
        digest, name = line.split("  ", 1)
        sums[name] = digest
    for name in files:
        if sha256((folder / name).read_bytes()).hexdigest() != sums.get(name):
            raise ValueError(f"Check {folder.name}/{name} against SHA256SUMS")
    return sha256(manifest).hexdigest()


def _check_editions(root):
    population = root / "data/population"
    accounts = root / "data/infrastructure"
    digest = _verify(
        population, ("population.json", "events/people.csv", "events/timeline.csv")
    )
    _verify(
        accounts,
        (
            "infrastructure.json",
            "accounts/households.csv",
            "accounts/stress.csv",
            "accounts/ledger.csv",
        ),
    )
    p = json.loads((population / "population.json").read_bytes())
    i = json.loads((accounts / "infrastructure.json").read_bytes())
    if not (
        p["edition"] == i["population"] == "2026.8-P1"
        and i["edition"] == "2026.8-I1"
        and i["population_manifest_sha256"] == digest
        and p["parent"]["edition"] == i["reference"] == "2026.8-G2"
        and p["parent"]["manifest_sha256"] == i["reference_manifest_sha256"]
        and p["as_of"] == i["as_of"] == "2026-01-01"
        and i["currency"] == "XSL"
    ):
        raise ValueError("Expected matching G2, P1 and I1 January editions in XSL")


def _rows(root, source, key="id", published=None):
    path = SOURCES[source]
    if published is None:
        raw = (root / path).read_bytes()
    else:
        with ZipFile(published) as archive:
            matches = [
                name for name in archive.namelist() if name.partition("/")[2] == path
            ]
            if len(matches) != 1:
                raise ValueError(f"Expected one {path} in the published archive")
            raw = archive.read(matches[0])
    if source == "health":
        manifest = json.loads(
            (root / "data/source/services/published.json").read_bytes()
        )
        if sha256(raw).hexdigest() != manifest["files"][path]:
            raise ValueError(
                f"Check SCN-31 (E-159 and E-165) against the published {path}"
            )
        if published is not None and raw != (root / path).read_bytes():
            raise ValueError(f"Local {path} differs from the public archive")
    table = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")):
        if not row[key] or row[key] in table:
            raise ValueError(f"Missing or duplicate {key} in {path}")
        table[row[key]] = row
    return table


def _events(root, published, actors, sites):
    country = _rows(root, "country")
    timeline = _rows(root, "timeline", "event_id")
    health = _rows(root, "health", published=published)
    events = {}
    for person, ids in COUNTRY_EVENTS.items():
        for key in ids:
            row, p = country[key], timeline[key]
            site = sites[row["siteId"]]
            if not (
                row["personId"] == p["person_id"] == person
                and p["household_id"] == actors[person]["household_id"]
                and p["place_id"] == actors[person]["place_id"]
                and row["siteId"] == p["site_id"]
                and site["settlementId"] == p["site_place_id"]
                and site["name"] == p["site_name"]
                and row["date"] == p["date"]
                and row["event"] == p["event"]
            ):
                raise ValueError(f"Country event {key} disagrees with P1")
            events[key] = dict(
                date=row["date"], person=person, site=row["siteId"], event=row["event"]
            )

    # E-159 records E-012 at the hospital. P-001 is Elvessa in both timelines.
    birth = events["E-012"]
    if birth["site"] != "HF-002" or "Nela Corgan" not in birth["event"]:
        raise ValueError("Expected Nela's birth and notification at E-012")
    hospital_records = [
        key
        for key, row in health.items()
        if row["storyId"] == "SCN-31"
        and row["date"] == birth["date"]
        and row["personId"] == birth["person"]
        and row["siteId"] == birth["site"]
    ]
    if hospital_records != ["E-159"]:
        raise ValueError("Expected only E-159 to match the SCN-31 birth at E-012")
    day = date.fromisoformat(birth["date"])
    for key, site, when in (
        ("E-159", birth["site"], day),
        ("E-165", events["E-008"]["site"], day + timedelta(weeks=6)),
    ):
        row = health[key]
        if not (
            row["storyId"] == "SCN-31"
            and row["date"] == when.isoformat()
            and row["personId"] == birth["person"]
            and row["siteId"] == site
            and ("Nela Corgan" if key == "E-159" else "Nela") in row["event"]
            and (key != "E-159" or row["staffId"] == "STF-203")
        ):
            raise ValueError(f"Health event {key} disagrees with Nela's birth story")
        events[key] = dict(
            date=row["date"], person=row["personId"], site=site, event=row["event"]
        )
    return events


def _accounts(root, actors):
    people = _rows(root, "people")
    accounts = _rows(root, "households", "household_id")
    budgets = _rows(root, "budgets", "householdId")
    stress = _rows(root, "stress", "scenario")
    homes = {}
    for person, (name, hh) in ACTORS.items():
        p, a, row = people[person], actors[person], accounts[hh]
        if not (
            p["householdId"] == a["household_id"] == hh
            and f"{p['givenName']} {p['familyName']}" == a["person"] == name
            and a["door_id"] == row["door_id"]
            and a["place_id"] == row["place_id"]
            and a["unit_id"] == row["unit_id"]
            and budgets[hh]["closingFunds"] == row["closing_funds"]
        ):
            raise ValueError(f"Check the P1 home and I1 account for {person} in {hh}")
        if person != "P-012":  # The buyer's household is outside the three budgets.
            homes[hh] = dict(
                door=a["door_id"],
                place=a["place_id"],
                closing=int(row["closing_funds"]),
            )

    shocks = {}
    for key in ("farm_late", "grant_late", "transfer_delayed", "ferry_cancelled"):
        row = stress[key]
        person = "P-005" if key in ("farm_late", "grant_late") else "P-010"
        hh = actors[person]["household_id"]
        home = homes[hh]
        if not (
            row["household_id"] == hh
            and row["door_id"] == home["door"]
            and row["place_id"] == home["place"]
            and int(row["baseline_closing_funds"]) == home["closing"]
            and int(row["closing_funds"]) == home["closing"] + int(row["delta"])
        ):
            raise ValueError(f"Check I1 stress case {key} against {hh}")
        shocks[key] = int(row["closing_funds"])
    return homes, shocks


def _clock(seconds):
    if seconds is None:
        return None
    hour, minute = divmod(int(seconds // 60), 60)
    return f"{hour:02}:{minute:02}"


def _trips(root, home, sites):
    pension = _rows(root, "ledger", "livelihood_id")["L-006"]
    if not (
        pension["person_id"] == pension["collector_id"] == "P-010"
        and pension["household_id"] == ACTORS["P-010"][1]
        and pension["door_id"] == home["door"] == "D-0739-16230"
        and pension["site_id"] == "BK-006"
    ):
        raise ValueError("Check Halvi's pension collection at BK-006")
    query = root / SOURCES["regional"]
    target = sites[pension["site_id"]]["settlementId"]
    _verify(
        query.parent,
        (
            "query.cjs",
            "model.cjs",
            "journeys.js",
            "timetable.js",
            f"places/{home['place']}.js",
            f"places/{target}.js",
        ),
    )
    base = dict(
        place=home["place"],
        door=home["door"],
        site=pension["site_id"],
        day=2,
        weather="dry",
        visit=30,
        departure="05:30",
    )
    requests = {
        "early": base,
        "late": dict(base, departure="10:00"),
        "cancelled": dict(base, closed=["FR-02"]),
    }
    run = subprocess.run(
        ["node", str(query)],
        input=json.dumps(list(requests.values())),
        stdout=subprocess.PIPE,
        text=True,
        check=True,
    )
    result = {}
    for name, trip in zip(requests, json.loads(run.stdout), strict=True):
        if (
            trip["edition"] != "2026.8-R1"
            or trip["destination_door"] != pension["site_door_id"]
        ):
            raise ValueError("R1 destination disagrees with the I1 pension ledger")
        back = trip["home"]
        result[name] = dict(
            arrival=_clock(trip["arrival"]),
            home=_clock(back["arrival"]) if back else None,
            window=trip["window"],
            fits=trip["visitFits"],
            status=trip["status"],
        )
    return result


def load_sources(root: Path, published: Path | None = None) -> dict:
    """Read local data. An explicit public Atlas ZIP supplies only the health timeline."""
    _check_editions(root)
    actors = _rows(root, "population", "person_id")
    sites = _rows(root, "sites")
    homes, shocks = _accounts(root, actors)
    events = _events(root, published, actors, sites)
    trips = _trips(root, homes[actors["P-010"]["household_id"]], sites)
    return dict(
        events=events, homes=homes, shocks=shocks, trips=trips, sources=SOURCES.copy()
    )
