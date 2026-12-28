"""Replay Orvan's 90-night displacement exercise without changing residence."""

from collections import Counter

ORVAN = "ST-0904"
VESCA = "LC-030311-03"
HARBOUR = "ST-0271"
NIGHTS = 90


def validate(spec):
    seen = set()
    buildings = spec["buildings"]
    if Counter(buildings.values()) != {
        "repair": 2,
        "repair_recheck": 1,
        "cleared": 1,
        "closed": 3,
        "recheck": 1,
    }:
        raise ValueError("Check the eight assessments and three repair jobs")
    offers = spec["lease_offers"]
    if len(offers) != 6 or len(set(offers)) != 6:
        raise ValueError("Expected six distinct rental matches")
    for b in spec["batches"]:
        if (
            not b["id"]
            or b["id"] in seen
            or type(b["count"]) is not int
            or b["count"] != 1
        ):
            raise ValueError("Expected one household per distinct case")
        seen.add(b["id"])
        if "plot" in b:
            if b["home"] != VESCA or b["at"] != VESCA or "building" in b:
                raise ValueError("Keep the garden cases separate from evacuation")
            continue
        if b["home"] != ORVAN or b["at"] not in (VESCA, HARBOUR):
            raise ValueError("Unexpected home or reception site")
        if (
            b["building"] not in buildings
            or b["agreement"] not in {"signed", "witnessed", "disputed"}
            or type(b["host"]) is not bool
        ):
            raise ValueError("Check building, agreement and hosting")
    displaced = [b for b in spec["batches"] if "building" in b]
    plots = [b["plot"] for b in spec["batches"] if "plot" in b]
    if sorted(plots) != ["EX-B", "EX-C"] or Counter(
        (b["at"], b["host"]) for b in displaced
    ) != {(site, host): 3 for site in (VESCA, HARBOUR) for host in (True, False)}:
        raise ValueError("Check both growers and the hosting capacity at each site")
    if not set(offers) <= {b["id"] for b in displaced}:
        raise ValueError("Rental match outside the displaced group")


def clearances(buildings, repair, inspect):
    """First permitted return night, before checking each household's agreement."""
    first = {
        "cleared": 8,
        "repair": 46 if repair else 0,
        "repair_recheck": 61 if repair and inspect else 0,
        "recheck": 61 if inspect else 0,
        "closed": 0,
    }
    return {key: first[status] for key, status in buildings.items()}


def play(spec, code):
    if not isinstance(code, str) or len(code) != 5 or set(code) - {"0", "1"}:
        raise ValueError("Choose one action each round")
    validate(spec)
    harbour, growers, rooms, repair, inspect = (v == "1" for v in code)
    hall = HARBOUR if harbour else VESCA
    ready = clearances(spec["buildings"], repair, inspect)
    leases = set() if repair else set(spec["lease_offers"])
    repaired = (
        sum(s in ("repair", "repair_recheck") for s in spec["buildings"].values())
        if repair
        else 0
    )
    reserve = 0 if inspect else 3
    ledger = []
    totals = Counter(dict.fromkeys(spec["metrics"], 0))
    totals.update(
        repairs=repaired, leases=len(leases), xsl=12000 * repaired + 6000 * len(leases)
    )
    for b in spec["batches"]:
        row = dict(
            id=b["id"],
            host_nights=0,
            room_nights=0,
            return_night=0,
            home_nights=0,
            gap_nights=0,
            lease=0,
            reserve=0,
        )
        ledger.append(row)
        if "plot" in b:
            row.update(
                claim="referred" if growers else "waiting",
                follow_up="Check referral" if growers else "Hear grower",
            )
            totals["referrals"] += int(growers)
            continue

        # A hearing can confirm occupancy. It cannot clear a site for entry.
        claim = b["agreement"]
        if claim != "signed":
            claim = "confirmed" if not growers and claim == "witnessed" else "open"
        back = ready[b["building"]] if claim != "open" else 0
        row.update(
            claim=claim, return_night=back, home_nights=NIGHTS + 1 - back if back else 0
        )
        totals["open_claims"] += int(claim == "open")
        totals["returns"] += int(bool(back))

        # Nights 1–7 then 8–30. Hosts and other placements serve disjoint groups.
        if b["host"]:
            row["host_nights"] = 7 if rooms else 30
        elif b["at"] == hall:
            row["room_nights"] = 4 if harbour else 7
            if harbour:
                totals["harbour_hall"] += row["room_nights"]
        if rooms and not b["host"] and back != 8:
            row["room_nights"] += 23

        # Nights 31–90. Late rooms serve only cases without another arrangement.
        if b["id"] in leases:
            if back:
                raise ValueError("Check competing return and rental dates")
            row.update(lease=1, follow_up="Review lease")
            row["room_nights"] += 60
        elif back:
            row["follow_up"] = "Check return"
        elif reserve:
            reserve -= 1
            row.update(reserve=1, follow_up="Plan night 91")
            row["room_nights"] += 30
        else:
            row["follow_up"] = "Find a place"
            totals["no_place"] += 1
        row["gap_nights"] = (
            NIGHTS - row["host_nights"] - row["room_nights"] - row["home_nights"]
        )
        for key in ("host_nights", "room_nights", "home_nights", "gap_nights"):
            totals[key] += row[key]

    by_day_60 = sum(0 < r["return_night"] <= 60 for r in ledger)
    receipts = [
        "Three harbour households have the school hall for four nights. Three in Vesca still need places."
        if harbour
        else "Three Vesca households have the hall for a week. Three at the harbour still need places.",
        "Both growers received referrals, including the one missing from the plot list. Four tenancy claims remain open."
        if growers
        else "Witnesses confirmed three tenancy agreements. One claim remains open. Both growers await review.",
        "Five households used rooms through night 30. Six had no confirmed place after the host stays ended."
        if rooms
        else "Six households stayed with hosts through night 30. Five had no confirmed place for those 23 nights.",
        f"Three repairs finished. A and B passed on day 46. C still awaits clearance. {by_day_60} households are back."
        if repair
        else "Six households took leases through night 90. One is home. Five still have no confirmed place.",
    ]
    summary = (
        f"{totals['returns']} of 12 displaced households returned. "
        f"{totals['no_place']} lack a confirmed place on night 90. "
        f"{totals['open_claims']} tenancy {'claim remains' if totals['open_claims'] == 1 else 'claims remain'} open. Check temporary stays before night 91."
    )
    return dict(
        run=code, totals=dict(totals), ledger=ledger, receipts=receipts, summary=summary
    )
