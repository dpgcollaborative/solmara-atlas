"""Named G2 services with the exact A4 entrances to use for M2 journeys."""

from contextlib import closing
from pathlib import Path
import sqlite3


# G2 lists no structured cash-out flag. Only these two ATMs, two agents and
# one bank explicitly offer withdrawals. A pension deposit alone is insufficient.
_QUERY = """
WITH offers AS (
    SELECT id AS site_id, settlementId AS place_id, name, kind, services, access, operator,
           CASE WHEN shelter=1 THEN 'shelter'
                WHEN kind='health-centre' THEN 'health'
                WHEN kind='market' THEN 'market'
                WHEN id IN ('AT-001','AT-002','MM-001','MM-002','BK-006') THEN 'payment'
           END AS category
    FROM services
)
SELECT s.category || ':' || s.site_id AS id, s.*,
       a.id AS address_id, a.access_point, d.id AS door_id, d.label, b.id AS building_id
FROM offers s
LEFT JOIN addresses a ON a.site_id=s.site_id AND a.place_id=s.place_id
    AND a.access_point=CASE WHEN s.category='shelter' THEN 'shelter'
                            WHEN s.site_id='AT-002' THEN 'atm'
                            ELSE 'main' END
LEFT JOIN a4.doors d ON d.source_id=a.id AND d.place_id=s.place_id
    AND d.site_id=s.site_id AND d.access_point=a.access_point
LEFT JOIN a4.structures b ON b.id=d.building_id AND b.place_id=s.place_id
    AND b.source_id=a.building_id
WHERE s.category IS NOT NULL
ORDER BY id
"""

_NOTES = {
    "health-centre": "Health centre for outpatient care.",
    "market": "Produce stalls and wholesale auctions.",
    "atm": "ATM withdrawal with a compatible card and cash available.",
    "bank-branch": "Account withdrawals. You can collect a pension without an account.",
    "agent-shop": "Mobile money withdrawal subject to signal and available cash.",
    "shelter": "Separate hall entrance for families during cyclone alerts.",
}


def _validate(rows):
    seen = set()
    for row in rows:
        key = row["id"]
        if key in seen or not all(
            row[k] for k in ("address_id", "door_id", "building_id")
        ):
            raise ValueError(f"Missing or ambiguous service entrance for {key}")
        if (
            row["category"] == "payment"
            and "withdrawals" not in (row["services"] or "").lower()
        ):
            raise ValueError(f"Cash withdrawal service not documented for {key}")
        seen.add(key)


def sites(reference: Path) -> list[dict]:
    """Read the sealed reference. G2 gives access notes but no exact hours."""
    reference = reference.resolve()
    national = (reference / "solmara.gpkg").as_uri() + "?mode=ro"
    addresses = (reference / "addresses/addresses.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(national, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("ATTACH DATABASE ? AS a4", (addresses,))
        if not db.execute("""
            SELECT 1 FROM a4.edition e JOIN model_releases m ON m.id=e.parent
            WHERE e.version='2026.8-A4' AND m.id='2026.8-G2'
        """).fetchone():
            raise ValueError("Expected G2 with its A4 address register")
        rows = [dict(r) for r in db.execute(_QUERY)]
    _validate(rows)
    for row in rows:
        note = _NOTES["shelter" if row["category"] == "shelter" else row["kind"]]
        row.update(source="authored", note=note, days="", opens="", closes="")
    return rows
