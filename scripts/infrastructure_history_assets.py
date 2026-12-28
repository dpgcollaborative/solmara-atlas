"""Fictional room allocations, staffing and equipment checks in two communities."""

from infrastructure_history_model import DAY, change, visible

SEATS_PER_ROOM = 30


def build(sites, anchors):
    """Only the final nurse count comes directly from the fictional directory."""
    if sites["SC-001"]["service"] != "primarySchools":
        raise ValueError("SC-001 must offer primary education only")
    pyr = sites["SC-005"]
    if (
        pyr["service"] != "primarySchools|secondarySchools"
        or "lower secondary" not in pyr["services"]
    ):
        raise ValueError("SC-005 must offer primary and lower secondary classes")
    nurses = sites["HF-012"]["nurses"]
    if nurses != "2":
        raise ValueError("HF-012 nurse history disagrees with P2")

    def rooms(key, site, day, count, summary, aspect="classrooms"):
        return change(key, site, aspect, count, day, day, summary, unit="rooms")

    rows = [
        rooms(
            "AS-001",
            "SC-001",
            "2015-01-01",
            6,
            "Marindi Primary has six furnished teaching rooms.",
        ),
        rooms(
            "AS-002",
            "SC-001",
            "2018-09-03",
            7,
            "A former staff workroom becomes a seventh classroom.",
        ),
        rooms(
            "AS-003",
            "SC-005",
            "2015-01-01",
            8,
            "The Pyr inventory counts eight furnished rooms across both levels.",
        ),
        rooms(
            "AS-004",
            "SC-005",
            "2015-01-01",
            2,
            "The timetable reserves two of the eight rooms for lower secondary.",
            "lower_secondary_rooms",
        ),
        rooms(
            "AS-005",
            "SC-005",
            "2021-08-16",
            9,
            "Fitting desks in a spare room gives primary classes another room.",
        ),
        rooms(
            "AS-006",
            "SC-005",
            "2023-02-06",
            3,
            "Lower secondary takes one room from primary in the same shift.",
            "lower_secondary_rooms",
        ),
        change(
            "AS-007",
            "HF-012",
            "nurses",
            "1",
            "2020-01-01",
            "2020-01-01",
            "The station lists one nurse on the staff roster.",
            unit="nurses",
        ),
        change(
            "AS-008",
            "HF-012",
            "nurses",
            "2",
            "2022-05-02",
            "2022-05-06",
            "The station fills a second nursing post.",
            unit="nurses",
        ),
        change(
            "AS-009",
            "HF-012",
            "nurses",
            nurses,
            DAY,
            DAY,
            "P2 counts nurses assigned to Pyr. Daily cover is unknown.",
            basis="snapshot",
            unit="nurses",
        ),
        change(
            "AS-010",
            "HF-012",
            "task_light",
            "working",
            "2025-05-30",
            "2025-06-02",
            "The station installs and tests a rechargeable examination lamp.",
            end="2025-07-01",
        ),
        change(
            "AS-011",
            "HF-012",
            "task_light",
            "out_of_service",
            "2025-06-03",
            "2025-06-03",
            "A broken switch takes the examination lamp out of use.",
        ),
        change(
            "AS-012",
            "HF-012",
            "task_light",
            "working",
            "2025-06-05",
            "2025-06-06",
            "A replacement switch passes the lamp test. The next check is due on 1 July.",
            end="2025-07-01",
        ),
    ]
    for row in rows:
        row["case"] = "marindi" if row["site"] == "SC-001" else "pyr"
    return rows


def tables(sites, anchors):
    """Allocate each room once per shift. P2 planning loads do not measure furniture."""
    rows = build(sites, anchors)
    annual = []
    for year in range(2015, 2027):
        on = f"{year}-01-01"
        states = {(r["site"], r["aspect"]): r for r in visible(rows, on, DAY)}
        for site in ("SC-001", "SC-005"):
            total = states[site, "classrooms"]
            rooms = int(total["value"])
            allocation = (
                states[site, "lower_secondary_rooms"] if site == "SC-005" else None
            )
            lower = int(allocation["value"]) if allocation else 0
            if not 0 <= lower <= rooms:
                raise ValueError(f"{site} has an impossible room allocation on {on}")
            annual.append(
                dict(
                    as_of=on,
                    known=DAY,
                    site_id=site,
                    basis="assumption",
                    inventory_key=total["key"],
                    allocation_key=allocation["key"] if allocation else "",
                    classrooms=rooms,
                    seats_per_room=SEATS_PER_ROOM,
                    primary_seats=(rooms - lower) * SEATS_PER_ROOM,
                    lower_secondary_seats=lower * SEATS_PER_ROOM,
                    seats_per_shift=rooms * SEATS_PER_ROOM,
                )
            )
    return {"school_capacity": annual}
