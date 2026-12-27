"""Supplement a staged C2 climate archive with S1 terrace dimensions."""

from contextlib import closing
from pathlib import Path
import sqlite3

import field_climate
from climate_model import csv_rows, read_json, write_json, write_rows
from hillside import FIELD, VERSION
import national_catalog as nc

TABLE = "terrain_review.csv"
INPUT = "terraces/terraces.csv"


def _review(folder, rows):
    profile = read_json(folder / "terraces/terraces.json")
    sites, split = profile["sites"], profile["split"]
    original = read_json(FIELD / "terraces/terraces.json")["sites"]
    pads = csv_rows(folder / INPUT)
    if (
        profile.get("revision") != VERSION
        or len(pads) != len(sites)
        or len(sites) != 26
        or len(split) != 13
        or sites.keys() != original.keys()
        or split.keys() != {k for k, s in original.items() if s["max_wall_m"] > 3}
        or {r["building_id"] for r in pads} != sites.keys()
        or {r["building_id"] for r in rows} != sites.keys()
    ):
        raise ValueError("Incomplete S1 terrace inventory")
    for pad in pads:
        site = sites[pad["building_id"]]
        if pad != {k: str(v) for k, v in site.items()}:
            raise ValueError(f"Inconsistent terrace data for {pad['building_id']}")
    for row in rows:
        key = row["building_id"]
        site = sites[key]
        if any(str(site[k]) != v for k, v in row.items() if k != "disposition"):
            raise ValueError(f"Changed C2 terrace data for {key}")
        design = split.get(key, {})
        row.update(
            site_revision=VERSION,
            platforms=2 if design else 1,
            rear_m=design.get("rear_m"),
            internal_risers=design.get("internal_risers", 0),
            max_wall_m=site["max_wall_m"],
        )


def build(folder: Path):
    """Update only a separate copy of the sealed climate companion."""
    folder = folder.resolve()
    out = folder / "climate"
    if out.resolve() != out or out.is_relative_to(FIELD.resolve()):
        raise ValueError("Expected a staged copy of the climate archive")
    for name in (TABLE, "climate.gpkg", "summary.json", "catalog.json", "SHA256SUMS"):
        path = out / name
        if path.is_symlink() or path.stat().st_nlink != 1:
            raise ValueError(f"Expected a separate staged file for {name}")
    if nc.sha(out / "SHA256SUMS") != nc.sha(FIELD / "climate/SHA256SUMS"):
        raise ValueError("Expected the original C2 climate manifest")
    files = nc.check_files(out)
    catalog = read_json(out / "catalog.json")
    summary = read_json(out / "summary.json")
    rows = csv_rows(out / TABLE)
    _review(folder, rows)
    catalog["inputs"][INPUT] = nc.sha(folder / INPUT)
    nc.validate_sources(folder, catalog["inputs"])

    # Preserve the non-spatial table's original feature IDs and all other layers.
    with closing(sqlite3.connect(out / "climate.gpkg")) as db, db:
        db.execute("BEGIN")
        for column in (
            "site_revision TEXT",
            "platforms INTEGER",
            "rear_m REAL",
            "internal_risers INTEGER",
            "max_wall_m REAL",
        ):
            db.execute(f"ALTER TABLE terrain_review ADD COLUMN {column}")
        db.executemany(
            """UPDATE terrain_review SET site_revision=:site_revision, platforms=:platforms,
               rear_m=:rear_m, internal_risers=:internal_risers, max_wall_m=:max_wall_m
               WHERE building_id=:building_id""",
            rows,
        )
    write_rows(out / TABLE, rows)
    summary["site_revision"] = catalog["site_revision"] = VERSION
    summary["terrain"]["split_sites"] = sum(row["platforms"] == 2 for row in rows)
    write_json(out / "summary.json", summary)
    write_json(out / "catalog.json", catalog)
    nc.seal(out, files)
    return field_climate.verify(folder)
