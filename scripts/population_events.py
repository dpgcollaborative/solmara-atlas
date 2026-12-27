"""Replay authored Solmara events without updating the January population."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3

from population_households import (
    COUNTRY,
    DATE,
    G2,
    attained,
    open_db,
    read_csv,
    write_csv,
    write_json,
)
from reference_release import digest


# Each entry annotates one dated story row. The key is always the event ID,
# never a name, occupation, place label or the position of a row in a file.
KINDS = {
    "E-001": "census",
    "E-002": "outreach_started",
    "E-003": "programme_expansion",
    "E-004": "deposit_option",
    "E-005": "shelter_opening",
    "E-006": "school_completion",
    "E-007": "school_start",
    "E-008": "antenatal_visit",
    "E-009": "visit_delay",
    "E-010": "offline_intake",
    "E-011": "submission",
    "E-012": "birth_and_notification",
    "E-013": "civil_registration",
    "E-014": "application_pending",
    "E-015": "collection",
    "E-016": "purchase",
    "E-017": "enquiry",
    "E-018": "pension_decision",
    "E-019": "pension_credit",
    "E-020": "withdrawal",
    "E-021": "application",
    "E-022": "permit_issued",
    "E-023": "evidence_and_draft",
    "E-024": "request",
    "E-025": "allocation",
    "E-026": "declaration",
    "E-027": "refusal",
    "E-028": "declaration_recorded",
    "E-029": "application",
    "E-030": "question",
    "E-031": "reply",
    "E-032": "company_registration",
    "E-033": "appointment",
    "E-034": "evidence_saved",
    "E-035": "evidence_shared",
    "E-036": "application",
    "E-037": "daytime_grant",
    "E-038": "request",
    "E-039": "simulated_payment",
    "E-040": "evening_refusal",
    "E-041": "claim",
    "E-042": "account_link",
    "E-043": "application",
    "E-044": "checks",
    "E-045": "inspection",
    "E-046": "proposal",
    "E-047": "licence_issued",
    "E-048": "dispatch",
}

# A single event can substantiate multiple independent facts. These compact
# annotations concern only the particular cases below, never the whole country.
# For permit validity, both calendar dates are inclusive, as in rules.csv.
FACTS = (
    ("E-010", "replacement", "received_offline"),
    ("E-011", "replacement", "submitted"),
    ("E-012", "birth", "occurred"),
    ("E-012", "notification", "sent"),
    ("E-013", "declaration_check", "checked"),
    ("E-013", "registration", "registered"),
    ("E-014", "household_update", "reported"),
    ("E-014", "child_support", "pending"),
    ("E-018", "pension_decision", "approved"),
    ("E-019", "pension_credit", "credited"),
    ("E-020", "cash_withdrawal", "withdrawn"),
    ("E-021", "trading_permit", "submitted"),
    ("E-022", "trading_permit", "issued"),
    ("E-023", "locker", "draft"),
    ("E-024", "locker", "requested"),
    ("E-025", "locker", "allocated"),
    ("E-026", "residence_declaration", "submitted"),
    ("E-027", "residence_declaration", "refused"),
    ("E-028", "residence_declaration", "recorded"),
    ("E-029", "company_filing", "submitted"),
    ("E-030", "company_filing", "question"),
    ("E-031", "company_filing", "answered"),
    ("E-032", "company_filing", "registered"),
    ("E-033", "director_appointment", "recorded"),
    ("E-034", "company_registration_copy", "saved"),
    ("E-035", "company_details", "shared"),
    ("E-036", "daytime_permit", "submitted"),
    ("E-037", "daytime_permit", "granted"),
    ("E-038", "evening_request", "submitted"),
    ("E-039", "evening_fee", "simulated_payment"),
    ("E-039", "evening_request", "pending"),
    ("E-040", "evening_request", "refused"),
    ("E-041", "account_link", "claimed"),
    ("E-042", "account_link", "confirmed"),
    ("E-043", "pharmacy_licence", "submitted"),
    ("E-044", "pharmacy_inspection", "booked"),
    ("E-045", "pharmacy_inspection", "passed"),
    ("E-046", "pharmacy_licence", "proposed"),
    ("E-047", "pharmacy_licence", "approved"),
)
AMOUNTS = {"pension_credit": 1600, "cash_withdrawal": 400, "evening_fee": 1200}
VALIDITY = {
    "E-022": ("2026-07-01", "2026-12-31"),
    "E-037": ("2027-01-01", "2027-12-31"),
    "E-047": ("2027-01-01", "2027-12-31"),
}

# An application and a payment can concern the same person, premises and
# business. Keep each reviewed sequence attached to its own request.
CASE_PATHS = {
    "SCN-01": ["E-021", "E-022"],
    "SCN-02": ["E-023", "E-024", "E-025"],
    "SCN-03": ["E-026", "E-027", "E-028"],
    "SCN-04": ["E-029", "E-030", "E-031", "E-032", "E-033", "E-034"],
    "SCN-05": ["E-035", "E-036", "E-037"],
    "SCN-06": ["E-038", "E-039", "E-040"],
    "SCN-07": ["E-041", "E-042"],
    "SCN-08": ["E-043", "E-044", "E-045", "E-046", "E-047"],
    "SCN-09": ["E-015", "E-048"],
    "SCN-10": ["E-009", "E-010", "E-011"],
}

CAUTIONS = {
    "E-005": "SC-006 has a separate shelter entrance. The G2 school trip ends at the school service stop.",
    "E-009": "ID-004 is the outreach service. Halvi checks the date at Pyr Nursing Station, PR-016 / HF-012.",
    "E-010": "The team takes the application offline. No precise intake door or network outage is stated.",
    "E-011": "The team submits at ID-003. The story records no trip by Halvi to Carrowen Harbour.",
    "E-012": "Nela has no January person key. The story supplies no registration number.",
    "E-013": "The declaration was checked. Its filing date and a certificate issue date are unspecified.",
    "E-014": "The application is pending. No award or payment is stated.",
    "E-020": "The ATM and market hall share an address but use separate doors. Withdrawal adds no income.",
    "E-028": "Home Affairs records the corrected declaration separately. The population register stays unchanged.",
    "E-037": "PS-007 is the office. Counter 4 at MK-001 is the subject of the grant for 2027.",
    "E-039": "The simulated checkout confirms payment. The evening request still awaits a decision.",
    "E-040": "The refusal concerns evening use only. The daytime grant stands.",
    "E-042": "The account link leaves the pre-existing appointment unchanged.",
    "E-045": "PR-005 identifies the inspected premises. No facility stop or timed trip is supplied.",
}


def index(rows, key):
    result = {}
    for row in rows:
        identity = row[key]
        if not identity or identity in result:
            raise ValueError(f"Missing or duplicate {key}: {identity}")
        result[identity] = row
    return result


def source():
    names = (
        "people",
        "households",
        "timeline",
        "services",
        "premises",
        "scenarios",
        "staff",
        "rules",
        "businesses",
        "business-roles",
        "case-steps",
        "institutions",
    )
    keys = {"case-steps": "eventId", "institutions": "code"}
    return {
        name: index(read_csv(COUNTRY / f"{name}.csv"), keys.get(name, "id"))
        for name in names
    }


def order(row):
    return row["date"], row["id"]


def check_links(data):
    events, steps, cases = data["timeline"], data["case-steps"], data["scenarios"]
    people, staff, businesses = data["people"], data["staff"], data["businesses"]
    if events.keys() != KINDS.keys():
        raise ValueError("Review event annotations against the current timeline")
    for pid, row in people.items():
        if row["householdId"] not in data["households"]:
            raise ValueError(f"Unknown January household for {pid}")
    for event_id, row in events.items():
        when = date.fromisoformat(row["date"])
        if when.isoformat() != row["date"]:
            raise ValueError(f"Expected a YYYY-MM-DD date for {event_id}")
        if row["phase"] != ("history" if when < DATE else "scenario"):
            raise ValueError(f"Incorrect phase for {event_id}")
        person = row["personId"]
        if person and (
            person not in people
            or date.fromisoformat(people[person]["birthDate"]) > when
        ):
            raise ValueError(f"Unknown or future person in {event_id}")
        if row["siteId"] and row["siteId"] not in data["services"]:
            raise ValueError(f"Unknown service in {event_id}")
    for chain, person, sites in (
        (
            ["E-008", "E-012", "E-013", "E-014"],
            "P-001",
            ["HC-001", "HF-002", "PS-002", "SW-001"],
        ),
        (["E-018", "E-019", "E-020"], "P-004", ["SW-001", "BK-001", "AT-002"]),
        (CASE_PATHS["SCN-10"], "P-010", ["ID-004", "ID-004", "ID-003"]),
    ):
        if any(events[e]["personId"] != person for e in chain):
            raise ValueError(f"Unexpected subject for {chain}")
        if [events[e]["siteId"] for e in chain] != sites:
            raise ValueError(f"Unexpected endpoint for {chain}")
        if sorted(chain, key=lambda e: order(events[e])) != chain:
            raise ValueError(f"Invalid event order for {chain}")
    for officer in staff.values():
        if officer["workplaceId"] not in data["premises"]:
            raise ValueError(f"Missing workplace for {officer['id']}")
        if officer["reportsTo"] and officer["reportsTo"] not in staff:
            raise ValueError(f"Missing supervisor for {officer['id']}")
    if any(b["premisesId"] not in data["premises"] for b in businesses.values()):
        raise ValueError("Unknown business premises")
    expected = {
        eid: scenario for scenario, chain in CASE_PATHS.items() for eid in chain
    }
    if (
        cases.keys() != CASE_PATHS.keys()
        or {eid: s["scenarioId"] for eid, s in steps.items()} != expected
    ):
        raise ValueError("Review missing or inconsistent scenario steps")
    for case_id, chain in CASE_PATHS.items():
        if sorted(chain, key=lambda e: order(events[e])) != chain:
            raise ValueError(f"Invalid event order for {case_id}")
    for eid, step in steps.items():
        case = cases[step["scenarioId"]]
        rule = data["rules"].get(case["ruleId"])
        if (
            eid not in events
            or case["personId"] != events[eid]["personId"]
            or case["premisesId"] not in data["premises"]
            or (case["businessId"] and case["businessId"] not in businesses)
            or not rule
            or rule["officeCode"] not in data["institutions"]
        ):
            raise ValueError(f"Broken scenario link at {eid}")
        if prior := case["startsAfter"]:
            if prior not in events or order(events[prior]) >= order(events[eid]):
                raise ValueError(f"Invalid prerequisite at {eid}")
        if officer := step["staffId"]:
            if (
                officer not in staff
                or staff[officer]["officeCode"] != rule["officeCode"]
            ):
                raise ValueError(f"Officer from wrong office at {eid}")
    proposer, reviewer = (steps[e]["staffId"] for e in ("E-046", "E-047"))
    if not proposer or not reviewer or proposer == reviewer:
        raise ValueError("Pharmacy approval needs an independent reviewer")
    start_actions = dict(
        owner="register", director="appoint", employee="issue", pharmacist="issue"
    )
    for role in data["business-roles"].values():
        business, start = role["businessId"], role["fromEventId"]
        if role["personId"] not in people or business not in businesses:
            raise ValueError(f"Broken business role {role['id']}")
        if start and (
            start not in steps
            or cases[steps[start]["scenarioId"]]["businessId"] != business
            or steps[start]["action"] != start_actions.get(role["role"])
        ):
            raise ValueError(f"Wrong starting event for business role {role['id']}")
    if int(data["rules"]["R-06"]["feeXsl"]) != AMOUNTS["evening_fee"]:
        raise ValueError("Inconsistent evening fee")
    permit = cases["SCN-02"]["startsAfter"]
    if (
        permit != "E-022"
        or cases["SCN-02"]["ruleId"] != "R-02"
        or events[permit]["personId"] != events["E-025"]["personId"]
        or events[permit]["siteId"] != events["E-025"]["siteId"]
        or not VALIDITY[permit][0] <= events["E-025"]["date"] <= VALIDITY[permit][1]
    ):
        raise ValueError(
            "Market locker requires the trader’s current permit at this market"
        )


def numbering(db):
    """Compare occupied doors with the fields of the example declaration."""
    states = ("assigned", "inapplicable", "unknown")
    measures = ("doors", "households", "residents")
    controls = {
        r[0]: tuple(r[1:])
        for r in db.execute(
            "SELECT place_id,households,residents FROM places ORDER BY place_id"
        )
    }
    columns = {f"{s}_{m}": 0 for s in states for m in measures}
    places = {k: {"place_id": k, **columns} for k in controls}
    for key, state, doors, households, residents, numbered in db.execute("""
        SELECT place_id,number_state,count(*),sum(households),sum(residents),
               sum(length(trim(coalesce(number,'')))>0)
        FROM a.doors WHERE households>0 GROUP BY place_id,number_state
    """):
        if (
            key not in places
            or state not in states
            or numbered != (doors if state == "assigned" else 0)
        ):
            raise ValueError(f"Unknown or inconsistent address state in {key}")
        for field, value in zip(measures, (doors, households, residents), strict=True):
            places[key][f"{state}_{field}"] = value
    for key, row in places.items():
        if (
            tuple(sum(row[f"{s}_{m}"] for s in states) for m in measures[1:])
            != controls[key]
        ):
            raise ValueError(f"Address counts differ from G2 for {key}")
    rows = list(places.values())
    totals = {col: sum(r[col] for r in rows) for col in columns}
    totals["residents_without_recorded_number"] = (
        totals["inapplicable_residents"] + totals["unknown_residents"]
    )
    totals["places_without_recorded_number_at_some_homes"] = sum(
        bool(r["inapplicable_doors"] or r["unknown_doors"]) for r in rows
    )
    return rows, totals


def crosswalk(reference, data):
    """Match the A4 door, G2 address and operational stop by their documented IDs."""
    with closing(open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        address = (
            reference / "addresses/addresses.gpkg"
        ).resolve().as_uri() + "?mode=ro"
        db.execute("ATTACH ? AS a", (address,))

        def query(sql, key, args=()):
            return index((dict(row) for row in db.execute(sql, args)), key)

        homes = query(
            """
            SELECT h.id household_id, h.place_id, d.id door_id, d.building_id, o.unit_id,
                   o.residents, h.address_id, h.origin_id, COALESCE(x.edge_id,'') approach_edge_id,
                   d.number_state
            FROM household_links h
            JOIN a.occupancy o ON o.household_id=h.id AND o.source='story'
            JOIN a.address_units u ON u.id=o.unit_id AND u.kind='dwelling'
            JOIN a.doors d ON d.id=u.door_id AND d.source_id=h.address_id AND d.place_id=h.place_id
            LEFT JOIN home_access x ON x.id=h.id
            WHERE (o.valid_from IS NULL OR o.valid_from<=?) AND (o.valid_to IS NULL OR o.valid_to>?)
              AND (x.id IS NULL OR (x.door_id=d.id AND x.place_id=h.place_id))
            ORDER BY h.id
        """,
            "household_id",
            (DATE.isoformat(), DATE.isoformat()),
        )

        sites = query(
            """
            SELECT s.id site_id, s.name site_name, s.settlementId place_id, t.node_id,
                   s.kind, d.id door_id, d.source_id address_id, d.access_point,
                   COALESCE(shelter.id,'') shelter_door_id, r.connection, r.on_grid_loss
            FROM services s JOIN net_stops t ON t.id=s.id AND t.kind='facility'
            JOIN net_nodes n ON n.id=t.node_id
            JOIN service_readiness r ON r.id=s.id AND r.place_id=s.settlementId
            JOIN addresses g ON g.site_id=s.id AND g.place_id=s.settlementId
            JOIN a.doors d ON d.source_id=g.id AND d.site_id=s.id AND d.place_id=s.settlementId
            LEFT JOIN a.doors shelter ON shelter.site_id=s.id AND shelter.access_point='shelter'
            WHERE d.access_point IN ('main','atm') ORDER BY s.id
        """,
            "site_id",
        )
        premises = query(
            """
            SELECT p.id premises_id, d.place_id, p.unit_id, d.id door_id, d.source_id address_id,
                   COALESCE(p.site_id,'') site_id, COALESCE(g.unit,'') unit
            FROM a.premises p JOIN premises_links g ON g.id=p.id AND g.site_id IS p.site_id
            JOIN a.address_units u ON u.id=p.unit_id
            JOIN a.doors d ON d.id=u.door_id AND d.source_id=g.address_id AND d.place_id=g.place_id
            ORDER BY p.id
        """,
            "premises_id",
        )
        declarations = query(
            """
            SELECT id event_id, case_id, household_id, context_door_id, target_door_id,
                   recorded_on, status, number_state FROM a.address_cases WHERE case_id='SCN-03'
        """,
            "event_id",
        )
        counts = numbering(db)

    if homes.keys() != data["households"].keys() or any(
        h["place_id"] != data["households"][k]["settlementId"] for k, h in homes.items()
    ):
        raise ValueError("Story residence differs from A4")
    if sites.keys() != data["services"].keys() or any(
        s["place_id"] != data["services"][k]["settlementId"] for k, s in sites.items()
    ):
        raise ValueError("Unknown or misplaced service endpoint")
    if premises.keys() != data["premises"].keys() or any(
        (p["place_id"], p["site_id"], p["unit"])
        != tuple(data["premises"][k][key] for key in ("settlementId", "siteId", "unit"))
        for k, p in premises.items()
    ):
        raise ValueError("Missing or inconsistent premises link")
    return homes, sites, premises, declarations, counts


def residents(data, homes, sites):
    people = []
    for key, person in sorted(data["people"].items()):
        home = homes[person["householdId"]]
        if person["siteId"] and person["siteId"] not in sites:
            raise ValueError(f"Missing regular site for {key}")
        people.append(
            dict(
                person_id=key,
                person=f"{person['givenName']} {person['familyName']}",
                age_years=attained(date.fromisoformat(person["birthDate"])),
                regular_site_id=person["siteId"],
            )
            | {k: v for k, v in home.items() if k != "residents"}
        )
    counts = Counter(p["household_id"] for p in people)
    if (
        len(people) != 24
        or len(homes) != 9
        or counts != {k: h["residents"] for k, h in homes.items()}
    ):
        raise ValueError("January household size differs from A4")
    return people


def verify_population(path, people):
    """Only explicit story keys can link a statistical member to the timeline."""
    counts = Counter(p["household_id"] for p in people)
    expected = Counter(
        (
            p["person_id"],
            int(p["age_years"]),
            p["household_id"],
            counts[p["household_id"]],
            p["place_id"],
            p["unit_id"],
            p["door_id"],
            p["building_id"],
            "story",
        )
        for p in people
    )
    with closing(open_db(path)) as db:
        actual = Counter(
            db.execute("""
            SELECT m.story_id, m.age_years, m.household_id, h.residents,
                   h.place_id, h.unit_id, h.door_id, h.building_id, h.source
            FROM members m LEFT JOIN households h ON h.household_id=m.household_id
            WHERE m.story_id IS NOT NULL OR h.source='story'
        """)
        )
    if expected != actual:
        raise ValueError("Story membership differs from the January population")


def timeline(data, people, sites, declarations):
    people = index(people, "person_id")
    rows = []
    for event in sorted(data["timeline"].values(), key=order):
        eid = event["id"]
        person = people.get(event["personId"], {})
        site = sites.get(event["siteId"], {})
        step = data["case-steps"].get(eid, {})
        scenario = data["scenarios"].get(step.get("scenarioId"), {})
        target = declared_state = ""
        if scenario.get("id") == "SCN-03":
            statement = declarations[eid]
            if (
                statement["recorded_on"] != event["date"]
                or statement["household_id"] != person["household_id"]
                or statement["context_door_id"] != person["door_id"]
                or statement["status"]
                != dict(submit="submitted", refuse="refused", record="recorded")[
                    step["action"]
                ]
                or statement["number_state"]
                != ("assigned" if step["action"] == "record" else "missing")
                or statement["target_door_id"]
                != (person["door_id"] if step["action"] == "record" else None)
            ):
                raise ValueError(f"Incorrect A4 declaration link for {eid}")
            target = statement["target_door_id"] or ""
            declared_state = statement["number_state"]
        rows.append(
            dict(
                event_id=eid,
                date=event["date"],
                phase=event["phase"],
                story=event["story"],
                person_id=event["personId"],
                person=person.get("person", ""),
                household_id=person.get("household_id", ""),
                place_id=person.get("place_id", ""),
                site_id=event["siteId"],
                site_name=site.get("site_name", ""),
                site_place_id=site.get("place_id", ""),
                scenario_id=scenario.get("id", ""),
                premises_id=scenario.get("premisesId", ""),
                staff_id=step.get("staffId", ""),
                action=step.get("action", ""),
                kind=KINDS[eid],
                event=event["event"],
                target_door_id=target,
                business_id=scenario.get("businessId", ""),
                rule_id=scenario.get("ruleId", ""),
                starts_after=scenario.get("startsAfter", ""),
                declared_number_state=declared_state,
            )
        )
    return rows


def trips(reference, rows, premises, people):
    # A comparison from the baseline home to a site is not a recorded journey.
    pairs = {
        (p["household_id"], p["regular_site_id"])
        for p in people
        if p["regular_site_id"]
    }
    for row in rows:
        if home := row["household_id"]:
            for site in (
                row["site_id"],
                premises.get(row["premises_id"], {}).get("site_id"),
            ):
                if site:
                    pairs.add((home, site))
    expected = {
        (h, s, t, m)
        for h, s in pairs
        for t in ("dry", "rainy")
        for m in ("foot", "mixed")
    }
    result = []
    for trip in read_csv(reference / "facility-travel.csv"):
        key = trip["originId"], trip["siteId"], trip["season"], trip["mode"]
        if key[:2] in pairs:
            if key not in expected or (trip["status"] == "reachable") != bool(
                trip["minutes"]
            ):
                raise ValueError(f"Invalid or duplicate trip {key}")
            expected.remove(key)
            result.append(
                dict(
                    household_id=key[0],
                    site_id=key[1],
                    season=key[2],
                    mode=key[3],
                    status=trip["status"],
                    minutes=trip["minutes"],
                    metres=trip["metres"],
                    ferry_wait_minutes=trip["ferryWait"],
                )
            )
    if expected:
        raise ValueError(f"Missing estimate for {min(expected)}")
    return result


def build(reference: Path, out: Path):
    folder = out / "events"
    if folder.exists() or folder.resolve().is_relative_to(reference.resolve()):
        raise FileExistsError("Use a fresh events directory outside the reference")
    if digest(reference / "SHA256SUMS") != G2:
        raise ValueError("This projection requires the original G2 release")
    data = source()
    check_links(data)
    homes, sites, premises, declarations, (numbers, totals) = crosswalk(reference, data)
    people = residents(data, homes, sites)
    db = out / "people.sqlite"
    if db.exists():
        verify_population(db, people)
    rows = timeline(data, people, sites, declarations)
    comparisons = trips(reference, rows, premises, people)
    roles = [
        dict(
            role_id=key,
            person_id=r["personId"],
            business_id=r["businessId"],
            role=r["role"],
            from_event_id=r["fromEventId"],
        )
        for key, r in sorted(data["business-roles"].items())
    ]
    by_event = index(rows, "event_id")
    facts = []
    for eid, topic, state in sorted(
        FACTS, key=lambda x: (by_event[x[0]]["date"], x[0])
    ):
        start, end = VALIDITY.get(eid, ("", ""))
        if eid == "E-025":
            # R-02 runs from allocation through the linked permit's final day.
            start = by_event[eid]["date"]
            end = VALIDITY[by_event[eid]["starts_after"]][1]
        amount = AMOUNTS.get(topic, "")
        if amount and f"{amount:,} stelo" not in by_event[eid]["event"]:
            raise ValueError(f"Review amount at {eid}")
        facts.append(
            dict(
                event_id=eid,
                topic=topic,
                state=state,
                amount_xsl=amount,
                valid_from=start,
                valid_to=end,
            )
        )
    conflicts = [
        dict(event_id=r["event_id"], note=CAUTIONS[r["event_id"]])
        for r in rows
        if r["event_id"] in CAUTIONS
    ]
    summary = dict(
        reference="2026.8-G2",
        manifest_sha256=G2,
        baseline=DATE.isoformat(),
        population_checked=db.exists(),
        households=len(homes),
        people=len(people),
        events=len(rows),
        scenarios=len(data["scenarios"]),
        case_steps=len(data["case-steps"]),
        sites=len(sites),
        premises=len(premises),
        trip_comparisons=len(comparisons),
        cautions=len(conflicts),
        first_date=rows[0]["date"],
        last_date=rows[-1]["date"],
        numbering=totals,
        **Counter(row["phase"] for row in rows),
    )
    folder.mkdir(parents=True)
    for name, records in (
        ("timeline", rows),
        ("people", people),
        ("sites", sites.values()),
        ("premises", premises.values()),
        ("trips", comparisons),
        ("facts", facts),
        ("roles", roles),
        ("conflicts", conflicts),
        ("numbering", numbers),
    ):
        write_csv(folder / f"{name}.csv", records)
    write_json(folder / "summary.json", summary)
    return summary


def as_of(folder: Path, day: str, *, through=None):
    """Last event known through the date or a named step that day, all stories selected."""
    cutoff = date.fromisoformat(day)
    visible = []
    for row in read_csv(folder / "timeline.csv"):
        when = date.fromisoformat(row["date"])
        if when > cutoff:
            break
        visible.append(row)
        if through == row["event_id"]:
            if when != cutoff:
                raise ValueError("through must refer to an event on the specified day")
            break
    ids = {e["event_id"] for e in visible}
    if through is not None and through not in ids:
        raise ValueError("Unknown through event on the specified day")
    facts = {}
    for fact in read_csv(folder / "facts.csv"):
        if fact["event_id"] in ids:
            fact["amount_xsl"] = int(fact["amount_xsl"]) if fact["amount_xsl"] else None
            facts[fact["topic"]] = fact
    roles = [
        r
        for r in read_csv(folder / "roles.csv")
        if r["from_event_id"] in ids or (not r["from_event_id"] and cutoff >= DATE)
    ]
    cautions = [r for r in read_csv(folder / "conflicts.csv") if r["event_id"] in ids]
    return dict(
        date=cutoff.isoformat(),
        events=visible,
        facts=facts,
        roles=roles,
        cautions=cautions,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "events", type=Path, help="directory containing a built timeline.csv"
    )
    cli.add_argument("day", help="inclusive date as YYYY-MM-DD")
    cli.add_argument("--through", help="stop after this event on the requested date")
    args = cli.parse_args()
    print(
        json.dumps(
            as_of(args.events, args.day, through=args.through),
            ensure_ascii=False,
            indent=2,
        )
    )
