"""Today's P2 health register grouped by opening year, on fixed G2 boundaries."""

from collections import Counter, defaultdict
from contextlib import closing
from io import BytesIO
import sqlite3
import struct

from infrastructure_history_model import DAY, read, sha

ADDRESSES = "addresses/addresses.gpkg"

TYPES = {
    "hospitals": "hospitals",
    "healthCentres": "centres",
    "nursingStations": "stations",
}


def inventory(root, sites):
    """Count surviving entries. There is no inferred date for a past closure."""
    facilities = []
    for source in read(root / "registers/health/facilities.csv"):
        key = source["id"]
        s = sites[key]
        if (
            s["opening_year"] != source["openingYear"]
            or s["place_id"] != source["settlementId"]
            or s["district_code"] != source["districtCode"]
            or s["kind"] != source["level"]
        ):
            raise ValueError(f"Opening year or site mismatch for {key}")
        entrance = s["position"] == "entrance"
        facilities.append(
            dict(
                site_id=key,
                name=s["name"],
                place_id=s["place_id"],
                district_code=s["district_code"],
                category=TYPES[s["service"]],
                opening_year=s["opening_year"],
                location_as_of=DAY,
                position="entrance" if entrance else "register point",
                longitude=s["door_lon"] if entrance else s["longitude"],
                latitude=s["door_lat"] if entrance else s["latitude"],
            )
        )
    facilities.sort(key=lambda s: (s["opening_year"], s["site_id"]))
    if len({s["site_id"] for s in facilities}) != 261 or len(facilities) != 261:
        raise ValueError("Expected 261 distinct permanent health sites")
    years = []
    totals = Counter()
    for year in range(int(facilities[0]["opening_year"]), 2026):
        opened = [s for s in facilities if int(s["opening_year"]) == year]
        totals.update(s["category"] for s in opened)
        years.append(
            dict(
                year=year,
                opened=len(opened),
                opened_by_year_end=sum(totals.values()),
                **{k: totals[k] for k in TYPES.values()},
            )
        )
    if totals != {"hospitals": 14, "centres": 102, "stations": 145}:
        raise ValueError("Historical cohorts do not reconcile with the P2 directory")
    return facilities, years


def premises(reference, sites):
    """Keep the age of an institution separate from that of today's building."""
    gpkg = reference / ADDRESSES
    header = (reference / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    if f"{sha(gpkg)}  {ADDRESSES}" not in header:
        raise ValueError(f"Changed G2 input {ADDRESSES}")
    query = """SELECT d.site_id, d.id, d.access_point, d.source_id, d.building_id, b.built_year
               FROM doors d JOIN structures b ON b.id=d.building_id
               WHERE d.site_id IS NOT NULL AND d.site_id != ''
               ORDER BY d.site_id, d.id"""
    results = []
    with closing(
        sqlite3.connect(gpkg.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        for key, door, role, address, building, year in db.execute(query):
            s = sites[key]
            primary = (
                role in ("main", "atm")
                and door == s["door_id"]
                and address == s["address_id"]
            )
            shelter = role == "shelter" and address == s["shelter_address_id"]
            if not (primary or shelter) or building != s["host_building_id"]:
                raise ValueError(f"Entrance mismatch for {key} at {door}")
            results.append(
                dict(
                    site_id=key,
                    name=s["name"],
                    location_as_of=DAY,
                    entrance=role,
                    door_id=door,
                    address_id=address,
                    host_building_id=building,
                    built_year=year,
                    opening_year=s.get("opening_year", ""),
                )
            )
    if len(results) != 71 or len({r["site_id"] for r in results}) != 70:
        raise ValueError("Check the 70 named sites and separate shelter door")
    return results


def buildings(doors, sites):
    """One current host building, even if a school or market has two doors."""
    hosts = defaultdict(list)
    for door in doors:
        hosts[door["host_building_id"]].append(door)
    result = []
    for key, entries in hosts.items():
        ids = sorted({d["site_id"] for d in entries})
        primary = [d for d in entries if d["entrance"] == "main"]
        if len(primary) != 1 or len({d["built_year"] for d in entries}) != 1:
            raise ValueError(f"Check the marker and construction year for {key}")
        main = primary[0]
        s = sites[main["site_id"]]
        opening = main["opening_year"]
        year = main["built_year"]
        category = (
            "other" if not opening else "predates" if int(opening) < year else "linked"
        )
        result.append(
            dict(
                host_building_id=key,
                name=s["name"],
                site_ids="|".join(ids),
                built_year=year,
                opening_year=opening,
                category=category,
                site_count=len(ids),
                entrances=len(entries),
                district_code=s["district_code"],
                place_id=s["place_id"],
                location_as_of=DAY,
                marker_door_id=main["door_id"],
                longitude=s.get("door_lon") or s["longitude"],
                latitude=s.get("door_lat") or s["latitude"],
            )
        )
    return sorted(result, key=lambda r: (r["built_year"], r["host_building_id"]))


def xy(lon, lat):
    # Local equidistant cylindrical projection centred near 10.4 degrees south.
    return round((lon - 78.97) * 780, 2), round((-9.82 - lat) * 793, 2)


def point(s):
    if s.get("door_lon") and s["position"] == "entrance":
        return xy(float(s["door_lon"]), float(s["door_lat"]))
    return xy(float(s["longitude"]), float(s["latitude"]))


def _shape(blob):
    """Only the sealed Services.gpkg layer, 2D little-endian multipolygons with XY envelope."""
    stream = BytesIO(blob)
    if stream.read(8) != struct.pack("<2sBBI", b"GP", 0, 3, 4326):
        raise ValueError("Unexpected district CRS or envelope")
    stream.read(32)

    def count():
        return struct.unpack("<I", stream.read(4))[0]

    def parts(geometry):
        if stream.read(5) != struct.pack("<BI", 1, geometry):
            raise ValueError("Unexpected district geometry")
        return range(count())

    lines = []
    for _ in parts(6):
        for _ in parts(3):
            ring = [xy(*struct.unpack("<dd", stream.read(16))) for _ in range(count())]
            lines.append("M" + " ".join(f"{x},{y}" for x, y in ring) + "Z")
    if stream.read():
        raise ValueError("Unexpected trailing district geometry")
    return "".join(lines)


def districts(root):
    uri = (root / "Services.gpkg").resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        records = db.execute(
            "SELECT district_code, name, geom FROM districts ORDER BY district_code"
        )
        return [
            dict(code=code, name=name, path=_shape(blob))
            for code, name, blob in records
        ]
