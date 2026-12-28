"""Read the fixed geography and service inputs. Reconstruct the record on two dates."""

import csv
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import re

G2 = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
P2 = "802031103ce9076021d6f001d47a84f7b6b0c3a5d8877fcc7a9cc30d26746e88"
DAY = "2026-01-01"
FILES = (
    "reconciled.json",
    "Services.gpkg",
    "LICENSE",
    "Azgaar-MIT.txt",
    "population/registration/queue.csv",
    "directory/combined.csv",
    "directory/sites.csv",
    "directory/offerings.csv",
    "registers/health/facilities.csv",
    "registers/country/institutions.csv",
    "registers/country/timeline.csv",
    "registers/health/timeline.csv",
)


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def sealed(data):
    """Check release selectors, manifest seals and the particular P2 inputs."""
    root = data / "reconciled"
    for filename, required, folder in (
        (
            "atlas.json",
            {
                "current": "2026.8-G2",
                "root": "reference",
                "release": "reference/reference.json",
                "manifest_sha256": G2,
            },
            "reference",
        ),
        (
            "services.json",
            {
                "current": "2026.8-P2",
                "root": "reconciled",
                "release": "reconciled/reconciled.json",
                "manifest_sha256": P2,
                "geography": "2026.8-G2",
                "geography_manifest_sha256": G2,
                "as_of": DAY,
            },
            "reconciled",
        ),
    ):
        pointer = json.loads((data / filename).read_text(encoding="utf-8"))
        if any(pointer.get(k) != v for k, v in required.items()):
            raise ValueError(
                f"{filename} does not select the expected {required['current']} inputs"
            )
        if sha(data / folder / "SHA256SUMS") != required["manifest_sha256"]:
            raise ValueError(f"Unexpected {folder}/SHA256SUMS")
    entries = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    hashes = {
        name: digest for digest, name in (entry.split("  ", 1) for entry in entries)
    }
    for name in FILES:
        if sha(root / name) != hashes.get(name):
            raise ValueError(f"Changed P2 input {name}")
    return {name: hashes[name] for name in FILES}


def inputs(data):
    data = Path(data)
    sealed(data)
    root = data / "reconciled"
    sites = {s["site_id"]: s for s in read(root / "directory/combined.csv")}
    for row in read(root / "directory/sites.csv"):
        site = sites[row["site_id"]]
        if site["place_id"] != row["place_id"]:
            raise ValueError(f"Conflicting location for {row['site_id']}")
        site.update(row)
    anchors = {}
    for sector in ("country", "health"):
        for row in read(root / f"registers/{sector}/timeline.csv"):
            key = row["id"]
            if key in anchors:
                raise ValueError(f"Duplicate timeline key {key}")
            anchors[key] = dict(
                origin=f"registers/{sector}/timeline.csv",
                date=row["date"],
                phase=row["phase"],
                site_id=row["siteId"],
                event=row["event"],
            )
    return sites, anchors


def change(
    key,
    site,
    aspect,
    value,
    start,
    recorded,
    summary,
    *,
    end="",
    source="",
    basis="assumption",
    replaces="",
    unit="",
    kind="state",
):
    """An event happened once. A state persists until replaced, changed or expired."""
    return dict(
        key=key,
        site=site,
        aspect=aspect,
        value=str(value),
        start=start,
        recorded=recorded,
        summary=summary,
        end=end,
        source=source,
        basis=basis,
        replaces=replaces,
        unit=unit,
        kind=kind,
    )


def iso(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD, got {value}")
    return value


EXPORT_NAMES = {"site": "site_id", "start": "effective", "end": "until"}


def export(row):
    return {EXPORT_NAMES.get(k, k): v for k, v in row.items()}


def restore(row):
    names = {v: k for k, v in EXPORT_NAMES.items()}
    return {names.get(k, k): v for k, v in row.items()}


def ledger(rows, on, known):
    """Changes that took effect by on, using only records available by known."""
    iso(on)
    iso(known)
    eligible = [r for r in rows if r["start"] <= on and r["recorded"] <= known]
    removed = {r["replaces"] for r in eligible}
    return sorted(
        (r for r in eligible if r["key"] not in removed),
        key=lambda r: (r["start"], r["recorded"], r["key"]),
    )


def visible(rows, on, known):
    """Latest states and same-day events. Expiry never restores an older state."""
    latest = {}
    for r in ledger(rows, on, known):
        if r["kind"] == "state":
            latest[(r["site"], r["aspect"])] = r
        elif r["start"] == on:
            latest[(r["key"],)] = r
    return [r for r in latest.values() if not r["end"] or on < r["end"]]


INTERVAL_FIELDS = ("calendar_days", "limit", "reviewed_by")


def intervals(rows, on, known):
    """Partition the recorded states. Never imply operating hours or confirmed attendance."""
    changes = ledger(rows, on, known)
    edge = (date.fromisoformat(on) + timedelta(days=1)).isoformat()
    following = {}
    result = []
    for r in reversed(changes):
        if r["kind"] != "state":
            continue
        pair = r["site"], r["aspect"]
        end = following.get(pair, edge)
        limit = "next_record" if pair in following else "cutoff"
        if r["end"] and r["end"] <= end:
            end, limit = r["end"], "expiry"
        days = (date.fromisoformat(end) - date.fromisoformat(r["start"])).days
        result.append(
            dict(r, end=end, calendar_days=days, limit=limit, reviewed_by=known)
        )
        following[pair] = r["start"]
    return result[::-1]


def validate(rows, sites, anchors):
    seen = {}
    starts = set()
    corrected = set()
    for r in sorted(rows, key=lambda x: (x["recorded"], x["key"])):
        key, site, source = r["key"], r["site"], r["source"]
        if not key or key in seen or not r["summary"].strip() or not r["value"].strip():
            raise ValueError(f"Missing content or duplicate key at {key}")
        if (site and site not in sites) or (
            not site and (not source or r["kind"] != "event")
        ):
            raise ValueError(f"Invalid site for {key}")
        if r["kind"] not in ("event", "state") or not re.fullmatch(
            "[a-z][a-z0-9_]*", r["aspect"]
        ):
            raise ValueError(f"Invalid kind or aspect at {key}")
        start = iso(r["start"])
        iso(r["recorded"])
        if r["end"] and (r["kind"] == "event" or iso(r["end"]) <= start):
            raise ValueError(f"Invalid expiry at {key}")
        year = sites.get(site, {}).get("opening_year")
        if year and start[:4] < year:
            raise ValueError(f"{key} predates opening of {site}")
        if source and source not in anchors:
            raise ValueError(f"Unknown source at {key}")
        if r["basis"] == "source":
            anchor = anchors.get(source)
            if not anchor or anchor["date"] != start or anchor["site_id"] != site:
                raise ValueError(f"Source mismatch at {key}")
        elif r["basis"] == "snapshot":
            if (
                start != DAY
                or r["recorded"] != DAY
                or not site
                or source
                or sites[site].get(r["aspect"]) != r["value"]
            ):
                raise ValueError(f"Unexpected snapshot at {key}")
        elif r["basis"] != "assumption":
            raise ValueError(f"Invalid basis at {key}")
        identity = (site, r["aspect"], start)
        target = r["replaces"]
        if target:
            prior = seen.get(target)
            if (
                not prior
                or target in corrected
                or prior["recorded"] >= r["recorded"]
                or any(
                    prior.get(k) != r.get(k)
                    for k in ("site", "aspect", "start", "kind", "case", "unit")
                )
            ):
                raise ValueError(f"Invalid correction at {key}")
            corrected.add(target)
        elif r["kind"] == "state" and identity in starts:
            raise ValueError(f"Conflicting states at {key}")
        if r["kind"] == "state":
            starts.add(identity)
        seen[key] = r
