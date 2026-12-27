"""Read the offline pedestrian simulation without executing any map code."""

from base64 import b64decode
import gzip
import hashlib
import json

PILOTS = ("ST-0904", "LC-040305-05", "ST-0905", "ST-0739", "ST-0516", "ST-0649")
PARENT = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"


def load(folder, key):
    if key not in PILOTS:
        raise ValueError("Invalid pilot")
    text = (folder / "places" / (key + ".js")).read_text()
    if not text.startswith('receive("') or not text.rstrip().endswith('");'):
        raise ValueError("Unexpected pilot format")
    data = json.loads(gzip.decompress(b64decode(text.split('"')[1], validate=True)))
    if data["key"] != key:
        raise ValueError("Wrong pilot")
    return data


def verify(folder):
    expected = {
        line[66:]: line[:64]
        for line in (folder / "SHA256SUMS").read_text().splitlines()
    }
    required = {
        "rules.js",
        "edition.json",
        "mobility.gpkg",
        "doors.csv",
        "scenarios.csv",
        "paired.csv",
        "index.html",
    } | {f"places/{key}.js" for key in PILOTS}
    if not required <= expected.keys():
        raise ValueError("Incomplete package")
    for name, digest in expected.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError("Unexpected package path")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Package integrity failure for {name}")
    edition = json.loads((folder / "edition.json").read_text())
    if (
        edition["manifest_sha256"] != PARENT
        or tuple(edition["pilots"]) != PILOTS
        or edition["edition"] != "2026.8-M1"
    ):
        raise ValueError("Edition mismatch")
