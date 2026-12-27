"""Fictional Marindi upgrades, constrained by the opening P2 directory."""

from infrastructure_history_model import DAY, change, visible

SLOTS = "illustrative front desk slots per staffed day"


def build(sites, anchors):
    """Keep the original civil return and its correction in the same ledger."""
    bank = anchors["E-004"]
    if bank["phase"] != "history" or bank["site_id"] != "BK-001":
        raise ValueError(
            "E-004 must describe the Marindi bank in the historical period"
        )
    if "pension deposits" not in sites["BK-001"]["services"]:
        raise ValueError("BK-001 is missing pension deposits")
    if "school meals" not in sites["SC-001"]["services"]:
        raise ValueError("SC-001 is missing school meals")

    def slots(key, site, start, desks, hours, summary, *, recorded="", replaces=""):
        # Match I1's appointment lengths. No shift or completed visit is implied.
        minutes = 30 if site == "HF-002" else 20
        count = desks * (hours * 60 // minutes)
        return change(
            key,
            site,
            "appointment_slots",
            str(count),
            start,
            recorded or start,
            summary,
            unit=SLOTS,
            replaces=replaces,
        )

    rows = [
        change(
            "MA-001",
            "HF-002",
            "beds",
            "87",
            "2015-01-01",
            "2015-01-01",
            "The opening inventory counts beds across the existing wards.",
            unit="beds",
        ),
        change(
            "MA-002",
            "HF-002",
            "beds",
            "99",
            "2017-08-14",
            "2017-08-18",
            "A converted store wing adds twelve beds.",
            unit="beds",
        ),
        change(
            "MA-003",
            "HF-002",
            "beds",
            "115",
            "2024-06-03",
            "2024-06-05",
            "The new ward adds sixteen beds to the hospital inventory.",
            unit="beds",
        ),
        slots(
            "MA-004",
            "HF-002",
            "2015-01-01",
            2,
            4,
            "Two desks each reserve four hours for half-hour appointments.",
        ),
        slots(
            "MA-005",
            "HF-002",
            "2019-04-08",
            3,
            4,
            "A third intake desk adds a four-hour session.",
        ),
        slots(
            "MA-021",
            "HF-002",
            "2025-08-04",
            2,
            4,
            "Two desks handle appointments while carpenters refit the third.",
        ),
        slots(
            "MA-022",
            "HF-002",
            "2025-08-18",
            3,
            4,
            "The third desk resumes appointments. Staff report the change the next day.",
            recorded="2025-08-19",
        ),
        slots(
            "MA-006",
            "HC-001",
            "2015-01-01",
            1,
            4,
            "One desk reserves four hours for twenty-minute appointments.",
        ),
        slots(
            "MA-007",
            "HC-001",
            "2020-07-06",
            2,
            4,
            "The centre fits a second desk alongside the first and doubles intake slots.",
        ),
        slots(
            "MA-008",
            "PS-002",
            "2015-01-01",
            1,
            2,
            "The registrar reserves two hours for twenty-minute appointments.",
        ),
        slots(
            "MA-009",
            "PS-002",
            "2018-01-15",
            1,
            3,
            "A third hour at the counter adds three appointment slots.",
        ),
        slots(
            "MA-010",
            "PS-002",
            "2023-12-18",
            1,
            5,
            "The late return lists five hours of appointments.",
            recorded="2024-01-09",
        ),
        slots(
            "MA-011",
            "PS-002",
            "2023-12-18",
            1,
            4,
            "The office corrects the return. One of the five hours was for filing.",
            recorded="2024-01-16",
            replaces="MA-010",
        ),
        change(
            "MA-012",
            "SC-001",
            "school_meals",
            "no",
            "2015-01-01",
            "2015-01-01",
            "Marindi Primary runs classes without a meal service.",
        ),
        change(
            "MA-013",
            "SC-001",
            "school_meals",
            "yes",
            "2016-02-01",
            "2016-02-08",
            "A kitchen extension lets the school start serving lunch.",
        ),
        change(
            "MA-014",
            "BK-001",
            "benefit_deposits",
            "no",
            "2015-01-01",
            "2015-01-01",
            "The branch offers savings accounts without direct benefit deposits.",
        ),
        change(
            "MA-015",
            "BK-001",
            "benefit_deposits",
            "yes",
            bank["date"],
            bank["date"],
            "The branch adds direct deposit for government benefits.",
            basis="source",
            source="E-004",
        ),
        change(
            "MA-016",
            "HC-001",
            "connection",
            sites["HC-001"]["connection"],
            DAY,
            DAY,
            "P2 gives the connection type without an installation date.",
            basis="snapshot",
        ),
    ]
    # Check the final reconstruction before adding the independent P2 figures.
    final = {(r["site"], r["aspect"]): r for r in visible(rows, "2025-12-31", DAY)}
    for key, site, aspect in (
        ("MA-017", "HF-002", "beds"),
        ("MA-018", "HF-002", "appointment_slots"),
        ("MA-019", "HC-001", "appointment_slots"),
        ("MA-020", "PS-002", "appointment_slots"),
    ):
        value = sites[site][aspect]
        if final[site, aspect]["value"] != value:
            raise ValueError(f"{site} {aspect} history disagrees with P2")
        summary = (
            "The P2 health register counts installed beds."
            if aspect == "beds"
            else "P2 retains the illustrative I1 appointment schedule."
        )
        rows.append(
            change(
                key,
                site,
                aspect,
                value,
                DAY,
                DAY,
                summary,
                basis="snapshot",
                unit=final[site, aspect]["unit"],
            )
        )
    return rows


def tables(sites, anchors):
    """Reconstruct each January with information recorded by the P2 snapshot."""
    rows = build(sites, anchors)
    previous = {}
    annual = []
    for year in range(2015, 2027):
        on = f"{year}-01-01"
        for row in visible(rows, on, DAY):
            if row["aspect"] not in {"beds", "appointment_slots"}:
                continue
            pair = row["site"], row["aspect"]
            count = int(row["value"])
            annual.append(
                dict(
                    as_of=on,
                    known=DAY,
                    site_id=row["site"],
                    aspect=row["aspect"],
                    value=row["value"],
                    unit=row["unit"],
                    change_from_previous=count - previous[pair]
                    if pair in previous
                    else "",
                    key=row["key"],
                    effective=row["start"],
                    recorded=row["recorded"],
                    basis=row["basis"],
                )
            )
            previous[pair] = count
    return {"marindi_capacity": annual}
