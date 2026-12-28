"""Fictional alternatives to the uninterrupted Pyr civil visit, outside the ledger."""

from infrastructure_history_model import read

ORIGINAL = "2026-02-23"
PROPOSAL = "2026-03-02"
PRIOR = 5


def allowance(root, sites):
    """Borrow only the February allowance and the separate disruption assumption."""
    counter = sites.get("PS-008", {})
    office = sites.get("PS-004", {})
    if (
        counter.get("site_id") != "PS-008"
        or office.get("site_id") != "PS-004"
        or counter.get("kind") != "outreach"
        or counter.get("services") != "civil intake"
        or counter.get("link") != "PS-004"
        or office.get("kind") != "cr-office"
        or counter.get("operator") != "CRPD"
        or office.get("operator") != "CRPD"
        or office.get("district_code") != counter.get("district_code")
    ):
        raise ValueError("Check CRPD visiting counter PS-008 and office PS-004")
    february = [
        r
        for r in read(root / "population/registration/queue.csv")
        if r["ferry_id"] == "FR-02" and r["month"] == "2"
    ]

    def slots(plan, cancelled):
        rows = [r for r in february if r["scenario"] == plan]
        if len(rows) != 1 or any(
            rows[0][k] != v
            for k, v in dict(
                district_code=counter["district_code"],
                scheduled_visits="1",
                held_visits=str(1 - cancelled),
                cancelled_visits=str(cancelled),
            ).items()
        ):
            raise ValueError(f"Check February FR-02 visit in {plan}")
        return int(rows[0]["slots"])

    capacity = slots("quarterly", 0)
    if capacity != PRIOR + 1 or slots("quarterly_disrupted", 1) != 0:
        raise ValueError("Check February FR-02 allowance and cancellation")
    return capacity


def trace(branch, capacity):
    """Each row shows the position after a fictional step, in local recording order."""
    rows = []
    review = "none"
    listed = False
    released = rebooked = requests = 0
    decisions = {}
    reviewer = "CRPD reviewer"

    def record(day, step, summary, role="PS-004 booking clerk"):
        pending = PRIOR - rebooked
        accepted = sum(decisions.values())
        declined = len(decisions) - accepted
        spare = released - rebooked - accepted
        if (
            spare < 0
            or pending < 0
            or (released and (not listed or review != "approved"))
        ):
            raise ValueError(f"Invalid replacement capacity at {step}")
        # Hold public booking until all five earlier bookings have been addressed.
        if not released:
            booking = "closed"
        elif pending:
            booking = "priority"
        else:
            booking = "open" if spare else "full"
        rows.append(
            dict(
                trace=f"PYR-{branch}",
                branch=branch,
                sequence=len(rows) + 1,
                recorded=f"2026-02-{day}",
                role=role,
                step=step,
                summary=summary,
                site_id="PS-008",
                operator="CRPD",
                office="PS-004",
                original_date=ORIGINAL,
                original_status="cancelled",
                replacement_date=PROPOSAL if review != "none" else "",
                review=review,
                directory="replacement listed" if listed else "cancelled",
                booking=booking,
                capacity=capacity,
                released=released,
                pending_prior=pending,
                rebooked=rebooked,
                requests=requests,
                accepted=accepted,
                declined=declined,
                available=0 if pending else spare,
                follow_up=pending + declined if step == "follow_up" else 0,
            )
        )

    record(
        23,
        "cancelled",
        "In this exercise the 23 February civil visit is cancelled. Five earlier bookings need attention.",
    )
    review = "pending"
    record(
        24,
        "proposed",
        "Propose 2 March for Pyr. This fictional date makes no assumption about transport or staffing.",
        "PS-004 coordinator",
    )
    if branch == "refused":
        review = "refused"
        record(
            25,
            "refused",
            "Decline the proposal. Leave the cancellation in place.",
            reviewer,
        )
        record(
            25,
            "follow_up",
            "Assign all five bookings to staff for follow-up. No date is promised or message sent.",
        )
        return rows

    review = "approved"
    record(25, "approved", "Approve the date. Both calendars stay unchanged.", reviewer)
    listed = True
    record(
        25,
        "interrupted",
        "List 2 March beside the cancellation. Work stops before the booking calendar is updated.",
        "CRPD directory editor",
    )
    record(
        26,
        "resumed",
        "Check the existing listing and empty calendar. Resume at the missing booking step.",
    )
    released = capacity
    record(26, "released", f"Release {capacity} slots once for priority booking.")
    for rebooked in range(1, PRIOR + 1):
        record(
            26,
            "rebooked",
            f"Move booking {rebooked} of {PRIOR} to 2 March with consent assumed for this move.",
        )

    requests = 2
    record(27, "requested", "Two new requests arrive for the last slot.")
    for request in (1, 1, 2):
        if request in decisions:
            record(
                27,
                "replayed",
                "Replay the delayed receipt on retry. The first request keeps its single slot.",
            )
            continue
        decisions[request] = rows[-1]["available"] > 0
        if decisions[request]:
            record(
                27,
                "accepted",
                "Assign the last slot to the first request. Its receipt is delayed.",
            )
        else:
            record(27, "declined", "Decline the second request. All slots are taken.")
    record(
        27,
        "follow_up",
        "Assign the unbooked request to staff for follow-up. No message is sent or later visit assumed.",
    )
    return rows


def build(root, sites):
    capacity = allowance(root, sites)
    return trace("refused", capacity) + trace("resumed", capacity)
