"""Marindi drought. Water service and seasonal seed collection are independent."""

CASARO = "LC-020207-01"
GALEL = "LC-020207-02"
ODRENA = "ST-0692"
TENANTS = {"verified", "pending"}
EXTRA_DAYS = {CASARO: (5, 0, 0), GALEL: (0, 4, 3), ODRENA: (0, 5, 0)}


def validate(spec):
    schedule = spec["schedule"]
    if set(schedule) != {CASARO, GALEL, ODRENA}:
        raise ValueError("Check drought stops")
    for stop, item in schedule.items():
        days, deadline = item["days"], item["deadline"]
        if (
            len(days) != 3
            or any(
                type(d) is not int or not 0 <= d <= 7 - extra
                for d, extra in zip(days, EXTRA_DAYS[stop], strict=True)
            )
            or type(deadline) is not int
            or not 16 <= deadline <= 22
        ):
            raise ValueError("Check weekly service days and collection deadline")
    seen = set()
    corrections = False
    for b in spec["batches"]:
        if (
            not b["id"]
            or b["id"] in seen
            or b["at"] not in schedule
            or b["home"] != b["at"]
            or type(b["count"]) is not int
            or b["count"] < 1
            or b["case"] not in {"water", "listed", *TENANTS}
            or (b["case"] in TENANTS and b["home"] == ODRENA)
        ):
            raise ValueError("Check drought batch")
        seen.add(b["id"])
        if b["case"] in TENANTS:
            corrections = True
        if b["case"] == "listed" and corrections:
            raise ValueError("Check voucher queue, original list precedes corrections")


def decision(batch, review_site):
    # A conditional result in the second return is invisible until the hearing.
    if batch["case"] == "water":
        return "Water only"
    if batch["case"] == "listed":
        return "Approved"
    if batch["home"] != review_site:
        return "Awaiting review"
    return "Evidence due" if batch["case"] == "pending" else "Approved"


def play(spec, code):
    validate(spec)
    if not isinstance(code, str) or len(code) != 5 or set(code) - {"0", "1"}:
        raise ValueError("Choose one option per round")
    seed, odrena, galel, mobile, rerun = (bit == "1" for bit in code)
    schedule = spec["schedule"]
    repair = ODRENA if odrena else GALEL
    weeks = {site: row["days"].copy() for site, row in schedule.items()}
    visits = (None if seed else CASARO, repair, None if rerun else GALEL)
    for week, site in enumerate(visits):
        if site:
            weeks[site][week] += EXTRA_DAYS[site][week]

    review = GALEL if galel else CASARO
    first_day = 19 if mobile else 17
    stock = remaining = 46 if seed else 36
    capacity = 12 if rerun else 0
    households = service_days = approved = open_tenants = tenant_timely = 0
    first = retry = corrected = evidence = 0
    ledger = []
    for b in spec["batches"]:
        n, stop = b["count"], b["at"]
        households += n
        days = sum(weeks[stop])
        service_days += days * n
        status = decision(b, review)
        tenant = b["case"] in TENANTS
        if status == "Approved":
            approved += n
            corrected += n if tenant else 0
        elif tenant:
            open_tenants += n
            evidence += n if status == "Evidence due" else 0

        # Each issued voucher locks one pack until collection or expiry.
        issued = min(n, remaining) if status == "Approved" else 0
        remaining -= issued
        deadline = schedule[stop]["deadline"]
        reachable = (stop == GALEL) == mobile
        collected = issued if reachable and first_day <= deadline else 0
        delivered = min(issued - collected, capacity) if deadline >= 20 else 0
        capacity -= delivered
        first += collected
        retry += delivered
        if tenant:
            tenant_timely += collected + delivered
        ledger.append(
            dict(
                id=b["id"],
                status=status,
                days=days,
                issued=issued,
                first=collected,
                retry=delivered,
                expired=issued - collected - delivered,
            )
        )
    totals = dict(
        service_days=service_days,
        timely=first + retry,
        households=households,
        gap_days=households * 21 - service_days,
        stock=stock,
        approved=approved,
        open_tenants=open_tenants,
        unfunded=approved - (stock - remaining),
        issued=stock - remaining,
        unused=remaining,
        expired=stock - remaining - first - retry,
        tenant_timely=tenant_timely,
    )
    receipts = [
        f"Casaro had {weeks[CASARO][0]} service days in week one. The store reserved {stock} packs.",
        f"The repair brings {spec['baseline'][repair]['name']} to {weeks[repair][1]} days in week two.",
        f"The panel approved {corrected} tenants. {evidence} need more evidence. "
        f"{open_tenants - evidence} await review.",
        f"Of {stock - remaining} vouchers issued, {first} were redeemed at first pickup.",
    ]
    last_trip = (
        f"The driver delivered {retry} packs on 20 November."
        if rerun
        else "The refill kept Galel open for three more days."
    )
    summary = (
        f"{last_trip} "
        f"{open_tenants} tenant cases remain open. "
        "Check household collection and planting separately."
    )
    return dict(
        run=code, totals=totals, ledger=ledger, receipts=receipts, summary=summary
    )
