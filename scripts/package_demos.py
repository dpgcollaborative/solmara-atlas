"""Build the offline Solmara Maps demonstration from the published viewers."""

import argparse
import csv
import hashlib
from html.parser import HTMLParser
import os
from pathlib import Path
import posixpath
import re
import tempfile
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PAGES = set(
    """
    index.html stories.html maps/coverage.html journeys/index.html emergency/index.html
    world/index.html miniature/index.html data/infrastructure/Infrastructure.html
    data/partner-demos/index.html data/agriculture/index.html data/baseline-options/index.html
    data/infrastructure-history/index.html
""".split()
)
# Credits and Leaflet images resolved from CSS or selected by device pixel ratio.
SUPPORT = set(
    """
    LICENSE JOURNEYS.md PROVENANCE.md licenses/Azgaar-MIT.txt
    licenses/Leaflet-BSD-2-Clause.txt miniature/vendor/three/LICENSE
    assets/vendor/images/layers.png assets/vendor/images/layers-2x.png
    assets/vendor/images/marker-icon.png assets/vendor/images/marker-icon-2x.png
    assets/vendor/images/marker-shadow.png
""".split()
)
GAZETTEER = "data/administrative/solmara-gazetteer.csv"
Q1 = "data/baseline-options/"
START = """Solmara Maps

Extract this entire ZIP, keep its folders together and open index.html in a
recent browser. The maps and exercises run offline. The 3D views need WebGL.
Open stories.html for the original service stories and their downloads.

Solmara is fictional. The map uses G2 geography and P2 services. Individual
exercises retain their own assumptions. Some guides refer to research files
available separately in the full Atlas. External references require internet.
See PROVENANCE.md, LICENSE, licenses/ and miniature/vendor/three/LICENSE.
"""

# Only accept these resources when an included page links to them.
RESOURCE = re.compile(
    r"(?:assets(?:/vendor)?|world|miniature|orchard|data/reference/explorer(?:/marindi)?)/[\w-]+\.(?:js|css)"
    r"|miniature/vendor/three/three\.min\.js|orchard/(?:day|shower)\.mp3"
    r"|maps/(?:country|marindi-valley)\.png|DATA\.md"
    r"|data/solmara-(?:web-map|qgis)\.zip"
    r"|data/(?:administrative|country|health|context)/[\w-]+\.(?:csv|xlsx|geojson|json|zip)"
    r"|data/agriculture/(?:AGRICULTURE\.md|registers/review\.csv|land/fields\.geojson)"
)


def source(name):
    path = ROOT / name
    if (
        not path.is_file()
        or path.is_symlink()
        or any(p.is_symlink() for p in path.parents if p.is_relative_to(ROOT))
    ):
        raise ValueError(f"Missing or linked demo file {name}")
    return path


def tiles():
    # The viewer loads settlement scripts on demand, outside the static HTML.
    names = {"maps/tiles/overview.js", "maps/tiles/addresses.js"}
    names.update(f"maps/climate/{key}.js" for key in ("history", "projection", "coast", "storm"))
    names.add("maps/history/timeline.js")
    names.update(
        f"maps/history/sites-{province:02}{district:02}.js"
        for province in range(1, 5)
        for district in range(1, 4)
    )
    with source(GAZETTEER).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            place = row.get("place_id") or ""
            if not re.fullmatch(r"ST-\d{4}|LC-\d{6}-\d{2}", place):
                raise ValueError(f"Invalid settlement in {GAZETTEER}")
            names.add(f"maps/tiles/{place}.js")
    return names


def tables():
    # The Q1 methods and tables menu generates download links at runtime.
    yield Q1 + "SHA256SUMS"
    for line in source(Q1 + "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if not re.fullmatch(
            r"index\.html|options\.json|LICENSE|Azgaar-MIT\.txt|[A-Z-]+\.md"
            r"|[a-z]+/[\w-]+\.(?:geojson|json|csv|csv\.gz)",
            name,
        ):
            raise ValueError(f"Unexpected comparison file {name}")
        if hashlib.sha256(source(Q1 + name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Changed comparison file {name}")
        yield Q1 + name


class LocalLinks(HTMLParser):
    def __init__(self, page, names):
        super().__init__()
        self.page = page
        self.names = names

    def handle_starttag(self, tag, attrs):
        for attr, link in attrs:
            if attr not in ("href", "src", "poster") or not link:
                continue
            url = urlsplit(link)
            if url.scheme == "data" or (
                tag == "a" and url.scheme in ("https", "http", "mailto")
            ):
                continue
            path = unquote(url.path)
            if url.scheme or url.netloc or path.startswith("/") or "\\" in path:
                raise ValueError(f"Nonportable link in {self.page}: {link}")
            if not path:
                continue
            if path.endswith("/"):
                path += "index.html"
            name = posixpath.normpath(
                posixpath.join(posixpath.dirname(self.page), path)
            )
            if name not in self.names and not RESOURCE.fullmatch(name):
                raise ValueError(f"Unexpected link in {self.page}: {link}")
            self.names.add(name)


def inventory():
    names = PAGES | SUPPORT | tiles() | set(tables())
    for symbol in (
        "assets/symbols/solmara-flag.svg",
        "assets/symbols/solmara-emblem.svg",
    ):
        if (ROOT / symbol).exists():
            names.add(symbol)
    for page in sorted(PAGES):
        parser = LocalLinks(page, names)
        content = source(page).read_text(encoding="utf-8")
        if page == "index.html":
            # The web site and the research install share all browser data.
            # The single-file viewer and the earlier story page don't.
            scopes = re.findall(r'const scope = "(\w+)";', content)
            if scopes not in (["site"], ["full"]):
                raise ValueError("Expected one site or full Maps scope in index.html")
        parser.feed(content)
        parser.close()
    return {name: source(name) for name in sorted(names)}


def build(output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    files = inventory()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        archive = Path(tmp) / "demos.zip"
        with ZipFile(archive, "x") as bundle:
            # Read the edition from the exact homepage going into the download.
            home = files.pop("index.html").read_bytes()
            editions = re.findall(rb'const tileEdition = "([0-9a-f]{16})";', home)
            if len(editions) != 1:
                raise ValueError("Expected one Maps data edition in index.html")
            ending = b',"' + editions[0] + b'");\n'
            for name in ["START.txt", "index.html", *files]:
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                if name == "START.txt":
                    content = START.encode()
                elif name == "index.html":
                    # Keep only destinations present in the extracted folder.
                    content = home.replace(
                        b'const scope = "full";', b'const scope = "site";'
                    )
                else:
                    content = files[name].read_bytes()
                    if name.startswith("maps/tiles/"):
                        prefix = f'solmaraTile("{Path(name).stem}",'.encode()
                        if not content.startswith(prefix) or not content.endswith(
                            ending
                        ):
                            raise ValueError(f"Wrong tile or edition in {name}")
                bundle.writestr(info, content, compress_type=ZIP_DEFLATED)
        os.link(archive, output)
    return len(files) + 2


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    try:
        count = build(args.output)
    except (OSError, ValueError, csv.Error) as error:
        cli.exit(1, f"Could not package demos: {error}\n")
    print(f"Packaged {count} files in {args.output}")
