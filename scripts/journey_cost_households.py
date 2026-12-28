"""January 2026 story households for comparing journey costs in whole XSL."""

import csv
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

# Keep the two Tellen budgets separate without publishing member details.
NAMES = {
    "HH-0000001": "Corgan",
    "HH-0000002": "Salvane",
    "HH-0000003": "Tellen (Pyr)",
    "HH-0000004": "Santos",
    "HH-0000005": "Rask",
    "HH-0000006": "Tellen (Navaro)",
    "HH-0000007": "Peravel",
    "HH-0000008": "Aldaven",
    "HH-0000009": "Venn",
}
EXPENSES = (
    "food",
    "rent",
    "utilities",
    "transport",
    "school",
    "health",
    "other",
    "loanPayments",
    "sent",
)


def _read(path, key):
    rows = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if not row[key] or row[key] in rows:
                raise ValueError(f"blank or duplicate {key} in {path.name}")
            rows[row[key]] = row
    return rows


def _homes(reference):
    # The old regional stops still contain five superseded household locations.
    addresses = (reference / "addresses/addresses.gpkg").as_uri() + "?mode=ro"
    national = (reference / "solmara.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(addresses, uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS national", (national,))
        rows = db.execute("""
            SELECT o.household_id, d.place_id, d.id
            FROM occupancy o
            JOIN address_units u ON u.id = o.unit_id
            JOIN doors d ON d.id = u.door_id
            JOIN national.household_links h ON h.id = o.household_id
                AND h.place_id = d.place_id AND h.address_id = d.source_id
            JOIN edition e ON e.version = '2026.8-A4' AND e.effective_on = '2026-01-01'
            JOIN national.model_releases r ON r.id = e.parent
                AND r.id = '2026.8-G2' AND r.valid_on = e.effective_on
            WHERE o.source = 'story'
                AND (o.valid_from IS NULL OR o.valid_from <= e.effective_on)
                AND (o.valid_to IS NULL OR o.valid_to > e.effective_on)
        """).fetchall()
    homes = {hh: (place, door) for hh, place, door in rows}
    if len(rows) != len(homes) or homes.keys() != NAMES.keys():
        raise ValueError("expected one G2 home and matching A4 entrance per story")
    return homes


def _amount(text):
    if not text or not text.isascii() or not text.isdecimal():
        raise ValueError("expected whole non-negative stelo")
    return int(text)


def households(root: Path) -> list[dict]:
    """Read the atlas repository. Opening cash is separate from total opening funds.

    Transport is already part of spending. Own food never enters the money balance.
    """
    data = root.resolve() / "data"
    country = data / "country"
    families = _read(country / "households.csv", "id")
    resources = _read(country / "resources.csv", "householdId")
    budgets = _read(country / "budgets.csv", "householdId")
    earnings = defaultdict(int)
    for job in _read(country / "livelihoods.csv", "id").values():
        earnings[job["householdId"]] += _amount(job["receipts"]) - _amount(
            job["workCosts"]
        )
    for table in families, resources, budgets, earnings:
        if table.keys() != NAMES.keys():
            raise ValueError("expected all nine January story households")

    homes = _homes(data / "reference")
    result = []
    for hh, name in NAMES.items():
        place, door = homes[hh]
        if families[hh]["settlementId"] != place:
            raise ValueError(f"home settlement differs for {hh}")
        b, r = budgets[hh], resources[hh]
        opening = _amount(b["openingFunds"])
        cash = _amount(r["cash"]) if r["cash"] != "" else None
        accounts = _amount(r["bankFunds"]) + _amount(r["walletFunds"])
        if accounts > opening or (cash is not None and accounts + cash != opening):
            raise ValueError(f"opening funds disagree for {hh}")
        income = earnings[hh] + _amount(b["received"])
        spending = sum(_amount(b[key]) for key in EXPENSES)
        end = _amount(b["closingFunds"])
        if opening + income - spending != end:
            raise ValueError(f"closing funds disagree for {hh}")
        result.append(
            dict(
                id=hh,
                name=name,
                place=place,
                door=door,
                opening=opening,
                cash=cash,
                income=income,
                spending=spending,
                end=end,
                transport=_amount(b["transport"]),
            )
        )
    return result
