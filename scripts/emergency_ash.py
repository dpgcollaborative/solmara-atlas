"""Replay a fictional supply point and two queues on the Pyr ferry route."""

from collections import Counter

HARBOUR = "ST-0271"
PYR = "ST-0739"


def validate(batches):
    seen = set()
    for batch in batches:
        if not batch["id"] or batch["id"] in seen:
            raise ValueError("Check for missing or duplicate group IDs")
        seen.add(batch["id"])
        if {batch["home"], batch["at"]} != {HARBOUR, PYR}:
            raise ValueError("A return must cross the Pyr channel")
        if any(type(batch[k]) is not bool for k in ("paired", "listed")):
            raise ValueError("Check travel party and booking status")
        count, repeated, beds = batch["count"], batch["repeat"], batch["beds"]
        if any(type(n) is not int or n < 0 for n in (count, repeated, beds)):
            raise ValueError("Use whole numbers for people, bookings and beds")
        if not count or repeated > count or (repeated and not batch["listed"]):
            raise ValueError("Each repeated row needs an original booking")
        if beds > count or (beds and batch["at"] != HARBOUR):
            raise ValueError("The host contract covers people at Carrowen")
        if batch["paired"] and (count % 2 or beds % 2):
            raise ValueError("Keep assisted pairs together")


def sail(batches, ledger, trip, seats, pairs, holds, include_unlisted):
    """Keep seat and assistance limits independent on each leg."""
    for stop in (HARBOUR, PYR):
        free = seats - holds[stop]
        transfers = pairs
        if free < 0:
            raise ValueError("Repeated reservations exceed seats")
        for batch, row in zip(batches, ledger, strict=True):
            if batch["at"] != stop or not (include_unlisted or batch["listed"]):
                continue
            take = min(row["waiting"], free)
            if batch["paired"]:
                take = 2 * min(take // 2, transfers)
                transfers -= take // 2
            row[trip] = take
            row["waiting"] -= take
            free -= take


def play(spec, code):
    if len(code) != 5 or set(code) - {"0", "1"}:
        raise ValueError("Choose one option per round")
    beds, visits, gear, longer_transfers, extra_trip = (c == "1" for c in code)
    batches = spec["batches"]
    validate(batches)

    # One issue each day. A late cargo cannot restore a missed distribution.
    opening = 2 if beds else 4
    cargo = 3 if gear else 5
    deliveries = {1: opening, 4: cargo, 9: 0 if extra_trip else 4}
    balance = covered = 0
    for day in range(1, 11):
        balance += deliveries.get(day, 0)
        if balance:
            balance -= 1
            covered += 1

    ledger = []
    repeats = Counter()
    for batch in batches:
        n = batch["count"]
        repeats[batch["at"]] += batch["repeat"]
        ledger.append(
            dict(
                id=batch["id"],
                bookings=n + batch["repeat"] if batch["listed"] else 0,
                pairs=n // 2 if batch["paired"] else 0,
                lodged=batch["beds"] if beds else 0,
                first=0,
                second=0,
                waiting=n,
            )
        )

    holds = repeats if visits else Counter()
    extra_pairs = 4 if gear else 0
    seats, pairs = (24, 6) if longer_transfers else (32, 2)
    sail(batches, ledger, "first", seats, pairs + extra_pairs, holds, visits)
    if extra_trip:
        # All return records have now had a private review.
        sail(batches, ledger, "second", 12, 2 + extra_pairs, Counter(), True)

    def total(column):
        return sum(row[column] for row in ledger)

    waiting = Counter()
    unlisted = unlisted_first = pairs_waiting = 0
    for batch, row in zip(batches, ledger, strict=True):
        waiting[batch["at"]] += row["waiting"]
        if batch["paired"]:
            pairs_waiting += row["waiting"] // 2
        if not batch["listed"]:
            unlisted += batch["count"]
            unlisted_first += row["first"]
    totals = dict(
        waiting=total("waiting"),
        stock_days=covered,
        pairs_waiting=pairs_waiting,
        waiting_harbour=waiting[HARBOUR],
        waiting_pyr=waiting[PYR],
        lodged=total("lodged"),
        gap_days=10 - covered,
        reserve_days=balance,
        first=total("first"),
        second=total("second"),
        unlisted_first=unlisted_first,
        held=holds.total(),
        bookings=total("bookings"),
        repeats=repeats.total(),
        unlisted=unlisted,
        travellers=sum(b["count"] for b in batches),
    )
    receipts = [
        f"{total('lodged')} first-night beds confirmed. Pyr starts with {opening} days of packs.",
        (
            f"Teams found {unlisted} unlisted travellers. Repeated reservations still hold seats."
            if visits
            else f"Clerks released {repeats.total()} repeat holds. Host visits are pending."
        ),
        f"Carriers confirm {cargo} days of packs for day 4. No passengers crossed.",
        f"{total('first')} people crossed on day 6, including {unlisted_first} originally missing from the list.",
    ]
    summary = (
        f"{waiting[HARBOUR]} still wait at Carrowen and {waiting[PYR]} on Pyr. "
        f"{pairs_waiting} pairs still need assistance. "
        f"The relief point issued packs on {covered} of 10 days."
    )
    return dict(
        run=code, totals=totals, ledger=ledger, receipts=receipts, summary=summary
    )
