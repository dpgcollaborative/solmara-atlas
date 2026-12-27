"""Join P2 place totals, I1 activity scenarios and nearby mapped field outlines."""

from collections import Counter, defaultdict
import csv
from decimal import Decimal
import hashlib
import json


P2 = "802031103ce9076021d6f001d47a84f7b6b0c3a5d8877fcc7a9cc30d26746e88"
I1 = "dccf89ca77fbfb6b5cf6c101627fec0b6c50c1718ac4988b7ab954a82c6a9c0c"
COLUMNS = (
    "place_id",
    "name",
    "place_type",
    "zone",
    "commune_code",
    "commune_name",
    "district_code",
    "district_name",
    "residents",
    "households",
)


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified(data, release, expected, names, hashes):
    root = data / release
    manifest = root / "SHA256SUMS"
    if digest(manifest) != expected:
        raise ValueError(f"Unexpected agriculture input edition: {release}")
    hashes[f"{release}/SHA256SUMS"] = expected
    entries = set(manifest.read_text(encoding="utf-8").splitlines())
    for name in names:
        actual = digest(root / name)
        if f"{actual}  {name}" not in entries:
            raise ValueError(f"Changed agriculture input: {release}/{name}")
        hashes[f"{release}/{name}"] = actual


def contexts(data, hashes):
    verified(data, "reconciled", P2, ["population/places.csv"], hashes)
    verified(
        data,
        "infrastructure",
        I1,
        ["economy/places.csv", "economy/activities.csv"],
        hashes,
    )
    economy = data / "infrastructure/economy"
    places = {
        row["place_id"]: {k: row[k] for k in COLUMNS}
        for row in rows(data / "reconciled/population/places.csv")
    }
    activities = defaultdict(list)
    evidence = Counter()
    for row in rows(economy / "activities.csv"):
        key = row["place_id"]
        if key not in places:
            raise ValueError(f"Unknown I1 activity place: {key}")
        activities[key].append(row)
        evidence[row["evidence"]] += 1
    for row in rows(economy / "places.csv"):
        key = row["place_id"]
        place = places.get(key)
        if not place or any(row[k] != place[k] for k in COLUMNS if k in row):
            raise ValueError(f"P2 and I1 place mismatch: {key}")
        items = activities.pop(key, [])
        if not items or any(a["profile"] != row["profile"] for a in items):
            raise ValueError(f"Inconsistent I1 activity profile: {key}")
        place.update(
            i1_profile=row["profile"],
            i1_activities="|".join(f"{a['evidence']}:{a['activity']}" for a in items),
            zone_livelihoods=row["zone_text"],
        )
    if activities or any("i1_profile" not in p for p in places.values()):
        raise ValueError("Incomplete I1 place coverage")
    return places, evidence


def attach_fields(places, fields):
    """Count each complete outline once by its contextual place, even across a boundary."""
    seen = set()
    areas = defaultdict(Decimal)
    counts, candidates = Counter(), Counter()
    for row in fields:
        field = row["field_id"]
        key = row["place_id"]
        if not field or field in seen:
            raise ValueError(f"Missing or duplicate field: {field}")
        seen.add(field)
        place = places.get(key)
        if (
            not place
            or place["name"] != row["place_name"]
            or any(
                row[k] != place[k] for k in ("zone", "district_code", "commune_code")
            )
        ):
            raise ValueError(f"Field context mismatch: {field}")
        area = Decimal(row["area_ha"])
        if not area.is_finite() or area <= 0:
            raise ValueError(f"Invalid field extent: {field}")
        if row["candidate"] != ("0" if row["flags"] else "1"):
            raise ValueError(f"Field review mismatch: {field}")
        counts[key] += 1
        areas[key] += area
        candidates[key] += int(row["candidate"])
    for key, place in places.items():
        place.update(
            fields=counts[key],
            area_ha=f"{areas[key]:.8f}",
            candidates=candidates[key],
            coverage="mapped-context" if counts[key] else "no-mapped-field",
        )


def build(data, folder):
    """Write coverage after the land stage. Refuse to replace an earlier audit."""
    path = folder / "land/fields.csv"
    hashes = {"land/fields.csv": digest(path)}
    places, evidence = contexts(data, hashes)
    attach_fields(places, rows(path))
    records = list(places.values())
    mapped = sum(bool(p["fields"]) for p in records)
    summary = dict(
        population="2026.8-P2",
        as_of="2026-01-01",
        economy="2026.8-I1",
        places=len(records),
        residents=sum(int(p["residents"]) for p in records),
        households=sum(int(p["households"]) for p in records),
        i1_evidence=evidence,
        mapped_places=mapped,
        unmapped_places=len(records) - mapped,
        fields=sum(p["fields"] for p in records),
        area_ha=float(sum(Decimal(p["area_ha"]) for p in records)),
        candidates=sum(p["candidates"] for p in records),
        scope="Whole outlines grouped by nearby place in the largest commune share. "
        "Unmapped places may have farms. I1 activities describe examples and scenarios. "
        "No count of farmers, holdings, crops or animals is inferred.",
        sha256=hashes,
    )
    out = folder / "coverage"
    out.mkdir()
    with (out / "places.csv").open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary
