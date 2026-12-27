"""Build the two portable map downloads from the public atlas files."""

import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
README = """Solmara Atlas, 1 January 2026 fictional baseline

Extract the entire folder. Open solmara-context.qgz with all three GeoPackages
beside it. Open the Marindi services project bookmark. In Demo context,
expand People and services and turn on Households (approximate). Under
Facility trips, choose Elvessa's hospital walk (blue) or Lina's school walk
(violet). Solid lines show dry season walks and dashed lines show rainy walks.
Brown hexagons mark approximate home areas. Expand Facilities in the Layers
panel for the service symbols. Numbers count nearby sites. For any of the 70 sites,
enable All facility trips (select rows) and select individual journeys in
its attribute table. Use originName, siteId, season and mode to find a trip.

Turn on All health facilities to see the 14 hospitals, 102 health centres and
145 nursing stations with their beds, staff, power, water and connection.

Turn on All 22 civil registration offices to see where births and deaths are
registered, with the births and registration rate of each district.

Story links show schematic connections. Travel time gives the trip between
settlement centres to the nearest hospital or civil registration office.

Open solmara.qgz for physical geography only. The print layouts for Country
and Marindi valley have keys for the base geography.
https://github.com/dpgcollaborative/solmara-atlas
"""


def put(archive, name, contents):
    # Keep the same bytes when only a checkout's modification times change.
    info = ZipInfo(name)
    info.external_attr = 0o100644 << 16
    archive.writestr(info, contents, compress_type=ZIP_DEFLATED, compresslevel=9)


def package():
    with ZipFile(DATA / "solmara-qgis.zip", "w") as qgis:
        for name in (
            "solmara.qgz",
            "solmara.gpkg",
            "solmara-context.qgz",
            "solmara-context.gpkg",
            "solmara-country.gpkg",
        ):
            put(qgis, name, (DATA / "qgis" / name).read_bytes())
        for name in ("LICENSE", "licenses/Azgaar-MIT.txt"):
            put(qgis, name, (ROOT / name).read_bytes())
        put(qgis, "README.txt", README)

    index = (ROOT / "index.html").read_text(encoding="utf-8")
    index, replaced = re.subn(
        r'<a href="data/solmara-web-map\.zip"[^>]*>[^<]*</a>', "", index
    )
    if replaced != 1:
        raise ValueError("Expected one offline bundle link in index.html")
    with ZipFile(DATA / "solmara-web-map.zip", "w") as web:
        put(web, "index.html", index)
        for name in (
            "README.md",
            "DATA.md",
            "COUNTRY.md",
            "HOUSEHOLD-ECONOMY.md",
            "HEALTH.md",
            "PROVENANCE.md",
            "LICENSE",
            "data/solmara-qgis.zip",
        ):
            contents = (ROOT / name).read_bytes()
            if name == "README.md":
                contents = contents.replace(b"data/solmara-web-map.zip", b"index.html")
            put(web, name, contents)
        for directory in (
            "assets",
            "licenses",
            "maps",
            "data/administrative",
            "data/context",
            "data/country",
            "data/health",
        ):
            for path in sorted((ROOT / directory).rglob("*")):
                if (
                    path.is_file()
                    and not path.name.startswith(".")
                    and path.suffix
                    in {
                        ".csv",
                        ".json",
                        ".geojson",
                        ".xlsx",
                        ".zip",
                        ".js",
                        ".css",
                        ".png",
                        ".svg",
                        ".txt",
                    }
                ):
                    put(web, path.relative_to(ROOT).as_posix(), path.read_bytes())


if __name__ == "__main__":
    package()
