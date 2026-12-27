"""Lightweight offline reader. Only decode the data portion of local map files."""

from base64 import b64decode
import gzip
import json
from hashlib import file_digest
from pathlib import Path
import re

PARENT = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def catalogue(folder):
    text = (folder / "catalogue.js").read_text().strip()
    if not text.startswith("const catalogue="):
        raise ValueError("Missing catalogue")
    data = json.loads(text.removeprefix("const catalogue=").removesuffix(";"))
    return {p["key"]: p for p in data}


def load(folder, key):
    if not re.fullmatch(r"(?:ST-[0-9]{4}|LC-[0-9]{6}-[0-9]{2})", key):
        raise ValueError("Unknown place")
    source = (folder / "places" / (key + ".js")).read_text().strip()
    if not source.startswith('receive("') or not source.endswith('");'):
        raise ValueError("Unexpected map script")
    d = json.loads(gzip.decompress(b64decode(source[9:-3], validate=True)))
    if d["key"] != key:
        raise ValueError("Wrong settlement")
    return d


def verify(folder):
    folder = Path(folder).resolve()
    entries = {
        line[66:]: line[:64]
        for line in (folder / "SHA256SUMS").read_text().splitlines()
    }
    required = {
        "catalogue.js",
        "rules.js",
        "Mobility.qgz",
        "mobility.gpkg",
        "doors.csv",
        "stops.csv",
        "scenarios.csv",
        "paired.csv",
        "index.html",
        "edition.json",
    }
    required.update(
        {
            "view.js",
            "view.css",
            "cost.js",
            "gates.csv",
            "national.csv",
            "settlements.csv",
            "terrain/terrain.json",
            "terrain/context.vrt",
            "terrain/islands.geojson",
            "MOBILITY-NATIONAL.md",
            "MOBILITY-SOURCES.md",
        }
    )
    required.update(
        f"simulation/mobility_{name}.py"
        for name in ("data", "query", "n_query", "n_data", "route", "profiles")
    )
    if not required <= entries.keys():
        raise ValueError("Incomplete package")
    for name, h in entries.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder) or digest(path) != h:
            raise ValueError(f"Package mismatch at {name}")
    info = json.loads((folder / "edition.json").read_text())
    places = catalogue(folder)
    if (
        len(places) != 415
        or info["edition"] != "2026.8-M2"
        or info["manifest_sha256"] != PARENT
    ):
        raise ValueError("Incompatible reference")
    for k in places:
        if f"places/{k}.js" not in entries or f"terrain/{k}.tif" not in entries:
            raise ValueError("Missing local model")
