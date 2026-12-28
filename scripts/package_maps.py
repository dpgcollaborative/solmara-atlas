"""Build the two portable map downloads from the public atlas files."""

import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .rebuild_geography import service_files
else:
    from rebuild_geography import service_files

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

Story links show schematic connections. Enable All health facilities or
All civil registration offices to inspect the full networks. Nearest travel
compares settlement anchors for 14 hospitals and 22 permanent civil counters.

Open geography/solmara-terrain.qgz for the 2026.5 elevation surface, rivers,
catchments, mobile service and crossings. Drag Solmara-scenarios.geojson from
the same folder onto the map for six worked journeys. Use the GeoPackage in
geography/ with scripts/simulate_access.py. Read the geography notes there.

Open solmara.qgz for the underlying service map. The print layouts for Country
and Marindi valley have keys for the base geography.
https://github.com/dpgcollaborative/solmara-atlas
"""

WEB_GUIDE = """# Solmara service stories

Extract the entire folder and open [the original service map](index.html).
Choose a language, a person and a season. Compare a journey in dry weather
and rain. The map uses the 2026.5 geography of fictional Solmara.

- [Follow Nela, Halvi or Orra](journeys/index.html) and use the [case guide](JOURNEYS.md) to discuss a decision.
- [Explore two hospital journeys in 3D](miniature/index.html). This view requires WebGL 2.
- [Download the QGIS projects](data/solmara-qgis.zip) and follow the instructions in the extracted folder.
- [Read the sources and licences](PROVENANCE.md).

This archive preserves the earlier map. For a new presentation, start with
Solmara Maps in the full Atlas or the separate demo download.
"""


def put(archive, name, contents):
    # Keep the same bytes when only a checkout's modification times change.
    info = ZipInfo(name)
    info.external_attr = 0o100644 << 16
    archive.writestr(info, contents, compress_type=ZIP_DEFLATED, compresslevel=9)


def package():
    service_files(DATA)
    current = DATA / "reconciled"
    portal = current / "index.html"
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
        for path in sorted((DATA / "geography").iterdir()):
            if path.suffix in {".tif", ".gpkg", ".qgz", ".json", ".geojson"}:
                put(qgis, "geography/" + path.name, path.read_bytes())
        for name in (
            "RIVERS.md",
            "data/source/river-names.json",
            "data/source/solmara-2026.4.gpkg",
            "data/source/travel.json",
            "scripts/simulate_access.py",
            "scripts/qgis_network.py",
        ):
            put(qgis, name, (ROOT / name).read_bytes())
        put(qgis, "geography/README.md", (ROOT / "miniature/README.md").read_bytes())
        guide = README
        if portal.is_file():
            for name in ("Services.gpkg", "Services.qgz"):
                put(qgis, "reconciled/" + name, (current / name).read_bytes())
            guide = (
                "For current national coverage and hospital access open reconciled/Services.qgz alongside Services.gpkg. The following older projects illustrate service stories.\n\n"
                + guide
            )
        put(qgis, "README.txt", guide)

    # This download retains the original service map and its relative links.
    index = (ROOT / "stories.html").read_text(encoding="utf-8")
    index = re.sub(r'<a href="index.html" data-maps-home[^>]*>[^<]*</a>', "", index)
    index = index.replace(
        'href="maps/coverage.html"', 'href="data/reconciled/index.html"'
    )
    index, replaced = re.subn(
        r'<a href="data/solmara-web-map\.zip"[^>]*>[^<]*</a>', "", index
    )
    if replaced != 1:
        raise ValueError("Expected one offline bundle link in stories.html")
    with ZipFile(DATA / "solmara-web-map.zip", "w") as web:
        if portal.is_file():
            # The lightweight map bundle remains usable without the J2 door shards.
            viewer = portal.read_text().replace(
                '<a href="journeys/index.html">Door journeys ↗</a>', ""
            )
            viewer = viewer.replace(
                'href="cases/index.html"', 'href="../../journeys/index.html"'
            )
            put(web, "data/reconciled/index.html", viewer)
        else:
            index = re.sub(
                r'<p class="lede"><strong><a href="data/reconciled/index.html".*?</strong></p>',
                "",
                index,
            )
        put(web, "index.html", index)
        for name in ("journeys/index.html", "JOURNEYS.md"):
            if (ROOT / name).is_file():
                put(web, name, (ROOT / name).read_bytes())
        web_guide = WEB_GUIDE
        if portal.is_file():
            web_guide += "\nUse [population and services](data/reconciled/index.html) for current P2 coverage.\n"
        put(web, "README.md", web_guide)
        for name in (
            "DATA.md",
            "COUNTRY.md",
            "HOUSEHOLD-ECONOMY.md",
            "HEALTH.md",
            "PROVENANCE.md",
            "RIVERS.md",
            "data/source/river-names.json",
            "data/source/solmara-2026.4.gpkg",
            "data/source/travel.json",
            "scripts/simulate_access.py",
            "scripts/qgis_network.py",
            "miniature/vendor/three/LICENSE",
            "LICENSE",
            "data/solmara-qgis.zip",
        ):
            content = (ROOT / name).read_bytes()
            if name in {"HEALTH.md", "COUNTRY.md"}:
                # The older download keeps its original path for the same P2 view.
                content = content.replace(
                    b"maps/coverage.html", b"data/reconciled/index.html"
                )
            put(web, name, content)
        for directory in (
            "assets",
            "miniature",
            "data/geography",
            "licenses",
            "maps",
            "data/administrative",
            "data/context",
            "data/country",
            "data/health",
            "data/source/services",
        ):
            # Keep the new Maps runtime and its street data out of this archive.
            files = (
                (ROOT / directory).glob("*.png")
                if directory == "maps"
                else (ROOT / directory).rglob("*")
            )
            for path in sorted(files):
                if (
                    path.is_file()
                    and not path.name.startswith(".")
                    and path.suffix
                    in {
                        ".html",
                        ".md",
                        ".qgz",
                        ".gpkg",
                        ".tif",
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
