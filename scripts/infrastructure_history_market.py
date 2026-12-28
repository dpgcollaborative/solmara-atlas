"""Fictional fit-out and repair records for two entrances at Marindi Market Hall."""

from infrastructure_history_model import DAY, change


def build(sites, anchors):
    """Keep the hall layout, physical access and bank link as separate facts."""
    hall, atm = sites["MK-001"], sites["AT-002"]
    if (
        not hall["host_building_id"]
        or hall["host_building_id"] != atm["host_building_id"]
        or not hall["door_id"]
        or not atm["door_id"]
        or hall["door_id"] == atm["door_id"]
    ):
        raise ValueError("MK-001 and AT-002 need separate doors in the same building")
    if hall["operator"] != "MMC" or hall["stalls"] != "48" or hall["days"] != "123456":
        raise ValueError("MK-001 must match the council's six-day, 48-stall plan")
    if (
        atm["operator"] != "MCB"
        or atm["requires"] != "power|bank_link|card"
        or atm["days"] != "1234567"
    ):
        raise ValueError("AT-002 must match the bank's daily ATM plan and requirements")

    unit = "illustrative pitches per session"
    rows = [
        change(
            "MH-001",
            "MK-001",
            "stalls",
            36,
            "2021-01-11",
            "2021-01-11",
            "The council marks out three rows of twelve pitches in the hall built in 2020.",
            unit=unit,
        ),
        change(
            "MH-002",
            "AT-002",
            "installation",
            "installed",
            "2022-03-14",
            "2022-03-16",
            "Marindi Community Bank fits an ATM in the hall’s east wall with its own outside approach.",
            kind="event",
        ),
        change(
            "MH-003",
            "MK-001",
            "stalls",
            48,
            "2024-01-15",
            "2024-01-16",
            "Moving crate storage frees space for a fourth row of twelve pitches.",
            unit=unit,
        ),
        change(
            "MH-004",
            "MK-001",
            "south_entrance",
            "closed",
            "2025-08-28",
            "2025-08-28",
            "The council fences off the south entrance to replace cracked paving.",
        ),
        change(
            "MH-005",
            "AT-002",
            "east_approach",
            "clear",
            "2025-08-28",
            "2025-08-28",
            "A walk around the fence confirms a clear path to the ATM. Cash stocks are unknown.",
            kind="event",
        ),
        change(
            "MH-006",
            "AT-002",
            "bank_link_test",
            "failed",
            "2025-08-28",
            "2025-08-28",
            "The ATM gets no reply from the bank. The test leaves mobile coverage and the cause unresolved.",
            kind="event",
        ),
        change(
            "MH-007",
            "AT-002",
            "bank_link_test",
            "passed",
            "2025-08-29",
            "2025-08-29",
            "The bank replies to a second test. The test moves no money.",
            kind="event",
        ),
        change(
            "MH-008",
            "MK-001",
            "south_entrance",
            "clear",
            "2025-08-30",
            "2025-09-02",
            "The council removes the fence and clears the approach until the next inspection on 8 September.",
            end="2025-09-08",
        ),
        change(
            "MH-009",
            "MK-001",
            "stalls",
            hall["stalls"],
            DAY,
            DAY,
            f"The council plan allows 48 pitches per session, Monday to Saturday from {hall['opens']} to {hall['closes']}.",
            basis="snapshot",
            unit=unit,
        ),
        change(
            "MH-010",
            "AT-002",
            "requires",
            atm["requires"],
            DAY,
            DAY,
            f"The bank lists power, a bank link and a card as requirements. Its example hours are {atm['opens']} to {atm['closes']} daily.",
            basis="snapshot",
        ),
    ]
    return [dict(row, case="marindi") for row in rows]
