"""Read the A2 address geometry in the metric CRS used by the national chart."""

from contextlib import closing, contextmanager
import hashlib
from pathlib import Path
import sqlite3

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "data/current/solmara.gpkg"
ADDRESS = ROOT / "data/addresses/addresses.gpkg"
LAYERS = {
    "doors",
    "structures",
    "localities",
    "walks",
    "lots",
    "lanes",
    "landmarks",
    "gates",
}


@contextmanager
def register():
    if not ADDRESS.is_file():
        raise FileNotFoundError("Unpack data/addresses/addresses.gpkg.xz first")
    with closing(sqlite3.connect(ADDRESS.as_uri() + "?mode=ro", uri=True)) as db:
        with PARENT.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if db.execute("SELECT version, parent, sha256 FROM edition").fetchall() != [
            ("2026.7-A2", "2026.7", digest)
        ]:
            raise ValueError("Addresses do not match the national geography")
        if {
            name
            for name, srid in db.execute(
                "SELECT table_name,srs_id FROM gpkg_geometry_columns"
            )
            if srid == 32744
        } != LAYERS:
            raise ValueError("Expected A2 layers in WGS 84 / UTM 44S")
        yield db


def shapes(blobs):
    """Strip the GeoPackage header and its optional envelope before WKB decoding."""
    return sh.from_wkb([b[8 + (0, 32, 48, 48, 64)[(b[3] >> 1) & 7] :] for b in blobs])


def geometries(table):
    if table not in LAYERS:
        raise ValueError("Unknown address layer")
    with register() as db:
        return shapes(
            row[0] for row in db.execute(f'SELECT geom FROM "{table}" ORDER BY fid')
        )
