"""Expand door totals into fictional units and household histories.

The 2026-01-01 stock is occupancy WHERE valid_to IS NULL. All intervals are
half-open. A missing start means the move-in date is unknown. A case is a
report or a scenario, never an update to that stock or proof of residence.
"""

import csv
import random
from collections import defaultdict
from pathlib import Path
from zlib import crc32

COUNTRY = Path(__file__).resolve().parents[1] / "data/country"
TABLES = {
    "address_units": """id TEXT UNIQUE NOT NULL, door_id TEXT NOT NULL REFERENCES doors(id),
        kind TEXT NOT NULL, level INTEGER, label TEXT""",
    "occupancy": """household_id TEXT NOT NULL, unit_id TEXT NOT NULL REFERENCES address_units(id),
        residents INTEGER NOT NULL CHECK(residents>0), source TEXT NOT NULL,
        valid_from TEXT, valid_to TEXT, CHECK(valid_from<valid_to)""",
    "premises": """id TEXT UNIQUE NOT NULL, unit_id TEXT NOT NULL REFERENCES address_units(id),
        site_id TEXT, name TEXT NOT NULL, address TEXT NOT NULL""",
    "address_aliases": """door_id TEXT NOT NULL REFERENCES doors(id), label TEXT NOT NULL,
        kind TEXT NOT NULL, valid_from TEXT, valid_to TEXT, evidence TEXT NOT NULL,
        CHECK(valid_from<valid_to)""",
    "address_cases": """id TEXT UNIQUE NOT NULL, case_id TEXT NOT NULL, title TEXT NOT NULL,
        household_id TEXT NOT NULL, context_door_id TEXT NOT NULL REFERENCES doors(id),
        target_door_id TEXT REFERENCES doors(id), reported_address TEXT NOT NULL,
        number_state TEXT, role TEXT NOT NULL, status TEXT NOT NULL, source TEXT NOT NULL,
        recorded_on TEXT NOT NULL, valid_from TEXT, valid_to TEXT, evidence TEXT NOT NULL,
        note TEXT NOT NULL, CHECK(valid_from<valid_to)""",
}


def household_sizes(key, households, residents):
    """Reserve one per household, then distribute remaining people within the door."""
    if residents < households or households < 0 or (not households and residents):
        raise ValueError(
            f"{key}: cannot fit {residents} people in {households} households"
        )
    if households == 1:
        return [residents]
    sizes = [1] * households
    if residents > households:
        draw = random.Random(crc32(key.encode())).randrange
        for _ in range(residents - households):
            sizes[draw(households)] += 1
    return sizes


def country_rows(name):
    with (COUNTRY / f"{name}.csv").open(encoding="utf-8") as file:
        return {r["id"]: r for r in csv.DictReader(file)}


def original_links(source, places):
    homes = {}
    for r in source.execute("""
        SELECT h.id,h.address_id,h.place_id,r.residents FROM household_links h
        JOIN residential_points r ON r.id=h.origin_id AND r.kind='story'"""):
        if r["place_id"] in places:
            homes[r["address_id"]] = r
    links = defaultdict(list)
    for r in source.execute("SELECT * FROM premises_links ORDER BY id"):
        if r["place_id"] in places:
            links[r["address_id"]].append(r)
    return homes, links


def household_sequences(source):
    # Reserve ranges against the full edition so pilot exports use the same IDs.
    # These are issuance sequences only. Moves keep the issued household ID.
    sequences = {}
    start = 1_000_001
    for place, count in source.execute("""
        SELECT place_id,sum(households) FROM residential_points
        GROUP BY place_id ORDER BY place_id"""):
        sequences[place] = start
        start += count
    return sequences


def unit_rows(door, sizes, story, sequence, share):
    """Yield a unit and its one or two households, from the ground up."""
    mixed = door["use"] == "mixed"
    first = int(mixed and door["floors"] > 1)
    count = len(sizes) - int(share)
    if mixed:
        yield (f"U-{door['id']}-S", door["id"], "shop", 0, "Shop 1"), []
    for i in range(count):
        level = first + i * min(door["floors"] - first, count) // count
        label = f"Flat {i + 1}" if count > 1 or mixed else None
        key = f"U-{door['id']}-{i + 1}"
        residents = []
        for pos in [i, count] if share and i == 0 else [i]:
            if pos == 0 and story:
                household = story["id"]
                kind = "story"
            else:
                household = f"HH-{sequence + pos:07d}"
                kind = "modelled"
            residents.append((household, key, sizes[pos], kind))
        yield (key, door["id"], "dwelling", level, label), residents


def populate(db, source):
    """Add attribute tables to a new package. The caller owns the transaction."""
    for name, columns in TABLES.items():
        db.execute(f"CREATE TABLE {name} (fid INTEGER PRIMARY KEY, {columns})")
    places = {r[0] for r in db.execute("SELECT DISTINCT place_id FROM doors")}
    homes, links = original_links(source, places)
    sequence = household_sequences(source)
    original = country_rows("premises")
    cases = {}
    units, occupancy, premises = [], [], []

    def flush():
        db.executemany("INSERT INTO address_units VALUES(NULL,?,?,?,?,?)", units)
        db.executemany(
            "INSERT INTO occupancy VALUES(NULL,?,?,?,?,NULL,NULL)", occupancy
        )
        db.executemany("INSERT INTO premises VALUES(NULL,?,?,?,?,?)", premises)
        units.clear()
        occupancy.clear()
        premises.clear()

    for door in db.execute("""
        SELECT id,source_id,place_id,households,residents,floors,use,label,street,
               number,number_state,basis,neighbourhood FROM doors ORDER BY place_id,id"""):
        place, key = door["place_id"], door["id"]
        story = homes.pop(door["source_id"], None)
        operations = links.pop(door["source_id"], ())
        if any(p["place_id"] != place for p in operations) or (
            story and story["place_id"] != place
        ):
            raise ValueError(f"{key}: original address changed settlement")
        n = door["households"]
        people = door["residents"]
        sizes = household_sizes(
            key, n - int(bool(story)), people - (story["residents"] if story else 0)
        )
        if story:
            sizes.insert(0, story["residents"])
        # A small illustrative subset of multi-household doors shares one dwelling.
        eligible = not story and n >= 2
        share = eligible and (
            crc32(key.encode()) % 13 == 0
            or (place == "ST-0649" and "shared" not in cases)
        )
        first_home = None
        for unit, tenants in unit_rows(door, sizes, story, sequence[place], share):
            units.append(unit)
            occupancy.extend(tenants)
            if tenants and first_home is None:
                first_home = tenants[0]
                example = (door, first_home[0])
                if story:
                    cases[story["id"]] = example
                elif not operations:
                    choose_examples(cases, example, share)
        sequence[place] += n
        for p in operations:
            row = original[p["id"]]
            if p["id"] == "PR-007":
                if not first_home or first_home[0] != "HH-0000007":
                    raise ValueError("PR-007 must share the rented home of HH-0000007")
                unit_id = first_home[1]
            else:
                unit_id = f"U-{p['id']}"
                units.append((unit_id, key, "premises", None, p["unit"] or None))
            name = "Rented home" if p["id"] == "PR-007" else row["name"]
            premises.append((p["id"], unit_id, p["site_id"], name, row["address"]))
        if len(units) >= 4096:
            flush()
    if homes or links:
        missing = [row["id"] for row in homes.values()]
        missing.extend(row["id"] for group in links.values() for row in group)
        raise ValueError(f"Unmatched source links: {', '.join(missing)}")
    flush()
    db.execute("CREATE INDEX unit_door ON address_units(door_id)")
    db.execute("CREATE INDEX household_unit ON occupancy(unit_id)")
    db.execute("CREATE INDEX story_unit ON occupancy(unit_id) WHERE source='story'")
    db.execute(
        "CREATE UNIQUE INDEX current_home ON occupancy(household_id) WHERE valid_to IS NULL"
    )
    add_cases(db, cases)
    return list(TABLES)


def choose_examples(cases, example, share):
    door, _ = example
    place = door["place_id"]
    if place == "ST-0649":
        if (
            door["neighbourhood"] == "Western extension"
            and "growth" not in cases
            and door["number_state"] == "inapplicable"
        ):
            cases["growth"] = example
            return
        if (
            door["number"]
            and door["street"]
            and door["number_state"] == "assigned"
            and door["basis"] == "generated"
        ):
            cases.setdefault("rename", example)
        if share and "shared" not in cases:
            cases["shared"] = example
            return
        for name in ("mail", "claim", "conflict", "displaced", "host"):
            if name not in cases:
                cases[name] = example
                break
    if place == "ST-0516":
        cases.setdefault("previous" if "moved" in cases else "moved", example)
    if place == "ST-0904" and door["number_state"] == "inapplicable":
        if " m " in door["label"] and " of the " in door["label"]:
            if "landmark" not in cases or " m " not in cases["landmark"][0]["label"]:
                cases["landmark"] = example
        else:
            cases.setdefault("landmark", example)
    if place == "ST-0739":
        cases.setdefault("offline", example)
    if place == "ST-0012" and door["neighbourhood"] == "New gardens":
        cases.setdefault("gardens", example)


def add_cases(db, examples):
    """Illustrative exceptions. Keep reports, delivery and occupancy independent."""

    def event(
        key,
        case,
        title,
        role,
        status,
        date,
        evidence,
        note,
        *,
        event_id=None,
        source="modelled",
        target=None,
        line=None,
        number_state=None,
        start=None,
        end=None,
    ):
        door, household = examples[key]
        dest = examples[target][0] if target else None
        db.execute(
            """INSERT INTO address_cases VALUES(
            NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                event_id or case,
                case,
                title,
                household,
                door["id"],
                dest["id"] if dest else None,
                line or dest["label"],
                number_state or (dest["number_state"] if dest else None),
                role,
                status,
                source,
                date,
                start,
                end,
                evidence,
                note,
            ),
        )

    if "HH-0000007" in examples:
        timeline = country_rows("timeline")
        for event_id, status, text in [
            ("E-026", "submitted", "Orchard Lane alone leaves the number blank."),
            (
                "E-027",
                "refused",
                "The numbered street needs a house number under R-03.",
            ),
            (
                "E-028",
                "recorded",
                "A fresh filing gives number 6. Home Affairs records it separately from Population.",
            ),
        ]:
            corrected = event_id == "E-028"
            event(
                "HH-0000007",
                "SCN-03",
                "SCN-03 · Correct a declaration",
                "declared",
                status,
                timeline[event_id]["date"],
                "R-03 · PR-007",
                text,
                event_id=event_id,
                source="scenario",
                target="HH-0000007" if corrected else None,
                line="6 Orchard Lane, Marindi"
                if corrected
                else "Orchard Lane, Marindi",
                number_state="assigned" if corrected else "missing",
            )

    if "HH-0000003" in examples:
        event(
            "HH-0000003",
            "CARE",
            "Two households, one family",
            "usual",
            "reported",
            "2026-01-01",
            "Household story",
            "A child lives with her grandmother on Pyr. Her mother lives in Navaro. Count the child only on Pyr.",
            source="story",
            target="HH-0000003",
        )

    if "shared" in examples:
        event(
            "shared",
            "METER",
            "One meter, two households",
            "residential",
            "reported",
            "2025-12-19",
            "Tenant interview",
            "Two households share a dwelling. The renter has no utility bill in their name. The meter serves both.",
            target="shared",
        )
    if "mail" in examples:
        event(
            "mail",
            "MAIL",
            "A separate postal address",
            "postal",
            "requested",
            "2025-12-10",
            "Delivery preference",
            "PO Box 417, Navaro is for letters only. It has no residential coordinates.",
            line="PO Box 417, Navaro",
            number_state="inapplicable",
        )
    if "landmark" in examples:
        event(
            "landmark",
            "PATH",
            "A home without a street number",
            "residential",
            "reported",
            "2025-12-08",
            "Field directions",
            "Field directions guide the visit. No house number applies here.",
            target="landmark",
        )
    if "growth" in examples:
        event(
            "growth",
            "EDGE",
            "Building on the western edge",
            "residential",
            "reported",
            "2025-12-22",
            "Resident sketch",
            "This family built in the Western extension and holds no title. A sketch helps the field team find the gate. Tenure remains a separate question.",
            target="growth",
        )
    if "gardens" in examples:
        event(
            "gardens",
            "SPLIT",
            "An address after subdivision",
            "residential",
            "unresolved",
            "2025-12-15",
            "Earlier plot plan",
            "A form still says Plot 14, New gardens. After subdivision, ask which entrance the household uses before matching the form.",
            line="Plot 14, New gardens",
            number_state="unknown",
        )
    if "offline" in examples:
        event(
            "offline",
            "FERRY",
            "A delayed field report",
            "usual",
            "received",
            "2026-01-01",
            "Offline interview",
            "Captured on Pyr on 28 December. The team synchronised at the connected office on 1 January.",
            target="offline",
            start="2025-12-28",
        )
    if "host" in examples:
        event(
            "displaced",
            "STAY",
            "Temporary shelter",
            "temporary",
            "reported",
            "2025-12-29",
            "Host interview",
            "Storm repairs displaced the household. A temporary stay with relatives leaves the usual count here.",
            target="host",
            start="2025-12-29",
            end="2026-01-08",
        )
    if "previous" in examples:
        old, other = examples["previous"]
        _, household = examples["moved"]
        db.execute(
            "UPDATE occupancy SET valid_from='2025-11-01' WHERE household_id=? AND valid_to IS NULL",
            (household,),
        )
        db.execute(
            """INSERT INTO occupancy
            SELECT NULL, ?, prior.unit_id, current.residents, 'modelled', NULL, '2025-11-01'
            FROM occupancy prior, occupancy current
            WHERE prior.household_id=? AND current.household_id=?
            AND prior.valid_to IS NULL AND current.valid_to IS NULL""",
            (household, other, household),
        )
        event(
            "moved",
            "MOVE",
            "A change of home",
            "usual",
            "superseded",
            "2025-11-01",
            "Move report",
            f"The previous home was {old['label']}. The household moved on 1 November and kept its ID.",
            target="previous",
            end="2025-11-01",
        )
    if "rename" in examples:
        door = examples["rename"][0]
        old = (
            "Old Customs Way" if door["street"] != "Old Customs Way" else "Customs Row"
        )
        db.execute(
            """INSERT INTO address_aliases
            SELECT NULL,id,number || ' ' || ?, 'former',NULL,'2025-07-01','Modelled street rename'
            FROM doors WHERE street=? AND place_id='ST-0649' AND number_state='assigned'
            AND basis='generated' ORDER BY id""",
            (old, door["street"]),
        )
    if "conflict" in examples:
        for key in ("claim", "conflict"):
            db.execute(
                """INSERT INTO address_aliases VALUES
                (NULL,?,'7 Customs Lane','disputed','2025-12-01',NULL,'Conflicting field reports')""",
                (examples[key][0]["id"],),
            )


def details(db, place_id):
    """Sparse place export. Only story IDs, public premises and case summaries."""
    result = defaultdict(lambda: {"units": [], "aliases": [], "refs": [], "notes": []})
    for door, label in db.execute(
        """
        SELECT d.id,u.label FROM doors d JOIN address_units u ON u.door_id=d.id
        WHERE d.place_id=? AND u.label IS NOT NULL ORDER BY d.id,u.fid""",
        (place_id,),
    ):
        result[door]["units"].append(label)
    for door, key, name in db.execute(
        """
        SELECT u.door_id,p.id,p.name FROM premises p JOIN address_units u ON u.id=p.unit_id
        JOIN doors d ON d.id=u.door_id WHERE d.place_id=? ORDER BY p.id""",
        (place_id,),
    ):
        result[door]["refs"].append(key)
        if key != "PR-007":
            result[door]["refs"].append(name)
    for door, key in db.execute(
        """
        SELECT d.id,o.household_id FROM doors d JOIN address_units u ON u.door_id=d.id
        JOIN occupancy o ON o.unit_id=u.id WHERE d.place_id=? AND o.source='story'
        AND o.valid_to IS NULL ORDER BY o.household_id""",
        (place_id,),
    ):
        result[door]["refs"].append(key)
    for door, label, kind in db.execute(
        """
        SELECT a.door_id,a.label,a.kind FROM address_aliases a JOIN doors d ON d.id=a.door_id
        WHERE d.place_id=? ORDER BY a.fid""",
        (place_id,),
    ):
        result[door]["aliases"].append(label)
        result[door]["notes"].append(
            f"{label} was used before July 2025."
            if kind == "former"
            else f"Two doors claim {label}. Confirm the entrance before delivery."
        )
    for door, title, date, source, note, role, address in db.execute(
        """
        SELECT c.context_door_id,c.title,c.recorded_on,c.source,c.note,c.role,c.reported_address
        FROM address_cases c
        JOIN doors d ON d.id=c.context_door_id WHERE d.place_id=? ORDER BY c.recorded_on,c.id""",
        (place_id,),
    ):
        if role == "postal":
            result[door]["postal"] = address
        result[door]["case"] = title
        result[door]["notes"].append(f"{date} · {source.capitalize()} · {note}")
    return dict(result)
