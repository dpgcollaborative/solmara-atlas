"""Export the Explorer district with optional building profiles for Orchard Lane."""

import argparse
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from explorer.bake import district  # noqa: E402
from address_housing import VERSION as HOUSING_VERSION  # noqa: E402

FIELDS = "id roof form wall base finish detail kind height_m".split()


def enrich(data, db, digest, *, expected_version=HOUSING_VERSION):
    """Keep the original Atlas and address fields alongside the housing model."""
    ((version, parent, signature),) = db.execute(
        "select version,parent,sha256 from h.housing_edition"
    )
    if version != expected_version:
        raise ValueError(f"Expected housing edition {expected_version}, got {version}")
    if parent != data["addressVersion"] or signature != digest:
        raise ValueError("Housing parent must match the address edition and checksum")

    buildings = data["buildings"] + data["additionalBuildings"]
    keys = [b["id"] for b in buildings]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate district building ID")
    profiles = {}
    for row in db.execute(
        """
        select coalesce(nullif(s.source_id,''),s.id) as building, s.floors as storeys,
               s.geom=h.geom and s.place_id=h.place_id and s.floors=h.floors as aligned,
               h.id,h.roof,h.form,h.wall,h.base,h.finish,h.detail,h.kind,h.height_m
        from structures s join h.homes h on h.id=s.id
        where building in (select value from json_each(?))
        """,
        (json.dumps(keys),),
    ):
        key = row["building"]
        if key in profiles:
            raise ValueError(f"Duplicate housing profile for {key}")
        if not row["aligned"]:
            raise ValueError(f"Housing footprint, place or floor mismatch for {key}")
        profiles[key] = row

    for building in buildings:
        key = building["id"]
        if key not in profiles:
            raise ValueError(f"Missing housing profile for {key}")
        if profiles[key]["storeys"] != building["floors"]:
            raise ValueError(f"Housing floor mismatch for {key}")
    data["housingVersion"] = version
    for building in buildings:
        profile = profiles[building["id"]]
        building["housing"] = {field: profile[field] for field in FIELDS}


def with_housing(data, addresses, housing, *, expected_version):
    """Attach profiles to an existing, parent-checked district export in place."""
    # The address search tool discovers adjacent companions automatically.
    # Here only the explicitly supplied file should affect the snapshot.
    uri = addresses.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        ((version, parent),) = db.execute("select version,parent from edition")
        if (version, parent) != (data["addressVersion"], data["version"]):
            raise ValueError("Address edition does not match the district export")
        db.execute("attach database ? as h", (housing.resolve().as_uri() + "?mode=ro",))
        with addresses.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
        enrich(data, db, digest, expected_version=expected_version)
    return data


def bake(addresses, housing=None):
    data = district(addresses)
    if housing is None:
        return data
    return with_housing(data, addresses, housing, expected_version=HOUSING_VERSION)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addresses", type=Path, required=True)
    parser.add_argument("--housing", type=Path)
    args = parser.parse_args()
    print(
        "globalThis.marindiDistrict = "
        + json.dumps(
            bake(args.addresses, args.housing), separators=(",", ":"), allow_nan=False
        )
        + ";"
    )
